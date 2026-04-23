"""Regenerate covers for cluster_nurses_v1 with title-only spine (no author)."""
import json
import re
import shutil
import sys
from pathlib import Path

root = Path("/Users/thekelvinlachica/Documents/Github/Projects/puzzle-book-factory")
sys.path.insert(0, str(root))

from src.utils.helpers import load_settings
from src.covers.generator import CoverGenerator
from PIL import Image


def _pdf_page_count(pdf_path: Path) -> int:
    """Return PDF page count using pypdf, falling back to 120."""
    try:
        import pypdf
        r = pypdf.PdfReader(str(pdf_path))
        return len(r.pages)
    except Exception:
        return 120


cluster_dir = root / "output" / "review_queue" / "cluster_nurses_v1"
book_dirs = sorted([
    d for d in cluster_dir.iterdir()
    if d.is_dir() and (d / "kdp_upload_ready" / "build_log.json").exists()
])
print(f"Found {len(book_dirs)} books to regenerate")

settings = load_settings()
gen = CoverGenerator()

for bd in book_dirs:
    try:
        log  = json.loads((bd / "kdp_upload_ready" / "build_log.json").read_text())
        meta = json.loads((bd / "metadata.json").read_text()) if (bd / "metadata.json").exists() else {}

        # Reuse existing SDXL raw art — no new AI generation needed
        sdxl_raw = None
        raw_path = bd / "sdxl_raw.png"
        if raw_path.exists():
            sdxl_raw = Image.open(raw_path).convert("RGBA")

        title        = meta.get("title") or log.get("metadata_title") or log.get("variant_label", "")
        subtitle     = meta.get("subtitle", "")
        author       = settings.get("book_defaults", {}).get("author_name", "SharpMind Press")
        niche        = log.get("niche", "nurses")
        puzzle_type  = log.get("puzzle_type", "word_search")
        description  = meta.get("description", "")
        tier_color   = None   # let generator derive from puzzle_type
        badge_label  = None   # let generator derive from puzzle_type

        # Page count from interior PDF
        interior_pdf = bd / "interior.pdf"
        page_count = _pdf_page_count(interior_pdf) if interior_pdf.exists() else 120

        result = gen.generate(
            niche=niche,
            puzzle_type=puzzle_type,
            title=title,
            subtitle=subtitle,
            author=author,
            description=description,
            page_count=page_count,
            output_dir=str(bd),
            shared_background=sdxl_raw,
            tier_color=tier_color,
            badge_label=badge_label,
        )

        # Rename generated files to cover.{png,pdf} (overwrite existing)
        safe_title = re.sub(r"[^\w]", "_", title.lower())[:40]
        for ext in ("png", "pdf"):
            gen_file = bd / f"{safe_title}_cover.{ext}"
            dest     = bd / f"cover.{ext}"
            if gen_file.exists():
                shutil.move(str(gen_file), str(dest))

        # Mirror updated cover.pdf into kdp_upload_ready/
        kdp_cover = bd / "kdp_upload_ready" / "cover.pdf"
        if (bd / "cover.pdf").exists():
            shutil.copy2(str(bd / "cover.pdf"), str(kdp_cover))

        print(f"  ✓  {bd.name}  ({page_count} pages)")
    except Exception as exc:
        print(f"  ✗  {bd.name}: {exc}", file=sys.stderr)

print("\nDone. All nurses cluster covers regenerated with title-only spine.")
