import argparse
import json
import os
import socket
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import shutil
import subprocess
from pathlib import Path

import uvicorn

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
CLIENT_MAX_TURNS = 6
CLAUDE = shutil.which("claude") or "claude"
SERVER = "pharma"
TOOL_PREFIX = f"mcp__{SERVER}__"
WORK_DIR = Path(tempfile.gettempdir()) / "pharma-mcp-eval"
CLIENT_AUTH = {"mode": "api"}
MCP_CONFIG_LOCK = threading.Lock()
P_IN, P_OUT, P_CW, P_CR = 2.0, 10.0, 2.5, 0.10
CLIENT_APPEND = "아래는 사용자가 정한 답 형식이다.\n" + ANSWER_FORMAT
PILOT = {"q1": ["A001", "A013", "A029", "B001", "B017", "C003", "C011", "D001", "D012", "E003"],
         "q2": ["M1-01", "M2-01"], "q3": ["M4-01", "M5-01"]}
EST_SERVER_TURN = 0.006
EST_TURN = 0.041


def conversations(name, ids=None):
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


class StopRun(Exception):
    pass


def claude_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "MCP_"))}
    if CLIENT_AUTH["mode"] == "subscription":
        env.pop("ANTHROPIC_API_KEY", None)
        env.pop("ANTHROPIC_AUTH_TOKEN", None)
    return env


def claude(args, cwd, stdin=None, timeout=600):
    return subprocess.run([CLAUDE, *args], cwd=cwd, env=claude_env(), input=stdin, capture_output=True,
                          text=True, timeout=timeout)


def mcp_add(folder, url, key):
    with MCP_CONFIG_LOCK:
        r = claude(["mcp", "add", "--transport", "http", SERVER, url, "--header", f"X-API-Key: {key}"], folder,
                   timeout=60)
    if r.returncode:
        raise RuntimeError(f"claude mcp add 실패: {(r.stderr or r.stdout)[:200]}")


def mcp_remove(folder):
    with MCP_CONFIG_LOCK:
        claude(["mcp", "remove", SERVER, "-s", "local"], folder, timeout=60)


def block_text(content):
    if isinstance(content, str):
        return content
    return "".join(x.get("text", "") for x in content or [] if isinstance(x, dict))


