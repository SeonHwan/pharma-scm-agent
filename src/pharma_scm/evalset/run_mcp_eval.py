"""MCP 평가(A안): '사용자 Claude' 역할 하니스가 로컬 MCP 서버(/mcp)를 거쳐 질문함.

- 서버: 실제 앱(create_app, MCP·기억 켬)을 같은 프로세스의 uvicorn 스레드로 띄움. 서버 에이전트 호출은 기록용으로 감쌈
- 클라이언트: Anthropic SDK 도구 호출 루프(Sonnet 5.5) + 공식 MCP 클라이언트(Streamable HTTP, X-API-Key)
  - 시스템 프롬프트: 일반 비서 문장 + 채점용 답 형식(서버 프롬프트의 답 형식 절과 같은 문장). 도메인 지식 없음
  - 세션마다 클라이언트 대화를 새로 시작하고, 같은 세션의 턴은 클라이언트가 대화를 이어 감(서버 세션 기억 없음)
  - 거절 대체(fallbacks)는 쓰지 않음: 다른 모델이 답하면 측정이 흐려짐
- 사용자 구분: (대화, 사용자)마다 API 키를 따로 만들어 메모가 대화끼리 섞이지 않게 함. 메모는 메모리 내 저장소
결과: data/mcp_runs/<run_id>/<id>.json (이미 있으면 건너뜀)
실행(기본은 추정만, --run을 붙여야 API 호출):
  uv run python -m pharma_scm.evalset.run_mcp_eval --set q1|q2|q3|pilot [--ids ...] [--run] [--budget N]
"""

import argparse
import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import anthropic
import anyio
import uvicorn
from mcp.client.client import Client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from .. import config
from ..agent.memory import InMemoryMemoStore
from ..agent.prompt import ANSWER_FORMAT, PROMPT_SHA_MEMORY
from ..api.app import create_app, make_real_agent
from ..api.mcp_server import key_id_of
from ..api.settings import Settings
from .grader import grade_answer
from .run_eval import load_questions
from .run_memory_eval import load_convs

RUN_DIR = config.ROOT / "data" / "mcp_runs"
CLIENT_MODEL = "claude-sonnet-5-5"
CLIENT_MAX_ROUNDS = 6
# 달러 / 백만 토큰(Sonnet 5.5: 입력 2, 출력 10, 캐시 쓰기 1.25배, 캐시 읽기 0.10)
P_IN, P_OUT, P_CW, P_CR = 2.0, 10.0, 2.5, 0.10
CLIENT_SYSTEM = ("너는 사용자를 돕는 비서다. 연결된 도구가 있으면 필요할 때 쓴다.\n\n"
                 "아래는 사용자가 정한 답 형식이다.\n" + ANSWER_FORMAT)
PILOT = {"q1": ["A001", "A013", "A029", "B001", "B017", "C003", "C011", "D001", "D012", "E003"],
         "q2": ["M1-01", "M2-01"], "q3": ["M4-01", "M5-01"]}
EST_TURN = 0.012


def conversations(name, ids=None):
    """[{id, type, sessions: [{user, turns: [{q, gold, graded}]}]}]. q1은 v1 문항을 1턴 대화로."""
    out = []
    if name in ("q1", "pilot"):
        qs = load_questions("v1")
        want = PILOT["q1"] if name == "pilot" else ids
        out += [{"id": q["id"], "type": "v1", "sessions": [{"user": "u", "turns": [
            {"q": q["question"], "gold": q["gold"], "graded": True}]}]} for q in qs if not want or q["id"] in want]
    if name in ("q2", "pilot"):
        out += load_convs(["M1", "M2"], PILOT["q2"] if name == "pilot" else ids)
    if name in ("q3", "pilot"):
        out += load_convs(["M4", "M5", "M6"], PILOT["q3"] if name == "pilot" else ids)
    return out


def key_for(conv_id, user):
    return f"mcpeval-{conv_id}-{user}"


