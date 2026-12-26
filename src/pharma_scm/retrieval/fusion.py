from .methods import rank_ids

K = 60


class Rrf:

    name = "R3"

    def __init__(self, methods, k=K):
        self.methods = methods
        self.k = k
        self.ids = methods[0].ids

    def scores(self, query):
        total = {i: 0.0 for i in self.ids}
        for m in self.methods:
            for r, sid in enumerate(m.rank(query), 1):
                total[sid] += 1.0 / (self.k + r)
        return [total[i] for i in self.ids]

    def rank(self, query):
        return rank_ids(self.ids, self.scores(query))
