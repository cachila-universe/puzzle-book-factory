# Cover Guide

## Using Personal Landscape Photography

Original photographs are the highest-quality, zero-cost cover backgrounds. You own all rights, there is no attribution required, and the image is unique to your book — which helps differentiation on Amazon.

Good subjects for puzzle book covers: gardens, lakes, forests, mountains, fields, sunsets, close-up flowers, rustic wooden textures, and coastal scenes.

---

## Photo Requirements

| Requirement | Specification |
|-------------|--------------|
| Resolution  | 300 DPI minimum |
| Dimensions  | At least 2700 × 4200 px for 8.5 × 11 inch trim with bleed |
| Format      | JPEG (sRGB) or PNG |
| Color space | sRGB — CMYK files must be converted before upload |
| Orientation | Portrait (taller than wide) |
| File size   | Under 650 MB (KDP limit) |

For accurate spine width, use the [KDP Cover Calculator](https://kdp.amazon.com/cover-calculator).

---

## Photo Preparation

1. **Crop to portrait orientation** in your photo editor
2. **Resize to 2700 × 4200 px at 300 DPI** (use Photoshop, GIMP, or Pixelmator)
3. **Adjust brightness/contrast** so title text will be readable on top
4. **Add a subtle dark overlay** (20–30% opacity black) to the top and bottom thirds to improve text legibility
5. **Export as JPEG** at 95% quality — balances file size and print sharpness
6. Save to `assets/covers/backgrounds/<niche>_<description>.jpg`

---

## Recommended Styles Per Niche Category

| Niche Category | Photo Style | Color Temperature |
|---------------|-------------|------------------|
| Gardening / Nature | Lush greenery, close-up flowers | Warm green |
| Fishing / Outdoors | Lakes, rivers, misty mornings | Cool blue-grey |
| Camping / Hiking | Forest paths, mountain vistas | Earthy neutral |
| Cooking / Baking | Rustic wood, soft bokeh food | Warm amber |
| Wellness / Yoga | Calm water, open sky, minimalist | Cool lavender |
| Profession-themed | Abstract texture, bokeh | Matches profession brand colour |
| Holiday / Seasonal | Seasonal motifs (snow, autumn leaves) | Seasonal palette |

---

## Color Theory Basics

- **Warm palettes** (reds, oranges, yellows): evoke energy, appetite, and nostalgia — ideal for cooking/baking niches
- **Cool palettes** (blues, greens, purples): evoke calm, trust, and focus — ideal for wellness, fishing, puzzles
- **High contrast:** Title text must have at least 4.5:1 contrast ratio against the background for readability at thumbnail size
- **Rule of thirds:** Place visual interest in the lower two-thirds; leave the upper third clean for the title

---

## How the Template System Works

The `CoverRecommender` maps each niche to a `cover_style` tag (e.g., `"earthy"`, `"calm"`, `"vibrant"`). The style tag selects a palette and typography recommendation. The actual image overlay and text placement happens in your external design tool using these recommendations as input.

```python
from src.covers.recommender import CoverRecommender
rec = CoverRecommender().recommend("gardening", "word_search")
# rec["background_style"] → "gradient_earthy"
# rec["typography_style"] → "serif_classic"
# rec["suggestions"]      → list of design tips
```

---

## Alternative Photo Sources (License-Free)

If you do not have personal photos:

| Source | License | Notes |
|--------|---------|-------|
| [Unsplash](https://unsplash.com) | Free, no attribution required | High quality |
| [Pexels](https://pexels.com) | Free, no attribution required | Large library |
| [Pixabay](https://pixabay.com) | Free, no attribution required | Illustrations too |
| [Openverse](https://openverse.org) | CC0/Public Domain | Filter by license |

Always verify the specific license for commercial use before publishing.

---

## Adding New Background Styles

To register a new background style in the recommender:

1. Add a niche entry to `config/niches.yaml` with `cover_style: "your_style"`
2. Add a matching entry to `src/covers/recommender.py` in `_STYLE_DEFAULTS`:

```python
"your_style": {
    "background_style": "gradient_your_style",
    "typography_style": "sans_modern",
    "suggestions": [
        "Describe the ideal visual approach here",
    ],
},
```

---

## Cover Dimensions by Trim Size

| Trim Size | Cover Width (with bleed) | Cover Height (with bleed) | Min DPI |
|-----------|--------------------------|---------------------------|---------|
| 8.5 × 11 | 17.25" + spine | 11.25" | 300 |
| 6 × 9     | 12.25" + spine | 9.25"  | 300 |
| 5 × 8     | 10.25" + spine | 8.25"  | 300 |
| 7 × 10    | 14.25" + spine | 10.25" | 300 |

Spine width = (page count × paper thickness). Use the KDP Cover Calculator for the exact spine width after you know your final page count.
