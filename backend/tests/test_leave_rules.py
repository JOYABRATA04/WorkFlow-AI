from datetime import date

import pytest

from app.business_schemas import LeaveInput
from app.services.errors import InvalidRequest
from app.services.leave import validate_dates

MONDAY = date(2026, 12, 7)


def leave(start: date, end: date, leave_type="sick") -> LeaveInput:
    return LeaveInput(leave_type=leave_type, start_date=start, end_date=end, reason="Personal")


@pytest.mark.parametrize(("start", "end", "message"), [
    (date(2026, 12, 9), MONDAY, "end date"),
    (date(2026, 12, 4), MONDAY, "past"),
    (date(2026, 12, 12), date(2026, 12, 14), "working day"),
    (MONDAY, date(2027, 12, 9), "366"),
])
def test_invalid_dates(start, end, message):
    with pytest.raises(InvalidRequest, match=message):
        validate_dates(leave(start, end), MONDAY)


def test_casual_notice_counts_weekdays():
    friday = date(2026, 12, 4)
    tuesday = date(2026, 12, 8)
    wednesday = date(2026, 12, 9)
    with pytest.raises(InvalidRequest, match="three working days"):
        validate_dates(leave(tuesday, tuesday, "casual"), friday)
    assert validate_dates(leave(wednesday, wednesday, "casual"), friday) == {2026: 1}


def test_counts_weekdays_by_year():
    result = validate_dates(leave(date(2026, 12, 31), date(2027, 1, 4)), MONDAY)
    assert result == {2026: 1, 2027: 2}


def test_same_day_sick_leave_is_allowed():
    assert validate_dates(leave(MONDAY, MONDAY), MONDAY) == {2026: 1}
