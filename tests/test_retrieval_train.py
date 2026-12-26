import random

from pharma_scm.retrieval import build_train, eval_biencoder, gen_train, train_biencoder


def test_check_questions_filters():
    got = gen_train.check_questions(["냉장 온도는?", "냉장 온도는?", "SOP-02-1 내용은?", "짧", 3, " 폐기 승인자 "])
    assert got == ["냉장 온도는?", "폐기 승인자"]


def test_cost_counts_cached_separately():
    usage = {"input_tokens": 1_000_000, "output_tokens": 100_000,
             "input_tokens_details": {"cached_tokens": 500_000}}
    assert abs(gen_train.cost(usage) - (1.0 + 0.05 + 1.0)) < 1e-9


def test_dedupe():
    rows = [{"query": "냉장 의약품은 몇 도에서 보관해?"}, {"query": "냉장 의약품은 몇 도에서 보관해요?"},
            {"query": "폐기 승인은 누가 하나요"}]
    kept, near_eval, near_train = build_train.dedupe(rows, ["폐기 승인은 누가 하나요?"])
    assert [r["query"] for r in kept] == [rows[0]["query"]]
    assert (near_eval, near_train) == (1, 1)


def test_apply_verification():
    rows = [{"section_id": "A", "query": "q1"}, {"section_id": "B", "query": "q2"}]
    verified = [{"query": "q1", "verifier_sections": ["A", "C"]}, {"query": "q2", "verifier_sections": ["C"]}]
    assert build_train.apply_verification(rows, verified) == [{"section_id": "A", "query": "q1", "also": ["C"]}]


def test_pick_negative_skips_gold_and_also():
    ranking = ["A", "B", "C"]
    assert build_train.pick_negative(ranking, "A", ["B"], random.Random(0)) == "C"


def test_split_takes_at_most_one_per_section():
    rows = [{"section_id": f"S{i}", "query": f"{i}-{j}"} for i in range(20) for j in range(5)]
    train, valid = build_train.split(rows)
    assert len(valid) == 10 and len(train) == 90
    assert len({r["section_id"] for r in valid}) == 10


def test_best_checkpoint_breaks_tie_by_loss():
    m = train_biencoder.METRIC
    history = [{"step": 10, "eval_loss": 0.5}, {"step": 10, m: 0.9},
               {"step": 20, "eval_loss": 0.3}, {"step": 20, m: 0.9},
               {"step": 30, "eval_loss": 0.1}, {"step": 30, m: 0.8}]
    assert train_biencoder.best_checkpoint(history) == 20


def items(n_low, n_high):
    return [{"low_overlap": i < n_low} for i in range(n_low + n_high)]


def test_judge_needs_six_net_gains():
    base = [2] * 6 + [1] * 4
    assert eval_biencoder.judge(base, [1] * 10, items(10, 0))["verdict"] == "학습으로 검색이 개선됐다"
    five = [1] * 5 + [2] + [1] * 4
    assert eval_biencoder.judge(base, five, items(10, 0))["verdict"] == "개선하지 못했다"


def test_judge_regression_in_high_overlap():
    base = [2] * 6 + [1] * 5
    new = [1] * 6 + [2] * 5
    assert eval_biencoder.judge(base, new, items(6, 5))["verdict"] == "어려운 질의는 올랐으나 다른 곳이 떨어졌다"
