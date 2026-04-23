"""Quick test: generate a Gumroad square thumbnail from an existing cover."""
from PIL import Image
import json
from pathlib import Path

book_dir = Path("output/review_queue/cluster_nurses_v1/nurses_combo_64f50a30")
meta = json.loads((book_dir / "metadata.json").read_text())
trim_w, trim_h = meta.get("trim_size", [8.5, 11.0])

# Find cover PNG
cover_pngs = list(book_dir.glob("*_cover.png"))
src = cover_pngs[0] if cover_pngs else book_dir / "cover.png"
img = Image.open(str(src))
w, h = img.size
print(f"Full cover: {w}x{h}")

# Calculate front panel width from trim size
dpi = 300
bleed = 0.125
page_w = int((trim_w + bleed) * dpi)
spine_px = w - 2 * page_w
print(f"page_w={page_w}  spine_px={spine_px}")

# Crop front panel (right side of wrap-around cover)
front_x = page_w + spine_px
front = img.crop((front_x, 0, w, h))
print(f"Front panel: {front.size}")

# Make square with white fill
fw, fh = front.size
sq = max(fw, fh)
thumb = Image.new("RGB", (sq, sq), (255, 255, 255))
thumb.paste(front, ((sq - fw) // 2, (sq - fh) // 2))

# Resize to 1200x1200 (above Gumroad's 600x600 minimum)
thumb = thumb.resize((1200, 1200), Image.LANCZOS)
out = book_dir / "thumbnail.jpg"
thumb.save(str(out), "JPEG", quality=95)
print(f"Saved: {out}  ({thumb.size})")
