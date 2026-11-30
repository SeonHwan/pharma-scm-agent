"""LLM judge(judge_v1): 답 본문이 도구 결과에 근거하는지(C1), 최종 답 줄이 본문 결론과 같은지(C2) 판정.

- 정답 여부는 판정하지 않음(규칙 채점기 몫). judge는 정답표를 보지 않음.
- 기본 실행은 비용 추정만 함. `--run`을 붙여야 API 호출.
- 결과: data/judge_runs/<judge_run_id>/<항목>.json. 이미 있는 항목은 건너뜀(이어서 실행).

실행 예:
  uv run python -m pharma_scm.evalset.judge --set dev --judge opus           # 추정만
  uv run python -m pharma_scm.evalset.judge --set dev --judge opus --run --budget 3
"""

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor

from .. import config

JUDGE_VERSION = "judge_v1"

SYSTEM = """당신은 제약 재고 질의 에이전트의 답을 검사하는 채점자입니다.
입력으로 질문, 에이전트의 도구 호출 기록(도구 이름, 인자, 결과 원문), 에이전트의 답이 주어집니다.
답이 맞는지는 판정하지 않습니다. 정답표는 주어지지 않으며, 질문의 조건을 제대로 해석했는지도 보지 않습니다.
아래 두 기준만 각각 pass 또는 fail로 판정합니다.

## 에이전트가 미리 아는 사실(근거가 있는 것으로 봄)
에이전트는 도구 결과 말고도 아래 사실을 시스템 프롬프트와 도구 설명으로 알고 있습니다. 이 사실과 질문에 적힌 값을 언급하는 것은 근거 있는 주장입니다.
- 데이터는 합성 데이터이고, 기준일은 2026-11-01입니다.
- 결품 도구(get_shortage)는 openFDA 결품 스냅샷(2026-11-02)을 조회합니다.
- DB 테이블·컬럼 이름과 그 정의, 도구 이름과 용도.

## C1 근거
답 본문(마지막 `최종 답:` 줄 포함)의 사실 주장이 모두 도구 결과(또는 위의 미리 아는 사실, 질문)에 있거나, 도구 결과에서 단순 계산(합, 개수, 차, 비율)으로 나오면 pass.
- 사실 주장: 수치, SKU, 성분명, 결품 상태, 규정 섹션 id, 날짜, 개수.
- 도구 결과에 없는 값, 조회하지 않은 SKU나 섹션, 도구 결과와 다른 상태가 하나라도 있으면 fail.
- 쉼표, 단위, 반올림 표기 차이(142908과 142,908, 0.4567과 0.46)는 같은 값으로 봅니다.
- 도구 인자(SQL 조건 등)를 설명하는 문장은 사실 주장이 아닙니다. 인자와 다르게 설명했을 때만 fail.
- fail이면 근거 없는 주장을 답에서 그대로 옮겨 c1_unsupported에 넣습니다. pass이면 빈 배열.

## C2 일치
마지막 `최종 답:` 줄이 본문의 결론과 같으면 pass. 본문에 결론이 없고 최종 답 줄만 있으면 pass.
- 최종 답 줄은 정해진 형식만 담습니다: 수치 하나, 결품 상태, SKU 목록, 근거 규정 섹션 id, `거절`. 형식 때문에 결론의 일부(담당자, 기한, 이유 등)만 적힌 것은 불일치가 아닙니다.
- 규정 질문은 최종 답 줄의 섹션 id가 본문에서 결론의 근거로 든 섹션과 같으면 pass입니다.
- 최종 답 줄의 값이 본문의 값과 다르거나, 본문이 근거로 들지 않은 섹션·SKU·값일 때 fail입니다.
- fail이면 무엇이 다른지 c2_reason에 한두 문장으로 씁니다. pass이면 빈 문자열.

결과는 지정된 JSON 형식으로만 답합니다."""

JUDGE_PROMPT_SHA = hashlib.sha256(SYSTEM.encode("utf-8")).hexdigest()[:12]

SCHEMA = {
    "type": "object",
    "properties": {
        "c1": {"type": "string", "enum": ["pass", "fail"]},
        "c1_unsupported": {"type": "array", "items": {"type": "string"}},
        "c2": {"type": "string", "enum": ["pass", "fail"]},
        "c2_reason": {"type": "string"},
    },
    "required": ["c1", "c1_unsupported", "c2", "c2_reason"],
    "additionalProperties": False,
}

# 별칭: (제공사, 모델 ID, 입력 단가, 출력 단가). 단가는 100만 토큰당 달러(공시 단가, 2026-11-30 확인).
JUDGES = {
    "opus": ("anthropic", "claude-opus-5-5", 4.0, 20.0),
    "sonnet": ("anthropic", "claude-sonnet-5-5", 2.0, 10.0),
    "haiku": ("anthropic", "claude-haiku-5-5", 0.10, 0.50),
    "gpt": ("openai", "gpt-6.2-sol", 2.0, 10.0),
}
EFFORT = "medium"
MAX_TOKENS = 16000
EST_OUTPUT_TOKENS = 800  # 판정 JSON + 생각 토큰 추정
WORKERS = 4

