import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Connection, bindparam, text
from sqlalchemy.engine import RowMapping

from app.services.errors import NotFound
from app.workflow_schemas import ActionCandidate, ActionOutcome, ActionProposal, ActionStatus

EXPIRED_MESSAGE = "This action has expired."


def create(
    db: Connection, employee_id: int, conversation_id: int, message_id: int,
    candidate: ActionCandidate, expires_at: datetime,
) -> ActionProposal:
    action_id = uuid4()
    db.execute(text("""
        INSERT INTO workflow_actions
            (id, employee_id, conversation_id, user_message_id, kind, payload, working_days, expires_at)
        VALUES (:id, :employee, :conversation, :message, :kind, :payload, :days, :expires)
    """), {
        "id": str(action_id), "employee": employee_id, "conversation": conversation_id, "message": message_id,
        "kind": candidate.kind, "payload": candidate.payload.model_dump_json(),
        "days": candidate.working_days if candidate.kind == "leave" else None,
        "expires": expires_at.replace(tzinfo=None),
    })
    return ActionProposal(
        id=action_id, conversation_id=conversation_id, status="pending", expires_at=expires_at, proposal=candidate,
    )


def get(db: Connection, employee_id: int, action_id: UUID, *, lock: bool = False) -> RowMapping:
    query = "SELECT * FROM workflow_actions WHERE id = :id AND employee_id = :employee"
    if lock:
        query += " FOR UPDATE"
    row = db.execute(text(query), {"id": str(action_id), "employee": employee_id}).mappings().one_or_none()
    if row is None:
        raise NotFound("Action not found.")
    return row


def get_many(db: Connection, employee_id: int, action_ids: list[UUID]) -> dict[UUID, ActionProposal]:
    if not action_ids:
        return {}
    query = text("""
        SELECT * FROM workflow_actions WHERE id IN :ids AND employee_id = :employee
    """).bindparams(bindparam("ids", expanding=True))
    rows = db.execute(query, {"ids": [str(action_id) for action_id in action_ids], "employee": employee_id}).mappings()
    return {action.id: action for action in map(project, rows)}


def project(row: RowMapping) -> ActionProposal:
    expires_at = row.expires_at.replace(tzinfo=UTC)
    expired = row.status == "pending" and datetime.now(UTC) >= expires_at
    return ActionProposal.model_validate({
        "id": row.id,
        "conversation_id": row.conversation_id,
        "status": "expired" if expired else row.status,
        "expires_at": expires_at,
        "resolved_at": expires_at if expired else row.resolved_at and row.resolved_at.replace(tzinfo=UTC),
        "error": EXPIRED_MESSAGE if expired else row.error,
        "proposal": {
            "kind": row.kind, "payload": json.loads(row.payload), "working_days": row.working_days,
        },
        "result": json.loads(row.result) if row.result is not None else None,
    })


def resolve(
    db: Connection, proposal: ActionProposal, status: ActionStatus,
    *, result: ActionOutcome | None = None, error: str | None = None,
) -> ActionProposal:
    resolved_at = proposal.expires_at if status == "expired" else datetime.now(UTC)
    db.execute(text("""
        UPDATE workflow_actions SET status = :status, resolved_at = :resolved, result = :result, error = :error
        WHERE id = :id AND status = 'pending'
    """), {
        "id": str(proposal.id), "status": status, "resolved": resolved_at.replace(tzinfo=None),
        "result": result.model_dump_json() if result is not None else None, "error": error,
    })
    return proposal.model_copy(update={
        "status": status, "resolved_at": resolved_at, "result": result, "error": error,
    })
