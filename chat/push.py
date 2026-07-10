"""Web Push (VAPID) — subscription storage + send.

VAPID keys live in data/vapid.json (generated once). Browser/APK push
subscriptions are stored in data/push_subs.json. `send_all()` is called by
run_daily each morning to deliver the briefing notification.
"""
import json
import os
from pathlib import Path

from config import ROOT

VAPID_PATH = ROOT / "data" / "vapid.json"
PEM_PATH = ROOT / "data" / "vapid_private.pem"
SUBS_PATH = ROOT / "data" / "push_subs.json"
CONTACT = os.getenv("PUSH_CONTACT", "mailto:ertigosakethl@gmail.com")


def _vapid() -> dict:
    return json.loads(VAPID_PATH.read_text(encoding="utf-8")) if VAPID_PATH.exists() else {}


def vapid_public() -> str:
    return _vapid().get("public_key", "")


def _private_pem_path() -> str:
    """pywebpush wants a PEM file path; materialize it from vapid.json once."""
    if not PEM_PATH.exists():
        pem = _vapid().get("private_pem")
        if not pem:
            return ""
        PEM_PATH.write_text(pem, encoding="utf-8")
    return str(PEM_PATH)


def load_subs() -> list[dict]:
    if SUBS_PATH.exists():
        try:
            return json.loads(SUBS_PATH.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def _save(subs: list[dict]) -> None:
    SUBS_PATH.write_text(json.dumps(subs, indent=2), encoding="utf-8")


def add_sub(sub: dict) -> int:
    subs = load_subs()
    ep = sub.get("endpoint")
    if ep and not any(s.get("endpoint") == ep for s in subs):
        subs.append(sub)
        _save(subs)
    return len(subs)


def send_all(title: str, body: str, url: str = "/", tag: str = "ai-daily") -> dict:
    """Push to every stored subscription. Prunes expired ones (404/410)."""
    try:
        from pywebpush import webpush, WebPushException
    except Exception as e:
        return {"sent": 0, "error": f"pywebpush missing: {e}"}

    subs = load_subs()
    pem = _private_pem_path()
    if not pem or not subs:
        return {"sent": 0, "total": len(subs), "reason": "no keys or no subscribers"}

    payload = json.dumps({"title": title, "body": body, "url": url, "tag": tag})
    ok, dead = 0, []
    for s in subs:
        try:
            webpush(subscription_info=s, data=payload,
                    vapid_private_key=pem, vapid_claims={"sub": CONTACT})
            ok += 1
        except WebPushException as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code in (404, 410):
                dead.append(s.get("endpoint"))
    if dead:
        _save([s for s in load_subs() if s.get("endpoint") not in dead])
    return {"sent": ok, "removed": len(dead), "total": len(subs)}
