"""
Generate Amazon Merch on Demand listing copy using Claude:
  - Title (≤60 chars)
  - Brand name (≤50 chars)
  - Feature bullets 1–5 (≤256 chars each)
  - Product description (≤2000 chars)
"""

import json
import logging
import re
from typing import Optional

import anthropic

from config import ANTHROPIC_API_KEY, DEFAULT_BRAND

logger = logging.getLogger(__name__)

_CLIENT: Optional[anthropic.Anthropic] = None


def _client() -> anthropic.Anthropic:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    return _CLIENT


_LISTING_SYSTEM = """\
You are an expert Amazon Merch on Demand listing copywriter.
Given a niche/theme description and optional style tags, you write highly optimised,
keyword-rich listing copy that maximises discoverability and conversions.

Rules:
- Title: max 60 characters, include primary keyword, no ALL CAPS, no special chars
- Brand: max 50 characters
- Bullets (5 total): each max 256 characters; start each with a benefit, not a feature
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
}
"""


def generate_listing(
    niche_description: str,
    style_tags: list[str] = None,
    detected_text: str = "",
    brand_override: str = "",
) -> dict:
    """
    Call Claude to produce complete listing copy for a Merch design.

    Returns dict with keys: title, brand, bullet_1–5, description.
    """
    brand = brand_override or DEFAULT_BRAND
    tags_str = ", ".join(style_tags or [])

    user_msg = (
        f"Niche/theme: {niche_description}\n"
        f"Style tags: {tags_str or 'N/A'}\n"
        f"Text/slogan on design: {detected_text or 'None'}\n"
        f"Brand name to use: {brand}\n\n"
        "Write the complete Amazon Merch listing copy in the required JSON format."
    )

    logger.info("Generating listing copy for: %s", niche_description[:60])
    response = _client().messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1200,
        system=_LISTING_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )

    raw = response.content[0].text.strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(m.group()) if m else {}

    # Enforce character limits silently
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
    """Return list of validation warnings (empty = all good)."""
    warnings = []
    if not listing.get("title"):
        warnings.append("Missing title")
    elif len(listing["title"]) > 60:
        warnings.append(f"Title too long ({len(listing['title'])} chars)")

    for i in range(1, 6):
        key = f"bullet_{i}"
        if not listing.get(key):
            warnings.append(f"Missing {key}")

    if not listing.get("description"):
        warnings.append("Missing description")

    return warnings
