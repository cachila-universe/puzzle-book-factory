#!/usr/bin/env python3
"""Generate SharpMind Press logo assets.

Creates:
  assets/logo.png       — Full horizontal logo (transparent bg)
  assets/logo_small.png — Compact version for cover corners
  assets/logo_icon.png  — Icon-only square for favicon/social
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


# ── Paths ────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"
OUT_DIR = ROOT / "assets"

OSWALD_BOLD = str(FONT_DIR / "Oswald" / "static" / "Oswald-Bold.ttf")
OSWALD_MEDIUM = str(FONT_DIR / "Oswald" / "static" / "Oswald-Medium.ttf")
LATO_LIGHT = str(FONT_DIR / "Lato" / "Lato-Light.ttf")
LATO_REGULAR = str(FONT_DIR / "Lato" / "Lato-Regular.ttf")

# ── Brand colours ────────────────────────────────────────────────────
NAVY = (26, 35, 50)          # #1A2332
GOLD = (240, 180, 41)        # #F0B429
WHITE = (255, 255, 255)
LIGHT_GOLD = (255, 210, 100)


def _draw_starburst(draw, cx, cy, radius, rays=8, color=GOLD, thickness=3):
    """Draw a starburst / sparkle symbol at (cx, cy)."""
    for i in range(rays):
        angle = math.radians(i * (360 / rays))
        # Inner point (close to center)
        inner_r = radius * 0.15
        # Outer point
        outer_r = radius if i % 2 == 0 else radius * 0.55
        x1 = cx + inner_r * math.cos(angle)
        y1 = cy + inner_r * math.sin(angle)
        x2 = cx + outer_r * math.cos(angle)
        y2 = cy + outer_r * math.sin(angle)
        draw.line([(x1, y1), (x2, y2)], fill=color, width=thickness)


def _draw_diamond(draw, cx, cy, size, fill=NAVY, outline=GOLD, width=4):
    """Draw a rotated square (diamond) centred at (cx, cy)."""
    half = size // 2
    points = [
        (cx, cy - half),      # top
        (cx + half, cy),      # right
        (cx, cy + half),      # bottom
        (cx - half, cy),      # left
    ]
    draw.polygon(points, fill=fill, outline=outline, width=width)


def _draw_rounded_rect(draw, xy, radius, fill, outline=None, width=0):
    """Draw a rounded rectangle (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = xy
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def generate_icon(size=512):
    """Create the brand icon — navy diamond with gold starburst inside."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx, cy = size // 2, size // 2
    diamond_size = int(size * 0.82)

    # Shadow
    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    _draw_diamond(sdraw, cx + 4, cy + 6, diamond_size,
                  fill=(0, 0, 0, 80), outline=None, width=0)
    from PIL import ImageFilter
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=8))
    img = Image.alpha_composite(img, shadow)
    draw = ImageDraw.Draw(img)

    # Main diamond
    _draw_diamond(draw, cx, cy, diamond_size, fill=NAVY + (255,),
                  outline=GOLD + (255,), width=int(size * 0.02))

    # Starburst in center
    _draw_starburst(draw, cx, cy - int(size * 0.02),
                    radius=int(size * 0.22), rays=8,
                    color=GOLD + (255,), thickness=max(2, int(size * 0.015)))

    # Small dot at center
    dot_r = int(size * 0.025)
    draw.ellipse([cx - dot_r, cy - dot_r - int(size * 0.02),
                  cx + dot_r, cy + dot_r - int(size * 0.02)],
                 fill=LIGHT_GOLD + (255,))

    return img


def _draw_text_with_outline(draw, xy, text, font, fill, outline_color, outline_width=2):
    """Draw text with an outline/stroke for visibility on any background."""
    x, y = xy
    for dx in range(-outline_width, outline_width + 1):
        for dy in range(-outline_width, outline_width + 1):
            if dx == 0 and dy == 0:
                continue
            draw.text((x + dx, y + dy), text, font=font, fill=outline_color)
    draw.text(xy, text, font=font, fill=fill)


def _draw_mixed_caps(draw, x, y, full_font, small_font, segments, fill,
                     outline_color=None, outline_width=0):
    """Draw mixed-caps text: segments is list of (text, is_full_size).

    Smaller segments are baseline-aligned with the full-size ones.
    Returns (total_width, full_height).
    """
    ref_full = draw.textbbox((0, 0), "H", font=full_font)
    ref_small = draw.textbbox((0, 0), "H", font=small_font)
    full_h = ref_full[3] - ref_full[1]
    small_h = ref_small[3] - ref_small[1]
    baseline_offset = full_h - small_h  # drop smaller text to align baselines

    cursor_x = x
    total_w = 0
    for seg_text, is_full in segments:
        font = full_font if is_full else small_font
        seg_y = y if is_full else y + baseline_offset
        if outline_color and outline_width:
            _draw_text_with_outline(draw, (cursor_x, seg_y), seg_text, font,
                                    fill, outline_color, outline_width)
        else:
            draw.text((cursor_x, seg_y), seg_text, font=font, fill=fill)
        bbox = draw.textbbox((0, 0), seg_text, font=font)
        seg_w = bbox[2] - bbox[0]
        cursor_x += seg_w
        total_w += seg_w
    return total_w, full_h


def generate_full_logo(width=2400, height=600):
    """Create the full horizontal logo: icon + SHARPMIND PRESS text."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # ── Icon on the left ──────────────────────────────────────────
    icon_size = int(height * 0.85)
    icon = generate_icon(icon_size)
    icon_x = int(height * 0.08)
    icon_y = (height - icon_size) // 2
    img.paste(icon, (icon_x, icon_y), icon)

    # ── Text ──────────────────────────────────────────────────────
    text_x = icon_x + icon_size + int(height * 0.12)
    text_cy = height // 2

    # "SHARPMIND" — large bold with small caps (HARP and IND slightly smaller)
    bm_size = int(height * 0.35)
    bm_small_size = int(bm_size * 0.76)
    bm_font = ImageFont.truetype(OSWALD_BOLD, bm_size)
    bm_small_font = ImageFont.truetype(OSWALD_BOLD, bm_small_size)
    bm_segments = [("S", True), ("HARP", False), ("M", True), ("IND", False)]

    # "P R E S S" — subtle, lighter weight
    pr_size = int(height * 0.13)
    pr_font = ImageFont.truetype(LATO_REGULAR, pr_size)
    pr_text = "P R E S S"
    pr_bbox = draw.textbbox((0, 0), pr_text, font=pr_font)
    pr_w = pr_bbox[2] - pr_bbox[0]
    pr_h = pr_bbox[3] - pr_bbox[1]

    # Generous spacing so PRESS sits cleanly below
    gap = int(height * 0.16)

    # Measure mixed caps block to centre vertically
    ref_bbox = draw.textbbox((0, 0), "H", font=bm_font)
    bm_h = ref_bbox[3] - ref_bbox[1]
    total_text_h = bm_h + gap + pr_h
    text_y = text_cy - total_text_h // 2

    # Draw "SHARPMIND" with small caps + thicker gold outline
    bm_w, _ = _draw_mixed_caps(draw, text_x, text_y, bm_font, bm_small_font,
                                bm_segments, fill=NAVY + (255,),
                                outline_color=GOLD + (120,), outline_width=3)

    # Gold accent line
    line_y = text_y + bm_h + int(gap * 0.28)
    draw.line([(text_x, line_y), (text_x + bm_w, line_y)],
              fill=GOLD + (180,), width=max(2, int(height * 0.005)))

    # Draw "P R E S S" right-aligned, well below the line
    pr_y = line_y + int(gap * 0.42)
    pr_x = text_x + bm_w - pr_w
    draw.text((pr_x, pr_y), pr_text, font=pr_font, fill=GOLD + (160,))

    return img


def generate_small_logo(width=800, height=200):
    """Compact one-line version for cover corners."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Small icon
    icon_size = int(height * 0.8)
    icon = generate_icon(icon_size)
    icon_x = int(height * 0.05)
    icon_y = (height - icon_size) // 2
    img.paste(icon, (icon_x, icon_y), icon)

    # "SHARPMIND" with small caps, "PRESS" subtle in gold inline
    text_x = icon_x + icon_size + int(height * 0.1)
    main_size = int(height * 0.34)
    main_small_size = int(main_size * 0.76)
    main_font = ImageFont.truetype(OSWALD_BOLD, main_size)
    main_small_font = ImageFont.truetype(OSWALD_BOLD, main_small_size)
    sub_size = int(height * 0.16)
    sub_font = ImageFont.truetype(LATO_REGULAR, sub_size)
    sm_segments = [("S", True), ("HARP", False), ("M", True), ("IND", False)]
    sub_text = "PRESS"

    ref_bbox = draw.textbbox((0, 0), "H", font=main_font)
    main_h = ref_bbox[3] - ref_bbox[1]
    text_y = (height - main_h) // 2 - int(height * 0.04)

    main_w, _ = _draw_mixed_caps(draw, text_x, text_y, main_font, main_small_font,
                                  sm_segments, fill=NAVY + (255,),
                                  outline_color=GOLD + (100,), outline_width=2)
    draw.text((text_x + main_w + int(height * 0.05), text_y + int(main_h * 0.28)),
              sub_text, font=sub_font, fill=GOLD + (160,))

    return img


def generate_white_small_logo(width=800, height=200):
    """White version for dark cover backgrounds — gold outline for visibility."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Small icon (gold on transparent — already works on dark bg)
    icon_size = int(height * 0.8)
    icon = generate_icon(icon_size)
    icon_x = int(height * 0.05)
    icon_y = (height - icon_size) // 2
    img.paste(icon, (icon_x, icon_y), icon)

    # "SHARPMIND" with small caps in white, "PRESS" subtle in gold inline
    text_x = icon_x + icon_size + int(height * 0.1)
    main_size = int(height * 0.34)
    main_small_size = int(main_size * 0.76)
    main_font = ImageFont.truetype(OSWALD_BOLD, main_size)
    main_small_font = ImageFont.truetype(OSWALD_BOLD, main_small_size)
    sub_size = int(height * 0.16)
    sub_font = ImageFont.truetype(LATO_REGULAR, sub_size)
    sm_segments = [("S", True), ("HARP", False), ("M", True), ("IND", False)]
    sub_text = "PRESS"

    ref_bbox = draw.textbbox((0, 0), "H", font=main_font)
    main_h = ref_bbox[3] - ref_bbox[1]
    text_y = (height - main_h) // 2 - int(height * 0.04)

    main_w, _ = _draw_mixed_caps(draw, text_x, text_y, main_font, main_small_font,
                                  sm_segments, fill=WHITE + (255,),
                                  outline_color=GOLD + (100,), outline_width=2)
    draw.text((text_x + main_w + int(height * 0.05), text_y + int(main_h * 0.28)),
              sub_text, font=sub_font, fill=GOLD + (160,))

    return img


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Generating logo assets...")

    # Full logo
    full = generate_full_logo()
    full_path = OUT_DIR / "logo.png"
    full.save(str(full_path), "PNG")
    print(f"  ✅ {full_path} ({full.width}×{full.height})")

    # Small logo (dark text, for light backgrounds)
    small = generate_small_logo()
    small_path = OUT_DIR / "logo_small.png"
    small.save(str(small_path), "PNG")
    print(f"  ✅ {small_path} ({small.width}×{small.height})")

    # Small logo (white text, for dark/colored backgrounds)
    white_small = generate_white_small_logo()
    white_path = OUT_DIR / "logo_white.png"
    white_small.save(str(white_path), "PNG")
    print(f"  ✅ {white_path} ({white_small.width}×{white_small.height})")

    # Icon only
    icon = generate_icon(512)
    icon_path = OUT_DIR / "logo_icon.png"
    icon.save(str(icon_path), "PNG")
    print(f"  ✅ {icon_path} (512×512)")

    # High-res icon for print
    icon_hires = generate_icon(1024)
    icon_hires_path = OUT_DIR / "logo_icon_hires.png"
    icon_hires.save(str(icon_hires_path), "PNG")
    print(f"  ✅ {icon_hires_path} (1024×1024)")

    print("\nDone! All logo assets saved to assets/")


if __name__ == "__main__":
    main()
