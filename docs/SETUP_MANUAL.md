# Setup Manual

## System Requirements

Before installing Puzzle Book Factory, ensure your system meets these requirements:

-   **Operating System:** Windows 10/11 or macOS 12+
-   **Python:** 3.10 or higher (3.11+ recommended)
-   **RAM:** 4 GB minimum, 8 GB recommended (Ollama requires headroom for LLM inference)
-   **Disk Space:** 10 GB free (5 GB for Ollama models, remainder for output files)
-   **Internet:** Required for initial model download; subsequent runs work offline

---

## 1. Ollama Setup (AI Metadata Generation)

Ollama is optional but recommended. Without it the factory uses built-in fallback templates for titles, descriptions, and keyword suggestions. Ollama never touches puzzle logic — all grid generation is purely algorithmic.

### macOS (existing install)

If you already have Ollama installed, skip straight to starting the server:

```bash
# Confirm Ollama is on your PATHwhich ollama          # should print e.g. /usr/local/bin/ollama or /opt/homebrew/bin/ollamaollama --version      # confirm it responds
```

If the command is not found, your shell may not have the right PATH. Try:

```bash
# Homebrew (Apple Silicon)export PATH="/opt/homebrew/bin:$PATH"# Homebrew (Intel)export PATH="/usr/local/bin:$PATH"# Official .app installer puts the CLI hereexport PATH="/usr/local/bin:$PATH"
```

Add the relevant line to your `~/.zshrc` to make it permanent.

**Start the Ollama server:**

```bash
ollama serve        # runs in the foreground; open a new tab for subsequent commands
```

Or launch the **Ollama** app from your Applications folder — it starts the server automatically.

**Check what models you already have:**

```bash
ollama list
```

You need at least `llama3` (used for metadata and word lists). Pull it only if it is not already listed:

```bash
ollama pull llama3          # ~4 GB download, skip if already present
```

The factory also uses `mistral` for niche analysis. Pull it if available disk space allows:

```bash
ollama pull mistral         # ~4 GB download, optional (llama3 is used as fallback)
```

### macOS (fresh install)

If Ollama is not yet installed:

```bash
# Via Homebrew (recommended)brew install ollama# Or via the official installercurl -fsSL https://ollama.com/install.sh | shollama pull llama3
```

### Windows

