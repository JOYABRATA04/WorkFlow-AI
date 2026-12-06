from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Connection, Engine

from app import workflow_repository as actions
from app.business_schemas import EmailDraft, EmployeeProfile
from app.services.errors import InvalidRequest, RequestConflict
from app.services.leave import LeaveService
from app.services.tickets import TicketService
from app.workflow_schemas import ActionCandidate, ActionOutcome, ActionProposal, LeaveOutcome, TicketOutcome

PROPOSAL_TTL = timedelta(minutes=15)


def stage_actions(
    db: Connection, employee_id: int, conversation_id: int, message_id: int,
    candidates: list[ActionCandidate],
) -> list[ActionProposal]:
    expires_at = datetime.now(UTC) + PROPOSAL_TTL
    unique_candidates = {candidate.model_dump_json(): candidate for candidate in candidates}
    return [
        actions.create(db, employee_id, conversation_id, message_id, candidate, expires_at)
        for candidate in unique_candidates.values()
    ]


def manager_draft(profile: EmployeeProfile, subject: str, message: str) -> EmailDraft | None:
    if not profile.manager_name or not profile.manager_email:
        return None
    return EmailDraft(
        recipient_name=profile.manager_name, recipient_email=profile.manager_email, subject=subject,
        body=f"Hi {profile.manager_name},\n\n{message}\n\nThanks,\n{profile.name}",
    )


class WorkflowService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def get(self, employee_id: int, action_id: UUID) -> ActionProposal:
        with self.engine.connect() as db:
            return actions.project(actions.get(db, employee_id, action_id))

    def confirm(self, employee_id: int, profile: EmployeeProfile, action_id: UUID) -> ActionProposal:
        failure: InvalidRequest | RequestConflict
        with self.engine.begin() as db:
            row = actions.get(db, employee_id, action_id, lock=True)
            proposal = actions.project(row)
            if proposal.status == "confirmed":
                return proposal
            if proposal.status == "expired":
                if row.status == "pending":
                    actions.resolve(db, proposal, "expired", error=actions.EXPIRED_MESSAGE)
                failure = RequestConflict(actions.EXPIRED_MESSAGE)
            elif proposal.status != "pending":
                raise RequestConflict(proposal.error or f"This action is {proposal.status}.")
            else:
                try:
                    # A business rejection can be saved while changes made during submission roll back.
                    with db.begin_nested():
                        result = self._submit(db, employee_id, profile, proposal.proposal)
                except (InvalidRequest, RequestConflict) as error:
                    actions.resolve(db, proposal, "invalid", error=str(error))
                    failure = error
                else:
                    return actions.resolve(db, proposal, "confirmed", result=result)
        raise failure

    def cancel(self, employee_id: int, action_id: UUID) -> ActionProposal:
        with self.engine.begin() as db:
            row = actions.get(db, employee_id, action_id, lock=True)
            proposal = actions.project(row)
            if proposal.status == "cancelled":
                return proposal
            if proposal.status == "pending":
                return actions.resolve(db, proposal, "cancelled")
            if proposal.status == "expired":
                if row.status == "pending":
                    actions.resolve(db, proposal, "expired", error=actions.EXPIRED_MESSAGE)
            else:
                raise RequestConflict(f"This action is {proposal.status}.")
        raise RequestConflict(actions.EXPIRED_MESSAGE)

    def _submit(
        self, db: Connection, employee_id: int, profile: EmployeeProfile, candidate: ActionCandidate,
    ) -> ActionOutcome:
        if candidate.kind == "leave":
            request = LeaveService(self.engine).submit(db, employee_id, candidate.payload)
            draft = manager_draft(
                profile, f"Leave request #{request.id}",
                f"I submitted {request.leave_type} leave request #{request.id} for {request.start_date} "
                f"through {request.end_date} ({request.total_days} working day(s)). It is pending review.",
            )
            return LeaveOutcome(leave_request=request, email_draft=draft)

        ticket = TicketService(self.engine).submit(db, employee_id, candidate.payload)
        draft = manager_draft(
            profile, f"Support ticket #{ticket.id}",
            f"I opened {ticket.category} support ticket #{ticket.id} about {ticket.subject} "
            f"with {ticket.priority} priority.",
        )
        return TicketOutcome(ticket=ticket, email_draft=draft)
