from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.business_schemas import BusinessInput, EmailDraft, EmployeeProfile, LeaveInput, LeaveType, TicketInput
from app.document_schemas import Citation
from app.services.documents import DocumentService
from app.services.errors import InvalidRequest
from app.services.leave import CASUAL_NOTICE_DAYS, LeaveService, company_today
from app.services.tickets import TicketService
from app.workflow_schemas import ActionCandidate, LeaveCandidate, TicketCandidate


class SearchInput(BusinessInput):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ProfileInput(BusinessInput):
    pass


class BalanceInput(BusinessInput):
    leave_type: LeaveType | None = Field(default=None, description="Leave category. Use earned for carry-forward.")
    year: int | None = Field(default=None, ge=1000, le=9999, description="Calendar year. Defaults to current year.")


class RequestsInput(BusinessInput):
    kind: Literal["leave", "tickets", "all"] = "all"


class DraftInput(BusinessInput):
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


@dataclass
class ToolResult:
    data: dict
    text: str = ""
    citations: list[Citation] = field(default_factory=list)
    draft: EmailDraft | None = None
    audit_output: dict | None = None
    proposal: ActionCandidate | None = None


@dataclass(frozen=True)
class Tool:
    description: str
    schema: type[BusinessInput]
    run: Callable[[BusinessInput], ToolResult]
    redacted: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ToolContext:
    employee_id: int
    profile: EmployeeProfile
    documents: DocumentService
    leave: LeaveService
    tickets: TicketService


def build_registry(context: ToolContext) -> dict[str, Tool]:
    def search(data: SearchInput) -> ToolResult:
        citations = context.documents.search(data.query)
        return ToolResult(
            data={"passages": [
                {"citation_id": item.id, "section": item.section, "passage": item.passage}
                for item in citations
            ]},
            citations=citations,
            audit_output={
                "citation_ids": [item.id for item in citations],
                "sources": [
                    {"id": item.id, "filename": item.filename, "section": item.section} for item in citations
                ],
            },
        )

    def profile(_data: ProfileInput) -> ToolResult:
        employee = context.profile
        info = employee.model_dump(include={"name", "department", "role", "manager_name"})
        text = f"You are {employee.name} in {employee.department} ({employee.role})."
        if employee.manager_name:
            text += f" Your manager is {employee.manager_name}."
        return ToolResult(info, text, audit_output={"profile_found": True})

    def balances(data: BalanceInput) -> ToolResult:
        year = data.year if data.year is not None else company_today().year
        rows = context.leave.balances(context.employee_id, year, data.leave_type)
        lines = [
            f"{row.leave_type.title()} leave in {year}: {row.available_days} day(s) available "
            f"({row.total_days} entitled, {row.used_days} used, {row.reserved_days} reserved)."
            for row in rows
        ]
        for row in rows:
            if row.leave_type == "earned":
                lines.append(f"Your current earned leave balance is eligible to carry forward {row.carry_forward_days} day(s).")
        return ToolResult(
            {"year": year, "balances": [row.model_dump(mode="json") for row in rows]},
            "\n".join(lines) or f"No matching leave balance is recorded for {year}.",
        )

    def requests(data: RequestsInput) -> ToolResult:
        result = {}
        lines = []
        if data.kind in ("leave", "all"):
            leave = context.leave.requests(context.employee_id, "pending")[:10]
            records = [item.model_dump(mode="json", include={"id", "leave_type", "start_date", "end_date"}) for item in leave]
            result["pending_leave"] = records
            lines.extend(f"Leave #{row.id}: {row.leave_type}, {row.start_date} to {row.end_date} (pending)." for row in leave)
        if data.kind in ("tickets", "all"):
            tickets = [
                item for item in context.tickets.list(context.employee_id) if item.status in ("open", "in_progress")
            ][:10]
            result["open_tickets"] = [item.model_dump(include={"id", "category", "status"}) for item in tickets]
            lines.extend(f"Ticket #{row.id}: {row.category}, {row.subject} ({row.status})." for row in tickets)
        return ToolResult(result, "\n".join(lines) or "You have no open requests matching that type.")

    def draft(data: DraftInput) -> ToolResult:
        employee = context.profile
        if not employee.manager_name or not employee.manager_email:
            raise InvalidRequest("No manager is configured for this employee.")
        email = EmailDraft(
            recipient_name=employee.manager_name, recipient_email=employee.manager_email,
            subject=data.subject, body=data.body,
        )
        return ToolResult(
            {"draft_prepared": True, "recipient": "manager"},
            "A draft email to your manager is ready for review.", draft=email,
        )

    def leave_preview(data: LeaveInput) -> ToolResult:
        days = context.leave.preview(context.employee_id, data, today=company_today())
        citations = []
        evidence = {}
        if data.leave_type == "casual":
            candidates = context.documents.search("How many working days of notice do I need before casual leave?")
            notice = next((
                citation for citation in candidates
                if "casual leave" in citation.passage.lower() and "three working days" in citation.passage.lower()
            ), None)
            citations = [notice] if notice else []
            evidence = {
                "notice_period_working_days": CASUAL_NOTICE_DAYS,
                "notice_policy_citation_ids": [citation.id for citation in citations],
            }
        return ToolResult(
            {
                "status": "ready_for_confirmation", "working_days": days, "leave_type": data.leave_type,
                "balance_validated": True, **evidence,
            },
            f"Leave preview: {days} working day(s) of {data.leave_type} leave "
            f"from {data.start_date} to {data.end_date}. Review the proposal and confirm to submit it.",
            citations=citations,
            proposal=LeaveCandidate(payload=data, working_days=days),
        )

    def ticket_preview(data: TicketInput) -> ToolResult:
        return ToolResult(
            {"status": "ready_for_confirmation", "category": data.category, "priority": data.priority},
            f"Ticket preview: {data.category}, {data.priority} priority, {data.subject}. Review the proposal and confirm to submit it.",
            proposal=TicketCandidate(payload=data),
        )

    return {
        "search_knowledge_base": Tool(
            "Find evidence for a company policy question. Include the subject resolved from conversation context.",
            SearchInput, search, frozenset({"query"}),
        ),
        "get_employee_profile": Tool("Read the current employee's name, team, role, and manager.", ProfileInput, profile),
        "get_leave_balance": Tool(
            "Read current personal balances, reservations, or earned carry-forward eligibility from MySQL.",
            BalanceInput, balances,
        ),
        "list_my_requests": Tool("List the current employee's pending leave and open tickets.", RequestsInput, requests),
        "draft_email": Tool(
            "Prepare an unsent email to the signed-in employee's manager using the user's stated purpose.",
            DraftInput, draft, frozenset({"subject", "body"}),
        ),
        "create_leave_request": Tool(
            "Prepare a leave proposal with ISO YYYY-MM-DD dates, type, and reason. The employee confirms it separately.",
            LeaveInput, leave_preview, frozenset({"reason"}),
        ),
        "create_ticket": Tool(
            "Prepare a ticket proposal with category, priority, subject, and description. The employee confirms it separately.",
            TicketInput, ticket_preview, frozenset({"subject", "description"}),
        ),
    }
