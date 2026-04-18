"""
Amazon Merch research: finds low-competition niches with proven sales.

Strategy:
 - Search Amazon for t-shirt niches
 - Score each ASIN by BSR (sales proxy) and review count (competition proxy)
 - Return candidates sorted by opportunity score
"""

import time
import random
import re
import logging
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from config import SEARCH_DELAY_SECONDS, MAX_REVIEW_COUNT, MIN_BSR, MAX_BSR

logger = logging.getLogger(__name__)

HEADERS_POOL = [
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Accept": "text/html,application/xhtml+xml,application/xhtml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    },
    {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    },
    {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    },
]


@dataclass
class MerchProduct:
    asin: str
    title: str
    brand: str
    price: float
    review_count: int
    rating: float
    bsr: int
    image_url: str
    product_url: str
    niche: str = ""
    opportunity_score: float = 0.0
    extra_images: list = field(default_factory=list)

    def __post_init__(self):
        self.opportunity_score = self._calculate_score()

    def _calculate_score(self) -> float:
        """Higher = better opportunity. Low reviews + good BSR = high score."""
        if self.bsr <= 0 or self.review_count < 0:
            return 0.0
        bsr_score = max(0, (MAX_BSR - self.bsr) / MAX_BSR) * 60
        competition_score = max(0, (MAX_REVIEW_COUNT - self.review_count) / MAX_REVIEW_COUNT) * 40
        return round(bsr_score + competition_score, 2)


class AmazonResearcher:
    BASE_URL = "https://www.amazon.com"

    def __init__(self, proxy: Optional[str] = None):
        self.session = requests.Session()
        self.proxy = proxy
        if proxy:
            self.session.proxies = {"http": proxy, "https": proxy}

    def _get_headers(self) -> dict:
        return random.choice(HEADERS_POOL)

    def _get(self, url: str) -> Optional[BeautifulSoup]:
        try:
            time.sleep(SEARCH_DELAY_SECONDS + random.uniform(0, 1.5))
            resp = self.session.get(url, headers=self._get_headers(), timeout=15)
            if resp.status_code == 200:
                return BeautifulSoup(resp.text, "lxml")
            logger.warning("HTTP %s for %s", resp.status_code, url)
        except requests.RequestException as e:
            logger.error("Request failed: %s", e)
        return None

    def search_niche(self, keyword: str, max_pages: int = 3) -> list[MerchProduct]:
        """Search Amazon for Merch t-shirts in a given niche keyword."""
        products = []
        for page in range(1, max_pages + 1):
            url = (
                f"{self.BASE_URL}/s?k={quote_plus(keyword)}+t-shirt"
                f"&rh=n%3A12035955011&page={page}"  # node=Merch by Amazon
            )
            soup = self._get(url)
            if soup is None:
                break
            page_products = self._parse_search_page(soup, keyword)
            products.extend(page_products)
            logger.info("Page %d: found %d products for '%s'", page, len(page_products), keyword)
            if len(page_products) == 0:
                break
        return products

    def _parse_search_page(self, soup: BeautifulSoup, niche: str) -> list[MerchProduct]:
        products = []
        results = soup.select('[data-component-type="s-search-result"]')
        for item in results:
            try:
                product = self._parse_search_item(item, niche)
                if product:
                    products.append(product)
            except Exception as e:
                logger.debug("Parse error: %s", e)
        return products

    def _parse_search_item(self, item, niche: str) -> Optional[MerchProduct]:
        asin = item.get("data-asin", "")
        if not asin:
            return None

        title_el = item.select_one("h2 a span")
        title = title_el.get_text(strip=True) if title_el else ""

        brand_el = item.select_one(".a-size-base.a-color-secondary")
        brand = brand_el.get_text(strip=True).replace("by ", "") if brand_el else ""

        price_el = item.select_one(".a-price .a-offscreen")
        price = 0.0
        if price_el:
            price_text = re.sub(r"[^\d.]", "", price_el.get_text())
            price = float(price_text) if price_text else 0.0

        rating_el = item.select_one(".a-icon-alt")
        rating = 0.0
        if rating_el:
            m = re.search(r"([\d.]+) out of", rating_el.get_text())
            if m:
                rating = float(m.group(1))

        review_el = item.select_one('[aria-label*="stars"] + span, .s-underline-text')
        review_count = 0
        if review_el:
            rc_text = re.sub(r"[^\d]", "", review_el.get_text())
            review_count = int(rc_text) if rc_text else 0

        img_el = item.select_one(".s-image")
        image_url = img_el.get("src", "") if img_el else ""

        link_el = item.select_one("h2 a")
        product_url = ""
        if link_el:
            href = link_el.get("href", "")
            product_url = self.BASE_URL + href if href.startswith("/") else href

        # Skip products with too many reviews (high competition)
        if review_count > MAX_REVIEW_COUNT:
            return None

        # We don't have BSR from search page; fetch it from product page selectively
        bsr = self._get_bsr(asin)
        if bsr <= 0 or not (MIN_BSR <= bsr <= MAX_BSR):
            return None

        return MerchProduct(
            asin=asin,
            title=title,
            brand=brand,
            price=price,
            review_count=review_count,
            rating=rating,
            bsr=bsr,
            image_url=image_url,
            product_url=product_url,
            niche=niche,
        )

    def _get_bsr(self, asin: str) -> int:
        """Fetch BSR from the product detail page."""
        url = f"{self.BASE_URL}/dp/{asin}"
        soup = self._get(url)
        if soup is None:
            return -1
        # BSR appears in product details table
        bsr_el = soup.find(string=re.compile(r"Best Sellers Rank", re.I))
        if bsr_el:
            parent = bsr_el.find_parent()
            if parent:
                text = parent.get_text(" ", strip=True)
                m = re.search(r"#([\d,]+)", text)
                if m:
                    return int(m.group(1).replace(",", ""))
        return -1

    def get_product_detail(self, asin: str) -> Optional[dict]:
        """Return full image list and extra metadata from product page."""
        url = f"{self.BASE_URL}/dp/{asin}"
        soup = self._get(url)
        if soup is None:
            return None

        images = []
        # Main high-res image
        main_img = soup.select_one("#landingImage, #imgBlkFront")
        if main_img:
            src = main_img.get("data-old-hires") or main_img.get("src", "")
            if src:
                images.append(src)

        # Thumbnail strip
        for thumb in soup.select("#altImages .a-button-thumbnail img"):
            src = thumb.get("src", "")
            # Convert thumbnail URL to hi-res
            hi = re.sub(r"\._[A-Z0-9_,]+_\.", ".", src)
            if hi and hi not in images:
                images.append(hi)

        description_el = soup.select_one("#productDescription p, #productDescription")
        description = description_el.get_text(" ", strip=True) if description_el else ""

        return {"asin": asin, "images": images, "description": description}

    def find_opportunities(
        self, keywords: list[str], max_pages: int = 2, top_n: int = 20
    ) -> list[MerchProduct]:
        """Search multiple keywords and return top opportunities sorted by score."""
        all_products: dict[str, MerchProduct] = {}
        for kw in keywords:
            logger.info("Researching niche: %s", kw)
            products = self.search_niche(kw, max_pages=max_pages)
            for p in products:
                if p.asin not in all_products:
                    all_products[p.asin] = p

        ranked = sorted(all_products.values(), key=lambda x: x.opportunity_score, reverse=True)
        return ranked[:top_n]
