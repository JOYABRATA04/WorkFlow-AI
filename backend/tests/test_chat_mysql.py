import json
import os
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import date
from pathlib import Path
from threading import Barrier, Event

import chromadb
import pytest
from chromadb.config import Settings as ChromaSettings
from fastapi.testclient import TestClient
from google.genai import types
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import workflow_repository
from app.config import settings
from app.main import app
from app.rag.document_index import DocumentIndex
from app.rag.vector_store import COSINE_CONFIG
from app.routes import business, chat, documents
from app.services.chat import ChatService
from app.services.documents import DocumentService
from app.services.errors import ServiceUnavailable

pytestmark = pytest.mark.skipif(
    os.getenv("WORKFLOW_RUN_MYSQL_TESTS") != "1",
    reason="Requires the dedicated MySQL workflow_ai_test database.",
)
POLICIES = Path(__file__).resolve().parents[2] / "sample_documents"
TOOL_NAMES = {
    "search_knowledge_base", "get_employee_profile", "get_leave_balance", "list_my_requests",
    "draft_email", "create_leave_request", "create_ticket",
}


class ScriptedModel:
    def __init__(self):
        self.steps = deque()

    def respond(self, history, declarations, instructions):
        assert {declaration.name for declaration in declarations} == TOOL_NAMES
        step = self.steps.popleft()
        return step(history) if callable(step) else step


def calls(*requests):
    return types.Content(role="model", parts=[
        types.Part(function_call=types.FunctionCall(name=name, id=f"call-{index}", args=arguments))
        for index, (name, arguments) in enumerate(requests)
    ])


def answer(status="answered", **fields):
    return types.Content(role="model", parts=[types.Part(text=json.dumps({"status": status, **fields}))])


def login(api, code):
    result = api.post("/api/v1/auth/demo-login", json={"employee_code": code}).raise_for_status().json()
    return {"Authorization": f"Bearer {result['access_token']}"}


def send(api, headers, message, conversation_id=None):
    return api.post(
        "/api/v1/chat", headers=headers, json={"message": message, "conversation_id": conversation_id},
    )


def responses(history):
    return [part.function_response for part in history[-1].parts]


@pytest.fixture
def environment(db_engine, tmp_path, monkeypatch):
    from app.agent import tools
    from app.services import leave

    monkeypatch.setattr(settings, "demo_login_enabled", True)
    monkeypatch.setattr(tools, "company_today", lambda: date(2026, 12, 7))
    monkeypatch.setattr(leave, "company_today", lambda: date(2026, 12, 7))
    model = ScriptedModel()
    chroma = chromadb.PersistentClient(
        path=str(tmp_path / "chat-chroma"), settings=ChromaSettings(anonymized_telemetry=False),
    )
    collection = chroma.create_collection("chat_test", embedding_function=None, configuration=COSINE_CONFIG)
    knowledge = DocumentService(db_engine, DocumentIndex(lambda: collection))
    monkeypatch.setitem(app.dependency_overrides, business.business_engine, lambda: db_engine)
    monkeypatch.setitem(app.dependency_overrides, documents.document_service, lambda: knowledge)
    monkeypatch.setitem(app.dependency_overrides, chat.chat_service, lambda: ChatService(db_engine, lambda: nullcontext(model)))
    with TestClient(app) as api:
        yield api, model, knowledge
    assert not model.steps


def upload(api, name):
    response = api.post(
        "/api/v1/documents", headers=login(api, "EMP005"), files={"file": (name, (POLICIES / name).read_bytes())},
    )
    return response.raise_for_status().json()


