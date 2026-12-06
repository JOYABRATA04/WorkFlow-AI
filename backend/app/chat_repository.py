import json
from datetime import UTC

from sqlalchemy import Connection, bindparam, text

from app.chat_schemas import ChatAnswer, ConversationSummary, HistoryMessage, ToolCallLog
from app.services.errors import NotFound, RequestConflict


def create_conversation(db: Connection, employee_id: int, title: str) -> int:
    result = db.execute(text("""
        INSERT INTO conversations (employee_id, title) VALUES (:employee_id, :title)
    """), {"employee_id": employee_id, "title": title})
    return result.lastrowid


def conversation(db: Connection, employee_id: int, conversation_id: int, *, lock: bool = False):
    query = """
        SELECT id, title, created_at, updated_at FROM conversations
        WHERE id = :id AND employee_id = :employee
    """
    if lock:
        query += " FOR UPDATE"
    row = db.execute(text(query), {"id": conversation_id, "employee": employee_id}).mappings().one_or_none()
    if row is None:
        raise NotFound("Conversation not found.")
    return row


def summary(row) -> ConversationSummary:
    return ConversationSummary.model_validate({
        **row, "created_at": row.created_at.replace(tzinfo=UTC), "updated_at": row.updated_at.replace(tzinfo=UTC),
    })


def list_conversations(db: Connection, employee_id: int, limit: int) -> list[ConversationSummary]:
    rows = db.execute(text("""
        SELECT id, title, created_at, updated_at FROM conversations
        WHERE employee_id = :employee ORDER BY updated_at DESC, id DESC LIMIT :limit
    """), {"employee": employee_id, "limit": limit}).mappings()
    return [summary(row) for row in rows]


def model_history(db: Connection, conversation_id: int, limit: int) -> list[tuple[str, str]]:
    rows = db.execute(text("""
        SELECT role, content FROM chat_messages
        WHERE conversation_id = :id AND status = 'complete' ORDER BY id DESC LIMIT :limit
    """), {"id": conversation_id, "limit": limit}).all()
    return [(row.role, row.content) for row in reversed(rows)]


def start_turn(db: Connection, conversation_id: int, message: str) -> int:
    # The caller holds the conversation row lock. An interrupted process leaves a recoverable lease.
    db.execute(text("""
        UPDATE chat_messages SET status = 'failed'
        WHERE conversation_id = :id AND status = 'processing'
            AND created_at <= UTC_TIMESTAMP() - INTERVAL 5 MINUTE
    """), {"id": conversation_id})
    pending = db.execute(text("""
        SELECT id FROM chat_messages WHERE conversation_id = :id AND status = 'processing' LIMIT 1
    """), {"id": conversation_id}).scalar_one_or_none()
    if pending is not None:
        raise RequestConflict("This conversation already has a message being processed.")
    result = db.execute(text("""
        INSERT INTO chat_messages (conversation_id, role, status, content)
        VALUES (:id, 'user', 'processing', :content)
    """), {"id": conversation_id, "content": message})
    db.execute(text("UPDATE conversations SET updated_at = UTC_TIMESTAMP() WHERE id = :id"), {"id": conversation_id})
    return result.lastrowid


def finish_turn(db: Connection, conversation_id: int, user_message_id: int, answer: ChatAnswer) -> int:
    db.execute(text("UPDATE conversations SET updated_at = UTC_TIMESTAMP() WHERE id = :id"), {"id": conversation_id})
    result = db.execute(text("""
        UPDATE chat_messages SET status = 'complete' WHERE id = :id AND status = 'processing'
    """), {"id": user_message_id})
    if result.rowcount != 1:
        raise RequestConflict("This message expired before it completed. Submit it again.")
    result = db.execute(text("""
        INSERT INTO chat_messages (conversation_id, role, status, content, result)
        VALUES (:conversation, 'assistant', 'complete', :content, :result)
    """), {"conversation": conversation_id, "content": answer.answer, "result": answer.model_dump_json()})
    return result.lastrowid


def fail_turn(db: Connection, user_message_id: int) -> None:
    db.execute(text("""
        UPDATE chat_messages SET status = 'failed' WHERE id = :id AND status = 'processing'
    """), {"id": user_message_id})


def write_tool_log(db: Connection, message_id: int, name: str, status: str, arguments: dict, output: dict) -> None:
    db.execute(text("""
        INSERT INTO tool_call_logs (user_message_id, tool_name, status, arguments, output)
        VALUES (:message, :name, :status, :arguments, :output)
    """), {
        "message": message_id, "name": name, "status": status,
        "arguments": json.dumps(arguments), "output": json.dumps(output),
    })


def tool_logs(db: Connection, message_ids: list[int]) -> dict[int, list[ToolCallLog]]:
    if not message_ids:
        return {}
    query = text("""
        SELECT * FROM tool_call_logs WHERE user_message_id IN :ids ORDER BY id
    """).bindparams(bindparam("ids", expanding=True))
    result = {}
    for row in db.execute(query, {"ids": message_ids}).mappings():
        tool = ToolCallLog.model_validate({
            **row, "arguments": json.loads(row.arguments), "output": json.loads(row.output),
            "created_at": row.created_at.replace(tzinfo=UTC),
        })
        result.setdefault(row.user_message_id, []).append(tool)
    return result


def messages(db: Connection, conversation_id: int, limit: int) -> list[HistoryMessage]:
    rows = db.execute(text("""
        SELECT * FROM chat_messages WHERE conversation_id = :id ORDER BY id DESC LIMIT :limit
    """), {"id": conversation_id, "limit": limit}).mappings().all()
    logs = tool_logs(db, [row.id for row in rows if row.role == "user"])
    return [
        HistoryMessage.model_validate({
            **row, "result": json.loads(row.result) if row.result is not None else None,
            "created_at": row.created_at.replace(tzinfo=UTC), "tool_calls": logs.get(row.id, []),
        })
        for row in reversed(rows)
    ]
