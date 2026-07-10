import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db import conn

# Set stdout to UTF-8 to prevent encoding errors on Windows terminal
sys.stdout.reconfigure(encoding='utf-8')

with conn() as c:
    rows = c.execute("SELECT title, raw_text FROM items WHERE source_kind='video' LIMIT 5").fetchall()
for r in rows:
    # Remove emoji/non-ascii to be 100% safe
    title_safe = r[0].encode('ascii', 'ignore').decode('ascii')
    desc_len = len(r[1]) if r[1] else 0
    desc_safe = r[1][:150].encode('ascii', 'ignore').decode('ascii') if r[1] else ""
    print(f"Title: {title_safe}")
    print(f"Description length: {desc_len} chars")
    if desc_safe:
        print(f"Snippet: {desc_safe}")
    print("-" * 50)
