"""Probe KDP page to find exact description editor, categories, and series DOM."""
import time
import json
from playwright.sync_api import sync_playwright

PROFILE = "data/browser_profiles/amazon_kdp"
URL = "https://kdp.amazon.com/en_US/title-setup/paperback/new/details"


def main():
    import sys
    outf = open("output/debug_screenshots/kdp_probe_output.txt", "w")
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

        log("=" * 60)
        log("1. DESCRIPTION EDITOR PROBE")
        log("=" * 60)

        # Look for contenteditable elements, iframes, textboxes
        desc_info = page.evaluate("""() => {
            const results = {};

            // All iframes on page
            const iframes = document.querySelectorAll('iframe');
            results.iframes = Array.from(iframes).map((f, i) => ({
                index: i,
                id: f.id || '',
                name: f.name || '',
                src: (f.src || '').slice(0, 200),
                className: (f.className || '').toString().slice(0, 100),
                parentId: f.parentElement?.id || '',
                parentClass: (f.parentElement?.className || '').toString().slice(0, 100),
                width: f.offsetWidth,
                height: f.offsetHeight,
                visible: f.offsetWidth > 0 && f.offsetHeight > 0
            }));

            // All contenteditable elements
            const editables = document.querySelectorAll('[contenteditable="true"]');
            results.contenteditables = Array.from(editables).map(e => ({
                tag: e.tagName,
                id: e.id || '',
                className: (e.className || '').toString().slice(0, 100),
                role: e.getAttribute('role') || '',
                parentId: e.parentElement?.id || '',
                width: e.offsetWidth,
                height: e.offsetHeight,
                text: e.textContent?.slice(0, 50) || ''
            }));

            // Elements with role="textbox"
            const textboxes = document.querySelectorAll('[role="textbox"]');
            results.textboxes = Array.from(textboxes).map(e => ({
                tag: e.tagName,
                id: e.id || '',
                className: (e.className || '').toString().slice(0, 100),
                contentEditable: e.contentEditable,
                parentId: e.parentElement?.id || '',
                width: e.offsetWidth,
                height: e.offsetHeight
            }));

            // The hidden description input
            const hidden = document.querySelector('input[name="data[print_book][description]"]');
            results.hiddenDescInput = hidden ? {
                type: hidden.type,
                value: hidden.value?.slice(0, 100) || '',
                id: hidden.id || ''
            } : null;

            // Look near the description label
            const labels = document.querySelectorAll('label, h4, h3, span');
            for (const lbl of labels) {
                if (lbl.textContent?.trim().toLowerCase() === 'description') {
                    const section = lbl.closest('div[class]') || lbl.parentElement;
                    results.descriptionLabelParent = {
                        tag: section.tagName,
                        id: section.id || '',
                        className: (section.className || '').toString().slice(0, 200),
                        childrenSummary: Array.from(section.children).map(c => ({
                            tag: c.tagName,
                            id: c.id || '',
                            className: (c.className || '').toString().slice(0, 100)
                        }))
                    };
                    break;
                }
            }

            return results;
        }""")
        log(json.dumps(desc_info, indent=2))

        log("")
        log("=" * 60)
        log("2. SERIES SECTION PROBE")
        log("=" * 60)

        series_info = page.evaluate("""() => {
            const results = {};

            // Series button
            const addBtn = document.getElementById('add_series_button');
            results.addSeriesButton = addBtn ? {
                tag: addBtn.tagName,
                visible: addBtn.offsetWidth > 0 && addBtn.offsetHeight > 0,
                innerHTML: addBtn.innerHTML.slice(0, 300),
                disabled: addBtn.hasAttribute('disabled')
            } : 'NOT FOUND';

            // Series fields
            const titleField = document.getElementById('data-print-book-series-title');
            results.seriesTitle = titleField ? {
                visible: titleField.offsetWidth > 0 && titleField.offsetHeight > 0,
                type: titleField.type,
                disabled: titleField.disabled
            } : 'NOT FOUND';

            const numField = document.getElementById('data-print-book-series-number');
            results.seriesNumber = numField ? {
                visible: numField.offsetWidth > 0 && numField.offsetHeight > 0,
                type: numField.type
            } : 'NOT FOUND';

            // Also search for series-related elements
            const allInputs = document.querySelectorAll('input');
            results.seriesRelated = Array.from(allInputs)
                .filter(i => (i.id + i.name + i.placeholder).toLowerCase().includes('series'))
                .map(i => ({
                    tag: 'INPUT',
                    id: i.id,
                    name: i.name,
                    type: i.type,
                    visible: i.offsetWidth > 0 && i.offsetHeight > 0,
                    placeholder: i.placeholder?.slice(0, 50) || ''
                }));

            return results;
        }""")
        log(json.dumps(series_info, indent=2))

        log("")
        log("=" * 60)
        log("3. CATEGORIES SECTION PROBE")
        log("=" * 60)

        cat_info = page.evaluate("""() => {
            const results = {};

            // Categories button
            const catBtn = document.getElementById('categories-modal-button');
            results.categoriesButton = catBtn ? {
                tag: catBtn.tagName,
                text: catBtn.textContent?.trim(),
                disabled: catBtn.disabled || catBtn.hasAttribute('disabled'),
                visible: catBtn.offsetWidth > 0 && catBtn.offsetHeight > 0,
                className: (catBtn.className || '').toString().slice(0, 100),
                ariaDisabled: catBtn.getAttribute('aria-disabled')
            } : 'NOT FOUND';

            // Marketplace select
            const mktSelect = document.querySelector('select[name="data[print_book][home_marketplace]"]');
            results.marketplaceSelect = mktSelect ? {
                id: mktSelect.id,
                selectedValue: mktSelect.value,
                options: Array.from(mktSelect.options).map(o => ({value: o.value, text: o.text})).slice(0, 10)
            } : 'NOT FOUND';

            // Also look for any buttons with "categor" text
            const allBtns = document.querySelectorAll('button, a');
            results.categoryButtons = Array.from(allBtns)
                .filter(b => b.textContent?.toLowerCase().includes('categor'))
                .map(b => ({
                    tag: b.tagName,
                    id: b.id || '',
                    text: b.textContent?.trim().slice(0, 50),
                    disabled: b.disabled || b.hasAttribute('disabled'),
                    className: (b.className || '').toString().slice(0, 80)
                }));

            return results;
        }""")
        log(json.dumps(cat_info, indent=2))

        # Take screenshot
        page.screenshot(path="output/debug_screenshots/kdp_probe.png", full_page=True)
        log("\nScreenshot saved to output/debug_screenshots/kdp_probe.png")

        outf.close()
        ctx.close()


if __name__ == "__main__":
    main()
