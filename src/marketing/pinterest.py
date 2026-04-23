"""Pinterest pin generator — creates optimized pin images and descriptions.

Generates tall (1000×1500) pin images from existing book covers,
plus SEO-optimized pin descriptions with hashtags for free organic reach.

Also generates social media captions for Instagram, Facebook, and Reddit.
"""

import logging
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Pinterest optimal dimensions
PIN_WIDTH = 1000
PIN_HEIGHT = 1500


def generate_pin_image(
    cover_path: str,
    output_dir: str,
    title: str = "",
    subtitle: str = "",
    call_to_action: str = "Available Now on Amazon",
) -> Optional[str]:
    """Create a Pinterest-optimized tall pin image from a book cover.

    Composites the cover onto a branded background with CTA text.

    Args:
        cover_path: Path to the book cover PNG.
        output_dir: Where to save the pin image.
        title: Book title (overlaid on pin).
        subtitle: Subtitle or tagline.
        call_to_action: CTA text at bottom.

    Returns:
        Path to generated pin image, or None on failure.
    """
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        logger.error("[Pinterest] Pillow not installed — run: pip install Pillow")
        return None

    cover = Path(cover_path)
    if not cover.exists():
        logger.warning(f"[Pinterest] Cover not found: {cover_path}")
        return None

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    try:
        # Load cover
        img = Image.open(str(cover)).convert("RGB")

        # Create pin canvas
        pin = Image.new("RGB", (PIN_WIDTH, PIN_HEIGHT), color=(15, 23, 42))  # Dark navy

        # Scale cover to fit (centered, with padding)
        cover_area_w = PIN_WIDTH - 80  # 40px padding each side
        cover_area_h = int(PIN_HEIGHT * 0.60)  # 60% of pin for cover
        img.thumbnail((cover_area_w, cover_area_h), Image.Resampling.LANCZOS)

        # Center cover image
        x = (PIN_WIDTH - img.width) // 2
        y = 120  # Top padding for title
        pin.paste(img, (x, y))

        # Draw overlay text
        draw = ImageDraw.Draw(pin)

        # Try to load a clean font, fall back to default
        font_large = _get_font(28)
        font_medium = _get_font(22)
        font_small = _get_font(18)
        font_cta = _get_font(24)

        # Title above cover
        if title:
            _draw_centered_text(draw, title, PIN_WIDTH, 40, font_large, fill=(255, 215, 0))

        # Subtitle below title
        if subtitle:
            _draw_centered_text(draw, subtitle, PIN_WIDTH, 76, font_medium, fill=(200, 200, 220))

        # CTA below cover
        cta_y = y + img.height + 40
        if call_to_action:
            # CTA background bar
            draw.rectangle([(60, cta_y - 10), (PIN_WIDTH - 60, cta_y + 50)], fill=(255, 215, 0))
            _draw_centered_text(draw, call_to_action, PIN_WIDTH, cta_y + 5, font_cta, fill=(15, 23, 42))

        # Brand footer
        brand_y = PIN_HEIGHT - 60
        _draw_centered_text(draw, "SharpMind Press", PIN_WIDTH, brand_y, font_small, fill=(150, 150, 180))

        # Save
        pin_name = Path(cover_path).stem.replace("_cover", "") + "_pin.png"
        pin_path = out / pin_name
        pin.save(str(pin_path), "PNG", quality=95)
        logger.info(f"[Pinterest] Pin generated: {pin_path.name}")
        return str(pin_path)

    except Exception as exc:
        logger.error(f"[Pinterest] Pin generation failed: {exc}")
        return None