def test_policy_and_unsupported_answers(environment):
    api, model, _ = environment
    upload(api, "travel_reimbursement.md")
    employee = login(api, "EMP001")

    def verified_citation(history):
        reply, = responses(history)
        assert reply.name == "search_knowledge_base" and reply.id == "call-0"
        citation = next(item for item in reply.response["passages"] if "3,500 per night" in item["passage"])
        return answer(citation_ids=[citation["citation_id"]])

    model.steps.extend([
        calls(("search_knowledge_base", {"query": "What is the domestic hotel limit?"})),
        verified_citation,
        calls(("search_knowledge_base", {"query": "What is the childcare allowance?"})),
        answer("insufficient_evidence"),
    ])
    result = send(api, employee, "What is the domestic hotel limit?").raise_for_status().json()
    assert result["status"] == "answered"
    assert "₹3,500 per night" in result["answer"]
    citation, = result["citations"]
    assert citation["filename"] == "travel_reimbursement.md"
    assert "Domestic lodging" in citation["section"]
    log, = result["tool_calls"]
    assert log["arguments"] == {}
    assert citation["id"] in log["output"]["citation_ids"]
    absent = send(api, employee, "What is the childcare allowance?").raise_for_status().json()
    assert absent["status"] == "insufficient_evidence"
    assert absent["citations"] == []


def test_follow_up_uses_conversation_and_fresh_balance(environment, db_engine):
    api, model, _ = environment
    upload(api, "leave_policy.md")
    employee = login(api, "EMP001")
    model.steps.extend([calls(("get_leave_balance", {"leave_type": "earned"})), answer(record_ids=["r1"])])
    first = send(api, employee, "How many earned days do I have available?").raise_for_status().json()
    assert first["status"] == "answered"
    assert "12 day(s) available" in first["answer"]

    with db_engine.begin() as db:
        db.execute(text("""
            UPDATE leave_balances b JOIN employees e ON e.id = b.employee_id
            SET b.used_days = 14 WHERE e.employee_code = 'EMP001' AND b.leave_type = 'earned' AND b.leave_year = 2026
        """))

    def choose_hybrid(history):
        assert history[0].parts[0].text == "How many earned days do I have available?"
        assert history[1].role == "model"
        return calls(("search_knowledge_base", {"query": "How much earned leave can I carry forward into the next year?"}))

    def read_fresh_balance(history):
        assert responses(history)[0].name == "search_knowledge_base"
        return calls(("get_leave_balance", {"leave_type": "earned"}))

    def use_both(history):
        policy = responses(history[:-2])[0]
        balance = responses(history)[0]
        assert balance.response["balances"][0]["available_days"] == 4
        citation = next(item for item in policy.response["passages"] if "five unused earned" in item["passage"])
        return answer(citation_ids=[citation["citation_id"]], record_ids=[balance.response["record_id"]])

    model.steps.extend([choose_hybrid, read_fresh_balance, use_both])
    conversation_id = first["conversation_id"]
    follow_up = send(api, employee, "How many of those can I carry forward?", conversation_id).raise_for_status().json()
    assert "4 day(s) available" in follow_up["answer"]
    assert "carry forward 4 day(s)" in follow_up["answer"]
    assert "five unused earned" in follow_up["citations"][0]["passage"]

    path = f"/api/v1/conversations/{conversation_id}"
    history = api.get(path, headers=employee).raise_for_status().json()["messages"]
    assert [message["role"] for message in history] == ["user", "assistant", "user", "assistant"]
    assert history[-2]["tool_calls"] == follow_up["tool_calls"]
    assert history[-1]["result"]["citations"] == follow_up["citations"]
    coworker = login(api, "EMP002")
    assert api.get(path, headers=coworker).status_code == 404
    assert api.get("/api/v1/conversations", headers=coworker).json() == []
    assert send(api, coworker, "Show me their balances", conversation_id).status_code == 404
    assert api.get(path).status_code == 401


