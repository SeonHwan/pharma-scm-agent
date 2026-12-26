import difflib
import json
import random
import re

import psycopg
import sqlglot
from langchain_core.utils.function_calling import convert_to_openai_tool

from .. import config
from ..agent import tools
from ..agent.prompt import SYSTEM_PROMPT
from ..evalset.grader import grade_answer
from .templates import TARGETS, TEMPLATES

SHADOW_DB = "pharma_shadow"
SEED = 20261216
MAX_SIMILARITY = 0.5
MAX_TRIES = 200
PER_TEMPLATE_MAX = 10
FIX_SHARE = 0.15
EMPTY_SHARE = 0.10
MAX_SET = 30
VALID_SHARE = 0.10
OUT = config.ROOT / "data" / "finetune"
TOOL_SPECS = [convert_to_openai_tool(t) for t in tools.TOOLS]


def check_shadow():
    for dsn in (config.RO_DSN, config.EXT_DSN):
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            name = conn.execute("SELECT current_database()").fetchone()[0]
        if name != SHADOW_DB:
            raise SystemExit(f"학습 데이터는 {SHADOW_DB}에서만 만든다(현재 {name})")


def eval_texts():
    out = []
    for path in sorted((config.ROOT / "eval").glob("questions*.jsonl")):
        out += [json.loads(line)["question"] for line in path.open(encoding="utf-8")]
    return out


def similarity(question, texts):
    return max((difflib.SequenceMatcher(None, question, t).ratio() for t in texts), default=0.0)


class Reject(Exception):
    pass


class Lookup:

    def __init__(self, names, used_texts, skus=()):
        self._names = [n for n in names if not any(n.lower() in t.lower() for t in used_texts)]
        self.skus = list(skus)

    def names(self):
        return self._names


def call(messages, name, args, result, note=""):
    cid = f"call_{len(messages)}"
    messages.append({"role": "assistant", "content": note, "tool_calls": [
        {"id": cid, "type": "function", "function": {"name": name, "arguments": args}}]})
    messages.append({"role": "tool", "tool_call_id": cid, "content": result})


def query(messages, sql, note=""):
    result = tools.run_query_db(sql)
    if not result.startswith("{"):
        raise ValueError(f"SQL 실패: {result} / {sql}")
    call(messages, "query_db", {"sql": sql}, result, note)
    return json.loads(result)["rows"]


_VALUE_ERRORS = [
    (r"'WH-(\w+)'", r"'\1'", "SELECT DISTINCT warehouse FROM inventory_lots"),
    (r"'quarantine'", "'quarantined'", "SELECT DISTINCT lot_status FROM inventory_lots"),
    (r"'available'", "'Available'", "SELECT DISTINCT lot_status FROM inventory_lots"),
    (r"'냉장'", "'refrigerated'", "SELECT DISTINCT storage_condition FROM products"),
    (r"'상온'", "'room'", "SELECT DISTINCT storage_condition FROM products"),
    (r"'SUP-(\d+)'", r"'SUP\1'", "SELECT supplier_id FROM suppliers ORDER BY supplier_id"),
]
_COLUMN_ERRORS = [
    ("expiry_date", "expiration_date", ["inventory_lots"]),
    ("received_date", "receipt_date", ["purchase_orders", "inventory_lots"]),
    ("safety_stock", "min_stock", ["products"]),
    ("quantity", "qty", ["inventory_lots", "purchase_orders", "sales_orders"]),
    ("order_date", "ordered_at", ["purchase_orders", "sales_orders"]),
]
_EMPTY_ROWS = ([], [[0]], [[None]])


