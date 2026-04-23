"""
Two-in-one probe:
1. Verify press_sequentially fills description on EXISTING product axgmqm
2. Check what's on /products/new and why submit might fail
"""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.sync_api import sync_playwright

PROFILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "browser_profiles", "gumroad")

DESC = "Unwind and exercise your brain with this unique word search puzzle book designed specifically for nurses. With 100 puzzles to choose from, you'll find the perfect challenge for all ages."

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        PROFILE, headless=False, channel="chromium",
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    # ── PART 1: Test press_sequentially on existing product ──────────
    print("=== PART 1: Fill description on existing product axgmqm ===")
    page.goto("https://gumroad.com/products/axgmqm/edit", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)
    print(f"URL: {page.url}")

    desc_editor = page.locator("div[aria-label='Description'][contenteditable='true']").first
    if desc_editor.count():
        print(f"Description editor found. Current text: '{(desc_editor.text_content() or '')[:50]}'")
        desc_editor.scroll_into_view_if_needed()
        desc_editor.click()
        time.sleep(0.5)
        page.keyboard.press("Meta+a")
        time.sleep(0.1)
        page.keyboard.press("Backspace")
        time.sleep(0.2)
        desc_editor.press_sequentially(DESC[:200], delay=0)
        time.sleep(2)
        print(f"After fill: '{(desc_editor.text_content() or '')[:100]}'")
        print("Waiting 5s for auto-save...")
        time.sleep(5)
        # Check if Gumroad shows "Changes saved"
        saved = page.evaluate("""() => {
            const all = document.querySelectorAll('*');
            for (const el of all) {
                if (el.children.length === 0 && el.textContent.includes('Changes saved')) return true;
            }
            return false;
        }""")
        print(f"'Changes saved' visible: {saved}")
    else:
        print("ERROR: Description editor NOT FOUND")
        # Dump contenteditable elements
        ces = page.evaluate("""() => {
            return Array.from(document.querySelectorAll('[contenteditable]')).map(e => ({
                tag: e.tagName, id: e.id, ariaLabel: e.getAttribute('aria-label'),
                className: e.className?.substring(0, 60), text: e.textContent?.trim().substring(0, 50)
            }));
        }""")
        print(f"All contenteditable: {json.dumps(ces, indent=2)}")

    # ── PART 2: Check /products/new submit button ────────────────────
    print("\n=== PART 2: Probe /products/new ===")
    page.goto("https://gumroad.com/products/new", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)
    print(f"URL: {page.url}")

    # Check all buttons on the page
    buttons = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('button')).map(b => ({
            text: b.textContent.trim().substring(0, 60),
            type: b.type,
            disabled: b.disabled,
            className: b.className?.substring(0, 60)
        }));
    }""")
    print(f"Buttons on page ({len(buttons)}):")
    for btn in buttons:
        print(f"  type={btn['type']} disabled={btn['disabled']} text='{btn['text'][:40]}'")

    # Check if there's a product-name input
    name_inp = page.locator("input[placeholder='Name of product']").first
    print(f"\nName input found: {name_inp.count() > 0}")

    # Check radio buttons
    radios = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('button[role="radio"]')).map(b => ({
            text: b.textContent.trim().substring(0, 50),
            ariaChecked: b.getAttribute('aria-checked'),
            disabled: b.disabled
        }));
    }""")
    print(f"Radio buttons ({len(radios)}):")
    for r in radios:
        print(f"  '{r['text']}' checked={r['ariaChecked']} disabled={r['disabled']}")

    # Fill name and try submit
    print("\nFilling name and clicking submit...")
    try:
        name_inp.fill("TEST PROBE")
        time.sleep(0.5)
        # Click digital product
        digital = page.locator("button[role='radio']:has-text('Digital product')").first
        if digital.count():
            digital.click()
            time.sleep(1)
        # Fill price
        price_inp = page.locator("input[placeholder='Price your product']").first
        if price_inp.count():
            price_inp.fill("5.99")
        # Find submit button
        submit = page.locator("button[type='submit']").first
        if submit.count():
            print(f"Submit button: text='{submit.text_content()}'")
            submit.click()
            print("Clicked submit. Waiting 5s for navigation...")
            time.sleep(5)
            print(f"URL after submit: {page.url}")
        else:
            print("NO SUBMIT BUTTON FOUND")
            # Check for form submit buttons with other patterns
            any_btns = page.evaluate("""() => {
                return Array.from(document.querySelectorAll('button, [type="submit"]')).filter(b => {
                    const txt = b.textContent.toLowerCase();
                    return txt.includes('next') || txt.includes('create') || txt.includes('save');
                }).map(b => ({text: b.textContent.trim(), type: b.type, tag: b.tagName}));
            }""")
            print(f"Next/Create/Save buttons: {json.dumps(any_btns)}")
    except Exception as e:
        print(f"Error: {e}")

    input("\nPress Enter to close...")
    ctx.close()
