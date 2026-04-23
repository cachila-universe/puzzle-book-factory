"""Probe: series button modals and deeper categories investigation."""
import time
import json
from playwright.sync_api import sync_playwright

PROFILE = "data/browser_profiles/amazon_kdp"
URL = "https://kdp.amazon.com/en_US/title-setup/paperback/new/details"


def main():
    outf = open("output/debug_screenshots/kdp_series_cat_output.txt", "w")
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
        page.goto(URL, timeout=30000, wait_until="networkidle")
        time.sleep(10)  # Extra wait for all AJAX

        # Fill basic fields first
        page.fill("#data-print-book-title", "Test Puzzle Book")
        page.fill("#data-print-book-primary-author-first-name", "John")
        page.fill("#data-print-book-primary-author-last-name", "Doe")
        time.sleep(2)

        # === SERIES: Click button and check for ALL modals/popovers ===
        log("=" * 60)
        log("SERIES: After clicking button - check modals/popovers")
        log("=" * 60)

        page.click('button[data-test-id="add-series-details-button"]')
        time.sleep(3)

        modals = page.evaluate("""() => {
            // Check ALL modals, popovers, dialogs
            const results = {};
            
            // a-popover elements
            const popovers = document.querySelectorAll('.a-popover, [role="dialog"], .a-modal-scroller');
            results.popovers = Array.from(popovers).map(p => ({
                id: p.id || '',
                visible: p.offsetWidth > 0 && p.offsetHeight > 0,
                display: window.getComputedStyle(p).display,
                innerHTML: p.innerHTML?.slice(0, 500) || ''
            }));

            // The series-controls div might have its own React portal or component
            const seriesControls = document.querySelector('.series-controls');
            if (seriesControls) {
                results.seriesControlsHTML = seriesControls.innerHTML.slice(0, 2000);
                results.seriesControlsVisible = seriesControls.offsetWidth > 0;
            }

            // Check for any newly appeared input/combobox/autocomplete
            const allInputs = document.querySelectorAll('input:not([type=hidden])');
            results.visibleInputs = Array.from(allInputs)
                .filter(i => i.offsetWidth > 0 && i.offsetHeight > 0)
                .map(i => ({
                    id: i.id || '',
                    name: i.name || '',
                    type: i.type,
                    placeholder: i.placeholder?.slice(0, 50) || '',
                    className: (i.className || '').toString().slice(0, 100),
                    role: i.getAttribute('role') || '',
                    ariaLabel: i.getAttribute('aria-label') || ''
                }));

            // Check for combobox or autocomplete elements
            const combos = document.querySelectorAll('[role="combobox"], [role="listbox"], .a-search, .autocomplete');
            results.comboboxes = Array.from(combos).map(c => ({
                tag: c.tagName,
                id: c.id || '',
                visible: c.offsetWidth > 0,
                className: (c.className || '').toString().slice(0, 100)
            }));

            return results;
        }""")
        log(json.dumps(modals, indent=2))

        # === CATEGORIES: Full investigation ===
        log("\n" + "=" * 60)
        log("CATEGORIES: Full investigation")
        log("=" * 60)

        # Check all disabled buttons and their surrounding context
        cat_context = page.evaluate("""() => {
            const results = {};
            
            // Get the full categories section HTML
            const catBtn = document.getElementById('categories-modal-button');
            const catSection = catBtn?.closest('.form-field, .a-section, .a-row');
            results.catSectionHTML = catSection?.innerHTML?.slice(0, 2000) || 'not found';
            results.catSectionId = catSection?.id || '';
            results.catSectionClass = (catSection?.className || '').toString();
            
            // Check if there are any error messages or loading indicators
            const loadings = document.querySelectorAll('.a-spinner, .loading, [aria-busy="true"]');
            results.loadingElements = Array.from(loadings).map(l => ({
                tag: l.tagName,
                id: l.id || '',
                visible: l.offsetWidth > 0
            }));

            // Check the full form validation state
            const form = catBtn?.closest('form');
            results.formAction = form?.action?.slice(0, 200) || 'no form';
            results.formId = form?.id || '';

            // Look for bisac or category search inputs
            const bisac = document.querySelectorAll('[id*="bisac"], [name*="bisac"], [id*="category"], [name*="category"]');
            results.bisacElements = Array.from(bisac).map(b => ({
                tag: b.tagName,
                id: b.id || '',
                name: b.name || '',
                type: b.type || '',
                visible: b.offsetWidth > 0
            }));

            return results;
        }""")
        log(json.dumps(cat_context, indent=2))

        page.screenshot(path="output/debug_screenshots/kdp_series_cat.png", full_page=True)
        log("\nScreenshot saved")

        outf.close()
        ctx.close()


if __name__ == "__main__":
    main()
