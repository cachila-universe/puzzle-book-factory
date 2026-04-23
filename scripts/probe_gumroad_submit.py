"""Test different input strategies on /products/new to find what Gumroad accepts."""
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
    page.goto("https://gumroad.com/products/new", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)
    print("Initial URL:", page.url)

    # Strategy: DON'T click Digital product radio at all
    # Just fill name + price with click+type (not .fill), THEN click submit

    name_inp = page.locator("input[placeholder='Name of product']").first
    price_inp = page.locator("input[placeholder='Price your product']").first

    # Use click + press_sequentially to fire real keyboard events
    name_inp.click()
    time.sleep(0.3)
    name_inp.press_sequentially("TEST PROBE REACT FIX", delay=30)
    time.sleep(0.5)

    price_inp.click()
    time.sleep(0.3)
    price_inp.press_sequentially("4.99", delay=30)
    time.sleep(0.5)

    # Check current React state of the inputs
    react_state = page.evaluate("""() => {
        const name = document.querySelector('input[placeholder="Name of product"]');
        const price = document.querySelector('input[placeholder="Price your product"]');
        return {
            name_value: name?.value,
            price_value: price?.value,
            submit_disabled: document.querySelector('button[type=submit]:not([class*=all-unset])')?.disabled
        };
    }""")
    print(f"React state before submit: {react_state}")

    # Click the visible submit button
    submit = page.locator("button[type='submit']").last
    print(f"Submit visible: {submit.is_visible()}, text: '{(submit.text_content() or '').strip()}'")
    submit.click()
    print("Clicked submit, waiting for navigation...")

    # Poll URL for 20 seconds
    for i in range(20):
        time.sleep(1)
        url = page.url
        print(f"  t+{i+1}s: {url}")
        if "/edit" in url or "/products/" in url and url != "https://gumroad.com/products/new":
            print("NAVIGATION SUCCESS!")
            break
    else:
        print("NAVIGATION FAILED after 20 seconds")
        # Check if any network requests happened
        print(f"Final URL: {page.url}")

    ctx.close()
    print("DONE")
