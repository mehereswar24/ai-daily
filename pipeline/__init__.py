from .classify import classify, classify_rule_based, classify_with_llm, topic_of
from .enrich import enrich_item, enrich_pending
from .dedup import cluster_recent
from .preferences import apply_preferences
from .taxonomy import CATEGORIES, modality_of
from .video_topics import extract_video_topics_pending

__all__ = [
    "classify",
    "classify_rule_based",
    "classify_with_llm",
    "enrich_item",
    "enrich_pending",
    "extract_video_topics_pending",
    "CATEGORIES",
    "modality_of",
]


def classify_pending() -> dict:
    """Classify all unclassified model items in the DB.

    Returns stats dict: {rule_based, llm_used, llm_failed, total}.
    """
    import json as _json
    from concurrent.futures import ThreadPoolExecutor
    from db import unclassified_models, update_classification

    rows = unclassified_models()
    stats = {"total": len(rows), "rule_based": 0, "llm_used": 0, "llm_failed": 0}
    if not rows:
        return stats

    to_classify_llm = []

    for row in rows:
        d = dict(row)
        try:
            d["metadata"] = _json.loads(d.get("metadata_json") or "{}")
        except Exception:
            d["metadata"] = {}

        cat, reason = classify_rule_based(d)
        if cat is None and reason.startswith("ambiguous"):
            to_classify_llm.append((row["id"], d))
        else:
            if cat is None:
                cat = "Other"
            update_classification(row["id"], cat, modality_of(cat))
            stats["rule_based"] += 1

    if to_classify_llm:
        def process_one(item):
            row_id, d = item
            try:
                cat = classify_with_llm(d)
                return row_id, cat
            except Exception:
                return row_id, "Other"

        with ThreadPoolExecutor(max_workers=12) as executor:
            results = list(executor.map(process_one, to_classify_llm))

        for row_id, cat in results:
            update_classification(row_id, cat, modality_of(cat))
            stats["llm_used"] += 1
            if cat == "Other":
                stats["llm_failed"] += 1

    return stats


def classify_topics_pending() -> dict:
    """Assign a broad topic category to every non-model item lacking one."""
    from db import conn

    with conn() as c:
        rows = list(c.execute(
            "SELECT id, title, raw_text, source_kind FROM items "
            "WHERE source_kind != 'model' AND (category IS NULL OR category = '')"
        ))
        n = 0
        for r in rows:
            cat = topic_of(r["title"] or "", r["raw_text"] or "", r["source_kind"] or "")
            c.execute("UPDATE items SET category=? WHERE id=?", (cat, r["id"]))
            n += 1
    return {"tagged": n}
