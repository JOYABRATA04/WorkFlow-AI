from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel

from app.business_schemas import LeaveStatus, LeaveType, TicketCategory, TicketPriority, TicketStatus
from app.chat_schemas import ToolCallLog
from app.workflow_schemas import ActionStatus


class AdminLeave(BaseModel):
    id: int
    leave_type: LeaveType
    start_date: date
    end_date: date
    total_days: int
    status: LeaveStatus
    created_at: datetime
    employee_code: str
    employee_name: str


class AdminTicket(BaseModel):
    id: int
    category: TicketCategory
    priority: TicketPriority
    subject: str
    status: TicketStatus
    created_at: datetime
    employee_code: str
    employee_name: str


class AdminRequests(BaseModel):
    leave_requests: list[AdminLeave]
    tickets: list[AdminTicket]


class AdminToolCall(ToolCallLog):
    employee_code: str
    employee_name: str
    conversation_id: int


class AdminAction(BaseModel):
    id: UUID
    kind: str
    status: ActionStatus
    employee_code: str
    employee_name: str
    conversation_id: int
    occurred_at: datetime


class AdminActivity(BaseModel):
    tool_calls: list[AdminToolCall]
    actions: list[AdminAction]
