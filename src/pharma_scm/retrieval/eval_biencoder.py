import argparse
import json

from .. import config
from . import corpus, metrics
from .benchmark_data import load_benchmark
from .dense import DenseBgeM3
from .fusion import Rrf
from .methods import Bm25
from .models import load_dense

RESULT = config.ROOT / "eval" / "rag" / "biencoder_results.json"
MAX_DROP = 2
GROUPS = {"낮은 겹침": lambda it: it["low_overlap"], "높은 겹침": lambda it: not it["low_overlap"],
          "전체": lambda it: True}


def ranks(method, items):
    return [method.rank(it["query"]).index(it["gold"]) + 1 for it in items]


def stats(rank_list, items):
    return {g: metrics.summarize([r for r, it in zip(rank_list, items) if f(it)]) for g, f in GROUPS.items()}


def judge(base, new, items):
    from ..evalset.report_v2 import mcnemar_exact

    low = [i for i, it in enumerate(items) if it["low_overlap"]]
    lost = [i for i in low if base[i] == 1 and new[i] != 1]
    gained = [i for i in low if base[i] != 1 and new[i] == 1]
    p = mcnemar_exact(len(lost), len(gained))
    b, n = stats(base, items), stats(new, items)
    c1 = len(gained) > len(lost) and p < 0.05
    c2 = b["높은 겹침"]["k1"] - n["높은 겹침"]["k1"] <= MAX_DROP
    c3 = b["전체"]["k3"] - n["전체"]["k3"] <= MAX_DROP
    verdict = ("개선하지 못했다" if not c1 else
               "학습으로 검색이 개선됐다" if c2 and c3 else "어려운 질의는 올랐으나 다른 곳이 떨어졌다")
    return {"gained": len(gained), "lost": len(lost), "p_value": p, "low_r1": c1, "high_r1": c2, "all_r3": c3,
            "verdict": verdict}


def methods_for(model, secs):
    dense = DenseBgeM3(secs, model=model)
    return {"R2": dense, "R3": Rrf([Bm25(secs), dense])}


def print_stats(label, rank_list, items):
    for g, s in stats(rank_list, items).items():
        print(f"| {label} | {g} | {s['k1']}/{s['n']} ({s['k1'] / s['n']:.3f}) | "
              f"{s['k3']}/{s['n']} ({s['k3'] / s['n']:.3f}) | {s['mrr']:.3f} |")


def check(path, secs):
    from sentence_transformers import SentenceTransformer

    from .build_train import PILOT_TRAIN
    from .gen_train import read_jsonl

    dense = DenseBgeM3(secs, model=SentenceTransformer(path, device="cpu"))
    for r in read_jsonl(PILOT_TRAIN)[:5]:
        print(f"{r['section_id']} ← {dense.rank(r['anchor'])[:3]}  {r['anchor']}")


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--base-only", action="store_true")
    g.add_argument("--check")
    g.add_argument("--model")
    a = ap.parse_args()
    secs = corpus.load_corpus()
    if a.check:
        check(a.check, secs)
        return
    if a.model and RESULT.exists():
        raise SystemExit(f"{RESULT.name}가 이미 있다. 평가는 한 번만 한다.")

    items = load_benchmark()
    base = {name: ranks(m, items) for name, m in methods_for(load_dense("cpu"), secs).items()}
    print("| 방식 | 질의 | recall@1 | recall@3 | MRR |\n|---|---|---|---|---|")
    for name, r in base.items():
        print_stats(f"{name}-base", r, items)
    if a.base_only:
        return

    from sentence_transformers import SentenceTransformer

    ft = {name: ranks(m, items)
          for name, m in methods_for(SentenceTransformer(a.model, device="cpu"), secs).items()}
    for name, r in ft.items():
        print_stats(f"{name}-ft", r, items)
    decision = judge(base["R2"], ft["R2"], items)
    print(f"\n낮은 겹침 recall@1: 새로 맞힘 {decision['gained']}, 새로 틀림 {decision['lost']}, "
          f"McNemar p={decision['p_value']:.4f} -> {decision['low_r1']}")
    print(f"높은 겹침 recall@1 유지 {decision['high_r1']}, 전체 recall@3 유지 {decision['all_r3']}")
    print(f"=> 판정: {decision['verdict']}")
    RESULT.write_text(json.dumps({
        "model": a.model, "decision": decision,
        "queries": [{"id": it["id"], "gold": it["gold"], "source": it["source"], "low_overlap": it["low_overlap"],
                     **{f"{n}-base": base[n][i] for n in base}, **{f"{n}-ft": ft[n][i] for n in ft}}
                    for i, it in enumerate(items)],
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"저장: {RESULT.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
