"""
Automate uploading designs to Amazon Merch on Demand via Playwright.

Flow:
  1. Log in to merch.amazon.com
  2. Navigate to "Add a Product"
  3. Select product type (T-Shirt, etc.)
  4. Upload artwork PNG
  5. Fill in title, brand, bullets, description, price, colours
  6. Submit for review

Run `playwright install chromium` once before first use.
"""

import asyncio
import logging
import time
from pathlib import Path
from typing import Optional

from config import AMAZON_EMAIL, AMAZON_PASSWORD

logger = logging.getLogger(__name__)

MERCH_URL = "https://merch.amazon.com"
LOGIN_URL = "https://www.amazon.com/ap/signin"


class MerchUploader:
    def __init__(self, headless: bool = False, slow_mo: int = 150):
        self.headless = headless
        self.slow_mo = slow_mo
        self._browser = None
        self._page = None

    # ------------------------------------------------------------------
    # Context manager support
    # ------------------------------------------------------------------

    async def __aenter__(self):
        from playwright.async_api import async_playwright
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=self.headless, slow_mo=self.slow_mo
        )
        context = await self._browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        self._page = await context.new_page()
        return self

    async def __aexit__(self, *args):
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    async def login(self, email: str = "", password: str = "") -> bool:
        email = email or AMAZON_EMAIL
        password = password or AMAZON_PASSWORD
        if not email or not password:
            raise ValueError("Amazon email/password not configured — set AMAZON_EMAIL and AMAZON_PASSWORD in .env")

        page = self._page
        logger.info("Navigating to Merch by Amazon…")
        await page.goto(MERCH_URL, wait_until="domcontentloaded")

        # If already redirected to sign-in
        if "signin" in page.url or "ap/signin" in page.url:
            await self._do_login(email, password)
        elif await page.query_selector("#nav-link-accountList"):
            # Already logged in
            logger.info("Already logged in (cookie session)")
        else:
            # Navigate explicitly to sign in
            await page.goto(
                f"{LOGIN_URL}?openid.return_to={MERCH_URL}",
                wait_until="domcontentloaded",
            )
            await self._do_login(email, password)

        # Wait for Merch dashboard
        try:
            await page.wait_for_url("*merch.amazon.com*", timeout=20_000)
            logger.info("Logged in successfully")
            return True
        except Exception:
            logger.error("Login may have failed — check for CAPTCHA or 2FA")
            return False

    async def _do_login(self, email: str, password: str) -> None:
        page = self._page
        await page.fill("#ap_email", email)
        await page.click("#continue")
        await page.wait_for_selector("#ap_password", timeout=10_000)
        await page.fill("#ap_password", password)
        await page.click("#signInSubmit")
        # Handle OTP if present
        try:
            await page.wait_for_selector("#auth-mfa-otpcode", timeout=8_000)
            otp = input("Enter your Amazon OTP code: ").strip()
            await page.fill("#auth-mfa-otpcode", otp)
            await page.click("#auth-signin-button")
        except Exception:
            pass  # No OTP required

    # ------------------------------------------------------------------
    # Upload a single design
    # ------------------------------------------------------------------

    async def upload_design(
        self,
        image_path: Path,
        listing: dict,
        product_type: str = "Standard T-Shirt",
        fit_type: str = "Unisex",
        colors: list[str] = None,
        price_usd: float = 19.99,
        marketplace: str = "US",
    ) -> bool:
        """
        Upload one design. Returns True on success.

        listing keys: title, brand, bullet_1–5, description
        """
        page = self._page
        colors = colors or ["Black", "Navy", "White"]

        logger.info("Starting upload for: %s", listing.get("title", "")[:50])

        # Go to create product page
        await page.goto(f"{MERCH_URL}/content-manager/upload", wait_until="domcontentloaded")
        await page.wait_for_load_state("networkidle")

        # ---- Step 1: Upload artwork ----
        await self._upload_artwork(image_path)

        # ---- Step 2: Select product type / fit ----
        await self._select_product_type(product_type, fit_type)

        # ---- Step 3: Select colours ----
        await self._select_colors(colors)

        # ---- Step 4: Fill metadata ----
        await self._fill_metadata(listing, price_usd, marketplace)

        # ---- Step 5: Submit ----
        return await self._submit()

    async def _upload_artwork(self, image_path: Path) -> None:
        page = self._page
        logger.info("Uploading artwork: %s", image_path.name)

        upload_input = await page.query_selector('input[type="file"]')
        if upload_input is None:
            # Try clicking an upload button first
            upload_btn = await page.query_selector(
                'button:has-text("Upload"), [data-testid="upload-button"]'
            )
            if upload_btn:
                await upload_btn.click()
                await page.wait_for_selector('input[type="file"]', timeout=10_000)
                upload_input = await page.query_selector('input[type="file"]')

        if upload_input:
            await upload_input.set_input_files(str(image_path))
            # Wait for upload completion indicator
            await page.wait_for_selector(
                '[data-testid="upload-success"], .upload-complete, img.preview-image',
                timeout=60_000,
            )
            logger.info("Artwork uploaded")
        else:
            logger.warning("Could not find file upload input — page structure may have changed")

    async def _select_product_type(self, product_type: str, fit_type: str) -> None:
        page = self._page
        try:
            # Product type dropdown
            pt_sel = await page.query_selector('select[name="productType"], [data-testid="product-type"]')
            if pt_sel:
                await pt_sel.select_option(label=product_type)

            # Fit type
            ft_sel = await page.query_selector('select[name="fitType"], [data-testid="fit-type"]')
            if ft_sel:
                await ft_sel.select_option(label=fit_type)
        except Exception as e:
            logger.debug("product_type/fit_type selection: %s", e)

    async def _select_colors(self, colors: list[str]) -> None:
        page = self._page
        for color in colors:
            try:
                # Colour checkboxes typically have a label matching the colour name
                checkbox = await page.query_selector(
                    f'input[type="checkbox"][value="{color}"], '
                    f'label:has-text("{color}") input[type="checkbox"]'
                )
                if checkbox and not await checkbox.is_checked():
                    await checkbox.check()
            except Exception as e:
                logger.debug("Colour '%s' selection: %s", color, e)

    async def _fill_metadata(self, listing: dict, price_usd: float, marketplace: str) -> None:
        page = self._page
        field_map = {
            'input[name="title"], [data-testid="title-input"]': listing.get("title", ""),
            'input[name="brandName"], [data-testid="brand-input"]': listing.get("brand", ""),
            'textarea[name="bullet1"], [data-testid="bullet1"]': listing.get("bullet_1", ""),
            'textarea[name="bullet2"], [data-testid="bullet2"]': listing.get("bullet_2", ""),
            'textarea[name="bullet3"], [data-testid="bullet3"]': listing.get("bullet_3", ""),
            'textarea[name="bullet4"], [data-testid="bullet4"]': listing.get("bullet_4", ""),
            'textarea[name="bullet5"], [data-testid="bullet5"]': listing.get("bullet_5", ""),
            'textarea[name="description"], [data-testid="description"]': listing.get("description", ""),
        }
        for selector, value in field_map.items():
            if not value:
                continue
            try:
                el = await page.query_selector(selector)
                if el:
                    await el.triple_click()
                    await el.fill(value)
            except Exception as e:
                logger.debug("Fill '%s': %s", selector[:40], e)

        # Price
        try:
            price_field = await page.query_selector('input[name="price"], [data-testid="price-input"]')
            if price_field:
                await price_field.triple_click()
                await price_field.fill(str(price_usd))
        except Exception as e:
            logger.debug("Price fill: %s", e)

    async def _submit(self) -> bool:
        page = self._page
        try:
            submit_btn = await page.query_selector(
                'button[type="submit"]:has-text("Submit"), '
                'button:has-text("Submit for Review"), '
                '[data-testid="submit-button"]'
            )
            if submit_btn:
                await submit_btn.click()
                await page.wait_for_selector(
                    '[data-testid="success-message"], .submission-success, '
                    'h2:has-text("Success"), h2:has-text("Review")',
                    timeout=30_000,
                )
                logger.info("Design submitted for review")
                return True
        except Exception as e:
            logger.error("Submit failed: %s", e)
        return False

    # ------------------------------------------------------------------
    # Batch upload
    # ------------------------------------------------------------------

    async def upload_from_csv(self, csv_path: Path, dry_run: bool = False) -> dict:
        """
        Read a CSV produced by CSVExporter and upload each row.
        Returns {'success': n, 'failed': n, 'skipped': n}
        """
        import csv
        stats = {"success": 0, "failed": 0, "skipped": 0}

        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        logger.info("Uploading %d designs from %s (dry_run=%s)", len(rows), csv_path.name, dry_run)
        await self.login()

        for row in rows:
            image_path = Path(row["image_path"])
            if not image_path.exists():
                logger.warning("Image not found: %s — skipping", image_path)
                stats["skipped"] += 1
                continue

            listing = {k: row[k] for k in ["title", "brand", "description"] + [f"bullet_{i}" for i in range(1, 6)]}
            colors = [c.strip() for c in row.get("colors", "Black").split(",") if c.strip()]
            price = float(row.get("price_usd", 19.99))

            if dry_run:
                logger.info("[DRY RUN] Would upload: %s", listing["title"][:50])
                stats["success"] += 1
                continue

            ok = await self.upload_design(
                image_path=image_path,
                listing=listing,
                product_type=row.get("product_type", "Standard T-Shirt"),
                fit_type=row.get("fit_type", "Unisex"),
                colors=colors,
                price_usd=price,
                marketplace=row.get("marketplace", "US"),
            )
            if ok:
                stats["success"] += 1
            else:
                stats["failed"] += 1

            # Polite delay between uploads
            await asyncio.sleep(3)

        return stats


def upload_csv(csv_path: Path, headless: bool = True, dry_run: bool = False) -> dict:
    """Synchronous wrapper around MerchUploader.upload_from_csv."""
    async def _run():
        async with MerchUploader(headless=headless) as uploader:
            return await uploader.upload_from_csv(csv_path, dry_run=dry_run)
    return asyncio.run(_run())
