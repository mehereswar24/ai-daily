import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "ai_daily.db"

load_dotenv(ROOT / ".env")

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
DIGEST_TO_EMAIL = os.getenv("DIGEST_TO_EMAIL", "")
DIGEST_FROM_EMAIL = os.getenv("DIGEST_FROM_EMAIL", "")
DIGEST_TIMEZONE = os.getenv("DIGEST_TIMEZONE", "Asia/Kolkata")

USER_AGENT = "ai-daily/0.1 (+https://github.com/mehereswar24)"
HTTP_TIMEOUT = 20
