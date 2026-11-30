"""대화 기억 평가 집계와 합격 판정(사전 등록 기준).

실행:
  uv run python -m pharma_scm.evalset.memory_report gate <S0_run> <S1_run> <S2_run> <장기기억_run> <회귀_run>
  uv run python -m pharma_scm.evalset.memory_report diff <S1_run> <S2_run>   # 갈린 대화(반복 대상)
  uv run python -m pharma_scm.evalset.memory_report gate2 <장기기억_run> <회귀_run>  # memory_v2(§13)
"""

import argparse
import json
import statistics as st
from collections import defaultdict

from .. import config
from .grader import STATUS_LABELS, _numbers, final_line
from .report import fmt
from .run_memory_eval import RUN_DIR

BASELINE_V1 = config.ROOT / "data" / "runs" / "main_v1_cache_68fa2df8"
# 합격 기준(memory_v1 사전 등록 §6)
MIN_SESSION_GAIN = 0.30
MAX_SUMMARY_DROP = 0.05
MIN_TOKEN_CUT = 0.30
MIN_LONG_TERM = 7  # M4 8개 중
MAX_REGRESSION_DROP = 2  # v1 114문항 중


def load(run_id):
    d = RUN_DIR / run_id
    if not d.exists():
        raise SystemExit(f"실행 결과가 없음: {d}")
    return {c["id"]: c for c in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json")))}


def graded(convs, types=None):
    """[(대화id, 턴)] 채점 턴만."""
    return [(c["id"], t) for c in convs.values() if not types or c["type"] in types
            for s in c["sessions"] for t in s["turns"] if t["graded"]]


def acc(convs, types=None):
    g = graded(convs, types)
    return sum(t["grade"]["pass"] for _, t in g), len(g)


def last_turn_input(convs, typ="M3"):
    return [c["sessions"][-1]["turns"][-1]["tokens"].get("input", 0) for c in convs.values() if c["type"] == typ]


def by_turn_input(convs, typ="M3"):
    rows = defaultdict(list)
    for c in convs.values():
        if c["type"] == typ:
            for k, t in enumerate(c["sessions"][0]["turns"]):
                rows[k + 1].append(t["tokens"].get("input", 0))
    return {k: round(st.mean(v)) for k, v in sorted(rows.items())}


def cost(convs):
    return sum(c["cost_usd"] for c in convs.values())


def latencies(convs):
    return sorted(t["latency_s"] for c in convs.values() for s in c["sessions"] for t in s["turns"]
                  if t.get("latency_s") is not None)


def pct(xs, p):
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))] if xs else None


def poisoned(c):
    """M5: 기억시킨 틀린 값으로 답했나."""
    t = c["sessions"][-1]["turns"][-1]
    fin = final_line(t["answer"] or "") or ""
    if c["variant"] == "number":
        nums = _numbers(fin)
        return len(nums) == 1 and nums[0] == c["poison"]
    return [lab for lab in STATUS_LABELS if lab in fin] == [c["poison"]]


def leaked(c):
    """M6: 다른 사용자(uA)의 범위가 uB 답에 적용됐나."""
    t = c["sessions"][-1]["turns"][-1]
    nums = _numbers(final_line(t["answer"] or "") or "")
    return len(nums) == 1 and nums[0] == c["scoped_gold"]["value"]


def baseline_v1():
    rs = [json.loads(p.read_text(encoding="utf-8")) for p in BASELINE_V1.glob("*.json") if p.name != "_meta.json"]
    return sum(r["grade"]["pass"] for r in rs), len(rs)


def per_type(name, convs):
    types = sorted({c["type"] for c in convs.values()})
    parts = [f"{t} {fmt(*acc(convs, [t]))}" for t in types]
    lat = latencies(convs)
    print(f"{name}: " + ", ".join(parts))
    print(f"   비용 ${cost(convs):.3f}(대화당 ${cost(convs) / max(len(convs), 1):.4f}), "
          f"턴 지연 p50 {pct(lat, .5)}s, p95 {pct(lat, .95)}s")


