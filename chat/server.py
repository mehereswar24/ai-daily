"""Flask app: serves the digests (so the chat dock is same-origin) and exposes
POST /chat for grounded Q&A over the whole catalog."""
import json
import re
import sys
from pathlib import Path

from flask import Flask, jsonify, request, redirect, send_from_directory

from config import ROOT

DIGESTS = ROOT / "data" / "digests"
PWA = ROOT / "data" / "pwa"

app = Flask(__name__, static_folder=None)


@app.after_request
def _cors(resp):
    # Allow the digest opened as a file:// (origin "null") to call /chat.
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
    return resp


def _latest_digest() -> str | None:
    if not DIGESTS.exists():
        return None
    files = sorted((p.name for p in DIGESTS.glob("*.html") if p.name != "index.html"),
                   reverse=True)
    return files[0] if files else None


@app.get("/")
def home():
    latest = _latest_digest()
    if not latest:
        return ("No digest yet. Run <code>python run_daily.py</code> first.", 404)
    return redirect(f"/{latest}")


@app.get("/manifest.webmanifest")
def manifest():
    return send_from_directory(PWA, "manifest.webmanifest", mimetype="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    resp = send_from_directory(PWA, "sw.js", mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"      # allow root scope
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/icons/<path:fname>")
def icons(fname: str):
    return send_from_directory(PWA, fname)


@app.get("/push/key")
def push_key():
    from .push import vapid_public
    return jsonify({"publicKey": vapid_public()})


@app.route("/push/subscribe", methods=["POST", "OPTIONS"])
def push_subscribe():
    if request.method == "OPTIONS":
        return ("", 204)
    from .push import add_sub
    sub = request.get_json(silent=True) or {}
    if not sub.get("endpoint"):
        return jsonify({"error": "invalid subscription"}), 400
    return jsonify({"ok": True, "subscribers": add_sub(sub)})


@app.route("/push/test", methods=["POST", "OPTIONS"])
def push_test():
    if request.method == "OPTIONS":
        return ("", 204)
    from .push import send_all
    return jsonify(send_all("AI Daily", "Test notification — you're all set ✅", "/"))


@app.get("/<path:fname>")
def digest_file(fname: str):
    # only serve html files out of the digests dir
    if not fname.endswith(".html"):
        return ("Not found", 404)
    return send_from_directory(DIGESTS, fname)


@app.route("/chat", methods=["POST", "OPTIONS"])
def chat():
    if request.method == "OPTIONS":   # CORS preflight
        return ("", 204)
    from .retrieve import retrieve
    from .ollama_chat import answer

    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "empty question"}), 400
    try:
        blocks = retrieve(question, k=12)
        reply = answer(question, blocks)
    except Exception as e:
        return jsonify({"error": f"{type(e).__name__}: {e}"}), 500
    sources = [{"title": b["title"], "url": b["url"], "kind": b["kind"]}
               for b in blocks[:6]]
    return jsonify({"answer": reply, "sources": sources})


@app.route("/search", methods=["GET", "OPTIONS"])
def search():
    """Full-catalog text search over ALL items (incl. the 500k+ models that
    aren't rendered into the page). Returns top matches by downloads."""
    if request.method == "OPTIONS":
        return ("", 204)
    from db import conn

    q = (request.args.get("q") or "").strip().lower()
    toks = re.findall(r"[a-z0-9][\w.+-]{1,}", q)[:6]
    if not toks:
        return jsonify({"results": []})

    fields = ("title", "org", "category", "summary", "entities_json")
    clause = "(" + " OR ".join(f"LOWER(IFNULL({f},'')) LIKE ?" for f in fields) + ")"
    where, params = [], []
    for t in toks:
        where.append(clause)
        params.extend([f"%{t}%"] * len(fields))   # AND across terms → narrows
    sql = ("SELECT title, url, source_kind, org, category, metadata_json FROM items "
           "WHERE " + " AND ".join(where) +
           " ORDER BY CAST(json_extract(metadata_json,'$.downloads') AS INTEGER) DESC "
           "LIMIT 60")
    with conn() as c:
        rows = c.execute(sql, params).fetchall()

    out = []
    for r in rows:
        try:
            md = json.loads(r["metadata_json"] or "{}")
        except Exception:
            md = {}
        out.append({"title": r["title"], "url": r["url"], "kind": r["source_kind"],
                    "org": r["org"] or "", "category": r["category"] or "",
                    "downloads": md.get("downloads") or 0})
    return jsonify({"results": out, "count": len(out)})


def run(host: str = "127.0.0.1", port: int = 8765):
    latest = _latest_digest()
    print("=" * 56)
    print("  AI Daily — chat server")
    print(f"  open:  http://localhost:{port}/")
    if latest:
        print(f"  digest: {latest}")
    print("  (Ollama must be running for answers)")
    print("=" * 56)
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    run(port=p)