def generate_pin_description(
    title: str,
    niche: str,
    puzzle_type: str,
    keywords: Optional[List[str]] = None,
) -> str:
    """Generate an SEO-optimized Pinterest pin description.

    Pinterest descriptions can be up to 500 characters. We fill them with
    buyer-intent keywords and relevant hashtags for discoverability.
    """
    niche_display = niche.replace("_", " ").title()
    type_display = puzzle_type.replace("_", " ").title()

    # Build description body
    descriptions = [
        f"🧩 {title}\n\nThe perfect gift for {niche_display.lower()} who love puzzles! "
        f"This {type_display.lower()} book features professionally crafted puzzles with "
        f"themed content designed for relaxation and mental stimulation.",

        f"📚 {title}\n\nLooking for a unique gift? This {type_display.lower()} puzzle book "
        f"is specially crafted for {niche_display.lower()}. Hours of entertainment with "
        f"beautiful themed puzzles — perfect for unwinding after a long day.",

        f"✨ {title}\n\nBrain-boosting fun for {niche_display.lower()}! "
        f"Featuring carefully curated {type_display.lower()} puzzles with themed content. "
        f"Great for gifts, self-care, or keeping your mind sharp.",
    ]

    # Pick based on hash of title for consistency
    desc = descriptions[hash(title) % len(descriptions)]

    # Add hashtags (Pinterest uses these for search)
    hashtags = _get_hashtags(niche, puzzle_type)
    tag_str = " ".join(f"#{t}" for t in hashtags[:15])

    # Combine, staying under 500 chars
    full = f"{desc}\n\n{tag_str}"
    if len(full) > 500:
        full = full[:497] + "..."
    return full


def generate_social_captions(
    title: str,
    niche: str,
    puzzle_type: str,
    amazon_url: str = "",
    gumroad_url: str = "",
) -> Dict[str, str]:
    """Generate platform-specific social media captions.

    Returns captions for: pinterest, instagram, facebook, reddit.
    All free marketing channels.
    """
    niche_display = niche.replace("_", " ").title()
    type_display = puzzle_type.replace("_", " ").title()
    link = amazon_url or gumroad_url or ""
    link_text = f"\n\n🔗 {link}" if link else ""

    hashtags = _get_hashtags(niche, puzzle_type)
    ig_tags = " ".join(f"#{t}" for t in hashtags[:25])  # IG allows 30

    return {
        "pinterest": generate_pin_description(title, niche, puzzle_type),

        "instagram": (
            f"🧩 NEW RELEASE: {title}\n\n"
            f"Specially designed for {niche_display.lower()} "
            f"who love a good brain workout! 💪\n\n"
            f"Features:\n"
            f"✅ 100+ {type_display} puzzles\n"
            f"✅ Solutions included\n"
            f"✅ Perfect gift idea\n"
            f"✅ Available on Amazon\n"
            f"{link_text}\n\n"
            f"{ig_tags}"
        ),

        "facebook": (
            f"📚 Just published: {title}\n\n"
            f"Know a {niche_display.lower().rstrip('s')} who loves puzzles? "
            f"This {type_display.lower()} book makes the perfect gift! "
            f"Packed with themed puzzles designed for relaxation and fun."
            f"{link_text}"
        ),

        "reddit": (
            f"**{title}**\n\n"
            f"I just published a new {type_display.lower()} puzzle book "
            f"themed for {niche_display.lower()}. It features 100+ puzzles "
            f"with complete solutions. Would love any feedback from the community!"
            f"{link_text}"
        ),
    }


