from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.business_schemas import BusinessInput, EmailDraft, LeaveInput, LeaveRequest, Ticket, TicketInput

ActionStatus = Literal["pending", "confirmed", "cancelled", "expired", "invalid"]


class LeaveCandidate(BaseModel):
    kind: Literal["leave"] = "leave"
    payload: LeaveInput
    working_days: int = Field(gt=0)


class TicketCandidate(BaseModel):
    kind: Literal["ticket"] = "ticket"
    payload: TicketInput


ActionCandidate = Annotated[LeaveCandidate | TicketCandidate, Field(discriminator="kind")]


class LeaveOutcome(BaseModel):
    kind: Literal["leave"] = "leave"
    leave_request: LeaveRequest
    email_draft: EmailDraft | None


class TicketOutcome(BaseModel):
    kind: Literal["ticket"] = "ticket"
    ticket: Ticket
    email_draft: EmailDraft | None


ActionOutcome = Annotated[LeaveOutcome | TicketOutcome, Field(discriminator="kind")]


class ActionProposal(BaseModel):
    id: UUID
    conversation_id: int
    status: ActionStatus
    expires_at: datetime
    resolved_at: datetime | None = None
    proposal: ActionCandidate
    result: ActionOutcome | None = None
    error: str | None = None


class ActionDecision(BusinessInput):
    """The authenticated request to this action ID is the decision."""
