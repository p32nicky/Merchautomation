"""
Download product images and isolate the design from the t-shirt using rembg.
"""

import io
import logging
from pathlib import Path
from typing import Optional

import httpx
from PIL import Image

from config import RAW_IMAGES_DIR

logger = logging.getLogger(__name__)

# Amazon CDN headers
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://www.amazon.com/",
}


def download_image(url: str, save_path: Optional[Path] = None) -> Optional[Image.Image]:
    """Download an image from a URL and return a PIL Image."""
    try:
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            resp = client.get(url, headers=_HEADERS)
            resp.raise_for_status()
            img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
            if save_path:
                save_path.parent.mkdir(parents=True, exist_ok=True)
                img.save(str(save_path))
                logger.info("Saved raw image: %s", save_path)
            return img
    except Exception as e:
        logger.error("Failed to download image from %s: %s", url, e)
        return None


def remove_background(img: Image.Image) -> Image.Image:
    """Remove background from image using rembg."""
    try:
        from rembg import remove
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        result_bytes = remove(buf.getvalue())
        return Image.open(io.BytesIO(result_bytes)).convert("RGBA")
    except ImportError:
        logger.warning("rembg not installed; returning original image")
        return img


def crop_to_content(img: Image.Image, padding: int = 20) -> Image.Image:
    """Crop transparent image to its non-transparent bounding box with padding."""
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    bbox = img.getbbox()
    if bbox is None:
        return img
    left = max(0, bbox[0] - padding)
    upper = max(0, bbox[1] - padding)
    right = min(img.width, bbox[2] + padding)
    lower = min(img.height, bbox[3] + padding)
    return img.crop((left, upper, right, lower))


def extract_design(
    image_url: str,
    asin: str,
    save_raw: bool = True,
) -> Optional[Image.Image]:
    """
    Full pipeline: download product image → remove background → crop to design.
    Returns a transparent PNG of just the design.
    """
    raw_path = RAW_IMAGES_DIR / f"{asin}_raw.png" if save_raw else None
    img = download_image(image_url, save_path=raw_path)
    if img is None:
        return None

    logger.info("Removing background for ASIN %s…", asin)
    no_bg = remove_background(img)
    design = crop_to_content(no_bg)
    logger.info("Design extracted: %dx%d px", design.width, design.height)
    return design


def save_design(design: Image.Image, asin: str, output_dir: Optional[Path] = None) -> Path:
    """Save extracted design PNG and return path."""
    out = (output_dir or RAW_IMAGES_DIR) / f"{asin}_design.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    design.save(str(out), format="PNG")
    logger.info("Design saved: %s", out)
    return out
