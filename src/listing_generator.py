"""
Generate Amazon Merch on Demand listing copy:
  - Title (≤60 chars)
  - Brand name (≤50 chars)
  - Feature bullets 1–5 (≤256 chars each)
  - Product description (≤2000 chars)

Free backends (LLM_BACKEND env var):
  - "ollama"  → local Ollama with Llama 3 (fully free)
  - "gemini"  → Google Gemini free tier
"""

import json
import logging
import re

from config import (
    DEFAULT_BRAND,
    LLM_BACKEND,
    OLLAMA_BASE_URL,
    OLLAMA_TEXT_MODEL,
    GEMINI_API_KEY,
    GEMINI_MODEL,
)

logger = logging.getLogger(__name__)

_SYSTEM = """\
You are an expert Amazon Merch on Demand listing copywriter.
Given a niche/theme description and optional style tags, write highly optimised,
keyword-rich listing copy that maximises discoverability and conversions.

Rules:
- Title: max 60 characters, include primary keyword, no ALL CAPS, no special chars
- Brand: max 50 characters
- Bullets (5 total): each max 256 characters; lead with a customer benefit
- Description: max 2000 characters; persuasive, includes secondary keywords, no markdown
- Never mention competitor brands or ASIN numbers
- Do not include size/colour info (Amazon adds those automatically)

Respond ONLY with valid JSON (no markdown fences):
{
  "title": "...",
  "brand": "...",
  "bullet_1": "...",
  "bullet_2": "...",
  "bullet_3": "...",
  "bullet_4": "...",
  "bullet_5": "...",
  "description": "..."
}"""


def _build_user_msg(niche_description, style_tags, detected_text, brand):
    tags_str = ", ".join(style_tags or [])
    return (
        f"Niche/theme: {niche_description}\n"
        f"Style tags: {tags_str or 'N/A'}\n"
        f"Text/slogan on design: {detected_text or 'None'}\n"
        f"Brand name to use: {brand}\n\n"
        "Write the complete Amazon Merch listing copy in the required JSON format."
    )


def _parse_json(raw: str) -> dict:
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            return json.loads(m.group())
    return {}


# ---------------------------------------------------------------------------
# Ollama backend
# ---------------------------------------------------------------------------

def _listing_ollama(user_msg: str) -> dict:
    import requests

    full_prompt = f"{_SYSTEM}\n\n{user_msg}"
    logger.info("Calling Ollama (%s) for listing copy…", OLLAMA_TEXT_MODEL)
    resp = requests.post(
        f"{OLLAMA_BASE_URL}/api/generate",
        json={"model": OLLAMA_TEXT_MODEL, "prompt": full_prompt, "stream": False},
        timeout=120,
    )
    resp.raise_for_status()
    return _parse_json(resp.json().get("response", ""))


# ---------------------------------------------------------------------------
# Gemini free tier backend
# ---------------------------------------------------------------------------

def _listing_gemini(user_msg: str) -> dict:
    import google.generativeai as genai

    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
        system_instruction=_SYSTEM,
    )
    logger.info("Calling Gemini (%s) for listing copy…", GEMINI_MODEL)
    response = model.generate_content(user_msg)
    return _parse_json(response.text)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_listing(
    niche_description: str,
    style_tags: list[str] = None,
    detected_text: str = "",
    brand_override: str = "",
) -> dict:
    """Return dict with: title, brand, bullet_1–5, description."""
    brand = brand_override or DEFAULT_BRAND
    user_msg = _build_user_msg(niche_description, style_tags, detected_text, brand)

    if LLM_BACKEND == "gemini":
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not set. Get free key at https://aistudio.google.com")
        data = _listing_gemini(user_msg)
    else:
        data = _listing_ollama(user_msg)

    # Enforce character limits
    if data.get("title"):
        data["title"] = data["title"][:60]
    if data.get("brand"):
        data["brand"] = data["brand"][:50]
    for i in range(1, 6):
        key = f"bullet_{i}"
        if data.get(key):
            data[key] = data[key][:256]
    if data.get("description"):
        data["description"] = data["description"][:2000]

    return data


def validate_listing(listing: dict) -> list[str]:
    warnings = []
    if not listing.get("title"):
        warnings.append("Missing title")
    elif len(listing["title"]) > 60:
        warnings.append(f"Title too long ({len(listing['title'])} chars)")
    for i in range(1, 6):
        if not listing.get(f"bullet_{i}"):
            warnings.append(f"Missing bullet_{i}")
    if not listing.get("description"):
        warnings.append("Missing description")
    return warnings
