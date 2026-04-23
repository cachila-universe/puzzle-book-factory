"""Deep probe of B&N Press form after choosing Print Book.

Run:  python scripts/probe_bn_form.py

Opens the B&N Press builder with the saved session, selects Print Book,
advances to the form, then dumps every visible input/select/textarea/
contenteditable element and takes a screenshot.
"""
import time
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from playwright.sync_api import sync_playwright

OUT_DIR = "output/debug_screenshots"
os.makedirs(OUT_DIR, exist_ok=True)

outf = open(f"{OUT_DIR}/bn_form_probe.txt", "w")

def log(msg):
    print(msg)
    outf.write(msg + "\n")
    outf.flush()


def dump_elements(page, label=""):
    """Dump all visible form-like elements."""
    elements = page.evaluate("""() => {
        const all = document.querySelectorAll(
            'input, textarea, button, select, [contenteditable="true"], label, a'
        );
        return Array.from(all)
            .filter(e => e.offsetWidth > 0 && e.offsetHeight > 0)
            .map(e => ({
                tag: e.tagName,
                id: e.id || '',
                name: e.name || '',
                type: e.type || '',
                className: (e.className || '').toString().slice(0, 150),
                placeholder: e.placeholder || '',
                value: e.value ? e.value.slice(0, 60) : '',
                text: ['BUTTON', 'A', 'LABEL', 'DIV', 'SPAN'].includes(e.tagName)
                    ? e.textContent?.trim().slice(0, 100) : '',
                href: e.tagName === 'A' ? (e.href || '').slice(0, 120) : '',
                contentEditable: e.contentEditable === 'true',
                role: e.getAttribute('role') || '',
                ariaLabel: e.getAttribute('aria-label') || '',
                accept: e.accept || '',
                forAttr: e.tagName === 'LABEL' ? (e.htmlFor || '') : '',
                dataTestId: e.getAttribute('data-test-id') || e.getAttribute('data-testid') || '',
            }));
    }""")
    log(f"\n{'='*60}")
    log(f"ELEMENTS ({label}) — {len(elements)} visible")
    log(f"{'='*60}")
    log(json.dumps(elements, indent=2))
    return elements


