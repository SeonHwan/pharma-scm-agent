import math
from collections import Counter

from .corpus import grams


def index_text(sec):
    return f"{sec['title']} {sec['title']} {sec['body']}"


class TfidfCosine:

    name = "R0"

    def __init__(self, sections):
        self.ids = [s["section_id"] for s in sections]
        docs = [Counter(grams(index_text(s))) for s in sections]
        df = Counter(g for c in docs for g in c)
        n = len(docs)
        self.idf = {g: math.log((n + 1) / (d + 1)) + 1 for g, d in df.items()}
        self.vecs = []
        for c in docs:
            v = {g: tf * self.idf[g] for g, tf in c.items()}
            self.vecs.append((v, math.sqrt(sum(x * x for x in v.values()))))

    def scores(self, query):
        qv = {g: tf * self.idf.get(g, 0.0) for g, tf in Counter(grams(query)).items()}
        qn = math.sqrt(sum(x * x for x in qv.values())) or 1.0
        return [sum(w * v.get(g, 0.0) for g, w in qv.items()) / (qn * vn) if vn else 0.0
                for v, vn in self.vecs]

    def rank(self, query):
        return rank_ids(self.ids, self.scores(query))


class Bm25:

    name = "R1"
    K1 = 1.5
    B = 0.75

    def __init__(self, sections):
        self.ids = [s["section_id"] for s in sections]
        self.tfs = [Counter(grams(index_text(s))) for s in sections]
        self.lens = [sum(c.values()) for c in self.tfs]
        self.avg_len = sum(self.lens) / len(self.lens)
        df = Counter(g for c in self.tfs for g in c)
        n = len(self.tfs)
        self.idf = {g: math.log(1 + (n - d + 0.5) / (d + 0.5)) for g, d in df.items()}

    def scores(self, query):
        terms = [g for g in set(grams(query)) if g in self.idf]
        out = []
        for tf, length in zip(self.tfs, self.lens):
            norm = self.K1 * (1 - self.B + self.B * length / self.avg_len)
            out.append(sum(self.idf[g] * tf[g] * (self.K1 + 1) / (tf[g] + norm) for g in terms if g in tf))
        return out

    def rank(self, query):
        return rank_ids(self.ids, self.scores(query))


def rank_ids(ids, scores):
    return [i for _s, i in sorted(zip(scores, ids), key=lambda t: (-t[0], t[1]))]
