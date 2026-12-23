"""Ranks clips for a query: meaning (embeddings) + exact words + a little recency."""
import re
import time

import numpy as np

_WORD = re.compile(r"[\w']+", re.UNICODE)


STOP = set("a an and are at be by do for from i in is it its me my of on or our that the this "
           "to was what when where which who with you your".split())


def words(text):
    return set(w.lower() for w in _WORD.findall(text))


def keyword_score(query, text):
    """0..1: how well the literal query matches the clip."""
    q = query.strip().lower()
    if not q:
        return 0.0
    t = text.lower()
    if q in t:
        return 1.0
    qw = words(q) - STOP
    if not qw:
        return 0.0
    tw = words(t)
    hits = 0.0
    for w in qw:
        if w in tw:
            hits += 1
        elif len(w) >= 3 and any(x.startswith(w) for x in tw):
            hits += 0.7  # prefix while typing: "pass" -> "password"
    return hits / len(qw)


def rank(query, clips, vectors=None, query_vec=None, now=None, limit=50):
    """Return clips (dicts with text, created, pinned) best-first.

    vectors: (n, d) array aligned with clips, or None for keyword-only search.
    """
    now = now or time.time()
    if not clips:
        return []
    if not query.strip():
        return sorted(clips, key=lambda c: (not c.get("pinned"), -c["created"]))[:limit]

    kw = np.array([keyword_score(query, c["text"]) for c in clips], dtype=np.float32)
    age_days = np.array([(now - c["created"]) / 86400 for c in clips], dtype=np.float32)
    recency = 1.0 / (1.0 + age_days / 7.0)  # 1.0 today, 0.5 a week ago
    pinned = np.array([1.0 if c.get("pinned") else 0.0 for c in clips], dtype=np.float32)

    if vectors is not None and query_vec is not None and len(vectors) == len(clips):
        sem = vectors @ query_vec
        score = 0.65 * sem + 0.35 * kw + 0.05 * recency + 0.03 * pinned
        # Keep clips that match a word, or that are close in meaning to the best match.
        best = float(sem.max())
        keep = (kw > 0.0) | ((sem > 0.2) & (sem >= best - 0.1))
    else:
        score = kw + 0.05 * recency + 0.03 * pinned
        keep = kw > 0.0
    order = [i for i in np.argsort(-score) if keep[i]]
    return [dict(clips[i], score=float(score[i])) for i in order[:limit]]
