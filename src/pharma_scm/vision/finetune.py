import argparse
import json
import random
import subprocess
import sys

from .common import (DATA_DIR, FIELDS, MAX_ANSWER_TOKENS, PROMPT, append_jsonl, image_path,
                     parse_answer, read_jsonl, split_dir)
from .labels import SEED, plan
from .read_local import MODEL

FT_DIR = DATA_DIR / "ft"
CANDIDATES = {"A": {"rank": 8, "lr": 1e-5, "vision": False},
              "B": {"rank": 16, "lr": 5e-5, "vision": False},
              "C": {"rank": 16, "lr": 5e-5, "vision": True}}
PILOT_ROWS = 20


def example(split, row):
    answer = json.dumps({k: row["truth"][k] for k in FIELDS}, ensure_ascii=False)
    return {"images": [str(image_path(split, row))],
            "messages": [{"role": "user", "content": PROMPT}, {"role": "assistant", "content": answer}]}


def held_out_lots():
    return {r["label"]["lot"] for s in ("val", "test", "test2", "dev") for r in plan(s)}


def training_rows(rows, held):
    rows = [r for r in rows if r["label"]["lot"] not in held]
    random.Random(SEED).shuffle(rows)
    return rows


def write(folder, train, val):
    folder.mkdir(parents=True, exist_ok=True)
    for name, split, rows in (("train", "train", train), ("validation", "val", val)):
        path = folder / f"{name}.jsonl"
        path.unlink(missing_ok=True)
        for r in rows:
            append_jsonl(path, example(split, r))
        print(f"{path}: {len(rows)}개")


def build_data():
    rows = {s: read_jsonl(split_dir(s) / "truth.jsonl") for s in ("train", "val")}
    if not all(rows.values()):
        raise SystemExit("labels train, labels val을 먼저 실행한다.")
    train = training_rows(rows["train"], held_out_lots())
    write(FT_DIR / "full", train, rows["val"])
    write(FT_DIR / "pilot", train[:PILOT_ROWS], rows["val"][:4])


def train_command(name, pilot, iters, save_every, grad_checkpoint):
    c = CANDIDATES[name]
    out = FT_DIR / "adapters" / (f"pilot_{name}" if pilot else name) / "adapters.safetensors"
    cmd = [sys.executable, "-m", "mlx_vlm.train", "--model", MODEL, "--data", str(FT_DIR / ("pilot" if pilot else "full")),
           "--train-on-completions", "--batch-size", "1", "--iters", str(iters), "--seed", str(SEED),
           "--lora-rank", str(c["rank"]), "--learning-rate", str(c["lr"]), "--adapter-file", str(out),
           "--steps-per-report", "5" if pilot else "50", "--steps-per-save", str(save_every),
           "--steps-per-eval", str(save_every), "--val-batches", "4" if pilot else "60"]
    if c["vision"]:
        cmd.append("--train-vision")
    if grad_checkpoint:
        cmd.append("--grad-checkpoint")
    return cmd, out


def check(adapter):
    import mlx.core as mx
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from mlx_vlm.utils import prepare_inputs

    row = read_jsonl(split_dir("val") / "truth.jsonl")[0]
    logits = []
    for path in (None, adapter):
        model, processor = load(MODEL, adapter_path=path)
        model.eval()
        prompt = apply_chat_template(processor, model.config, PROMPT, num_images=1)
        inputs = prepare_inputs(processor, images=[str(image_path("val", row))], prompts=[prompt],
                                image_token_index=model.config.image_token_id)
        ids, pixels, mask = inputs.pop("input_ids"), inputs.pop("pixel_values"), inputs.pop("attention_mask")
        out = model(ids, pixels, mask, **inputs).logits[0, -1].astype(mx.float32)
        mx.eval(out)
        logits.append(out)
        print(f"{'원본' if path is None else '어댑터'}: 입력 토큰 {ids.shape[1]}개")
        if path:
            res = generate(model, processor, prompt, image=str(image_path("val", row)),
                           max_tokens=MAX_ANSWER_TOKENS, temperature=0.0, verbose=False)
            print(f"어댑터 답: {parse_answer(res.text)}")
        del model
    print(f"출력 계산 차이(최댓값): {mx.max(mx.abs(logits[0] - logits[1])).item():.4f}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="step", required=True)
    sub.add_parser("data")
    t = sub.add_parser("train")
    t.add_argument("name", choices=list(CANDIDATES))
    t.add_argument("--pilot", action="store_true")
    t.add_argument("--iters", type=int)
    t.add_argument("--save-every", type=int)
    t.add_argument("--grad-checkpoint", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("adapter")
    a = ap.parse_args()
    if a.step == "data":
        build_data()
    elif a.step == "check":
        check(a.adapter)
    else:
        iters = 20 if a.pilot else a.iters
        if not iters:
            raise SystemExit("--iters를 준다(파일럿에서 잰 시간으로 정함).")
        cmd, out = train_command(a.name, a.pilot, iters, a.save_every or (20 if a.pilot else iters // 2), a.grad_checkpoint)
        if out.exists():
            raise SystemExit(f"{out}이 이미 있다. 덮어쓰지 않는다.")
        out.parent.mkdir(parents=True, exist_ok=True)
        print(" ".join(cmd), flush=True)
        subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