def corrupt(messages, sql, rnd):
    options = [(re.sub(a, b, sql), check, False) for a, b, check in _VALUE_ERRORS if re.search(a, sql)]
    used = re.findall(r"(?:FROM|JOIN) (inventory_lots|purchase_orders|sales_orders|products)\b", sql)
    for right, wrong, tables in _COLUMN_ERRORS:
        table = next((t for t in tables if t in used), None)
        if right in sql and table:
            options.append((sql.replace(right, wrong), f"SELECT * FROM {table} LIMIT 1", True))
    rnd.shuffle(options)
    for bad, check, is_column in options:
        result = tools.run_query_db(bad)
        failed = not result.startswith("{")
        if not failed and (is_column or json.loads(result)["rows"] not in _EMPTY_ROWS):
            continue
        call(messages, "query_db", {"sql": bad}, result)
        note = ("오류가 나서 열 이름을 확인하겠습니다." if failed else
                "결과가 비어 있어 값 표기를 확인하겠습니다.")
        query(messages, check, note)
        return
    raise Reject("틀린 호출을 만들 수 없음")


def build_sample(t, qid, rnd, lookup, fix=False):
    slots = t["slots"](rnd, lookup)
    if "extra" in t:
        slots |= t["extra"](slots)
    question = rnd.choice(t["questions"]).format(**slots)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}]
    kind, status, count = t["kind"], None, None

    if t["tool"] in ("get_shortage", "both"):
        result = tools.run_get_shortage(slots["name"])
        call(messages, "get_shortage", {"generic_name": slots["name"]}, result)
        data = json.loads(result)
        status, count = data["summary_status"], data.get("record_count")

    rows = None
    sql = t["sql"].format(**slots) if t["sql"] else None
    if fix:
        if sql is None:
            raise Reject("SQL이 없는 템플릿")
        corrupt(messages, sql, rnd)
    if sql:
        rows = query(messages, sql)

    if kind == "refusal":
        value, shown, final = None, None, "거절"
    elif kind == "status":
        value = shown = final = status
    else:
        if kind == "set":
            if len(rows) > MAX_SET:
                raise Reject("목록이 너무 김")
            value = sorted(r[0] for r in rows)
            shown = final = ", ".join(value) or "없음"
        else:
            number = count if sql is None else (rows[0][0] if rows else None)
            if number is None:
                raise Reject("값이 없음")
            if kind == "number":
                value, shown, final = number, str(number), str(number)
            else:
                value = {"status": status, "number": number}
                shown = final = f"{status}, {number}"

    text = t["say"].format(value=shown, **slots) + f"\n\n최종 답: {final}"
    messages.append({"role": "assistant", "content": text})

    gold = {"kind": kind} if kind == "refusal" else {"kind": kind, "value": value}
    ok, reason = grade_answer({"gold": gold}, text)
    if not ok:
        raise ValueError(f"{qid}: 조립한 답이 채점기를 통과하지 못함: {reason}")
    return {"id": qid, "type": t["type"], "template": t["id"], "question": question, "gold": gold,
            "fix": fix, "sql": sql, "messages": messages, "tools": TOOL_SPECS}


def structure(sql):
    tree = sqlglot.parse_one(sql, dialect="postgres")
    for node in list(tree.find_all(sqlglot.exp.Alias)):
        node.replace(node.this)
    for node in list(tree.find_all(sqlglot.exp.Literal)):
        node.replace(sqlglot.exp.Placeholder())
    return tree.sql(dialect="postgres").lower()


def eval_structures():
    sqls, golds = [], set()
    for path in sorted((config.ROOT / "eval").glob("questions*.jsonl")):
        for line in path.open(encoding="utf-8"):
            q = json.loads(line)
            sqls.append(q.get("gold_sql"))
            golds.add(json.dumps(q["gold"], sort_keys=True, ensure_ascii=False))
    code = (config.ROOT / "src" / "pharma_scm" / "evalset" / "build_evalset_v4.py").read_text(encoding="utf-8")
    sqls += [m.group(2) for m in re.finditer(r'("{3}|")\s*((?:SELECT|WITH)\b.*?)\1', code, re.DOTALL)]
    shapes = set()
    for sql in filter(None, sqls):
        try:
            shapes.add(structure(sql))
        except sqlglot.errors.SqlglotError:
            pass
    return shapes, golds


