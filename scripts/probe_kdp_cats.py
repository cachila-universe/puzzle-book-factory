"""Probe KDP subcategories under Humor & Entertainment > Puzzles & Games."""
import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

PROFILE = Path("data/browser_profiles/amazon_kdp")

def probe():
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE), headless=False,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://kdp.amazon.com/en_US/title-setup/paperback/new/details", timeout=60000)
        page.wait_for_load_state("domcontentloaded")
        time.sleep(5)

        # Fill title to activate form
        page.fill("#data-print-book-title", "Probe Test Book")
        time.sleep(1)

        # Answer adult content "No"
        page.evaluate("""() => {
            for (const r of document.querySelectorAll('input[type="radio"]')) {
                if (r.name.includes('adult') && r.value === 'false') {
                    r.click(); r.checked = true;
                    r.dispatchEvent(new Event('change', {bubbles: true}));
                    return;
                }
            }
        }""")
        time.sleep(2)

        # Answer publishing rights "I own the copyright"
        page.evaluate("""() => {
            const r = document.getElementById('non-public-domain');
            if (r) { r.click(); r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }
        }""")
        time.sleep(2)

        # Click categories button
        page.evaluate("""() => {
            const btn = document.querySelector('#categories-modal-button');
            if (btn) btn.click();
        }""")
        time.sleep(4)

        # Select "Humor & Entertainment" at level 0
        page.evaluate("""() => {
            const selects = document.querySelectorAll('.a-popover-modal select');
            for (const s of selects) {
                if (s.getBoundingClientRect().width > 0) {
                    for (const o of s.options) {
                        if (o.text.trim() === 'Humor & Entertainment') {
                            s.value = o.value;
                            s.dispatchEvent(new Event('change', {bubbles: true}));
                            return;
                        }
                    }
                }
            }
        }""")
        time.sleep(3)

        # Select "Puzzles & Games" at level 1
        result1 = page.evaluate("""() => {
            const selects = document.querySelectorAll('.a-popover-modal select');
            let visible = [];
            for (const s of selects) {
                if (s.getBoundingClientRect().width > 0) visible.push(s);
            }
            // The second visible select should be level 1
            if (visible.length < 2) return {error: 'no level 1 select', count: visible.length};
            const sel = visible[1];
            const opts = [];
            for (const o of sel.options) opts.push(o.text.trim());
            for (const o of sel.options) {
                if (o.text.trim() === 'Puzzles & Games') {
                    sel.value = o.value;
                    sel.dispatchEvent(new Event('change', {bubbles: true}));
                    return {selected: 'Puzzles & Games', allOpts: opts};
                }
            }
            return {error: 'Puzzles & Games not found', allOpts: opts};
        }""")
        print("Level 1 (subcategory):", json.dumps(result1, indent=2))
        time.sleep(3)

        # Now check what level 2 options exist
        result2 = page.evaluate("""() => {
            const selects = document.querySelectorAll('.a-popover-modal select');
            let visible = [];
            for (const s of selects) {
                if (s.getBoundingClientRect().width > 0) {
                    const opts = [];
                    for (const o of s.options) opts.push(o.text.trim());
                    visible.push({name: s.name, options: opts});
                }
            }
            return visible;
        }""")
        print("\nAll visible selects after selecting Puzzles & Games:")
        print(json.dumps(result2, indent=2))

        # If there's a level 2, try selecting "Word Searches"
        if len(result2) >= 3:
            result3 = page.evaluate("""() => {
                const selects = document.querySelectorAll('.a-popover-modal select');
                let visible = [];
                for (const s of selects) {
                    if (s.getBoundingClientRect().width > 0) visible.push(s);
                }
                if (visible.length < 3) return {error: 'no level 2'};
                const sel = visible[2];
                const opts = [];
                for (const o of sel.options) opts.push(o.text.trim());
                return {level2Options: opts};
            }""")
            print("\nLevel 2 options:", json.dumps(result3, indent=2))

        # Now let's also test the series button interaction
        print("\n" + "=" * 70)
        print("SERIES TEST")
        print("=" * 70)

        # First dismiss the categories modal
        page.evaluate("""() => {
            // Click Cancel in the modal
            for (const btn of document.querySelectorAll('.a-popover-modal button')) {
                if (btn.textContent.trim().toLowerCase() === 'cancel' && btn.getBoundingClientRect().width > 0) {
                    btn.click(); return 'cancelled';
                }
            }
        }""")
        time.sleep(2)

        # Dismiss overlays
        page.evaluate("""() => {
            const lgtbox = document.getElementById('a-popover-lgtbox');
            if (lgtbox) { lgtbox.style.display = 'none'; lgtbox.style.pointerEvents = 'none'; }
            document.querySelectorAll('.a-modal-scroller').forEach(el => { el.style.display = 'none'; el.style.pointerEvents = 'none'; });
            document.querySelectorAll('.a-popover-modal').forEach(el => { el.style.display = 'none'; });
        }""")
        time.sleep(2)

        # Click series button
        series_btn = page.locator('[data-test-id="add-series-details-button"]')
        if series_btn.count():
            series_btn.first.scroll_into_view_if_needed()
            time.sleep(1)
            series_btn.first.click()
            time.sleep(4)

            # Dump all visible popovers
            popover = page.evaluate("""() => {
                const results = [];
                for (const el of document.querySelectorAll('[id^="a-popover-content-"]')) {
                    if (el.getBoundingClientRect().width > 0) {
                        const btns = [];
                        for (const b of el.querySelectorAll('button, .a-button-text, a')) {
                            if (b.getBoundingClientRect().width > 0)
                                btns.push({tag: b.tagName, text: b.textContent.trim().substring(0, 60),
                                    classes: b.className.substring(0, 80),
                                    dataAction: b.getAttribute('data-action') || '',
                                    href: b.getAttribute('href') || ''});
                        }
                        const inputs = [];
                        for (const inp of el.querySelectorAll('input')) {
                            if (inp.getBoundingClientRect().width > 0)
                                inputs.push({type: inp.type, name: inp.name, id: inp.id, placeholder: inp.placeholder});
                        }
                        results.push({
                            id: el.id, text: el.textContent.trim().substring(0, 400),
                            buttons: btns, inputs: inputs,
                            html: el.innerHTML.substring(0, 2000)
                        });
                    }
                }
                return results;
            }""")
            print("Visible series popovers:")
            print(json.dumps(popover, indent=2))

            # If we see the "Create series" / "Select series" options, try Create
            if popover:
                print("\nTrying 'Create series' click...")
                create_result = page.evaluate("""() => {
                    for (const pop of document.querySelectorAll('[id^="a-popover-content-"]')) {
                        if (pop.getBoundingClientRect().width === 0) continue;
                        // Look for clickable elements with 'create' text
                        for (const el of pop.querySelectorAll('button, a, .a-button-text, span')) {
                            const t = el.textContent.trim().toLowerCase();
                            if (t.includes('create') && el.getBoundingClientRect().width > 0) {
                                el.click();
                                return {clicked: true, text: el.textContent.trim(), tag: el.tagName};
                            }
                        }
                    }
                    return {clicked: false};
                }""")
                print("Create click result:", json.dumps(create_result, indent=2))
                time.sleep(4)

                # After clicking Create, dump what appears
                after_create = page.evaluate("""() => {
                    const results = [];
                    // Check visible popovers AND modals
                    for (const el of document.querySelectorAll('[id^="a-popover-content-"], .a-popover-modal')) {
                        if (el.getBoundingClientRect().width > 0) {
                            const inputs = [];
                            for (const inp of el.querySelectorAll('input')) {
                                inputs.push({type: inp.type, name: inp.name, id: inp.id,
                                    visible: inp.getBoundingClientRect().width > 0,
                                    placeholder: inp.placeholder || ''});
                            }
                            const btns = [];
                            for (const b of el.querySelectorAll('button, .a-button-text')) {
                                if (b.getBoundingClientRect().width > 0)
                                    btns.push({text: b.textContent.trim().substring(0, 60), tag: b.tagName});
                            }
                            const radios = [];
                            for (const r of el.querySelectorAll('input[type="radio"]')) {
                                const label = r.closest('label') || document.querySelector('label[for="' + r.id + '"]');
                                radios.push({name: r.name, value: r.value, id: r.id,
                                    visible: r.getBoundingClientRect().width > 0,
                                    labelText: label ? label.textContent.trim().substring(0, 60) : ''});
                            }
                            results.push({
                                id: el.id, classes: el.className.substring(0, 80),
                                text: el.textContent.trim().substring(0, 500),
                                inputs: inputs, buttons: btns, radios: radios,
                                html: el.innerHTML.substring(0, 2000)
                            });
                        }
                    }
                    return results;
                }""")
                print("\nAfter 'Create series' click:")
                print(json.dumps(after_create, indent=2))
        else:
            print("Series button not found")

        print("\n" + "=" * 70)
        print("DONE — press Enter to close")
        print("=" * 70)
        input()
        ctx.close()

if __name__ == "__main__":
    probe()
