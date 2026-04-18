# Amazon Merch on Demand Automation

End-to-end pipeline: research low-competition niches → extract designs → generate new artwork → write optimised listings → upload to Amazon Merch.

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt
playwright install chromium

# 2. Configure API keys
cp .env.example .env
# Edit .env with your keys
```

## Usage

### Research niches
```bash
python main.py research "funny dog" "hiking lover" "nurse life" --top 20
```

### Full pipeline (research → image → listing → CSV)
```bash
python main.py pipeline "funny cat" "coffee lover" --top 10 --brand "My Brand" --price 21.99
```

### Process specific ASINs directly
```bash
python main.py pipeline --asins "B0EXAMPLE1,B0EXAMPLE2" --brand "My Brand"
```

### Upload CSV to Amazon Merch
```bash
python main.py upload output/csv/merch_designs_20260418_120000.csv
python main.py upload output/csv/merch_designs_20260418_120000.csv --dry-run   # test run
python main.py upload output/csv/merch_designs_20260418_120000.csv --no-headless  # see browser
```

## Pipeline Steps

| Step | Module | What it does |
|------|--------|-------------|
| 1 | `research.py` | Searches Amazon for t-shirts with low reviews & good BSR |
| 2 | `image_extractor.py` | Downloads product image, removes background, crops to design |
| 3 | `prompt_generator.py` | Sends design to Claude vision → image generation prompt |
| 4 | `image_generator.py` | DALL-E 3 or Stability AI → 4500×5400px transparent PNG |
| 5 | `listing_generator.py` | Claude writes title, brand, 5 bullets, description |
| 6 | `csv_exporter.py` | Exports all data to CSV |
| 7 | `amazon_uploader.py` | Playwright automates upload to merch.amazon.com |

## Amazon Merch Image Specs
- **Size:** 4500 × 5400 px
- **DPI:** 300
- **Format:** PNG, transparent background
- **Max size:** 25 MB

## API Keys Needed
- `ANTHROPIC_API_KEY` — Claude vision + listing copy
- `OPENAI_API_KEY` — DALL-E 3 (or `STABILITY_API_KEY` for Stability AI)
- Amazon email/password — for automated upload