def dump_iframes(page, label=""):
    """Check for iframes that might contain form fields."""
    iframes = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('iframe')).map(f => ({
            src: f.src || '',
            id: f.id || '',
            name: f.name || '',
            width: f.offsetWidth,
            height: f.offsetHeight,
        }));
    }""")
    log(f"\n--- IFRAMES ({label}) ---")
    log(json.dumps(iframes, indent=2))


def dump_page_info(page, label=""):
    log(f"\n--- PAGE INFO ({label}) ---")
    log(f"URL: {page.url}")
    log(f"Title: {page.title()}")
    # Check for React/Angular/Vue
    framework = page.evaluate("""() => {
        const f = [];
        if (window.__REACT_DEVTOOLS_GLOBAL_HOOK__) f.push('React');
        if (window.__NEXT_DATA__) f.push('Next.js');
        if (window.ng) f.push('Angular');
        if (window.__VUE__) f.push('Vue');
        if (window.Ember) f.push('Ember');
        return f;
    }""")
    log(f"Frameworks: {framework}")


with sync_playwright() as pw:
    ctx = pw.chromium.launch_persistent_context(
        user_data_dir="data/browser_profiles/barnes_noble",
        headless=False,
        channel="chrome",
        args=["--disable-blink-features=AutomationControlled"],
        viewport={"width": 1400, "height": 1000},
    )
    page = ctx.pages[0]

    # Step 1: Navigate to the choose-book-type page
    log("Step 1: Navigating to choose-book-type...")
    page.goto(
        "https://press.barnesandnoble.com/build-a-book/choose-book-type",
        timeout=30000,
        wait_until="commit",
    )
    time.sleep(8)

    dump_page_info(page, "choose-book-type")
    dump_elements(page, "choose-book-type")
    dump_iframes(page, "choose-book-type")
    page.screenshot(path=f"{OUT_DIR}/bn_step1_choose.png", full_page=True)

    # Step 2: Try clicking Print Book
    log("\nStep 2: Looking for Print Book option...")
    # Try several selectors
    selectors_print = [
        "button:has-text('Print Book')",
        "label:has-text('Print Book')",
        "a:has-text('Print Book')",
        "div:has-text('Print Book')",
        "[data-test-id*='print']",
        "input[value*='print' i]",
        "label:has-text('Print')",
        "button:has-text('Print')",
    ]
    for sel in selectors_print:
        try:
            loc = page.locator(sel).first
            if loc.count():
                text = loc.text_content() or ""
                log(f"  FOUND: {sel} → text={text[:80]!r}")
        except Exception as e:
            pass

    # Click the first print option
    clicked = False
    for sel in selectors_print[:4]:
        try:
            loc = page.locator(sel).first
            if loc.count():
                loc.click()
                log(f"  CLICKED: {sel}")
                clicked = True
                break
        except Exception:
            pass

    if not clicked:
        log("  !! Could NOT click Print Book — trying all buttons")
        buttons = page.locator("button").all()
        for i, btn in enumerate(buttons):
            try:
                text = btn.text_content() or ""
                log(f"  Button[{i}]: {text[:80]!r}")
            except Exception:
                pass

    time.sleep(4)
    page.screenshot(path=f"{OUT_DIR}/bn_step2_after_print.png", full_page=True)

    # Step 3: Look for Continue/Next
    log("\nStep 3: Looking for Continue/Next...")
    continue_sels = [
        "button:has-text('Continue')",
        "button:has-text('Next')",
        "button:has-text('Start')",
        "a:has-text('Continue')",
        "button[type='submit']",
    ]
    for sel in continue_sels:
        try:
            loc = page.locator(sel).first
            if loc.count():
                text = loc.text_content() or ""
                log(f"  FOUND: {sel} → text={text[:80]!r}")
                loc.click()
                log(f"  CLICKED: {sel}")
                break
        except Exception:
            pass

    time.sleep(6)

    dump_page_info(page, "after-continue")
    dump_elements(page, "after-continue")
    dump_iframes(page, "after-continue")
    page.screenshot(path=f"{OUT_DIR}/bn_step3_form.png", full_page=True)

    # Step 4: Scroll down and capture more
    log("\nStep 4: Scrolling down to find more fields...")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    time.sleep(2)
    dump_elements(page, "scrolled-bottom")
    page.screenshot(path=f"{OUT_DIR}/bn_step4_scrolled.png", full_page=True)

    # Step 5: Try some common B&N form selectors
    log("\nStep 5: Testing specific selectors...")
    test_sels = [
        "input[name='title']",
        "input[id*='title']",
        "input[placeholder*='Title' i]",
        "input[name='subtitle']",
        "input[id*='subtitle']",
        "#title",
        "#bookTitle",
        "input[name*='book']",
        "input[aria-label*='title' i]",
        "input[aria-label*='Title']",
        "input[data-testid*='title' i]",
        "input[name*='name']",
        "textarea",
        "input[type='text']",
        "input[type='file']",
        "select",
    ]
    for sel in test_sels:
        try:
            count = page.locator(sel).count()
            if count > 0:
                # Get more details
                for i in range(min(count, 3)):
                    el = page.locator(sel).nth(i)
                    details = el.evaluate("""e => ({
                        tag: e.tagName,
                        id: e.id,
                        name: e.name,
                        type: e.type,
                        placeholder: e.placeholder,
                        ariaLabel: e.getAttribute('aria-label'),
                        value: (e.value || '').slice(0, 50),
                        visible: e.offsetWidth > 0 && e.offsetHeight > 0,
                    })""")
                    log(f"  {sel}[{i}]: {json.dumps(details)}")
        except Exception:
            pass

    log("\n\nDone — close the browser window to exit.")
    # Keep alive until user closes
    while True:
        time.sleep(1)
        try:
            if not ctx.pages:
                break
        except Exception:
            break

    try:
        ctx.close()
    except Exception:
        pass
    outf.close()
