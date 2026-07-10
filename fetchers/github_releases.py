"""Recent GitHub releases for key AI orgs and projects."""
from datetime import datetime, timedelta, timezone

import requests

from config import HTTP_TIMEOUT, USER_AGENT
from .base import Fetcher, Item

REPOS = [
    "vllm-project/vllm",
    "sgl-project/sglang",
    "ggml-org/llama.cpp",
    "ollama/ollama",
    "huggingface/transformers",
    "langchain-ai/langchain",
    "run-llama/llama_index",
    "comfyanonymous/ComfyUI",
    "openai/openai-python",
    "anthropics/anthropic-sdk-python",
    "google-deepmind/gemma",
    "meta-llama/llama-stack",
    "mistralai/mistral-inference",
    "QwenLM/Qwen3",
    "deepseek-ai/DeepSeek-V3",
    "microsoft/onnxruntime-genai",
    "pytorch/pytorch",
    "stanfordnlp/dspy",
]


class GitHubReleasesFetcher(Fetcher):
    source = "github-releases"
    source_kind = "repo"

    def __init__(self, lookback_hours: int = 168):
        self.lookback_hours = lookback_hours

    def fetch(self) -> list[Item]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.lookback_hours)
        items: list[Item] = []
        for repo in REPOS:
            try:
                r = requests.get(
                    f"https://api.github.com/repos/{repo}/releases",
                    params={"per_page": 3},
                    headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
                    timeout=HTTP_TIMEOUT,
                )
                if r.status_code != 200:
                    continue
            except Exception:
                continue
            for rel in r.json():
                pub = rel.get("published_at")
                if not pub:
                    continue
                try:
                    pub_dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                except Exception:
                    continue
                if pub_dt < cutoff:
                    continue
                title = f"{repo} {rel.get('tag_name','')} — {rel.get('name') or ''}".strip(" —")
                items.append(
                    Item(
                        source="github-releases",
                        source_kind="repo",
                        url=rel.get("html_url"),
                        title=title,
                        author=(rel.get("author") or {}).get("login"),
                        org=repo.split("/")[0],
                        published_at=pub_dt.isoformat(),
                        raw_text=(rel.get("body") or "")[:2000],
                        metadata={
                            "repo": repo,
                            "tag": rel.get("tag_name"),
                            "prerelease": rel.get("prerelease"),
                        },
                    )
                )
        return items
