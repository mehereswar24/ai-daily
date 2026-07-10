"""Canonical model-category taxonomy. Used by the classifier and digest.

Each category maps to (modality, short description). The string keys are
what gets stored in items.category.
"""

# (modality, description) per category. Modality is one of:
#   text | image | audio | video | 3d | multimodal | robotics | science | tabular | graph
CATEGORIES: dict[str, tuple[str, str]] = {
    # ── Text / Language
    "LLM":            ("text", "General-purpose chat/instruct language model"),
    "BaseLM":         ("text", "Pretrained base model, not instruction-tuned"),
    "Reasoning":      ("text", "Thinking / chain-of-thought specialist (o-series, R-style)"),
    "CodeLM":         ("text", "Code-specialized language model"),
    "SLM":            ("text", "Small language model (<7B), edge/mobile"),
    "MoE":            ("text", "Mixture of Experts language model"),
    "LongContext":    ("text", "1M+ token long-context specialist"),
    "Embedding":      ("text", "Text-to-vector embedding model"),
    "Reranker":       ("text", "Pairwise relevance reranker"),
    "Guard":          ("text", "Moderation / safety classifier"),
    "Translation":    ("text", "Machine translation"),
    "Summarization":  ("text", "Summarization-tuned model"),

    # ── Speech / Audio
    "STT":            ("audio", "Speech-to-text (ASR)"),
    "TTS":            ("audio", "Text-to-speech"),
    "STS":            ("audio", "Speech-to-speech (voice conversion / real-time translation)"),
    "VoiceClone":     ("audio", "Few-shot voice cloning"),
    "SpeechLLM":      ("audio", "Native audio-in/out conversational model"),
    "Diarization":    ("audio", "Speaker diarization"),
    "SpeakerID":      ("audio", "Speaker identification / verification"),
    "VAD":            ("audio", "Voice activity detection"),
    "AudioEmbedding": ("audio", "Audio embedding / retrieval"),

    # ── Music & Sound
    "MusicGen":       ("audio", "Music generation"),
    "TextToSFX":      ("audio", "Sound-effect generation"),
    "StemSeparation": ("audio", "Source / stem separation"),
    "AudioEnhance":   ("audio", "Audio enhancement / denoise / dereverb"),

    # ── Image / Generation
    "T2I":            ("image", "Text-to-image"),
    "I2I":            ("image", "Image-to-image / variation"),
    "Inpainting":     ("image", "Masked inpainting / outpainting"),
    "ControlNet":     ("image", "Conditioned image generation (pose, depth, canny)"),
    "Upscale":        ("image", "Super-resolution / upscaling"),
    "ImageEdit":      ("image", "Instruction-based image editing"),
    "StyleTransfer":  ("image", "Style transfer / IP-Adapter"),
    "FaceID":         ("image", "Identity / character consistency"),

    # ── Image / Understanding
    "VLM":            ("multimodal", "Vision-language model"),
    "OCR":            ("image", "Optical character recognition"),
    "DocumentAI":     ("image", "Document layout + structure understanding"),
    "ObjectDetect":   ("image", "Object detection"),
    "Segmentation":   ("image", "Image segmentation"),
    "PoseEstimation": ("image", "Pose / keypoint estimation"),
    "DepthEstimation":("image", "Depth estimation"),
    "ImageEmbedding": ("image", "Image embedding / CLIP-style"),
    "FaceRecognition":("image", "Face recognition / biometrics"),
    "Captioning":     ("image", "Image captioning"),

    # ── Video / Generation
    "T2V":            ("video", "Text-to-video"),
    "I2V":            ("video", "Image-to-video"),
    "V2V":            ("video", "Video-to-video edit"),
    "LipSync":        ("video", "Lip-sync / talking head"),
    "MotionTransfer": ("video", "Pose-driven motion transfer"),
    "VideoInpaint":   ("video", "Video inpainting / editing"),
    "FrameInterp":    ("video", "Frame interpolation"),
    "VideoUpscale":   ("video", "Video super-resolution"),

    # ── Video / Understanding
    "VideoVLM":       ("multimodal", "Video question answering"),
    "ActionRecog":    ("video", "Action recognition"),
    "VideoCaption":   ("video", "Video captioning"),
    "ObjectTracking": ("video", "Object tracking"),

    # ── 3D
    "T23D":           ("3d", "Text-to-3D"),
    "I23D":           ("3d", "Image-to-3D"),
    "NeRF":           ("3d", "NeRF / Gaussian Splatting"),
    "Mesh":           ("3d", "Mesh generation / texturing"),
    "Avatar3D":       ("3d", "Animatable 3D avatars"),

    # ── Robotics / Embodied
    "VLA":            ("robotics", "Vision-Language-Action model"),
    "WorldModel":     ("robotics", "World / dynamics model"),
    "Manipulation":   ("robotics", "Manipulation policy"),
    "Locomotion":     ("robotics", "Locomotion controller"),

    # ── Agents / Tool use
    "AgentLLM":       ("text", "Tool-use / function-calling specialist"),
    "ComputerUse":    ("multimodal", "Computer / GUI-control model"),
    "WebAgent":       ("multimodal", "Browser navigation agent"),
    "CodeAgent":      ("text", "Autonomous coding agent"),

    # ── Science / Domain
    "Protein":        ("science", "Protein structure / sequence"),
    "Molecule":       ("science", "Molecule / drug design"),
    "Genomics":       ("science", "Genomics / DNA"),
    "Materials":      ("science", "Materials science"),
    "Weather":        ("science", "Weather / climate forecasting"),
    "MedicalImaging": ("science", "Radiology / pathology imaging"),
    "MedicalLLM":     ("science", "Medical language model"),
    "LegalLLM":       ("science", "Legal language model"),
    "FinanceLLM":     ("science", "Finance language model"),
    "MathLLM":        ("science", "Mathematics-specialist model"),

    # ── Tabular / Structured
    "Tabular":        ("tabular", "Tabular foundation model"),
    "TimeSeries":     ("tabular", "Time-series foundation / forecasting"),

    # ── Graphs & Geo
    "GNN":            ("graph", "Graph neural network"),
    "Geospatial":     ("image", "Geospatial / satellite imagery foundation"),

    # ── Cross-modal
    "AnyToAny":       ("multimodal", "Any-to-any omni model"),
    "MultimodalEmbed":("multimodal", "Multimodal joint embedding"),

    # ── Safety / Meta
    "RewardModel":    ("text", "RLHF reward / preference model"),
    "Judge":           ("text", "LLM-as-judge / evaluator"),

    # ── Unknown / fallback
    "Other":          ("text", "Other / uncategorized"),
}


def is_valid(category: str) -> bool:
    return category in CATEGORIES


def modality_of(category: str) -> str:
    return CATEGORIES.get(category, ("text", ""))[0]
