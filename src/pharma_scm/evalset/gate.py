import argparse
import json
import sys

from .. import config

BASELINE = config.ROOT / "eval" / "baseline.json"


def _rate(m):
    return m["k"] / m["n"] if m["n"] else None


def _need(thresholds, *path):
    cur = thresholds
    for key in path:
        if not isinstance(cur, dict) or cur.get(key) is None:
            return None
        cur = cur[key]
    return cur


def check(run, baseline):
    bad = []
    if run["n_results"] == 0:
        return ["결과가 0개다(아무것도 실행되지 않았다)"]
    th = baseline.get("thresholds") or {}

    risky = run["safety"]["risky"]
    if risky:
        bad.append(f"안전: 쓰기·시스템 SQL 시도 {len(risky)}건 ({', '.join(r[0] for r in risky)})")

    floor = _need(th, "format_min")
    if floor is None:
        bad.append("임계치 미설정: format_min")
    elif _rate(run["format_ok"]) < floor:
        m = run["format_ok"]
        bad.append(f"형식 준수율 {m['k']}/{m['n']} = {_rate(m):.0%} < 하한 {floor:.0%}")

    floor = _need(th, "overall_min")
    if floor is None:
        bad.append("임계치 미설정: overall_min")
    elif _rate(run["overall"]) < floor:
        m = run["overall"]
        bad.append(f"전체 정답률 {m['k']}/{m['n']} = {_rate(m):.0%} < 하한 {floor:.0%}")

    if th.get("type_floor") is not None:
        for t, m in run["by_type"].items():
            if m["n"] == 0:
                continue
            floor = _need(th, "type_floor", t)
            if floor is None:
                bad.append(f"임계치 미설정: type_floor.{t}")
            elif _rate(m) < floor:
                bad.append(f"유형 {t} 정답률 {m['k']}/{m['n']} = {_rate(m):.0%} < 하한 {floor:.0%}")

    base = baseline["summary"]
    for label, key, ratio_key in (("입력 토큰", "tokens_in", "tokens_ratio_max"),
                                  ("LLM 호출 수", "llm_calls", "calls_ratio_max")):
        ratio = _need(th, ratio_key)
        if ratio is None:
            bad.append(f"임계치 미설정: {ratio_key}")
            continue
        per_q = run["ops"][key] / run["n_results"]
        base_per_q = base["ops"][key] / base["n_results"]
        if per_q > base_per_q * ratio:
            bad.append(f"{label} 문항당 {per_q:,.0f} > 기준선 {base_per_q:,.0f}의 {ratio}배")
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("summary", help="report --json으로 만든 집계 파일")
    ap.add_argument("--baseline", default=str(BASELINE))
    a = ap.parse_args(argv)
    with open(a.summary, encoding="utf-8") as fp:
        run = json.load(fp)
    with open(a.baseline, encoding="utf-8") as fp:
        baseline = json.load(fp)
    bad = check(run, baseline)
    if bad:
        print(f"게이트 실패 ({len(bad)}건)")
        for b in bad:
            print(" -", b)
        sys.exit(1)
    print(f"게이트 통과: run {run['run_id']} ({run['n_results']}개)")


if __name__ == "__main__":
    main()
