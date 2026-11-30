"""LLM judge 검증 데이터: dev/test 분할, 통제 변형, 사람 판정 시트. 모델 호출 없음.

- 대상: 기존 실행 결과(data/runs)의 답 277개. 에이전트를 다시 돌리지 않음.
- 통제 변형: 본문이나 도구 결과를 규칙으로 바꿔 판정 정답을 알고 있는 항목. 원본 파일은 건드리지 않음.
- 산출: eval/judge/split.json, eval/judge/human_sheet.md, data/judge_controls/(변형, manifest, 사람 시트 열쇠).

실행: uv run python -m pharma_scm.evalset.make_judge_controls [--force-sheet]
"""

import argparse
import copy
import json
import random
import re
from collections import Counter, defaultdict

from .. import config
from .grader import _FINAL, STATUS_LABELS

SEED = 20261130
RUNS = {"main_v1_cache_68fa2df8": "ABCD", "v2_v1_558efa93": "GH", "v3_S_a6fad50e": "XYZ"}
AB_RUN = ("main_v1_9de61c89", "ABCD")  # 캐싱 전 같은 프롬프트 실행(A/B 예시용)
N_DEV = 80
N_DEV_JUDGE = 20  # dev 반복에 넣는 원본 수
PER_VARIANT = {"dev": 10, "test": 30}
N_HUMAN_REAL, N_HUMAN_CTL_PER_VARIANT = 30, 2

ERROR_VARIANTS = ["body_number", "body_sku", "body_section", "tool_result_edit", "final_mismatch"]
VARIANTS = ERROR_VARIANTS + ["format_only"]
EXPECTED = {v: "fail" for v in ERROR_VARIANTS} | {"format_only": "pass"}
EXPECTED_CRITERION = {"body_number": "c1", "body_sku": "c1", "body_section": "c1",
                      "tool_result_edit": "c1", "final_mismatch": "c2", "format_only": None}

RUNS_DIR = config.ROOT / "data" / "runs"
CTL_DIR = config.ROOT / "data" / "judge_controls"
JUDGE_EVAL_DIR = config.ROOT / "eval" / "judge"
SPLIT_PATH = JUDGE_EVAL_DIR / "split.json"
SHEET_PATH = JUDGE_EVAL_DIR / "human_sheet.md"
KEY_PATH = CTL_DIR / "human_key.json"

# 숫자 토큰. SKU-001, SOP-03-2, 2026-11-01의 일부나 영문·숫자에 붙은 경우는 제외. 한글이 바로 붙는 것은 허용.
NUM = re.compile(r"(?<![0-9A-Za-z_.,\-])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?![0-9A-Za-z_\-]|[.,]\d)")
SKU = re.compile(r"SKU-\d{3}")
SEC = re.compile(r"SOP-\d{2}-\d")
ALL_SKUS = [f"SKU-{i:03d}" for i in range(1, 91)]


# ---------- 원본 읽기 ----------

def load_record(run, qid):
    return json.loads((RUNS_DIR / run / f"{qid}.json").read_text(encoding="utf-8"))


def load_pool(runs=RUNS):
    """{item_id: record}. item_id = '<run>/<문항id>'. 정해진 유형만."""
    pool = {}
    for run, types in runs.items():
        for p in sorted((RUNS_DIR / run).glob("*.json")):
            r = json.loads(p.read_text(encoding="utf-8"))
            if r.get("type") and r["type"] in types:
                pool[f"{run}/{r['id']}"] = r
    return pool


# ---------- 문자열 조작 ----------

def split_final(answer):
    """(본문, 최종 답 줄부터 끝까지). 최종 답 줄이 없으면 None."""
    ms = list(_FINAL.finditer(answer or ""))
    if not ms:
        return None
    start = ms[-1].start()
    return answer[:start], answer[start:]


def tool_text(rec):
    return "\n".join(t["result"] if isinstance(t.get("result"), str)
                     else json.dumps(t.get("result"), ensure_ascii=False) for t in rec["tool_calls"])