def get_marketing_calendar(niches_published: List[str]) -> List[Dict[str, Any]]:
    """Generate a 4-week free marketing calendar.

    Returns day-by-day tasks for Pinterest, Instagram, Facebook, and Reddit
    to drive organic traffic to published books.
    """
    import datetime

    today = datetime.date.today()
    calendar: List[Dict[str, Any]] = []

    # Weekly cycle: Pin → IG → FB → Reddit → Pin → Rest → Rest
    weekly_plan = [
        {"platform": "pinterest", "action": "Post 3-5 pins", "detail": "Pin cover images with SEO descriptions. Use niche-specific boards."},
        {"platform": "instagram", "action": "Post cover reveal", "detail": "Share cover image as post. Use 25+ hashtags. Add puzzle sample in stories."},
        {"platform": "facebook", "action": "Share in groups", "detail": "Post in 2-3 niche-specific Facebook groups (e.g., 'Nurses Who Read', puzzle enthusiast groups)."},
        {"platform": "reddit", "action": "Engage in subreddit", "detail": "Share in r/puzzles, niche subreddits. Focus on providing value — show a sample puzzle, not just a sales link."},
        {"platform": "pinterest", "action": "Repin + fresh pins", "detail": "Repin previous pins to new boards. Create 2-3 new pins with different designs."},
        {"platform": "rest", "action": "Engage only", "detail": "Reply to comments, engage with followers. No new posts — let the algorithm work."},
        {"platform": "rest", "action": "Plan next week", "detail": "Review which pins/posts got engagement. Plan next week's content around top performers."},
    ]

    for week in range(4):
        for day_idx, plan in enumerate(weekly_plan):
            cal_date = today + datetime.timedelta(days=week * 7 + day_idx)
            niche = niches_published[week % len(niches_published)] if niches_published else "general"
            calendar.append({
                "date": cal_date.isoformat(),
                "day_name": cal_date.strftime("%A"),
                "week": week + 1,
                "platform": plan["platform"],
                "action": plan["action"],
                "detail": plan["detail"],
                "niche_focus": niche,
            })

    return calendar


def get_pinterest_board_suggestions(niches: List[str]) -> List[Dict[str, str]]:
    """Suggest Pinterest boards to create for maximum SEO reach."""
    boards = [
        {"name": "Puzzle Books for Adults", "description": "Brain-teasing puzzle books for relaxation and mental sharpness. Word search, sudoku, crossword, and maze books."},
        {"name": "Gift Ideas for Book Lovers", "description": "Unique gift ideas for people who love puzzles, brain games, and relaxation activities."},
        {"name": "Brain Games & Mental Health", "description": "Keep your mind sharp with puzzle books designed for cognitive health and stress relief."},
    ]
    for niche in niches[:10]:
        display = niche.replace("_", " ").title()
        boards.append({
            "name": f"Gifts for {display}",
            "description": f"The best puzzle books and gift ideas for {display.lower()}. Word search, sudoku, crossword and more.",
        })
    return boards


def _get_hashtags(niche: str, puzzle_type: str) -> List[str]:
    """Generate relevant hashtags for social media."""
    niche_clean = niche.replace("_", "")
    type_clean = puzzle_type.replace("_", "")

    base = [
        "puzzlebook", "puzzlebooks", "puzzleaddict", "brainteaser",
        "braingames", type_clean, f"{type_clean}puzzle",
        "giftidea", "bookstagram", "amazonfinds",
    ]
    niche_tags = [
        f"{niche_clean}gifts", f"giftsfor{niche_clean}",
        f"{niche_clean}life", f"{niche_clean}love",
        f"{niche_clean}", f"{niche_clean}puzzles",
    ]
    extra = [
        "puzzlelover", "adultpuzzles", "activitybook",
        "stressrelief", "mindfulness", "selfcare",
        "newrelease", "indieauthor", "kdp",
    ]
    return base + niche_tags + extra


def _get_font(size: int):
    """Try to load a TTF font, fall back to Pillow default."""
    try:
        from PIL import ImageFont
        # Try common macOS/Linux system fonts
        for path in [
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/SFNSText.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "assets/fonts/Montserrat-Bold.ttf",
        ]:
            if Path(path).exists():
                return ImageFont.truetype(path, size)
    except Exception:
        pass
    try:
        from PIL import ImageFont
        return ImageFont.load_default()
    except Exception:
        return None


def _draw_centered_text(draw, text: str, width: int, y: int, font, fill=(255, 255, 255)):
    """Draw centered text on the canvas."""
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        x = (width - tw) // 2
        draw.text((x, y), text, font=font, fill=fill)
    except Exception:
        draw.text((40, y), text, fill=fill)
