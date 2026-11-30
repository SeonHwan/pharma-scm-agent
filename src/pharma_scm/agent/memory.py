"""대화 기억: 세션 기억(같은 대화의 이전 턴)과 장기 기억(사용자별 메모 문서).

- 세션 기억: LangGraph 체크포인터에 thread_id(=session_id) 단위로 메시지를 쌓음. LLM에 넣는 범위는 모드로 정함.
  - S0: 이번 턴만(기억 없음, 기준선)
  - S1: 이전 턴 전체(도구 결과 포함)
  - S2: 이전 턴이 K_RECENT를 넘으면 오래된 턴을 요약 하나로 바꿈. 최근 턴 중 도구 결과 원문은 직전 턴 것만 남김
- 장기 기억: 사용자별 자유 형식 메모 문서(줄 단위, 상한 MEMO_MAX_CHARS). 매 턴 시작 때 코드가 읽어
  시스템 프롬프트(캐시 표시) 뒤 별도 블록에 붙임. 쓰기는 update_memory 도구(한 줄 추가·삭제)만
- 데이터 값(재고 수치, 결품 상태)은 메모에 저장하지 않음. 도구가 코드로 거절
"""

import re
import threading
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

import time

from .graph import MAX_TOOL_ROUNDS, guard_refusal, make_llm
from .observability import UsageCallback
from .prompt import SYSTEM_PROMPT_MEMORY
from .tools import TOOLS

MODES = ("S0", "S1", "S2")
K_RECENT = 3  # S2에서 원문으로 남기는 이전 턴 수
MEMO_MAX_CHARS = 2000
MEMO_LINE_MAX = 200
SUMMARY_MODEL = "claude-haiku-5-5"
SUMMARY_MAX_TOKENS = 800
# prepare 1 step + agent→tools 한 번이 2 step + 마지막 agent 1 step
RECURSION_LIMIT = MAX_TOOL_ROUNDS * 2 + 2

MEMO_HEADER = ("## 사용자 메모\n(사용자가 알려 준 범위·선호이며 데이터가 아님. 수치·결품 상태는 반드시 도구로 조회)\n")
SUMMARY_HEADER = "## 이전 대화 요약(오래된 턴)\n"

# ---- 메모 줄 검사: 데이터 값이 든 줄은 거절 ----
_IDS = re.compile(r"SKU-\d{3}|SOP-\d{2}-\d|WH-[A-Z]{3}|SUP-\d{2}|\d{4}-\d{2}-\d{2}")
_PERIOD = re.compile(r"\d+\s*(?:일|주|개월|달|년)")
_STATUS = ("결품 중", "결품중", "단종 예정", "단종예정", "해소됨", "해소 됨", "기록 없음",
           "current", "resolved", "to be discontinued")
_DATA_NOUNS = ("재고", "수량", "발주량", "판매량", "주문량", "리드타임", "건수", "합계", "개수", "비율", "%")


def check_memo_line(line):
    """저장 가능하면 None, 아니면 거절 이유."""
    if not line or not line.strip():
        return "빈 줄"
    if "\n" in line.strip():
        return "한 줄만 저장할 수 있음"
    if len(line) > MEMO_LINE_MAX:
        return f"한 줄은 {MEMO_LINE_MAX}자 이하"
    low = line.lower()
    if any(s in low for s in _STATUS):
        return "결품 상태 같은 데이터 값은 저장하지 않음(도구로 조회)"
    rest = _PERIOD.sub(" ", _IDS.sub(" ", line))
    if re.search(r"\d{3,}", rest.replace(",", "")):
        return "수치 데이터 값은 저장하지 않음(도구로 조회)"
    if re.search(r"\d", rest) and any(n in line for n in _DATA_NOUNS):
        return "재고·수량 같은 데이터 값은 저장하지 않음(도구로 조회)"
    return None


class InMemoryMemoStore:
    """평가용 메모 저장소. 사용자별 문서 = 줄 목록."""

    def __init__(self):
        self._docs = {}
        self._lock = threading.Lock()

    def get(self, user_id):
        with self._lock:
            return "\n".join(self._docs.get(user_id, []))

    def add(self, user_id, line):
        line = line.strip()
        with self._lock:
            lines = self._docs.setdefault(user_id, [])
            if line in lines:
                return "이미 있음"
            if len("\n".join([*lines, line])) > MEMO_MAX_CHARS:
                return f"오류: 메모가 {MEMO_MAX_CHARS}자를 넘음. 지울 줄을 골라 remove한 뒤 다시 추가"
            lines.append(line)
        return "저장함"

    def remove(self, user_id, line):
        with self._lock:
            lines = self._docs.get(user_id, [])
            if line.strip() not in lines:
                return "오류: 그런 줄이 없음"
            lines.remove(line.strip())
        return "삭제함"

    def clear(self, user_id):
        with self._lock:
            self._docs.pop(user_id, None)