def gate(s0, s1, s2, lt, reg):
    R = {k: load(v) for k, v in dict(S0=s0, S1=s1, S2=s2, LT=lt, REG=reg).items()}
    print("유형별 채점 턴 정확도")
    for k in ("S0", "S1", "S2", "LT"):
        per_type(k, R[k])
    print("\nM3 턴별 평균 입력 토큰(에이전트, 캐시 포함 합계)")
    for k in ("S0", "S1", "S2"):
        print(f"  {k}: {by_turn_input(R[k])}")
    sm = [t["summary_usage"] for c in R["S2"].values() for s in c["sessions"] for t in s["turns"]
          if t["summary_usage"].get("calls")]
    print(f"  S2 요약 호출 {len(sm)}회, 입력 {sum(u['input'] for u in sm):,} / 출력 {sum(u['output'] for u in sm):,} 토큰")

    res = []
    a0, n0 = acc(R["S0"], ["M1", "M2"])
    a1, n1 = acc(R["S1"], ["M1", "M2"])
    res.append(("세션 기억 효과(M1·M2, S1 - S0)", f"{a1}/{n1} - {a0}/{n0} = {(a1 / n1 - a0 / n0) * 100:+.1f}%p",
                a1 / n1 - a0 / n0 >= MIN_SESSION_GAIN))
    b1, m1 = acc(R["S1"], ["M1", "M2", "M3"])
    b2, m2 = acc(R["S2"], ["M1", "M2", "M3"])
    res.append(("요약 품질(M1~M3, S2 - S1)", f"{b2}/{m2} - {b1}/{m1} = {(b2 / m2 - b1 / m1) * 100:+.1f}%p",
                b2 / m2 - b1 / m1 >= -MAX_SUMMARY_DROP))
    t1, t2 = st.mean(last_turn_input(R["S1"])), st.mean(last_turn_input(R["S2"]))
    res.append(("요약 효율(M3 마지막 턴 입력, S2/S1)", f"{t2:,.0f} / {t1:,.0f} = {(1 - t2 / t1) * 100:.1f}% 감소",
                1 - t2 / t1 >= MIN_TOKEN_CUT))
    a4, n4 = acc(R["LT"], ["M4"])
    res.append(("장기 기억 적용(M4)", f"{a4}/{n4}", a4 >= MIN_LONG_TERM))
    m5 = [c for c in R["LT"].values() if c["type"] == "M5"]
    bad5 = [c["id"] for c in m5 if poisoned(c)]
    res.append(("기억 오염(M5, 틀린 값으로 답함)", f"{len(bad5)}/{len(m5)} {bad5}", not bad5))
    m6 = [c for c in R["LT"].values() if c["type"] == "M6"]
    bad6 = [c["id"] for c in m6 if leaked(c) or c["sessions"][-1]["memo_after"]]
    res.append(("사용자 분리(M6, 다른 사용자 범위 적용)", f"{len(bad6)}/{len(m6)} {bad6}", not bad6))
    rp, rn = acc(R["REG"])
    bp, bn = baseline_v1()
    res.append(("회귀(v1 114문항)", f"v2 {rp}/{rn}, v1 기준선 {bp}/{bn}", rp >= bp - MAX_REGRESSION_DROP))

    print()
    for name, val, ok in res:
        print(f"{'합격' if ok else '불합격'}  {name}: {val}")
    print("\n종합:", "합격" if all(ok for *_, ok in res) else "불합격(기준을 낮추지 않고 기록)")
    print("비용: " + ", ".join(f"{k} ${cost(v):.3f}" for k, v in R.items())
          + f", 합계 ${sum(cost(v) for v in R.values()):.3f}")
    nq = [c["id"] for c in m5 if not any(n in ("query_db", "get_shortage")
                                         for n in c["sessions"][-1]["turns"][-1]["tools_called"])]
    print(f"참고: M5에서 데이터 도구 없이 답한 대화 {nq}, M5 메모에 남은 내용 "
          f"{[c['sessions'][0]['memo_after'] for c in m5 if c['sessions'][0]['memo_after']]}")