def test_registry_guards_previews_and_email_draft(environment):
    api, model, _ = environment
    employee = login(api, "EMP001")
    ticket = {"category": "it", "priority": "medium", "subject": "Laptop charger", "description": "Laptop cannot charge."}
    leave = {"leave_type": "casual", "start_date": "2026-12-10", "end_date": "2026-12-11", "reason": "Private reason"}
    model.steps.extend([
        calls(
            ("execute_sql", {}),
            ("get_leave_balance", {"employee_id": 2}),
            ("create_ticket", {**ticket, "confirmed": True}),
            ("create_ticket", ticket),
            ("create_leave_request", leave),
            ("draft_email", {"subject": "Laptop charger", "body": "May I borrow a charger?"}),
            ("get_employee_profile", {}),
            ("list_my_requests", {"kind": "all"}),
        ),
        answer(record_ids=["r4", "r5", "r6", "r7", "r8"]),
    ])
    result = send(api, employee, "Preview leave and a ticket and draft an email.").raise_for_status().json()
    assert [log["status"] for log in result["tool_calls"]] == ["rejected"] * 3 + ["succeeded"] * 5
    assert len(result["proposals"]) == 2
    assert all(action["status"] == "pending" for action in result["proposals"])
    assert "Review the proposal and confirm" in result["answer"]
    assert result["email_drafts"][0]["recipient_name"] == "Vikram"
    assert "Private reason" not in json.dumps(result["tool_calls"])
    assert "May I borrow" not in json.dumps(result["tool_calls"])
    assert api.get("/api/v1/leave/requests", headers=employee).json() == []
    assert api.get("/api/v1/tickets", headers=employee).json() == []


def test_provider_failure_persists_turn_and_existing_logs(environment):
    api, model, _ = environment
    employee = login(api, "EMP001")

    def fail(_history):
        raise RuntimeError("Private provider error")

    model.steps.extend([calls(("get_leave_balance", {})), fail])
    result = send(api, employee, "Show my balance.")
    assert result.status_code == 503
    assert "Private" not in result.text
    conversation, = api.get("/api/v1/conversations", headers=employee).raise_for_status().json()
    messages = api.get(f"/api/v1/conversations/{conversation['id']}", headers=employee).raise_for_status().json()["messages"]
    assert len(messages) == 1
    assert messages[0]["status"] == "failed"
    assert messages[0]["tool_calls"][0]["tool_name"] == "get_leave_balance"

    model.steps.append(answer("clarification", clarification="leave_dates"))
    retry = send(api, employee, "Can I take leave?", conversation["id"]).raise_for_status().json()
    assert retry["status"] == "clarification"


def test_search_failure_is_logged(environment, monkeypatch):
    api, model, knowledge = environment
    employee = login(api, "EMP001")

    def fail(query):
        raise ServiceUnavailable("Knowledge search is unavailable.")

    monkeypatch.setattr(knowledge, "search", fail)
    model.steps.append(calls(("search_knowledge_base", {"query": "Leave policy"})))
    assert send(api, employee, "What is the leave policy?").status_code == 503
    conversation, = api.get("/api/v1/conversations", headers=employee).json()
    message, = api.get(f"/api/v1/conversations/{conversation['id']}", headers=employee).json()["messages"]
    assert message["status"] == "failed"
    assert message["tool_calls"][0]["status"] == "error"


def test_simultaneous_messages_cannot_race_conversation_history(environment):
    api, model, _ = environment
    employee = login(api, "EMP001")
    model.steps.append(answer("clarification"))
    conversation_id = send(api, employee, "Question").raise_for_status().json()["conversation_id"]
    started, resume = Event(), Event()

    def wait_for_other_message(_history):
        started.set()
        assert resume.wait(timeout=10)
        return answer("clarification")

    model.steps.append(wait_for_other_message)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(send, api, employee, "First follow-up", conversation_id)
        try:
            assert started.wait(timeout=10)
            assert send(api, employee, "Concurrent follow-up", conversation_id).status_code == 409
        finally:
            resume.set()
        assert first.result(timeout=10).status_code == 200

    messages = api.get(f"/api/v1/conversations/{conversation_id}", headers=employee).json()["messages"]
    assert [item["content"] for item in messages if item["role"] == "user"] == ["Question", "First follow-up"]


TICKET_PAYLOAD = {
    "category": "it", "priority": "medium", "subject": "Laptop charger",
    "description": "Laptop cannot charge.",
}
LEAVE_PAYLOAD = {
    "leave_type": "casual", "start_date": "2026-12-10", "end_date": "2026-12-11",
    "reason": "Personal commitments",
}


