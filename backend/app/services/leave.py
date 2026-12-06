from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, Engine

from app import repositories
from app.business_schemas import LeaveBalance, LeaveCreate, LeaveInput, LeaveRequest, LeaveStatus, LeaveType
from app.services.errors import AuthenticationRequired, InvalidRequest, RequestConflict

COMPANY_TIMEZONE = ZoneInfo("Asia/Kolkata")
CASUAL_NOTICE_DAYS = 3
EARNED_CARRY_FORWARD_LIMIT = 5


def company_today() -> date:
    return datetime.now(COMPANY_TIMEZONE).date()


def working_days(start: date, stop: date) -> int:
    """Count weekdays in a half-open date range."""
    weeks, remainder = divmod((stop - start).days, 7)
    return weeks * 5 + sum((start.weekday() + day) % 7 < 5 for day in range(remainder))


def validate_dates(leave: LeaveInput, today: date) -> dict[int, int]:
    start, end = leave.start_date, leave.end_date
    if end < start:
        raise InvalidRequest("The end date must be on or after the start date.")
    if start < today:
        raise InvalidRequest("Leave cannot start in the past.")
    if start.weekday() >= 5 or end.weekday() >= 5:
        raise InvalidRequest("Leave must start and end on a working day.")
    if (end - start).days >= 366 or end == date.max:
        raise InvalidRequest("A leave request can cover at most 366 calendar days.")
    if leave.leave_type == "casual" and working_days(today, start) < CASUAL_NOTICE_DAYS:
        raise InvalidRequest("Casual leave requires at least three working days of notice.")

    stop = end + timedelta(days=1)
    days_by_year = {}
    for year in range(start.year, end.year + 1):
        year_start = start if year == start.year else date(year, 1, 1)
        year_stop = stop if year == end.year else date(year + 1, 1, 1)
        days_by_year[year] = working_days(year_start, year_stop)
    return days_by_year


class LeaveService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def balances(
        self, employee_id: int, year: int, leave_type: LeaveType | None = None,
    ) -> list[LeaveBalance]:
        with self.engine.connect() as db:
            rows = repositories.leave_balances(db, employee_id, year, leave_type)
        return [
            LeaveBalance.model_validate({
                **row,
                "carry_forward_days": (
                    min(row.available_days, EARNED_CARRY_FORWARD_LIMIT) if row.leave_type == "earned" else 0
                ),
            })
            for row in rows
        ]

    def create(self, employee_id: int, leave: LeaveCreate, *, today: date | None = None) -> LeaveRequest:
        if not leave.confirmed:
            raise InvalidRequest("Confirm the leave request before submitting it.")
        with self.engine.begin() as db:
            return self.submit(db, employee_id, leave, today=today)

    def preview(self, employee_id: int, leave: LeaveInput, *, today: date | None = None) -> int:
        with self.engine.connect() as db:
            return sum(self._check(db, employee_id, leave, today, lock_balance=False).values())

    def submit(
        self, db: Connection, employee_id: int, leave: LeaveInput, *, today: date | None = None,
    ) -> LeaveRequest:
        # Serializes leave requests for one employee across leave types and balance years.
        if not repositories.lock_active_employee(db, employee_id):
            raise AuthenticationRequired("The employee is no longer active.")
        days_by_year = self._check(db, employee_id, leave, today, lock_balance=True)
        for year, days in days_by_year.items():
            repositories.reserve_leave(db, employee_id, leave.leave_type, year, days)
        row = repositories.add_leave_request(db, employee_id, leave, sum(days_by_year.values()))
        return LeaveRequest.model_validate({**row, "created_at": row.created_at.replace(tzinfo=UTC)})

    def _check(
        self, db: Connection, employee_id: int, leave: LeaveInput, today: date | None, *, lock_balance: bool,
    ) -> dict[int, int]:
        days_by_year = validate_dates(leave, today if today is not None else company_today())
        if repositories.has_overlapping_leave(db, employee_id, leave.start_date, leave.end_date):
            raise RequestConflict("This leave overlaps an existing pending or approved request.")
        for year, days in days_by_year.items():
            available = repositories.available_days(db, employee_id, leave.leave_type, year, lock=lock_balance)
            if available is None:
                raise RequestConflict(f"No {leave.leave_type} leave balance is configured for {year}.")
            if available < days:
                raise RequestConflict(f"Only {available} {leave.leave_type} leave day(s) are available in {year}.")
        return days_by_year

    def requests(self, employee_id: int, status: LeaveStatus | None = None) -> list[LeaveRequest]:
        with self.engine.connect() as db:
            rows = repositories.leave_requests(db, employee_id, status)
        return [
            LeaveRequest.model_validate({**row, "created_at": row.created_at.replace(tzinfo=UTC)})
            for row in rows
        ]
