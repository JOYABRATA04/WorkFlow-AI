from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

from sqlalchemy import Engine
from sqlalchemy.engine import RowMapping

from app import repositories
from app.business_schemas import EmployeeChoice, EmployeeProfile, LoginResponse
from app.config import settings
from app.services.errors import AuthenticationRequired, DemoLoginDisabled

SESSION_DURATION = timedelta(hours=8)


def token_digest(token: str) -> bytes:
    return sha256(token.encode("utf-8")).digest()


class AuthService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def choices(self) -> list[EmployeeChoice]:
        if not settings.demo_login_enabled:
            raise DemoLoginDisabled("Demo login is disabled.")
        with self.engine.connect() as db:
            return [EmployeeChoice.model_validate(row) for row in repositories.demo_employees(db)]

    def login(self, employee_code: str) -> LoginResponse:
        if not settings.demo_login_enabled:
            raise DemoLoginDisabled("Demo login is disabled.")
        token = token_urlsafe(32)
        expires_at = datetime.now(UTC).replace(microsecond=0) + SESSION_DURATION
        with self.engine.begin() as db:
            employee = repositories.demo_employee(db, employee_code)
            if employee is None:
                raise AuthenticationRequired("This demo employee is unavailable.")
            repositories.add_session(db, employee.id, token_digest(token), expires_at.replace(tzinfo=None))
            return LoginResponse(
                access_token=token, expires_at=expires_at, employee=EmployeeProfile.model_validate(employee),
            )

    def current_employee(self, token: str) -> RowMapping:
        if not settings.demo_login_enabled:
            raise AuthenticationRequired("Demo sessions are disabled.")
        with self.engine.connect() as db:
            employee = repositories.session_employee(db, token_digest(token))
        if employee is None:
            raise AuthenticationRequired("Your session has expired or is invalid.")
        return employee

    def logout(self, token: str) -> None:
        with self.engine.begin() as db:
            repositories.delete_session(db, token_digest(token))
