from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.business_schemas import BusinessInput, EmailDraft
from app.document_schemas import Citation
from app.workflow_schemas import ActionProposal

AnswerStatus = Literal["answered", "clarification", "unsupported", "insufficient_evidence"]


class ChatInput(BusinessInput):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    conversation_id: Annotated[int, Field(gt=0)] | None = None


class ChatAnswer(BaseModel):
    status: AnswerStatus
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    email_drafts: list[EmailDraft] = Field(default_factory=list)
    proposals: list[ActionProposal] = Field(default_factory=list)


class ToolCallLog(BaseModel):
    id: int
    tool_name: str
    status: Literal["succeeded", "rejected", "error"]
    arguments: dict
    output: dict
    created_at: datetime


class ChatResponse(ChatAnswer):
    conversation_id: int
    message_id: int
    tool_calls: list[ToolCallLog]


class ConversationSummary(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class HistoryMessage(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    status: Literal["processing", "complete", "failed"]
    content: str
    result: ChatAnswer | None
    created_at: datetime
    tool_calls: list[ToolCallLog]


class ConversationDetail(ConversationSummary):
    messages: list[HistoryMessage]
