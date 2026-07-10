"""LLM-based enrichment: per-item summary, importance score, entities.

Runs Ollama once per item. The classifier already ran in step 4, so
`category`/`modality`/`org` are usually populated and inform the prompt.
"""
import json
from typing import Iterable

from .ollama import OllamaError, generate_json

KIND_HINTS = {
    "model":   "a new model release",
    "paper":   "an academic paper",
    "blog":    "a lab/company blog post",
    "news":    "a newsletter / industry news item",
    "post":    "a discussion post (Reddit / HN)",
    "repo":    "a software release",
    "benchmark":"a benchmark / leaderboard update",
}


def _truncate(s: str | None, n: int = 1500) -> str:
    if not s:
        return ""
    return s[:n]


def enrich_item(row: dict) -> dict:
    """Return dict with keys: summary, importance, entities (list)."""
    kind = row.get("source_kind", "post")
    kind_hint = KIND_HINTS.get(kind, "an item")
    org = row.get("org") or "unknown"
    category = row.get("category") or "uncategorized"

    text = _truncate(row.get("raw_text"))
    title = row.get("title", "")

    prompt = (
        f"You are summarizing an AI/ML item for a daily news digest.\n"
        f"This item is {kind_hint}. Org: {org}. Category: {category}.\n\n"
        f"Title: {title}\n"
        f"Body: {text}\n\n"
        f"Tasks:\n"
        f"1. summary: 1-3 plain sentences. Focus on what changed, what was released, why it matters. "
        f"No fluff, no marketing language. Skip the words 'today', 'recently', 'new'.\n"
        f"2. importance: integer 1..10. 10 = frontier release, paradigm shift, top-lab launch. "
        f"7-8 = significant new model or benchmark SOTA. 4-6 = notable but niche. 1-3 = minor / noise.\n"
        f"3. entities: list of named entities mentioned — organizations, model names, benchmarks, people. "
        f"Max 8 strings, deduplicated, no generic words."
    )
    schema = (
        '{"summary": "<1-3 sentences>", '
        '"importance": <int 1-10>, '
        '"entities": ["<string>", ...]}'
    )

    try:
        out = generate_json(prompt, schema_hint=schema, temperature=0.1, timeout=180)
    except OllamaError as e:
        return {"summary": "", "importance": 3, "entities": [], "error": str(e)}

    summary = (out.get("summary") or "").strip()
    importance = out.get("importance")
    try:
        importance = max(1, min(10, int(importance)))
    except (TypeError, ValueError):
        importance = 3
    entities = out.get("entities") or []
    if not isinstance(entities, list):
        entities = []
    entities = [str(e).strip() for e in entities if str(e).strip()][:8]

    return {"summary": summary, "importance": importance, "entities": entities}


def enrich_pending(limit: int | None = None, verbose: bool = True) -> dict:
    """Enrich all items in DB that don't yet have a summary."""
    from db import conn, _now_iso  # noqa
    import sqlite3

    with conn() as c:
        q = "SELECT * FROM items WHERE summary IS NULL OR summary = ''"
        if limit:
            q += f" LIMIT {int(limit)}"
        rows = list(c.execute(q))

    stats = {"total": len(rows), "ok": 0, "err": 0}
    for i, row in enumerate(rows, 1):
        d = dict(row)
        # Parse metadata so prompt could use it later if needed
        try:
            d["metadata"] = json.loads(d.get("metadata_json") or "{}")
        except Exception:
            d["metadata"] = {}

        result = enrich_item(d)
        ok = "error" not in result
        if verbose and (i == 1 or i % 10 == 0 or i == len(rows)):
            print(f"  [enrich] {i}/{len(rows)}  imp={result['importance']}  '{(result['summary'] or '')[:60]}...'")

        with conn() as c:
            c.execute(
                "UPDATE items SET summary=?, importance=?, entities_json=? WHERE id=?",
                (result["summary"], result["importance"], json.dumps(result["entities"]), row["id"]),
            )
        if ok:
            stats["ok"] += 1
        else:
            stats["err"] += 1
    return stats
