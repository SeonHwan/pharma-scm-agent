import argparse
import shutil
import time
from pathlib import Path

from . import corpus
from .build_train import PILOT_TRAIN, PILOT_VALID, TRAIN, VALID
from .gen_train import SEED, read_jsonl
from .models import load_dense

BATCH = 16
EPOCHS = 2
LR = 1e-5
TOP_LAYERS = 6
MAX_SEQ = 512
EVALS = 4
COLUMNS = ["anchor", "positive", "negative"]
METRIC = "eval_valid_cosine_accuracy@1"


def freeze(model, top_layers):
    for p in model.parameters():
        p.requires_grad = False
    for layer in model[0].auto_model.encoder.layer[-top_layers:]:
        for p in layer.parameters():
            p.requires_grad = True
    return (sum(p.numel() for p in model.parameters() if p.requires_grad),
            sum(p.numel() for p in model.parameters()))


def best_checkpoint(history):
    by_step = {}
    for h in history:
        by_step.setdefault(h["step"], {}).update(h)
    evals = [(s, h) for s, h in by_step.items() if METRIC in h and "eval_loss" in h]
    return max(evals, key=lambda t: (t[1][METRIC], -t[1]["eval_loss"]))[0]


def valid_evaluator(secs, valid):
    from sentence_transformers.evaluation import InformationRetrievalEvaluator

    queries = {str(i): r["anchor"] for i, r in enumerate(valid)}
    docs = {s["section_id"]: corpus.section_text(s) for s in secs}
    relevant = {str(i): {r["section_id"]} for i, r in enumerate(valid)}
    return InformationRetrievalEvaluator(queries, docs, relevant, name="valid", accuracy_at_k=[1],
                                         precision_recall_at_k=[1], mrr_at_k=[10], ndcg_at_k=[10],
                                         map_at_k=[10])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--pilot", action="store_true", help="파일럿 파일로 학습")
    ap.add_argument("--limit", type=int, help="학습 샘플 수 제한(파일럿)")
    ap.add_argument("--steps", type=int, help="스텝 수 제한(파일럿)")
    ap.add_argument("--batch", type=int, default=BATCH)
    ap.add_argument("--layers", type=int, default=TOP_LAYERS)
    a = ap.parse_args()

    import torch
    from datasets import Dataset
    from sentence_transformers import SentenceTransformerTrainer, SentenceTransformerTrainingArguments
    from sentence_transformers.losses import MultipleNegativesRankingLoss
    from sentence_transformers.training_args import BatchSamplers
    from transformers import TrainerCallback

    out = Path(a.out)
    if (out / "model").exists():
        raise SystemExit(f"{out / 'model'}이 이미 있다. 다른 --out을 쓴다.")
    train_path, valid_path = (PILOT_TRAIN, PILOT_VALID) if a.pilot else (TRAIN, VALID)
    train, valid = read_jsonl(train_path)[:a.limit], read_jsonl(valid_path)
    secs = corpus.load_corpus()
    model = load_dense("mps" if torch.backends.mps.is_available() else "cpu")
    model.max_seq_length = MAX_SEQ
    model[0].auto_model.set_attn_implementation("eager")
    trainable, total = freeze(model, a.layers)
    steps = a.steps or -(-len(train) // a.batch) * EPOCHS
    every = max(steps // EVALS, 1)
    print(f"학습 {len(train)}개, 검증 {len(valid)}개, {steps}스텝, "
          f"학습 가중치 {trainable / 1e6:.1f}M / {total / 1e6:.1f}M", flush=True)

    peak = [0]

    class Memory(TrainerCallback):
        def on_step_end(self, args, state, control, **kw):
            if torch.backends.mps.is_available():
                peak[0] = max(peak[0], torch.mps.driver_allocated_memory())

    args = SentenceTransformerTrainingArguments(
        output_dir=str(out / "checkpoints"), max_steps=steps, per_device_train_batch_size=a.batch,
        per_device_eval_batch_size=a.batch, learning_rate=LR, warmup_steps=max(steps // 10, 1),
        eval_strategy="steps", eval_steps=every, save_strategy="steps", save_steps=every,
        save_only_model=True, logging_steps=max(steps // 20, 1), seed=SEED,
        batch_sampler=BatchSamplers.NO_DUPLICATES, report_to="none", dataloader_pin_memory=False,
    )

    def columns(rows):
        return Dataset.from_list([{k: r[k] for k in COLUMNS} for r in rows])

    trainer = SentenceTransformerTrainer(
        model=model, args=args, train_dataset=columns(train), eval_dataset=columns(valid),
        loss=MultipleNegativesRankingLoss(model), evaluator=valid_evaluator(secs, valid), callbacks=[Memory()],
    )
    started = time.time()
    trainer.train()
    step = best_checkpoint(trainer.state.log_history)
    shutil.copytree(out / "checkpoints" / f"checkpoint-{step}", out / "model")
    print(f"{time.time() - started:.0f}초, MPS 최대 할당 {peak[0] / 1e9:.1f}GB, 고른 스텝 {step} → {out / 'model'}")


if __name__ == "__main__":
    main()
