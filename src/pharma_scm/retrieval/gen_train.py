import argparse
import json
import random
import re
import time

from .. import config
from . import corpus
from .gen_queries import render_corpus
from .verify_queries import INSTRUCTION as VERIFY_INSTRUCTION
from .verify_queries import parse_json_array, user_input, validate

MODEL = "gpt-6.2-sol"
EFFORT = "low"
MAX_OUTPUT_TOKENS = 16000
PRICE_IN, PRICE_CACHED, PRICE_OUT = 2.0, 0.10, 10.0
BUDGET = 4.0
PER_SECTION = 8
BATCH = 25
SEED = 20261223
PILOT_SECTIONS = 5

TRAIN_DIR = config.ROOT / "eval" / "rag" / "train"
QUESTIONS = TRAIN_DIR / "questions.jsonl"
VERIFIED = TRAIN_DIR / "verification.jsonl"
LOG = TRAIN_DIR / "log.jsonl"

INSTRUCTION = f"""의약품 물류센터 직원들이 사내 규정 검색창에 입력할 법한 질문을 모은다.
[대상 섹션] 하나를 읽고, 그 섹션을 보면 답할 수 있는 질문을 {PER_SECTION}개 만든다.

- 질문마다 말투를 다르게 한다. 짧은 키워드식, 구어체, 줄임말, 겪고 있는 상황을 설명한 뒤 묻기, 존댓말 문장 등을 섞는다.
- 절반 이상은 섹션에 나오는 단어를 다른 말로 바꿔 쓴다.
- 섹션 안의 서로 다른 내용(수치, 기한, 담당자, 조건, 절차)을 골고루 묻는다.
- [같은 문서의 다른 섹션]으로도 답할 수 있는 질문은 만들지 않는다.
- 답을 질문에 쓰지 않는다. 섹션 번호와 문서 번호도 쓰지 않는다.

출력은 질문 문자열의 JSON 배열 하나다. 설명을 붙이지 않는다.
"""


def read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def append_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def cost(usage):
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
    return ((usage.get("input_tokens", 0) - cached) * PRICE_IN + cached * PRICE_CACHED
            + usage.get("output_tokens", 0) * PRICE_OUT) / 1e6


def spent():
    return sum(cost(r["usage"]) for r in read_jsonl(LOG))


def pick_sections(secs, pilot):
    if not pilot:
        return secs
    ids = set(random.Random(SEED).sample([s["section_id"] for s in secs], PILOT_SECTIONS))
    return [s for s in secs if s["section_id"] in ids]


def generate_input(sec, secs):
    others = [s for s in secs if s["doc_id"] == sec["doc_id"] and s is not sec]
    lines = "\n".join(f"- {s['title']}: {s['body']}" for s in others)
    return f"[대상 섹션] {sec['doc_title']} > {sec['title']}\n{sec['body']}\n\n[같은 문서의 다른 섹션]\n{lines}"


def check_questions(items):
    out = []
    for q in items:
        if not isinstance(q, str):
            continue
        q = q.strip()
        if 5 <= len(q) <= 150 and not re.search(r"SOP-\d", q) and q not in out:
            out.append(q)
    return out[:PER_SECTION]


def call(client, instructions, text, stage):
    if spent() >= BUDGET:
        raise SystemExit(f"누적 비용 ${spent():.2f}가 상한 ${BUDGET}에 닿았다. 중단한다.")
    started = time.time()
    resp = client.responses.create(model=MODEL, instructions=instructions, input=text, store=False,
                                   reasoning={"effort": EFFORT}, max_output_tokens=MAX_OUTPUT_TOKENS)
    usage = resp.usage.model_dump() if resp.usage else {}
    append_jsonl(LOG, [{"stage": stage, "model": MODEL, "status": resp.status, "usage": usage,
                        "seconds": round(time.time() - started, 1), "response_id": resp.id}])
    if resp.status != "completed":
        raise SystemExit(f"{stage}: 상태가 {resp.status}다. usage={usage}")
    return parse_json_array(resp.output_text)


def make_client():
    from openai import OpenAI

    config.load_env()
    return OpenAI()


def generate(secs, pilot, run):
    done = {r["section_id"] for r in read_jsonl(QUESTIONS)}
    todo = [s for s in pick_sections(secs, pilot) if s["section_id"] not in done]
    if not run:
        chars = sum(len(INSTRUCTION) + len(generate_input(s, secs)) for s in todo)
        print(f"생성: 호출 {len(todo)}회, 입력 약 {chars:,}토큰, "
              f"비용 약 ${chars * PRICE_IN / 1e6 + len(todo) * 700 * PRICE_OUT / 1e6:.2f}"
              f"~${chars * PRICE_IN / 1e6 + len(todo) * 1500 * PRICE_OUT / 1e6:.2f} (누적 ${spent():.2f})")
        return
    client = make_client()
    for sec in todo:
        qs = check_questions(call(client, INSTRUCTION, generate_input(sec, secs), "generate"))
        append_jsonl(QUESTIONS, [{"section_id": sec["section_id"], "query": q} for q in qs])
        print(f"{sec['section_id']}: 질문 {len(qs)}개 (누적 ${spent():.2f})", flush=True)


def verify_todo():
    from .build_train import dedupe, eval_queries

    kept = dedupe(read_jsonl(QUESTIONS), eval_queries())[0]
    done = {r["query"] for r in read_jsonl(VERIFIED)}
    todo = [r for r in kept if r["query"] not in done]
    random.Random(SEED).shuffle(todo)
    return todo


def verify(secs, run):
    todo = verify_todo()
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    instructions = VERIFY_INSTRUCTION + "\n" + render_corpus(secs)
    if not run:
        n = len(batches)
        in_cost = n * len(instructions) * PRICE_IN / 1e6
        cached = (len(instructions) * PRICE_IN + max(n - 1, 0) * len(instructions) * PRICE_CACHED) / 1e6
        print(f"검증: 질문 {len(todo)}개, 호출 {n}회, 고정 입력 약 {len(instructions):,}토큰, "
              f"비용 약 ${(cached if n else 0) + n * 1500 * PRICE_OUT / 1e6:.2f}"
              f"~${in_cost + n * 4000 * PRICE_OUT / 1e6:.2f} (누적 ${spent():.2f})")
        return
    client = make_client()
    valid_ids = {s["section_id"] for s in secs}
    for k, batch in enumerate(batches, 1):
        items = call(client, instructions, user_input(batch), "verify")
        problems = validate(items, batch, valid_ids)
        if problems:
            raise SystemExit(f"묶음 {k}: 검사 문제, 저장하지 않고 중단: {problems[:3]}")
        append_jsonl(VERIFIED, [{"section_id": r["section_id"], "query": r["query"],
                                 "verifier_sections": item["sections"]} for r, item in zip(batch, items)])
        miss = sum(r["section_id"] not in item["sections"] for r, item in zip(batch, items))
        print(f"묶음 {k}/{len(batches)}: {len(batch)}개, 정답을 고르지 않음 {miss} (누적 ${spent():.2f})", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["generate", "verify"])
    ap.add_argument("--run", action="store_true", help="실제로 API를 호출(기본은 추정만)")
    ap.add_argument("--pilot", action="store_true", help=f"섹션 {PILOT_SECTIONS}개만 생성")
    a = ap.parse_args()
    secs = corpus.load_corpus()
    if a.stage == "generate":
        generate(secs, a.pilot, a.run)
    else:
        verify(secs, a.run)


if __name__ == "__main__":
    main()
