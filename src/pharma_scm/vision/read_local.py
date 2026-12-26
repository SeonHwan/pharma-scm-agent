import argparse
import time

from .common import MAX_ANSWER_TOKENS, PROMPT, RESULT_DIR, append_jsonl, image_path, parse_answer, pending

MODEL = "mlx-community/Qwen2.5-VL-7B-Instruct-4bit"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["dev", "test", "val", "test2"])
    ap.add_argument("--adapter", help="LoRA 어댑터 파일. 결과는 --name으로 구분해 저장")
    ap.add_argument("--name", default="local")
    ap.add_argument("--pilot", action="store_true")
    a = ap.parse_args()
    if bool(a.adapter) == (a.name == "local"):
        raise SystemExit("어댑터를 쓸 때는 --name을 따로 준다(원본 결과와 섞이지 않게).")
    out = RESULT_DIR / f"{a.name}_{a.split}{'_pilot' if a.pilot else ''}.jsonl"
    todo = pending(a.split, a.pilot, out)

    import mlx.core as mx
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template

    model, processor = load(MODEL, adapter_path=a.adapter)
    prompt = apply_chat_template(processor, model.config, PROMPT, num_images=1)
    for row in todo:
        started = time.time()
        res = generate(model, processor, prompt, image=str(image_path(a.split, row)),
                       max_tokens=MAX_ANSWER_TOKENS, temperature=0.0, verbose=False)
        append_jsonl(out, {"id": row["id"], "fields": parse_answer(res.text), "raw": res.text,
                           "seconds": round(time.time() - started, 2)})
        print(f"{row['id']} {time.time() - started:.1f}초", flush=True)
    print(f"최대 메모리 {mx.get_peak_memory() / 1e9:.1f}GB, 저장: {out}")


if __name__ == "__main__":
    main()
