"""
Export design+listing data to CSV ready for review / bulk import.

Columns match Amazon Merch on Demand's upload fields.
"""

import csv
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from config import CSV_DIR

logger = logging.getLogger(__name__)

CSV_COLUMNS = [
    "asin_ref",
    "image_path",
    "title",
    "brand",
    "bullet_1",
    "bullet_2",
    "bullet_3",
    "bullet_4",
    "bullet_5",
    "description",
    "product_type",   # Standard = "T-Shirt"
    "fit_type",       # e.g. "Men's", "Women's", "Unisex"
    "colors",         # comma-separated, e.g. "Black,Navy,White"
    "price_usd",
    "marketplace",
    "source_asin",
    "niche",
    "opportunity_score",
    "generated_at",
]


def _row_from_data(
    asin_ref: str,
    image_path: Optional[Path],
    listing: dict,
    product_type: str = "Standard T-Shirt",
    fit_type: str = "Unisex",
    colors: str = "Black,Navy,White",
    price_usd: float = 19.99,
    marketplace: str = "US",
    source_asin: str = "",
    niche: str = "",
    opportunity_score: float = 0.0,
) -> dict:
    return {
        "asin_ref": asin_ref,
        "image_path": str(image_path) if image_path else "",
        "title": listing.get("title", ""),
        "brand": listing.get("brand", ""),
        "bullet_1": listing.get("bullet_1", ""),
        "bullet_2": listing.get("bullet_2", ""),
        "bullet_3": listing.get("bullet_3", ""),
        "bullet_4": listing.get("bullet_4", ""),
        "bullet_5": listing.get("bullet_5", ""),
        "description": listing.get("description", ""),
        "product_type": product_type,
        "fit_type": fit_type,
        "colors": colors,
        "price_usd": price_usd,
        "marketplace": marketplace,
        "source_asin": source_asin,
        "niche": niche,
        "opportunity_score": opportunity_score,
        "generated_at": datetime.utcnow().isoformat(),
    }


class CSVExporter:
    def __init__(self, output_path: Optional[Path] = None):
        if output_path is None:
            CSV_DIR.mkdir(parents=True, exist_ok=True)
            ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            output_path = CSV_DIR / f"merch_designs_{ts}.csv"
        self.output_path = output_path
        self._rows: list[dict] = []

    def add(
        self,
        asin_ref: str,
        image_path: Optional[Path],
        listing: dict,
        **kwargs,
    ) -> None:
        row = _row_from_data(asin_ref, image_path, listing, **kwargs)
        self._rows.append(row)
        logger.info("Added row for %s: '%s'", asin_ref, listing.get("title", "")[:40])

    def save(self) -> Path:
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(self._rows)
        logger.info("CSV saved: %s (%d rows)", self.output_path, len(self._rows))
        return self.output_path

    def __len__(self) -> int:
        return len(self._rows)