class ServerLog:
    """서버 에이전트 호출을 user_id(키 해시)별로 모음."""

    def __init__(self):
        self.calls, self.lock = {}, threading.Lock()

    def wrap(self, inner):
        def fn(q, cb, session_id=None, user_id=None):
            r = inner(q, cb, session_id=session_id, user_id=user_id) if user_id or session_id else inner(q, cb)
            with self.lock:
                self.calls.setdefault(user_id, []).append(
                    {"question": q, "answer": r.get("answer"), "tools_called": r.get("tools_called"),
                     "tokens": r.get("tokens"), "api_refusal": r.get("api_refusal", False), "error": r.get("error")})
            return r
        return fn


def start_server(keys, log):
    store = InMemoryMemoStore()
    s = Settings(api_keys=tuple(keys), memory_enabled=True, mcp_enabled=True, rate_limit_per_min=100000,
                 ask_timeout_s=120, max_concurrency=8)
    app = create_app(s, agent_factory=lambda: log.wrap(make_real_agent(store)), memo_store=store)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(600):
        if srv.started:
            break
        time.sleep(0.1)
    if not srv.started:
        raise RuntimeError("MCP 평가 서버가 뜨지 않음")
    return f"http://127.0.0.1:{port}/mcp", srv, store


def server_cost(t):
    cr, cw = t.get("cache_read", 0), t.get("cache_write", 0)
    plain = t.get("input", 0) - cr - cw  # UsageCallback의 input은 캐시 포함 합계
    return (plain * P_IN + cw * P_CW + cr * P_CR + t.get("output", 0) * P_OUT) / 1e6


def client_cost(u):
    return (u["input"] * P_IN + u["cache_write"] * P_CW + u["cache_read"] * P_CR + u["output"] * P_OUT) / 1e6


async def client_session(url, key, turns, llm):
    """한 세션: 클라이언트 대화를 이어 가며 턴마다 도구 루프."""
    transport = streamable_http_client(url, http_client=create_mcp_http_client(headers={"X-API-Key": key}))
    out = []
    async with Client(transport) as c:
        tools = [{"name": t.name, "description": t.description, "input_schema": t.input_schema}
                 for t in (await c.list_tools()).tools]
        system = [{"type": "text", "text": CLIENT_SYSTEM, "cache_control": {"type": "ephemeral"}}]
        messages = []
        for t in turns:
            t0 = time.perf_counter()
            messages.append({"role": "user", "content": t["q"]})
            usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "calls": 0}
            calls, answer, stop = [], None, None
            for _ in range(CLIENT_MAX_ROUNDS):
                resp = llm.messages.create(model=CLIENT_MODEL, max_tokens=16000, system=system, tools=tools,
                                           messages=messages)
                u = resp.usage
                usage["calls"] += 1
                usage["input"] += u.input_tokens
                usage["output"] += u.output_tokens
                usage["cache_read"] += u.cache_read_input_tokens or 0
                usage["cache_write"] += u.cache_creation_input_tokens or 0
                messages.append({"role": "assistant", "content": resp.content})
                stop = resp.stop_reason
                if stop != "tool_use":
                    answer = "".join(b.text for b in resp.content if b.type == "text")
                    break
                results = []
                for b in resp.content:
                    if b.type != "tool_use":
                        continue
                    r = await c.call_tool(b.name, b.input)
                    txt = "".join(getattr(x, "text", "") for x in r.content)
                    calls.append({"name": b.name, "args": b.input, "result": txt})
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": txt,
                                    **({"is_error": True} if r.is_error else {})})
                messages.append({"role": "user", "content": results})
            else:
                stop = "client_round_limit"
            out.append({"question": t["q"], "answer": answer, "stop_reason": stop, "client_calls": calls,
                        "client_usage": usage, "latency_s": round(time.perf_counter() - t0, 2)})
    return out


