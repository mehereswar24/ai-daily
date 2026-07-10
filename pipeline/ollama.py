"""Minimal Ollama HTTP client. Uses /api/generate with format=json for
structured output, since the chat schema varies across model versions.
"""
import json

import requests

from config import OLLAMA_HOST, OLLAMA_MODEL


class OllamaError(Exception):
    pass


def generate_json(
    prompt: str,
    *,
    model: str | None = None,
    schema_hint: str = "",
    temperature: float = 0.0,
    timeout: int = 120,
) -> dict:
    """Call Ollama and parse the response as JSON.

    schema_hint is appended to the prompt — Ollama's format=json forces
    valid JSON but doesn't enforce a schema; the model is told what to emit.
    """
    full = prompt
    if schema_hint:
        full = f"{prompt}\n\nRespond with ONLY valid JSON in this shape:\n{schema_hint}"

    r = requests.post(
        f"{OLLAMA_HOST}/api/generate",
        json={
            "model": model or OLLAMA_MODEL,
            "prompt": full,
            "stream": False,
            "format": "json",
            "options": {"temperature": temperature},
        },
        timeout=timeout,
    )
    if r.status_code != 200:
        raise OllamaError(f"HTTP {r.status_code}: {r.text[:300]}")

    body = r.json()
    text = body.get("response", "").strip()
    if not text:
        raise OllamaError("Empty response")

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise OllamaError(f"Bad JSON: {e}. Got: {text[:300]}") from e


def ping() -> bool:
    try:
        r = requests.get(f"{OLLAMA_HOST}/api/version", timeout=5)
        return r.status_code == 200
    except Exception:
        return False
