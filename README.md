# Amazon Merch on Demand Automation

End-to-end pipeline — **100% free**: research low-competition niches → extract designs → generate new artwork → write optimised listings → upload to Amazon Merch.

## Free AI Stack

| Task | Default (free) | Alternative (free) |
|------|---------------|-------------------|
| Vision (prompt from image) | Ollama + LLaVA (local) | Google Gemini free tier |
| Listing copy | Ollama + Llama 3 (local) | Google Gemini free tier |
| Image generation | Pollinations.ai (no key) | Hugging Face free API |
| Browser automation | Playwright (open source) | — |

**Zero API costs.** No credit card required for any component.

---

## Setup

### 1. Pull Ollama models
```bash
ollama pull llava     # vision model for design analysis (~4 GB)
ollama pull llama3    # text model for listing copy (~4 GB)
```

### 2. Install Python dependencies
```bash
pip install -r requirements.txt
playwright install chromium
```

### 3. Configure
```bash
cp .env.example .env
```
Open `.env` and fill in your Amazon login — everything else works out of the box:
```
AMAZON_EMAIL=you@example.com
AMAZON_PASSWORD=your_password
```

### 4. Optional: Google Gemini instead of Ollama (no GPU needed)
Get a **free** API key at https://aistudio.google.com (no credit card), then in `.env`:
```
LLM_BACKEND=gemini
GEMINI_API_KEY=AIza...
```

---

## Usage

### Research niches
```bash
python main.py research "funny dog" "hiking lover" "nurse life" --top 20
```

### Full pipeline (research → image → listing → CSV)
```bash
python main.py pipeline "funny cat" "coffee lover" --top 10 --brand "My Brand"
```

### Process specific ASINs directly
```bash
python main.py pipeline --asins "B0EXAMPLE1,B0EXAMPLE2" --brand "My Brand"
```

### Upload CSV to Amazon Merch
```bash
# Dry run first (no submissions)
python main.py upload output/csv/merch_designs_xxx.csv --dry-run

# Real upload (headless)
python main.py upload output/csv/merch_designs_xxx.csv

# Watch the browser
python main.py upload output/csv/merch_designs_xxx.csv --no-headless
```

---

## Pipeline Steps

| Step | Module | What it does |
|------|--------|-------------|
| 1 | `research.py` | Scrapes Amazon for t-shirts with low reviews & good BSR |
| 2 | `image_extractor.py` | Downloads image, removes background, crops to design |
| 3 | `prompt_generator.py` | Ollama LLaVA / Gemini vision → image generation prompt |
| 4 | `image_generator.py` | Pollinations.ai / HuggingFace → 4500×5400 transparent PNG |
| 5 | `listing_generator.py` | Ollama Llama 3 / Gemini → title, brand, 5 bullets, description |
| 6 | `csv_exporter.py` | Exports all data to timestamped CSV |
| 7 | `amazon_uploader.py` | Playwright automates upload to merch.amazon.com |

## Amazon Merch Image Specs (enforced automatically)
- **Size:** 4500 × 5400 px
- **DPI:** 300
- **Format:** PNG with transparent background
- **Max size:** 25 MB
