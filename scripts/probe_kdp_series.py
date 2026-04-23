"""Probe KDP series creation flow — click "Add to series" and inspect what opens."""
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

    # First fill required fields so categories button might enable
    page.fill("#data-print-book-title", "Test Title For Series Probe")
    page.fill("#data-print-book-primary-author-last-name", "Test Author")
    time.sleep(2)

    # ── 1. CLICK "Add to series" BUTTON ───────────────────────────────
    print("\n=== CLICKING 'Add to series' ===")
    try:
        add_series_btn = page.locator("#add_series_button button, button:has-text('Add to series')").first
        if add_series_btn.count():
            print(f"Button found, visible={add_series_btn.is_visible()}")
            add_series_btn.click()
            time.sleep(3)

            # Check what appeared
            after_click = page.evaluate("""() => {
                const result = {};

                // Check if series_info section became visible
                const seriesInfo = document.getElementById('series_info');
                result.seriesInfoVisible = seriesInfo ? seriesInfo.offsetParent !== null : false;
                result.seriesInfoDisplay = seriesInfo ? window.getComputedStyle(seriesInfo).display : 'N/A';

                // Check for any visible modal/popup
                const modals = document.querySelectorAll('[role="dialog"], .a-popover-modal, .a-popover-wrapper');
                result.visibleModals = Array.from(modals).filter(m => m.offsetWidth > 0).map(m => ({
                    tag: m.tagName, id: m.id,
                    className: m.className?.substring?.(0, 80),
                    offsetHeight: m.offsetHeight,
                    innerHTML: m.innerHTML?.substring(0, 500),
                }));

                // Check all visible inputs in series section
                const section = document.getElementById('section-series');
                if (section) {
                    const inputs = section.querySelectorAll('input:not([type="hidden"])');
                    result.visibleInputs = Array.from(inputs).filter(i => i.offsetParent !== null).map(i => ({
                        type: i.type, id: i.id, name: i.name,
                        placeholder: i.placeholder,
                        value: i.value,
                    }));

                    // Check ALL inputs (including hidden)
                    const allInputs = section.querySelectorAll('input');
                    result.allInputs = Array.from(allInputs).map(i => ({
                        type: i.type, id: i.id, name: i.name,
                        value: i.value,
                        visible: i.offsetParent !== null,
                        display: window.getComputedStyle(i).display,
                    }));
                }

                // Check for newly visible form elements
                const newElements = section?.querySelectorAll('*:not([style*="display: none"])');
                result.newly_visible = [];
                if (newElements) {
                    newElements.forEach(el => {
                        if (el.offsetParent && (el.tagName === 'INPUT' || el.tagName === 'SELECT' ||
                            el.tagName === 'BUTTON' || el.tagName === 'TEXTAREA')) {
                            result.newly_visible.push({
                                tag: el.tagName, id: el.id, type: el.type,
                                text: el.textContent?.trim()?.substring(0, 60),
                                placeholder: el.placeholder,
                            });
                        }
                    });
                }

                // Check for ajax requests loading UI
                result.addBtnVisible = document.getElementById('add_series_button')?.offsetParent !== null;

                return result;
            }""")
            print(json.dumps(after_click, indent=2))

            # Now probe the entire series section HTML
            series_html = page.evaluate("""() => {
                const section = document.getElementById('series-field');
                return section ? section.innerHTML.substring(0, 3000) : 'NOT FOUND';
            }""")
            print(f"\nSeries field HTML (first 3000 chars):\n{series_html[:3000]}")

        else:
            print("Add to series button NOT FOUND")
    except Exception as e:
        print(f"Error: {e}")

    # ── 2. WAIT and check if a dialog/overlay appeared ────────────────
    print("\n=== CHECKING FOR SERIES CREATION DIALOG ===")
    time.sleep(3)
    dialog_check = page.evaluate("""() => {
        // Check for any new popover, dialog, or overlay
        const overlays = document.querySelectorAll(
            '[role="dialog"], .a-popover-modal, .a-popover-wrapper, .a-box.a-spacing-none, ' +
            'div[style*="z-index"]'
        );
        const visible = Array.from(overlays).filter(o => {
            const style = window.getComputedStyle(o);
            return o.offsetWidth > 0 && style.display !== 'none' && style.visibility !== 'hidden';
        });

        return visible.map(o => ({
            tag: o.tagName, id: o.id,
            className: o.className?.substring?.(0, 100),
            text: o.textContent?.trim()?.substring(0, 200),
            childCount: o.children.length,
        }));
    }""")
    print(f"Visible overlays: {len(dialog_check)}")
    for d in dialog_check[:5]:
        print(json.dumps(d, indent=2))

    # ── 3. Check for inline form fields in the series section ─────────
    print("\n=== INLINE SERIES FORM ===")
    inline_form = page.evaluate("""() => {
        const section = document.getElementById('section-series');
        if (!section) return { found: false };

        // Get all visible text inputs and selects
        const controls = section.querySelectorAll('input[type="text"], select, textarea');
        return {
            found: true,
            controls: Array.from(controls).map(c => ({
                tag: c.tagName,
                type: c.type,
                id: c.id,
                name: c.name,
                visible: c.offsetParent !== null,
                value: c.value,
                placeholder: c.placeholder,
                parentId: c.parentElement?.id,
                parentDisplay: window.getComputedStyle(c.parentElement).display,
            })),
        };
    }""")
    print(json.dumps(inline_form, indent=2))

    # ── 4. CHECK CATEGORIES BUTTON STATE AGAIN (now that fields are filled) ──
    print("\n=== CATEGORIES BUTTON (after filling fields) ===")
    cat_state = page.evaluate("""() => {
        const btn = document.getElementById('categories-modal-button');
        const wrapper = btn?.closest('.a-button');
        return {
            text: btn?.textContent?.trim(),
            disabled: btn?.disabled,
            wrapperClass: wrapper?.className?.substring?.(0, 80),
            ariaDisabled: wrapper?.getAttribute('aria-disabled'),
        };
    }""")
    print(json.dumps(cat_state, indent=2))

    # Try enabling and clicking again now that title is filled
    page.evaluate("""() => {
        const btn = document.getElementById('categories-modal-button');
        if (btn) {
            btn.disabled = false;
            const wrapper = btn.closest('.a-button');
            if (wrapper) {
                wrapper.classList.remove('a-button-disabled');
                wrapper.classList.add('a-button-base');
                wrapper.setAttribute('aria-disabled', 'false');
            }
        }
    }""")
    time.sleep(1)
    page.locator("#categories-modal-button").click()
    time.sleep(5)

    # Check what opened this time
    cat_modal = page.evaluate("""() => {
        const modals = document.querySelectorAll('[role="dialog"], .a-popover-modal, .a-popover-wrapper');
        const visible = Array.from(modals).filter(m => m.offsetWidth > 0);
        return visible.map(m => ({
            tag: m.tagName,
            id: m.id,
            className: m.className?.substring?.(0, 100),
            width: m.offsetWidth,
            height: m.offsetHeight,
            text: m.textContent?.trim()?.substring(0, 500),
        }));
    }""")
    print(f"\nModals after clicking categories: {len(cat_modal)}")
    for m in cat_modal[:3]:
        print(json.dumps(m, indent=2))

    # Check iframes that might have loaded
    iframes = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('iframe')).map(f => ({
            src: f.src?.substring(0, 200),
            title: f.title,
            visible: f.offsetParent !== null,
            width: f.offsetWidth,
            height: f.offsetHeight,
        }));
    }""")
    print(f"\nIframes on page: {len(iframes)}")
    for f in iframes:
        print(json.dumps(f))

    # Check if React rendered a component for categories
    react_cat = page.evaluate("""() => {
        const reactRoot = document.querySelector('.react-categories');
        if (!reactRoot) return { found: false };
        return {
            found: true,
            innerHTML: reactRoot.innerHTML?.substring(0, 1000),
            childCount: reactRoot.children.length,
        };
    }""")
    print(f"\nReact categories component:")
    print(json.dumps(react_cat, indent=2))

    print("\nDONE — closing browser")
    ctx.close()