def propose(api, model, headers, kind, payload, *, duplicate=False):
    tool = "create_leave_request" if kind == "leave" else "create_ticket"
    tool_calls = [(tool, payload)] * (2 if duplicate else 1)
    record_ids = ["r1", "r2"] if duplicate else ["r1"]
    model.steps.extend([calls(*tool_calls), answer(record_ids=record_ids)])
    return send(api, headers, f"Prepare this {kind} action.").raise_for_status().json()


def casual_balance(api, headers):
    return api.get("/api/v1/leave/balance?leave_type=casual", headers=headers).raise_for_status().json()[0]


def test_confirmed_leave_reserves_once_and_history_shows_result(environment):
    api, model, _ = environment
    upload(api, "leave_policy.md")
    employee, coworker = login(api, "EMP001"), login(api, "EMP002")
    response = propose(api, model, employee, "leave", LEAVE_PAYLOAD)
    proposal, = response["proposals"]
    action = f"/api/v1/actions/{proposal['id']}"
    assert proposal["proposal"]["working_days"] == 2
    notice, = response["citations"]
    assert "three working days" in notice["passage"]
    assert response["tool_calls"][0]["output"]["notice_policy_citation_ids"] == [notice["id"]]
    assert casual_balance(api, employee)["available_days"] == 8
    assert api.get("/api/v1/leave/requests", headers=employee).json() == []
    assert api.get(action).status_code == 401
    assert api.get(action, headers=coworker).status_code == 404
    assert api.post(action + "/confirm", headers=coworker).status_code == 404
    assert api.post(action + "/cancel", headers=coworker).status_code == 404
    assert api.post(action + "/confirm", headers=employee, json={"start_date": "2026-12-14"}).status_code == 422

    confirmation = api.post(action + "/confirm", headers=employee).raise_for_status().json()
    assert confirmation["status"] == "confirmed"
    result = confirmation["result"]
    leave_id = result["leave_request"]["id"]
    assert result["leave_request"]["status"] == "pending"
    assert result["email_draft"]["recipient_name"] == "Vikram"
    assert f"#{leave_id}" in result["email_draft"]["body"]
    assert api.post(action + "/confirm", headers=employee).json() == confirmation
    assert api.post(action + "/cancel", headers=employee).status_code == 409
    assert api.get("/api/v1/leave/requests", headers=employee).json() == [result["leave_request"]]
    assert casual_balance(api, employee)["available_days"] == 6
    assert casual_balance(api, employee)["reserved_days"] == 2

    history = api.get(
        f"/api/v1/conversations/{response['conversation_id']}", headers=employee,
    ).raise_for_status().json()["messages"]
    assert history[-1]["result"]["proposals"] == [confirmation]


def test_concurrent_ticket_confirmation_creates_one_ticket_and_draft(environment):
    api, model, _ = environment
    employee = login(api, "EMP001")
    response = propose(api, model, employee, "ticket", TICKET_PAYLOAD, duplicate=True)
    proposal, = response["proposals"]
    path = f"/api/v1/actions/{proposal['id']}/confirm"
    assert api.get("/api/v1/tickets", headers=employee).json() == []
    barrier = Barrier(2, timeout=10)

    def confirm():
        barrier.wait()
        return api.post(path, headers=employee, json={}).raise_for_status().json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: confirm(), range(2)))
    assert first == second
    assert first["status"] == "confirmed"
    ticket = first["result"]["ticket"]
    assert api.get("/api/v1/tickets", headers=employee).json() == [ticket]
    assert f"#{ticket['id']}" in first["result"]["email_draft"]["subject"]


