from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

LeaveType = Literal["casual", "sick", "earned"]
LeaveStatus = Literal["pending", "approved", "rejected", "cancelled"]
TicketCategory = Literal["it", "hr", "operations"]
TicketPriority = Literal["low", "medium", "high", "urgent"]
TicketStatus = Literal["open", "in_progress", "resolved", "closed"]


class BusinessInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DemoLogin(BusinessInput):
    employee_code: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{1,16}$")]

    @field_validator("employee_code", mode="before")
    @classmethod
    def normalize_code(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value


class EmployeeProfile(BaseModel):
    employee_code: str
    name: str
    email: str
    department: str
    role: str
    manager_name: str | None
    manager_email: str | None


class EmployeeChoice(BaseModel):
    employee_code: str
    name: str
    department: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    employee: EmployeeProfile


class LeaveBalance(BaseModel):
    leave_type: LeaveType
    leave_year: int
    total_days: int
    used_days: int
    reserved_days: int
    available_days: int
    carry_forward_days: int


class LeaveInput(BusinessInput):
    leave_type: LeaveType
    start_date: date
    end_date: date
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class LeaveCreate(LeaveInput):
    confirmed: Annotated[bool, Field(strict=True)]


class LeaveRequest(BaseModel):
    id: int
    leave_type: LeaveType
    start_date: date
    end_date: date
    total_days: int
    reason: str
    status: LeaveStatus
    created_at: datetime


class TicketInput(BusinessInput):
    category: TicketCategory
    priority: TicketPriority
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class TicketCreate(TicketInput):
    confirmed: Annotated[bool, Field(strict=True)]


class Ticket(BaseModel):
    id: int
    category: TicketCategory
    priority: TicketPriority
    subject: str
    description: str
    status: TicketStatus
    created_at: datetime


class EmailDraft(BaseModel):
    recipient_name: str
    recipient_email: str
    subject: str
    body: str
