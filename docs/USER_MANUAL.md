# User Manual

## Quick Start (5 Minutes)

After completing the setup, you can generate your first complete puzzle book in five minutes:

```bash
# 1. Activate your virtual environment
source .venv/bin/activate

# 2. Generate a word-search book
python -m src.cli generate \
    --niche gardening \
    --type word_search \
    --count 30

# 3. Find your files in output/
ls output/
```

That's it. The interior PDF, metadata, and disclosure files are ready.

---

## All CLI Commands

### `generate` — Create a single puzzle book

```
python -m src.cli generate [OPTIONS]

Options:
  --niche TEXT        Theme niche (e.g. gardening, fishing, camping)  [required]
  --type TEXT         Puzzle type: word_search | sudoku | maze | crossword  [required]
  --count INTEGER     Number of puzzles to include  [default: 50]
  --difficulty TEXT   easy | medium | hard  (sudoku only)  [default: medium]
  --grid-size INTEGER Grid size for word search  [default: 15]
  --output TEXT       Output directory path  [default: auto-generated]
  --seed INTEGER      Random seed for reproducible output
  --no-ollama         Skip Ollama and use fallback metadata templates
  --help              Show this message and exit.
```

**Examples:**
```bash
# Basic word search
python -m src.cli generate --niche fishing --type word_search

# Hard sudoku with custom output path
python -m src.cli generate --niche camping --type sudoku \
    --difficulty hard --output output/camping_hard_sudoku

# Reproducible book with seed
python -m src.cli generate --niche cooking --type word_search --seed 42
```

---

### `series` — Generate a themed series

```
python -m src.cli series [OPTIONS]

Options:
  --niche TEXT        Niche for the entire series  [required]
  --type TEXT         Puzzle type  [required]
  --volumes INTEGER   Number of volumes to create  [default: 3]
  --difficulty TEXT   Difficulty level  [default: medium]
  --output TEXT       Base output directory
  --help              Show this message and exit.
```

**Example:**
```bash
# Create a 5-volume gardening word-search series
python -m src.cli series \
    --niche gardening \
    --type word_search \
    --volumes 5 \
    --output output/gardening_series
```

Each volume is saved in a numbered subdirectory (`vol_1/`, `vol_2/`, …) with unique puzzle content but consistent branding.

---

### `batch` — Generate multiple books from a config file

```
python -m src.cli batch [OPTIONS]

Options:
  --config TEXT   Path to YAML batch configuration  [required]
  --output TEXT   Base output directory
  --dry-run       Show what would be generated without creating files
  --help          Show this message and exit.
```

**Example batch config (`batch.yaml`):**
```yaml
books:
  - niche: gardening
    type: word_search
    count: 40
  - niche: fishing
    type: sudoku
    difficulty: easy
    count: 50
  - niche: camping
    type: maze
    count: 30
```

```bash
python -m src.cli batch --config batch.yaml --output output/batch_run
```

---

### `status` — Check daily publish status

```bash
python -m src.cli status
```

Output shows today's publish count, remaining slots, and the 30-day history.

---

## Single Book Generation — Detailed Walkthrough

1. **Choose a niche.** Run `python -m src.cli list-niches` to see all built-in options.
2. **Choose a puzzle type.** `word_search`, `sudoku`, `maze`, or `crossword`.
3. **Generate:** `python -m src.cli generate --niche <niche> --type <type>`
4. **Review output files** in the generated directory.
5. **Open `metadata.json`** — review and lightly edit the title/description if needed.
6. **Open `interior.pdf`** in a PDF viewer to verify layout.
7. **Follow `cover_recommendation.md`** to design your cover in Canva or Photoshop.
8. **Upload to KDP** following the checklist in `docs/KDP_UPLOAD_CHECKLIST.md`.

---

## Series Generation

Series share a niche but produce unique puzzle grids per volume. Using a consistent visual brand across volumes helps readers recognise your books and encourages repeat purchases.

```bash
python -m src.cli series --niche nurses --type word_search --volumes 10
```

Each volume automatically increments the volume number in the title and subtitle. The metadata engine generates distinct descriptions for each volume to avoid duplicate-content flags.

---

## Batch Generation

Batch mode is the primary tool for scaling production. Schedule it with cron or Windows Task Scheduler to generate books overnight:

```bash
# Linux/macOS cron job — 9pm every weekday
0 21 * * 1-5 cd /path/to/puzzle-book-factory && \
    .venv/bin/python -m src.cli batch \
    --config config/weekly_batch.yaml \
    --output output/$(date +\%Y-\%m-\%d)
```

---

## Customising Niches

Edit `config/niches.yaml` to add a new niche:

```yaml
niches:
  yoga:
    display_name: "Yoga & Mindfulness"
    cover_style: "calm"
    categories:
      - "Health, Fitness & Dieting > Exercise & Fitness"
    word_bank_size: 60
    price_range: [4.99, 7.99]
```

Then add words to `src/generators/word_list.py` under `FALLBACK_WORD_BANKS`:

```python
"yoga": [
    "POSE", "BREATH", "FLOW", "BALANCE", "CHAKRA", "ASANA",
    ...
],
```

---

## Using Personal Photography

Drop a high-resolution photo into `assets/covers/backgrounds/` with the niche name as a prefix:

```
assets/covers/backgrounds/yoga_meditation_garden.jpg
```

The cover generator automatically picks it up. See `docs/COVER_GUIDE.md` for photo requirements and preparation tips.

---

## Reading Output Files

| File | Purpose |
|------|---------|
| `interior.pdf` | Upload this as the interior content in KDP |
| `metadata.json` | Title, subtitle, description, keywords, categories, price |
| `ai_disclosure.txt` | Copy the KDP text into your book description on KDP |
| `cover_recommendation.md` | Design guidance for your cover |
| `publish_log.json` | Audit trail of all generated books |

---

## KDP Upload Workflow

1. Log in to [kdp.amazon.com](https://kdp.amazon.com)
2. Click **+ Paperback**
3. Paste title/subtitle from `metadata.json`
4. Set language to English
5. Enter the 7 keywords from `metadata.json`
6. Select the 2 categories listed in `metadata.json`
7. Upload `interior.pdf` as the interior file
8. Upload your cover (or use KDP Cover Creator)
9. Paste the AI disclosure text from `ai_disclosure.txt` into the description
10. Set price as recommended in `metadata.json`
11. Click **Publish Your Paperback Book**

See `docs/KDP_UPLOAD_CHECKLIST.md` for the full step-by-step guide with screenshots.

---

## Daily Routine Recommendation

For consistent passive income growth, follow this daily routine:

| Time | Task | Duration |
|------|------|----------|
| 09:00 | Run batch generation for the day | 10 min |
| 09:30 | Review generated metadata and PDFs | 20 min |
| 10:00 | Upload 1-2 books to KDP | 20 min |
| 10:30 | Design covers for queued books | 30 min |
| 11:00 | Check sales dashboard | 10 min |
| As needed | Respond to any KDP review comments | 15 min |

**Weekly tasks:**
- Review sales data and identify top-performing niches
- Add new niche configurations
- Update word banks for underperforming niches
- Back up the `output/` directory and `data/publish_log.json`
