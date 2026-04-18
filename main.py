#!/usr/bin/env python3
"""
Amazon Merch on Demand Automation CLI
--------------------------------------
Commands:
  research   - Find low-competition niches on Amazon
  pipeline   - Run full pipeline: research → image → prompt → generate → listing → CSV
  upload     - Upload designs from a CSV to Amazon Merch on Demand
"""

import logging
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)


# ---------------------------------------------------------------------------
# research command
# ---------------------------------------------------------------------------

@click.command()
@click.argument("keywords", nargs=-1, required=True)
@click.option("--max-pages", default=2, show_default=True, help="Search pages per keyword")
@click.option("--top", default=20, show_default=True, help="Number of results to show")
@click.option("--proxy", default="", help="Optional HTTP proxy (http://host:port)")
def research(keywords, max_pages, top, proxy):
    """Find low-competition Amazon Merch niches.

    KEYWORDS: one or more niche keywords, e.g.  "funny cat" "hiking lover"
    """
    from src.research import AmazonResearcher

    researcher = AmazonResearcher(proxy=proxy or None)
    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), transient=True) as progress:
        progress.add_task("Researching niches…")
        products = researcher.find_opportunities(list(keywords), max_pages=max_pages, top_n=top)

    if not products:
        console.print("[yellow]No qualifying products found. Try different keywords or loosen BSR/review filters.[/yellow]")
        return

    table = Table(title=f"Top {len(products)} Opportunities", show_lines=True)
    table.add_column("ASIN", style="cyan", width=12)
    table.add_column("Title", style="white", max_width=40)
    table.add_column("Reviews", justify="right")
    table.add_column("BSR", justify="right")
    table.add_column("Score", justify="right", style="green")
    table.add_column("Niche")

    for p in products:
        table.add_row(
            p.asin,
            p.title[:40],
            str(p.review_count),
            f"{p.bsr:,}",
            f"{p.opportunity_score:.1f}",
            p.niche,
        )

    console.print(table)
    console.print(f"\n[bold green]Found {len(products)} opportunities.[/bold green]")


# ---------------------------------------------------------------------------
# pipeline command
# ---------------------------------------------------------------------------

