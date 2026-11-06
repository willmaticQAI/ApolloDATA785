"""Dependency-free BM25 retrieval over a folder of .md/.txt documents.

Each document may start with simple `key: value` front-matter lines (id, title, source,
license) separated from the body by a blank line.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

_TOK = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> List[str]:
    return _TOK.findall(text.lower())


@dataclass
class Doc:
    id: str
    title: str
    text: str
    meta: Dict[str, str] = field(default_factory=dict)


def load_corpus(folder) -> List[Doc]:
    docs = []
    for p in sorted(Path(folder).glob("*")):
        if p.suffix not in {".md", ".txt"}:
            continue
        head, _, body = p.read_text(encoding="utf-8").partition("\n\n")
        meta = {}
        for line in head.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip().lower()] = v.strip()
        docs.append(Doc(meta.get("id", p.stem), meta.get("title", p.stem), body.strip(), meta))
    return docs


class BM25Index:
    def __init__(self, docs: List[Doc], k1: float = 1.5, b: float = 0.75):
        self.docs, self.k1, self.b = docs, k1, b
        self.tf = [Counter(tokenize(d.title + " " + d.text)) for d in docs]
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = (sum(self.len) / len(docs)) if docs else 0.0
        df = Counter(w for t in self.tf for w in t)
        n = len(docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def search(self, query: str, top_k: int = 3):
        q = tokenize(query)
        scored = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for w in q:
                if w in tf:
                    f = tf[w]
                    s += self.idf[w] * f * (self.k1 + 1) / (
                        f + self.k1 * (1 - self.b + self.b * self.len[i] / (self.avg or 1)))
            if s > 0:
                scored.append((s, self.docs[i]))
        scored.sort(key=lambda x: -x[0])
        return scored[:top_k]
