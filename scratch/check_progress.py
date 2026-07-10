import sys
import os
import json

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db import conn

def main():
    with conn() as c:
        rows = c.execute("SELECT metadata_json FROM items WHERE source_kind='video'").fetchall()
    processed = 0
    total = len(rows)
    for r in rows:
        try:
            meta = json.loads(r[0] or "{}")
            if "breakdown" in meta:
                processed += 1
        except Exception:
            pass
    print(f"Processed: {processed} / {total} videos")

if __name__ == "__main__":
    main()
