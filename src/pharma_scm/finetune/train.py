import argparse
import json
import time
import types

MODEL = "mlx-community/Qwen2.5-7B-Instruct-4bit"
SEED = 20261216
MAX_SEQ = 4096
EPOCHS = 2
ACCUM = 8
EVALS = 4


def turn_samples(dialog, tokenizer):
    messages, tools = dialog["messages"], dialog["tools"]
    kw = {"tools": tools, "return_dict": False, "enable_thinking": False}
    out = []
    for i, m in enumerate(messages):
        if m["role"] != "assistant":
            continue
        full = list(tokenizer.apply_chat_template(messages[:i + 1], **kw))
        prompt = list(tokenizer.apply_chat_template(messages[:i], add_generation_prompt=True, **kw))
        if full[:len(prompt)] != prompt:
            raise ValueError(f"{dialog['id']}: 입력 부분의 토큰이 서빙 때와 다름")
        out.append((full, len(prompt)))
    return out


def load_samples(path, tokenizer):
    items = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            items += turn_samples(json.loads(line), tokenizer)
    kept = [x for x in items if len(x[0]) <= MAX_SEQ]
    return kept, len(items) - len(kept)


def schedule(iters):
    updates = max(1, iters // ACCUM)
    return {"name": "cosine_decay", "warmup": round(updates * 0.05), "warmup_init": 0.0,
            "arguments": [1e-5, updates]}


class Samples:

    def __init__(self, items):
        self.items = items

    def __len__(self):
        return len(self.items)

    def __getitem__(self, idx):
        return self.items[idx]

    def process(self, item):
        return item


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--valid", required=True)
    ap.add_argument("--iters", type=int, help="지정하지 않으면 샘플 수 × 2에폭")
    ap.add_argument("--samples", type=int, help="긴 것부터 이 개수만 사용(메모리 확인용)")
    ap.add_argument("--layers", type=int, default=8, help="뒤에서부터 학습할 층 수(-1은 전부)")
    args = ap.parse_args()

    import mlx.core as mx
    import numpy as np
    from mlx_lm import load
    from mlx_lm.lora import CONFIG_DEFAULTS, train_model

    np.random.seed(SEED)
    model, tokenizer = load(MODEL)
    items, over = load_samples(args.data, tokenizer)
    valid, _ = load_samples(args.valid, tokenizer)
    if args.samples:
        items = sorted(items, key=lambda x: -len(x[0]))[:args.samples]
        valid = valid[:4]
    iters = args.iters or len(items) * EPOCHS
    every = max(1, iters // EVALS)
    print(f"학습 샘플 {len(items)}개(길이 초과로 버림 {over}), 검증 {len(valid)}개, {iters}스텝, "
          f"{every}스텝마다 검증·저장", flush=True)

    config = dict(CONFIG_DEFAULTS)
    config.update(
        seed=SEED, fine_tune_type="lora", num_layers=args.layers, model=MODEL, data=args.data, batch_size=1, iters=iters,
        lora_parameters={"rank": 16, "scale": 2.0, "dropout": 0.05},
        learning_rate=1e-5, lr_schedule=schedule(iters), grad_checkpoint=True, grad_accumulation_steps=ACCUM,
        max_seq_length=MAX_SEQ, adapter_path=args.adapter, resume_adapter_file=None,
        steps_per_report=10, steps_per_eval=every, val_batches=-1, save_every=every,
    )
    start = time.time()
    train_model(types.SimpleNamespace(**config), model, Samples(items), Samples(valid))
    print(f"{iters}스텝 {time.time() - start:.0f}초, 최대 메모리 {mx.get_peak_memory() / 1e9:.1f}GB")


if __name__ == "__main__":
    main()
