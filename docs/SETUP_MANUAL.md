# Setup Manual

## System Requirements

Before installing Puzzle Book Factory, ensure your system meets these requirements:

- **Operating System:** Windows 10/11, macOS 12+, or Ubuntu/Debian Linux 20.04+
- **Python:** 3.10 or higher (3.11+ recommended)
- **RAM:** 4 GB minimum, 8 GB recommended (Ollama requires headroom for LLM inference)
- **Disk Space:** 10 GB free (5 GB for Ollama models, remainder for output files)
- **Internet:** Required for initial model download; subsequent runs work offline

---

## 1. Install Ollama (AI Metadata Generation)

Ollama is optional but recommended. Without it the factory uses built-in fallback templates for titles, descriptions, and keyword suggestions. Ollama never touches puzzle logic — all grid generation is purely algorithmic.

### Windows
1. Download the installer from <https://ollama.com/download/windows>.
2. Run the `.exe` and follow the installation wizard.
3. Open a new Command Prompt and verify: `ollama --version`
4. Pull the default model: `ollama pull llama3`

### macOS
```bash
# Using the official installer (recommended)
curl -fsSL https://ollama.com/install.sh | sh

# Or via Homebrew
brew install ollama

# Pull the model
ollama pull llama3
```

### Linux (Ubuntu/Debian)
```bash
curl -fsSL https://ollama.com/install.sh | sh
sudo systemctl enable ollama
sudo systemctl start ollama
ollama pull llama3
```

Verify Ollama is running:
```bash
curl http://localhost:11434/api/tags
```
You should see a JSON response listing available models.

---

## 2. Python Environment Setup

### Clone the repository
```bash
git clone https://github.com/your-org/puzzle-book-factory.git
cd puzzle-book-factory
```

### Create a virtual environment
```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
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

## 3. Font Installation

The PDF builder uses the fonts that ship with ReportLab. For the best-looking covers, install the following free fonts system-wide:

| Font | Use | Download |
|------|-----|----------|
| Lato | Body text, puzzle grids | Google Fonts |
| Merriweather | Chapter headings | Google Fonts |
| Oswald | Cover titles | Google Fonts |

### Linux font installation
```bash
mkdir -p ~/.local/share/fonts
cp *.ttf ~/.local/share/fonts/
fc-cache -fv
```

### macOS font installation
Double-click each `.ttf` file and click **Install Font**.

### Windows font installation
Right-click each `.ttf` file and select **Install for all users**.

The factory falls back to Helvetica/Times (built-in ReportLab fonts) if custom fonts are unavailable.

---

## 4. Adding Landscape Photos for Covers

Personal photographs dramatically improve cover quality and require no attribution.

### Photo requirements
- **Resolution:** 300 DPI minimum (2550 × 3300 px for 8.5 × 11 inch trim)
- **Format:** JPEG or PNG
- **Orientation:** Portrait (taller than wide) for standard KDP trim sizes
- **Color space:** sRGB (CMYK will be converted automatically)

### Where to put photos
```
assets/
└── covers/
    └── backgrounds/
        ├── gardening_landscape.jpg
        ├── fishing_lake.jpg
        └── camping_forest.jpg
```

The file name prefix (before the first underscore) is matched to the niche. A photo named `gardening_spring_meadow.jpg` is automatically selected for the `gardening` niche.

---

## 5. Configuration Walkthrough

Open `config/settings.yaml`:

```yaml
ollama:
  host: "http://localhost:11434"
  model: "llama3"
  fallback: true          # Use templates if Ollama is unavailable

publishing:
  daily_limit: 2          # Soft limit — triggers a warning
  hard_limit: 3           # Hard limit — blocks publishing for the day

output:
  base_dir: "output"      # Root directory for generated books
  keep_temp: false        # Delete temp files after PDF creation

pdf:
  trim_size: [8.5, 11.0]  # KDP standard trim (inches)
  puzzles_per_book: 50    # Target puzzle count
```

Edit `config/niches.yaml` to add or modify supported niches. Each niche entry defines the theme words, cover style, and category suggestions used during generation.

---

## 6. Running Your First Book

```bash
# Activate the virtual environment first
source .venv/bin/activate   # macOS/Linux
# .venv\Scripts\activate    # Windows

# Generate a single word-search book on the gardening niche
python -m src.cli generate \
    --niche gardening \
    --type word_search \
    --count 30 \
    --output output/my_first_book
```

Output files appear in `output/my_first_book/`:
- `interior.pdf` — the puzzle pages for KDP upload
- `metadata.json` — KDP title, description, keywords
- `ai_disclosure.txt` — required KDP disclosure text
- `cover_recommendation.md` — design tips for your cover

---

## 7. Troubleshooting

### "Ollama connection refused"
Ollama is not running. Start it:
```bash
ollama serve          # Linux/macOS foreground
# or
sudo systemctl start ollama   # Linux systemd
```
Set `fallback: true` in `config/settings.yaml` to continue without Ollama.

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
Try a different model: `ollama pull mistral` then set `model: "mistral"` in settings. The factory validates and re-tries with fallback templates on malformed responses.
