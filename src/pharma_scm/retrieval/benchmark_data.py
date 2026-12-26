import json
import statistics

from .. import config
from . import corpus
from .finalize_queries import FINAL

QUESTIONS = config.ROOT / "eval" / "questions.jsonl"


def load_v1():
    out = []
    for line in QUESTIONS.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["type"] != "C":
            continue
        assert r["gold"]["kind"] == "sections" and "," not in r["gold"]["value"], r["id"]
        out.append({"id": r["id"], "query": r["question"], "gold": r["gold"]["value"], "source": "v1"})
    return out


def load_v2():
    rows = [json.loads(line) for line in FINAL.read_text(encoding="utf-8").splitlines() if line]
    return [{"id": r["section_id"], "query": r["query"], "gold": r["section_id"], "source": "v2"} for r in rows]


def load_benchmark():
    by_id = {s["section_id"]: s for s in corpus.load_corpus()}
    items = load_v1() + load_v2()
    for it in items:
        it["overlap"] = corpus.overlap(it["query"], by_id[it["gold"]])
    median = statistics.median(it["overlap"] for it in items)
    for it in items:
        it["low_overlap"] = it["overlap"] <= median
    return items


def main():
    items = load_benchmark()
    median = statistics.median(it["overlap"] for it in items)
    low = [it for it in items if it["low_overlap"]]
    print(f"질의 {len(items)}개 (v1 {sum(it['source'] == 'v1' for it in items)} + v2 {sum(it['source'] == 'v2' for it in items)})")
    print(f"겹침 비율 중앙값 {median:.4f} -> 낮은 겹침 {len(low)}개, 높은 겹침 {len(items) - len(low)}개")
    for src in ("v1", "v2"):
        sub = [it for it in items if it["source"] == src]
        print(f"  {src}: 평균 겹침 {statistics.mean(it['overlap'] for it in sub):.3f}, "
              f"낮은 겹침 {sum(it['low_overlap'] for it in sub)}개 / {len(sub)}개")


if __name__ == "__main__":
    main()