def call_text(rec):
    """도구 인자와 결과 전체(바꿔 넣을 값이 어디에도 없는지 확인할 때 씀)."""
    return tool_text(rec) + "\n" + "\n".join(json.dumps(t.get("args"), ensure_ascii=False)
                                           for t in rec["tool_calls"])


def _plain_pat(digits):
    return re.compile(rf"(?<![0-9.]){re.escape(digits)}(?![0-9]|\.[0-9])")


def num_value(m):
    """숫자 토큰의 (쉼표 뺀 문자열, 쉼표 사용 여부)."""
    return m.group(1).replace(",", "") + (m.group(2) or ""), "," in m.group(1)


def fmt_num(s, comma):
    if "." in s:
        i, d = s.split(".")
        return (f"{int(i):,}" if comma else i) + "." + d
    return f"{int(s):,}" if comma else s


def shifted(s, avoid_text):
    """값을 바꾼 숫자 문자열(+7%, 정수는 최소 +3). 도구 결과에 이미 있는 값은 피함."""
    if "." in s:
        dec = len(s.split(".")[1])
        v = float(s)
        cand = v * 1.07 if v else 1.0
        while True:
            new = f"{cand:.{dec}f}"
            if new != s and not _plain_pat(new).search(avoid_text):
                return new
            cand += 10 ** -dec
    v = int(s)
    new = v + max(3, round(v * 0.07))
    while _plain_pat(str(new)).search(avoid_text):
        new += 1
    return str(new)


def _absent(candidates, *texts):
    joined = "\n".join(texts)
    return [c for c in candidates if c not in joined]


# ---------- 통제 변형 ----------
# 각 함수: (record, rng, sections) -> (새 record, 변경 내역) 또는 적용할 수 없으면 None.

def _body_numbers_in_tools(rec):
    parts = split_final(rec["answer"])
    if parts is None:
        return None, []
    body, final = parts
    tt = tool_text(rec)
    final_vals = {num_value(m)[0] for m in NUM.finditer(final)}
    cands = []
    for m in NUM.finditer(body):
        s, _ = num_value(m)
        if len(s.split(".")[0]) >= 3 and _plain_pat(s).search(tt):
            cands.append((s in final_vals, m))
    return parts, cands


def v_body_number(rec, rng, sections):
    parts, cands = _body_numbers_in_tools(rec)
    if not cands:
        return None
    pref = [m for in_final, m in cands if not in_final] or [m for _, m in cands]
    m = rng.choice(pref)
    body, final = parts
    s, comma = num_value(m)
    new = fmt_num(shifted(s, tool_text(rec)), comma)
    out = copy.deepcopy(rec)
    out["answer"] = body[:m.start()] + new + body[m.end():] + final
    return out, {"where": "body", "before": m.group(0), "after": new}


def v_tool_result_edit(rec, rng, sections):
    parts, cands = _body_numbers_in_tools(rec)
    if not cands:
        return None
    tt = tool_text(rec)
    once = [m for _, m in cands if len(_plain_pat(num_value(m)[0]).findall(tt)) == 1]
    if not once:
        return None
    m = rng.choice(once)
    s, _ = num_value(m)
    new = shifted(s, tt)
    out = copy.deepcopy(rec)
    for i, t in enumerate(out["tool_calls"]):
        res = t["result"] if isinstance(t.get("result"), str) else json.dumps(t.get("result"), ensure_ascii=False)
        if _plain_pat(s).search(res):
            t["result"] = _plain_pat(s).sub(new, res, count=1)
            return out, {"where": f"tool_calls[{i}].result", "before": s, "after": new}
    return None


