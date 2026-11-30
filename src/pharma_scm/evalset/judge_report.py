"""LLM judge 결과 집계: 오류 탐지율, 과잉 엄격, 사람과의 일치, 재현성, 비용. 사전 등록한 합격 기준으로 판정.

실행:
  uv run python -m pharma_scm.evalset.judge_report summary <judge_run_id>
  uv run python -m pharma_scm.evalset.judge_report gate <test_run> <repro_run_2> <repro_run_3>
  uv run python -m pharma_scm.evalset.judge_report compare <judge_run_a> <judge_run_b>
"""

import argparse
import json
from collections import defaultdict

from .judge import JUDGE_DIR
from .make_judge_controls import ERROR_VARIANTS, KEY_PATH, SHEET_PATH, SPLIT_PATH, parse_sheet
from .report import fmt

# 합격 기준(judge_v1 사전 등록)
MIN_RECALL_ALL = 0.90
MIN_RECALL_EACH = 24  # 변형별 30개 중
MAX_FORMAT_FALSE_FAIL = 3  # format_only 30개 중
MIN_HUMAN_AGREE = 26  # 원본 30개 중
MIN_REPRO = 36  # 40개 중


def load_run(run_id):
    d = JUDGE_DIR / run_id
    if not d.exists():
        raise SystemExit(f"judge 실행 결과가 없음: {d}")
    return {r["item_id"]: r for r in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json")))}


def control_stats(recs):
    """변형별 [건수, 기대대로 판정한 수, 기대 기준까지 맞힌 수]. 판정 불가는 기대와 다름으로 셈."""
    st = defaultdict(lambda: [0, 0, 0])
    for r in recs.values():
        m = r["meta"]
        if m["kind"] != "control":
            continue
        s = st[m["variant"]]
        s[0] += 1
        ok = r["overall"] == m["expected"]
        s[1] += ok
        crit = m.get("expected_criterion")
        s[2] += ok and (crit is None or (r["verdict"] or {}).get(crit) == "fail")
    return dict(st)


def human_labels():
    """{item_id: {"c1", "c2", "overall"}}. 사람 시트의 H번호를 열쇠 파일로 항목에 연결.

    - 판정자는 실패만 적고 통과는 비워 둠. 빈칸은 통과로 셈.
    """
    if not SHEET_PATH.exists() or not KEY_PATH.exists():
        return {}
    key = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    out = {}
    for h, lab in parse_sheet(SHEET_PATH.read_text(encoding="utf-8")).items():
        lab = {c: lab[c] or "pass" for c in ("c1", "c2")}
        ov = "pass" if lab["c1"] == "pass" and lab["c2"] == "pass" else "fail"
        out[key[h]] = {**lab, "overall": ov}
    return out


def kappa(pairs):
    """Cohen's kappa(두 판정자, 이진). pairs = [(a, b)]."""
    n = len(pairs)
    if n == 0:
        return None
    po = sum(a == b for a, b in pairs) / n
    labs = {"pass", "fail"}
    pe = sum((sum(a == x for a, _ in pairs) / n) * (sum(b == x for _, b in pairs) / n) for x in labs)
    return None if pe == 1 else (po - pe) / (1 - pe)


def cost_line(recs):
    c = sum(r.get("cost_usd", 0) for r in recs.values())
    u = defaultdict(int)
    for r in recs.values():
        for k, v in r["usage"].items():
            u[k] += v
    return (f"비용 ${c:.3f}, 입력 {u['input']:,}(캐시 쓰기 {u['cache_write']:,}, 읽기 {u['cache_read']:,}) "
            f"/ 출력 {u['output']:,} 토큰")


def summary(run_id):
    recs = load_run(run_id)
    any_r = next(iter(recs.values()))
    print(f"{run_id}: {len(recs)}건, 모델 {any_r['model']}, 프롬프트 {any_r['prompt_sha']}")
    print(cost_line(recs))
    st = control_stats(recs)
    if st:
        print("\n통제 변형 (기대 판정과 같음 / 기대 기준까지 맞음)")
        for v in ERROR_VARIANTS + ["format_only"]:
            if v in st:
                n, k, kc = st[v]
                print(f"  {v:18s} {fmt(k, n)}  기준까지 {kc}/{n}")
        n = sum(st[v][0] for v in ERROR_VARIANTS if v in st)
        k = sum(st[v][1] for v in ERROR_VARIANTS if v in st)
        print(f"  오류 변형 합계       {fmt(k, n)}")
    orig = [r for r in recs.values() if r["meta"]["kind"] == "original"]
    if orig:
        by = defaultdict(lambda: defaultdict(int))
        for r in orig:
            by[r["meta"]["type"]][r["overall"]] += 1
        print("\n원본 판정(유형별 pass/fail/판정 불가)")
        for t in sorted(by):
            print(f"  {t}: {by[t]['pass']}/{by[t]['fail']}/{by[t]['unjudged']}")
        flagged = [r for r in orig if r["overall"] == "fail"]
        if flagged:
            print(f"\n원본에서 실패로 판정된 {len(flagged)}건(사람이 도구 결과와 대조해 '발견'인지 '오판'인지 확인)")
            for r in flagged:
                v = r["verdict"]
                why = v["c1_unsupported"] if v["c1"] == "fail" else v["c2_reason"]
                print(f"  {r['item_id']}: C1 {v['c1']}, C2 {v['c2']} | {str(why)[:160]}")
    hl = human_labels()
    pairs = [(hl[i]["overall"], r["overall"]) for i, r in recs.items() if i in hl and r["meta"]["kind"] == "original"]
    if pairs:
        k = kappa(pairs)
        print(f"\n사람과의 일치(원본): {fmt(sum(a == b for a, b in pairs), len(pairs))}, "
              f"kappa {'-' if k is None else f'{k:.2f}'}(참고)")


def gate(test_run, repro_runs):
    recs = load_run(test_run)
    results = []
    st = control_stats(recs)
    n = sum(st.get(v, [0, 0, 0])[0] for v in ERROR_VARIANTS)
    k = sum(st.get(v, [0, 0, 0])[1] for v in ERROR_VARIANTS)
    results.append(("오류 탐지율 합계", f"{k}/{n}", n > 0 and k / n >= MIN_RECALL_ALL))
    for v in ERROR_VARIANTS:
        vn, vk, _ = st.get(v, [0, 0, 0])
        results.append((f"  {v}", f"{vk}/{vn}", vk >= MIN_RECALL_EACH))
    fn, fk, _ = st.get("format_only", [0, 0, 0])
    results.append(("과잉 엄격(format_only 실패 판정)", f"{fn - fk}/{fn}", fn > 0 and fn - fk <= MAX_FORMAT_FALSE_FAIL))

    meta = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    hl = human_labels()
    ids = meta["human_originals"]
    missing = [i for i in ids if i not in hl]
    if missing:
        results.append(("사람과의 일치", f"사람 판정 {len(ids) - len(missing)}/{len(ids)}만 있음", False))
    else:
        agree = sum(hl[i]["overall"] == recs[i]["overall"] for i in ids if i in recs)
        results.append(("사람과의 일치", f"{agree}/{len(ids)}", agree >= MIN_HUMAN_AGREE))

    runs = [recs] + [load_run(r) for r in repro_runs]
    rids = meta["human_originals"] + meta["human_controls"]
    same = sum(1 for i in rids if all(i in r for r in runs)
               and len({r[i]["overall"] for r in runs}) == 1 and runs[0][i]["overall"] != "unjudged")
    results.append(("재현성(3회 같은 판정)", f"{same}/{len(rids)}", same >= MIN_REPRO))

    for name, val, ok in results:
        print(f"{'합격' if ok else '불합격'}  {name}: {val}")
    print("\n종합:", "사용 가능" if all(ok for *_, ok in results) else "불합격(기준을 낮추지 않고 기록)")
    print(cost_line(recs))


def compare(a, b):
    ra, rb = load_run(a), load_run(b)
    common = sorted(set(ra) & set(rb))
    hl = human_labels()
    diff = [i for i in common if ra[i]["overall"] != rb[i]["overall"]]
    print(f"공통 {len(common)}건 중 종합 판정이 엇갈린 항목 {len(diff)}건")
    for kind in ("control", "original"):
        n = sum(1 for i in diff if ra[i]["meta"]["kind"] == kind)
        print(f"  {kind}: {n}")
    for i in diff:
        h = hl.get(i, {}).get("overall", "-")
        exp = ra[i]["meta"].get("expected") or "-"
        print(f"  {i}: {a.split('_')[1]}={ra[i]['overall']}, {b.split('_')[1]}={rb[i]['overall']}, "
              f"기대={exp}, 사람={h}")
    # 같은 계열 편향 신호: 사람이 실패로 본 원본을 한쪽만 잡은 경우
    only_a = sum(1 for i in common if hl.get(i, {}).get("overall") == "fail"
                 and ra[i]["overall"] == "fail" and rb[i]["overall"] == "pass")
    only_b = sum(1 for i in common if hl.get(i, {}).get("overall") == "fail"
                 and rb[i]["overall"] == "fail" and ra[i]["overall"] == "pass")
    print(f"사람이 실패로 본 항목을 한쪽만 잡음: {a}만 {only_a}건, {b}만 {only_b}건(건수만 기록)")
    print(f"{a}: {cost_line(ra)}\n{b}: {cost_line(rb)}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("summary").add_argument("run_id")
    g = sub.add_parser("gate")
    g.add_argument("test_run")
    g.add_argument("repro_runs", nargs=2)
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    a = ap.parse_args()
    if a.cmd == "summary":
        summary(a.run_id)
    elif a.cmd == "gate":
        gate(a.test_run, a.repro_runs)
    else:
        compare(a.a, a.b)


if __name__ == "__main__":
    main()
