import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EVAL_DIR = ROOT / "eval" / "vision"
RESULT_DIR = EVAL_DIR / "results"
DATA_DIR = ROOT / "data" / "vision"
FIELDS = ["product", "sku", "lot", "expiry", "quantity"]
UNREADABLE = "UNREADABLE"
MAX_ANSWER_TOKENS = 2000

PROMPT = """이 이미지는 의약품 입고 상자의 라벨이다. 다음 5개 항목을 라벨에 적힌 그대로 읽는다.

- product: 제품명
- sku: 품목코드(SKU)
- lot: 로트번호(제조번호). 숫자 0과 알파벳 O, 숫자 1과 알파벳 I, 숫자 8과 알파벳 B를 구분한다
- expiry: 유통기한(사용기한). YYYY-MM-DD 형식으로 바꾼다
- quantity: 수량(숫자만)

가려지거나 흐려서 읽을 수 없는 항목은 추측하지 말고 "UNREADABLE"이라고 쓴다.
설명 없이 JSON 객체 하나만 출력한다. 키는 product, sku, lot, expiry, quantity다."""


def split_dir(split):
    return (DATA_DIR if split in ("train", "val") else EVAL_DIR) / split


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def append_jsonl(path, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def parse_answer(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except ValueError:
        return None
    return {k: str(obj.get(k, UNREADABLE)) for k in FIELDS}


def labels_to_read(split, pilot):
    rows = read_jsonl(split_dir(split) / "truth.jsonl")
    if not rows:
        raise SystemExit(f"{split} 라벨이 없다. labels를 먼저 실행한다.")
    if not pilot:
        return rows
    first = {}
    for r in rows:
        first.setdefault(r["condition"], r)
    return list(first.values())


def pending(split, pilot, out):
    done = {r["id"] for r in read_jsonl(out)}
    return [r for r in labels_to_read(split, pilot) if r["id"] not in done]


def image_path(split, row):
    return split_dir(split) / f"{row['id']}.png"
