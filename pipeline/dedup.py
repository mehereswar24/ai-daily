"""Cluster near-duplicate items via title token Jaccard similarity.

When the same story hits multiple sources (a Llama release shows up on HF,
the Meta blog, HN, Reddit, and a newsletter the same day), we group them
into one canonical cluster so the digest shows it once.

This is intentionally lightweight: no embeddings, no extra model downloads.
For tighter dedup, swap in nomic-embed-text via Ollama in a future step.
"""
import re
from collections import defaultdict

STOPWORDS = {
    "the", "a", "an", "of", "for", "in", "on", "to", "and", "or", "is", "are",
    "with", "as", "by", "at", "from", "this", "that", "we", "our", "your",
    "ai", "ml", "model", "models", "new", "released", "release", "update",
    "updates", "today", "now", "via", "use", "using", "how", "what",
}
TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(title: str) -> set[str]:
    return {t for t in TOKEN_RE.findall(title.lower()) if t not in STOPWORDS and len(t) > 2}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = a & b
    if not inter:
        return 0.0
    return len(inter) / len(a | b)


def cluster_recent(hours: int = 72, threshold: float = 0.55) -> dict:
    """Walk recent items, assign cluster_id grouping near-duplicates."""
    from db import conn
    from datetime import datetime, timezone, timedelta

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    cutoff_iso = cutoff.isoformat()

    with conn() as c:
        rows = list(c.execute(
            "SELECT id, title, source FROM items WHERE fetched_at >= ? ORDER BY id",
            (cutoff_iso,),
        ))

    tokenized = [(r["id"], r["source"], _tokens(r["title"] or "")) for r in rows]

    clusters: list[list[int]] = []
    cluster_tokens: list[set[str]] = []
    item_to_cluster: dict[int, int] = {}

    for item_id, source, toks in tokenized:
        best_idx = -1
        best_score = 0.0
        for idx, ct in enumerate(cluster_tokens):
            s = _jaccard(toks, ct)
            if s > best_score:
                best_score = s
                best_idx = idx
        if best_idx >= 0 and best_score >= threshold:
            clusters[best_idx].append(item_id)
            cluster_tokens[best_idx] = cluster_tokens[best_idx] | toks
            item_to_cluster[item_id] = best_idx
        else:
            clusters.append([item_id])
            cluster_tokens.append(set(toks))
            item_to_cluster[item_id] = len(clusters) - 1

    # Assign cluster_id only when there's more than one item in a cluster.
    with conn() as c:
        for cid, members in enumerate(clusters):
            if len(members) < 2:
                continue
            for item_id in members:
                c.execute("UPDATE items SET cluster_id=? WHERE id=?", (cid + 1, item_id))

    multi = sum(1 for m in clusters if len(m) > 1)
    grouped = sum(len(m) for m in clusters if len(m) > 1)
    return {"items_seen": len(rows), "clusters": len(clusters), "multi_clusters": multi, "grouped_items": grouped}
