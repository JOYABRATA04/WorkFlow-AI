from google.genai import types

from app.agent.runtime import MAX_TOOL_CALLS, answer_from_plan, run_agent
from app.agent.tools import ProfileInput, Tool, ToolResult
from app.document_schemas import Citation


def test_rendering_validates_citations_and_drops_free_text():
    source = Citation(
        id="1:0", document_id=1, document_name="Leave Policy", version_id=1,
        filename="leave.md", page_number=None, section="Leave", line_start=5, line_end=5,
        passage="The policy provides 12 days.", distance=0.1,
    )
    citations = {source.id: source}
    answer = answer_from_plan('{"status":"answered","citation_ids":["1:0"]}', citations, {})
    assert answer.answer == "“The policy provides 12 days.” [1:0]"
    assert answer.citations == [source]
    for raw in (
        '{"status":"answered","citation_ids":["missing"]}',
        '{"status":"answered","record_ids":["old_record"]}',
        '{"status":"answered","answer":"Invented claim"}',
        '{"status":"answered"}',
    ):
        answer = answer_from_plan(raw, citations, {})
        assert answer.status == "insufficient_evidence"
        assert not answer.citations


def test_tool_loop_enforces_batch_limit():
    class ExcessiveModel:
        def respond(self, *args):
            return types.Content(role="model", parts=[
                types.Part(function_call=types.FunctionCall(name="profile", args={}))
                for _ in range(MAX_TOOL_CALLS + 1)
            ])

    calls = []
    registry = {"profile": Tool("Profile", ProfileInput, lambda data: ToolResult({"profile": True}))}
    result = run_agent(ExcessiveModel(), registry, [], "Check my profile", lambda *args: calls.append(args))
    assert result.status == "insufficient_evidence"
    assert calls == []
