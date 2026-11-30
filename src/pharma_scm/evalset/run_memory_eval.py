"""대화 기억 평가 실행. 대화마다 새 저장소(세션·메모)를 만들어 대화끼리 섞이지 않게 함.

결과: data/memory_runs/<run_id>/<대화id>.json. 이미 있는 대화는 건너뜀(이어서 실행).
실행(기본은 비용 추정만, --run을 붙여야 API 호출):
  uv run python -m pharma_scm.evalset.run_memory_eval --mode S2 --types M1,M2,M3 [--pilot] [--ids ...] [--run]
  uv run python -m pharma_scm.evalset.run_memory_eval --mode S2 --set v1 [--run]   # 회귀: v1 114문항, 문항마다 새 세션
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

from langgraph.checkpoint.memory import InMemorySaver

from .. import config
from ..agent import memory as mem
from ..agent.graph import make_llm
from ..agent.prompt import PROMPT_SHA_MEMORY, PROMPT_VERSION_MEMORY
from .build_memory_evalset import OUT as CONV_PATH, PILOT_IDS
from .grader import grade, grade_answer
from .run_eval import load_questions

RUN_DIR = config.ROOT / "data" / "memory_runs"
SESSION_ONLY = ("M1", "M2", "M3")
# 달러 / 백만 토큰. 캐시 읽기 0.1배, 쓰기 1.25배
PRICE = {"agent": (2.0, 10.0), "summary": (0.10, 0.50)}
# 비용 추정용(기존 실행 평균): 턴당 LLM 2회, 공통 앞부분 약 4,700토큰(캐시 읽기), 단일 질문 문항당 약 $0.013
EST_SINGLE = 0.013
EST_PRIOR_FULL = 2500  # S1: 이전 턴 하나가 더하는 토큰(도구 결과 포함)
EST_PRIOR_QA = 400  # S2: 질문과 답만 남긴 이전 턴
EST_CALLS = 2


def agent_cost(t):
    i, o = PRICE["agent"]
    cr, cw = t.get("cache_read", 0), t.get("cache_write", 0)
    plain = t.get("input", 0) - cr - cw
    return (plain * i + cr * i * 0.1 + cw * i * 1.25 + t.get("output", 0) * o) / 1e6


def summary_cost(u):
    i, o = PRICE["summary"]
    return (u.get("input", 0) * i + u.get("output", 0) * o) / 1e6


def load_convs(types=None, ids=None, pilot=False):
    convs = [json.loads(x) for x in CONV_PATH.read_text(encoding="utf-8").splitlines()]
    if pilot:
        ids = PILOT_IDS
    if ids:
        known = {c["id"] for c in convs}
        bad = [i for i in ids if i not in known]
        if bad:
            raise SystemExit(f"없는 대화 id: {bad}")
        return [c for c in convs if c["id"] in ids]
    return [c for c in convs if not types or c["type"] in types]


def v1_as_convs():
    return [{"id": q["id"], "type": "v1", "question": q, "sessions": [
        {"user": "reg", "turns": [{"q": q["question"], "gold": q["gold"], "graded": True}]}]}
        for q in load_questions("v1")]


def estimate(convs, mode):
    total = 0.0
    for c in convs:
        for s in c["sessions"]:
            for k, _ in enumerate(s["turns"]):
                if mode == "S0":
                    hist = 0
                elif mode == "S1":
                    hist = k * EST_PRIOR_FULL
                else:
                    recent = min(k, mem.K_RECENT)
                    hist = (EST_PRIOR_FULL if k else 0) + max(recent - 1, 0) * EST_PRIOR_QA + (300 if k > mem.K_RECENT else 0)
                total += EST_SINGLE + EST_CALLS * hist * PRICE["agent"][0] / 1e6
    return total


def run_conv(conv, mode, llm, summarizer):
    store = mem.InMemoryMemoStore()
    # 세션 기억 비교(M1~M3)는 장기 기억 없이 실행(사전 등록 §4의 2단계). 메모가 있으면 범위가 메모로 전달돼
    # 세션 기억의 효과를 잴 수 없음(파일럿에서 확인)
    long_term = conv["type"] not in SESSION_ONLY
    graph = mem.build_memory_graph(mode, store, llm=llm, summarizer=summarizer, checkpointer=InMemorySaver(),
                                   long_term=long_term)
    out_sessions = []
    for k, s in enumerate(conv["sessions"]):
        sid = f"{conv['id']}-s{k}"
        turns = []
        for t in s["turns"]:
            try:
                r = mem.ask_turn(graph, t["q"], sid, s["user"])
            except Exception as e:  # 한 턴의 실패가 대화 전체를 멈추지 않게 함
                if "credit balance" in str(e).lower() or getattr(e, "status_code", None) in (401, 403):
                    raise
                r = {"question": t["q"], "answer": None, "tool_calls": [], "tools_called": [], "error":
                     f"exception:{type(e).__name__}:{str(e)[:200]}", "tokens": {}, "summary_usage": {},
                     "latency_s": None, "summary": ""}
            r["gold"], r["graded"] = t["gold"], t["graded"]
            if t["gold"]:
                if conv["type"] == "v1":
                    r["grade"] = grade(conv["question"], r["answer"] or "", r["tools_called"])
                else:
                    ok, why = grade_answer({"gold": t["gold"]}, r["answer"] or "")
                    r["grade"] = {"pass": ok, "reason": why}
            r["cost_usd"] = round(agent_cost(r["tokens"]) + summary_cost(r["summary_usage"]), 6)
            turns.append(r)
        out_sessions.append({"user": s["user"], "session_id": sid, "turns": turns,
                             "memo_after": store.get(s["user"])})
    meta = {k: v for k, v in conv.items() if k not in ("sessions", "question")}
    return {**meta, "mode": mode, "long_term": long_term, "prompt_version": PROMPT_VERSION_MEMORY, "prompt_sha": PROMPT_SHA_MEMORY,
            "k_recent": mem.K_RECENT, "summary_model": mem.SUMMARY_MODEL, "sessions": out_sessions,
            "cost_usd": round(sum(t["cost_usd"] for s in out_sessions for t in s["turns"]), 6)}


def run(convs, mode, run_id, budget, workers):
    out_dir = RUN_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [c for c in convs if not (out_dir / f"{c['id']}.json").exists()]
    print(f"{run_id}: 전체 {len(convs)}개 대화, 남은 {len(todo)}, 예산 ${budget:.2f}")
    llm = make_llm()
    summarizer = mem.make_summarizer() if mode == "S2" else None
    spent, done = 0.0, 0
    with ThreadPoolExecutor(workers) as ex:
        for k in range(0, len(todo), workers):
            if spent >= budget:
                print(f"예산 ${budget:.2f}에 닿아 멈춤(사용 ${spent:.3f}, 완료 {done}). 다시 실행하면 이어서 함")
                return
            futs = [ex.submit(run_conv, c, mode, llm, summarizer) for c in todo[k:k + workers]]
            stop = None
            for f in futs:
                try:
                    rec = f.result()
                except Exception as e:  # 잔액 부족·인증 오류: 기록하지 않고 멈춤
                    stop = e
                    continue
                (out_dir / f"{rec['id']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1),
                                                          encoding="utf-8")
                spent += rec["cost_usd"]
                done += 1
                g = [t["grade"]["pass"] for s in rec["sessions"] for t in s["turns"] if t["graded"] and "grade" in t]
                print(f"  {rec['id']}: 채점 {sum(g)}/{len(g)}, ${rec['cost_usd']:.4f}")
            if stop:
                print(f"계정·호출 오류로 멈춤(완료 {done}, 사용 ${spent:.3f}): {type(stop).__name__}: {stop}")
                return
    print(f"완료 {done}, 이번 실행 비용 약 ${spent:.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=mem.MODES)
    ap.add_argument("--set", default="memory", choices=["memory", "v1"])
    ap.add_argument("--types", help="쉼표 구분, 예: M1,M2,M3")
    ap.add_argument("--ids", help="쉼표 구분 대화 id")
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--tag", default="", help="run_id 끝에 붙일 표시(예: r2)")
    ap.add_argument("--run", action="store_true", help="실제로 API를 호출(기본은 추정만)")
    ap.add_argument("--budget", type=float, default=3.0)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.set == "v1":
        convs = v1_as_convs()
        name = "v1reg"
    else:
        convs = load_convs(a.types.split(",") if a.types else None, a.ids.split(",") if a.ids else None, a.pilot)
        name = "pilot" if a.pilot else (a.types or "ids").replace(",", "")
    run_id = f"{name}_{a.mode}_{PROMPT_SHA_MEMORY[:8]}" + (f"_{a.tag}" if a.tag else "")
    turns = sum(len(s["turns"]) for c in convs for s in c["sessions"])
    print(f"프롬프트 {PROMPT_VERSION_MEMORY}({PROMPT_SHA_MEMORY}), 모드 {a.mode}, run_id {run_id}")
    print(f"대상 {len(convs)}개 대화, {turns}턴, 추정 비용 약 ${estimate(convs, a.mode):.2f}")
    if a.run:
        run(convs, a.mode, run_id, a.budget, a.workers)


if __name__ == "__main__":
    main()
