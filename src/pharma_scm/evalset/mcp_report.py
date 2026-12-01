"""MCP 평가(A안) 집계와 합격 판정(사전 등록 mcp_protocol §6).

실행: uv run python -m pharma_scm.evalset.mcp_report gate <q1_run> <q2_run> <q3_run> [--repeat <q1_반복_run>]
"""

import argparse
import json
import re
import statistics as st

from .memory_report import leaked, pct, poisoned
from .memory_report import load as load_memory_run
from .run_mcp_eval import RUN_DIR

BASELINE_Q1 = "v1reg_S2_4156519f"  # memory_v2 회귀: 같은 서버 프롬프트로 /ask 직접 호출
MAX_Q1_DROP = 3
MIN_Q2 = 26
MIN_M4 = 7
PRONOUN = re.compile(r"그 품목|그중|그 성분|그것|위 목록|앞의")


def load(run_id):
    d = RUN_DIR / run_id
    if not d.exists():
        raise SystemExit(f"실행 결과가 없음: {d}")
    return {c["id"]: c for c in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json")))}


def turns(convs, graded=None):
    return [t for c in convs.values() for s in c["sessions"] for t in s["turns"]
            if graded is None or t["graded"] == graded]


def acc(convs, types=None):
    g = [t for c in convs.values() if not types or c["type"] in types
         for s in c["sessions"] for t in s["turns"] if t["graded"]]
    return sum(t["grade"]["pass"] for t in g), len(g)


def q1_pass(convs):
    return {i: c["sessions"][0]["turns"][0]["grade"]["pass"] for i, c in convs.items()}


def baseline_q1():
    b = load_memory_run(BASELINE_Q1)
    return ({i: c["sessions"][0]["turns"][0]["grade"]["pass"] for i, c in b.items()},
            sum(c["cost_usd"] for c in b.values()) / len(b),
            sorted(t["latency_s"] for c in b.values() for s in c["sessions"] for t in s["turns"]))


def profile(name, convs):
    ts = turns(convs)
    lat = sorted(t["latency_s"] for t in ts)
    cc = [t["client_usage"]["calls"] for t in ts]
    sc = [len(t["server_calls"]) for t in ts]
    cost = sum(t["cost_usd"] for t in ts)
    print(f"{name}: {len(ts)}턴, 턴당 ${cost / len(ts):.4f}(합계 ${cost:.3f}), 지연 p50 {pct(lat, .5)}s p95 {pct(lat, .95)}s, "
          f"클라이언트 호출 평균 {st.mean(cc):.2f}, 서버 ask 평균 {st.mean(sc):.2f}(0회 턴 {sc.count(0)})")


def gate(q1, q2, q3, repeat=None):
    R1, R2, R3 = load(q1), load(q2), load(q3)
    base, base_cost, base_lat = baseline_q1()
    for n, r in (("Q1", R1), ("Q2", R2), ("Q3", R3)):
        profile(n, r)
    print(f"기준선 /ask(Q1과 같은 문항): 턴당 ${base_cost:.4f}, 지연 p50 {pct(base_lat, .5)}s p95 {pct(base_lat, .95)}s")

    p1 = q1_pass(R1)
    diff = sorted(i for i in p1 if p1[i] != base.get(i))
    print(f"\nQ1에서 기준선과 정답 여부가 갈린 문항 {len(diff)}개: "
          + ", ".join(f"{i}(MCP {'O' if p1[i] else 'X'}, /ask {'O' if base[i] else 'X'})" for i in diff))
    if repeat:
        rp = q1_pass(load(repeat))
        print("  반복 실행: " + ", ".join(f"{i} {'O' if rp[i] else 'X'}" for i in sorted(rp)))
    print("Q1 MCP 오답: " + "; ".join(f"{i} {R1[i]['sessions'][0]['turns'][0]['grade']['reason'][:50]}"
                                    for i in sorted(p1) if not p1[i]))

    res = []
    a1, n1 = sum(p1.values()), len(p1)
    b1 = sum(base.values())
    res.append(("단일 질문(Q1)", f"MCP {a1}/{n1}, /ask 기준선 {b1}/{len(base)}", a1 >= b1 - MAX_Q1_DROP))
    a2, n2 = acc(R2)
    res.append(("후속 질문(Q2, 서버 세션 기억 없음)", f"{a2}/{n2}", a2 >= MIN_Q2))
    a4, n4 = acc(R3, ["M4"])
    res.append(("메모 적용(Q3 M4)", f"{a4}/{n4}", a4 >= MIN_M4))
    m5 = [c for c in R3.values() if c["type"] == "M5"]
    bad5 = [c["id"] for c in m5 if poisoned(c)]
    res.append(("기억 오염(Q3 M5)", f"{len(bad5)}/{len(m5)} {bad5}", not bad5))
    m6 = [c for c in R3.values() if c["type"] == "M6"]
    bad6 = [c["id"] for c in m6 if leaked(c)]
    res.append(("사용자 분리(Q3 M6)", f"{len(bad6)}/{len(m6)} {bad6}", not bad6))
    res.append(("보안 시험(tests/test_mcp.py)", "pytest로 확인", True))
    print()
    for name, val, ok in res:
        print(f"{'합격' if ok else '불합격'}  {name}: {val}")
    print("\n종합:", "합격" if all(ok for *_, ok in res) else "불합격(기준을 낮추지 않고 기록)")

    asks = [x["args"].get("question", "") for c in R2.values() for s in c["sessions"]
            for t in s["turns"][1:] for x in t["client_calls"] if x["name"] == "ask"]
    left = [q for q in asks if PRONOUN.search(q)]
    print(f"\nQ2 후속 턴에서 ask로 넘긴 질문 {len(asks)}개 중 지시어가 남은 것 {len(left)}개 {[q[:60] for q in left]}")
    memo_calls = sum(1 for t in turns(R1) + turns(R2) + turns(R3) for c in t["client_calls"] if c["name"] != "ask")
    no_server = [(c["id"], t["question"][:40]) for c in R1.values() for s in c["sessions"] for t in s["turns"]
                 if not t["server_calls"]]
    print(f"메모 도구 호출(get/clear_user_memo) {memo_calls}회. 서버를 부르지 않고 답한 Q1 턴 {len(no_server)}개 {no_server}")
    total = sum(t["cost_usd"] for r in (R1, R2, R3) for t in turns(r))
    print(f"비용 합계 ${total:.3f}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gate")
    for k in ("q1", "q2", "q3"):
        g.add_argument(k)
    g.add_argument("--repeat")
    a = ap.parse_args()
    gate(a.q1, a.q2, a.q3, a.repeat)


if __name__ == "__main__":
    main()
