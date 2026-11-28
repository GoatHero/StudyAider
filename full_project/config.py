"""
Global configuration for the Practice Exam RAG Generator.
Optimized for local inference via LM Studio (Qwen 2.5 3B Instruct).
"""
import os
from pathlib import Path

# Base Paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "rag_index.db"
VECTOR_CACHE_PATH = DATA_DIR / "vector_cache.pkl"

# Ensure data directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

# LM Studio Configuration
DEFAULT_LM_STUDIO_URL = os.environ.get("LM_STUDIO_URL", "http://localhost:1234/v1")
DEFAULT_MODEL_NAME = "qwen2.5-3b-instruct"
DEFAULT_TEMPERATURE = 0.2
DEFAULT_MAX_TOKENS = 2048
REQUEST_TIMEOUT_SECONDS = 60

# Model Recommendations for Lower-End Systems
RECOMMENDED_MODELS = [
    {
        "name": "Qwen 2.5 3B Instruct",
        "id": "qwen2.5-3b-instruct",
        "quant": "q4_k_m",
        "vram": "~2.2 GB",
        "recommended": True,
        "notes": "Best-in-class reasoning, perfect JSON output, and realistic distractors for exam questions on 4GB-6GB VRAM."
    },
    {
        "name": "Llama 3.2 3B Instruct",
        "id": "llama-3.2-3b-instruct",
        "quant": "q4_k_m",
        "vram": "~2.0 GB",
        "recommended": False,
        "notes": "Fast, clean instruction following, very low memory overhead."
    },
    {
        "name": "Qwen 2.5 7B Instruct",
        "id": "qwen2.5-7b-instruct",
        "quant": "q4_k_m",
        "vram": "~4.5 GB",
        "recommended": False,
        "notes": "Highest accuracy if 6GB VRAM is available; deep conceptual questions."
    },
    {
        "name": "Phi-3.5 Mini Instruct",
        "id": "phi-3.5-mini-instruct",
        "quant": "q4_k_m",
        "vram": "~2.4 GB",
        "recommended": False,
        "notes": "Strong on textbook and STEM reasoning."
    }
]

# RAG & Embedding Settings
DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"
CHUNK_SIZE = 600
CHUNK_OVERLAP = 120
DEFAULT_TOP_K = 4

# Authority Weighting Tiers
AUTHORITY_WEIGHTS = {
    "instructor": 1.35,  # Professor slides, syllabus, official textbook
    "student": 1.00     # Student handwritten notes, study guides, outlines
}

# OCR Settings
OCR_CONFIDENCE_THRESHOLD = 30.0
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}
SLIDE_EXTENSIONS = {".pptx", ".ppt"}
PDF_EXTENSIONS = {".pdf"}
TEXT_EXTENSIONS = {".txt", ".md", ".text"}
ALLOWED_EXTENSIONS = PDF_EXTENSIONS | SLIDE_EXTENSIONS | IMAGE_EXTENSIONS | TEXT_EXTENSIONS

