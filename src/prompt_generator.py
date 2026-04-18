"""
Analyse an extracted design image with Claude vision and produce:
 1. A detailed image-generation prompt
 2. A short niche/theme description used later for listing copy
"""

import base64
import io
import logging
from pathlib import Path
from typing import Optional, Union

import anthropic
from PIL import Image

from config import ANTHROPIC_API_KEY

logger = logging.getLogger(__name__)

_CLIENT: Optional[anthropic.Anthropic] = None


def _client() -> anthropic.Anthropic:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    return _CLIENT


def _image_to_b64(img: Union[Image.Image, Path]) -> tuple[str, str]:
    """Return (base64_data, media_type) for a PIL image or file path."""
    if isinstance(img, Path):
        with open(img, "rb") as f:
            data = f.read()
        media_type = "image/png" if img.suffix.lower() == ".png" else "image/jpeg"
        return base64.standard_b64encode(data).decode(), media_type

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.standard_b64encode(buf.getvalue()).decode(), "image/png"


_PROMPT_SYSTEM = """\
You are an expert t-shirt design analyst and AI image-generation prompt engineer.
When shown a t-shirt design image, you:
1. Identify the core visual elements (characters, objects, text, style, colours, composition).
2. Output a detailed, optimised prompt for DALL-E 3 or Stable Diffusion that would recreate
   an original design in the same style — never copy exact text or logos, create inspired variants.
3. Keep the prompt under 400 words.
4. Also output a one-sentence "niche_description" summarising the theme for listing copy.

Respond ONLY with valid JSON in this exact schema (no markdown):
{
  "image_prompt": "...",
  "niche_description": "...",
  "style_tags": ["...", "..."],
  "detected_text": "..."
}
"""


def generate_prompt_from_image(
    img: Union[Image.Image, Path],
    extra_context: str = "",
) -> dict:
    """
    Send design image to Claude vision and return dict with image_prompt, niche_description,
    style_tags, detected_text.
    """
    b64, media_type = _image_to_b64(img)

    user_content = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": media_type,
                "data": b64,
            },
        },
        {
            "type": "text",
            "text": (
                "Analyse this t-shirt design and produce the JSON output described in your instructions."
                + (f"\n\nAdditional context: {extra_context}" if extra_context else "")
            ),
        },
    ]

    logger.info("Sending design to Claude vision for prompt generation…")
    response = _client().messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=_PROMPT_SYSTEM,
        messages=[{"role": "user", "content": user_content}],
    )

    import json
    raw = response.content[0].text.strip()
    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback: extract JSON block if Claude wrapped it
        import re
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        result = json.loads(m.group()) if m else {"image_prompt": raw, "niche_description": ""}

    logger.info("Prompt generated. Style tags: %s", result.get("style_tags", []))
    return result


def enhance_prompt_for_merch(base_prompt: str) -> str:
    """Append Merch-specific quality modifiers to an image generation prompt."""
    modifiers = (
        ", transparent background, high resolution, vector art style, "
        "suitable for print-on-demand, no watermarks, no text unless explicitly specified, "
        "clean edges, professional t-shirt graphic design"
    )
    return base_prompt.rstrip(".") + modifiers