def make_update_memory(store):
    @tool
    def update_memory(action: str, line: str, config: RunnableConfig):
        """사용자 메모에 한 줄을 추가(action="add")하거나 같은 줄을 삭제(action="remove")한다.
        사용자가 기억을 요청하거나 앞으로 계속 적용할 범위·선호(예: 담당 창고, 담당 SKU)를 말할 때만 쓴다.
        재고 수치, 결품 상태 같은 데이터 값은 저장할 수 없다. 메모는 매 턴 시스템 프롬프트 뒤에 붙는다."""
        uid = ((config or {}).get("configurable") or {}).get("user_id")
        if not uid:
            return "오류: 사용자 식별 정보가 없어 메모를 쓸 수 없음"
        if action == "add":
            why = check_memo_line(line)
            return f"거절: {why}" if why else store.add(uid, line)
        if action == "remove":
            return store.remove(uid, line)
        return "오류: action은 add 또는 remove"

    return update_memory


# ---- 세션 기록을 턴으로 나누고 모드별로 LLM 입력을 만듦 ----
def split_turns(messages):
    """HumanMessage에서 시작하는 턴 목록. 앞에 Human이 없는 메시지는 버림."""
    turns = []
    for m in messages:
        if isinstance(m, HumanMessage):
            turns.append([m])
        elif turns:
            turns[-1].append(m)
    return turns


def final_ai(turn):
    return next((m for m in reversed(turn) if isinstance(m, AIMessage) and not m.tool_calls), None)


def _sanitize(turn):
    """도구 호출과 결과의 짝이 맞지 않는 메시지를 뺌(도구 왕복 상한으로 끝난 턴 등)."""
    done = {m.tool_call_id for m in turn if isinstance(m, ToolMessage)}
    keep, ok_ids = [], set()
    for m in turn:
        if isinstance(m, AIMessage) and m.tool_calls:
            ids = {c["id"] for c in m.tool_calls}
            if not ids <= done:
                continue
            ok_ids |= ids
        if isinstance(m, ToolMessage) and m.tool_call_id not in ok_ids:
            continue
        keep.append(m)
    return keep


def _qa_only(turn):
    f = final_ai(turn)
    return [turn[0]] + ([AIMessage(content=f.content)] if f is not None else [])


def context_messages(messages, mode):
    """LLM에 넣을 대화 메시지(시스템 블록 제외)."""
    turns = split_turns(messages)
    if not turns:
        return []
    *prior, cur = turns
    if mode == "S0":
        prior = []
    out = []
    for i, t in enumerate(prior):
        if mode == "S2" and i < len(prior) - 1:
            out += _qa_only(t)  # 직전 턴보다 오래된 턴은 질문과 답만
        else:
            out += _sanitize(t)
    return out + cur


def render_turns(turns):
    lines = []
    for t in turns:
        tools = [c["name"] for m in t if isinstance(m, AIMessage) for c in m.tool_calls]
        f = final_ai(t)
        lines.append(f"사용자: {_text(t[0].content)}")
        lines.append(f"사용한 도구: {', '.join(tools) if tools else '없음'}")
        lines.append(f"답: {_text(f.content) if f is not None else '(답 없음)'}")
    return "\n".join(lines)


def _text(content):
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict))


SUMMARY_PROMPT = """너는 제약 SCM 질의 대화의 오래된 턴을 요약한다. 이 요약은 다음 턴에서 대화 맥락으로 쓰인다.
반드시 남길 것:
- 사용자가 정한 조건과 범위(창고, 기간, 대상 SKU 목록, 앞으로 적용할 기준). 원문 표현 그대로.
- 각 턴의 질문 요지와 답의 결론(SKU 목록, 수치, 상태, 섹션 id)과 그 값을 얻은 도구.
버릴 것: 도구 결과 원문, 근거 설명, 인사.
기존 요약이 있으면 합쳐서 하나로 쓴다. 조건이 바뀌었으면 최신 조건을 쓰고 바뀌었다고 적는다.
한국어 개조식, 600자 이내."""


