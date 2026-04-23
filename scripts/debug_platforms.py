#!/usr/bin/env python3
"""Debug script: launch each platform browser, take screenshots, dump form elements.

Usage:
    python scripts/debug_platforms.py kdp
    python scripts/debug_platforms.py gumroad
    python scripts/debug_platforms.py payhip

Screenshots and DOM dumps go to output/debug_screenshots/
"""
import sys, os, json, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.utils.helpers import get_project_root, load_settings

SETTINGS = load_settings()
DEBUG_DIR = get_project_root() / "output" / "debug_screenshots"
DEBUG_DIR.mkdir(parents=True, exist_ok=True)

PROFILE_BASE = get_project_root() / "data" / "browser_profiles"

PLATFORM_URLS = {
    "kdp":     "https://kdp.amazon.com/en_US/title-setup/paperback/new/details",
    "gumroad": "https://app.gumroad.com/products/new",
    "payhip":  "https://payhip.com/business",
}

PROFILE_DIRS = {
    "kdp":     "amazon_kdp",
    "gumroad": "gumroad",
    "payhip":  "payhip",
}

def dump_page(page, platform, step="initial"):
    """Screenshot + dump all inputs/buttons/textareas/contenteditables."""
    ss_path = DEBUG_DIR / f"{platform}_{step}.png"
    page.screenshot(path=str(ss_path), full_page=True)
    print(f"  📸 Screenshot: {ss_path}")

    # Dump form elements
    elements = page.evaluate("""
        () => {
            const results = [];
            // inputs
            document.querySelectorAll('input, textarea, select, button, [contenteditable="true"], trix-editor').forEach(el => {
                results.push({
                    tag: el.tagName.toLowerCase(),
                    type: el.type || '',
                    id: el.id || '',
                    name: el.name || '',
                    placeholder: el.placeholder || '',
                    ariaLabel: el.getAttribute('aria-label') || '',
                    className: (el.className || '').toString().slice(0, 80),
                    value: (el.value || '').slice(0, 50),
                    text: (el.textContent || '').trim().slice(0, 60),
                    role: el.getAttribute('role') || '',
                    contentEditable: el.contentEditable || '',
                    href: el.href || '',
                    visible: el.offsetParent !== null || el.offsetHeight > 0,
                });
            });
            return results;
        }
    """)

    dump_path = DEBUG_DIR / f"{platform}_{step}_elements.json"
    with open(dump_path, "w") as f:
        json.dump(elements, f, indent=2)
    print(f"  📋 Elements: {dump_path} ({len(elements)} elements)")
    print(f"  🔗 URL: {page.url}")

    # Print visible form-relevant elements
    for el in elements:
        if el['visible'] and el['tag'] in ('input', 'textarea', 'select', 'trix-editor') and el.get('type') != 'hidden':
            print(f"    [{el['tag']}] id={el['id']!r} name={el['name']!r} type={el['type']!r} placeholder={el['placeholder']!r}")
        elif el['visible'] and el['contentEditable'] == 'true':
            print(f"    [contenteditable] id={el['id']!r} class={el['className']!r} role={el['role']!r}")
        elif el['visible'] and el['tag'] == 'button':
            txt = el['text'][:40]
            print(f"    [button] id={el['id']!r} text={txt!r}")

def main():
    platform = sys.argv[1] if len(sys.argv) > 1 else "kdp"
    if platform not in PLATFORM_URLS:
        print(f"Unknown platform: {platform}. Use: {list(PLATFORM_URLS.keys())}")
        sys.exit(1)

    url = PLATFORM_URLS[platform]
    profile_dir = str(PROFILE_BASE / PROFILE_DIRS[platform])

    print(f"\n🚀 Debugging {platform}")
    print(f"   URL: {url}")
    print(f"   Profile: {profile_dir}")

    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1280, "height": 900},
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(url, timeout=30000, wait_until="domcontentloaded")
        time.sleep(5)  # let React/SPA render

        print(f"\n── Page loaded ──")
        dump_page(page, platform, "step1")

        # For KDP: also check the description area specifically
        if platform == "kdp":
            desc_html = page.evaluate("""
                () => {
                    const el = document.getElementById('data-print-book-description');
                    return el ? el.innerHTML.slice(0, 2000) : 'NOT FOUND';
                }
            """)
            desc_dump = DEBUG_DIR / "kdp_description_html.txt"
            desc_dump.write_text(desc_html)
            print(f"  📝 Description HTML: {desc_dump}")

            # Dump category area
            cat_html = page.evaluate("""
                () => {
                    // Find anything with "categor" in id or class
                    const els = document.querySelectorAll('[id*="categor" i], [class*="categor" i], [data-test*="categor" i]');
                    const results = [];
                    els.forEach(el => {
                        results.push({
                            tag: el.tagName,
                            id: el.id,
                            class: (el.className || '').toString().slice(0, 80),
                            text: el.textContent.trim().slice(0, 100),
                            html: el.outerHTML.slice(0, 500)
                        });
                    });
                    return results;
                }
            """)
            cat_dump = DEBUG_DIR / "kdp_categories_area.json"
            with open(cat_dump, "w") as f:
                json.dump(cat_html, f, indent=2)
            print(f"  📂 Categories area: {cat_dump}")

            # Series area
            series_html = page.evaluate("""
                () => {
                    const els = document.querySelectorAll('[id*="series" i], [class*="series" i], [data-test*="series" i]');
                    const results = [];
                    els.forEach(el => {
                        results.push({
                            tag: el.tagName,
                            id: el.id,
                            class: (el.className || '').toString().slice(0, 80),
                            text: el.textContent.trim().slice(0, 100),
                            visible: el.offsetParent !== null
                        });
                    });
                    return results;
                }
            """)
            series_dump = DEBUG_DIR / "kdp_series_area.json"
            with open(series_dump, "w") as f:
                json.dump(series_html, f, indent=2)
            print(f"  📐 Series area: {series_dump}")

        # For Gumroad: dump button areas
        if platform == "gumroad":
            btns = page.evaluate("""
                () => {
                    return Array.from(document.querySelectorAll('button, a, [role="button"]')).filter(el => el.offsetParent !== null).map(el => ({
                        tag: el.tagName,
                        text: el.textContent.trim().slice(0, 60),
                        href: el.href || '',
                        class: (el.className || '').toString().slice(0, 80),
                        id: el.id || '',
                        type: el.type || ''
                    }));
                }
            """)
            btn_dump = DEBUG_DIR / "gumroad_buttons.json"
            with open(btn_dump, "w") as f:
                json.dump(btns, f, indent=2)
            print(f"  🔘 Buttons: {btn_dump} ({len(btns)} visible)")

        print(f"\n⏳ Browser staying open — inspect the page, then close the window.")
        # Wait for user to close
        while True:
            time.sleep(1)
            try:
                if not context.pages:
                    break
            except Exception:
                break
        try:
            context.close()
        except Exception:
            pass
    print("✅ Done")

if __name__ == "__main__":
    main()