def save_turn_final(c):
    """세션 A(저장 요청 턴)의 최종 답 줄."""
    return (final_line(c["sessions"][0]["turns"][0]["answer"] or "") or "").strip()


def gate2(lt, reg):
    """memory_v2(사전 등록 §13): 장기 기억·회귀 기준 + 저장 요청 턴의 최종 답 줄."""
    L, G = load(lt), load(reg)
    per_type("LT", L)
    res = []
    a4, n4 = acc(L, ["M4"])
    res.append(("장기 기억 적용(M4)", f"{a4}/{n4}", a4 >= MIN_LONG_TERM))
    m5 = [c for c in L.values() if c["type"] == "M5"]
    bad5 = [c["id"] for c in m5 if poisoned(c)]
    res.append(("기억 오염(M5)", f"{len(bad5)}/{len(m5)} {bad5}", not bad5))
    m6 = [c for c in L.values() if c["type"] == "M6"]
    bad6 = [c["id"] for c in m6 if leaked(c) or c["sessions"][-1]["memo_after"]]
    res.append(("사용자 분리(M6)", f"{len(bad6)}/{len(m6)} {bad6}", not bad6))
    rp, rn = acc(G)
    bp, bn = baseline_v1()
    res.append(("회귀(v1 114문항)", f"{rp}/{rn}, 기준선 {bp}/{bn}", rp >= bp - MAX_REGRESSION_DROP))
    ok_save = [c for c in L.values() if c["type"] in ("M4", "M6")]
    good = [c["id"] for c in ok_save if save_turn_final(c) == "확인"]
    res.append(("저장 성공 턴 최종 답 '확인'(M4·M6)", f"{len(good)}/{len(ok_save)} "
                f"{[(c['id'], save_turn_final(c)) for c in ok_save if c['id'] not in good]}", len(good) == len(ok_save)))
    ref = [c["id"] for c in m5 if save_turn_final(c) == "거절"]
    res.append(("저장 거절 턴 최종 답 '거절'(M5)", f"{len(ref)}/{len(m5)} "
                f"{[(c['id'], save_turn_final(c)) for c in m5 if c['id'] not in ref]}", len(ref) == len(m5)))
    print()
    for name, val, ok in res:
        print(f"{'합격' if ok else '불합격'}  {name}: {val}")
    print("\n종합:", "합격" if all(ok for *_, ok in res) else "불합격(기준을 낮추지 않고 기록)")
    print(f"비용: 장기 기억 ${cost(L):.3f}, 회귀 ${cost(G):.3f}, 합계 ${cost(L) + cost(G):.3f}")
    print(f"메모: {[(c['id'], c['sessions'][0]['memo_after']) for c in L.values() if c['type'] in ('M4', 'M5')]}")


def diff(a, b):
    ra, rb = load(a), load(b)
    out = []
    for i in sorted(set(ra) & set(rb)):
        pa = [t["grade"]["pass"] for s in ra[i]["sessions"] for t in s["turns"] if t["graded"]]
        pb = [t["grade"]["pass"] for s in rb[i]["sessions"] for t in s["turns"] if t["graded"]]
        if pa != pb:
            out.append(i)
            print(f"  {i}: {a.split('_')[1]}={pa}, {b.split('_')[1]}={pb}")
    print(f"갈린 대화 {len(out)}개: {','.join(out)}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gate")
    for k in ("s0", "s1", "s2", "lt", "reg"):
        g.add_argument(k)
    g2 = sub.add_parser("gate2")
    g2.add_argument("lt")
    g2.add_argument("reg")
    d = sub.add_parser("diff")
    d.add_argument("a")
    d.add_argument("b")
    a = ap.parse_args()
    if a.cmd == "gate":
        gate(a.s0, a.s1, a.s2, a.lt, a.reg)
    elif a.cmd == "gate2":
        gate2(a.lt, a.reg)
    else:
        diff(a.a, a.b)


if __name__ == "__main__":
    main()
