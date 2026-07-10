"""Gentle, resumable backfill of YouTube video topic/tech breakdowns.

Processes queued videos serially (full-transcript LLM extraction is the slow
part, ~1-2 min/video). If YouTube rate-limits the IP, the circuit breaker trips
and this script backs off, then resumes — so you can launch it and leave it
running (e.g. overnight). Resumable: already-analyzed videos are skipped, and a
transient block never marks a video caption-less.

    python scripts/backfill_videos.py            # process everything queued
    python scripts/backfill_videos.py 300        # stop after ~300 done
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.video_topics import extract_video_topics_pending, _pending_videos
from digest.render import render_digest_to_file


def main(target: int = 100_000, batch: int = 20, backoff: int = 1800) -> None:
    done_total = 0
    while done_total < target:
        pending = len(_pending_videos(1_000_000))
        if pending == 0:
            print("[videos] all caught up — nothing queued.", flush=True)
            break
        n = min(batch, target - done_total)
        s = extract_video_topics_pending(limit=n, throttle=2.0)
        done_total += s["ok"]
        print(f"[videos] ok={s['ok']} blocked={s['blocked']} "
              f"no_caption={s['no_transcript']} err={s['err']} | "
              f"done={done_total} queued~{pending}", flush=True)

        if s["ok"] > 0:                       # refresh the digest as we progress
            try:
                render_digest_to_file()
            except Exception as e:
                print(f"[videos] (render skipped: {e})", flush=True)

        # If the IP is being rate-limited, stop hammering and wait it out.
        if s.get("aborted") == "ip_blocked" or (s["ok"] == 0 and s["blocked"] > 0):
            print(f"[videos] rate-limited — backing off {backoff // 60} min, "
                  f"then resuming…", flush=True)
            time.sleep(backoff)

    print(f"[videos] DONE — analyzed {done_total} this session.", flush=True)


if __name__ == "__main__":
    tgt = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
    main(tgt)