JUDGE_DIR = config.ROOT / "data" / "judge_runs"


def render_item(rec):
    """judge와 사람 판정 시트가 같은 형태로 보는 입력."""
    parts = [f"<question>\n{rec['question']}\n</question>", "<tool_calls>"]
    for i, t in enumerate(rec.get("tool_calls") or [], 1):
        args = json.dumps(t.get("args"), ensure_ascii=False)
        res = t.get("result")
        res = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)
        parts.append(f'<tool_call n="{i}" name="{t.get("name")}">\n<args>{args}</args>\n'
                     f"<result>\n{res}\n</result>\n</tool_call>")
    parts.append("</tool_calls>")
    parts.append(f"<answer>\n{rec.get('answer') or ''}\n</answer>")
    return "\n".join(parts)


def check_verdict(v):
    """판정 JSON 검사. 반환: (정상 여부, 문제 설명). 실패 판정에 근거가 없으면 형식 오류."""
    if not isinstance(v, dict) or set(v) != set(SCHEMA["required"]):
        return False, f"키가 다름: {sorted(v) if isinstance(v, dict) else type(v).__name__}"
    if v["c1"] not in ("pass", "fail") or v["c2"] not in ("pass", "fail"):
        return False, "판정 값이 pass/fail이 아님"
    if v["c1"] == "fail" and not [x for x in v["c1_unsupported"] if str(x).strip()]:
        return False, "C1 실패인데 근거 주장이 비어 있음"
    if v["c2"] == "fail" and not str(v["c2_reason"]).strip():
        return False, "C2 실패인데 이유가 비어 있음"
    return True, ""


def overall(v):
    return "pass" if v["c1"] == "pass" and v["c2"] == "pass" else "fail"


