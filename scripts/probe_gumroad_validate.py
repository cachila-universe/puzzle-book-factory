"""Check Gumroad form JS validation by monitoring console + network on submit."""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from playwright.sync_api import sync_playwright

PROFILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "browser_profiles", "gumroad")

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        PROFILE, headless=False, channel="chromium",
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    # Capture console messages
    logs = []
    page.on("console", lambda msg: logs.append(f"[{msg.type}] {msg.text}"))

    # Capture network requests
    requests = []
    page.on("request", lambda req: requests.append(f"{req.method} {req.url}") if "gumroad.com/api" in req.url or "products" in req.url else None)

    page.goto("https://gumroad.com/products/new", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)

    # Check current aria-checked/aria-selected state of type radio buttons
    radio_state = page.evaluate("""() => {
        const btns = document.querySelectorAll('button[role="radio"]');
        return Array.from(btns).map(b => ({
            text: b.textContent.trim().substring(0, 30),
            ariaChecked: b.getAttribute('aria-checked'),
            ariaSelected: b.getAttribute('aria-selected'),
            dataActive: b.getAttribute('data-active'),
            dataSelected: b.getAttribute('data-selected'),
            classList: Array.from(b.classList).filter(c => c.includes('active') || c.includes('select') || c.includes('check') || c.includes('current'))
        }));
    }""")
    print("Radio button states:")
    for r in radio_state:
        print(json.dumps(r))

    # Check if any of the type buttons appears "selected"
    selected_type = page.evaluate("""() => {
        // Look for checked/selected state indicators
        const btns = document.querySelectorAll('button[role="radio"]');
        for (const b of btns) {
            // Check aria-pressed, aria-checked, data-state
            if (b.getAttribute('aria-pressed') === 'true' ||
                b.getAttribute('aria-checked') === 'true' ||
                b.getAttribute('data-selected') === 'true' ||
                b.getAttribute('data-state') === 'checked') {
                return b.textContent.trim().substring(0, 50);
            }
        }
        // Check visual state via CSS
        const firstBtn = btns[0];
        if (!firstBtn) return 'none';
        const computed = window.getComputedStyle(firstBtn);
        return 'unknown - first radio computed bg: ' + computed.backgroundColor;
    }""")
    print(f"\nCurrently selected type: {selected_type}")

    # Now try selecting Digital product with role=radio click
    digital = page.locator("button[role='radio']").first
    print(f"\nFirst radio text: '{(digital.text_content() or '').strip()[:40]}'")
    digital.click()
    time.sleep(1)

    # Check aria state after click
    checked_state = page.evaluate("""() => {
        const btns = document.querySelectorAll('button[role="radio"]');
        return Array.from(btns).map(b => ({
            text: b.textContent.trim().substring(0, 30),
            ariaPressed: b.getAttribute('aria-pressed'),
            ariaChecked: b.getAttribute('aria-checked'),
            dataState: b.getAttribute('data-state')
        }));
    }""")
    print("Radio states after click:")
    for r in checked_state:
        print(json.dumps(r))

    # Fill inputs
    name_inp = page.locator("input[placeholder='Name of product']").first
    price_inp = page.locator("input[placeholder='Price your product']").first
    name_inp.click()
    name_inp.press_sequentially("PROBE VALIDATION TEST", delay=30)
    price_inp.click()
    price_inp.press_sequentially("4.99", delay=30)
    time.sleep(0.5)

    # Check for any visible validation error messages
    validation_msgs = page.evaluate("""() => {
        const errors = document.querySelectorAll('[class*=error],[class*=Error],[role=alert],[aria-invalid],[class*=invalid],[class*=Invalid]');
        return Array.from(errors).map(e => ({
            tag: e.tagName,
            text: e.textContent.trim().substring(0, 100),
            className: e.className.substring(0, 60),
            visible: e.offsetWidth > 0
        }));
    }""")
    print(f"\nValidation messages: {json.dumps(validation_msgs)}")

    print(f"\nClicking submit button...")
    logs.clear()
    requests.clear()
    submit = page.locator("button[type='submit']").last
    submit.click()
    time.sleep(2)

    print(f"Console logs after submit: {logs}")
    print(f"Network requests after submit: {requests}")

    # Check for error messages that appeared after submit
    after_submit = page.evaluate("""() => {
        const errors = document.querySelectorAll('[class*=error],[class*=Error],[role=alert],[aria-live]');
        return Array.from(errors).filter(e => e.offsetWidth > 0).map(e => ({
            text: e.textContent.trim().substring(0, 200),
            className: e.className.substring(0, 60)
        }));
    }""")
    print(f"\nMessages after submit: {json.dumps(after_submit)}")

    print(f"\nURL: {page.url}")
    ctx.close()
    print("DONE")
