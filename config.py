import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
RAW_IMAGES_DIR = OUTPUT_DIR / "raw_images"
CSV_DIR = OUTPUT_DIR / "csv"

# ---------------------------------------------------------------------------
# Free AI backends
# ---------------------------------------------------------------------------

# LLM backend: "ollama" (local, fully free) or "gemini" (free tier, needs API key)
LLM_BACKEND = os.getenv("LLM_BACKEND", "ollama")

# Ollama settings (runs locally — install from https://ollama.com)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "llava")        # for prompt generation
OLLAMA_TEXT_MODEL = os.getenv("OLLAMA_TEXT_MODEL", "llama3")           # for listing copy

# Google Gemini free tier (https://aistudio.google.com — free, no credit card)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")           # free tier model

# Image generation: "pollinations" (free, no key) or "huggingface" (free tier)
IMAGE_GENERATOR = os.getenv("IMAGE_GENERATOR", "pollinations")

# Hugging Face free inference API (optional, fallback)
HF_API_KEY = os.getenv("HF_API_KEY", "")                               # optional free account
HF_MODEL = os.getenv("HF_MODEL", "stabilityai/stable-diffusion-xl-base-1.0")

# ---------------------------------------------------------------------------
# Amazon Merch image specs
# ---------------------------------------------------------------------------
MERCH_WIDTH = 4500
MERCH_HEIGHT = 5400
MERCH_DPI = 300

# ---------------------------------------------------------------------------
# Research settings
# ---------------------------------------------------------------------------
MAX_REVIEW_COUNT = int(os.getenv("MAX_REVIEW_COUNT", "50"))
MIN_BSR = int(os.getenv("MIN_BSR", "1"))
MAX_BSR = int(os.getenv("MAX_BSR", "500000"))
SEARCH_DELAY_SECONDS = float(os.getenv("SEARCH_DELAY_SECONDS", "2.5"))

# ---------------------------------------------------------------------------
# Amazon Merch on Demand login (for uploader)
# ---------------------------------------------------------------------------
AMAZON_EMAIL = os.getenv("AMAZON_EMAIL", "")
AMAZON_PASSWORD = os.getenv("AMAZON_PASSWORD", "")

# ---------------------------------------------------------------------------
# Listing defaults
# ---------------------------------------------------------------------------
DEFAULT_BRAND = os.getenv("DEFAULT_BRAND", "My Brand")
DEFAULT_COLORS = os.getenv("DEFAULT_COLORS", "Black,Navy,White").split(",")
