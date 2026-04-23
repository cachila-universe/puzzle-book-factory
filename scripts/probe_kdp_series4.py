"""Probe KDP: complete series creation flow + try categories after series is set."""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from playwright.sync_api import sync_playwright

PROFILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "browser_profiles", "amazon_kdp")

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        PROFILE, headless=False, channel="chromium",
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    page.goto("https://kdp.amazon.com/en_US/title-setup/paperback/new/details",
              timeout=60000)
    page.wait_for_load_state("domcontentloaded", timeout=30000)
    time.sleep(5)
    print(f"URL: {page.url}")

    # Fill required
    page.fill("#data-print-book-title", "Series Flow Test")
    page.fill("#data-print-book-primary-author-last-name", "TestAuthor")
    time.sleep(1)

    # ── SERIES FLOW ───────────────────────────────────────────────────
    print("\n=== STEP 1: Click 'Add to series' ===")
    page.locator("button:has-text('Add to series')").first.click()
    time.sleep(3)

    print("=== STEP 2: Click 'Create series' ===")
    # The "Create series" is inside a span.a-button — click via JS to avoid stale ref
    page.evaluate("""() => {
        const popover = document.getElementById('a-popover-content-3') ||
                        document.querySelector('.a-popover-modal .a-popover-inner');
        if (!popover) return;
        const btns = popover.querySelectorAll('button, span.a-button a, span.a-button input');
        for (const b of btns) {
            if (b.textContent?.trim() === 'Create series') { b.click(); return; }
        }
        // Fallback: click the a-button span that wraps "Create series"
        const spans = popover.querySelectorAll('span.a-button');
        for (const s of spans) {
            if (s.textContent?.trim() === 'Create series') {
                const inner = s.querySelector('input, a, button');
                if (inner) inner.click();
                else s.click();
                return;
            }
        }
    }""")
    time.sleep(4)
    print(f"URL: {page.url}")

    # Now we should be on "How is this title related to the series?" screen
    print("\n=== STEP 3: Click 'Main content' ===")
    modal_text = page.evaluate("""() => {
        const modals = document.querySelectorAll('.a-popover');
        for (const m of modals) {
            if (m.offsetWidth > 0) return m.textContent?.trim()?.substring(0, 300);
        }
        return 'NO VISIBLE MODAL';
    }""")
    print(f"Modal text: {modal_text}")

    # Click "Main content" option
    page.evaluate("""() => {
        const modals = document.querySelectorAll('.a-popover');
        for (const m of modals) {
            if (m.offsetWidth === 0) continue;
            const els = m.querySelectorAll('button, a, input, span.a-button, [role="radio"], [role="option"]');
            for (const el of els) {
                const txt = el.textContent?.trim();
                if (txt?.startsWith('Main content')) {
                    el.click();
                    return 'clicked main content';
                }
            }
            // Try clicking any element that has the exact text
            const allEls = m.querySelectorAll('*');
            for (const el of allEls) {
                if (el.textContent?.trim() === 'Main content' && el.children.length === 0) {
                    el.click();
                    return 'clicked leaf main content';
                }
            }
        }
        return 'not found';
    }""")
    time.sleep(4)

    # Check new state
    print("\n=== STEP 4: After Main content click ===")
    after_main = page.evaluate("""() => {
        const result = {};
        result.url = window.location.href;
        const modals = document.querySelectorAll('.a-popover');
        const visModals = Array.from(modals).filter(m => m.offsetWidth > 0);
        result.visibleModals = visModals.map(m => ({
            id: m.id,
            text: m.textContent?.trim()?.substring(0, 400),
        }));

        // Look for newly visible buttons
        result.visibleButtons = [];
        for (const m of visModals) {
            const btns = m.querySelectorAll('button, span.a-button');
            for (const b of btns) {
                if (b.offsetParent !== null) {
                    result.visibleButtons.push({
                        tag: b.tagName,
                        text: b.textContent?.trim()?.substring(0, 60),
                        id: b.id,
                    });
                }
            }
        }

        // Look for inputs in modal
        result.modalInputs = [];
        for (const m of visModals) {
            const inputs = m.querySelectorAll('input[type="text"], textarea, select');
            for (const i of inputs) {
                if (i.offsetParent !== null) {
                    result.modalInputs.push({
                        type: i.type, id: i.id, placeholder: i.placeholder,
                        name: i.name,
                    });
                }
            }
        }

        return result;
    }""")
    print(json.dumps(after_main, indent=2))

    # If there's still a modal with a next step, try clicking whatever "continue" or "next" button
    if after_main.get("visibleButtons"):
        for btn in after_main["visibleButtons"]:
            txt = btn["text"].lower()
            if any(kw in txt for kw in ["continue", "next", "create", "done", "save", "confirm"]):
                print(f"\nClicking button: '{btn['text']}'")
                try:
                    page.locator(f"#{btn['id']}").click(timeout=5000)
                except Exception:
                    page.evaluate(f"""() => {{
                        const el = document.getElementById('{btn["id"]}');
                        if (el) el.click();
                    }}""")
                time.sleep(4)
                break

    # Check series state now
    print("\n=== SERIES STATE AFTER FLOW ===")
    series_state = page.evaluate("""() => {
        return {
            url: window.location.href,
            seriesTitle: document.getElementById('data-print-book-series-title')?.value,
            seriesNum: document.getElementById('data-print-book-series-number')?.value,
            seriesInfoVisible: document.getElementById('series_info')?.offsetParent !== null,
            seriesInfoDisplay: window.getComputedStyle(document.getElementById('series_info') || document.body).display,
            addBtnVisible: document.getElementById('add_series_button')?.offsetParent !== null,
            editBtnVisible: document.getElementById('edit_series_buttons')?.offsetParent !== null,
            seriesTitleDiv: document.getElementById('series_title')?.textContent?.trim(),
            seriesNumberDiv: document.getElementById('series_number')?.textContent?.trim(),
        };
    }""")
    print(json.dumps(series_state, indent=2))

    # Dump full series section
    series_html = page.evaluate("""() => {
        const section = document.getElementById('series-field');
        return section ? section.innerHTML.substring(0, 2000) : 'N/A';
    }""")
    print(f"\nSeries field HTML sample:\n{series_html[:500]}")

    # ── CATEGORIES ────────────────────────────────────────────────────
    print("\n=== DISMISS ANY REMAINING MODALS ===")
    page.evaluate("""() => {
        const lgtbox = document.getElementById('a-popover-lgtbox');
        if (lgtbox) { lgtbox.style.display = 'none'; lgtbox.style.pointerEvents = 'none'; }
        document.querySelectorAll('.a-modal-scroller').forEach(el => {
            el.style.display = 'none'; el.style.pointerEvents = 'none';
        });
        document.querySelectorAll('.a-popover-modal').forEach(el => {
            el.style.display = 'none';
        });
    }""")
    time.sleep(2)

    print("=== CATEGORIES ATTEMPT ===")
    # Check if button is still disabled
    cat_disabled = page.evaluate("""() => {
        const btn = document.getElementById('categories-modal-button');
        return { disabled: btn?.disabled, parentClass: btn?.closest('.a-button')?.className };
    }""")
    print(f"Categories button state: {json.dumps(cat_disabled)}")

    # Force-enable via removing the wrapper class AND the disabled attribute
    page.evaluate("""() => {
        const btn = document.getElementById('categories-modal-button');
        if (btn) {
            btn.removeAttribute('disabled');
            btn.disabled = false;
            const w = btn.closest('.a-button');
            if (w) {
                w.className = 'a-button a-button-base';
                w.removeAttribute('aria-disabled');
            }
        }
    }""")
    time.sleep(1)

    # Use JS click to bypass Playwright's pointer interception check
    print("JS-clicking categories button...")
    page.evaluate("document.getElementById('categories-modal-button')?.click()")
    time.sleep(6)

    # Check if something opened
    cat_result = page.evaluate("""() => {
        const popovers = document.querySelectorAll('.a-popover, [role="dialog"]');
        const visible = Array.from(popovers).filter(p => p.offsetWidth > 0);

        // Also check for any new iframes
        const iframes = document.querySelectorAll('iframe');
        const newIframes = Array.from(iframes).filter(f => f.offsetWidth > 0 && !f.className.includes('cke'));

        // Check React categories component
        const reactCat = document.querySelector('.react-categories');
        const reactHTML = reactCat?.innerHTML?.substring(0, 500) || 'N/A';

        return {
            visiblePopovers: visible.length,
            popoverTexts: visible.map(v => v.textContent?.trim()?.substring(0, 200)),
            newIframes: newIframes.map(f => ({
                src: f.src?.substring(0, 200), title: f.title,
                width: f.offsetWidth, height: f.offsetHeight,
            })),
            reactHTML: reactHTML,
        };
    }""")
    print(json.dumps(cat_result, indent=2))

    # Try checking the network — maybe the categories are loaded via AJAX
    print("\n=== CHECKING FOR REACT CATEGORIES RENDERER ===")
    react_check = page.evaluate("""() => {
        // Check if there's a React root in .react-categories
        const root = document.querySelector('.react-categories');
        if (!root) return { exists: false };

        // Check for React fiber
        const fiberKey = Object.keys(root).find(k => k.startsWith('__reactFiber') || k.startsWith('__reactInternalInstance'));

        return {
            exists: true,
            hasFiber: !!fiberKey,
            childCount: root.children.length,
            innerHTML: root.innerHTML?.substring(0, 500),
            innerText: root.innerText?.substring(0, 200),
        };
    }""")
    print(json.dumps(react_check, indent=2))

    print("\nDONE")
    ctx.close()
