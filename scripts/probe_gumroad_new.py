"""Non-interactive probe: what does /products/new look like right now."""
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
    print("URL:", page.url)
    print("Title:", page.title())

    # All buttons
    btns = page.evaluate("""() => Array.from(document.querySelectorAll('button,input[type=submit]')).map((b,i)=>({
        i, tag:b.tagName, type:b.type||'', text:b.textContent.trim().substring(0,60),
        role:b.getAttribute('role'), visible:b.offsetWidth>0&&b.offsetHeight>0,
        disabled:b.disabled, className:b.className.substring(0,60)
    }))""")
    print(f"\n=== ALL BUTTONS ({len(btns)}):")
    for b in btns:
        print(json.dumps(b))

    # All inputs
    inputs = page.evaluate("""() => Array.from(document.querySelectorAll('input:not([type=hidden])')).map((inp,i)=>({
        i, type:inp.type, placeholder:inp.placeholder, value:inp.value.substring(0,30),
        visible:inp.offsetWidth>0&&inp.offsetHeight>0, id:inp.id
    }))""")
    print(f"\n=== ALL INPUTS ({len(inputs)}):")
    for inp in inputs:
        print(json.dumps(inp))

    # Step: try selecting Digital product
    try:
        digital_btn = page.locator("button[role='radio']:has-text('Digital product')").first
        print(f"\nDigital product button count: {digital_btn.count()}")
        if digital_btn.count():
            digital_btn.click()
            time.sleep(2)
            print("Clicked Digital product")
            # Re-check inputs after click
            inputs2 = page.evaluate("""() => Array.from(document.querySelectorAll('input:not([type=hidden])')).map((inp,i)=>({
                i, type:inp.type, placeholder:inp.placeholder, visible:inp.offsetWidth>0&&inp.offsetHeight>0
            }))""")
            print(f"\n=== INPUTS AFTER DIGITAL CLICK ({len(inputs2)}):")
            for inp in inputs2:
                print(json.dumps(inp))
            # Check submit buttons
            btns2 = page.evaluate("""() => Array.from(document.querySelectorAll('button[type=submit]')).map((b,i)=>({
                i, text:b.textContent.trim().substring(0,60), visible:b.offsetWidth>0&&b.offsetHeight>0, disabled:b.disabled
            }))""")
            print(f"\n=== SUBMIT BUTTONS AFTER CLICK ({len(btns2)}):")
            for b in btns2:
                print(json.dumps(b))
    except Exception as e:
        print(f"Radio click error: {e}")

    # Fill name and price
    try:
        name_inp = page.locator("input[placeholder='Name of product']").first
        if name_inp.count():
            name_inp.fill("TEST PROBE 123")
            print("\nName filled OK")
    except Exception as e:
        print(f"Name fill error: {e}")

    try:
        price_inp = page.locator("input[placeholder='Price your product']").first
        if price_inp.count():
            price_inp.fill("4.99")
            print("Price filled OK")
    except Exception as e:
        print(f"Price fill error: {e}")

    # Try clicking submit
    btns_final = page.evaluate("""() => Array.from(document.querySelectorAll('button[type=submit]')).map((b,i)=>({
        i, text:b.textContent.trim().substring(0,60), visible:b.offsetWidth>0&&b.offsetHeight>0, disabled:b.disabled
    }))""")
    print(f"\n=== SUBMIT BUTTONS FINAL ({len(btns_final)}):")
    for b in btns_final:
        print(json.dumps(b))

    # Click the last visible submit button
    try:
        all_submits = page.locator("button[type='submit']")
        count = all_submits.count()
        print(f"Total submit buttons: {count}")
        # Find the visible non-empty one
        clicked = False
        for i in range(count - 1, -1, -1):
            btn = all_submits.nth(i)
            txt = btn.text_content() or ""
            vis = btn.is_visible()
            print(f"  submit[{i}]: '{txt.strip()}' visible={vis}")
            if vis and txt.strip():
                btn.click()
                print(f"  Clicked submit[{i}]")
                clicked = True
                break
        if not clicked:
            print("  No visible submit button found, clicking last one")
            all_submits.last.click()
    except Exception as e:
        print(f"Submit click error: {e}")

    # Wait for navigation
    time.sleep(5)
    print(f"\nURL after submit: {page.url}")
    ctx.close()
    print("DONE")
