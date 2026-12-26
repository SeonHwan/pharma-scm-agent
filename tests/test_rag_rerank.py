import os

import pytest

from pharma_scm.retrieval import corpus
from pharma_scm.retrieval.methods import Bm25
from pharma_scm.retrieval.rerank import Reranker

needs_model = pytest.mark.skipif(not os.environ.get("RUN_MODEL_TESTS"), reason="RUN_MODEL_TESTS=1일 때만 실행")


class FakeModel:

    def __init__(self, by_text):
        self.by_text = by_text

    def predict(self, pairs, **kw):
        return [self.by_text.get(text, 0.0) for _q, text in pairs]


def test_rerank_reorders_head_and_keeps_tail():
    secs = corpus.load_corpus()
    base = Bm25(secs)
    query = "냉장 보관 온도 기록"
    order = base.rank(query)
    last_of_head = secs_by_id(secs)[order[4]]
    model = FakeModel({corpus.section_text(last_of_head): 1.0})
    r = Reranker(secs, base, model=model, top_n=5)
    got = r.rank(query)
    assert got[0] == order[4]
    assert got[1:5] == order[:4]
    assert got[5:] == order[5:]


@needs_model
def test_real_model_ranks_own_text_first():
    secs = corpus.load_corpus()
    base = Bm25(secs)
    r = Reranker(secs, base)
    for s in secs[::40]:
        got = r.rank(s["body"])
        assert got[0] == s["section_id"]
        assert sorted(got) == sorted(x["section_id"] for x in secs)


def secs_by_id(secs):
    return {s["section_id"]: s for s in secs}
