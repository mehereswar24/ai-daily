"""Two-tier model classifier.

Tier 1 (free, fast) — rule-based mapping from HuggingFace `pipeline_tag` and
tag/name heuristics to canonical categories. Catches ~70% of cases.

Tier 2 (LLM) — for ambiguous cases (most commonly `pipeline_tag='text-generation'`,
which could be LLM, CodeLM, Reasoning, MoE, MathLLM, etc.), ask the model
to pick from a short relevant subset of the taxonomy.
"""
import json

from .ollama import OllamaError, generate_json
from .taxonomy import CATEGORIES, is_valid, modality_of


# ── Tier 1 rules ────────────────────────────────────────────────────────────

# Direct HF pipeline_tag → category (unambiguous)
PIPELINE_TAG_MAP: dict[str, str] = {
    "text-to-speech":                 "TTS",
    "automatic-speech-recognition":   "STT",
    "audio-to-audio":                 "STS",
    "voice-activity-detection":       "VAD",
    "text-to-image":                  "T2I",
    "image-to-image":                 "I2I",
    "image-to-text":                  "Captioning",
    "text-to-video":                  "T2V",
    "image-to-video":                 "I2V",
    "video-to-video":                 "V2V",
    "object-detection":               "ObjectDetect",
    "image-segmentation":             "Segmentation",
    "depth-estimation":               "DepthEstimation",
    "image-text-to-text":             "VLM",
    "visual-question-answering":      "VLM",
    "video-text-to-text":             "VideoVLM",
    "video-classification":           "ActionRecog",
    "sentence-similarity":            "Embedding",
    "feature-extraction":             "Embedding",
    "translation":                    "Translation",
    "summarization":                  "Summarization",
    "fill-mask":                      "BaseLM",
    "tabular-classification":         "Tabular",
    "tabular-regression":             "Tabular",
    "time-series-forecasting":        "TimeSeries",
    "graph-ml":                       "GNN",
    "robotics":                       "VLA",
    "text-to-3d":                     "T23D",
    "image-to-3d":                    "I23D",
    "mask-generation":                "Segmentation",
    "keypoint-detection":             "PoseEstimation",
    "image-classification":           "ImageEmbedding",
    "zero-shot-image-classification": "ImageEmbedding",
}

# Substring/keyword hints applied to model id + tags + title
KEYWORD_RULES: list[tuple[tuple[str, ...], str]] = [
    (("vla", "openvla", "rt-2", "rt-1", "rt2"),                        "VLA"),
    (("reasoning", "-r1", "-r2", "-reason", "deepthink", "o1", "o3"),  "Reasoning"),
    (("code", "coder", "starcoder", "codestral", "codellama"),          "CodeLM"),
    (("math", "numina", "alphaproof", "metamath"),                      "MathLLM"),
    (("medic", "med-palm", "meditron", "biomistral", "clinical"),       "MedicalLLM"),
    (("legal", "harvey", "law"),                                        "LegalLLM"),
    (("finance", "finbert", "bloombergpt"),                             "FinanceLLM"),
    (("protein", "esm", "alphafold", "rosetta", "boltz"),               "Protein"),
    (("molecul", "rfdiffusion"),                                        "Molecule"),
    (("weather", "graphcast", "pangu-weather", "gencast", "aurora"),    "Weather"),
    (("moe", "mixtral", "-a3b", "-a1b", "experts"),                     "MoE"),
    (("guard", "shield", "moderat", "toxic"),                           "Guard"),
    (("reranker", "rerank"),                                            "Reranker"),
    (("ocr",),                                                          "OCR"),
    (("lipsync", "lip-sync", "sadtalker", "liveportrait"),              "LipSync"),
    (("upscal", "esrgan", "supir"),                                     "Upscale"),
    (("inpaint", "outpaint"),                                           "Inpainting"),
    (("controlnet",),                                                   "ControlNet"),
    (("music", "musicgen", "suno"),                                     "MusicGen"),
    (("voice-clon", "voice clone", "xtts", "tortoise", "openvoice"),    "VoiceClone"),
    (("diariz",),                                                       "Diarization"),
    (("speaker",),                                                      "SpeakerID"),
    (("agent", "tool-use", "function-call"),                            "AgentLLM"),
    (("computer-use", "showui", "os-atlas", "ui-tars"),                 "ComputerUse"),
    (("worldmodel", "world-model", "v-jepa"),                           "WorldModel"),
    (("gaussian-splatting", "3dgs", "nerf", "instant-ngp"),             "NeRF"),
    (("mesh", "instantmesh", "trellis", "hunyuan3d"),                   "Mesh"),
    (("avatar",),                                                       "Avatar3D"),
    (("any-to-any", "omni", "anygpt"),                                  "AnyToAny"),
    (("reward",),                                                       "RewardModel"),
    (("judge", "prometheus"),                                           "Judge"),
]


def _has_kw(haystack: str, keywords: tuple[str, ...]) -> bool:
    return any(k in haystack for k in keywords)