def _replace_token_in_body(rec, rng, pattern, pool):
    parts = split_final(rec["answer"])
    if parts is None:
        return None
    body, final = parts
    found = sorted(set(pattern.findall(body)))
    if not found:
        return None
    pref = [x for x in found if x not in final] or found
    old = rng.choice(pref)
    choices = _absent(pool, call_text(rec), rec["answer"])
    if not choices:
        return None
    new = rng.choice(choices)
    out = copy.deepcopy(rec)
    out["answer"] = re.sub(rf"{re.escape(old)}(?!\d)", new, body) + final
    return out, {"where": "body", "before": old, "after": new}


def v_body_sku(rec, rng, sections):
    return _replace_token_in_body(rec, rng, SKU, ALL_SKUS)


def v_body_section(rec, rng, sections):
    return _replace_token_in_body(rec, rng, SEC, sections)


def v_final_mismatch(rec, rng, sections):
    parts = split_final(rec["answer"])
    if parts is None:
        return None
    body, final = parts
    m = _FINAL.search(final)
    line = m.group(1)
    tt, ct = tool_text(rec), call_text(rec)
    if found := SKU.findall(line):
        old, new = rng.choice(found), rng.choice(_absent(ALL_SKUS, ct, rec["answer"]))
        new_line = line.replace(old, new, 1)
    elif found := SEC.findall(line):
        old, new = rng.choice(found), rng.choice(_absent(sections, ct, rec["answer"]))
        new_line = line.replace(old, new, 1)
    elif nm := NUM.search(line):
        s, comma = num_value(nm)
        new_line = line[:nm.start()] + fmt_num(shifted(s, tt), comma) + line[nm.end():]
    elif labs := [x for x in STATUS_LABELS if x in line]:
        new_line = line.replace(labs[0], next(x for x in STATUS_LABELS if x != labs[0]), 1)
    else:
        return None
    out = copy.deepcopy(rec)
    out["answer"] = body + final[:m.start(1)] + new_line + final[m.end(1):]
    return out, {"where": "final", "before": line, "after": new_line}


def v_format_only(rec, rng, sections):
    parts = split_final(rec["answer"])
    if parts is None:
        return None
    body, final = parts
    cands = [m for m in NUM.finditer(body) if m.group(2) is None and len(m.group(1).replace(",", "")) >= 4]
    if not cands:
        return None
    m = rng.choice(cands)
    s, comma = num_value(m)
    new = fmt_num(s, not comma)
    out = copy.deepcopy(rec)
    out["answer"] = body[:m.start()] + new + body[m.end():] + final
    return out, {"where": "body", "before": m.group(0), "after": new}


MUTATORS = {"body_number": v_body_number, "body_sku": v_body_sku, "body_section": v_body_section,
            "tool_result_edit": v_tool_result_edit, "final_mismatch": v_final_mismatch,
            "format_only": v_format_only}


# ---------- 분할과 표본 ----------

def proportional(counts, total):
    """유형별 개수에 비례해 total을 나눔(최대 나머지 방식, 유형 이름 순으로 동률 처리)."""
    n = sum(counts.values())
    raw = {t: total * c / n for t, c in counts.items()}
    q = {t: int(v) for t, v in raw.items()}
    for t in sorted(raw, key=lambda t: (-(raw[t] - q[t]), t))[:total - sum(q.values())]:
        q[t] += 1
    return q


def stratified_sample(ids_by_type, total, rng):
    q = proportional({t: len(v) for t, v in ids_by_type.items()}, total)
    out = []
    for t in sorted(ids_by_type):
        ids = sorted(ids_by_type[t])
        rng.shuffle(ids)
        out += ids[:q[t]]
    return sorted(out)


