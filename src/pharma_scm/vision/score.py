import argparse
import re
import statistics
from datetime import date

from .common import FIELDS, RESULT_DIR, UNREADABLE, read_jsonl, split_dir
from .labels import BASE_CONDITIONS, CONDITIONS, MONTHS, REF_DATE

METHODS = ["ocr", "local", "claude", "ft"]
QTY_TOLERANCE = 0.02
PASS_RATE = 0.95


def parse_date(text):
    t = text.upper()
    if m := re.search(rf"({'|'.join(MONTHS)})\s*(\d{{1,2}})\s*,?\s*(\d{{4}})", t):
        parts = (m.group(3), MONTHS.index(m.group(1)) + 1, m.group(2))
    elif m := re.search(r"(\d{4})\D{1,3}(\d{1,2})\D{1,3}(\d{1,2})", t):
        parts = m.groups()
    else:
        return None
    try:
        return date(*map(int, parts)).isoformat()
    except ValueError:
        return None


def normalize(field, value):
    v = str(value or "").strip()
    if not v or v.upper() == UNREADABLE:
        return UNREADABLE
    if field == "product":
        return " ".join(re.sub(r"[,.]", " ", v).casefold().split())
    if field in ("sku", "lot"):
        return v.replace(" ", "").upper()
    if field == "expiry":
        return parse_date(v) or UNREADABLE
    digits = re.sub(r"\D", "", v)
    return digits or UNREADABLE


def verdict(fields, expected):
    f = {k: normalize(k, fields.get(k)) for k in FIELDS}
    reasons = []
    if any(f[k] == UNREADABLE for k in FIELDS):
        reasons.append("확인 필요")
    if any(f[k] not in (UNREADABLE, normalize(k, expected[k])) for k in ("sku", "product")):
        reasons.append("라벨 불일치")
    if f["quantity"] != UNREADABLE:
        planned = int(expected["quantity"])
        if abs(int(f["quantity"]) - planned) > planned * QTY_TOLERANCE:
            reasons.append("수량 차이")
    if f["expiry"] != UNREADABLE and date.fromisoformat(f["expiry"]) < REF_DATE:
        reasons.append("기한 경과")
    return reasons


def grade(row, fields):
    got = fields or {}
    ok = {k: fields is not None and normalize(k, got.get(k)) == normalize(k, row["truth"][k]) for k in FIELDS}
    hold_true = bool(verdict(row["truth"], row["expected"]))
    hold_pred = bool(verdict(got, row["expected"]))
    hidden = row.get("hidden")
    return {"fields": ok, "exact": all(ok.values()), "verdict_ok": hold_true == hold_pred,
            "false_pass": hold_true and not hold_pred,
            "made_up": bool(hidden) and normalize(hidden, got.get(hidden)) != UNREADABLE}


def summarize(rows, preds):
    missing = [r["id"] for r in rows if r["id"] not in preds]
    if missing:
        raise SystemExit(f"읽지 않은 라벨 {len(missing)}개: {missing[:3]}")
    g = {r["id"]: grade(r, preds[r["id"]]["fields"]) for r in rows}
    n = len(rows)
    exact = sum(x["exact"] for x in g.values())
    false_pass = sum(x["false_pass"] for x in g.values())
    return {"n": n, "exact": exact, "false_pass": false_pass,
            "verdict_ok": sum(x["verdict_ok"] for x in g.values()),
            "fields": {k: sum(x["fields"][k] for x in g.values()) for k in FIELDS},
            "made_up": sum(x["made_up"] for x in g.values()), "hidden": sum(bool(r.get("hidden")) for r in rows),
            "by_condition": {c: (sum(g[r["id"]]["exact"] for r in rows if r["condition"] == c),
                                 sum(r["condition"] == c for r in rows)) for c in CONDITIONS},
            "base": (sum(g[r["id"]]["exact"] for r in rows if r["condition"] in BASE_CONDITIONS),
                     sum(r["condition"] in BASE_CONDITIONS for r in rows)),
            "seconds": statistics.median(preds[r["id"]]["seconds"] for r in rows),
            "usable": exact >= PASS_RATE * n and false_pass == 0, "grades": g}


def main():
    from ..evalset.report_v2 import mcnemar_exact

    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["dev", "test", "val", "test2"])
    ap.add_argument("--pilot", action="store_true")
    a = ap.parse_args()
    suffix = f"{a.split}{'_pilot' if a.pilot else ''}"
    truth = read_jsonl(split_dir(a.split) / "truth.jsonl")
    done = {}
    for m in METHODS:
        preds = {p["id"]: p for p in read_jsonl(RESULT_DIR / f"{m}_{suffix}.jsonl")}
        if not preds:
            continue
        rows = [r for r in truth if r["id"] in preds] if a.pilot else truth
        s = done[m] = summarize(rows, preds)
        print(f"\n[{m}] 라벨 완전 정답 {s['exact']}/{s['n']}, 판정 정답 {s['verdict_ok']}/{s['n']}, "
              f"잘못 통과 {s['false_pass']}, 지어내기 {s['made_up']}/{s['hidden']}, 장당 {s['seconds']:.1f}초, "
              f"기준 {'통과' if s['usable'] else '미달'}")
        print("  항목: " + ", ".join(f"{k} {v}" for k, v in s["fields"].items()))
        print(f"  기존 6조건만: {s['base'][0]}/{s['base'][1]}")
        print("  조건: " + ", ".join(f"{c} {k}/{t}" for c, (k, t) in s["by_condition"].items() if t))
    if a.split.startswith("test") and not a.pilot:
        for x, y in (("local", "ocr"), ("claude", "ocr"), ("claude", "local"), ("ft", "local")):
            if x in done and y in done:
                gx, gy = done[x]["grades"], done[y]["grades"]
                only_x = sum(gx[i]["exact"] and not gy[i]["exact"] for i in gx)
                only_y = sum(gy[i]["exact"] and not gx[i]["exact"] for i in gx)
                print(f"\n{x} 대 {y}: {x}만 맞힘 {only_x}, {y}만 맞힘 {only_y}, "
                      f"McNemar p={mcnemar_exact(only_x, only_y):.4f}")


if __name__ == "__main__":
    main()
