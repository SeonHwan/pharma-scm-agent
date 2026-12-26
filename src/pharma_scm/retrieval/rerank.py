from .corpus import section_text
from .models import RERANK_MODEL as MODEL
from .models import pick_device

TOP_N = 20


class Reranker:

    name = "R4"

    def __init__(self, sections, candidates, model=None, top_n=TOP_N):
        from sentence_transformers import CrossEncoder

        self.texts = {s["section_id"]: section_text(s) for s in sections}
        self.candidates = candidates
        self.top_n = top_n
        self.ids = candidates.ids
        self.model = model or CrossEncoder(MODEL, device=pick_device())

    def rank(self, query):
        order = self.candidates.rank(query)
        head, tail = order[:self.top_n], order[self.top_n:]
        scores = self.model.predict([(query, self.texts[i]) for i in head], batch_size=self.top_n,
                                    show_progress_bar=False)
        reranked = [i for _s, i in sorted(zip(scores, head), key=lambda t: -t[0])]
        return reranked + tail
