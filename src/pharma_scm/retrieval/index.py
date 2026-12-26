import json
import os

import numpy as np

from .. import config
from .corpus import load_corpus, section_text
from .models import DENSE_MODEL, DENSE_REVISION, load_dense
from .fusion import Rrf
from .methods import Bm25, rank_ids
from .register import md5_map

INDEX_DIR = config.ROOT / "build" / "sop_index"
VECTORS = "vectors.npy"
META = "meta.json"


class PrecomputedDense:

    def __init__(self, ids, vectors, embed_query):
        self.ids = ids
        self.vectors = vectors
        self.embed_query = embed_query

    def rank(self, query):
        return rank_ids(self.ids, (self.vectors @ self.embed_query(query)).tolist())


class SopIndex:

    def __init__(self, sections, vectors, embed_query):
        ids = [s["section_id"] for s in sections]
        self.by_id = {s["section_id"]: s for s in sections}
        self.fused = Rrf([Bm25(sections), PrecomputedDense(ids, vectors, embed_query)])

    def search(self, query, k=3):
        scores = dict(zip(self.fused.ids, self.fused.scores(query)))
        out = []
        for sid in self.fused.rank(query)[:k]:
            s = self.by_id[sid]
            out.append({"section_id": sid, "doc_title": s["doc_title"], "title": s["title"],
                        "body": s["body"], "score": round(scores[sid], 4)})
        return out


def quantize_int8(model):
    import warnings

    import torch

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return torch.ao.quantization.quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8, inplace=True)


def query_int8_enabled():
    return os.environ.get("PHARMA_QUERY_INT8", "1") != "0"


def model_embedder(int8=None):
    model = load_dense("cpu")
    if int8 is None:
        int8 = query_int8_enabled()
    if int8:
        model = quantize_int8(model)
    return model, lambda q: model.encode([q], normalize_embeddings=True, show_progress_bar=False)[0]


def build(out_dir=INDEX_DIR):
    model, _ = model_embedder(int8=False)
    sections = load_corpus()
    vectors = model.encode([section_text(s) for s in sections], batch_size=16,
                           normalize_embeddings=True, show_progress_bar=False)
    out_dir.mkdir(parents=True, exist_ok=True)
    np.save(out_dir / VECTORS, vectors.astype(np.float32))
    (out_dir / META).write_text(json.dumps({
        "model": DENSE_MODEL, "revision": DENSE_REVISION,
        "section_ids": [s["section_id"] for s in sections], "corpus_md5": md5_map(),
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(sections)


def load(index_dir=INDEX_DIR, embed_query=None):
    meta = json.loads((index_dir / META).read_text(encoding="utf-8"))
    sections = load_corpus()
    if meta["corpus_md5"] != md5_map() or meta["section_ids"] != [s["section_id"] for s in sections]:
        raise RuntimeError("sop/ 문서가 색인을 만든 뒤 바뀌었다. `python -m pharma_scm.retrieval.index`로 다시 만든다.")
    if embed_query is None:
        if (meta.get("model"), meta.get("revision")) != (DENSE_MODEL, DENSE_REVISION):
            raise RuntimeError("색인을 만든 모델이 지금 모델과 다르다. 색인을 다시 만든다.")
        _, embed_query = model_embedder()
    return SopIndex(sections, np.load(index_dir / VECTORS), embed_query)


def main():
    n = build()
    print(f"섹션 {n}개 색인 저장: {INDEX_DIR.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