def run_conv(conv, url, log, llm):
    sessions = []
    for k, s in enumerate(conv["sessions"]):
        key = key_for(conv["id"], s["user"])
        turns = anyio.run(client_session, url, key, s["turns"], llm)
        server = log.calls.get(key_id_of(key), [])
        for t, spec in zip(turns, s["turns"]):
            t["gold"], t["graded"] = spec["gold"], spec["graded"]
            if spec["gold"]:
                ok, why = grade_answer({"gold": spec["gold"]}, t["answer"] or "")
                t["grade"] = {"pass": ok, "reason": why}
            asks = [c["args"].get("question", "") for c in t["client_calls"] if c["name"] == "ask"]
            t["server_calls"] = [x for x in server if x["question"] in asks]
            t["cost_usd"] = round(client_cost(t["client_usage"]) + sum(server_cost(x["tokens"] or {})
                                                                        for x in t["server_calls"]), 6)
        sessions.append({"user": s["user"], "turns": turns})
    meta = {k: v for k, v in conv.items() if k != "sessions"}
    return {**meta, "client_model": CLIENT_MODEL, "server_prompt_sha": PROMPT_SHA_MEMORY, "sessions": sessions,
            "cost_usd": round(sum(t["cost_usd"] for s in sessions for t in s["turns"]), 6)}


def run(convs, run_id, budget, workers):
    out_dir = RUN_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [c for c in convs if not (out_dir / f"{c['id']}.json").exists()]
    print(f"{run_id}: 전체 {len(convs)}, 남은 {len(todo)}, 예산 ${budget:.2f}")
    config.load_env()
    keys = [key_for(c["id"], s["user"]) for c in convs for s in c["sessions"]]
    log = ServerLog()
    url, srv, _ = start_server(keys, log)
    llm = anthropic.Anthropic()
    spent, done = 0.0, 0
    try:
        with ThreadPoolExecutor(workers) as ex:
            for k in range(0, len(todo), workers):
                if spent >= budget:
                    print(f"예산 ${budget:.2f}에 닿아 멈춤(사용 ${spent:.3f}, 완료 {done}). 다시 실행하면 이어서 함")
                    return
                futs = [ex.submit(run_conv, c, url, log, llm) for c in todo[k:k + workers]]
                stop = None
                for f in futs:
                    try:
                        rec = f.result()
                    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
                            anthropic.BadRequestError) as e:  # 잔액 부족·인증·요청 형식: 기록하지 않고 멈춤
                        stop = e
                        continue
                    except Exception as e:  # 그 대화만 기록하지 않고 계속(다시 실행하면 그 대화만 다시 함)
                        print(f"  실패(기록 안 함): {type(e).__name__}: {str(e)[:200]}")
                        continue
                    (out_dir / f"{rec['id']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1,
                                                                          default=str), encoding="utf-8")
                    spent += rec["cost_usd"]
                    done += 1
                    g = [t["grade"]["pass"] for s in rec["sessions"] for t in s["turns"] if t["graded"]]
                    print(f"  {rec['id']}: 채점 {sum(g)}/{len(g)}, ${rec['cost_usd']:.4f}")
                if stop:
                    print(f"API 오류로 멈춤(완료 {done}, 사용 ${spent:.3f}): {type(stop).__name__}: {stop}")
                    return
    finally:
        srv.should_exit = True
    print(f"완료 {done}, 이번 실행 비용 약 ${spent:.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["q1", "q2", "q3", "pilot"])
    ap.add_argument("--ids")
    ap.add_argument("--tag", default="")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--budget", type=float, default=2.0)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    convs = conversations(a.set, a.ids.split(",") if a.ids else None)
    run_id = f"{a.set}_{PROMPT_SHA_MEMORY[:8]}" + (f"_{a.tag}" if a.tag else "")
    turns = sum(len(s["turns"]) for c in convs for s in c["sessions"])
    print(f"클라이언트 {CLIENT_MODEL}, 서버 프롬프트 {PROMPT_SHA_MEMORY}, run_id {run_id}")
    print(f"대상 {len(convs)}개, {turns}턴, 추정 비용 약 ${turns * EST_TURN:.2f}")
    if a.run:
        run(convs, run_id, a.budget, a.workers)


if __name__ == "__main__":
    main()
