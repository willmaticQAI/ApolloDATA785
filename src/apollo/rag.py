"""RAG retriever: chunked paper abstracts + UNC docs, BM25 and dense embeddings fused with reciprocal rank fusion.

Dense retrieval is optional (needs numpy + sentence-transformers); without it the retriever is BM25-only, so the
core pipeline still runs on a bare Python install.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from .retrieval import BM25Index, Doc

DENSE_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_SENT = re.compile(r"(?<=[.!?])\s+")


def load_papers(path) -> List[Doc]:
    """One Doc per paper (abstracts are short); long abstracts are split into overlapping ~220-word chunks."""
    docs = []
    p = Path(path)
    if not p.exists():
        return docs
    for line in p.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        meta = {k: str(r.get(k) or "") for k in ("journal", "year", "doi", "source", "topic", "pmid")}
        words = r["abstract"].split()
        if len(words) <= 260:
            chunks = [r["abstract"]]
        else:
            sents, chunks, cur = _SENT.split(r["abstract"]), [], []
            for s in sents:
                cur.append(s)
                if sum(len(x.split()) for x in cur) >= 220:
                    chunks.append(" ".join(cur)); cur = cur[-1:]
            if cur:
                chunks.append(" ".join(cur))
        for i, c in enumerate(chunks):
            docs.append(Doc(r["id"], r["title"], c, dict(meta, chunk=str(i))))
    return docs


class DenseIndex:
    def __init__(self, docs: List[Doc], cache: Optional[Path] = None, model_name: str = DENSE_MODEL):
        import numpy as np
        from sentence_transformers import SentenceTransformer
        self.np, self.docs = np, docs
        self.model = SentenceTransformer(model_name)
        texts = [d.title + ". " + d.text for d in docs]
        if cache and Path(cache).exists() and np.load(cache).shape[0] == len(docs):
            self.emb = np.load(cache)
        else:
            self.emb = self.model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
            if cache:
                np.save(cache, self.emb)

    def search(self, query: str, top_k: int = 10):
        q = self.model.encode([query], normalize_embeddings=True)[0]
        sims = self.emb @ q
        idx = self.np.argsort(-sims)[:top_k]
        return [(float(sims[i]), self.docs[i]) for i in idx]


class HybridRetriever:
    def __init__(self, docs: List[Doc], dense: Optional[DenseIndex] = None, rrf_k: int = 60):
        self.docs, self.dense, self.rrf_k = docs, dense, rrf_k
        self.bm25 = BM25Index(docs)

    def search(self, query: str, top_k: int = 3, mode: str = "hybrid"):
        """mode: bm25 | dense | hybrid. Returns [(score, Doc)] with one best chunk per paper."""
        pool = max(top_k * 6, 30)
        lists = []
        if mode in ("bm25", "hybrid"):
            lists.append(self.bm25.search(query, pool))
        if mode in ("dense", "hybrid") and self.dense is not None:
            lists.append(self.dense.search(query, pool))
        if not lists:
            lists.append(self.bm25.search(query, pool))
        fused: Dict[int, float] = {}
        by_key: Dict[int, Doc] = {}
        for lst in lists:
            for rank, (_, d) in enumerate(lst):
                k = id(d)
                by_key[k] = d
                fused[k] = fused.get(k, 0.0) + 1.0 / (self.rrf_k + rank + 1)
        out, seen = [], set()
        for k, sc in sorted(fused.items(), key=lambda x: -x[1]):
            d = by_key[k]
            if d.id in seen:
                continue
            seen.add(d.id)
            out.append((sc, d))
            if len(out) == top_k:
                break
        return out


def build_retriever(corpus_dir, papers_path, dense: bool = True, cache_dir: Optional[Path] = None) -> HybridRetriever:
    from .retrieval import load_corpus
    docs = load_papers(papers_path) + load_corpus(corpus_dir)
    di = None
    if dense:
        try:
            cache = Path(cache_dir or Path(papers_path).parent) / "emb_minilm.npy"
            di = DenseIndex(docs, cache)
        except ImportError:
            di = None  # BM25-only fallback
    return HybridRetriever(docs, di)
