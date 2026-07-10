# ai-daily

A daily AI/ML digest. One job runs each morning, fetches everything that
moved in AI over the last 24-48 hours from ~17 sources, dedupes, classifies,
summarizes, and ships a single brief — as HTML in your browser, or as an
email to your inbox if you wire up Resend.

## What it covers

- **Models** — HuggingFace trending + recent (filtered for junk uploads), classified into 70+ canonical categories (LLM, TTS, T2V, VLM, VLA, MoE, Reasoning, CodeLM, …)
- **Papers** — arxiv (cs.AI/LG/CL/CV/RO + stat.ML), HuggingFace daily papers, Papers With Code
- **Lab blogs** — OpenAI, Google DeepMind, Google blog
- **Newsletters** — Import AI, Interconnects, Last Week in AI, The Batch, AI Snake Oil, Simon Willison, Latent Space
- **Communities** — Reddit (LocalLLaMA, MachineLearning, StableDiffusion, singularity), Hacker News (AI keywords)
- **Releases** — GitHub releases for vllm, llama.cpp, ollama, transformers, langchain, llama_index, ComfyUI, Qwen3, DeepSeek-V3, gemma, mistral, pytorch, dspy, etc.

## How it works

```
fetch (17 sources)
   ↓
SQLite (URL dedup)
   ↓
classify (rules → Ollama fallback)
   ↓
enrich (Ollama: summary + importance 1-10 + entities)
   ↓
cluster (Jaccard near-dup grouping)
   ↓
preferences (boost / ignore from preferences.json)
   ↓
render (Jinja2 HTML)
   ↓
deliver (Resend email, or browser fallback)
```

All LLM work runs locally via Ollama (default: `llama3.2:3b`, ~2GB). Free.

## Quick start

```powershell
cd C:\Users\Mehereswar\Desktop\ai-daily

# one-time setup (already done if you've been following along)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ollama pull llama3.2:3b

# every day
.\.venv\Scripts\python.exe run_daily.py
```

The digest opens in your browser when complete.

## Ask the chatbot

A local RAG chatbot answers questions over the whole catalog (models, papers,
releases, discussions, and the YouTube video breakdowns) using your local Ollama
model. Start the server:

```powershell
.\.venv\Scripts\python.exe -m chat
```

Then open <http://localhost:8765> and click **Ask AI** (bottom-right). Examples:

- *"which models have over 1M context?"*
- *"what tools did the latest ManuAGI video cover?"*
- *"summarize this week's open-weight releases"*

Answers are grounded in retrieved items and cite their sources. The chat dock is
also embedded in every digest, but it only works when the page is served by the
chat server (open `localhost:8765`, not the raw `file://` digest).

## Mobile app (APK) + morning push

The digest is an installable **PWA** with **Web Push**. Wrap it into an Android
**APK** and get a notification every morning after the 7am run. Full steps in
[`scripts/MOBILE_APP.md`](scripts/MOBILE_APP.md). Short version:

```powershell
.\scripts\serve_and_tunnel.ps1   # serves the app on a public https URL (your call to expose it)
```
Open that URL on your phone → Add to Home screen → tap **🔔 Alerts**. Build the
APK from the same URL via <https://www.pwabuilder.com> (Android → Download) or
`@bubblewrap/cli`.

## YouTube video coverage (@ManuAGI)

The pipeline tracks the **@ManuAGI** channel and, for every video, extracts an
exhaustive breakdown — **every topic and every technology/tool/model mentioned** —
from the full transcript via Ollama. Browse it in the **Videos** tab.

The whole back-catalog is discovered on the first run (via `yt-dlp`); the deep
breakdowns are filled **incrementally (~10 videos/run)** so no single run blocks
for hours. New uploads are picked up daily via RSS. Tune the per-run cap with the
`video_limit` argument to `run_daily.main()`. Add more channels in
`fetchers/youtube.py` → `CHANNELS`.

## Run on a schedule

Register a Windows scheduled task (daily at 7am):

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\install_scheduler.ps1
```

To test the scheduled run without waiting until 7am:

```powershell
Start-ScheduledTask -TaskName AI-Daily
```

## Email delivery (optional)

Get a free Resend API key from <https://resend.com>, then in `.env`:

```
RESEND_API_KEY=re_...
DIGEST_TO_EMAIL=you@example.com
DIGEST_FROM_EMAIL=ai-daily@yourdomain.com   # or 'onboarding@resend.dev' for testing
```

If unset, the digest opens in your browser instead of being emailed.

## Personalize

Edit `preferences.json`:

```json
{
  "boost_categories": {"VLA": 2, "Reasoning": 1},
  "ignore_categories": [],
  "boost_orgs": {"Anthropic": 2, "OpenAI": 1},
  "ignore_orgs": [],
  "ignore_keywords": ["uncensored", "waifu", "nsfw"]
}
```

Boosts add to importance score. Ignores drop the item entirely.

## Browse the archive

After a few runs, open:
`C:\Users\Mehereswar\Desktop\ai-daily\data\digests\index.html`

## Tuning notes

- Default fetch lookback is 336h (14 days). On first run, this gives you a healthy backlog; on subsequent runs, URL dedup means only genuinely new items get processed.
- Enrichment is capped at 80 items per run by default (the slow step — ~3 min on CPU with llama3.2:3b). Pending items get processed on the next run.
- Quality filter on HuggingFace drops models from unknown orgs with no downloads, no likes, and no meaningful tags. Known orgs (OpenAI, Meta, Anthropic, Google, Mistral, Qwen, DeepSeek, Nvidia, etc.) always pass through.

## File layout

```
ai-daily/
├── run_daily.py             # entry point
├── config.py
├── db.py                    # SQLite schema + helpers
├── preferences.json         # your boost/ignore rules
├── fetchers/                # one file per source
├── pipeline/
│   ├── taxonomy.py          # 70+ canonical model categories
│   ├── classify.py          # tier-1 rules + tier-2 Ollama
│   ├── enrich.py            # summary + importance + entities
│   ├── dedup.py             # Jaccard near-duplicate clusters
│   ├── preferences.py       # apply boost/ignore
│   └── ollama.py            # Ollama HTTP client
├── digest/
│   ├── render.py            # build sections + Jinja2 render
│   ├── send.py              # Resend / browser delivery
│   ├── archive.py           # index.html for past digests
│   └── templates/digest.html.j2
├── scripts/
│   └── install_scheduler.ps1
└── data/
    ├── ai_daily.db          # all items, classifications, summaries
    └── digests/             # one HTML per day + index.html
```
