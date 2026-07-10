"""Exhaustive per-video topic & tech extraction for YouTube items.

The regular `enrich` step truncates body text to 1500 chars — fine for a paper
abstract, useless for a 12-minute transcript. This module instead pulls the full
transcript, chunks it, and asks the local LLM to extract *every* topic and *every*
technology/tool/model/company mentioned, then merges the chunks into one
structured breakdown stored on the item's metadata.

Designed for incremental backfill: `extract_video_topics_pending(limit=N)`
processes N not-yet-analyzed videos per run and is idempotent.
"""
import json
import re

from .ollama import OllamaError, generate_json


# ── transcript retrieval ───────────────────────────────────────────────
class TranscriptBlocked(Exception):
    """Transient failure (YouTube throttled / IP-blocked the request).

    Distinct from "this video genuinely has no captions" so the caller can
    leave the video pending and retry later instead of permanently branding
    it caption-less.
    """


_PERMANENT_EXC = ("TranscriptsDisabled", "NoTranscriptFound", "NoTranscriptAvailable",
                  "VideoUnavailable", "VideoUnplayable", "NotTranslatable",
                  "TranslationLanguageNotAvailable")
_TRANSIENT_EXC = ("IpBlocked", "RequestBlocked", "TooManyRequests", "YouTubeRequestFailed",
                  "ConnectionError", "Timeout", "ReadTimeout", "ChunkedEncodingError")


def _exc_is_transient(e: Exception) -> bool:
    name = type(e).__name__
    if any(p in name for p in _PERMANENT_EXC):
        return False
    if any(t in name for t in _TRANSIENT_EXC):
        return True
    # Unknown error — assume transient. A wrong "no captions" verdict is sticky
    # and worse than simply retrying later.
    return True


def fetch_transcript(video_id: str) -> str | None:
    """Full transcript text, or None if the video genuinely has no captions.

    Raises TranscriptBlocked on transient failures (rate limiting / IP blocks).
    Handles both the <1.0 classmethod and >=1.0 instance youtube-transcript-api,
    then falls back to yt-dlp auto-captions.
    """
    try:
        text = _via_transcript_api(video_id)
    except TranscriptBlocked:
        text = _via_ytdlp_subs(video_id)   # different path, sometimes still works
        if text:
            return text
        raise
    if text:
        return text
    return _via_ytdlp_subs(video_id)


def _via_transcript_api(video_id: str) -> str | None:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except Exception:
        return None
    langs = ["en", "en-US", "en-GB"]
    try:
        if hasattr(YouTubeTranscriptApi, "get_transcript"):   # < 1.0 classmethod API
            raw = YouTubeTranscriptApi.get_transcript(video_id, languages=langs)
            segs = [s.get("text", "") for s in raw]
        else:                                                  # >= 1.0 instance API
            fetched = YouTubeTranscriptApi().fetch(video_id, languages=langs)
            segs = [getattr(s, "text", "") for s in fetched]
    except Exception as e:
        if _exc_is_transient(e):
            raise TranscriptBlocked(str(e)) from e
        return None
    return _clean(" ".join(s for s in segs if s)) or None


def _via_ytdlp_subs(video_id: str) -> str | None:
    """Best-effort fallback: grab an auto-caption track URL via yt-dlp."""
    try:
        import requests
        from yt_dlp import YoutubeDL
        opts = {"quiet": True, "no_warnings": True, "skip_download": True,
                "writeautomaticsub": True, "subtimeslang": ["en"]}
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={video_id}", download=False)
        tracks = (info.get("automatic_captions") or {})
        tracks = tracks.get("en") or tracks.get("en-US") or []
        url = next((t["url"] for t in tracks if t.get("ext") == "json3"),
                   tracks[0]["url"] if tracks else None)
        if not url:
            return None
        data = requests.get(url, timeout=20).json()
        words = []
        for ev in data.get("events", []):
            for seg in ev.get("segs", []) or []:
                if seg.get("utf8"):
                    words.append(seg["utf8"])
        return _clean("".join(words)) or None
    except Exception:
        return None