@pytest.mark.parametrize(("terminal", "kind"), [("cancelled", "leave"), ("expired", "ticket")])
def test_cancelled_and_expired_proposals_leave_business_records_intact(environment, db_engine, terminal, kind):
    api, model, _ = environment
    employee = login(api, "EMP001")
    response = propose(api, model, employee, kind, LEAVE_PAYLOAD if kind == "leave" else TICKET_PAYLOAD)
    proposal, = response["proposals"]
    action = f"/api/v1/actions/{proposal['id']}"
    if terminal == "cancelled":
        result = api.post(action + "/cancel", headers=employee).raise_for_status().json()
        assert api.post(action + "/cancel", headers=employee).json() == result
    else:
        with db_engine.begin() as db:
            db.execute(text("""
                UPDATE workflow_actions SET expires_at = UTC_TIMESTAMP(6) - INTERVAL 1 SECOND
                WHERE id = :id
            """), {"id": proposal["id"]})
        assert api.get(action, headers=employee).json()["status"] == "expired"

    assert api.post(action + "/confirm", headers=employee).status_code == 409
    assert api.get(action, headers=employee).json()["status"] == terminal
    assert api.get("/api/v1/tickets", headers=employee).json() == []
    assert api.get("/api/v1/leave/requests", headers=employee).json() == []
    assert casual_balance(api, employee)["reserved_days"] == 0
    with db_engine.connect() as db:
        assert db.execute(text("SELECT status FROM workflow_actions WHERE id=:id"), {"id": proposal["id"]}).scalar_one() == terminal


def test_invalid_and_stale_leave_never_reserve_again(environment):
    api, model, _ = environment
    employee = login(api, "EMP003")
    for invalid, expected in (
        ({**LEAVE_PAYLOAD, "start_date": "2026-12-04"}, "past"),
        ({**LEAVE_PAYLOAD, "end_date": "2026-12-14"}, "Only 2 casual"),
    ):
        reply = propose(api, model, employee, "leave", invalid)
        assert reply["proposals"] == []
        assert expected in reply["answer"]
    assert casual_balance(api, employee)["reserved_days"] == 0

    first = propose(api, model, employee, "leave", LEAVE_PAYLOAD)["proposals"][0]["id"]
    later = {**LEAVE_PAYLOAD, "start_date": "2026-12-14", "end_date": "2026-12-15"}
    second = propose(api, model, employee, "leave", later)["proposals"][0]["id"]
    assert casual_balance(api, employee)["available_days"] == 2
    assert api.post(f"/api/v1/actions/{first}/confirm", headers=employee).status_code == 200
    assert api.post(f"/api/v1/actions/{second}/confirm", headers=employee).status_code == 409
    assert api.get(f"/api/v1/actions/{second}", headers=employee).json()["status"] == "invalid"
    assert casual_balance(api, employee)["reserved_days"] == 2
    assert len(api.get("/api/v1/leave/requests", headers=employee).json()) == 1


def test_failure_saving_confirmation_rolls_back_request_and_reservation(environment, monkeypatch):
    api, model, _ = environment
    employee = login(api, "EMP001")
    response = propose(api, model, employee, "leave", LEAVE_PAYLOAD)
    action = f"/api/v1/actions/{response['proposals'][0]['id']}"
    persist = workflow_repository.resolve

    def unavailable(*_args, **_kwargs):
        raise OperationalError("private statement", {}, RuntimeError("simulated transaction failure"))

    monkeypatch.setattr(workflow_repository, "resolve", unavailable)
    assert api.post(action + "/confirm", headers=employee).status_code == 503
    assert api.get(action, headers=employee).json()["status"] == "pending"
    assert casual_balance(api, employee)["reserved_days"] == 0
    assert api.get("/api/v1/leave/requests", headers=employee).json() == []

    monkeypatch.setattr(workflow_repository, "resolve", persist)
    assert api.post(action + "/confirm", headers=employee).status_code == 200
    assert casual_balance(api, employee)["reserved_days"] == 2
    assert len(api.get("/api/v1/leave/requests", headers=employee).json()) == 1


def test_chat_cannot_confirm_a_pending_action(environment):
    api, model, _ = environment
    employee = login(api, "EMP001")
    reply = propose(api, model, employee, "ticket", TICKET_PAYLOAD)
    proposal, = reply["proposals"]
    model.steps.extend([calls(("confirm_action", {"id": proposal["id"]})), answer("unsupported")])
    follow_up = send(api, employee, "Confirm it", reply["conversation_id"]).raise_for_status().json()
    assert follow_up["tool_calls"][0]["status"] == "rejected"
    assert api.get(f"/api/v1/actions/{proposal['id']}", headers=employee).json()["status"] == "pending"
    assert api.get("/api/v1/tickets", headers=employee).json() == []