@click.command()
@click.argument("keywords", nargs=-1, required=False)
@click.option("--asins", default="", help="Comma-separated ASINs to process directly (skip research)")
@click.option("--max-pages", default=2, show_default=True)
@click.option("--top", default=10, show_default=True)
@click.option("--proxy", default="", help="Optional HTTP proxy")
@click.option("--brand", default="", help="Brand name override")
@click.option("--price", default=19.99, show_default=True, help="Listing price USD")
@click.option("--colors", default="Black,Navy,White", show_default=True, help="Comma-separated colours")
@click.option("--fit", default="Unisex", show_default=True, help="Fit type")
@click.option("--csv-out", default="", help="Output CSV path (auto-generated if omitted)")
def pipeline(keywords, asins, max_pages, top, proxy, brand, price, colors, fit, csv_out):
    """Run the full automation pipeline.

    Steps: research → download image → extract design → generate prompt →
           generate new design image → write listing → export CSV
    """
    from src.research import AmazonResearcher, MerchProduct
    from src.image_extractor import extract_design, save_design
    from src.prompt_generator import generate_prompt_from_image, enhance_prompt_for_merch
    from src.image_generator import generate_design
    from src.listing_generator import generate_listing, validate_listing
    from src.csv_exporter import CSVExporter

    csv_path = Path(csv_out) if csv_out else None
    exporter = CSVExporter(output_path=csv_path)
    color_list = [c.strip() for c in colors.split(",") if c.strip()]

    # ---- Gather products ----
    products: list[MerchProduct] = []
    if asins:
        for asin in asins.split(","):
            asin = asin.strip()
            if asin:
                products.append(MerchProduct(
                    asin=asin, title="", brand="", price=0, review_count=0,
                    rating=0, bsr=0, image_url="", product_url="",
                ))
    elif keywords:
        console.print("[bold]Step 1: Researching niches…[/bold]")
        researcher = AmazonResearcher(proxy=proxy or None)
        products = researcher.find_opportunities(list(keywords), max_pages=max_pages, top_n=top)
        if not products:
            console.print("[red]No qualifying products found.[/red]")
            return
        console.print(f"  Found {len(products)} opportunities")
    else:
        console.print("[red]Provide KEYWORDS or --asins.[/red]")
        sys.exit(1)

    # ---- Process each product ----
    for i, product in enumerate(products, 1):
        console.rule(f"[bold cyan]Design {i}/{len(products)}: {product.asin}[/bold cyan]")

        # Fetch image URL if not populated (direct ASIN mode)
        if not product.image_url:
            researcher = AmazonResearcher(proxy=proxy or None)
            detail = researcher.get_product_detail(product.asin)
            if detail and detail.get("images"):
                product.image_url = detail["images"][0]
            else:
                console.print(f"  [red]Could not get image for {product.asin} — skipping[/red]")
                continue

        # Step 2: Extract design
        console.print("  [bold]Step 2:[/bold] Extracting design from product image…")
        design_img = extract_design(product.image_url, product.asin)
        if design_img is None:
            console.print(f"  [red]Image extraction failed for {product.asin} — skipping[/red]")
            continue

        # Step 3: Generate image prompt via Claude vision
        console.print("  [bold]Step 3:[/bold] Generating prompt via Claude vision…")
        prompt_data = generate_prompt_from_image(design_img, extra_context=product.niche)
        image_prompt = enhance_prompt_for_merch(prompt_data.get("image_prompt", ""))
        niche_desc = prompt_data.get("niche_description", product.niche)
        console.print(f"  Niche: {niche_desc[:80]}")

        # Step 4: Generate new design image
        console.print("  [bold]Step 4:[/bold] Generating new design image…")
        merch_image_path = generate_design(image_prompt, asin_ref=product.asin)
        if merch_image_path is None:
            console.print(f"  [red]Image generation failed for {product.asin} — skipping[/red]")
            continue
        console.print(f"  Saved: {merch_image_path}")

        # Step 5: Generate listing copy
        console.print("  [bold]Step 5:[/bold] Generating listing copy…")
        listing = generate_listing(
            niche_description=niche_desc,
            style_tags=prompt_data.get("style_tags", []),
            detected_text=prompt_data.get("detected_text", ""),
            brand_override=brand,
        )
        warnings = validate_listing(listing)
        if warnings:
            console.print(f"  [yellow]Warnings: {', '.join(warnings)}[/yellow]")
        console.print(f"  Title: [green]{listing.get('title', '')}[/green]")

        # Step 6: Add to CSV
        exporter.add(
            asin_ref=product.asin,
            image_path=merch_image_path,
            listing=listing,
            colors=colors,
            price_usd=price,
            fit_type=fit,
            source_asin=product.asin,
            niche=product.niche,
            opportunity_score=product.opportunity_score,
        )

    # Save CSV
    if len(exporter) > 0:
        saved_csv = exporter.save()
        console.print(f"\n[bold green]Pipeline complete! CSV saved:[/bold green] {saved_csv}")
        console.print(f"  {len(exporter)} designs ready for review/upload.")
    else:
        console.print("[yellow]No designs were successfully processed.[/yellow]")


# ---------------------------------------------------------------------------
# upload command
# ---------------------------------------------------------------------------

@click.command()
@click.argument("csv_path", type=click.Path(exists=True, path_type=Path))
@click.option("--headless/--no-headless", default=True, show_default=True, help="Run browser headlessly")
@click.option("--dry-run", is_flag=True, help="Simulate upload without actually submitting")
def upload(csv_path, headless, dry_run):
    """Upload designs from CSV to Amazon Merch on Demand.

    CSV_PATH: path to the CSV produced by the pipeline command.
    """
    from src.amazon_uploader import upload_csv

    console.print(f"[bold]Uploading from:[/bold] {csv_path}")
    if dry_run:
        console.print("[yellow]DRY RUN — no designs will actually be submitted[/yellow]")

    stats = upload_csv(csv_path, headless=headless, dry_run=dry_run)
    console.print(
        f"\n[bold]Upload complete:[/bold] "
        f"[green]{stats['success']} succeeded[/green], "
        f"[red]{stats['failed']} failed[/red], "
        f"[yellow]{stats['skipped']} skipped[/yellow]"
    )


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------

@click.group()
def cli():
    """Amazon Merch on Demand Automation Tool"""


cli.add_command(research)
cli.add_command(pipeline)
cli.add_command(upload)

if __name__ == "__main__":
    cli()
