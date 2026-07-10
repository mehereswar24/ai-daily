"""Build the daily digest from items in the DB and render to HTML."""
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from config import ROOT


TEMPLATES = Path(__file__).parent / "templates"
OUT_DIR = ROOT / "data" / "digests"
OUT_DIR.mkdir(parents=True, exist_ok=True)

_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True, lstrip_blocks=True,
)


def _compact(n) -> str:
    """1234567 -> '1.2M'. For dashboard metric chips."""
    try:
        n = int(n or 0)
    except (TypeError, ValueError):
        return "0"
    if n >= 1_000_000_000:
        return f"{n / 1e9:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1e6:.1f}M"
    if n >= 1_000:
        return f"{n / 1e3:.1f}k"
    return str(n)


def _hue(s: str) -> int:
    """Stable hue (0-359) from a string, for per-org monogram colors."""
    return sum(ord(c) for c in (s or "x")) % 360


_env.filters["compact"] = _compact
_env.filters["hue"] = _hue


# How many items to show per section. Generous caps so the digest holds
# essentially everything fetched; bump a value if you want a hard ceiling.
LIMITS = {
    "top_stories":   8,
    "models_per_cat": 1000,
    "paper":         1000,
    "blog":          1000,
    "news":          1000,
    "post":          1000,
    "repo":          1000,
}

# Scale guards: the model catalog may be huge (the bulk download sweep can pull
# hundreds of thousands). Load only the top-by-downloads slice for aggregates,
# and render only a browsable subset.
MODEL_INSIGHT_CAP = 25000      # rows loaded into memory for insights/aggregates
MODEL_PER_CAT_RENDER = 120     # model cards rendered per category dropdown


def _rows_to_dicts(rows) -> list[dict]:
    out = []
    for r in rows:
        d = dict(r)
        if d.get("metadata_json"):
            try:
                d["metadata"] = json.loads(d["metadata_json"])
            except Exception:
                d["metadata"] = {}
        out.append(d)
    return out


def _dedupe_by_cluster(items: list[dict]) -> list[dict]:
    """When items share a cluster_id, keep only the highest-importance one."""
    by_cluster: dict[int, dict] = {}
    out = []
    for it in items:
        cid = it.get("cluster_id")
        if cid is None:
            out.append(it)
            continue
        existing = by_cluster.get(cid)
        if existing is None or (it.get("importance") or 0) > (existing.get("importance") or 0):
            by_cluster[cid] = it
    return out + list(by_cluster.values())


