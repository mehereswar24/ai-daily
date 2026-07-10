import sys
import os
import time
import json

# Set up paths so we can import project files
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import conn
from pipeline.video_topics import extract_video_topics_pending
from pipeline.ollama import ping

def get_pending_videos_count():
    with conn() as c:
        rows = c.execute("SELECT metadata_json FROM items WHERE source_kind='video'").fetchall()
    count = 0
    for r in rows:
        try:
            meta = json.loads(r[0] or "{}")
        except Exception:
            meta = {}
        if "breakdown" not in meta:
            count += 1
    return count

def main():
    print("=" * 60)
    print("PROCESS VIDEO TOPICS & TECH EXTRACTION")
    print("=" * 60)

    if not ping():
        print("ERROR: Ollama server is not running. Please start Ollama first.")
        return

    pending = get_pending_videos_count()
    if pending == 0:
        print("No pending videos found in the database.")
        return

    print(f"Total pending videos found: {pending}")
    print("Starting video processing loop in batches of 50...")

    total_processed = 0
    total_with_transcript = 0
    total_no_transcript = 0
    total_err = 0

    start_time = time.time()

    while True:
        pending_now = get_pending_videos_count()
        if pending_now == 0:
            print("No more pending videos.")
            break

        print(f"\nProcessing next batch (Remaining pending: {pending_now})...")
        batch_start = time.time()

        # Extract topics for up to 50 videos
        stats = extract_video_topics_pending(limit=50, verbose=True)

        batch_time = time.time() - batch_start
        processed_this_batch = stats["ok"] + stats["err"]
        total_processed += stats["ok"]
        total_with_transcript += stats["with_transcript"]
        total_no_transcript += stats["no_transcript"]
        total_err += stats["err"]

        rate = processed_this_batch / batch_time if batch_time > 0 else 0
        print(f"Batch completed in {batch_time:.2f}s ({rate:.2f} items/sec)")
        print(f"  OK: {stats['ok']} | With Transcript: {stats['with_transcript']} | No Transcript: {stats['no_transcript']} | Error: {stats['err']}")

        if processed_this_batch == 0:
            print("No items were processed in this batch. Breaking to prevent infinite loop.")
            break

    total_time = time.time() - start_time
    print("\n" + "=" * 60)
    print("VIDEO PROCESSING COMPLETE!")
    print("=" * 60)
    print(f"Total videos successfully processed: {total_processed}")
    print(f"  With transcript: {total_with_transcript}")
    print(f"  No transcript (description fallback): {total_no_transcript}")
    print(f"Total errors/failures: {total_err}")
    print(f"Total elapsed time: {total_time:.2f}s")

if __name__ == "__main__":
    main()