def call_anthropic(client, model, text):
    t0 = time.time()
    resp = client.messages.create(
        model=model, max_tokens=MAX_TOKENS,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": text}],
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    u = resp.usage
    usage = {"input": u.input_tokens, "output": u.output_tokens,
             "cache_write": u.cache_creation_input_tokens or 0,
             "cache_read": u.cache_read_input_tokens or 0}
    meta = {"stop_reason": resp.stop_reason, "request_id": resp._request_id,
            "latency_s": round(time.time() - t0, 2)}
    if resp.stop_reason != "end_turn":
        return None, usage, meta, f"stop_reason={resp.stop_reason}"
    out = "".join(b.text for b in resp.content if b.type == "text")
    return out, usage, meta, None


def call_openai(client, model, text):
    t0 = time.time()
    resp = client.responses.create(
        model=model, instructions=SYSTEM, input=text, max_output_tokens=MAX_TOKENS, store=False,
        reasoning={"effort": EFFORT},
        text={"format": {"type": "json_schema", "name": "judge_verdict", "schema": SCHEMA,
                         "strict": True}},
    )
    u = resp.usage.model_dump() if resp.usage else {}
    cached = (u.get("input_tokens_details") or {}).get("cached_tokens", 0)
    usage = {"input": u.get("input_tokens", 0), "output": u.get("output_tokens", 0),
             "cache_write": 0, "cache_read": cached,
             "reasoning": (u.get("output_tokens_details") or {}).get("reasoning_tokens", 0)}
    meta = {"status": resp.status, "response_id": resp.id, "latency_s": round(time.time() - t0, 2)}
    if resp.status != "completed":
        return None, usage, meta, f"status={resp.status}"
    return resp.output_text, usage, meta, None


def cost(judge, usage):
    """실제 사용량으로 계산한 비용(달러). Anthropic input_tokens는 캐시 안 된 입력만 셈."""
    provider, _, p_in, p_out = JUDGES[judge]
    if provider == "anthropic":
        inp = usage["input"] * p_in + usage["cache_write"] * p_in * 1.25 + usage["cache_read"] * p_in * 0.1
    else:  # OpenAI input_tokens는 캐시 읽기를 포함
        inp = (usage["input"] - usage["cache_read"]) * p_in + usage["cache_read"] * p_in * 0.05
    return (inp + usage["output"] * p_out) / 1e6


class AccountError(RuntimeError):
    """잔액 부족·인증 실패. 판정 불가로 남기지 않고 실행을 멈춤(재시도해도 같은 결과)."""


ACCOUNT_MARKERS = ("credit balance", "insufficient_quota", "authentication", "permission", "billing")


def is_account_error(e):
    status = getattr(e, "status_code", None)
    return status in (401, 403) or any(m in str(e).lower() for m in ACCOUNT_MARKERS)


def judge_one(judge, client, item):
    """항목 하나 판정. 호출이나 파싱이 실패하면 한 번 다시 시도하고, 그래도 실패면 error를 남김."""
    provider, model, _, _ = JUDGES[judge]
    call = call_anthropic if provider == "anthropic" else call_openai
    text = render_item(item["record"])
    rec = {"item_id": item["item_id"], "judge": judge, "model": model, "provider": provider,
           "judge_version": JUDGE_VERSION, "prompt_sha": JUDGE_PROMPT_SHA, "effort": EFFORT,
           "meta": item["meta"], "attempts": [], "verdict": None, "overall": None, "error": None,
           "usage": {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0}}
    for _ in range(2):
        try:
            out, usage, meta, err = call(client, model, text)
        except Exception as e:  # 네트워크·API 오류도 같은 규칙(한 번 재시도)으로 처리
            if is_account_error(e):
                raise AccountError(f"{type(e).__name__}: {e}") from e
            out, usage, meta, err = None, {}, {}, f"{type(e).__name__}: {e}"
        for k in rec["usage"]:
            rec["usage"][k] += usage.get(k, 0)
        if err is None:
            try:
                v = json.loads(out)
                ok, why = check_verdict(v)
                err = None if ok else f"형식 오류: {why}"
            except json.JSONDecodeError as e:
                err = f"JSON 파싱 실패: {e}"
        rec["attempts"].append({**meta, "error": err})
        if err is None:
            rec["verdict"], rec["overall"] = v, overall(v)
            break
        rec["error"] = err
    else:
        rec["overall"] = "unjudged"  # 판정 불가는 합격 기준에서 실패로 셈
    if rec["verdict"] is not None:
        rec["error"] = None
    rec["cost_usd"] = round(cost(judge, rec["usage"]), 6)
    return rec


def make_client(provider):
    config.load_env()
    if provider == "anthropic":
        import anthropic

        return anthropic.Anthropic()
    from openai import OpenAI

    return OpenAI()


def safe_name(item_id):
    return item_id.replace("/", "__").replace(":", "_")


def estimate(items, judge, batch=False):
    """글자 수로 토큰을 추정(한국어는 1글자가 약 1토큰, JSON은 더 적으므로 상한 쪽)."""
    _, model, p_in, p_out = JUDGES[judge]
    n = len(items)
    in_chars = sum(len(SYSTEM) + len(render_item(it["record"])) for it in items)
    c = (in_chars * p_in + n * EST_OUTPUT_TOKENS * p_out) / 1e6
    return {"model": model, "calls": n, "input_chars": in_chars, "cost_usd": c / 2 if batch else c}


def run(items, judge, judge_run_id, budget):
    provider = JUDGES[judge][0]
    out_dir = JUDGE_DIR / judge_run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [it for it in items if not (out_dir / f"{safe_name(it['item_id'])}.json").exists()]
    print(f"{judge_run_id}: 전체 {len(items)}, 남은 {len(todo)}, 예산 ${budget:.2f}")
    client = make_client(provider)
    spent, done = 0.0, 0
    with ThreadPoolExecutor(WORKERS) as ex:
        for k in range(0, len(todo), WORKERS):
            if spent >= budget:
                print(f"예산 ${budget:.2f}에 닿아 멈춤(사용 ${spent:.3f}, 완료 {done}). 다시 실행하면 이어서 함")
                return
            futs = [ex.submit(judge_one, judge, client, it) for it in todo[k:k + WORKERS]]
            stop = None
            for f in futs:
                try:
                    rec = f.result()
                except AccountError as e:
                    stop = e
                    continue
                (out_dir / f"{safe_name(rec['item_id'])}.json").write_text(
                    json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
                spent += rec["cost_usd"]
                done += 1
                if rec["error"]:
                    print(f"  판정 불가 {rec['item_id']}: {rec['error']}")
            if stop:
                print(f"계정 오류로 멈춤(완료 {done}, 사용 ${spent:.3f}). 해결 후 다시 실행하면 이어서 함: {stop}")
                return
    print(f"완료 {done}, 이번 실행 비용 약 ${spent:.3f}")


def main():
    from .make_judge_controls import SETS, load_set

    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=sorted(SETS))
    ap.add_argument("--judge", required=True, choices=sorted(JUDGES))
    ap.add_argument("--repeat", type=int, default=1, help="반복 번호(재현성 측정용, run_id에 붙음)")
    ap.add_argument("--run", action="store_true", help="실제로 API를 호출(기본은 추정만)")
    ap.add_argument("--budget", type=float, default=2.0, help="이번 실행의 비용 상한(달러)")
    a = ap.parse_args()
    items = load_set(a.set)
    run_id = f"{a.set}_{a.judge}_{JUDGE_PROMPT_SHA[:8]}_r{a.repeat}"
    est = estimate(items, a.judge)
    print(f"{JUDGE_VERSION} 프롬프트 {JUDGE_PROMPT_SHA}, 판정 모델 {est['model']}, effort {EFFORT}")
    print(f"대상 {a.set}: {est['calls']}건, 입력 약 {est['input_chars']:,}자, "
          f"추정 비용 약 ${est['cost_usd']:.2f}(출력 건당 {EST_OUTPUT_TOKENS}토큰 가정, 캐시 할인 제외)")
    if a.run:
        run(items, a.judge, run_id, a.budget)


if __name__ == "__main__":
    main()
