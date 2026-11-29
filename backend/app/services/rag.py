"""E2 retrieval: BM25 over the curated knowledge base (app/kb/*.md), section-level chunks with sources.

BM25 keeps the project dependency-free and fully offline. Swap in embeddings (Gemini text-embedding,
bge-small + Chroma) by replacing `search` if needed.
"""

import math
import re
from collections import Counter

from ..config import KB_DIR

STOP = {
    "a",
    "an",
    "the",
    "and",
    "or",
    "of",
    "to",
    "in",
    "on",
    "for",
    "is",
    "are",
    "be",
    "it",
    "this",
    "that",
    "with",
    "as",
    "at",
    "by",
    "from",
    "can",
    "your",
    "you",
    "not",
    "do",
    "does",
    "how",
    "what",
    "when",
    "why",
    "which",
    "who",
    "should",
    "i",
    "my",
    "me",
    "we",
    "our",
    "was",
    "were",
    "has",
    "have",
    "had",
    "will",
    "would",
    "about",
    "into",
}
_index = None


def _tok(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9\.]+", text.lower()) if w not in STOP and len(w) > 1]


def _load() -> dict:
    chunks = []
    for f in sorted(KB_DIR.glob("*.md")):
        text = f.read_text()
        title = text.splitlines()[0].lstrip("# ").strip()
        src = re.search(r"^Source:\s*(.+)$", text, re.M)
        source = src.group(1).strip() if src else title
        for sec in re.split(r"\n## ", text)[1:]:
            head, _, body = sec.partition("\n")
            body = body.strip()
            if body:
                chunks.append(
                    {
                        "doc": title,
                        "section": head.strip(),
                        "text": body,
                        "source": source,
                        "file": f.name,
                        "tokens": _tok(head + " " + body + " " + title),
                    }
                )
    n = len(chunks)
    df = Counter()
    for c in chunks:
        df.update(set(c["tokens"]))
    avgdl = sum(len(c["tokens"]) for c in chunks) / max(n, 1)
    idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
    return {"chunks": chunks, "idf": idf, "avgdl": avgdl}


def search(query: str, k: int = 3) -> list[dict]:
    """Top `k` knowledge-base passages for a query (BM25)."""
    global _index
    if _index is None:
        _index = _load()
    q = _tok(query)
    scored = []
    for c in _index["chunks"]:
        tf = Counter(c["tokens"])
        dl = len(c["tokens"])
        s = 0.0
        for t in q:
            if t in tf:
                f = tf[t]
                s += _index["idf"].get(t, 0) * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * dl / _index["avgdl"]))
        if s > 0:
            scored.append((s, c))
    scored.sort(key=lambda x: -x[0])
    return [
        {"doc": c["doc"], "section": c["section"], "text": c["text"], "source": c["source"], "score": round(s, 2)}
        for s, c in scored[:k]
    ]


def documents() -> list[dict]:
    """List of knowledge-base documents with their sources."""
    global _index
    if _index is None:
        _index = _load()
    docs = {}
    for c in _index["chunks"]:
        docs.setdefault(c["doc"], {"title": c["doc"], "source": c["source"], "sections": []})
        docs[c["doc"]]["sections"].append({"heading": c["section"], "text": c["text"]})
    return list(docs.values())
