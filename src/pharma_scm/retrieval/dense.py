from .corpus import section_text
from .models import load_dense
from .methods import rank_ids


class DenseBgeM3:

    name = "R2"

    def __init__(self, sections, model=None):
        self.ids = [s["section_id"] for s in sections]
        self.model = model or load_dense()
        self.vecs = self.model.encode([section_text(s) for s in sections], batch_size=16,
                                      normalize_embeddings=True, show_progress_bar=False)

    def scores(self, query):
        qv = self.model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        return (self.vecs @ qv).tolist()

    def rank(self, query):
        return rank_ids(self.ids, self.scores(query))