1.  Download the installer from [https://ollama.com/download/windows](https://ollama.com/download/windows).
2.  Run the `.exe` and follow the installation wizard.
3.  Open a new Command Prompt and verify: `ollama --version`
4.  Pull the default model: `ollama pull llama3`

**Verify Ollama is running:**

```bash
curl http://localhost:11434/api/tags
```

You should see a JSON response listing your available models. If you get `Connection refused`, run `ollama serve` (or start the Ollama app on macOS) and retry.

---

## 2. Python Environment Setup

### Clone the repository

```bash
git clone https://github.com/your-org/puzzle-book-factory.gitcd puzzle-book-factory
```

### Create a virtual environment

```bash
# Windowspython -m venv .venv.venvScriptsactivate# macOSpython3 -m venv .venvsource .venv/bin/activate
```

### Install dependencies

```bash
pip install -r requirements.txt
```

### Verify the installation

```bash
python -m pytest tests/ -q
```

All tests should pass (or be skipped) before you proceed.

---

## 3. Font Setup

The factory ships with three Google Fonts families already placed in `assets/fonts/`:

Folder

Font

Used for

`Lato/`

Lato

Body text, puzzle grids, author name

`Merriweather/`

Merriweather

Chapter headings

`Oswald/`

Oswald

Cover titles (bold weight)

**No action required — the fonts are already there.** The cover generator loads them automatically from `assets/fonts/` at runtime.

The actual files used per style:

Style role

File loaded

Regular / body

`assets/fonts/Lato/Lato-Regular.ttf`

Bold / title

`assets/fonts/Oswald/static/Oswald-Bold.ttf`

Italic / author

`assets/fonts/Lato/Lato-Italic.ttf`

If those specific files are not found, the code falls back automatically by scanning all `.ttf` files in `assets/fonts/` recursively, then falls back to system fonts (Helvetica on macOS, Arial on Windows).

### Optional: install fonts system-wide

Installing the fonts system-wide lets PDF viewers and Canva render them correctly when you open the output files.

#### macOS

Open Finder, navigate to `assets/fonts/`, then for each sub-folder (Lato, Merriweather, Oswald) double-click the `.ttf` files you want and click **Install Font** in Font Book.

#### Windows

In Explorer, navigate into each font sub-folder, select all `.ttf` files, right-click, and choose **Install for all users**.

---

## 4. AI-Generated Cover Backgrounds (Stable Diffusion XL)

Cover backgrounds are generated locally using **Stable Diffusion XL (SDXL)** via the Hugging Face `diffusers` library. This runs entirely on your Mac — no cloud APIs, no subscriptions, no attribution needed. The generated images are yours to use commercially.

### Requirements

-   **Disk space:** ~7 GB for the SDXL model (downloaded once)
-   **RAM:** 8 GB minimum (16 GB recommended for faster generation)
-   **Apple Silicon:** M1 or later — uses the Metal (MPS) backend for GPU acceleration

### Install the image generation dependencies

```bash
source .venv/bin/activatepip install diffusers transformers accelerate safetensors
```

### Download the SDXL model (one-time)

The model downloads automatically on first use, but you can pre-fetch it:

```bash
python -c "from diffusers import StableDiffusionXLPipeline; StableDiffusionXLPipeline.from_pretrained('stabilityai/stable-diffusion-xl-base-1.0')"
```

This caches the model in `~/.cache/huggingface/` (~7 GB). Subsequent runs load from cache instantly.

### How it works

When generating a book, the factory builds a cover prompt from the niche and puzzle type (e.g. *"Serene garden landscape with soft morning light, watercolor style, no text, book cover background"*) and renders a 1024×1024 image. The image is then:

1.  Upscaled to full KDP cover resolution (300 DPI)
2.  Colour-matched to the niche palette
3.  Overlaid with title, subtitle, and author text

Each book gets a unique background image by default — the factory varies the random seed per build so no two covers look alike. Generated backgrounds are saved to `assets/backgrounds/` for reference. Generation takes about 30–90 seconds on Apple Silicon and is completely free (no API calls, no fees).

### Configuration

In `config/settings.yaml`:

```yaml
covers:  dpi: 300  background_source: "sdxl"       # "sdxl" for AI generation, "gradient" for palette-only  sdxl_model: "stabilityai/stable-diffusion-xl-base-1.0"  sdxl_steps: 30                  # inference steps (20-50; higher = slower but sharper)  sdxl_guidance_scale: 7.5        # prompt adherence (5-12; 7.5 is a good default)  default_palette: "calm"  output_format: "PDF"
```

### Troubleshooting

**"MPS backend not available"** — Ensure you are on macOS 12.3+ with Apple Silicon. Intel Macs fall back to CPU (much slower but still works).

**Generation is slow** — Reduce `sdxl_steps` to 20 for faster drafts. Increase to 40-50 for final print quality.

**Out of memory** — Close other large applications. SDXL needs ~6 GB of unified memory during generation.

---

## 5. Configuration Walkthrough

Open `config/settings.yaml`:

```yaml
ollama:  host: "http://localhost:11434"  metadata_model: "llama3"    # model for title/description/keywords  wordlist_model: "llama3"    # model for word list expansion  niche_model: "mistral"      # model for niche analysis (falls back to llama3)  fallback_to_templates: true # Use built-in templates if Ollama is unavailable  timeout: 120                # seconds to wait for a responsecovers:  dpi: 300  background_source: "sdxl"          # "sdxl" for AI generation, "gradient" for palette-only  sdxl_model: "stabilityai/stable-diffusion-xl-base-1.0"  sdxl_steps: 30                      # 20-50; higher = slower but sharper  sdxl_guidance_scale: 7.5            # 5-12; prompt adherence strength  default_palette: "calm"  output_format: "PDF"                # PDF or PNGpublishing:  daily_limit: 2          # Soft limit — triggers a warning  hard_limit: 3           # Hard limit — blocks publishing for the dayoutput:  base_dir: "output"      # Root directory for generated books  keep_temp: false        # Delete temp files after PDF creationpdf:  trim_size: [8.5, 11.0]  # KDP standard trim (inches)  puzzles_per_book: 50    # Target puzzle count
```

Edit `config/niches.yaml` to add or modify supported niches. Each niche entry defines the theme words, cover style, and category suggestions used during generation.

---

## 6. Running Your First Book

```bash
# Activate the virtual environment firstsource .venv/bin/activate   # macOS# .venvScriptsactivate    # Windows# Generate a single word-search book on the gardening nichepython -m src.cli generate     --niche gardening     --type word_search     --count 30     --output output/my_first_book
```

Output files appear in `output/my_first_book/`:

-   `interior.pdf` — the puzzle pages for KDP upload
-   `metadata.json` — KDP title, description, keywords
-   `ai_disclosure.txt` — required KDP disclosure text
-   `cover_recommendation.md` — design tips for your cover

---

## 7. Verification & Auto-Fix System

Every generated book can be verified and automatically repaired before upload. The system works for **single books** and **bulk clusters**.

### Overview

The verification system runs **10 checks** on each book, flags issues by severity, and auto-repairs what it can. It is accessible from the Dashboard or programmatically.

### The 10 Verification Checks

| # | Check | What It Detects | Severity |
|---|-------|----------------|----------|
| 1 | **Banned Words** | Trademarked terms, prohibited words, flagged phrases in title, description, and keywords | CRITICAL |
| 2 | **Metadata Quality** | Empty/too-long title or description, missing AI disclosure, too few keywords, keywords over 255 chars, price out of KDP range ($0.99–$250), misleading claims ("bestseller", "#1") | CRITICAL / WARNING |
| 3 | **Spelling** | Repeated words ("the the"), double spaces, mismatched parentheses/brackets in title and description | WARNING |
| 4 | **Niche Relevance** | Title, description, or keywords that don't mention the target niche — content may be off-topic | WARNING |
| 5 | **File Integrity** | Missing `interior.pdf`, `cover.pdf`, `kdp_upload_ready/` directory, or required files (title.txt, description.txt, keywords.txt, etc.); interior PDF under 10 KB; missing safety guide | CRITICAL / WARNING |
| 6 | **Cover Quality** | Cover PDF over 40 MB, missing cover PNG preview | WARNING / INFO |
| 7 | **Description Quality** | ALL-CAPS abuse, forbidden HTML tags (only `<b>`, `<i>`, `<br>`, `<p>`, `<h4>`–`<h6>` allowed per KDP) | WARNING |
| 8 | **Puzzle Correctness** | Type-specific structural verification of every puzzle (see below) | CRITICAL / WARNING |
| 9 | **AI Review** | (Requires Ollama) LLM-powered review of title, description, and keywords for quality, accuracy, and market appeal | WARNING / INFO |

### Puzzle Correctness — Per-Type Checks

**Word Search:**
- Every word in the answer key must match the actual letters at its grid coordinates
- Out-of-bounds coordinates are caught
- Missing or empty grids are flagged
- Fewer than 5 words placed triggers a quality warning

**Crossword:**
- Zero clues is CRITICAL
- Solution/grid consistency — letters in solution must not sit on black squares
- Placeholder clues (e.g., "Clue for NURSE") are flagged as warnings
- Sparse puzzles (< 3 clues) trigger a warning

**Sudoku (standard, window, star):**
- Each row, column, and 3×3 box must have unique values
- Solution must be complete (no zeros or blanks)
- Puzzle grid values must match corresponding solution cells
- Minimum empty cells checked to ensure the puzzle is actually a puzzle

**Samurai Sudoku:**
- All 5 sub-grids are individually validated as standard sudoku

**Maze:**
- Entrance and exit must be open (not walls) and within bounds
- Solution path must exist (empty path = unsolvable)
- Every step in the solution must be adjacent to the previous step
- No step may pass through a wall
- Stats-level check: if any mazes in the batch are unsolvable, it's CRITICAL

**Combo (mixed types):**
- Each sub-puzzle is dispatched to its type-specific verifier
- All the above checks apply per sub-puzzle based on its `_puzzle_type` field

### Auto-Repair Capabilities

The repair engine can automatically fix these issues:

| Issue | Repair Action |
|-------|--------------|
| Banned word in title/description/keywords | Word or phrase removed |
| Title or description over KDP limits | Truncated at word boundary |
| Misleading claims ("bestseller", "#1") | Claim phrase removed |
| Double spaces | Collapsed to single space |
| Repeated words ("the the") | Duplicate removed |
| Keyword over 255 characters | Truncated at word boundary |
| Missing safety guide | Auto-generated `safety_guide.txt` |

Issues that **cannot** be auto-repaired (marked as unfixable):
- Puzzle correctness errors (require regeneration)
- Missing interior/cover PDFs
- AI review suggestions

### Single Book: Verify & Fix

From the **Dashboard**, navigate to the book detail page or the Review Queue.

**Full Verify** (Verify button):
1. Runs all 10 checks including AI Review (requires Ollama)
2. Auto-repairs what it can across up to 3 rounds
3. Saves `review_report.json` in the book's `kdp_upload_ready/` folder
4. Displays all flags with severity badges, repair history, and AI notes

**Quick Fix** (Fix button):
1. Runs all checks **except** AI Review (no Ollama needed)
2. Auto-repairs fixable issues in a single pass
3. Saves the report — faster for batch workflows

**Regenerate Interior** (from book detail page):
- If puzzle correctness errors are found, use the Regenerate Interior button
- Rebuilds the interior PDF from the original build configuration
- Preserves the cover, metadata, and package structure
- Supports all puzzle types including combo books

### Bulk Cluster: Verify All & Fix All

When books are generated as a cluster (e.g., 5-book series), the cluster card on the Review Queue page shows **Verify All** and **Fix All** buttons.

**Verify All:**
1. Runs full verify + repair on **every book** in the cluster
2. Then runs **cross-book consistency checks**:
   - Duplicate titles across books in the cluster
   - Pricing inconsistency (all books should have the same price)
   - Niche inconsistency (all books should target the same niche)
   - Series name consistency (if series names are used)
   - Puzzle type coverage (reports which types are present)
   - Keyword diversity (flags if too many keywords are shared across books)
3. Saves `cluster_review.json` in the cluster directory
4. Shows per-book results and cluster-level flags

**Fix All:**
1. Runs quick fix (no Ollama) on every book in the cluster
2. Same cross-book checks as Verify All
3. Faster — ideal for routine pre-upload batch repair

### Build Warnings

During book generation, the system tracks **build warnings** — non-fatal issues that occurred during the build:
- Ollama fallbacks used (word list, metadata, crossword clues)
- Puzzle generation retries
- Font substitutions

These appear on the book detail page in a **Build Warnings** card and are saved in `build_log.json`.

### Programmatic Access

```python
from src.publishing.reviewer import BookReviewer

reviewer = BookReviewer(banned_words=["trademark1", "trademark2"])

# Single book — full verify
report = reviewer.review("/path/to/book", use_ollama=True)
print(report.passed)       # True if no CRITICAL flags
print(report.to_text())    # Human-readable summary

# Single book — verify + auto-repair (up to 3 rounds)
report, repair = reviewer.review_and_repair("/path/to/book", use_ollama=True, max_rounds=3)
print(repair.repairs_made) # Number of fixes applied

# Single book — quick fix (no Ollama)
report, repair = reviewer.fix_only("/path/to/book")

# Cluster — full verify + cross-book checks
cluster_report = reviewer.review_cluster(
    "/path/to/cluster",
    ["/path/to/book1", "/path/to/book2", "/path/to/book3"],
    use_ollama=True,
    max_rounds=3,
)
print(cluster_report.passed)        # True if all books pass + no cluster flags
print(cluster_report.cluster_flags) # Cross-book consistency issues
```

---

## 8. Troubleshooting

### "Ollama connection refused"

Ollama is installed but the server is not running. On macOS this is the most common cause — the server must be started explicitly each session unless you set it up as a login item.

```bash
# Option 1: start in the foreground (keep this terminal tab open)ollama serve# Option 2: launch the Ollama.app from Applications — it starts the server silentlyopen -a Ollama# Option 3: run as a background processnohup ollama serve > /tmp/ollama.log 2>&1 &
```

Then verify: `curl http://localhost:11434/api/tags`

Set `fallback_to_templates: true` in `config/settings.yaml` to let the factory continue without Ollama when it is unavailable.

### "ValueError: Could not place any words in the grid"

The word list contains only words longer than the grid size. Reduce minimum word length in the niche config, or increase `grid_size`.

### PDF looks blank

The output directory might lack write permission. Run:

```bash
chmod -R u+w output/
```

### Tests fail with import errors

Run `pip install -r requirements.txt` again inside the active virtual environment. Confirm the venv is activated (`which python` should point inside `.venv`).

### Ollama generates nonsense metadata

Try switching to a different model. Pull it first, then update `config/settings.yaml`:

```bash
ollama pull mistral
```

```yaml
# config/settings.yamlollama:  metadata_model: "mistral"  wordlist_model: "mistral"
```

The factory validates responses and automatically falls back to deterministic templates on malformed output.