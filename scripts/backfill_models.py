"""Deep HuggingFace model backfill.

Streams the top-N models by downloads into the DB in batches. Resumable: URL
dedup means re-running continues where breadth is missing rather than redoing
work. Safe to run in the background for a long time.

    python scripts/backfill_models.py 500000      # target count
    python scripts/backfill_models.py             # default 200000

The HTML digest stays usable regardless of catalog size — the renderer only
materializes the top few thousand models (see MODEL_RENDER_CAP in render.py).
"""
import sys
import time
from pathlib import Path

# allow running as `python scripts/backfill_models.py` from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db import init_db, save_items
from fetchers.huggingface import HuggingFaceFetcher


def main(target: int = 200_000, batch: int = 1000) -> None:
    init_db()
    f = HuggingFaceFetcher()
    t0 = time.time()
    buf, swept, new_total, dup_total = [], 0, 0, 0
    print(f"[backfill] target={target:,} — streaming by downloads…", flush=True)
    for it in f.iter_by_downloads(target, page_limit=batch):
        buf.append(it)
        swept += 1
        if len(buf) >= batch:
            new, dup = save_items(buf)
            new_total += new
            dup_total += dup
            buf.clear()
            rate = swept / max(time.time() - t0, 1)
            print(f"[backfill] swept={swept:,}  new={new_total:,}  dup={dup_total:,}  "
                  f"({rate:.0f}/s)", flush=True)
    if buf:
        new, dup = save_items(buf)
        new_total += new
        dup_total += dup
    print(f"[backfill] DONE  swept={swept:,}  new={new_total:,}  dup={dup_total:,}  "
          f"in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    tgt = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000
    main(tgt)
