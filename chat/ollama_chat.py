"""Plain-text Ollama generation for the chatbot (the pipeline client only does
JSON). Answers are grounded strictly in the retrieved context blocks."""
import requests

from config import OLLAMA_HOST, OLLAMA_MODEL

SYSTEM = (
    "You are the assistant for 'AI Daily', a local AI/ML news digest. "
    "Answer the user's question using ONLY the provided context items "
    "(models, papers, YouTube video breakdowns, releases, discussions). "
    "Be concise and specific. Cite the items you used by their title. "
    "If the context doesn't contain the answer, say so plainly instead of guessing."
)


def generate_text(prompt: str, *, system: str | None = None,
                  temperature: float = 0.2, timeout: int = 180) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if system:
        payload["system"] = system
    r = requests.post(f"{OLLAMA_HOST}/api/generate", json=payload, timeout=timeout)
    r.raise_for_status()
    return (r.json().get("response") or "").strip()


def answer(question: str, blocks: list[dict]) -> str:
    if not blocks:
        return ("I couldn't find anything in the catalog matching that. "
                "Try naming a specific model, tool, paper, or topic.")
    context = "\n\n".join(f"{i+1}. {b['block']}" for i, b in enumerate(blocks))
    prompt = (
        f"Context items:\n{context}\n\n"
        f"Question: {question}\n\n"
        f"Answer using only the context above:"
    )
    return generate_text(prompt, system=SYSTEM)
