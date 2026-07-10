"""Build benchmark bar-chart data for the digest.

Two kinds of charts:

1. LIVE rankings derived from data we already fetch (HuggingFace downloads /
   likes, OpenRouter context windows). These genuinely update every run — no
   hand-entered numbers, no risk of stale or invented scores.

2. CURATED eval scores from `benchmarks.json` at the project root (optional).
   Drop in real LMArena Elo / MMLU / GPQA / SWE-bench numbers you trust and they
   render alongside the live charts. See benchmarks.json for the format.
"""
import json
from collections import defaultdict

from config import ROOT


def _meta(row: dict) -> dict:
    try:
        return json.loads(row.get("metadata_json") or "{}")
    except Exception:
        return {}


def _short(title: str) -> str:
    """Drop the org/ prefix and 'Org: ' prefix for a compact bar label."""
    t = title.split(": ", 1)[-1]
    return t.split("/", 1)[-1] if "/" in t else t


def _bar(row: dict, value, m: dict) -> dict:
    return {
        "label": _short(row["title"]),
        "value": value,
        "org": row.get("org") or "",
        "closed": bool(m.get("closed_source")),
        "url": row.get("url"),
    }


def _live_charts() -> list[dict]:
    from db import conn

    # Cap the load: top models by downloads cover downloads/likes/trending, plus
    # all OpenRouter rows for the pricing/context charts (they may have low HF
    # downloads). Avoids loading a huge model table.
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM items WHERE source_kind='model' AND source='openrouter'")]
        rows += [dict(r) for r in c.execute(
            "SELECT * FROM items WHERE source_kind='model' AND source != 'openrouter' "
            "ORDER BY CAST(json_extract(metadata_json, '$.downloads') AS INTEGER) DESC "
            "LIMIT 30000")]

    downloads, likes, ctx, trending = [], [], [], []
    cheapest, open_dl = [], []
    for r in rows:
        m = _meta(r)
        dl = m.get("downloads")
        lk = m.get("likes")
        cl = m.get("context_length")
        ts = m.get("trending_score")
        if isinstance(dl, int) and dl > 0:
            downloads.append(_bar(r, dl, m))
            if not m.get("closed_source"):
                open_dl.append(_bar(r, dl, m))
        if isinstance(lk, int) and lk > 0:
            likes.append(_bar(r, lk, m))
        if isinstance(cl, int) and cl > 0:
            ctx.append(_bar(r, cl, m))
        if isinstance(ts, (int, float)) and ts > 0:
            trending.append(_bar(r, ts, m))
        # OpenRouter input price ($/M tokens); skip free (0) so the chart is meaningful
        price = (m.get("pricing") or {}).get("prompt")
        try:
            pin = float(price) * 1e6
        except (TypeError, ValueError):
            pin = None
        if pin and pin > 0:
            cheapest.append({**_bar(r, pin, m), "value": pin})

    def top(items, n=12):
        return sorted(items, key=lambda b: -b["value"])[:n]

    def bottom(items, n=12):
        return sorted(items, key=lambda b: b["value"])[:n]

    charts = []
    if trending:
        charts.append({
            "name": "Trending models right now",
            "note": "HuggingFace trending score · live",
            "fmt": "int",
            "bars": top(trending),
        })
    if downloads:
        charts.append({
            "name": "Most downloaded models",
            "note": "HuggingFace all-time downloads · live",
            "fmt": "int",
            "bars": top(downloads),
        })
    if open_dl:
        charts.append({
            "name": "Most downloaded open-weight models",
            "note": "HuggingFace downloads, open weights only · live",
            "fmt": "int",
            "bars": top(open_dl),
        })
    if likes:
        charts.append({
            "name": "Most liked models",
            "note": "HuggingFace likes · live",
            "fmt": "int",
            "bars": top(likes),
        })
    if ctx:
        # de-dup context by model family-ish: keep largest unique values' models
        charts.append({
            "name": "Largest context windows",
            "note": "Max context (tokens) · live via OpenRouter",
            "fmt": "int",
            "bars": top(ctx),
        })
    if cheapest:
        charts.append({
            "name": "Cheapest API models",
            "note": "Input price $/M tokens (lower is cheaper) · live via OpenRouter",
            "fmt": "price",
            "bars": bottom(cheapest),
        })
    return charts


def _curated_charts() -> list[dict]:
    path = ROOT / "benchmarks.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for chart in data.get("charts", []):
        bars = [
            {"label": b.get("model", "?"), "value": b.get("score", 0),
             "org": b.get("org", ""), "closed": b.get("closed", False), "url": b.get("url")}
            for b in chart.get("scores", [])
            if isinstance(b.get("score"), (int, float))
        ]
        if not bars:
            continue
        bars.sort(key=lambda b: -b["value"])
        out.append({
            "name": chart.get("name", "Benchmark"),
            "note": chart.get("note", "curated"),
            "fmt": chart.get("fmt", "num"),
            "bars": bars[:12],
        })
    return out


def build_benchmarks() -> list[dict]:
    """Return a list of charts, each: {name, note, fmt, bars:[{label,value,...}]}.
    A `max` and `pct` are added to each bar for CSS bar widths."""
    charts = _curated_charts() + _live_charts()
    for ch in charts:
        mx = max((b["value"] for b in ch["bars"]), default=0) or 1
        for b in ch["bars"]:
            b["pct"] = round(100 * b["value"] / mx, 1)
            if ch["fmt"] == "int":
                b["display"] = f"{int(b['value']):,}"
            elif ch["fmt"] == "price":
                v = b["value"]
                b["display"] = f"${v:.3f}" if v < 1 else f"${v:.2f}"
            else:
                v = b["value"]
                b["display"] = f"{v:g}"
    return charts
