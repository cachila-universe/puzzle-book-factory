# Puzzle Book Factory

An automated pipeline for generating KDP-compliant puzzle books at scale. Define a book spec, run one command, and receive a print-ready PDF with cover — ready to upload to Amazon KDP.

---

## Features

- **Automated Pipeline** — End-to-end book generation from a single CLI command or YAML spec file; no manual layout work required.
- **Puzzle Generators** — Built-in generators for word searches, crosswords, sudoku, mazes, and more, with configurable difficulty levels.
- **KDP Compliance** — Output PDFs meet Amazon KDP trim sizes, bleed, margin, and resolution requirements out of the box.
- **Cover System** — Automatic front/back/spine cover generation with customisable backgrounds, fonts, and colour schemes.
- **Metadata Engine** — Generates book titles, subtitles, keywords, and descriptions suitable for KDP listing pages.
- **Daily Limiter** — Built-in throttle to cap daily book-generation runs, keeping your publishing cadence manageable and avoiding KDP flags.

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/your-org/puzzle-book-factory.git
cd puzzle-book-factory
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and set AUTHOR_NAME, PUBLISHING_NAME, etc.
```

### 3. Generate your first book

```bash
puzzle-book generate --type wordsearch --difficulty medium --output output/
```

---

## CLI Usage

```bash
# Generate a single puzzle book
puzzle-book generate --type <TYPE> [OPTIONS]

# Options:
#   --type          Puzzle type: wordsearch, crossword, sudoku, maze
#   --difficulty    Difficulty level: easy, medium, hard
#   --count         Number of puzzles in the book (default: 50)
#   --title         Book title (auto-generated if omitted)
#   --output        Output directory (default: ./output)
#   --cover         Include auto-generated cover (default: true)
#   --config        Path to a YAML spec file

# Generate from a YAML spec file
puzzle-book generate --config specs/my_book.yaml

# Check how many books have been generated today
puzzle-book status

# List available puzzle types
puzzle-book list-types
```

### Example YAML spec (`specs/my_book.yaml`)

```yaml
type: wordsearch
difficulty: hard
count: 60
title: "Ultimate Word Search Challenge"
cover:
  background: forest
  accent_color: "#2d6a4f"
output: output/
```

---

## Project Structure

```
puzzle-book-factory/
├── src/
│   ├── cli.py               # Click-based CLI entry point
│   ├── pipeline.py          # Orchestration: ties all stages together
│   ├── generators/          # Puzzle generation modules
│   │   ├── wordsearch.py
│   │   ├── crossword.py
│   │   ├── sudoku.py
│   │   └── maze.py
│   ├── layout/              # PDF layout and KDP formatting
│   │   ├── page.py
│   │   └── kdp.py
│   ├── cover/               # Cover generation
│   │   └── cover.py
│   ├── metadata/            # Title / keyword / description engine
│   │   └── metadata.py
│   └── utils/               # Shared helpers and daily limiter
│       ├── limiter.py
│       └── helpers.py
├── assets/
│   ├── fonts/               # Custom fonts (.ttf / .otf)
│   ├── backgrounds/         # Cover background images
│   └── templates/           # YAML book spec templates
├── data/                    # Runtime logs and state (git-ignored)
├── output/                  # Generated PDFs (git-ignored)
├── tests/                   # Pytest test suite
├── specs/                   # Example YAML book specs
├── .env.example
├── requirements.txt
├── setup.py
└── README.md
```

---

## Requirements

- Python 3.10 or later
- Dependencies listed in `requirements.txt` (installed via `pip install -r requirements.txt`)

Key libraries:

| Library | Purpose |
|---------|---------|
| `reportlab` | PDF generation and layout |
| `Pillow` | Image processing for covers |
| `click` | CLI framework |
| `PyYAML` | YAML spec file parsing |
| `python-dotenv` | `.env` configuration loading |

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.