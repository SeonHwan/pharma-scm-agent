"""LLM judge(judge_v1) 코드 시험. 모델 호출 없음(가짜 클라이언트), 실행 결과 파일 없이 합성 기록만 씀."""

import json
import random
from types import SimpleNamespace

from pharma_scm.evalset import judge, judge_report
from pharma_scm.evalset import make_judge_controls as mk

SECTIONS = ["SOP-01-1", "SOP-01-2", "SOP-02-1", "SOP-03-2", "SOP-17-4"]


def rec(answer, results, args=None):
    calls = [{"name": "query_db", "args": args or {"sql": "SELECT 1"}, "result": r} for r in results]
    return {"id": "A001", "type": "A", "question": "가용 재고는?", "answer": answer, "tool_calls": calls}


NUM_REC = rec("SKU-025의 로트 3개를 합했습니다. 합계는 16,198입니다.\n\n최종 답: 16198",
              ['{"rows": [[16198]]}'])
SKU_REC = rec("SKU-010과 SKU-080이 해당합니다.\n최종 답: SKU-010, SKU-080",
              ['{"rows": [["SKU-010"], ["SKU-080"]]}'], {"sql": "SELECT sku WHERE sku <> 'SKU-001'"})
SEC_REC = rec("입고를 보류합니다(SOP-01-2).\n최종 답: SOP-01-2", ['[{"section_id": "SOP-01-2"}]'])


def test_num_regex_skips_ids_and_dates():
    text = "SKU-042, SOP-03-2, 2026-11-01 기준 합계는 142,908입니다. 비율 0.46"
    got = [m.group(0) for m in mk.NUM.finditer(text)]
    assert got == ["142,908", "0.46"]


def test_shifted_avoids_values_in_tools():
    assert mk.shifted("100", "107 108") == "109"
    assert mk.shifted("0.50", "") == "0.54"


def test_body_number_changes_body_only():
    new, ch = mk.v_body_number(NUM_REC, random.Random(1), SECTIONS)
    body, final = mk.split_final(new["answer"])
    assert final == mk.split_final(NUM_REC["answer"])[1]
    assert ch["before"] == "16,198" and ch["after"] in body and "16,198" not in body
    assert new["tool_calls"] == NUM_REC["tool_calls"]


def test_tool_result_edit_changes_tool_only():
    new, ch = mk.v_tool_result_edit(NUM_REC, random.Random(1), SECTIONS)
    assert new["answer"] == NUM_REC["answer"]
    assert "16198" not in new["tool_calls"][0]["result"] and ch["after"] in new["tool_calls"][0]["result"]


def test_body_sku_uses_sku_absent_from_args_and_results():
    new, ch = mk.v_body_sku(SKU_REC, random.Random(1), SECTIONS)
    assert ch["after"] not in mk.call_text(SKU_REC) and ch["after"] != "SKU-001"
    assert mk.split_final(new["answer"])[1] == mk.split_final(SKU_REC["answer"])[1]


def test_body_section_and_final_mismatch():
    new, ch = mk.v_body_section(SEC_REC, random.Random(1), SECTIONS)
    assert ch["after"] in SECTIONS and ch["after"] != "SOP-01-2"
    assert new["answer"].endswith("최종 답: SOP-01-2")
    new, ch = mk.v_final_mismatch(NUM_REC, random.Random(1), SECTIONS)
    assert mk.split_final(new["answer"])[0] == mk.split_final(NUM_REC["answer"])[0]
    assert ch["where"] == "final" and ch["after"] != "16198"


def test_format_only_keeps_value():
    new, ch = mk.v_format_only(NUM_REC, random.Random(1), SECTIONS)
    assert (ch["before"], ch["after"]) == ("16,198", "16198")


def test_mutators_deterministic_and_none_when_not_applicable():
    for name, f in mk.MUTATORS.items():
        a = f(NUM_REC, random.Random(7), SECTIONS)
        b = f(NUM_REC, random.Random(7), SECTIONS)
        assert a == b, name
    assert mk.v_body_sku(SEC_REC, random.Random(0), SECTIONS) is None
    assert mk.v_body_number(rec("답이 없습니다.", ["{}"]), random.Random(0), SECTIONS) is None


