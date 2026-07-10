"""Daily entry point. Fetch -> store -> classify -> enrich -> dedup -> render -> send.

Run this once a day (via Task Scheduler or cron). It is idempotent: URL dedup
means a re-run on the same day only processes genuinely new items.
"""
from collections import Counter
from datetime import datetime, timezone

from db import (
    init_db, save_items, record_source_run, total_items, category_counts,
    conn,
)
from fetchers import all_fetchers
from pipeline import (
    classify_pending, classify_topics_pending, enrich_pending,
    cluster_recent, apply_preferences, extract_video_topics_pending,
)
from digest import build_digest, render_digest_to_file, send_digest, build_index


def main(lookback_hours: int = 336, enrichment_limit: int | None = None,
         video_limit: int = 10):
    init_db()

    # ── 1. Fetch ────────────────────────────────────────────────────────
    print("=" * 60)
    print(f"AI DAILY · {datetime.now(timezone.utc).isoformat()}")
    print("=" * 60)
    print("\n[1/6] FETCH")
    fetchers = all_fetchers(lookback_hours=lookback_hours)
    fetched_total = new_total = dup_total = 0
    for f in fetchers:
        try:
            items = f.fetch()
        except Exception as e:
            print(f"  [{f.source}] ERROR: {e}")
            record_source_run(f.source, items_count=0, error=str(e))
            continue
        new, dup = save_items(items)
        record_source_run(f.source, items_count=new)
        fetched_total += len(items)
        new_total += new
        dup_total += dup
        print(f"  [{f.source:30}] fetched={len(items):>3}  new={new:>3}  dup={dup:>3}")
    print(f"  TOTAL: fetched={fetched_total} new={new_total} dup={dup_total}")
    print(f"  DB holds {total_items()} items.")

    # ── 2. Classify ────────────────────────────────────────────────────
    print("\n[2/6] CLASSIFY (models)")
    stats = classify_pending()
    print(f"  total={stats['total']}  rule_based={stats['rule_based']}  "
          f"llm_used={stats['llm_used']}  failed={stats['llm_failed']}")
    t_stats = classify_topics_pending()
    print(f"  topics tagged (non-models): {t_stats['tagged']}")

    # ── 2b. Video topic/tech extraction (incremental backfill) ──────────
    print("\n[3/7] EXTRACT VIDEO TOPICS (full-transcript breakdown)")
    if video_limit > 0:
        v_stats = extract_video_topics_pending(limit=video_limit)
        print(f"  pending={v_stats['pending']}  ok={v_stats['ok']}  "
              f"transcript={v_stats['with_transcript']}  "
              f"no_caption={v_stats['no_transcript']}  err={v_stats['err']}")
    else:
        print("  skipped (video_limit=0)")

    # ── 3. Enrich (summary + importance + entities) ─────────────────────
    print("\n[4/7] ENRICH (LLM summaries)")
    # By default cap to a reasonable batch — LLM enrichment is the slow step.
    with conn() as c:
        pending = c.execute(
            "SELECT COUNT(*) FROM items WHERE summary IS NULL OR summary=''"
        ).fetchone()[0]
    cap = enrichment_limit if enrichment_limit is not None else min(pending, 80)
    if cap > 0:
        e_stats = enrich_pending(limit=cap)
        print(f"  processed={e_stats['ok']+e_stats['err']}  ok={e_stats['ok']}  err={e_stats['err']}  "
              f"(pending after: {pending - cap})")
    else:
        print("  nothing pending")

    # ── 4. Dedup (cluster near-duplicate stories) ───────────────────────
    print("\n[5/7] DEDUP (cluster near-duplicates)")
    d_stats = cluster_recent(hours=72, threshold=0.55)
    print(f"  seen={d_stats['items_seen']}  clusters={d_stats['clusters']}  "
          f"multi={d_stats['multi_clusters']}  grouped={d_stats['grouped_items']}")

    # apply user preferences (boost / ignore) before ranking for the digest
    p_stats = apply_preferences()
    print(f"  preferences: boosted={p_stats['boosted']}  ignored={p_stats['ignored']}")

    # ── 5. Render digest ────────────────────────────────────────────────
    print("\n[6/7] RENDER")
    ctx = build_digest(window_hours=lookback_hours)
    html_path = render_digest_to_file(ctx)
    print(f"  wrote {html_path}")
    print(f"  top_stories={len(ctx['top_stories'])}  models={ctx['models_count']}  "
          f"papers={len(next((s['items'] for s in ctx['sections'] if s['title']=='Papers'), []))}")

    # Update the archive index
    idx_path = build_index()
    print(f"  index: {idx_path}")

    # ── 6. Deliver ──────────────────────────────────────────────────────
    print("\n[7/7] DELIVER")
    result = send_digest(html_path)
    if result.get("delivered"):
        print(f"  delivered via {result.get('via')} (id={result.get('id')})")
    else:
        print(f"  fallback: {result.get('fallback')} — {result.get('reason') or result.get('error')}")
        if result.get("url"):
            print(f"  view: {result['url']}")

    # Morning push to the mobile app (Web Push to subscribed devices).
    try:
        from chat.push import send_all, load_subs
        tops = ctx.get("top_stories") or []
        headline = tops[0]["title"] if tops else "Fresh models, papers & releases."
        body = (f"{ctx['total_items']} items · {ctx['dashboard']['new_models_window']} new models"
                f" · {len(ctx.get('videos') or [])} videos\n{headline}")
        if load_subs():
            push = send_all("Your morning AI briefing ☀️", body, url="/")
            print(f"  push: sent={push.get('sent')} of {push.get('total')} subscribers")
        else:
            print("  push: no subscribers yet (open the app and tap 🔔 Alerts)")
    except Exception as e:
        print(f"  push: skipped ({e})")

    print("\n=== Category snapshot ===")
    for cat, n in category_counts():
        print(f"  {cat:18}  {n}")
    print()


if __name__ == "__main__":
    main()