def build_digest(window_hours: int = 336) -> dict:
    """Pull recent items, group them into sections, return a render-ready dict."""
    from db import conn

    cutoff_iso = (datetime.now(timezone.utc) - timedelta(hours=window_hours)).isoformat()
    with conn() as c:
        rows = list(c.execute(
            "SELECT * FROM items WHERE COALESCE(published_at, fetched_at) >= ? "
            "ORDER BY COALESCE(importance, 0) DESC, published_at DESC",
            (cutoff_iso,),
        ))
    items = _dedupe_by_cluster(_rows_to_dicts(rows))

    # Top stories: high-importance items. Models are gated harder — the small
    # local LLM tends to overrate random fine-tunes, so a model only qualifies
    # if it clears a higher bar AND comes from a recognized major org. Other
    # kinds (papers, blogs, news) qualify at the normal threshold.
    from fetchers.huggingface import KNOWN_ORGS
    _known_lower = {o.lower() for o in KNOWN_ORGS}

    def _is_top_candidate(i: dict) -> bool:
        imp = i.get("importance") or 0
        if i.get("source_kind") == "model":
            org = (i.get("org") or i.get("title", "").split("/")[0]).lower()
            return imp >= 8 and org in _known_lower
        return imp >= 7

    candidates = sorted(
        (i for i in items if _is_top_candidate(i)),
        key=lambda x: -(x.get("importance") or 0),
    )
    # Cap per source so one chatty blog can't fill the whole list.
    top_stories, per_source = [], defaultdict(int)
    for it in candidates:
        if len(top_stories) >= LIMITS["top_stories"]:
            break
        src = it.get("source")
        if per_source[src] >= 2:
            continue
        per_source[src] += 1
        top_stories.append(it)
    top_urls = {i["url"] for i in top_stories}

    # Models: show the WHOLE catalog (not date-windowed) so flagship releases
    # like Kimi / DeepSeek / Qwen are always browsable and searchable, even if
    # they were published months ago and fall outside the digest window.
    # The catalog can hold hundreds of thousands of models. Loading them all
    # into memory every render would OOM/crawl, so we pull only the top
    # MODEL_INSIGHT_CAP by downloads (a power-law tail — the rest have ~0
    # downloads and don't move any aggregate). Total count comes from SQL.
    with conn() as c:
        all_model_rows = list(c.execute(
            "SELECT * FROM items WHERE source_kind='model' "
            "ORDER BY CAST(json_extract(metadata_json, '$.downloads') AS INTEGER) DESC "
            "LIMIT ?", (MODEL_INSIGHT_CAP,)
        ))
        # API/closed models (OpenRouter) have no HF download count, so they'd
        # never make the top-by-downloads cut — but the dashboard's open/closed
        # split, frontier, and provider stats depend on them. Always include.
        all_model_rows += list(c.execute(
            "SELECT * FROM items WHERE source_kind='model' AND source='openrouter'"))
        total_models_db = c.execute(
            "SELECT COUNT(*) FROM items WHERE source_kind='model'").fetchone()[0]
    # de-dup (an OpenRouter row could already be in the top-by-downloads slice)
    _seen, _rows = set(), []
    for r in all_model_rows:
        if r["url"] in _seen:
            continue
        _seen.add(r["url"])
        _rows.append(r)
    model_items = [m for m in _rows_to_dicts(_rows) if m["url"] not in top_urls]

    def _downloads(m: dict) -> int:
        try:
            return int((m.get("metadata") or {}).get("downloads") or 0)
        except (TypeError, ValueError):
            return 0

    # Browse-by-category: TRUE catalog counts per category (over ALL models),
    # with the top MODEL_PER_CAT_RENDER models per category rendered inside
    # collapsible dropdowns. So the dropdown says "LLM 82,396" (real) while the
    # body lists the most-downloaded slice — the page stays openable.
    with conn() as c:
        cat_total = dict(c.execute(
            "SELECT COALESCE(NULLIF(category, ''), 'Other'), COUNT(*) "
            "FROM items WHERE source_kind='model' GROUP BY 1"))
        models_by_category = []
        for cat in sorted(cat_total, key=lambda k: -cat_total[k]):
            if cat == "Other":
                where, args = "(category IS NULL OR category = '')", ()
            else:
                where, args = "category = ?", (cat,)
            rows = c.execute(
                f"SELECT * FROM items WHERE source_kind='model' AND {where} "
                "ORDER BY CAST(json_extract(metadata_json, '$.downloads') AS INTEGER) DESC "
                "LIMIT ?", (*args, MODEL_PER_CAT_RENDER)
            ).fetchall()
            shown = [m for m in _rows_to_dicts(rows) if m["url"] not in top_urls]
            if shown:
                models_by_category.append(
                    {"cat": cat, "total": cat_total[cat], "shown": shown})

    # ── Dashboard aggregates ────────────────────────────────────────────
    def _closed(m: dict) -> bool:
        return bool((m.get("metadata") or {}).get("closed_source"))

    closed_models = [m for m in model_items if _closed(m)]
    open_models = [m for m in model_items if not _closed(m)]

    cat_counter = Counter(m.get("category") or "Other" for m in model_items)
    top_cats = cat_counter.most_common(14)
    cat_max = top_cats[0][1] if top_cats else 1
    cat_dist = [
        {"label": c, "value": n, "pct": round(100 * n / cat_max, 1)}
        for c, n in top_cats
    ]

    total_models = total_models_db
    split_max = max(len(open_models), len(closed_models), 1)
    open_closed = [
        {"label": "Open weights", "value": len(open_models),
         "pct": round(100 * len(open_models) / split_max, 1), "closed": False},
        {"label": "Closed / API", "value": len(closed_models),
         "pct": round(100 * len(closed_models) / split_max, 1), "closed": True},
    ]

    # Newest *notable* releases — restrict to recognized orgs so the list shows
    # real launches, not random community fine-tunes.
    dated = [m for m in model_items if m.get("published_at")]
    notable = [
        m for m in dated
        if (m.get("org") or m.get("title", "").split("/")[0]).lower() in _known_lower
    ]
    newest_models = sorted(notable, key=lambda x: x["published_at"], reverse=True)[:10]

    # Current frontier — the latest model from each major closed-model lab.
    FRONTIER_LABS = [("openai", "OpenAI"), ("anthropic", "Anthropic"),
                     ("google", "Google"), ("x-ai", "xAI")]
    frontier = []
    for org_key, lab in FRONTIER_LABS:
        cands = [m for m in closed_models
                 if (m.get("org") or "") == org_key and m.get("published_at")]
        if cands:
            latest = max(cands, key=lambda x: x["published_at"])
            md = latest.get("metadata") or {}
            frontier.append({
                "lab": lab,
                "title": latest["title"].split(": ", 1)[-1],
                "url": latest["url"],
                "date": (latest["published_at"] or "")[:10],
                "context": md.get("context_length"),
            })

    # Recent-activity counts: what landed inside the digest window, by kind.
    KIND_LABEL = {"model": "Models", "paper": "Papers", "blog": "Lab posts",
                  "news": "Newsletters", "post": "Discussions", "repo": "Releases"}
    win_counts = Counter(i.get("source_kind") for i in items)
    _act_max = max((win_counts.get(k, 0) for k in KIND_LABEL), default=1) or 1
    activity = [
        {"label": KIND_LABEL[k], "value": win_counts.get(k, 0),
         "pct": round(100 * win_counts.get(k, 0) / _act_max, 1)}
        for k in ["model", "paper", "blog", "news", "post", "repo"]
    ]

    # Latest software releases in-window (vllm, llama.cpp, ollama, …).
    recent_repos = [i for i in items if i.get("source_kind") == "repo"][:8]

    # Which labs ship the most closed models
    prov_counter = Counter(m.get("org") or "?" for m in closed_models)

    dashboard = {
        "total_items": len(items),
        "total_models": total_models,
        "open_count": len(open_models),
        "closed_count": len(closed_models),
        "category_count": len(cat_counter),
        "source_count": len({i["source"] for i in items}),
        "new_models_window": win_counts.get("model", 0),
        "new_papers_window": win_counts.get("paper", 0),
        "cat_dist": cat_dist,
        "open_closed": open_closed,
        "newest_models": newest_models,
        "frontier": frontier,
        "activity": activity,
        "recent_repos": recent_repos,
        "top_providers": prov_counter.most_common(8),
        "window_days": round(window_hours / 24),
    }

    insights = build_insights(items, model_items, closed_models, open_models, _downloads, _closed)

    # Benchmarks: anything tagged Benchmarks (papers, blogs, news, posts) gets
    # its own section so leaderboard / eval / SOTA items are easy to find.
    bench_items = [
        i for i in items
        if i.get("category") == "Benchmarks"
        and i.get("source_kind") != "model"
        and i["url"] not in top_urls
    ]
    bench_urls = {i["url"] for i in bench_items}

    # Other sections (exclude items already pulled into Benchmarks)
    def section(title, kinds):
        sect_items = [
            i for i in items
            if i.get("source_kind") in kinds
            and i["url"] not in top_urls
            and i["url"] not in bench_urls
        ]
        return {"title": title, "items": sect_items[: LIMITS[kinds[0]]]}

    sections = [
        section("Papers",       ["paper"]),
        section("Lab posts",    ["blog"]),
        section("Newsletters",  ["news"]),
        section("Discussion",   ["post"]),
        section("Releases",     ["repo"]),
    ]

    from .benchmarks import build_benchmarks
    benchmark_charts = build_benchmarks()

    videos, videos_done, video_tools = build_videos()

    sources_seen = sorted({i["source"] for i in items})

    return {
        "date": datetime.now(timezone.utc).strftime("%a %d %b %Y"),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "total_items": len(items),
        "source_count": len(sources_seen),
        "top_stories": top_stories,
        "models_by_category": models_by_category,
        "models_count": sum(len(d["shown"]) for d in models_by_category),
        "models_total": total_models_db,
        "models_cat_count": len(models_by_category),
        "dashboard": dashboard,
        "benchmark_charts": benchmark_charts,
        "bench_news": bench_items[:1000],
        "sections": sections,
        "insights": insights,
        "videos": videos,
        "videos_count": len(videos),
        "videos_done": videos_done,
        "video_tools": video_tools,
    }


