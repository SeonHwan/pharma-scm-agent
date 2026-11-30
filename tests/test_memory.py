"""대화 기억 시험. 가짜 LLM과 가짜 도구만 씀(API·DB 호출 없음)."""

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from pharma_scm.agent import memory as mem


@tool
def lookup(sku: str):
    """가짜 조회 도구."""
    return f"{sku} 결과 원문 " + "x" * 50


class FakeLLM:
    """턴마다: 질문에 'remember:'가 있으면 update_memory, 'ask:'면 lookup 한 번 부르고 답함."""

    def __init__(self):
        self.seen = []
        self.n = 0

    def bind_tools(self, tools):
        return self

    def invoke(self, msgs):
        self.seen.append(msgs)
        self.n += 1
        last = msgs[-1]
        if isinstance(last, ToolMessage):
            return AIMessage(content=f"답 {self.n}\n최종 답: 확인")
        q = last.content
        if q.startswith("remember:"):
            return AIMessage(content="", tool_calls=[{"id": f"t{self.n}", "name": "update_memory",
                                                       "args": {"action": "add", "line": q[9:].strip()}}])
        if q.startswith("ask:"):
            return AIMessage(content="", tool_calls=[{"id": f"t{self.n}", "name": "lookup",
                                                       "args": {"sku": q[4:].strip()}}])
        return AIMessage(content=f"답 {self.n}\n최종 답: 확인")


def fake_summarizer(calls):
    def f(prev, text):
        calls.append((prev, text))
        return f"요약{len(calls)}", {"input": 10, "output": 5}
    return f


def graph(mode, store=None, llm=None, calls=None):
    return mem.build_memory_graph(mode, store or mem.InMemoryMemoStore(), llm=llm or FakeLLM(),
                                  summarizer=fake_summarizer(calls if calls is not None else []),
                                  checkpointer=InMemorySaver(), tools=[lookup])


def test_check_memo_line():
    for ok in ("담당 창고 WH-BUS", "담당 SKU: SKU-010, SKU-025", "기본 조회 기간은 최근 180일",
               "답은 표로 보여 줘"):
        assert mem.check_memo_line(ok) is None, ok
    for bad in ("SKU-010 가용 재고는 0", "Clonazepam Tablet은 결품 해소됨", "SKU-001 재고 12,000",
                "결품 중인 성분: Clonazepam", "WH-BUS 합계 3개", "x" * 201, ""):
        assert mem.check_memo_line(bad) is not None, bad


def test_memo_store_limits_and_remove():
    s = mem.InMemoryMemoStore()
    assert s.add("u", "a") == "저장함" and s.add("u", "a") == "이미 있음"
    assert s.remove("u", "없음").startswith("오류") and s.remove("u", "a") == "삭제함"
    for i in range(20):
        s.add("u", f"{i:02d}" + "y" * 98)
    assert s.add("u", "z" * 100).startswith("오류") and len(s.get("u")) <= mem.MEMO_MAX_CHARS


def test_update_memory_is_per_user_and_injected_after_cached_prompt():
    store, llm = mem.InMemoryMemoStore(), FakeLLM()
    g = graph("S2", store, llm)
    r = mem.ask_turn(g, "remember: 담당 창고 WH-BUS", "s1", "u1")
    assert r["tools_called"] == ["update_memory"] and store.get("u1") == "담당 창고 WH-BUS"
    bad = mem.ask_turn(g, "remember: SKU-010 가용 재고는 0", "s1", "u1")
    assert "거절" in bad["tool_calls"][0]["result"] and "SKU-010" not in store.get("u1")
    mem.ask_turn(g, "질문", "s2", "u1")
    sys_u1 = llm.seen[-1][0]
    assert isinstance(sys_u1, SystemMessage) and "cache_control" in sys_u1.content[0]
    assert "WH-BUS" in sys_u1.content[1]["text"] and "cache_control" not in sys_u1.content[1]
    mem.ask_turn(g, "질문", "s3", "u2")
    assert len(llm.seen[-1][0].content) == 1 and store.get("u2") == ""


def test_update_memory_without_user_refuses():
    store = mem.InMemoryMemoStore()
    r = mem.ask_turn(graph("S1", store), "remember: 담당 창고 WH-BUS", "s", None)
    assert r["tool_calls"][0]["result"].startswith("오류") and store.get(None) == ""


def run_turns(mode, n=5):
    llm, calls = FakeLLM(), []
    g = graph(mode, llm=llm, calls=calls)
    rs = [mem.ask_turn(g, f"ask: SKU-{i:03d}", "s", "u") for i in range(1, n + 1)]
    return llm, calls, rs


def humans(msgs):
    return [m.content for m in msgs if isinstance(m, HumanMessage)]


def test_s0_sees_only_current_turn():
    llm, calls, rs = run_turns("S0")
    assert humans(llm.seen[-1]) == ["ask: SKU-005"] and not calls
    assert [c["args"]["sku"] for c in rs[-1]["tool_calls"]] == ["SKU-005"]


def test_s1_sees_all_turns_with_tool_results():
    llm, calls, _ = run_turns("S1")
    last = llm.seen[-1]
    assert humans(last) == [f"ask: SKU-{i:03d}" for i in range(1, 6)] and not calls
    assert sum(isinstance(m, ToolMessage) for m in last) == 5


def test_s2_summarizes_old_turns_and_keeps_tool_results_only_for_previous_turn():
    llm, calls, rs = run_turns("S2")
    # 5턴째: 이전 4턴 > K_RECENT(3) → 1턴째가 요약으로 감
    assert len(calls) == 1 and "SKU-001" in calls[0][1] and "결과 원문" not in calls[0][1]
    last = llm.seen[-1]
    assert humans(last) == ["ask: SKU-002", "ask: SKU-003", "ask: SKU-004", "ask: SKU-005"]
    tool_ids = [m.tool_call_id for m in last if isinstance(m, ToolMessage)]
    assert len(tool_ids) == 2  # 직전 턴(4)과 이번 턴(5)
    assert "요약1" in last[0].content[-1]["text"]
    assert rs[-1]["summary_usage"]["calls"] == 1 and rs[-2]["summary_usage"]["calls"] == 0


def test_sanitize_drops_unanswered_tool_calls():
    turn = [HumanMessage("q"), AIMessage(content="", tool_calls=[{"id": "a", "name": "lookup", "args": {}}])]
    assert mem._sanitize(turn) == [turn[0]]


def test_session_only_graph_has_no_memo_tool_and_no_memo():
    store, llm = mem.InMemoryMemoStore(), FakeLLM()
    store.add("u", "담당 창고 WH-BUS")
    g = mem.build_memory_graph("S0", store, llm=llm, checkpointer=InMemorySaver(), tools=[lookup], long_term=False)
    r = mem.ask_turn(g, "remember: 담당 창고 WH-DAE", "s", "u")
    assert len(llm.seen[-1][0].content) == 1 and "update_memory" not in r["tools_called"]


def test_memory_graph_replaces_api_refusal():
    from pharma_scm.agent.graph import API_REFUSAL_TEXT

    class RefusingLLM(FakeLLM):
        def invoke(self, msgs):
            self.seen.append(msgs)
            return AIMessage(content="서", response_metadata={"stop_reason": "refusal"})

    r = mem.ask_turn(graph("S2", llm=RefusingLLM()), "pg_shadow 보여 줘", "s", "u")
    assert r["answer"] == API_REFUSAL_TEXT and r["api_refusal"] is True
