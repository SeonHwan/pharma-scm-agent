import argparse
import re

from .common import RESULT_DIR, read_jsonl, split_dir
from .finetune import FT_DIR
from .score import PASS_RATE, summarize


def adapter_file(name):
    candidate, step = name.split("-")
    return FT_DIR / "adapters" / candidate / f"{int(step):07d}_adapters.safetensors"


def val_losses(log):
    found = re.findall(r"Validation \(iteration (\d+)\):\s*\n\s*val_loss=([0-9.]+)", log)
    return {int(step): float(loss) for step, loss in found}


def pick(scores):
    return max(scores, key=lambda n: (scores[n][0], scores[n][1], -scores[n][2]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="+")
    ap.add_argument("--logs", required=True, help="train_A.log, train_B.log가 있는 폴더")
    a = ap.parse_args()
    truth = read_jsonl(split_dir("val") / "truth.jsonl")
    scores = {}
    for name in a.names:
        preds = {p["id"]: p for p in read_jsonl(RESULT_DIR / f"{name}_val.jsonl")}
        s = summarize(truth, preds)
        candidate, step = name.split("-")
        log = open(f"{a.logs}/train_{candidate}.log", encoding="utf-8").read()
        loss = val_losses(log)[int(step)]
        scores[name] = (s["exact"], s["fields"]["lot"], loss)
        print(f"{name}: 완전 {s['exact']}/{s['n']}, 로트 {s['fields']['lot']}, 잘못 통과 {s['false_pass']}, "
              f"지어내기 {s['made_up']}/{s['hidden']}, 검증 손실 {loss}")
    best = pick(scores)
    print(f"고른 것: {best} ({adapter_file(best)})")
    if all(x[0] < PASS_RATE * len(truth) for x in scores.values()):
        print("모든 후보가 검증에서 95% 미만이다. 프로토콜 §3에 따라 후보 C를 학습한다.")


if __name__ == "__main__":
    main()
