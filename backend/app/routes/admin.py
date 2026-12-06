import json
from datetime import UTC
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import text

from app.admin_schemas import AdminAction, AdminActivity, AdminLeave, AdminRequests, AdminTicket, AdminToolCall
from app.routes.business import AdminID, Database

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("/requests")
def requests(_admin: AdminID, db: Database, limit: Limit = 50) -> AdminRequests:
    with db.connect() as connection:
        leave = connection.execute(text("""
            SELECT r.id, r.leave_type, r.start_date, r.end_date, r.total_days, r.status, r.created_at,
                   e.employee_code, e.name AS employee_name
            FROM leave_requests r JOIN employees e ON e.id = r.employee_id
            ORDER BY r.id DESC LIMIT :limit
        """), {"limit": limit}).mappings().all()
        tickets = connection.execute(text("""
            SELECT t.id, t.category, t.priority, t.subject, t.status, t.created_at,
                   e.employee_code, e.name AS employee_name
            FROM tickets t JOIN employees e ON e.id = t.employee_id
            ORDER BY t.id DESC LIMIT :limit
        """), {"limit": limit}).mappings().all()
    return AdminRequests(
        leave_requests=[
            AdminLeave.model_validate({**row, "created_at": row.created_at.replace(tzinfo=UTC)}) for row in leave
        ],
        tickets=[
            AdminTicket.model_validate({**row, "created_at": row.created_at.replace(tzinfo=UTC)}) for row in tickets
        ],
    )


@router.get("/activity")
def activity(_admin: AdminID, db: Database, limit: Limit = 50) -> AdminActivity:
    with db.connect() as connection:
        tools = connection.execute(text("""
            SELECT l.id, l.tool_name, l.status, l.arguments, l.output, l.created_at,
                   c.id AS conversation_id, e.employee_code, e.name AS employee_name
            FROM tool_call_logs l
            JOIN chat_messages m ON m.id = l.user_message_id
            JOIN conversations c ON c.id = m.conversation_id
            JOIN employees e ON e.id = c.employee_id
            ORDER BY l.id DESC LIMIT :limit
        """), {"limit": limit}).mappings().all()
        actions = connection.execute(text("""
            SELECT a.id, a.kind, a.conversation_id, e.employee_code, e.name AS employee_name,
                   CASE WHEN a.status = 'pending' AND a.expires_at <= UTC_TIMESTAMP(6)
                       THEN 'expired' ELSE a.status END AS status,
                   CASE WHEN a.status = 'pending' AND a.expires_at <= UTC_TIMESTAMP(6)
                       THEN a.expires_at ELSE COALESCE(a.resolved_at, m.created_at) END AS occurred_at
            FROM workflow_actions a
            JOIN chat_messages m ON m.id = a.user_message_id
            JOIN employees e ON e.id = a.employee_id
            ORDER BY occurred_at DESC, a.id DESC LIMIT :limit
        """), {"limit": limit}).mappings().all()
    return AdminActivity(
        tool_calls=[
            AdminToolCall.model_validate({
                **row, "arguments": json.loads(row.arguments), "output": json.loads(row.output),
                "created_at": row.created_at.replace(tzinfo=UTC),
            })
            for row in tools
        ],
        actions=[
            AdminAction.model_validate({**row, "occurred_at": row.occurred_at.replace(tzinfo=UTC)}) for row in actions
        ],
    )