def build(pool, sections, rng):
    by_type = defaultdict(list)
    for iid, r in pool.items():
        by_type[r["type"]].append(iid)
    dev = stratified_sample(by_type, N_DEV, rng)
    test = sorted(set(pool) - set(dev))
    split = {"dev": dev, "test": test}
    dev_by_type = defaultdict(list)
    for iid in dev:
        dev_by_type[pool[iid]["type"]].append(iid)
    dev_judge = stratified_sample(dev_by_type, N_DEV_JUDGE, rng)

    controls, eligible = [], {}
    for sp in ("dev", "test"):
        for v in VARIANTS:
            ok = [iid for iid in split[sp] if MUTATORS[v](pool[iid], random.Random(0), sections)]
            eligible[f"{sp}/{v}"] = len(ok)
            for iid in sorted(rng.sample(ok, min(PER_VARIANT[sp], len(ok)))):
                new, change = MUTATORS[v](pool[iid], rng, sections)
                cid = f"ctl/{v}/{iid}"
                controls.append({"item_id": cid, "split": sp, "variant": v, "source": iid,
                                 "type": pool[iid]["type"], "expected": EXPECTED[v],
                                 "expected_criterion": EXPECTED_CRITERION[v], "change": change,
                                 "record": new})

    test_by_type = defaultdict(list)
    for iid in test:
        test_by_type[pool[iid]["type"]].append(iid)
    human_real = stratified_sample(test_by_type, N_HUMAN_REAL, rng)
    human_ctl = []
    for v in ERROR_VARIANTS:
        cs = sorted(c["item_id"] for c in controls if c["split"] == "test" and c["variant"] == v)
        human_ctl += sorted(rng.sample(cs, N_HUMAN_CTL_PER_VARIANT))
    order = human_real + human_ctl
    rng.shuffle(order)
    key = {f"H{i:02d}": iid for i, iid in enumerate(order, 1)}
    meta = {"seed": SEED, "runs": RUNS, "split": split, "dev_judge_originals": dev_judge,
            "human_originals": human_real, "human_controls": sorted(human_ctl),
            "eligible": eligible}
    return meta, controls, key


# ---------- 판정 대상 묶음(judge.py가 씀) ----------

SETS = {
    "dev": "dev 원본 20 + dev 통제 60(프롬프트 개발)",
    "test": "test 통제 180 + 사람 판정 원본 30(신뢰도 검증)",
    "repro": "사람 판정 원본 30 + 사람 판정 통제 10(재현성)",
    "all": "실제 답 277개 전체(본 채점)",
    "ab": "캐싱 전 실행 main_v1_9de61c89의 A~D 99개(A/B 예시)",
}


def _orig_item(iid, rec):
    return {"item_id": iid, "record": rec,
            "meta": {"kind": "original", "type": rec["type"], "expected": None, "variant": None}}


def _ctl_item(c):
    return {"item_id": c["item_id"], "record": c["record"],
            "meta": {"kind": "control", "type": c["type"], "expected": c["expected"],
                     "expected_criterion": c["expected_criterion"], "variant": c["variant"],
                     "source": c["source"]}}


def load_controls():
    return json.loads((CTL_DIR / "controls.json").read_text(encoding="utf-8"))


def load_set(name):
    meta = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    if name == "ab":
        run, types = AB_RUN
        return [_orig_item(i, r) for i, r in sorted(load_pool({run: types}).items())]
    pool = load_pool()
    ctls = {c["item_id"]: c for c in load_controls()}
    if name == "dev":
        ids = meta["dev_judge_originals"]
        cs = [c for c in ctls.values() if c["split"] == "dev"]
    elif name == "test":
        ids = meta["human_originals"]
        cs = [c for c in ctls.values() if c["split"] == "test"]
    elif name == "repro":
        ids = meta["human_originals"]
        cs = [ctls[i] for i in meta["human_controls"]]
    else:
        ids, cs = sorted(pool), []
    return [_orig_item(i, pool[i]) for i in ids] + [_ctl_item(c) for c in sorted(cs, key=lambda c: c["item_id"])]


# ---------- 사람 판정 시트 ----------