# Professional palette for donuts / legends (blue → slate → teal → indigo).
_PALETTE = ["#2563eb", "#0891b2", "#7c3aed", "#059669", "#d97706", "#dc2626",
            "#4f46e5", "#0284c7", "#16a34a", "#c026d3", "#ea580c", "#475569"]


def _donut(counter: Counter, surface_total: int | None = None, top: int = 9) -> dict:
    """Turn a Counter into a CSS conic-gradient donut + a colored legend."""
    items = counter.most_common(top)
    tot = sum(v for _, v in items) or 1
    segs, acc, stops = [], 0.0, []
    for i, (label, v) in enumerate(items):
        pct = 100 * v / tot
        color = _PALETTE[i % len(_PALETTE)]
        stops.append(f"{color} {acc:.3f}% {acc + pct:.3f}%")
        acc += pct
        segs.append({"label": label, "value": v, "pct": round(pct, 1), "color": color})
    return {"segments": segs, "conic": "conic-gradient(" + ", ".join(stops) + ")",
            "total": surface_total if surface_total is not None else tot}


def _bars(counter: Counter, top: int = 12) -> list[dict]:
    rows = counter.most_common(top)
    mx = rows[0][1] if rows else 1
    return [{"label": k, "value": v, "pct": round(100 * v / mx, 1)} for k, v in rows if k]