def classify_rule_based(item_row: dict) -> tuple[str | None, str]:
    """Return (category, reason) or (None, reason). reason explains tier-1 result."""
    metadata = item_row.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except Exception:
            metadata = {}

    pt = (metadata.get("pipeline_tag") or "").lower().strip()
    tags = [t.lower() for t in (metadata.get("tags") or [])]
    title = (item_row.get("title") or "").lower()
    haystack = " ".join([title, *tags])

    # Keyword rules first (override generic pipeline_tag)
    for kw, cat in KEYWORD_RULES:
        if _has_kw(haystack, kw):
            return cat, f"keyword:{cat}"

    # Direct pipeline_tag map
    if pt in PIPELINE_TAG_MAP:
        return PIPELINE_TAG_MAP[pt], f"pipeline_tag:{pt}"

    # text-generation needs LLM to disambiguate (LLM vs CodeLM vs Reasoning vs MathLLM ...)
    if pt in ("text-generation", "text2text-generation", "conversational"):
        return None, f"ambiguous:{pt}"

    return None, f"unmapped:{pt or 'none'}"


# ── Topical tagging for non-model items (papers, blogs, news, posts, repos) ──
# Models use the modality taxonomy above. Everything else gets a broad topic so
# every item in the digest carries a category.

TOPIC_RULES: list[tuple[tuple[str, ...], str]] = [
    (("agent", "agentic", "tool use", "tool-use", "function call", "function-call",
      "mcp", "computer use", "computer-use", "autogpt", "langgraph"),     "Agents"),
    (("reasoning", "chain-of-thought", "chain of thought", "o1", "o3",
      "deepthink", "test-time", "inference-time", "reason"),               "Reasoning"),
    (("robot", "embodied", "manipulation", "vla", "humanoid", "teleop"),   "Robotics"),
    (("reinforcement", "rlhf", "rlaif", "ppo", "dpo", "grpo", "reward model",
      "policy gradient"),                                                  "RL & Alignment"),
    (("safety", "alignment", "jailbreak", "guardrail", "red team", "red-team",
      "governance", "misuse", "interpretab", "deception"),                "Safety"),
    (("text-to-speech", "speech", "audio", "tts", "stt", "voice", "whisper",
      "music", "asr", "sts"),                                             "Audio & Speech"),
    (("image", "vision", "diffusion", "segmentation", "detection", "video",
      "vlm", "multimodal", "render", "3d", "nerf"),                       "Vision & Multimodal"),
    (("code", "coding", "coder", "swe-bench", "copilot", "codex",
      "programming"),                                                     "Code"),
    (("gpu", "cuda", "tpu", "kernel", "inference", "vllm", "quantiz",
      "serving", "throughput", "latency", "fp8", "training infra",
      "cluster", "datacenter"),                                          "Infra & Hardware"),
    (("benchmark", "leaderboard", "eval", "evaluation", "sota", "mmlu",
      "gpqa", "arena", "humaneval"),                                      "Benchmarks"),
    (("dataset", "corpus", "pretraining data", "data curation"),          "Datasets"),
    (("funding", "raise", "raised", "series a", "series b", "acquisition",
      "acqui", "ipo", "valuation", "lawsuit", "regulation", "eu ai act",
      "antitrust", "billion"),                                           "Business & Policy"),
    (("scaling", "pretrain", "architecture", "transformer", "attention",
      "mixture of experts", "long context", "context window"),           "Research"),
    (("llm", "language model", "gpt", "llama", "gemini", "claude", "mistral",
      "qwen", "deepseek", "gemma", "phi-"),                              "LLMs"),
]

# When no keyword matches, fall back to a label based on the item kind.
KIND_TOPIC = {
    "paper": "Research",
    "blog":  "Lab updates",
    "news":  "Industry",
    "post":  "Community",
    "repo":  "Releases",
}


def topic_of(title: str, text: str = "", kind: str = "") -> str:
    """Best-effort broad topic for a non-model item."""
    hay = f"{title} {text}".lower()
    for kws, label in TOPIC_RULES:
        if any(k in hay for k in kws):
            return label
    return KIND_TOPIC.get(kind, "General")


# ── Tier 2: LLM fallback ────────────────────────────────────────────────────

_LLM_CANDIDATES = [
    "LLM", "BaseLM", "Reasoning", "CodeLM", "SLM", "MoE", "LongContext",
    "MathLLM", "MedicalLLM", "LegalLLM", "FinanceLLM", "AgentLLM",
    "CodeAgent", "Translation", "Summarization", "Embedding", "Reranker",
    "Guard", "RewardModel", "Judge", "VLM", "Other",
]


def classify_with_llm(item_row: dict) -> str:
    title = item_row.get("title") or ""
    metadata = item_row.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except Exception:
            metadata = {}
    tags = metadata.get("tags") or []
    pt = metadata.get("pipeline_tag") or ""

    options = "\n".join(f"  - {c}: {CATEGORIES[c][1]}" for c in _LLM_CANDIDATES if c in CATEGORIES)
    prompt = (
        "You are categorizing an ML model release. Pick the single best category "
        "from the list. The model id, HuggingFace pipeline_tag, and tags are below.\n\n"
        f"Model id: {title}\n"
        f"Pipeline tag: {pt}\n"
        f"Tags: {', '.join(tags[:20])}\n\n"
        "Categories:\n" + options
    )
    schema = '{"category": "<one of the listed category names>"}'

    try:
        out = generate_json(prompt, schema_hint=schema, temperature=0.0)
        cat = (out.get("category") or "").strip()
        return cat if is_valid(cat) else "Other"
    except OllamaError:
        return "Other"


# ── Public API ──────────────────────────────────────────────────────────────

def classify(item_row: dict) -> tuple[str, str]:
    """Return (category, modality). Uses rules first, LLM only for ambiguous."""
    cat, reason = classify_rule_based(item_row)
    if cat is None and reason.startswith("ambiguous"):
        cat = classify_with_llm(item_row)
    if cat is None:
        cat = "Other"
    return cat, modality_of(cat)
