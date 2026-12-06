import logging
from collections.abc import Callable
from contextlib import contextmanager
from typing import ContextManager

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app import chat_repository as history
from app import workflow_repository as actions
from app.agent.llm import GeminiAgentModel, create_gemini_client
from app.agent.runtime import AgentModel, run_agent
from app.agent.tools import ToolContext, build_registry
from app.chat_schemas import ChatInput, ChatResponse, ConversationDetail, ConversationSummary
from app.services.errors import ServiceUnavailable
from app.services.workflow import stage_actions

logger = logging.getLogger(__name__)


@contextmanager
def gemini_model():
    try:
        client = create_gemini_client()
    except Exception as error:
        logger.warning("Could not start the chat provider (%s)", type(error).__name__)
        raise ServiceUnavailable("The chat model is currently unavailable. Check Gemini configuration.") from error
    with client:
        yield GeminiAgentModel(client)


class ChatService:
    def __init__(self, engine: Engine, model: Callable[[], ContextManager[AgentModel]] = gemini_model):
        self.engine = engine
        self.model = model

    def list(self, employee_id: int, limit: int) -> list[ConversationSummary]:
        with self.engine.connect() as db:
            return history.list_conversations(db, employee_id, limit)

    def detail(self, employee_id: int, conversation_id: int, limit: int) -> ConversationDetail:
        with self.engine.connect() as db:
            conversation = history.summary(history.conversation(db, employee_id, conversation_id))
            messages = history.messages(db, conversation_id, limit)
            current = actions.get_many(db, employee_id, [
                proposal.id for message in messages if message.result is not None for proposal in message.result.proposals
            ])
            for message in messages:
                if message.result is not None:
                    message.result.proposals = [
                        current[proposal.id] for proposal in message.result.proposals if proposal.id in current
                    ]
            return ConversationDetail(**conversation.model_dump(), messages=messages)

    def send(self, context: ToolContext, payload: ChatInput) -> ChatResponse:
        with self.engine.begin() as db:
            if payload.conversation_id is None:
                title = " ".join(payload.message.split())[:120]
                conversation_id = history.create_conversation(db, context.employee_id, title)
                past = []
            else:
                conversation_id = payload.conversation_id
                history.conversation(db, context.employee_id, conversation_id, lock=True)
                past = history.model_history(db, conversation_id, limit=8)
            message_id = history.start_turn(db, conversation_id, payload.message)

        def audit(name: str, status: str, arguments: dict, output: dict):
            with self.engine.begin() as db:
                history.write_tool_log(db, message_id, name, status, arguments, output)

        try:
            with self.model() as provider:
                answer = run_agent(provider, build_registry(context), past, payload.message, audit)
            with self.engine.begin() as db:
                history.conversation(db, context.employee_id, conversation_id, lock=True)
                answer.proposals = stage_actions(db, context.employee_id, conversation_id, message_id, answer.candidates)
                assistant_id = history.finish_turn(db, conversation_id, message_id, answer)
                tool_calls = history.tool_logs(db, [message_id]).get(message_id, [])
        except Exception:
            try:
                with self.engine.begin() as db:
                    history.fail_turn(db, message_id)
            except SQLAlchemyError:
                logger.warning("Could not mark chat message %s as failed", message_id)
            raise
        return ChatResponse(
            **answer.model_dump(), conversation_id=conversation_id, message_id=assistant_id, tool_calls=tool_calls,
        )
