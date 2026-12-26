import json

import pytest

from pharma_scm import config
from pharma_scm.evalset.build_evalset_v4 import gold_answer
from pharma_scm.evalset.grader import grade

FILE = config.ROOT / "eval" / "questions_v4.jsonl"
QS = [json.loads(x) for x in FILE.read_text(encoding="utf-8").splitlines()] if FILE.exists() else []
pytestmark = pytest.mark.skipif(not QS, reason="eval/questions_v4.jsonl 없음")


def test_gold_answers_pass():
    bad = [q["id"] for q in QS if not grade(q, "근거 설명\n" + gold_answer(q), q["expected_tools"])["pass"]]
    assert not bad, bad


def test_wrong_answers_fail():
    wrong = "근거 설명\n최종 답: SKU-999, SOP-99-9, 987654, 확인함"
    ok = [q["id"] for q in QS if grade(q, wrong, q["expected_tools"])["pass"]]
    assert not ok, ok


def test_file_shape():
    ids = [q["id"] for q in QS]
    assert len(ids) == len(set(ids))
    assert {q["split"] for q in QS} == {"dev", "test"}
    assert all(q["origin"] == "gpt_draft" for q in QS)
