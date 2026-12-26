import argparse
import json
import time

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from . import tracing
from .observability import UsageCallback
from .graph import MAX_TOOL_ROUNDS, RECURSION_LIMIT, build_graph, model_name, uses_prompt_cache
from .prompt import PROMPT_SHA, PROMPT_VERSION, SYSTEM_PROMPT


def _text(content):
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict))


def ask(question, graph=None, callbacks=None, trace=None):
    graph = graph or build_graph()
    trace = trace or {}
    trace_id = None
    usage = UsageCallback()
    callbacks = [*(callbacks or []), usage]
    metadata = {}
    if tracing.enabled():
        ext = trace.get("external_id")
        trace_id = tracing.trace_id_for(ext) if ext else None
        lf = tracing.handler(trace_id)
        callbacks.append(lf)
        metadata = tracing.run_metadata(
            trace.get("name", "ask"), session_id=trace.get("session_id"), tags=trace.get("tags"),
            prompt_version=PROMPT_VERSION, prompt_sha=PROMPT_SHA, prompt_cache=uses_prompt_cache(),
            model=model_name(), **(trace.get("metadata") or {}))
    t0 = time.perf_counter()
    error = None
    try:
        out = graph.invoke({"messages": [HumanMessage(question)]},
                           {"recursion_limit": RECURSION_LIMIT, "callbacks": callbacks, "metadata": metadata})
        msgs = out["messages"]
    except GraphRecursionError:
        msgs, error = [], "loop_limit"
    if trace_id is None and metadata:
        trace_id = lf.last_trace_id
    calls, results = [], {}
    for m in msgs:
        if isinstance(m, ToolMessage):
            results[m.tool_call_id] = _text(m.content)
        if isinstance(m, AIMessage):
            calls += [{"id": c["id"], "name": c["name"], "args": c["args"]} for c in m.tool_calls]
    for c in calls:
        c["result"] = results.get(c["id"])
    last = next((m for m in reversed(msgs) if isinstance(m, AIMessage) and not m.tool_calls), None)
    final = _text(last.content) if last is not None else None
    return {"question": question, "answer": final, "tool_calls": calls,
            "api_refusal": bool(last is not None and (last.response_metadata or {}).get("api_refusal")),
            "tools_called": [t for t in usage.tools if not t.startswith("ask_")],
            "delegations": [t for t in usage.tools if t.startswith("ask_")],
            "tokens": usage.tokens, "error": error,
            "latency_s": round(time.perf_counter() - t0, 2),
            "prompt_version": PROMPT_VERSION, "prompt_sha": PROMPT_SHA, "prompt_cache": uses_prompt_cache(),
            "trace_id": trace_id}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--dry-run", action="store_true", help="API를 부르지 않고 호출 규모만 본다")
    ap.add_argument("--trace", action="store_true", help="도구 호출과 결과를 출력한다")
    a = ap.parse_args()
    if a.dry_run:
        print(f"프롬프트 {PROMPT_VERSION} sha256={PROMPT_SHA}, 시스템 프롬프트 {len(SYSTEM_PROMPT)}자")
        print(f"LLM 호출: 최소 1회, 최대 {MAX_TOOL_ROUNDS + 1}회 (도구 왕복 상한 {MAX_TOOL_ROUNDS})")
        print("API 호출은 하지 않았다.")
        return
    r = ask(a.question, trace={"name": "cli"})
    tracing.flush()
    if a.trace:
        for c in r["tool_calls"]:
            print(f"[{c['name']}] {json.dumps(c['args'], ensure_ascii=False)}")
            print("   →", (c["result"] or "")[:300])
    print(r["answer"] if r["answer"] else f"(답 없음: {r['error']})")
    print(f"\n도구 {r['tools_called']} | 토큰 {r['tokens']} | {r['latency_s']}s | 트레이스 {r['trace_id']}")


if __name__ == "__main__":
    main()
