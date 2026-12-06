import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Engine
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import SQLAlchemyError

from app.business_schemas import (
    DemoLogin, EmployeeChoice, EmployeeProfile, LeaveBalance, LeaveCreate, LeaveRequest,
    LeaveStatus, LeaveType, LoginResponse, Ticket, TicketCreate, TicketStatus,
)
from app.database import engine
from app.services.auth import AuthService
from app.services.errors import (
    AuthenticationRequired, BusinessError, DemoLoginDisabled, Forbidden, InvalidRequest, NotFound,
    RequestConflict, ServiceUnavailable,
)
from app.services.leave import LeaveService, company_today
from app.services.tickets import TicketService

router = APIRouter(prefix="/api/v1")
logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


def business_engine() -> Engine:
    return engine


Database = Annotated[Engine, Depends(business_engine)]


def bearer_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if credentials is None:
        raise AuthenticationRequired("A bearer session is required.")
    return credentials.credentials


BearerToken = Annotated[str, Depends(bearer_token)]


def active_employee(db: Database, token: BearerToken) -> RowMapping:
    return AuthService(db).current_employee(token)


Employee = Annotated[RowMapping, Depends(active_employee)]


def active_employee_id(employee: Employee) -> int:
    return employee.id


EmployeeID = Annotated[int, Depends(active_employee_id)]


def admin_id(employee: Employee) -> int:
    if employee.role != "admin":
        raise Forbidden("Administrator access is required.")
    return employee.id


AdminID = Annotated[int, Depends(admin_id)]

ERROR_STATUSES = {
    InvalidRequest: 400,
    AuthenticationRequired: 401,
    DemoLoginDisabled: 403,
    Forbidden: 403,
    NotFound: 404,
    ServiceUnavailable: 503,
    RequestConflict: 409,
}


def handle_business_error(_request: Request, error: BusinessError) -> JSONResponse:
    status = ERROR_STATUSES[type(error)]
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse({"detail": str(error)}, status_code=status, headers=headers)


def handle_database_error(request: Request, error: SQLAlchemyError) -> JSONResponse:
    logger.error("Database operation failed for %s (%s)", request.url.path, type(error).__name__)
    return JSONResponse({"detail": "The database is currently unavailable."}, status_code=503)


@router.get("/auth/demo-employees", tags=["Authentication"])
def demo_employees(db: Database) -> list[EmployeeChoice]:
    return AuthService(db).choices()


@router.post("/auth/demo-login", tags=["Authentication"])
def demo_login(data: DemoLogin, db: Database, response: Response) -> LoginResponse:
    response.headers["Cache-Control"] = "no-store"
    return AuthService(db).login(data.employee_code)


@router.delete("/auth/session", status_code=204, tags=["Authentication"])
def logout(db: Database, token: BearerToken) -> None:
    AuthService(db).logout(token)


@router.get("/employees/me", tags=["Employees"])
def my_profile(employee: Employee) -> EmployeeProfile:
    return EmployeeProfile.model_validate(employee)


@router.get("/leave/balance", tags=["Leave"])
def my_balance(
    db: Database,
    employee_id: EmployeeID,
    year: Annotated[int | None, Query(ge=1000, le=9999)] = None,
    leave_type: LeaveType | None = None,
) -> list[LeaveBalance]:
    return LeaveService(db).balances(employee_id, year if year is not None else company_today().year, leave_type)


@router.get("/leave/requests", tags=["Leave"])
def my_leave_requests(
    db: Database, employee_id: EmployeeID, status: LeaveStatus | None = None,
) -> list[LeaveRequest]:
    return LeaveService(db).requests(employee_id, status)


@router.post("/leave/requests", status_code=201, tags=["Leave"])
def create_leave_request(data: LeaveCreate, db: Database, employee_id: EmployeeID) -> LeaveRequest:
    return LeaveService(db).create(employee_id, data)


@router.get("/tickets", tags=["Tickets"])
def my_tickets(db: Database, employee_id: EmployeeID, status: TicketStatus | None = None) -> list[Ticket]:
    return TicketService(db).list(employee_id, status)


@router.post("/tickets", status_code=201, tags=["Tickets"])
def create_ticket(data: TicketCreate, db: Database, employee_id: EmployeeID) -> Ticket:
    return TicketService(db).create(employee_id, data)