def is_empty(sample):
    return sample["gold"].get("value") in (0, [])


def pick(make, texts, seen, dropped, accept=lambda s: None):
    for _ in range(MAX_TRIES):
        try:
            sample = make()
        except Reject:
            dropped["reject"] = dropped.get("reject", 0) + 1
            continue
        reason = accept(sample)
        if similarity(sample["question"], texts) > MAX_SIMILARITY:
            reason = "similar"
        elif sample["question"] in seen:
            reason = "duplicate"
        if reason is None:
            seen.add(sample["question"])
            return sample
        dropped[reason] = dropped.get(reason, 0) + 1
    return None


def quotas():
    out = {}
    for kind, target in TARGETS.items():
        ids = [t["id"] for t in TEMPLATES if t["type"] == kind]
        for i, tid in enumerate(ids):
            out[tid] = min(PER_TEMPLATE_MAX, target // len(ids) + (i < target % len(ids)))
    return out


def generate(lookup, texts, shapes, golds):
    samples, seen, dropped, short = [], set(), {}, {}
    empties = {k: 0 for k in TARGETS}
    want = quotas()

    def accept(s):
        if is_empty(s) and empties[s["type"]] >= int(TARGETS[s["type"]] * EMPTY_SHARE):
            return "empty_over"
        if (s["sql"] and json.dumps(s["gold"], sort_keys=True, ensure_ascii=False) in golds
                and structure(s["sql"]) in shapes and not is_empty(s)):
            return "same_sql_and_gold"
        return None

    for t in TEMPLATES:
        rnd = random.Random(f"{SEED}:{t['id']}")
        fixes = round(want[t["id"]] * FIX_SHARE) if t["sql"] else 0
        for i in range(want[t["id"]]):
            fix = i < fixes
            qid = f"{t['id']}-{i:02d}"
            s = pick(lambda: build_sample(t, qid, rnd, lookup, fix=fix), texts, seen, dropped, accept)
            if s is None and fix:
                s = pick(lambda: build_sample(t, qid, rnd, lookup), texts, seen, dropped, accept)
            if s is None:
                short[t["id"]] = short.get(t["id"], 0) + 1
                continue
            empties[s["type"]] += is_empty(s)
            samples.append(s)
    return samples, dropped, short


def split(samples):
    order = list(samples)
    random.Random(SEED).shuffle(order)
    n = round(len(order) * VALID_SHARE)
    return order[n:], order[:n]


def main():
    check_shadow()
    with psycopg.connect(config.RO_DSN) as conn:
        rows = conn.execute("SELECT sku, generic_name FROM products ORDER BY sku").fetchall()
    texts = eval_texts()
    lookup = Lookup(sorted(r[1] for r in rows), texts, [r[0] for r in rows])
    shapes, golds = eval_structures()

    samples, dropped, short = generate(lookup, texts, shapes, golds)
    train_set, valid_set = split(samples)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in (("train", train_set), ("valid", valid_set)):
        with (OUT / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for s in data:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")

    top = max(similarity(s["question"], texts) for s in samples)
    turns = sum(m["role"] == "assistant" for s in train_set for m in s["messages"])
    print(f"문항 {len(samples)} (학습 {len(train_set)}, 검증 {len(valid_set)}), 학습 턴 샘플 {turns}")
    for kind, target in TARGETS.items():
        part = [s for s in samples if s["type"] == kind]
        print(f"  {kind}: {len(part)}/{target}, 고쳐 가는 대화 {sum(s['fix'] for s in part)}, "
              f"0·빈 정답 {sum(is_empty(s) for s in part)}")
    print(f"버림 {dropped} / 못 채운 템플릿 {short}")
    print(f"평가 문항과의 최대 유사도 {top:.2f}, 평가 SQL과 모양이 같은 문항 "
          f"{sum(bool(s['sql']) and structure(s['sql']) in shapes for s in samples)}")


if __name__ == "__main__":
    main()
