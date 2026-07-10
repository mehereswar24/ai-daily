"""Apply user preferences (boost / ignore) to enriched items in DB."""
import json
from pathlib import Path

from config import ROOT


PREFS_PATH = ROOT / "preferences.json"


def load_prefs() -> dict:
    if not PREFS_PATH.exists():
        return {}
    try:
        return json.loads(PREFS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def apply_preferences() -> dict:
    """Walk recent items, apply boost/ignore by adjusting importance."""
    from db import conn
    prefs = load_prefs()
    boost_cat = prefs.get("boost_categories") or {}
    ignore_cat = set(prefs.get("ignore_categories") or [])
    boost_org = prefs.get("boost_orgs") or {}
    ignore_org = set(prefs.get("ignore_orgs") or [])
    ignore_kw = [k.lower() for k in (prefs.get("ignore_keywords") or [])]

    stats = {"boosted": 0, "ignored": 0}
    with conn() as c:
        rows = list(c.execute("SELECT id, title, category, org, importance FROM items"))
        for r in rows:
            imp = r["importance"] or 0
            new_imp = imp
            kill = False

            if r["category"] in ignore_cat:
                kill = True
            elif r["org"] in ignore_org:
                kill = True
            else:
                title_l = (r["title"] or "").lower()
                if any(k in title_l for k in ignore_kw):
                    kill = True
                else:
                    if r["category"] in boost_cat:
                        new_imp += boost_cat[r["category"]]
                    if r["org"] in boost_org:
                        new_imp += boost_org[r["org"]]

            if kill:
                c.execute("UPDATE items SET importance=0 WHERE id=?", (r["id"],))
                stats["ignored"] += 1
            elif new_imp != imp:
                c.execute(
                    "UPDATE items SET importance=? WHERE id=?",
                    (max(1, min(10, new_imp)), r["id"]),
                )
                stats["boosted"] += 1
    return stats
