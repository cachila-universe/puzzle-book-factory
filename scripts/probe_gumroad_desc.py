"""Test what methods actually work to fill Gumroad's TipTap editor."""
import sys, os, time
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
    page.goto("https://gumroad.com/products/hjjql/edit", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)

    test_text = "THIS IS A TEST DESCRIPTION from automation."

    # Method 1: execCommand insertText
    print("=== Method 1: execCommand('insertText') ===")
    result1 = page.evaluate("""(text) => {
        const el = document.querySelector("div[aria-label='Description'][contenteditable='true']");
        if (!el) return 'NOT FOUND';
        el.focus();
        document.execCommand('selectAll', false, null);
        document.execCommand('insertText', false, text);
        return 'Content: ' + el.textContent.substring(0, 100);
    }""", test_text)
    print(result1)
    time.sleep(2)

    # Check if it persisted
    check1 = page.evaluate("""() => {
        const el = document.querySelector("div[aria-label='Description'][contenteditable='true']");
        return el ? el.textContent.substring(0, 100) : 'NOT FOUND';
    }""")
    print(f"After wait: {check1}")

    # Method 2: If method 1 didn't work, try keyboard approach
    if test_text not in check1:
        print("\n=== Method 2: click + keyboard.type ===")
        editor = page.locator("div[aria-label='Description'][contenteditable='true']").first
        editor.click()
        time.sleep(0.5)
        page.keyboard.press("Meta+a")
        page.keyboard.press("Delete")
        time.sleep(0.3)
        page.keyboard.type("METHOD 2 TEST", delay=20)
        time.sleep(1)
        check2 = page.evaluate("""() => {
            const el = document.querySelector("div[aria-label='Description'][contenteditable='true']");
            return el ? el.textContent.substring(0, 100) : 'NOT FOUND';
        }""")
        print(f"After keyboard.type: {check2}")

    # Method 3: Playwright fill()
    if test_text not in check1:
        print("\n=== Method 3: locator.fill() ===")
        try:
            editor = page.locator("div[aria-label='Description'][contenteditable='true']").first
            editor.fill("METHOD 3 TEST FILL")
            time.sleep(1)
            check3 = page.evaluate("""() => {
                const el = document.querySelector("div[aria-label='Description'][contenteditable='true']");
                return el ? el.textContent.substring(0, 100) : 'NOT FOUND';
            }""")
            print(f"After fill: {check3}")
        except Exception as e:
            print(f"fill() failed: {e}")

    # Method 4: type() on locator directly
    print("\n=== Method 4: locator.press_sequentially() ===")
    try:
        editor = page.locator("div[aria-label='Description'][contenteditable='true']").first
        editor.click()
        time.sleep(0.3)
        page.keyboard.press("Meta+a")
        page.keyboard.press("Backspace")
        time.sleep(0.3)
        editor.press_sequentially("METHOD 4 press_sequentially", delay=10)
        time.sleep(1)
        check4 = page.evaluate("""() => {
            const el = document.querySelector("div[aria-label='Description'][contenteditable='true']");
            return el ? el.textContent.substring(0, 100) : 'NOT FOUND';
        }""")
        print(f"After press_sequentially: {check4}")
    except Exception as e:
        print(f"press_sequentially failed: {e}")

    input("\nPress Enter to close...")
    ctx.close()
