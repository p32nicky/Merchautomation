"""
Generate a new design image from a prompt using DALL-E 3 or Stability AI,
then format it to Amazon Merch on Demand specs:
  - 4500 x 5400 px
  - 300 DPI
  - PNG with transparent background
  - Max 25 MB
"""

import io
import logging
import time
from pathlib import Path
from typing import Optional
import base64

import httpx
from PIL import Image

from config import (
    OPENAI_API_KEY,
    STABILITY_API_KEY,
    IMAGE_GENERATOR,
    MERCH_WIDTH,
    MERCH_HEIGHT,
    MERCH_DPI,
    IMAGES_DIR,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Format helpers
# ---------------------------------------------------------------------------

def format_for_merch(
    img: Image.Image,
    remove_bg: bool = True,
    design_scale: float = 0.75,
) -> Image.Image:
    """
    Place a design onto a transparent 4500x5400 canvas at Amazon Merch specs.

    design_scale: how much of the canvas width the design should occupy (0-1).
    """
    if remove_bg:
        try:
            from rembg import remove as rembg_remove
            buf = io.BytesIO()
            img.convert("RGBA").save(buf, format="PNG")
            result = rembg_remove(buf.getvalue())
            img = Image.open(io.BytesIO(result)).convert("RGBA")
        except ImportError:
            logger.warning("rembg not available; skipping background removal")
        except Exception as e:
            logger.warning("Background removal failed: %s", e)

    canvas = Image.new("RGBA", (MERCH_WIDTH, MERCH_HEIGHT), (0, 0, 0, 0))

    max_w = int(MERCH_WIDTH * design_scale)
    max_h = int(MERCH_HEIGHT * design_scale)
    img.thumbnail((max_w, max_h), Image.LANCZOS)

    # Centre horizontally, place in upper 2/3 of canvas
    x = (MERCH_WIDTH - img.width) // 2
    y = int(MERCH_HEIGHT * 0.12)
    canvas.paste(img, (x, y), img if img.mode == "RGBA" else None)

    # Embed DPI metadata
    canvas.info["dpi"] = (MERCH_DPI, MERCH_DPI)
    return canvas


def save_merch_image(img: Image.Image, filename: str, output_dir: Optional[Path] = None) -> Path:
    out_dir = output_dir or IMAGES_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / filename
    img.save(str(path), format="PNG", dpi=(MERCH_DPI, MERCH_DPI))

    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb > 25:
        logger.warning("File %.1f MB exceeds Amazon 25 MB limit — consider optimising", size_mb)
    else:
        logger.info("Saved Merch image: %s (%.1f MB)", path, size_mb)
    return path


# ---------------------------------------------------------------------------
# DALL-E 3 generator
# ---------------------------------------------------------------------------

def _generate_dalle(prompt: str) -> Image.Image:
    import openai
    client = openai.OpenAI(api_key=OPENAI_API_KEY)
    logger.info("Calling DALL-E 3…")
    response = client.images.generate(
        model="dall-e-3",
        prompt=prompt,
        size="1024x1024",
        quality="hd",
        n=1,
        response_format="b64_json",
    )
    b64 = response.data[0].b64_json
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGBA")


# ---------------------------------------------------------------------------
# Stability AI generator
# ---------------------------------------------------------------------------

def _generate_stability(prompt: str) -> Image.Image:
    url = "https://api.stability.ai/v1/generation/stable-diffusion-xl-1024-v1-0/text-to-image"
    headers = {
        "Authorization": f"Bearer {STABILITY_API_KEY}",
        "Accept": "application/json",
    }
    payload = {
        "text_prompts": [
            {"text": prompt, "weight": 1.0},
            {"text": "blurry, low quality, watermark, text, signature, copyright", "weight": -1.0},
        ],
        "cfg_scale": 7,
        "height": 1024,
        "width": 1024,
        "steps": 40,
        "samples": 1,
    }
    logger.info("Calling Stability AI…")
    with httpx.Client(timeout=120) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    b64 = data["artifacts"][0]["base64"]
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGBA")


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
    Generate a design from prompt, format to Amazon Merch specs, save and return path.

    Uses IMAGE_GENERATOR env var to choose 'dalle' or 'stability'.
    """
    last_err = None
    for attempt in range(1, retries + 2):
        try:
            if IMAGE_GENERATOR.lower() == "stability":
                raw_img = _generate_stability(prompt)
            else:
                raw_img = _generate_dalle(prompt)

            merch_img = format_for_merch(raw_img)
            filename = f"{asin_ref}_generated.png"
            return save_merch_image(merch_img, filename, output_dir)

        except Exception as e:
            last_err = e
            wait = 2 ** attempt
            logger.warning("Attempt %d failed (%s). Retrying in %ds…", attempt, e, wait)
            time.sleep(wait)

    logger.error("Image generation failed after %d attempts: %s", retries + 1, last_err)
    return None
