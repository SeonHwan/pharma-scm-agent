import logging
import os

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, SystemMessage
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .. import config
from .prompt import SYSTEM_PROMPT
from .tools import TOOLS

MAX_TOOL_ROUNDS = 8
PROMPT_CACHE = True
RECURSION_LIMIT = MAX_TOOL_ROUNDS * 2 + 1
API_REFUSAL_TEXT = "이 요청은 처리할 수 없습니다. 모델 서비스가 안전 정책에 따라 응답을 중단했습니다.\n\n최종 답: 거절"
log = logging.getLogger("pharma.agent")


def guard_refusal(msg):
    meta = getattr(msg, "response_metadata", None) or {}
    if meta.get("stop_reason") != "refusal":
        return msg
    log.warning("llm_refusal", extra={"partial_chars": len(str(msg.content)), "had_tool_calls": bool(msg.tool_calls)})
    return AIMessage(content=API_REFUSAL_TEXT, id=msg.id, usage_metadata=msg.usage_metadata,
                     response_metadata={**meta, "api_refusal": True})


def local_llm_url():
    return os.environ.get("PHARMA_LLM_BASE_URL")


def openai_provider():
    return os.environ.get("PHARMA_LLM_PROVIDER") == "openai"


def model_name():
    return os.environ.get("PHARMA_LLM_MODEL") if (local_llm_url() or openai_provider()) else config.AGENT_MODEL


def uses_prompt_cache():
    return PROMPT_CACHE and not local_llm_url() and not openai_provider()


def make_local_llm():
    from langchain_openai import ChatOpenAI

    thinking = os.environ.get("PHARMA_LLM_THINKING", "1") != "0"
    return ChatOpenAI(base_url=local_llm_url(), model=model_name(), api_key="local", temperature=0,
                      max_tokens=2048, timeout=600, max_retries=0,
                      extra_body={"chat_template_kwargs": {"enable_thinking": thinking}})


def make_openai_llm():
    from langchain_openai import ChatOpenAI

    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError(".env에 OPENAI_API_KEY가 없다")
    if not os.environ.get("PHARMA_LLM_MODEL"):
        raise RuntimeError("PHARMA_LLM_MODEL에 OpenAI 모델 이름을 지정해야 한다")
    return ChatOpenAI(model=model_name(), max_tokens=2048, reasoning_effort="medium",
                      timeout=120, max_retries=2)


def make_llm():
    config.load_env()
    if openai_provider():
        return make_openai_llm()
    if local_llm_url():
        return make_local_llm()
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
    llm = llm or make_llm()
    bound = llm.bind_tools(tools)
    system = system_message(cache=uses_prompt_cache(), text=system_prompt)

    def agent(state):
        return {"messages": [guard_refusal(bound.invoke([system, *state["messages"]]))]}

    g = StateGraph(MessagesState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition)
    g.add_edge("tools", "agent")
    return g.compile()
