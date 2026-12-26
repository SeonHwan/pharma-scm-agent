import json
import random

from pharma_scm import config
from pharma_scm.finetune import assemble, export_peft, train
from pharma_scm.finetune.templates import TARGETS, TEMPLATES


def _fake_query(kind):
    rows = [["SKU-001"], ["SKU-002"]] if kind == "set" else [[7]]
    return lambda sql, dsn=None: json.dumps({"columns": ["x"], "rows": rows, "row_count": len(rows), "truncated": False})


def _fake_shortage(name, dsn=None):
    return json.dumps({"summary_status": "결품 중", "record_count": 3}, ensure_ascii=False)


def test_default_seed_unchanged():
    assert config.DEFAULT_SEED == 20261101


def test_every_template_passes_grader(monkeypatch):
    monkeypatch.setattr(assemble.tools, "run_get_shortage", _fake_shortage)
    lookup = assemble.Lookup(["Fake Tablet"], [], ["SKU-001"])
    for t in TEMPLATES:
        assert len(t["questions"]) >= 2
        monkeypatch.setattr(assemble.tools, "run_query_db", _fake_query(t["kind"]))
        s = assemble.build_sample(t, t["id"], random.Random(1), lookup)
        assert s["messages"][-1]["content"].count("최종 답:") == 1


def test_template_plan_meets_protocol():
    assert len(TEMPLATES) >= 40
    for kind, target in TARGETS.items():
        ids = [t["id"] for t in TEMPLATES if t["type"] == kind]
        assert len(ids) >= 6 and sum(assemble.quotas()[i] for i in ids) == target
    assert max(assemble.quotas().values()) <= 10


def test_sql_structure_ignores_values():
    assert assemble.structure("SELECT count(*) AS v FROM t") == assemble.structure("SELECT count(*) FROM t")
    a = assemble.structure("SELECT sum(q) FROM t WHERE w = 'WH-INC'")
    assert a == assemble.structure("select SUM(q) from t where w='WH-BUS'")


def test_eval_ingredients_excluded():
    lookup = assemble.Lookup(["Clonazepam Tablet", "Fake Tablet"], assemble.eval_texts())
    assert lookup.names() == ["Fake Tablet"]


def test_pick_drops_eval_like_question():
    made = iter(["WH-INC 가용 재고 총량은?", "전혀 다른 학습용 문장입니다"])
    dropped = {"similar": 0, "duplicate": 0}
    sample = assemble.pick(lambda: {"question": next(made), "template": "x"},
                           ["WH-INC 가용 재고 총량은?"], set(), dropped)
    assert sample["question"] == "전혀 다른 학습용 문장입니다"
    assert dropped["similar"] == 1


class _FakeTokenizer:
    def apply_chat_template(self, messages, add_generation_prompt=False, **kw):
        tokens = [len(m["role"]) for m in messages]
        return tokens + [len("assistant")] if add_generation_prompt else tokens


def test_one_sample_per_assistant_turn():
    roles = ["system", "user", "assistant", "tool", "assistant"]
    dialog = {"id": "x", "tools": [], "messages": [{"role": r} for r in roles]}
    out = train.turn_samples(dialog, _FakeTokenizer())
    assert [(len(t), offset) for t, offset in out] == [(3, 3), (5, 5)]


def test_peft_names_and_alpha():
    assert export_peft.peft_key("model.layers.0.self_attn.q_proj.lora_a") == (
        "base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight")
    config = export_peft.peft_config({"model": "m", "lora_parameters": {"rank": 16, "scale": 2.0}},
                                     ["model.layers.0.self_attn.q_proj"])
    assert (config["r"], config["lora_alpha"], config["target_modules"]) == (16, 32.0, ["q_proj"])


def test_column_error_checks_the_right_table(monkeypatch):
    def fake(sql, dsn=None):
        if "qty" in sql:
            return "오류(DB): column l.qty does not exist"
        return json.dumps({"rows": [[1]]})

    monkeypatch.setattr(assemble.tools, "run_query_db", fake)
    messages = []
    sql = "SELECT sum(l.quantity) FROM products p JOIN inventory_lots l ON l.sku = p.sku"
    assemble.corrupt(messages, sql, random.Random(1))
    assert messages[2]["tool_calls"][0]["function"]["arguments"]["sql"] == "SELECT * FROM inventory_lots LIMIT 1"


def test_schedule_counts_weight_updates():
    s = train.schedule(1600)
    assert s["arguments"] == [1e-5, 200] and s["warmup"] == 10
