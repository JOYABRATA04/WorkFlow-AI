from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.engine import RowMapping

from app.agent.tools import ToolContext
from app.business_schemas import EmployeeProfile
from app.chat_schemas import ChatInput, ChatResponse, ConversationDetail, ConversationSummary
from app.routes.business import Database, EmployeeID, active_employee
from app.routes.documents import Documents
from app.services.chat import ChatService
from app.services.leave import LeaveService
from app.services.tickets import TicketService

router = APIRouter(prefix="/api/v1", tags=["Chat"])


def chat_service(db: Database) -> ChatService:
    return ChatService(db)


Chat = Annotated[ChatService, Depends(chat_service)]
Employee = Annotated[RowMapping, Depends(active_employee)]


@router.post("/chat")
def send_chat(data: ChatInput, chat: Chat, db: Database, documents: Documents, employee: Employee) -> ChatResponse:
    context = ToolContext(employee.id, EmployeeProfile.model_validate(employee), documents, LeaveService(db), TicketService(db))
    return chat.send(context, data)


@router.get("/conversations")
def list_conversations(employee_id: EmployeeID, chat: Chat, limit: Annotated[int, Query(ge=1, le=100)] = 30) -> list[ConversationSummary]:
    return chat.list(employee_id, limit)


@router.get("/conversations/{conversation_id}")
def conversation_detail(
    conversation_id: Annotated[int, Path(gt=0)], employee_id: EmployeeID, chat: Chat,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ConversationDetail:
    return chat.detail(employee_id, conversation_id, limit)
