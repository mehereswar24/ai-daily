"""Bulk rule-based classification of every unclassified model.

Pure tier-1 (pipeline_tag + keyword rules) — no LLM, no network — so it can
categorize the entire half-million-model catalog in one fast pass. Ambiguous
text-generation models default to LLM; truly unmapped ones become Other.

    python scripts/classify_all_models.py
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db import conn
from pipeline.classify import classify_rule_based
from pipeline.taxonomy import modality_of


def main() -> None:
    t0 = time.time()
    with conn() as c:
        rows = c.execute(
            "SELECT id, title, metadata_json FROM items "
            "WHERE source_kind='model' AND (category IS NULL OR category='')"
        ).fetchall()
        print(f"unclassified models: {len(rows):,}", flush=True)

        updates = []
        for r in rows:
            try:
                md = json.loads(r["metadata_json"] or "{}")
            except Exception:
                md = {}
            cat, reason = classify_rule_based({"title": r["title"], "metadata": md})
            if cat is None:
                cat = "LLM" if reason.startswith("ambiguous") else "Other"
            updates.append((cat, modality_of(cat), r["id"]))

        c.executemany("UPDATE items SET category=?, modality=? WHERE id=?", updates)
    print(f"classified {len(updates):,} models in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
