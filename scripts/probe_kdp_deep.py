"""Deep probe: fill title first, then check series/categories behavior."""
import time
import json
from playwright.sync_api import sync_playwright

PROFILE = "data/browser_profiles/amazon_kdp"
URL = "https://kdp.amazon.com/en_US/title-setup/paperback/new/details"


def main():
    outf = open("output/debug_screenshots/kdp_deep_output.txt", "w")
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
        time.sleep(8)

        # Fill title first
        log("Filling title...")
        page.fill("#data-print-book-title", "Test Puzzle Book")
        time.sleep(1)

        # === SERIES: Click button and dump ALL visible elements in series area ===
        log("\n" + "=" * 60)
        log("SERIES: Clicking Add to series and dumping visible elements")
        log("=" * 60)

        page.click('button[data-test-id="add-series-details-button"]')
        time.sleep(3)

        page.screenshot(path="output/debug_screenshots/kdp_after_series_click2.png", full_page=True)

        series_dump = page.evaluate("""() => {
            const section = document.getElementById('series-field');
            if (!section) return {error: 'no series-field'};

            // Get ALL elements inside
            const allEls = section.querySelectorAll('*');
            const visible = [];
            for (const el of allEls) {
                if (el.offsetWidth > 0 && el.offsetHeight > 0) {
                    visible.push({
                        tag: el.tagName,
                        id: el.id || '',
                        className: (el.className || '').toString().slice(0, 100),
                        type: el.type || '',
                        role: el.getAttribute('role') || '',
                        placeholder: el.placeholder || '',
                        text: el.children.length === 0 ? el.textContent?.trim().slice(0, 60) : '',
                        contentEditable: el.contentEditable === 'true',
                        name: el.name || '',
                        tagType: `${el.tagName}${el.type ? '['+el.type+']' : ''}`
                    });
                }
            }
            return {visibleCount: visible.length, elements: visible};
        }""")
        log(json.dumps(series_dump, indent=2))

        # === CATEGORIES: Check state after title is filled ===
        log("\n" + "=" * 60)
        log("CATEGORIES: State after title filled + wait")
        log("=" * 60)

        time.sleep(3)  # Give it time to enable
        cat_state = page.evaluate("""() => {
            const btn = document.getElementById('categories-modal-button');
            const wrapper = btn?.closest('.a-button');
            return {
                disabled: btn?.disabled,
                wrapperHasDisabled: wrapper?.classList.contains('a-button-disabled'),
                outerHTML: wrapper?.outerHTML?.slice(0, 300) || ''
            };
        }""")
        log(json.dumps(cat_state, indent=2))

        # Try with description and author filled too
        log("\nFilling more fields...")
        # Fill description
        iframe_el = page.query_selector("iframe.cke_wysiwyg_frame")
        if iframe_el:
            frame = iframe_el.content_frame()
            if frame:
                frame.evaluate("document.body.innerHTML = '<p>A wonderful puzzle book.</p>'")

        # Fill author
        page.fill("#data-print-book-primary-author-first-name", "John")
        page.fill("#data-print-book-primary-author-last-name", "Doe")
        time.sleep(3)

        cat_state2 = page.evaluate("""() => {
            const btn = document.getElementById('categories-modal-button');
            const wrapper = btn?.closest('.a-button');
            return {
                disabled: btn?.disabled,
                wrapperHasDisabled: wrapper?.classList.contains('a-button-disabled')
            };
        }""")
        log(f"After more fields: {json.dumps(cat_state2)}")

        # Try different approach: trigger change event on marketplace
        page.evaluate("""() => {
            const sel = document.querySelector('select[name="data[print_book][home_marketplace]"]');
            if (sel) {
                sel.value = 'us';
                sel.dispatchEvent(new Event('change', {bubbles: true}));
            }
        }""")
        time.sleep(3)

        cat_state3 = page.evaluate("""() => {
            const btn = document.getElementById('categories-modal-button');
            return {disabled: btn?.disabled};
        }""")
        log(f"After marketplace change event: {json.dumps(cat_state3)}")

        # Use Playwright's select_option which properly triggers events
        page.select_option('select[name="data[print_book][home_marketplace]"]', "us")
        time.sleep(3)

        cat_state4 = page.evaluate("""() => {
            const btn = document.getElementById('categories-modal-button');
            return {disabled: btn?.disabled};
        }""")
        log(f"After Playwright select_option: {json.dumps(cat_state4)}")

        page.screenshot(path="output/debug_screenshots/kdp_deep_final.png", full_page=True)
        log("Screenshot saved: kdp_deep_final.png")

        outf.close()
        ctx.close()


if __name__ == "__main__":
    main()