def _clean_title(m: dict) -> str:
    t = m.get("title", "").split(": ", 1)[-1]
    return t.split("/", 1)[-1] if "/" in t else t


def build_insights(items, model_items, closed_models, open_models, _downloads, _closed) -> dict:
    """Catalog-wide analytics: leaderboards, distributions, pricing, momentum,
    research focus, discussion, entities, importance, and source health."""
    import statistics
    from db import conn, source_states

    # Non-model rows are small (papers/posts/blogs/videos). Models are capped via
    # the already-loaded `model_items` (top by downloads), so we never load the
    # full model table here — that would blow up at hundreds of thousands.
    with conn() as c:
        non_model = _rows_to_dicts(list(c.execute(
            "SELECT * FROM items WHERE source_kind != 'model'")))
    all_rows = non_model + model_items   # used for importance / entities stats

    def _likes(m):
        try:
            return int((m.get("metadata") or {}).get("likes") or 0)
        except (TypeError, ValueError):
            return 0

    def _md(m):
        return m.get("metadata") or {}

    # ── Headline catalog totals ───────────────────────────────────────
    total_downloads = sum(_downloads(m) for m in model_items)
    total_likes = sum(_likes(m) for m in model_items)
    ctx_vals = [v for m in model_items if isinstance((v := _md(m).get("context_length")), int) and v > 0]
    providers = {_md(m).get("provider") for m in model_items if _md(m).get("provider")}

    # ── Org leaderboards (by model count, and by total downloads) ──────
    org_count = Counter(m["org"] for m in model_items if m.get("org"))
    org_by_count = _bars(org_count, 12)
    dl_by_org = defaultdict(int)
    for m in model_items:
        if m.get("org"):
            dl_by_org[m["org"]] += _downloads(m)
    _dl_rows = sorted(dl_by_org.items(), key=lambda kv: -kv[1])[:12]
    _dl_max = _dl_rows[0][1] if _dl_rows else 1
    org_by_downloads = [{"label": k, "value": v, "pct": round(100 * v / _dl_max, 1)} for k, v in _dl_rows]

    # ── Donuts: modality split & open/closed ──────────────────────────
    modality_donut = _donut(Counter(m["modality"] for m in model_items if m.get("modality")),
                            surface_total=len(model_items))
    oc = Counter()
    oc["Open weights"] = len(open_models)
    oc["Closed / API"] = len(closed_models)
    open_closed_donut = _donut(oc, surface_total=len(model_items), top=2)

    # ── Task & framework distributions ────────────────────────────────
    pipeline_tags = _bars(Counter(_md(m).get("pipeline_tag") for m in model_items if _md(m).get("pipeline_tag")), 12)
    libraries = _bars(Counter(_md(m).get("library_name") for m in model_items if _md(m).get("library_name")), 10)

    # ── Context-window distribution ───────────────────────────────────
    _cbuckets = [("≤ 8K", 0, 8192), ("8–32K", 8192, 32768), ("32–128K", 32768, 131072),
                 ("128K–1M", 131072, 1_000_000), ("≥ 1M", 1_000_000, 10**13)]
    ctx_counts = []
    for label, lo, hi in _cbuckets:
        n = sum(1 for c in ctx_vals if (c <= hi if lo == 0 else lo < c <= hi))
        ctx_counts.append((label, n))
    _cmax = max((n for _, n in ctx_counts), default=1) or 1
    context_dist = [{"label": l, "value": n, "pct": round(100 * n / _cmax, 1)} for l, n in ctx_counts]
    median_ctx = int(statistics.median(ctx_vals)) if ctx_vals else 0
    max_ctx = max(ctx_vals) if ctx_vals else 0

    # ── Pricing (OpenRouter $/M tokens) ───────────────────────────────
    def _price(m, key):
        try:
            return float((_md(m).get("pricing") or {}).get(key))
        except (TypeError, ValueError):
            return None

    priced = []
    for m in model_items:
        pin = _price(m, "prompt")
        if pin is None:
            continue
        pout = _price(m, "completion") or 0.0
        priced.append({"title": _clean_title(m), "url": m["url"], "org": m.get("org") or "",
                       "in": pin * 1e6, "out": pout * 1e6})
    free_count = sum(1 for p in priced if p["in"] == 0 and p["out"] == 0)
    paid = [p for p in priced if p["in"] > 0]
    pricing = {
        "cheapest": sorted(paid, key=lambda p: p["in"])[:7],
        "priciest": sorted(paid, key=lambda p: -p["in"])[:7],
        "free_count": free_count,
        "priced_count": len(priced),
    }

    # ── Momentum: trending now ────────────────────────────────────────
    trend = []
    for m in model_items:
        ts = _md(m).get("trending_score")
        if isinstance(ts, (int, float)) and ts > 0:
            trend.append({"title": _clean_title(m), "url": m["url"],
                          "org": m.get("org") or "", "score": int(ts)})
    trending = sorted(trend, key=lambda x: -x["score"])[:12]

    # ── Research focus: arxiv categories ──────────────────────────────
    _ARX = {"cs.CV": "Computer Vision", "cs.LG": "Machine Learning", "cs.CL": "NLP / Language",
            "cs.AI": "Artificial Intelligence", "cs.RO": "Robotics", "stat.ML": "Stats / ML",
            "cs.NE": "Neural / Evolutionary", "cs.IR": "Information Retrieval",
            "cs.HC": "Human-Computer", "cs.GR": "Graphics", "cs.DS": "Data Structures",
            "cs.SE": "Software Eng", "eess.AS": "Audio / Speech"}
    pcat = Counter()
    for r in all_rows:
        if r.get("source_kind") == "paper":
            cat = _md(r).get("primary_category")
            if cat:
                pcat[_ARX.get(cat, cat)] += 1
    research_focus = _bars(pcat, 10)

    # ── Top discussions (HN points + HF-papers upvotes) ───────────────
    disc = []
    for r in all_rows:
        md = _md(r)
        if r.get("source") == "hackernews":
            disc.append({"title": r["title"], "url": r["url"], "source": "Hacker News",
                         "score": md.get("points") or 0, "comments": md.get("num_comments") or 0})
        elif r.get("source") == "hf-papers":
            disc.append({"title": r["title"], "url": r["url"], "source": "HF Papers",
                         "score": md.get("upvotes") or 0, "comments": 0})
    discussions = sorted(disc, key=lambda x: -(x["score"] or 0))[:12]

    # ── Importance distribution (10 → 1) ──────────────────────────────
    imp = Counter(r["importance"] for r in all_rows if r.get("importance"))
    _imax = max(imp.values(), default=1) or 1
    importance_hist = [{"label": str(s), "value": imp.get(s, 0),
                        "pct": round(100 * imp.get(s, 0) / _imax, 1)} for s in range(10, 0, -1)]

    # ── Most-mentioned entities ───────────────────────────────────────
    ent, disp = Counter(), {}
    for r in all_rows:
        ej = r.get("entities_json")
        if not ej:
            continue
        try:
            lst = json.loads(ej)
        except Exception:
            continue
        for e in lst:
            if not isinstance(e, str):
                continue
            k = e.strip().lower()
            if 2 <= len(k) <= 40:
                ent[k] += 1
                disp.setdefault(k, e.strip())
    _emax = ent.most_common(1)[0][1] if ent else 1
    top_entities = [{"label": disp[k], "value": n, "pct": round(100 * n / _emax, 1)}
                    for k, n in ent.most_common(28) if n >= 2]

    # ── Source health (from the pipeline's source_state table) ────────
    source_health = []
    for r in source_states():
        d = dict(r)
        source_health.append({
            "source": d["source"],
            "count": d.get("items_count") or 0,
            "ok": not d.get("last_error"),
            "last": (d.get("last_success_at") or "")[:10],
        })
    source_health.sort(key=lambda x: -x["count"])

    return {
        "total_downloads": total_downloads,
        "total_likes": total_likes,
        "median_ctx": median_ctx,
        "max_ctx": max_ctx,
        "provider_count": len(providers),
        "org_by_count": org_by_count,
        "org_by_downloads": org_by_downloads,
        "modality_donut": modality_donut,
        "open_closed_donut": open_closed_donut,
        "pipeline_tags": pipeline_tags,
        "libraries": libraries,
        "context_dist": context_dist,
        "pricing": pricing,
        "trending": trending,
        "research_focus": research_focus,
        "discussions": discussions,
        "importance_hist": importance_hist,
        "top_entities": top_entities,
        "source_health": source_health,
    }


