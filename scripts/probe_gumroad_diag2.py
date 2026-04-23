"""Quick probe: test press_sequentially on existing product + check /products/new buttons."""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.sync_api import sync_playwright

PROFILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "browser_profiles", "gumroad")

DESC = "Unwind and exercise your brain with this unique word search puzzle book designed specifically for nurses."

results = {}

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        PROFILE, headless=False, channel="chromium",
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    # ── PART 1: Description fill on existing product ─────────────────
    print("PART 1: Testing description fill...")
    page.goto("https://gumroad.com/products/axgmqm/edit", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)
    print(f"  URL: {page.url}")

    desc_editor = page.locator("div[aria-label='Description'][contenteditable='true']").first
    found = desc_editor.count() > 0
    print(f"  Editor found: {found}")
    if found:
        before = desc_editor.text_content() or ""
        print(f"  Before: '{before[:50]}'")
        desc_editor.scroll_into_view_if_needed()
        desc_editor.click()
        time.sleep(0.5)
        page.keyboard.press("Meta+a")
        time.sleep(0.1)
        page.keyboard.press("Backspace")
        time.sleep(0.2)
        desc_editor.press_sequentially(DESC, delay=0)
        time.sleep(3)
        after = desc_editor.text_content() or ""
        print(f"  After: '{after[:100]}'")
        results["desc_before"] = before[:50]
        results["desc_after"] = after[:100]
    else:
        ces = page.evaluate("""() => {
            return Array.from(document.querySelectorAll('[contenteditable]')).map(e => ({
                tag: e.tagName, ariaLabel: e.getAttribute('aria-label'), cls: e.className?.substring(0,40)
            }));
        }""")
        print(f"  contenteditable elements: {json.dumps(ces)}")
        results["ces"] = ces

    # ── PART 2: /products/new — check what happened ───────────────────
    print("\nPART 2: Checking /products/new...")
    page.goto("https://gumroad.com/products/new", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)
    print(f"  URL: {page.url}")

    # Dump HTML of the form area
    form_html = page.evaluate("""() => {
        const form = document.querySelector('form, main');
        return form ? form.innerHTML.substring(0, 4000) : document.body.innerHTML.substring(0, 4000);
    }""")
    with open('/tmp/gumroad_new_html.html', 'w') as f:
        f.write(form_html)
    print("  Form HTML saved to /tmp/gumroad_new_html.html")

    # Check all buttons
    buttons = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('button')).map(b => ({
            text: b.textContent.trim().substring(0, 60),
            type: b.type, disabled: b.disabled
        }));
    }""")
    results["buttons"] = buttons
    print(f"  Buttons ({len(buttons)}):")
    for btn in buttons:
        print(f"    type={btn['type']} disabled={btn['disabled']} text='{btn['text'][:50]}'")

    # Check if there's any error message shown
    errors = page.evaluate("""() => {
        const results = [];
        document.querySelectorAll('[class*="error"], [class*="alert"], [role="alert"]').forEach(e => {
            results.push(e.textContent.trim().substring(0, 100));
        });
        return results;
    }""")
    if errors:
        print(f"  Errors/alerts: {errors}")
        results["errors"] = errors

    # Fill and try submit, checking what happens
    print("\n  Filling form and submitting...")
    name_inp = page.locator("input[placeholder='Name of product']").first
    name_inp.fill("TEST PROBE " + str(int(time.time())))
    time.sleep(0.5)

    digital = page.locator("button[role='radio']:has-text('Digital product')").first
    if digital.count():
        digital.click()
        time.sleep(1)
        print("  Clicked Digital product radio")

    price_inp = page.locator("input[placeholder='Price your product']").first
    if price_inp.count():
        price_inp.fill("5.99")

    submit = page.locator("button[type='submit']").first
    if submit.count():
        submit_text = submit.text_content()
        print(f"  Submit button text: '{submit_text}'")
        submit.click()
        print("  Clicked submit, waiting 8s...")
        try:
            page.wait_for_url("**/products/**/edit", timeout=8000)
            print(f"  SUCCESS! URL: {page.url}")
            results["product_create"] = "success"
            results["edit_url"] = page.url
        except Exception:
            print(f"  Still at: {page.url}")
            # Check for error messages or modals
            page_text = page.evaluate("""() => document.body.innerText.substring(0, 500)""")
            print(f"  Page text: {page_text[:300]}")
            results["product_create"] = "failed"
            results["page_text"] = page_text[:300]

    print("\n=== RESULTS ===")
    print(json.dumps(results, indent=2))
    ctx.close()
