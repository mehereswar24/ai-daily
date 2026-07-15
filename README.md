# 🤖 AI-Daily: Your Personal AI/ML Digest

Welcome to **AI-Daily**! This project acts as your personal, highly-intelligent automated AI researcher. It runs once a day, fetches everything that moved in the AI landscape over the past 24-48 hours, deduplicates, classifies, summarizes, and ships a beautifully curated single brief directly to your browser or inbox. 🚀

---

## ✨ Features

- **🌐 Comprehensive Sourcing**: Scrapes ~17 diverse sources:
  - **Models**: HuggingFace trending & recent (filtered for quality).
  - **Papers**: Arxiv (cs.AI/LG/CL/CV/RO + stat.ML), HF Daily Papers, Papers With Code.
  - **Lab Blogs**: OpenAI, Google DeepMind, Google Blog.
  - **Newsletters**: Import AI, Interconnects, Last Week in AI, Latent Space, etc.
  - **Communities**: Reddit (LocalLLaMA, MachineLearning, etc.), Hacker News.
  - **Releases**: GitHub releases (vllm, llama.cpp, ollama, transformers, ComfyUI, etc.).
- **🧠 100% Local AI Pipeline**: Uses Ollama (default: `llama3.2:3b`) for cost-free, entirely private categorization, summarization, and named entity extraction.
- **🎯 Smart Classification & Deduplication**: Categorizes models into 70+ categories (LLM, TTS, T2V, VLM, MoE, etc.) and uses Jaccard similarity clustering to group near-duplicate stories.
- **💬 Local RAG Chatbot**: Features a local Flask-based web server where you can "Ask AI" questions over the collected catalog with sourced answers.
- **📱 PWA & Mobile Push Notifications**: Install the digest as a Progressive Web App (PWA) and get morning Web Push alerts directly on your Android or iOS device.
- **🎛️ Personalization**: Easily boost or ignore topics, categories, and organizations using `preferences.json`.
- **🎥 YouTube Video Coverage**: In-depth transcript breakdown and tech extraction of AI channels (e.g., @ManuAGI).

---

## 🛠️ Tech Stack

- **Language**: Python 3
- **Database**: SQLite
- **Local LLM**: Ollama (`llama3.2:3b`)
- **Web & Templating**: Flask, Jinja2
- **Scraping & Data**: BeautifulSoup4, lxml, feedparser
- **Video Extraction**: yt-dlp, youtube-transcript-api
- **Delivery**: Resend API (Email), pywebpush (PWA Push Notifications)

---

## 🚀 Quickstart

Get up and running in a few simple steps! 

```powershell
# 1. Clone the repository and enter the directory
gh repo clone mehereswar24/ai-daily
cd ai-daily

# 2. Set up a Python Virtual Environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Pull the default Ollama model (requires Ollama to be installed locally)
ollama pull llama3.2:3b

# 5. Run the daily digest pipeline!
.\.venv\Scripts\python.exe run_daily.py
```
*The generated digest will open automatically in your browser upon completion.*

---

## 💬 Ask the Chatbot

A built-in local RAG chatbot allows you to query your entire curated archive (models, papers, releases, and videos).

Start the chat server:
```powershell
.\.venv\Scripts\python.exe -m chat
```
Open [http://localhost:8765](http://localhost:8765) in your browser and click **Ask AI** (bottom-right). You can ask questions like:
- *"Which models have over 1M context?"*
- *"Summarize this week's open-weight releases."*

---

## 📅 Run on a Schedule

Want this to run automatically every morning at 7 AM? Install the Windows scheduled task:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\install_scheduler.ps1
```
*(To test immediately: `Start-ScheduledTask -TaskName AI-Daily`)*

---

## 📧 Email Delivery (Optional)

Want your digest emailed to you? 
1. Get a free API key from [Resend](https://resend.com).
2. Add the following to a `.env` file in the root directory:

```env
RESEND_API_KEY=re_...
DIGEST_TO_EMAIL=you@example.com
DIGEST_FROM_EMAIL=ai-daily@yourdomain.com
```

---

## 🎛️ Personalize Your Feed

Edit `preferences.json` to fine-tune your digest. Boost what you love, ignore what you don't.

```json
{
  "boost_categories": {"VLA": 2, "Reasoning": 1},
  "ignore_categories": [],
  "boost_orgs": {"Anthropic": 2, "OpenAI": 1},
  "ignore_orgs": [],
  "ignore_keywords": ["uncensored", "waifu", "nsfw"]
}
```

---

## 📱 Mobile App & Notifications

Turn your digest into an Android **APK** with Web Push notifications! Check out the detailed guide in [`scripts/MOBILE_APP.md`](scripts/MOBILE_APP.md).

```powershell
.\scripts\serve_and_tunnel.ps1
```
Open the provided secure tunnel URL on your phone to add the app to your home screen!

---

**Built with ❤️ and Local AI.**
