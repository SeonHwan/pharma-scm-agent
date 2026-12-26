from pharma_scm.retrieval import corpus
from pharma_scm.retrieval.methods import Bm25, TfidfCosine


def test_bm25_ranks_own_text_first():
    secs = corpus.load_corpus()
    bm = Bm25(secs)
    for s in secs[::20]:
        assert bm.rank(s["body"])[0] == s["section_id"]


def test_rank_is_deterministic_and_complete():
    secs = corpus.load_corpus()
    for method in (TfidfCosine(secs), Bm25(secs)):
        a = method.rank("냉장 보관 온도")
        assert a == method.rank("냉장 보관 온도")
        assert sorted(a) == sorted(s["section_id"] for s in secs)
