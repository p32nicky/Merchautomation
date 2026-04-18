"""
Generate a new design image from a prompt — all free options.

IMAGE_GENERATOR env var selects the backend:
  "pollinations"  (default) — pollinations.ai, no account/key needed, uses Flux
  "huggingface"             — Hugging Face Inference API free tier (needs free account)

Output is formatted to Amazon Merch on Demand specs:
  4500 × 5400 px · 300 DPI · PNG · transparent background
"""

import io
import logging
import time
import urllib.parse
from pathlib import Path
from typing import Optional

import httpx
from PIL import Image

from config import (
    IMAGE_GENERATOR,
    HF_API_KEY,
    HF_MODEL,
    MERCH_WIDTH,
    MERCH_HEIGHT,
    MERCH_DPI,
    IMAGES_DIR,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Format helpers
# ---------------------------------------------------------------------------

def format_for_merch(img: Image.Image, design_scale: float = 0.75) -> Image.Image:
    """
    Remove background then place design onto a transparent 4500×5400 canvas.
    Design is centred horizontally and placed in the upper ⅔ of the canvas.
    """
    try:
        from rembg import remove as rembg_remove
        buf = io.BytesIO()
        img.convert("RGBA").save(buf, format="PNG")
        result = rembg_remove(buf.getvalue())
        img = Image.open(io.BytesIO(result)).convert("RGBA")
    except ImportError:
        logger.warning("rembg not installed — skipping background removal")
        img = img.convert("RGBA")
    except Exception as e:
        logger.warning("Background removal failed: %s", e)
        img = img.convert("RGBA")

    canvas = Image.new("RGBA", (MERCH_WIDTH, MERCH_HEIGHT), (0, 0, 0, 0))
    max_w = int(MERCH_WIDTH * design_scale)
    max_h = int(MERCH_HEIGHT * design_scale)
    img.thumbnail((max_w, max_h), Image.LANCZOS)
    x = (MERCH_WIDTH - img.width) // 2
    y = int(MERCH_HEIGHT * 0.12)
    canvas.paste(img, (x, y), img)
    return canvas


def save_merch_image(img: Image.Image, filename: str, output_dir: Optional[Path] = None) -> Path:
    out_dir = output_dir or IMAGES_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / filename
    img.save(str(path), format="PNG", dpi=(MERCH_DPI, MERCH_DPI))
    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb > 25:
        logger.warning("File %.1f MB exceeds Amazon 25 MB limit", size_mb)
    else:
        logger.info("Saved Merch image: %s (%.1f MB)", path, size_mb)
    return path


# ---------------------------------------------------------------------------
# Pollinations.ai — completely free, no API key, uses Flux model
# ---------------------------------------------------------------------------

def _generate_pollinations(prompt: str) -> Image.Image:
    """
    Calls pollinations.ai image API — free, no account needed.
    Returns a 1024×1024 PNG.
    """
    encoded = urllib.parse.quote(prompt)
    # Using Flux model; add nologo=true to suppress watermark, seed for reproducibility
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        "?width=1024&height=1024&model=flux&nologo=true&enhance=true"
    )
    logger.info("Calling Pollinations.ai (free)…")
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content)).convert("RGBA")


# ---------------------------------------------------------------------------
# Hugging Face Inference API — free tier (requires free account + token)
# ---------------------------------------------------------------------------

def _generate_huggingface(prompt: str) -> Image.Image:
    api_url = f"https://api-inference.huggingface.co/models/{HF_MODEL}"
    headers = {"Authorization": f"Bearer {HF_API_KEY}"} if HF_API_KEY else {}
    payload = {
        "inputs": prompt,
        "parameters": {"negative_prompt": "blurry, watermark, text, low quality, signature"},
    }
    logger.info("Calling Hugging Face Inference API (%s)…", HF_MODEL)
    with httpx.Client(timeout=120) as client:
        resp = client.post(api_url, headers=headers, json=payload)
        if resp.status_code == 503:
            # Model is loading — wait and retry once
            logger.info("Model loading, waiting 20s…")
            time.sleep(20)
            resp = client.post(api_url, headers=headers, json=payload)
        resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content)).convert("RGBA")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_design(
    prompt: str,
    asin_ref: str = "design",
    output_dir: Optional[Path] = None,
    retries: int = 2,
) -> Optional[Path]:
    """
    Generate design image, format to Amazon Merch specs, save and return path.
    Retries with exponential backoff on failure.
    """
    last_err = None
    for attempt in range(1, retries + 2):
        try:
            if IMAGE_GENERATOR == "huggingface":
                raw_img = _generate_huggingface(prompt)
            else:
                raw_img = _generate_pollinations(prompt)

            merch_img = format_for_merch(raw_img)
            return save_merch_image(merch_img, f"{asin_ref}_generated.png", output_dir)

        except Exception as e:
            last_err = e
            wait = 2 ** attempt
            logger.warning("Attempt %d failed (%s). Retrying in %ds…", attempt, e, wait)
            time.sleep(wait)

    logger.error("Image generation failed after %d attempts: %s", retries + 1, last_err)
    return None