def build_videos() -> tuple[list[dict], int, list[dict]]:
    """Per-video topic/tech breakdowns + a 'tools mentioned across all videos'
    leaderboard. Returns (videos, fully_analyzed_count, video_tools)."""
    from db import conn

    with conn() as c:
        rows = _rows_to_dicts(list(c.execute(
            "SELECT * FROM items WHERE source_kind='video' "
            "ORDER BY COALESCE(published_at, fetched_at) DESC"
        )))

    videos, done = [], 0
    tool_counter: Counter = Counter()
    tool_kind: dict[str, str] = {}
    for r in rows:
        bd = (r.get("metadata") or {}).get("breakdown")
        analyzed = bool(bd) and not bd.get("partial", False) and bool(bd.get("tech") or bd.get("topics"))
        tech = (bd or {}).get("tech") or []
        topics = (bd or {}).get("topics") or []
        if analyzed:
            done += 1
        for t in tech:
            name = (t.get("name") or "").strip()
            if name:
                tool_counter[name.lower()] += 1
                tool_kind.setdefault(name.lower(), t.get("kind") or "tool")
                # keep the nicest display casing we've seen
                if name.lower() not in tool_kind or name[:1].isupper():
                    tool_kind[name.lower()] = t.get("kind") or "tool"
        videos.append({
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "org": r.get("org") or "",
            "published_at": (r.get("published_at") or "")[:10],
            "overview": r.get("summary") or (bd or {}).get("overview") or "",
            "importance": r.get("importance") or 0,
            "topics": topics,
            "tech": tech,
            "thumbnail": (r.get("metadata") or {}).get("thumbnail"),
            "pending": not bool(bd),
            "partial": bool(bd) and bd.get("partial", False),
        })

    # Display names: prefer a capitalized variant if any breakdown used one.
    display: dict[str, str] = {}
    for r in rows:
        for t in ((r.get("metadata") or {}).get("breakdown") or {}).get("tech") or []:
            nm = (t.get("name") or "").strip()
            if nm:
                display.setdefault(nm.lower(), nm)
    _tmax = tool_counter.most_common(1)[0][1] if tool_counter else 1
    video_tools = [
        {"label": display.get(k, k), "kind": tool_kind.get(k, "tool"),
         "value": n, "pct": round(100 * n / _tmax, 1)}
        for k, n in tool_counter.most_common(24)
    ]
    return videos, done, video_tools


def render_digest_to_file(context: dict | None = None) -> Path:
    if context is None:
        context = build_digest()
    tmpl = _env.get_template("digest.html.j2")
    html = tmpl.render(**context)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_path = OUT_DIR / f"{date_str}.html"
    out_path.write_text(html, encoding="utf-8")
    return out_path
