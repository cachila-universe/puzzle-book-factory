"""Probe KDP series modal — click "Add to series", inspect modal, click "Create series"."""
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

    # Fill minimum required fields
    page.fill("#data-print-book-title", "Test Series Probe Book")
    page.fill("#data-print-book-primary-author-last-name", "ProbeAuthor")
    time.sleep(1)

    # ── 1. Click "Add to series" ──────────────────────────────────────
    print("=== CLICKING 'Add to series' ===")
    add_btn = page.locator("button:has-text('Add to series')").first
    add_btn.click()
    time.sleep(3)

    # ── 2. Inspect the modal ──────────────────────────────────────────
    print("\n=== SERIES MODAL CONTENT ===")
    modal_content = page.evaluate("""() => {
        const modal = document.querySelector('.a-popover-modal[style*=""] .a-popover-inner, #a-popover-content-3');
        if (!modal) return { found: false };

        // Get all interactive elements
        const buttons = Array.from(modal.querySelectorAll('button, a, [role="button"], span.a-button'));
        const inputs = Array.from(modal.querySelectorAll('input, select, textarea'));

        return {
            found: true,
            fullText: modal.textContent?.trim()?.substring(0, 500),
            innerHTML: modal.innerHTML?.substring(0, 2000),
            buttons: buttons.map(b => ({
                tag: b.tagName,
                text: b.textContent?.trim()?.substring(0, 60),
                id: b.id,
                className: b.className?.substring?.(0, 80) || '',
                visible: b.offsetParent !== null,
                disabled: b.disabled,
            })),
            inputs: inputs.map(i => ({
                tag: i.tagName,
                type: i.type,
                id: i.id,
                placeholder: i.placeholder,
                visible: i.offsetParent !== null,
            })),
        };
    }""")
    print(json.dumps(modal_content, indent=2))

    # ── 3. Click "Create series" ──────────────────────────────────────
    print("\n=== CLICKING 'Create series' ===")
    try:
        create_btn = page.locator(".a-popover-modal button:has-text('Create series'), .a-popover-modal span:has-text('Create series') button").first
        if not create_btn.count():
            # Try broader selector
            create_btn = page.locator("button:has-text('Create series')").first
        if create_btn.count():
            print(f"'Create series' button found, visible={create_btn.is_visible()}")
            create_btn.click()
            time.sleep(5)

            # Check what appeared after clicking Create
            after_create = page.evaluate("""() => {
                const result = {};

                // Check for navigation (might have navigated to series setup page)
                result.url = window.location.href;

                // Check for visible inputs in modal or anywhere new
                const modals = document.querySelectorAll('.a-popover-modal');
                result.modalCount = modals.length;

                const visibleModals = Array.from(modals).filter(m => m.offsetWidth > 0);
                result.visibleModalCount = visibleModals.length;

                if (visibleModals.length > 0) {
                    const modal = visibleModals[0];
                    result.modalText = modal.textContent?.trim()?.substring(0, 500);
                    result.modalInputs = Array.from(modal.querySelectorAll('input, select, textarea'))
                        .filter(i => i.offsetParent !== null)
                        .map(i => ({
                            tag: i.tagName, type: i.type, id: i.id,
                            name: i.name, placeholder: i.placeholder,
                            value: i.value,
                        }));
                    result.modalButtons = Array.from(modal.querySelectorAll('button'))
                        .filter(b => b.offsetParent !== null)
                        .map(b => ({
                            text: b.textContent?.trim()?.substring(0, 60),
                            id: b.id, disabled: b.disabled,
                        }));
                }

                // Check main page for new visible inputs
                const seriesSection = document.getElementById('section-series');
                if (seriesSection) {
                    result.seriesInputs = Array.from(seriesSection.querySelectorAll('input'))
                        .filter(i => i.offsetParent !== null && i.type !== 'hidden')
                        .map(i => ({
                            type: i.type, id: i.id, name: i.name,
                            placeholder: i.placeholder,
                        }));
                }

                return result;
            }""")
            print(json.dumps(after_create, indent=2))

            # If a series name input appeared, try filling it
            print("\n=== TRYING TO FILL SERIES NAME ===")
            series_name_inputs = page.locator(".a-popover-modal input[type='text']:visible, #section-series input[type='text']:visible").all()
            print(f"Visible text inputs in modal/series: {len(series_name_inputs)}")
            for i, inp in enumerate(series_name_inputs):
                ph = inp.get_attribute("placeholder") or ""
                _id = inp.get_attribute("id") or ""
                print(f"  [{i}] id='{_id}' placeholder='{ph}'")

        else:
            print("'Create series' button NOT FOUND — trying JS click on 'New series' option")
            # Might be a card/option to click, not a button
            page.evaluate("""() => {
                const modal = document.querySelector('.a-popover-modal');
                if (!modal) return;
                const allels = modal.querySelectorAll('*');
                allels.forEach(el => {
                    if (el.textContent?.trim()?.startsWith('Create series') ||
                        el.textContent?.trim()?.startsWith('New series')) {
                        el.click();
                    }
                });
            }""")
            time.sleep(3)

    except Exception as e:
        print(f"Error: {e}")

    # ── 4. Final state ────────────────────────────────────────────────
    print(f"\n=== FINAL STATE ===")
    print(f"URL: {page.url}")

    # Dismiss modals so we can check categories
    page.evaluate("""() => {
        const lgtbox = document.getElementById('a-popover-lgtbox');
        if (lgtbox) lgtbox.style.display = 'none';
        document.querySelectorAll('.a-modal-scroller').forEach(el => el.style.display = 'none');
        document.querySelectorAll('.a-popover-modal').forEach(el => el.style.display = 'none');
        document.querySelectorAll('.a-popover-bg').forEach(el => el.style.display = 'none');
    }""")
    time.sleep(1)

    # Check categories button state with modals dismissed
    cat_state = page.evaluate("""() => {
        const btn = document.getElementById('categories-modal-button');
        return {
            disabled: btn?.disabled,
            wrapperClass: btn?.closest('.a-button')?.className?.substring?.(0, 80),
        };
    }""")
    print(f"Categories button after modal dismiss: {json.dumps(cat_state)}")

    # Try force-enabling and clicking
    page.evaluate("""() => {
        const btn = document.getElementById('categories-modal-button');
        if (btn) { btn.disabled = false;
            const w = btn.closest('.a-button');
            if (w) { w.classList.remove('a-button-disabled'); w.classList.add('a-button-base'); }
        }
    }""")
    page.locator("#categories-modal-button").click(timeout=5000)
    time.sleep(5)

    cat_modal2 = page.evaluate("""() => {
        const modals = document.querySelectorAll('.a-popover-modal, [role="dialog"]');
        const visible = Array.from(modals).filter(m => m.offsetWidth > 0);
        return visible.map(m => ({
            id: m.id, text: m.textContent?.trim()?.substring(0, 300),
            width: m.offsetWidth, height: m.offsetHeight,
        }));
    }""")
    print(f"\nCategories modals: {len(cat_modal2)}")
    for m in cat_modal2[:3]:
        print(json.dumps(m, indent=2))

    print("\nDONE")
    ctx.close()
