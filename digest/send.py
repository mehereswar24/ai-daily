"""Send the digest. Tries Resend if RESEND_API_KEY is set, otherwise opens
the rendered HTML in the default browser as a local fallback.
"""
import os
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

import requests

from config import (
    RESEND_API_KEY,
    DIGEST_TO_EMAIL,
    DIGEST_FROM_EMAIL,
)


def send_digest(html_path: Path, subject: str | None = None) -> dict:
    subject = subject or f"AI Daily — {datetime.now(timezone.utc).strftime('%a %d %b')}"
    html = html_path.read_text(encoding="utf-8")

    if not RESEND_API_KEY or not DIGEST_TO_EMAIL:
        url = f"file:///{html_path.as_posix()}"
        try:
            webbrowser.open(url)
        except Exception:
            pass
        return {
            "delivered": False,
            "fallback": "browser",
            "url": url,
            "reason": "RESEND_API_KEY or DIGEST_TO_EMAIL not set",
        }

    try:
        r = requests.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "from": DIGEST_FROM_EMAIL or "onboarding@resend.dev",
                "to": [DIGEST_TO_EMAIL],
                "subject": subject,
                "html": html,
            },
            timeout=30,
        )
    except Exception as e:
        return {"delivered": False, "fallback": "browser", "error": str(e)}

    if r.status_code in (200, 201, 202):
        try:
            data = r.json()
        except Exception:
            data = {}
        return {"delivered": True, "via": "resend", "id": data.get("id")}
    return {"delivered": False, "status": r.status_code, "error": r.text[:300]}
