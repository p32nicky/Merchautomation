import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
RAW_IMAGES_DIR = OUTPUT_DIR / "raw_images"
CSV_DIR = OUTPUT_DIR / "csv"

# API keys
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
STABILITY_API_KEY = os.getenv("STABILITY_API_KEY", "")

# Image generator choice: "dalle" or "stability"
IMAGE_GENERATOR = os.getenv("IMAGE_GENERATOR", "dalle")

# Amazon Merch image specs
MERCH_WIDTH = 4500
MERCH_HEIGHT = 5400
MERCH_DPI = 300

# Research settings
MAX_REVIEW_COUNT = int(os.getenv("MAX_REVIEW_COUNT", "50"))   # Low competition threshold
MIN_BSR = int(os.getenv("MIN_BSR", "1"))
MAX_BSR = int(os.getenv("MAX_BSR", "500000"))                 # Proof of sales
SEARCH_DELAY_SECONDS = float(os.getenv("SEARCH_DELAY_SECONDS", "2.5"))

# Amazon Merch on Demand login
AMAZON_EMAIL = os.getenv("AMAZON_EMAIL", "")
AMAZON_PASSWORD = os.getenv("AMAZON_PASSWORD", "")

# Listing defaults
DEFAULT_BRAND = os.getenv("DEFAULT_BRAND", "My Brand")
DEFAULT_COLORS = os.getenv("DEFAULT_COLORS", "Black,Navy,White").split(",")
