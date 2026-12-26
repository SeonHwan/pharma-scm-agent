import argparse
import base64
import time

from .. import config
from .common import (MAX_ANSWER_TOKENS, PROMPT, RESULT_DIR, append_jsonl, image_path, parse_answer, pending,
                     read_jsonl)

MODEL = "claude-opus-5-6"
PRICE_IN, PRICE_OUT = 4.0, 20.0
BUDGET = 6.0
LOG = RESULT_DIR / "claude_usage.jsonl"


def spent():
    return sum((r["input_tokens"] * PRICE_IN + r["output_tokens"] * PRICE_OUT) / 1e6 for r in read_jsonl(LOG))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["dev", "test"])
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    out = RESULT_DIR / f"claude_{a.split}{'_pilot' if a.pilot else ''}.jsonl"
    todo = pending(a.split, a.pilot, out)
    if not a.run:
        lo, hi = (len(todo) * (1000 * PRICE_IN + n * PRICE_OUT) / 1e6 for n in (150, 500))
        print(f"{MODEL}: 호출 {len(todo)}회, 비용 약 ${lo:.2f}~${hi:.2f} (누적 ${spent():.2f}, 상한 ${BUDGET})")
        return

    import anthropic

    config.load_env()
    client = anthropic.Anthropic()
    for row in todo:
        if spent() >= BUDGET:
            raise SystemExit(f"누적 비용 ${spent():.2f}가 상한에 닿았다. 중단한다.")
        data = base64.standard_b64encode(image_path(a.split, row).read_bytes()).decode()
        started = time.time()
        resp = client.messages.create(
            model=MODEL, max_tokens=MAX_ANSWER_TOKENS, output_config={"effort": "low"},
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}},
                {"type": "text", "text": PROMPT}]}],
        )
        append_jsonl(LOG, {"id": row["id"], "split": a.split, "input_tokens": resp.usage.input_tokens,
                           "output_tokens": resp.usage.output_tokens, "stop_reason": resp.stop_reason})
        text = "".join(b.text for b in resp.content if b.type == "text")
        append_jsonl(out, {"id": row["id"], "fields": parse_answer(text), "raw": text,
                           "seconds": round(time.time() - started, 2)})
        print(f"{row['id']} 입력 {resp.usage.input_tokens} 출력 {resp.usage.output_tokens} (누적 ${spent():.3f})",
              flush=True)
    print(f"저장: {out}")


if __name__ == "__main__":
    main()