def ask_turn(folder, question, session_id):
    args = ["-p", "--output-format", "stream-json", "--verbose", "--model", CLIENT_MODEL,
            "--append-system-prompt", CLIENT_APPEND, "--allowedTools", f"mcp__{SERVER}",
            "--max-turns", str(CLIENT_MAX_TURNS)]
    if session_id:
        args += ["--resume", session_id]
    t0 = time.perf_counter()
    r = claude(args, folder, stdin=question)
    events = []
    for line in r.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    res = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if res is None:
        raise RuntimeError(f"claude -p 결과 없음(종료 코드 {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    text = str(res.get("result") or "")
    if res.get("is_error") and (res.get("api_error_status") in (401, 402, 403)
                                or any(w in text.lower() for w in ("credit balance", "invalid api key"))):
        raise StopRun(text[:200])
    if res.get("is_error") and (res.get("api_error_status") == 429
                                or any(w in text.lower() for w in ("usage limit", "limit reached", "hit your limit"))):
        raise StopRun(text[:200])
    calls, by_id = [], {}
    for e in events:
        for b in (e.get("message") or {}).get("content") or []:
            if not isinstance(b, dict):
                continue
            if e.get("type") == "assistant" and b.get("type") == "tool_use":
                name = b["name"]
                c = {"name": name.removeprefix(TOOL_PREFIX), "tool": name, "args": b.get("input") or {},
                     "result": None, "is_error": None}
                by_id[b["id"]] = c
                calls.append(c)
            elif e.get("type") == "user" and b.get("type") == "tool_result" and b.get("tool_use_id") in by_id:
                by_id[b["tool_use_id"]].update(result=block_text(b.get("content")), is_error=b.get("is_error"))
    return {"question": question, "answer": text if not res.get("is_error") or res.get("stop_reason") else None,
            "stop_reason": res.get("stop_reason") or res.get("subtype"), "client_calls": calls,
            "client_usage": {"cost_reported": res.get("total_cost_usd"), "num_turns": res.get("num_turns"),
                             "usage": res.get("usage"), "model_usage": res.get("modelUsage"),
                             "subtype": res.get("subtype"), "is_error": res.get("is_error")},
            "client_init": {"tools": init.get("tools"), "mcp_servers": init.get("mcp_servers"),
                            "model": init.get("model"), "claude_code_version": init.get("claude_code_version"),
                            "api_key_source": init.get("apiKeySource")},
            "session_id": res.get("session_id") or session_id, "latency_s": round(time.perf_counter() - t0, 2)}


def client_session(url, key, turns, folder):
    mcp_add(folder, url, key)
    out, sid = [], None
    try:
        for t in turns:
            rec = ask_turn(folder, t["q"], sid)
            sid = rec["session_id"]
            out.append(rec)
    finally:
        mcp_remove(folder)
    return out


class ServerLog:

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
    plain = t.get("input", 0) - cr - cw
    return (plain * P_IN + cw * P_CW + cr * P_CR + t.get("output", 0) * P_OUT) / 1e6


def run_conv(conv, url, log, run_id, store):
    sessions = []
    base = WORK_DIR / run_id
    base.mkdir(parents=True, exist_ok=True)
    folders = {}
    for s in conv["sessions"]:
        key = key_for(conv["id"], s["user"])
        if s["user"] not in folders:
            folders[s["user"]] = Path(tempfile.mkdtemp(prefix=f"{conv['id']}-{s['user']}-", dir=base))
        folder = folders[s["user"]]
        turns = client_session(url, key, s["turns"], folder)
        server = log.calls.get(key_id_of(key), [])
        for t, spec in zip(turns, s["turns"]):
            t["gold"], t["graded"] = spec["gold"], spec["graded"]
            if spec["gold"]:
                ok, why = grade_answer({"gold": spec["gold"]}, t["answer"] or "")
                t["grade"] = {"pass": ok, "reason": why}
            asks = [c["args"].get("question", "") for c in t["client_calls"] if c["name"] == "ask"]
            t["server_calls"] = [x for x in server if x["question"] in asks]
            t["server_cost_usd"] = round(sum(server_cost(x["tokens"] or {}) for x in t["server_calls"]), 6)
            client = 0 if CLIENT_AUTH["mode"] == "subscription" else (t["client_usage"]["cost_reported"] or 0)
            t["cost_usd"] = round(client + t["server_cost_usd"], 6)
        sessions.append({"user": s["user"], "turns": turns, "server_memo": store.get(key_id_of(key))})
    meta = {k: v for k, v in conv.items() if k != "sessions"}
    return {**meta, "client": "claude_code_cli", "client_auth": CLIENT_AUTH["mode"], "client_model": CLIENT_MODEL, "server_prompt_sha": PROMPT_SHA_MEMORY, "sessions": sessions,
            "cost_usd": round(sum(t["cost_usd"] for s in sessions for t in s["turns"]), 6)}


def run(convs, run_id, budget, workers):
    out_dir = RUN_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [c for c in convs if not (out_dir / f"{c['id']}.json").exists()]
    print(f"{run_id}: 전체 {len(convs)}, 남은 {len(todo)}, 예산 ${budget:.2f}")
    config.load_env()
    keys = [key_for(c["id"], s["user"]) for c in convs for s in c["sessions"]]
    log = ServerLog()
    url, srv, store = start_server(keys, log)
    spent, done = 0.0, 0
    try:
        with ThreadPoolExecutor(workers) as ex:
            for k in range(0, len(todo), workers):
                if spent >= budget:
                    print(f"예산 ${budget:.2f}에 닿아 멈춤(사용 ${spent:.3f}, 완료 {done}). 다시 실행하면 이어서 함")
                    return
                futs = [ex.submit(run_conv, c, url, log, run_id, store) for c in todo[k:k + workers]]
                stop = None
                for f in futs:
                    try:
                        rec = f.result()
                    except StopRun as e:
                        stop = e
                        continue
                    except Exception as e:
                        print(f"  실패(기록 안 함): {type(e).__name__}: {str(e)[:200]}")
                        continue
                    (out_dir / f"{rec['id']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1,
                                                                          default=str), encoding="utf-8")
                    spent += rec["cost_usd"]
                    done += 1
                    g = [t["grade"]["pass"] for s in rec["sessions"] for t in s["turns"] if t["graded"]]
                    print(f"  {rec['id']}: 채점 {sum(g)}/{len(g)}, ${rec['cost_usd']:.4f}")
                if stop:
                    print(f"API 오류로 멈춤(완료 {done}, 사용 ${spent:.3f}): {stop}")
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
    ap.add_argument("--client-auth", choices=["api", "subscription"], default="api")
    a = ap.parse_args()
    CLIENT_AUTH["mode"] = a.client_auth
    convs = conversations(a.set, a.ids.split(",") if a.ids else None)
    run_id = f"{a.set}_cc_{PROMPT_SHA_MEMORY[:8]}" + (f"_{a.tag}" if a.tag else "")
    turns = sum(len(s["turns"]) for c in convs for s in c["sessions"])
    ver = subprocess.run([CLAUDE, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"클라이언트 Claude Code {ver}({CLAUDE}), 모델 {CLIENT_MODEL}, 서버 프롬프트 {PROMPT_SHA_MEMORY}, run_id {run_id}")
    est = EST_SERVER_TURN if a.client_auth == "subscription" else EST_TURN
    print(f"대상 {len(convs)}개, {turns}턴, 클라이언트 인증 {a.client_auth}, 추정 Console 비용 약 ${turns * est:.2f}")
    if a.run:
        run(convs, run_id, a.budget, a.workers)


if __name__ == "__main__":
    main()
