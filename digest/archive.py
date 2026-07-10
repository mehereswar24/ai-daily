"""Generate a simple index page listing every digest in data/digests/."""
from datetime import datetime
from pathlib import Path

from config import ROOT

OUT_DIR = ROOT / "data" / "digests"
INDEX_PATH = OUT_DIR / "index.html"

INDEX_HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Daily — Archive</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,600&family=Space+Grotesk:wght@500;600&family=Inter:wght@400;500&display=swap" rel="stylesheet">
<style>
:root {
  --bg: #f5efe6; --surface: #fffdf8; --surface-2: #f1e9dc;
  --line: #e7ddcd; --line-2: #d8ccb8;
  --text: #211b15; --text-2: #6c5f50; --text-3: #9d9080;
  --accent: #e0552e; --accent-2: #d98a2b; --maxw: 760px;
  --display: "Fraunces", Georgia, serif;
  --ui: "Space Grotesk", "Inter", -apple-system, sans-serif;
  --body: "Inter", -apple-system, "Segoe UI", sans-serif;
}
* { box-sizing: border-box; }
body { font-family: var(--body); margin: 0; background: var(--bg); color: var(--text);
       line-height: 1.65; -webkit-font-smoothing: antialiased; }
body::before { content: ""; position: fixed; inset: 0; z-index: -1; pointer-events: none;
  background: radial-gradient(58vw 48vw at 88% -12%, color-mix(in srgb, var(--accent) 12%, transparent), transparent 68%),
             radial-gradient(52vw 44vw at -8% 2%, color-mix(in srgb, var(--accent-2) 10%, transparent), transparent 66%); }
header.mast { max-width: var(--maxw); margin: 0 auto; padding: 84px 24px 30px; }
.mast .kicker { font-family: var(--ui); font-size: 12px; letter-spacing: .14em; text-transform: uppercase;
                color: var(--accent); font-weight: 600; margin-bottom: 18px; }
.mast h1 { font-family: var(--display); font-size: clamp(44px, 9vw, 76px); margin: 0 0 14px;
           font-weight: 600; letter-spacing: -.02em; line-height: .98; }
.mast .subtitle { color: var(--text-2); font-size: 17px; max-width: 48ch; }
.wrap { max-width: var(--maxw); margin: 0 auto; padding: 8px 24px 90px; }
ul { list-style: none; padding: 0; margin: 0;
     border: 1px solid var(--line); border-radius: 18px; background: var(--surface); overflow: hidden;
     box-shadow: 0 10px 30px rgba(70,45,20,0.06); }
li a { display: flex; align-items: baseline; justify-content: space-between; gap: 12px;
       padding: 18px 22px; border-bottom: 1px solid var(--line); color: var(--text);
       text-decoration: none; font-weight: 500; font-size: 16px; transition: .14s; }
li:last-child a { border-bottom: none; }
li a:hover { color: var(--accent); background: var(--surface-2); }
.date { font-family: var(--ui); color: var(--text-3); font-size: 12.5px; font-weight: 500;
        font-variant-numeric: tabular-nums; }
</style></head><body>
<header class="mast">
  <div class="kicker">Archive</div>
  <h1>AI Daily</h1>
  <div class="subtitle">Daily digests of everything moving in AI &amp; ML.</div>
</header>
<div class="wrap">
<ul>
"""

INDEX_TAIL = "\n</ul></div></body></html>"


def build_index() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    digests = sorted(
        (p for p in OUT_DIR.glob("*.html") if p.name != "index.html"),
        reverse=True,
    )
    rows = []
    for p in digests:
        try:
            dt = datetime.strptime(p.stem, "%Y-%m-%d")
            label = dt.strftime("%A, %d %B %Y")
        except ValueError:
            label = p.stem
        rows.append(f'  <li><a href="{p.name}">{label}</a>'
                    f'<span class="date">{p.stem}</span></li>')
    INDEX_PATH.write_text(INDEX_HEAD + "\n".join(rows) + INDEX_TAIL, encoding="utf-8")
    return INDEX_PATH