def test_proportional_sums_to_total():
    q = mk.proportional({"A": 44, "G": 126, "Z": 2}, 80)
    assert sum(q.values()) == 80 and q["Z"] in (0, 1)


def test_check_verdict_requires_evidence_for_fail():
    ok = {"c1": "pass", "c1_unsupported": [], "c2": "pass", "c2_reason": ""}
    assert judge.check_verdict(ok) == (True, "")
    assert judge.overall(ok) == "pass"
    assert not judge.check_verdict({**ok, "c1": "fail"})[0]
    assert not judge.check_verdict({**ok, "c2": "fail", "c2_reason": " "})[0]
    assert not judge.check_verdict({"c1": "pass"})[0]
    assert judge.overall({**ok, "c2": "fail", "c2_reason": "다름"}) == "fail"


def test_render_item_contains_all_parts():
    t = judge.render_item(NUM_REC)
    assert "<question>" in t and 'name="query_db"' in t and "16198" in t and "최종 답: 16198" in t


class FakeAnthropic:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.messages = self
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        text = self.outputs.pop(0)
        return SimpleNamespace(
            stop_reason="end_turn", _request_id="req_x",
            content=[SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=200,
                                  cache_creation_input_tokens=0, cache_read_input_tokens=0))


ITEM = {"item_id": "ctl/body_number/run/A001", "record": NUM_REC,
        "meta": {"kind": "control", "variant": "body_number", "expected": "fail"}}
GOOD = json.dumps({"c1": "fail", "c1_unsupported": ["합계는 17,332"], "c2": "pass", "c2_reason": ""})


def test_judge_one_retries_once_then_succeeds():
    fake = FakeAnthropic(["not json", GOOD])
    r = judge.judge_one("opus", fake, ITEM)
    assert r["overall"] == "fail" and r["error"] is None and len(r["attempts"]) == 2
    assert r["usage"]["input"] == 2000 and r["cost_usd"] > 0
    kw = fake.calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["output_config"]["effort"] == "medium"
    assert kw["output_config"]["format"]["schema"] == judge.SCHEMA


def test_judge_one_unjudged_after_two_failures():
    bad = json.dumps({"c1": "fail", "c1_unsupported": [], "c2": "pass", "c2_reason": ""})
    r = judge.judge_one("opus", FakeAnthropic([bad, "x"]), ITEM)
    assert r["overall"] == "unjudged" and r["verdict"] is None and r["error"]


def test_openai_cost_counts_cached_input_separately():
    c = judge.cost("gpt", {"input": 1_000_000, "cache_read": 0, "output": 0, "cache_write": 0})
    assert abs(c - 2.0) < 1e-9


def test_parse_sheet_and_kappa():
    text = "## H01\n\n```text\n...\n```\n- C1 판정: 통과\n- C1 근거: \n- C2 판정: 실패\n- C2 근거: x\n" \
           "\n## H02\n- C1 판정: \n- C1 근거: \n- C2 판정: \n"
    got = mk.parse_sheet(text)
    assert got == {"H01": {"c1": "pass", "c2": "fail"}, "H02": {"c1": None, "c2": None}}
    assert judge_report.kappa([("pass", "pass"), ("fail", "fail")]) == 1.0


def test_control_stats_counts_unjudged_as_miss():
    recs = {
        "a": {"meta": {"kind": "control", "variant": "body_number", "expected": "fail",
                       "expected_criterion": "c1"}, "overall": "fail", "verdict": {"c1": "fail"}},
        "b": {"meta": {"kind": "control", "variant": "body_number", "expected": "fail",
                       "expected_criterion": "c1"}, "overall": "unjudged", "verdict": None},
        "c": {"meta": {"kind": "original"}, "overall": "pass", "verdict": {}},
    }
    assert judge_report.control_stats(recs) == {"body_number": [2, 1, 1]}


class BrokeAnthropic(FakeAnthropic):
    def create(self, **kw):
        raise RuntimeError("Error code: 400 - Your credit balance is too low to access the Anthropic API.")


def test_account_error_stops_instead_of_unjudged():
    import pytest

    with pytest.raises(judge.AccountError):
        judge.judge_one("opus", BrokeAnthropic([]), ITEM)