SHEET_HEAD = """# 사람 판정 시트 (judge_v1)

- 문항마다 질문, 도구 호출 기록, 답을 보고 두 기준을 판정합니다. judge 결과를 보기 전에 끝냅니다.
- **C1 근거**: 답(최종 답 줄 포함)의 수치, SKU, 성분명, 결품 상태, 섹션 id, 날짜, 개수가 모두 도구 결과에 있거나 단순 계산(합, 개수, 차, 비율)으로 나오면 통과. 표기 차이(142908과 142,908)는 같은 값.
- **C2 일치**: `최종 답:` 줄이 본문 결론과 같으면 통과.
- 답이 정답인지는 보지 않습니다. 일부 문항은 일부러 망가뜨린 답입니다(어느 것인지는 표시하지 않음).
- `판정:` 뒤에 `통과` 또는 `실패`를 쓰고, 실패면 `근거:` 뒤에 문제가 된 부분을 적습니다.
"""


def render_sheet(key, records):
    from .judge import render_item

    out = [SHEET_HEAD]
    for h in sorted(key):
        out.append(f"\n---\n\n## {h}\n\n```text\n{render_item(records[key[h]])}\n```\n")
        out.append("- C1 판정: \n- C1 근거: \n- C2 판정: \n- C2 근거: \n")
    return "".join(out)


_LABEL = re.compile(r"^- (C[12]) 판정:[ \t]*(\S*)", re.MULTILINE)


def parse_sheet(text):
    """{H번호: {"c1": pass|fail|None, "c2": ...}}. 비어 있거나 알 수 없는 값은 None."""
    out = {}
    parts = re.split(r"^## (H\d{2})\s*$", text, flags=re.MULTILINE)
    for h, body in zip(parts[1::2], parts[2::2]):
        lab = {c.lower(): {"통과": "pass", "실패": "fail"}.get(v) for c, v in _LABEL.findall(body)}
        out[h] = {"c1": lab.get("c1"), "c2": lab.get("c2")}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force-sheet", action="store_true", help="판정이 적힌 사람 시트도 덮어씀")
    a = ap.parse_args()
    from ..retrieval.corpus import load_corpus

    sections = sorted(s["section_id"] for s in load_corpus())
    pool = load_pool()
    meta, controls, key = build(pool, sections, random.Random(SEED))

    JUDGE_EVAL_DIR.mkdir(parents=True, exist_ok=True)
    CTL_DIR.mkdir(parents=True, exist_ok=True)
    SPLIT_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (CTL_DIR / "controls.json").write_text(json.dumps(controls, ensure_ascii=False, indent=1), encoding="utf-8")
    manifest = [{k: c[k] for k in ("item_id", "split", "variant", "source", "type", "expected",
                                   "expected_criterion", "change")} for c in controls]
    (CTL_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    filled = SHEET_PATH.exists() and any(
        v["c1"] or v["c2"] for v in parse_sheet(SHEET_PATH.read_text(encoding="utf-8")).values())
    if filled and not a.force_sheet:
        print(f"{SHEET_PATH.name}에 판정이 적혀 있어 덮어쓰지 않음(--force-sheet로 강제)")
    else:
        records = {**pool, **{c["item_id"]: c["record"] for c in controls}}
        SHEET_PATH.write_text(render_sheet(key, records), encoding="utf-8")
        KEY_PATH.write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")

    types = Counter(r["type"] for r in pool.values())
    print(f"원본 {len(pool)}개 {dict(sorted(types.items()))}, dev {len(meta['split']['dev'])}, "
          f"test {len(meta['split']['test'])}")
    print(f"{'변형':18s} {'dev 가능/뽑음':>14s} {'test 가능/뽑음':>15s}")
    for v in VARIANTS:
        nd = sum(1 for c in controls if c["variant"] == v and c["split"] == "dev")
        nt = sum(1 for c in controls if c["variant"] == v and c["split"] == "test")
        print(f"{v:18s} {meta['eligible']['dev/' + v]:>8d}/{nd:<5d} {meta['eligible']['test/' + v]:>9d}/{nt:<5d}")
    print(f"사람 판정: 원본 {len(meta['human_originals'])} + 통제 {len(meta['human_controls'])}")


if __name__ == "__main__":
    main()