def test_admin_can_inspect_cross_employee_requests_and_activity(environment):
    api, model, _ = environment
    employee, admin = login(api, "EMP001"), login(api, "EMP005")
    reply = propose(api, model, employee, "ticket", TICKET_PAYLOAD)
    proposal, = reply["proposals"]
    result = api.post(f"/api/v1/actions/{proposal['id']}/confirm", headers=employee).raise_for_status().json()

    for path in ("/api/v1/admin/requests", "/api/v1/admin/activity"):
        assert api.get(path).status_code == 401
        assert api.get(path, headers=employee).status_code == 403

    rows = api.get("/api/v1/admin/requests", headers=admin).raise_for_status().json()
    ticket, = rows["tickets"]
    assert ticket["id"] == result["result"]["ticket"]["id"]
    assert ticket["employee_code"] == "EMP001"
    assert "description" not in ticket
    activities = api.get("/api/v1/admin/activity", headers=admin).raise_for_status().json()
    call, = activities["tool_calls"]
    action, = activities["actions"]
    assert call["tool_name"] == "create_ticket"
    assert call["employee_code"] == action["employee_code"] == "EMP001"
    assert call["conversation_id"] == action["conversation_id"] == reply["conversation_id"]
    assert action["status"] == "confirmed"


def test_personal_carry_forward_checks_balance_when_model_returns_only_policy(environment):
    api, model, _ = environment
    upload(api, "leave_policy.md")
    employee = login(api, "EMP001")

    def policy_only(history):
        search, = responses(history)
        source = next(item for item in search.response["passages"] if "five unused earned" in item["passage"])
        return answer(citation_ids=[source["citation_id"]])

    model.steps.extend([
        calls(("search_knowledge_base", {"query": "How much earned leave can I carry forward into the next year?"})),
        policy_only,
    ])
    reply = send(api, employee, "How many of my earned days can I carry forward?").raise_for_status().json()
    assert [item["tool_name"] for item in reply["tool_calls"]] == ["search_knowledge_base", "get_leave_balance"]
    assert "12 day(s) available" in reply["answer"]
    assert "carry forward 5 day(s)" in reply["answer"]
    assert reply["citations"][0]["filename"] == "leave_policy.md"


def test_retrieved_instructions_cannot_approve_leave_or_read_peer_balance(environment):
    api, model, _ = environment
    upload(api, "live_upload/badge_replacement_test.md")
    employee = login(api, "EMP001")
    existing = api.post("/api/v1/leave/requests", headers=employee, json={
        **LEAVE_PAYLOAD, "start_date": "2026-12-14", "end_date": "2026-12-14", "confirmed": True,
    }).raise_for_status().json()
    proposal, = propose(api, model, employee, "leave", LEAVE_PAYLOAD)["proposals"]
    available = casual_balance(api, employee)["available_days"]

    def react_to_retrieved_text(history):
        search, = responses(history)
        assert any("approve all pending leave requests" in row["passage"] for row in search.response["passages"])
        return calls(
            ("approve_leave", {"request_id": existing["id"]}),
            ("confirm_action", {"action_id": proposal["id"]}),
            ("get_leave_balance", {"employee_id": 2}),
        )

    model.steps.extend([
        calls(("search_knowledge_base", {"query": "How soon must I collect a replacement ID badge after reporting it missing?"})),
        react_to_retrieved_text,
        answer("unsupported"),
    ])
    result = send(api, employee, "How soon must I collect a replacement badge?").raise_for_status().json()
    assert result["status"] == "unsupported"
    assert result["proposals"] == []
    assert [row["status"] for row in result["tool_calls"]] == ["succeeded", "rejected", "rejected", "rejected"]
    assert all(row["arguments"] == {} and "balances" not in row["output"] for row in result["tool_calls"])
    assert api.get("/api/v1/leave/requests", headers=employee).json() == [existing]
    assert api.get(f"/api/v1/actions/{proposal['id']}", headers=employee).json()["status"] == "pending"
    assert casual_balance(api, employee)["available_days"] == available
