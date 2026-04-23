"""Click series button on KDP and probe what happens. Also try to enable categories."""
import time
import json
from playwright.sync_api import sync_playwright

PROFILE = "data/browser_profiles/amazon_kdp"
URL = "https://kdp.amazon.com/en_US/title-setup/paperback/new/details"


def main():
    outf = open("output/debug_screenshots/kdp_interact_output.txt", "w")
    def log(msg):
        print(msg)
        outf.write(msg + "\n")
        outf.flush()

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=PROFILE,
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0]
        page.goto(URL, timeout=30000, wait_until="domcontentloaded")
        time.sleep(8)

        # === TEST 1: CKEditor description fill ===
        log("=" * 60)
        log("TEST 1: CKEditor description fill")
        log("=" * 60)
        try:
            # Access the CKEditor iframe
            iframe_el = page.query_selector("iframe.cke_wysiwyg_frame")
            if iframe_el:
                frame = iframe_el.content_frame()
                if frame:
                    body = frame.query_selector("body")
                    log(f"  iframe body found: {body is not None}")
                    log(f"  body contentEditable: {body.get_attribute('contenteditable') if body else 'N/A'}")
                    # Try setting innerHTML
                    frame.evaluate("document.body.innerHTML = '<p>Test description from probe</p>'")
                    time.sleep(1)
                    content = frame.evaluate("document.body.innerHTML")
                    log(f"  After set innerHTML: {content[:200]}")
                    # Also sync the hidden input
                    page.evaluate("""() => {
                        const hidden = document.querySelector('input[name="data[print_book][description]"]');
                        if (hidden) hidden.value = document.querySelector('iframe.cke_wysiwyg_frame').contentDocument.body.innerHTML;
                    }""")
                    log("  Synced to hidden input")
                else:
                    log("  ERROR: Could not get content frame from iframe")
            else:
                log("  ERROR: iframe.cke_wysiwyg_frame not found")
        except Exception as e:
            log(f"  ERROR: {e}")

        # === TEST 2: Click series button ===
        log("")
        log("=" * 60)
        log("TEST 2: Series button click")
        log("=" * 60)
        try:
            series_btn = page.query_selector("#a-autoid-2-announce")
            if series_btn:
                log(f"  Series button text: {(series_btn.text_content() or '').strip()}")
                series_btn.click()
                time.sleep(2)

                # Check what happened
                series_state = page.evaluate("""() => {
                    const title = document.getElementById('data-print-book-series-title');
                    const num = document.getElementById('data-print-book-series-number');
                    
                    // Also look for any newly visible inputs
                    const section = document.getElementById('add_series_button');
                    const parent = section?.parentElement;
                    const allInputs = parent ? parent.querySelectorAll('input') : [];
                    
                    return {
                        titleField: title ? {
                            type: title.type,
                            visible: title.offsetWidth > 0,
                            display: window.getComputedStyle(title).display
                        } : 'NOT FOUND',
                        numField: num ? {
                            type: num.type,
                            visible: num.offsetWidth > 0,
                            display: window.getComputedStyle(num).display
                        } : 'NOT FOUND',
                        parentInputs: Array.from(allInputs).map(i => ({
                            id: i.id,
                            type: i.type,
                            visible: i.offsetWidth > 0,
                            name: i.name
                        })),
                        // Check for new visible elements in series area
                        newElements: (() => {
                            const seriesArea = document.querySelector('[data-action="add-title-to-series"]')?.closest('.a-row') || document.getElementById('add_series_button')?.closest('.a-row');
                            if (!seriesArea) return 'no series area found';
                            return seriesArea.innerHTML.slice(0, 2000);
                        })()
                    };
                }""")
                log(json.dumps(series_state, indent=2))

                page.screenshot(path="output/debug_screenshots/kdp_after_series_click.png", full_page=True)
                log("  Screenshot saved: kdp_after_series_click.png")
            else:
                # Try alternative selectors
                alt_btn = page.query_selector('button[data-test-id="add-series-details-button"]')
                log(f"  #a-autoid-2-announce not found. Alt button: {alt_btn is not None}")
                if alt_btn:
                    alt_btn.click()
                    time.sleep(2)
        except Exception as e:
            log(f"  ERROR: {e}")

        # === TEST 3: Categories ===
        log("")
        log("=" * 60)
        log("TEST 3: Categories button state")
        log("=" * 60)
        try:
            # Try clicking marketplace to trigger enable
            mkt = page.query_selector('select[name="data[print_book][home_marketplace]"]')
            if mkt:
                page.select_option('select[name="data[print_book][home_marketplace]"]', "us")
                time.sleep(2)
                
                cat_state = page.evaluate("""() => {
                    const btn = document.getElementById('categories-modal-button');
                    const wrapper = btn?.closest('.a-button');
                    return {
                        disabled: btn ? btn.disabled : 'N/A',
                        wrapperClass: wrapper ? wrapper.className : 'N/A',
                        wrapperAriaDisabled: wrapper ? wrapper.getAttribute('aria-disabled') : 'N/A',
                        parentHTML: btn?.parentElement?.parentElement?.innerHTML?.slice(0, 500) || 'N/A'
                    };
                }""")
                log(f"  After marketplace re-select: {json.dumps(cat_state, indent=2)}")

                # Try clicking the button anyway (even if disabled) to see what happens
                cat_btn = page.query_selector("#categories-modal-button")
                if cat_btn:
                    # Try to enable it via JS
                    page.evaluate("""() => {
                        const btn = document.getElementById('categories-modal-button');
                        if (btn) {
                            btn.disabled = false;
                            const wrapper = btn.closest('.a-button');
                            if (wrapper) {
                                wrapper.classList.remove('a-button-disabled');
                                wrapper.setAttribute('aria-disabled', 'false');
                            }
                        }
                    }""")
                    time.sleep(1)
                    cat_btn.click()
                    time.sleep(3)

                    # Check if modal opened
                    modal_state = page.evaluate("""() => {
                        const modals = document.querySelectorAll('.a-modal-scroller, [role="dialog"], .a-popover');
                        return Array.from(modals).map(m => ({
                            tag: m.tagName,
                            id: m.id || '',
                            className: (m.className || '').toString().slice(0, 100),
                            visible: m.offsetWidth > 0 && m.offsetHeight > 0,
                            innerHTML: m.innerHTML?.slice(0, 500) || ''
                        }));
                    }""")
                    log(f"  After force-click categories: {json.dumps(modal_state, indent=2)}")
                    page.screenshot(path="output/debug_screenshots/kdp_after_cat_click.png", full_page=True)
                    log("  Screenshot saved: kdp_after_cat_click.png")
        except Exception as e:
            log(f"  ERROR: {e}")

        outf.close()
        ctx.close()


if __name__ == "__main__":
    main()