def make_summarizer(llm=None):
    """fn(prev_summary, turns_text) -> (summary, usage). 요약 호출의 토큰은 에이전트 토큰과 따로 셈."""
    if llm is None:
        from langchain_anthropic import ChatAnthropic

        make_llm()  # .env 로드와 키 확인
        llm = ChatAnthropic(model=SUMMARY_MODEL, max_tokens=SUMMARY_MAX_TOKENS, timeout=60, max_retries=2)

    def summarize(prev, turns_text):
        body = (f"<기존 요약>\n{prev}\n</기존 요약>\n\n" if prev else "") + f"<요약할 턴>\n{turns_text}\n</요약할 턴>"
        r = llm.invoke([SystemMessage(SUMMARY_PROMPT), HumanMessage(body)])
        u = getattr(r, "usage_metadata", None) or {}
        return _text(r.content).strip(), {"input": u.get("input_tokens", 0), "output": u.get("output_tokens", 0)}

    return summarize


class MemState(MessagesState):
    summary: str
    turn_summary_usage: dict  # 이번 턴에 요약 호출이 쓴 토큰(없으면 0)


def system_blocks(memo, summary, text=SYSTEM_PROMPT_MEMORY):
    """캐시 표시는 공통 시스템 프롬프트 끝에만. 사용자마다 다른 메모·요약은 그 뒤에 붙여 캐시를 함께 씀."""
    blocks = [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]
    if memo:
        blocks.append({"type": "text", "text": MEMO_HEADER + memo})
    if summary:
        blocks.append({"type": "text", "text": SUMMARY_HEADER + summary})
    return SystemMessage(blocks)


def build_memory_graph(mode, memo_store, llm=None, summarizer=None, checkpointer=None, tools=TOOLS,
                       system_prompt=SYSTEM_PROMPT_MEMORY, long_term=True):
    """long_term=False면 메모를 붙이지 않고 update_memory 도구도 주지 않음(세션 기억만 재는 실행)."""
    if mode not in MODES:
        raise ValueError(mode)
    llm = llm or make_llm()
    all_tools = [*tools, make_update_memory(memo_store)] if long_term else list(tools)
    bound = llm.bind_tools(all_tools)
    if mode == "S2" and summarizer is None:
        summarizer = make_summarizer()

    def prepare(state):
        upd = {"turn_summary_usage": {"input": 0, "output": 0, "calls": 0}}
        if mode != "S2":
            return upd
        turns = split_turns(state["messages"])
        prior = turns[:-1]
        if len(prior) <= K_RECENT:
            return upd
        old = prior[:-K_RECENT]
        summary, usage = summarizer(state.get("summary") or "", render_turns(old))
        upd["summary"] = summary
        upd["turn_summary_usage"] = {**usage, "calls": 1}
        upd["messages"] = [RemoveMessage(id=m.id) for t in old for m in t]
        return upd

    def agent(state, config: RunnableConfig):
        uid = (config.get("configurable") or {}).get("user_id")
        memo = memo_store.get(uid) if uid and long_term else ""
        system = system_blocks(memo, state.get("summary") or "", system_prompt)
        return {"messages": [guard_refusal(bound.invoke([system, *context_messages(state["messages"], mode)]))]}

    g = StateGraph(MemState)
    g.add_node("prepare", prepare)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(all_tools))
    g.add_edge(START, "prepare")
    g.add_edge("prepare", "agent")
    g.add_conditional_edges("agent", tools_condition)
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer)


def ask_turn(graph, question, session_id, user_id=None, callbacks=None):
    """세션의 한 턴. 반환 형식은 run.ask와 같고, 이번 턴의 도구 호출만 담음. summary_usage는 요약 호출 토큰."""
    usage = UsageCallback()
    cfg = {"configurable": {"thread_id": session_id, "user_id": user_id},
           "recursion_limit": RECURSION_LIMIT, "callbacks": [*(callbacks or []), usage]}
    t0 = time.perf_counter()
    error = None
    try:
        graph.invoke({"messages": [HumanMessage(question)]}, cfg)
    except GraphRecursionError:
        error = "loop_limit"
    state = graph.get_state(cfg).values
    turns = split_turns(state.get("messages", []))
    cur = turns[-1] if turns else []
    results = {m.tool_call_id: _text(m.content) for m in cur if isinstance(m, ToolMessage)}
    calls = [{"id": c["id"], "name": c["name"], "args": c["args"], "result": results.get(c["id"])}
             for m in cur if isinstance(m, AIMessage) for c in m.tool_calls]
    f = final_ai(cur) if error is None else None
    return {"question": question, "answer": _text(f.content) if f is not None else None,
            "api_refusal": bool(f is not None and (f.response_metadata or {}).get("api_refusal")),
            "tool_calls": calls, "tools_called": usage.tools, "tokens": usage.tokens, "error": error,
            "latency_s": round(time.perf_counter() - t0, 2),
            "summary_usage": state.get("turn_summary_usage") or {"input": 0, "output": 0, "calls": 0},
            "summary": state.get("summary") or ""}
