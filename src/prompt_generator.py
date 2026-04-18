"""
Analyse an extracted design image and produce:
 1. A detailed image-generation prompt
 2. A short niche/theme description for listing copy

Free backends (configured via LLM_BACKEND env var):
  - "ollama"  → local Ollama with LLaVA vision model (fully free, no internet required)
  - "gemini"  → Google Gemini free tier (15 req/min, no credit card needed)
"""

import base64
import io
import json
import logging
import re
from pathlib import Path
from typing import Union

from PIL import Image

from config import (
    LLM_BACKEND,
    OLLAMA_BASE_URL,
    OLLAMA_VISION_MODEL,
    GEMINI_API_KEY,
    GEMINI_MODEL,
)

logger = logging.getLogger(__name__)

_SYSTEM_INSTRUCTIONS = """\
You are an expert t-shirt design analyst and AI image-generation prompt engineer.
When shown a t-shirt design image, you:
1. Identify the core visual elements (characters, objects, text, style, colours, composition).
2. Output a detailed, optimised prompt for image generation that would recreate
   an original design in the same style — never copy exact text or logos, create inspired variants.
3. Keep the prompt under 400 words.
4. Output a one-sentence "niche_description" summarising the theme.

Respond ONLY with valid JSON — no markdown fences, no extra text:
{
  "image_prompt": "...",
  "niche_description": "...",
  "style_tags": ["...", "..."],
  "detected_text": "..."
}"""


def _image_to_b64(img: Union[Image.Image, Path]) -> tuple[str, str]:
    if isinstance(img, Path):
        data = img.read_bytes()
        media_type = "image/png" if img.suffix.lower() == ".png" else "image/jpeg"
        return base64.standard_b64encode(data).decode(), media_type
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.standard_b64encode(buf.getvalue()).decode(), "image/png"


def _parse_json(raw: str) -> dict:
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            return json.loads(m.group())
    return {"image_prompt": raw, "niche_description": "", "style_tags": [], "detected_text": ""}


# ---------------------------------------------------------------------------
# Ollama backend (local, fully free)
# ---------------------------------------------------------------------------

def _generate_ollama(img: Union[Image.Image, Path], extra_context: str) -> dict:
    import requests

    b64, _ = _image_to_b64(img)
    prompt = (
        _SYSTEM_INSTRUCTIONS + "\n\n"
        "Analyse this t-shirt design and produce the JSON output."
        + (f"\n\nAdditional context: {extra_context}" if extra_context else "")
    )

    logger.info("Sending design to Ollama (%s) for prompt generation…", OLLAMA_VISION_MODEL)
    resp = requests.post(
        f"{OLLAMA_BASE_URL}/api/generate",
        json={
            "model": OLLAMA_VISION_MODEL,
            "prompt": prompt,
            "images": [b64],
            "stream": False,
        },
        timeout=120,
    )
    resp.raise_for_status()
    return _parse_json(resp.json().get("response", ""))


# ---------------------------------------------------------------------------
# Google Gemini free tier backend
# ---------------------------------------------------------------------------

def _generate_gemini(img: Union[Image.Image, Path], extra_context: str) -> dict:
    import google.generativeai as genai

    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
        system_instruction=_SYSTEM_INSTRUCTIONS,
    )

    b64, media_type = _image_to_b64(img)
    image_part = {"mime_type": media_type, "data": b64}
    text_part = (
        "Analyse this t-shirt design and produce the JSON output."
        + (f"\n\nAdditional context: {extra_context}" if extra_context else "")
    )

    logger.info("Sending design to Gemini (%s) for prompt generation…", GEMINI_MODEL)
    response = model.generate_content([image_part, text_part])
    return _parse_json(response.text)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_prompt_from_image(
    img: Union[Image.Image, Path],
    extra_context: str = "",
) -> dict:
    """
    Analyse design image and return:
      image_prompt, niche_description, style_tags, detected_text
    """
    if LLM_BACKEND == "gemini":
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not set. Get a free key at https://aistudio.google.com")
        result = _generate_gemini(img, extra_context)
    else:
        result = _generate_ollama(img, extra_context)

    logger.info("Prompt generated. Style tags: %s", result.get("style_tags", []))
    return result


def enhance_prompt_for_merch(base_prompt: str) -> str:
    """Append Merch-specific quality modifiers."""
    modifiers = (
        ", transparent background, high resolution, vector art style, "
        "suitable for print-on-demand, no watermarks, clean edges, "
        "professional t-shirt graphic design"
    )
    return base_prompt.rstrip(".") + modifiers