def _clean(s: str) -> str:
    s = re.sub(r"\[(music|applause|laughter|inaudible)\]", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", s or "").strip()


# ── chunked LLM extraction ─────────────────────────────────────────────
def _chunk(text: str, size: int = 3000, overlap: int = 200, max_chunks: int = 12) -> list[str]:
    if not text:
        return []
    chunks, i = [], 0
    while i < len(text) and len(chunks) < max_chunks:
        chunks.append(text[i:i + size])
        i += size - overlap
    return chunks


_KINDS = "model, tool, framework, library, company, product, paper, dataset, benchmark, concept"


def extract_breakdown(title: str, transcript: str) -> dict:
    """Return {overview, importance, topics[], tech[{name,kind,note}], entities[]}.

    Raises OllamaError if the LLM is unreachable (so the caller can leave the
    video pending and retry next run rather than storing an empty breakdown).
    """
    topics: dict[str, str] = {}            # lower -> display
    tech: dict[str, dict] = {}             # lower(name) -> {name,kind,note}

    chunks = _chunk(transcript)
    for ck in chunks:
        prompt = (
            f"You are extracting structured notes from one chunk of a YouTube "
            f"video transcript about AI/tech.\nVideo title: {title}\n\n"
            f"Transcript chunk:\n{ck}\n\n"
            f"Extract EVERYTHING relevant in this chunk:\n"
            f"- topics: short subject phrases discussed (e.g. 'AI agents', 'RAG', 'MCP').\n"
            f"- tech: every concrete technology named — each with a kind ({_KINDS}) "
            f"and a <=12-word note on what it is or does. Include tools, models, "
            f"libraries, companies, products, papers. Do not invent names not present.\n"
        )
        schema = ('{"topics": ["<phrase>", ...], '
                  '"tech": [{"name": "<name>", "kind": "<one of: ' + _KINDS + '>", '
                  '"note": "<short note>"}, ...]}')
        out = generate_json(prompt, schema_hint=schema, temperature=0.1, timeout=180)
        for t in out.get("topics") or []:
            t = str(t).strip()
            if 2 <= len(t) <= 60:
                topics.setdefault(t.lower(), t)
        for d in out.get("tech") or []:
            if not isinstance(d, dict):
                continue
            name = str(d.get("name") or "").strip()
            if not name or len(name) > 60:
                continue
            key = name.lower()
            if key not in tech:
                tech[key] = {
                    "name": name,
                    "kind": (str(d.get("kind") or "tool").strip().lower() or "tool"),
                    "note": str(d.get("note") or "").strip()[:140],
                }

    topic_list = list(topics.values())
    tech_list = sorted(tech.values(), key=lambda d: d["name"].lower())

    # One pass for a human overview + importance, grounded in what we found.
    overview, importance = _overview(title, topic_list, tech_list, transcript)

    # entities feed the existing entity-cloud insight + global search
    entities = [d["name"] for d in tech_list][:8]

    return {
        "overview": overview,
        "importance": importance,
        "topics": topic_list,
        "tech": tech_list,
        "entities": entities,
        "transcript_chars": len(transcript),
        "partial": False,
    }


def _overview(title: str, topics: list[str], tech: list[dict], transcript: str) -> tuple[str, int]:
    names = ", ".join(d["name"] for d in tech[:25])
    prompt = (
        f"Video title: {title}\n"
        f"Topics covered: {', '.join(topics[:25])}\n"
        f"Tools/tech mentioned: {names}\n\n"
        f"Write:\n"
        f"1. overview: 1-2 sentences on what this video covers. No fluff.\n"
        f"2. importance: integer 1..10 (10 = major launch / must-watch, "
        f"5 = useful roundup, 2 = minor).\n"
    )
    schema = '{"overview": "<1-2 sentences>", "importance": <int 1-10>}'
    try:
        out = generate_json(prompt, schema_hint=schema, temperature=0.1, timeout=120)
    except OllamaError:
        return (f"Covers {', '.join(topics[:6])}." if topics else title), 4
    ov = (out.get("overview") or "").strip()
    try:
        imp = max(1, min(10, int(out.get("importance"))))
    except (TypeError, ValueError):
        imp = 4
    return ov, imp


# ── incremental backfill driver ────────────────────────────────────────
_MAX_RETRIES = 3   # how many times to retry a video that came back caption-less


def _pending_videos(limit: int) -> list[dict]:
    from db import conn
    with conn() as c:
        rows = list(c.execute(
            "SELECT * FROM items WHERE source_kind='video' "
            "ORDER BY COALESCE(published_at, fetched_at) DESC"
        ))
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["metadata"] = json.loads(d.get("metadata_json") or "{}")
        except Exception:
            d["metadata"] = {}
        bd = d["metadata"].get("breakdown")
        attempts = d["metadata"].get("breakdown_attempts", 0)
        # Pending if never analyzed, OR a prior "no captions" verdict we haven't
        # retried too many times (those were usually transient rate-limit blocks).
        if bd is None or (bd.get("partial") and attempts < _MAX_RETRIES):
            out.append(d)
        if len(out) >= limit:
            break
    return out


def extract_video_topics_pending(limit: int = 10, verbose: bool = True,
                                  throttle: float = 0.5) -> dict:
    """Analyze up to `limit` videos. Serial + throttled on purpose: parallel
    transcript fetches get the IP rate-limited (which is what previously marked
    videos 'no captions'). Idempotent; transient blocks leave a video pending."""
    import time
    from db import conn

    pending = _pending_videos(limit)
    stats = {"pending": len(pending), "with_transcript": 0, "no_transcript": 0,
             "ok": 0, "err": 0, "blocked": 0}
    consecutive_blocks = 0

    for i, d in enumerate(pending, 1):
        meta = d.get("metadata") or {}
        vid = meta.get("video_id") or _vid_from_url(d.get("url", ""))
        title = d.get("title", "")
        if not vid:
            stats["err"] += 1
            continue

        try:
            transcript = fetch_transcript(vid)
            consecutive_blocks = 0
        except TranscriptBlocked as e:
            stats["blocked"] += 1
            consecutive_blocks += 1
            if verbose:
                print(f"  [video] {i}/{len(pending)} blocked — leaving pending: "
                      f"{str(e)[:80]}")
            # Circuit breaker: if YouTube is rate-limiting our IP, stop hammering
            # (continuing only deepens the ban). These videos stay pending.
            if consecutive_blocks >= 5:
                stats["aborted"] = "ip_blocked"
                if verbose:
                    print("  [video] aborting run — IP appears rate-limited; "
                          "retry later (these videos remain pending).")
                break
            time.sleep(throttle * 4)
            continue

        if transcript:
            try:
                bd = extract_breakdown(title, transcript)
            except OllamaError as e:
                stats["err"] += 1
                if verbose:
                    print(f"  [video] {i}/{len(pending)} LLM error, will retry: {e}")
                continue
            stats["with_transcript"] += 1
        else:
            desc = (d.get("raw_text") or "").strip()
            bd = {"overview": desc[:240] or f"Video: {title}", "importance": 3,
                  "topics": [], "tech": [], "entities": [], "transcript_chars": 0,
                  "partial": True}
            stats["no_transcript"] += 1

        meta["breakdown"] = {k: v for k, v in bd.items() if k != "importance"}
        meta["has_transcript"] = bool(transcript)
        if bd.get("partial"):
            meta["breakdown_attempts"] = meta.get("breakdown_attempts", 0) + 1
        with conn() as c:
            c.execute(
                "UPDATE items SET summary=?, importance=?, category='Video', "
                "entities_json=?, metadata_json=? WHERE id=?",
                (bd["overview"], bd["importance"], json.dumps(bd["entities"]),
                 json.dumps(meta), d["id"]),
            )
        stats["ok"] += 1
        if verbose and (i == 1 or i % 5 == 0 or i == len(pending)):
            print(f"  [video] {i}/{len(pending)}  '{title[:42]}'  "
                  f"topics={len(bd['topics'])} tech={len(bd['tech'])}")
        time.sleep(throttle)

    return stats


def _vid_from_url(u: str) -> str | None:
    m = re.search(r"[?&]v=([\w-]{11})", u or "")
    return m.group(1) if m else None
