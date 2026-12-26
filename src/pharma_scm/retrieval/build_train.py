import argparse
import difflib
import random
from collections import defaultdict

from . import corpus
from .benchmark_data import load_benchmark
from .gen_train import QUESTIONS, SEED, TRAIN_DIR, VERIFIED, read_jsonl

EVAL_SIMILARITY = 0.5
TRAIN_SIMILARITY = 0.8
TOP_N = 10
VALID_SHARE = 0.10
TRAIN = TRAIN_DIR / "train.jsonl"
VALID = TRAIN_DIR / "valid.jsonl"
PILOT_TRAIN = TRAIN_DIR / "pilot_train.jsonl"
PILOT_VALID = TRAIN_DIR / "pilot_valid.jsonl"


def eval_queries():
    return [it["query"] for it in load_benchmark()]


def similar(a, b, limit):
    m = difflib.SequenceMatcher(None, a, b)
    return m.real_quick_ratio() > limit and m.quick_ratio() > limit and m.ratio() > limit


def dedupe(rows, evals):
    kept, near_eval, near_train = [], 0, 0
    for r in rows:
        if any(similar(r["query"], e, EVAL_SIMILARITY) for e in evals):
            near_eval += 1
        elif any(similar(r["query"], k["query"], TRAIN_SIMILARITY) for k in kept):
            near_train += 1
        else:
            kept.append(r)
    return kept, near_eval, near_train


def apply_verification(rows, verified):
    by_query = {v["query"]: v["verifier_sections"] for v in verified}
    out = []
    for r in rows:
        found = by_query.get(r["query"])
        if found is None:
            raise SystemExit(f"검증하지 않은 질문이 있다. verify를 먼저 끝낸다: {r['query']}")
        if r["section_id"] in found:
            out.append({**r, "also": [s for s in found if s != r["section_id"]]})
    return out


def pick_negative(ranking, gold, also, rng):
    pool = [s for s in ranking[:TOP_N] if s != gold and s not in also]
    return rng.choice(pool)


def split(rows, share=VALID_SHARE, seed=SEED):
    rng = random.Random(seed)
    by_sec = defaultdict(list)
    for r in rows:
        by_sec[r["section_id"]].append(r)
    secs = sorted(by_sec)
    rng.shuffle(secs)
    n = round(len(rows) * share)
    held = [rng.choice(by_sec[s]) for s in secs if len(by_sec[s]) > 1][:n]
    ids = {id(r) for r in held}
    return [r for r in rows if id(r) not in ids], held


def main():
    from .dense import DenseBgeM3
    from .gen_train import append_jsonl
    from .models import load_dense

    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    pilot = ap.parse_args().pilot
    train_path, valid_path = (PILOT_TRAIN, PILOT_VALID) if pilot else (TRAIN, VALID)
    if train_path.exists() or valid_path.exists():
        raise SystemExit(f"{train_path.name}/{valid_path.name}이 이미 있다. 한 번 만든 파일을 고정해 쓴다.")
    secs = corpus.load_corpus()
    text = {s["section_id"]: corpus.section_text(s) for s in secs}
    raw = read_jsonl(QUESTIONS)
    kept, near_eval, near_train = dedupe(raw, eval_queries())
    rows = apply_verification(kept, read_jsonl(VERIFIED))
    print(f"생성 {len(raw)} → 평가 질의와 유사 {near_eval}, 학습 중복 {near_train}, "
          f"검증 탈락 {len(kept) - len(rows)} 제거 → {len(rows)}개")

    dense = DenseBgeM3(secs, model=load_dense("cpu"))
    rng = random.Random(SEED)
    for r in rows:
        r["negative_id"] = pick_negative(dense.rank(r["query"]), r["section_id"], r["also"], rng)
    train, valid = split(rows)
    for path, part in ((train_path, train), (valid_path, valid)):
        append_jsonl(path, [{"anchor": r["query"], "positive": text[r["section_id"]],
                             "negative": text[r["negative_id"]], "section_id": r["section_id"],
                             "negative_id": r["negative_id"]} for r in part])
    print(f"학습 {len(train)}개, 검증 {len(valid)}개 저장: {TRAIN_DIR}")


if __name__ == "__main__":
    main()
