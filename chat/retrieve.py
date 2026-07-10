"""Lexical retrieval over the items table.

No embedding store exists for items today, so this scores rows by query-term
overlap across their searchable text (title weighted highest), including video
topic/tech breakdowns. Cheap, offline, and good enough to ground the LLM.
"""
import json
import re

_STOP = {
    "the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "are",
    "what", "which", "who", "how", "do", "does", "did", "can", "you", "tell",
    "me", "about", "with", "that", "this", "it", "i", "my", "was", "were", "be",
    "have", "has", "show", "list", "give", "any", "all", "from", "as", "at",
}


def _tokens(q: str) -> list[str]:
    words = re.findall(r"[a-z0-9][a-z0-9.+\-]{1,}", (q or "").lower())
    return [w for w in words if w not in _STOP and len(w) >= 2]


def _video_extra(meta: dict) -> str:
    bd = (meta or {}).get("breakdown") or {}
    parts = list(bd.get("topics") or [])
    for t in bd.get("tech") or []:
        if t.get("name"):
            parts.append(t["name"])
        if t.get("note"):
            parts.append(t["note"])
    return " ".join(parts)


def retrieve(question: str, k: int = 12) -> list[dict]:
    """Return up to k relevant items as dicts with a ready-to-use context block."""
    from db import conn

    toks = _tokens(question)
    if not toks:
        return []

    # Prefilter in SQL so we never pull the whole (possibly huge) table into
    # Python — only rows matching at least one query term, capped.
    cols = ("source_kind", "source", "title", "summary", "org", "category", "url",
            "importance", "entities_json", "metadata_json")
    fields = ("title", "summary", "org", "category", "entities_json", "metadata_json")
    clause = "(" + " OR ".join(f"LOWER(IFNULL({f},'')) LIKE ?" for f in fields) + ")"
    where, params = [], []
    for t in toks[:8]:
        where.append(clause)
        params.extend([f"%{t}%"] * len(fields))
    sql = (f"SELECT {', '.join(cols)} FROM items WHERE "
           + " OR ".join(where) + " LIMIT 5000")
    with conn() as c:
        rows = list(c.execute(sql, params))

    scored = []
    for r in rows:
        d = dict(r)
        try:
            meta = json.loads(d.get("metadata_json") or "{}")
        except Exception:
            meta = {}
        title = (d.get("title") or "").lower()
        body = " ".join(str(x) for x in (
            d.get("summary"), d.get("org"), d.get("category"),
            d.get("entities_json"))).lower()
        if d.get("source_kind") == "video":
            body += " " + _video_extra(meta).lower()

        score = 0
        for t in toks:
            score += 3 * title.count(t) + body.count(t)
        if score <= 0:
            continue
        # nudge by importance so flagship items win ties
        score += 0.1 * (d.get("importance") or 0)
        scored.append((score, d, meta))

    scored.sort(key=lambda x: -x[0])
    out = []
    for score, d, meta in scored[:k]:
        kind = d.get("source_kind") or "item"
        snippet = (d.get("summary") or "").strip()
        block = f"[{kind}] {d.get('title','')}"
        if d.get("org"):
            block += f" (org: {d['org']})"
        if d.get("category"):
            block += f" [{d['category']}]"
        if snippet:
            block += f"\n{snippet}"
        if kind == "video":
            extra = _video_extra(meta)
            if extra:
                block += f"\nMentions: {extra[:400]}"
        block += f"\nURL: {d.get('url','')}"
        out.append({
            "title": d.get("title", ""),
            "url": d.get("url", ""),
            "kind": kind,
            "block": block[:700],
        })
    return out
