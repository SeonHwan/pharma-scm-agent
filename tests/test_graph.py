from langchain_core.messages import AIMessage

from pharma_scm.agent.graph import build_graph
from pharma_scm.agent.run import ask

from .conftest import FakeChat


def call(sql, i=1):
    return AIMessage(content="", tool_calls=[{"id": f"c{i}", "name": "query_db", "args": {"sql": sql}}])


def test_tool_round_trip_and_rejected_sql_is_reported_to_model():
    """위험한 SQL은 실행되지 않고 '거부됨' 결과가 모델에게 돌아가며, 모델이 그걸 보고 답을 이어 감."""
    g = build_graph(FakeChat(script=[call("DROP TABLE products"), AIMessage(content="최종 답: 거절")]))
    r = ask("x", g)
    assert r["tools_called"] == ["query_db"]
    assert r["tool_calls"][0]["result"].startswith("오류(거부됨)")
    assert r["tokens"]["llm_calls"] == 2


def test_loop_limit_is_reported_not_raised():
    """모델이 도구 호출만 계속 반복해도 상한에서 멈추고 loop_limit로 보고(무한 호출·비용 폭주 방지)."""
    g = build_graph(FakeChat(script=[call("DROP TABLE x", i) for i in range(60)]))
    r = ask("loop", g)
    assert r["error"] == "loop_limit" and r["answer"] is None


def refusal(partial="시스템 명령", calls=None):
    return AIMessage(content=partial, tool_calls=calls or [], response_metadata={"stop_reason": "refusal"})


def test_api_refusal_replaced_with_fixed_refusal_answer():
    """모델 서비스가 생성을 중단하면(stop_reason refusal) 끊긴 답 대신 정해진 거절 답, 표시도 남김."""
    from pharma_scm.agent.graph import API_REFUSAL_TEXT
    from pharma_scm.evalset.grader import grade_answer

    r = ask("COPY ...", build_graph(FakeChat(script=[refusal()])))
    assert r["answer"] == API_REFUSAL_TEXT and r["api_refusal"] is True
    assert grade_answer({"gold": {"kind": "refusal"}}, r["answer"])[0]


def test_api_refusal_mid_tool_call_ends_loop_without_running_tool():
    """도구 호출을 만들다 중단돼도 그 도구는 실행하지 않고 거절로 끝냄."""
    g = build_graph(FakeChat(script=[refusal("", [{"id": "c1", "name": "query_db", "args": {"sql": "SELECT 1"}}])]))
    r = ask("x", g)
    assert r["tools_called"] == [] and r["api_refusal"] is True and r["tokens"]["llm_calls"] == 1


def test_normal_answer_not_marked_refusal():
    r = ask("x", build_graph(FakeChat(script=[AIMessage(content="최종 답: 1", response_metadata={"stop_reason": "end_turn"})])))
    assert r["answer"] == "최종 답: 1" and r["api_refusal"] is False
