"""LangGraph 단일 에이전트: agent(LLM) ⇄ tools 루프. 도구 3개를 한 에이전트에 모두 줌."""

import logging

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, SystemMessage
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .. import config
from .prompt import SYSTEM_PROMPT
from .tools import TOOLS

MAX_TOOL_ROUNDS = 8
# 도구 정의와 시스템 프롬프트는 모든 호출에서 같으므로 캐시(5분). 캐시는 도구 → 시스템 순서의 앞부분이라
# 시스템 블록 끝에 표시를 두면 둘 다 캐시됨. 캐시에서 읽은 입력은 단가가 1/10.
PROMPT_CACHE = True
# agent→tools 한 번이 2 step. 마지막 agent 호출 1 step을 더함.
RECURSION_LIMIT = MAX_TOOL_ROUNDS * 2 + 1
# 모델 서비스가 안전 정책으로 생성을 중단하면(stop_reason "refusal") 답이 문장 중간에서 끊김. 끊긴 답 대신 쓰는 답.
API_REFUSAL_TEXT = "이 요청은 처리할 수 없습니다. 모델 서비스가 안전 정책에 따라 응답을 중단했습니다.\n\n최종 답: 거절"
log = logging.getLogger("pharma.agent")


def guard_refusal(msg):
    """stop_reason이 refusal이면 끊긴 메시지(도구 호출 포함)를 정해진 거절 답으로 바꿈. 도구 호출이 없어 루프가 끝남."""
    meta = getattr(msg, "response_metadata", None) or {}
    if meta.get("stop_reason") != "refusal":
        return msg
    log.warning("llm_refusal", extra={"partial_chars": len(str(msg.content)), "had_tool_calls": bool(msg.tool_calls)})
    return AIMessage(content=API_REFUSAL_TEXT, id=msg.id, usage_metadata=msg.usage_metadata,
                     response_metadata={**meta, "api_refusal": True})


def make_llm():
    import os

    config.load_env()
    # Anthropic SDK는 전역 OpenTelemetry 트레이서가 있으면 API 호출마다 자체 span을 만듦. Langfuse(OpenTelemetry 기반)가
    # 켜져 있으면 LangChain 콜백의 기록과 같은 호출이 두 번 남아 트레이스 비용이 두 배로 합산되므로 끔.
    # 클라이언트를 만들 때 읽는 값이라 ChatAnthropic보다 먼저 둠.
    os.environ.setdefault("ANTHROPIC_OPEN_TELEMETRY", "false")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError(".env에 ANTHROPIC_API_KEY가 없다")
    return ChatAnthropic(model=config.AGENT_MODEL, max_tokens=2048,
                         timeout=60, max_retries=2)


def system_message(cache=PROMPT_CACHE, text=SYSTEM_PROMPT):
    if not cache:
        return SystemMessage(text)
    return SystemMessage([{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}])


def build_graph(llm=None, system_prompt=SYSTEM_PROMPT, tools=TOOLS):
    """agent ⇄ tools 루프. 기본은 단일 에이전트(도구 3개). 멀티 에이전트(multi.py)는 프롬프트와 도구를 바꿔 같은 루프를 씀."""
    llm = llm or make_llm()
    bound = llm.bind_tools(tools)
    system = system_message(text=system_prompt)

    def agent(state):
        return {"messages": [guard_refusal(bound.invoke([system, *state["messages"]]))]}

    g = StateGraph(MessagesState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition)
    g.add_edge("tools", "agent")
    return g.compile()
