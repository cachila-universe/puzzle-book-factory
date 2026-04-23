"""Probe the KDP new-paperback form to discover actual DOM structure.

Connects to the existing Amazon KDP browser profile, navigates to the
new paperback form, fills a dummy title (so React widgets activate),
then dumps the DOM structure for:
1. Publishing rights radio buttons
2. Adult content radio buttons
3. Categories modal (button + modal structure + selects + options)
4. Series popover (button + popover content)

Run:  python -m scripts.probe_kdp_form
"""
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

PROFILE = Path("data/browser_profiles/amazon_kdp")


def probe():
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE),
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(
            "https://kdp.amazon.com/en_US/title-setup/paperback/new/details",
            timeout=60000,
        )
        page.wait_for_load_state("domcontentloaded")
        time.sleep(5)

        print("=" * 70)
        print("URL:", page.url)
        print("=" * 70)

        # Fill a dummy title so React widgets activate
        try:
            page.fill("#data-print-book-title", "Probe Test Book")
            time.sleep(2)
        except Exception as e:
            print(f"Could not fill title: {e}")

        # ── 1. Publishing Rights ──
        print("\n" + "=" * 70)
        print("1. PUBLISHING RIGHTS")
        print("=" * 70)
        rights_info = page.evaluate("""() => {
            const results = [];
            // Find all radio/input elements related to rights
            const radios = document.querySelectorAll('input[type="radio"]');
            for (const r of radios) {
                const name = r.name || '';
                const id = r.id || '';
                const value = r.value || '';
                const checked = r.checked;
                // Get parent label text
                let labelText = '';
                const label = r.closest('label') || document.querySelector('label[for="' + r.id + '"]');
                if (label) labelText = label.textContent.trim().substring(0, 100);
                // Check if it's in a rights section
                const section = r.closest('[class*="right"], [id*="right"], [data-feature*="right"]');
                const sectionInfo = section ? (section.className || section.id || '') : '';
                if (name.toLowerCase().includes('right') || id.toLowerCase().includes('right') ||
                    labelText.toLowerCase().includes('copyright') || labelText.toLowerCase().includes('public domain') ||
                    labelText.toLowerCase().includes('rights') || value.toLowerCase().includes('right') ||
                    value.toLowerCase().includes('own') || value.toLowerCase().includes('public') ||
                    value.toLowerCase().includes('domain')) {
                    results.push({name, id, value, checked, labelText, sectionInfo, disabled: r.disabled, visible: r.getBoundingClientRect().width > 0});
                }
            }
            // Also search by section heading
            const sections = document.querySelectorAll('h2, h3, h4, legend, label');
            const rightsSections = [];
            for (const s of sections) {
                if (s.textContent.toLowerCase().includes('right') || s.textContent.toLowerCase().includes('copyright')) {
                    rightsSections.push({tag: s.tagName, text: s.textContent.trim().substring(0, 100),
                        html: s.parentElement ? s.parentElement.innerHTML.substring(0, 500) : ''});
                }
            }
            return {radios: results, sections: rightsSections};
        }""")
        print(json.dumps(rights_info, indent=2))

        # ── 2. Adult Content ──
        print("\n" + "=" * 70)
        print("2. ADULT CONTENT")
        print("=" * 70)
        adult_info = page.evaluate("""() => {
            const results = [];
            const radios = document.querySelectorAll('input[type="radio"]');
            for (const r of radios) {
                const name = r.name || '';
                const id = r.id || '';
                const value = r.value || '';
                const checked = r.checked;
                let labelText = '';
                const label = r.closest('label') || document.querySelector('label[for="' + r.id + '"]');
                if (label) labelText = label.textContent.trim().substring(0, 100);
                if (name.toLowerCase().includes('adult') || id.toLowerCase().includes('adult') ||
                    labelText.toLowerCase().includes('adult') || labelText.toLowerCase().includes('mature') ||
                    labelText.toLowerCase().includes('not contain') || value.toLowerCase().includes('adult')) {
                    results.push({name, id, value, checked, labelText, disabled: r.disabled, visible: r.getBoundingClientRect().width > 0});
                }
            }
            // Broader search
            const allRadios = [];
            for (const r of radios) {
                allRadios.push({
                    name: r.name, id: r.id, value: r.value, checked: r.checked,
                    visible: r.getBoundingClientRect().width > 0,
                    labelText: (r.closest('label') || document.querySelector('label[for="' + r.id + '"]') || {}).textContent?.trim()?.substring(0, 80) || ''
                });
            }
            return {adultRadios: results, allRadios: allRadios};
        }""")
        print("Adult-specific radios:", json.dumps(adult_info["adultRadios"], indent=2))
        print("\nALL radio buttons on page:")
        for r in adult_info["allRadios"]:
            print(f"  name={r['name']!r:30} id={r['id']!r:40} value={r['value']!r:20} visible={r['visible']} checked={r['checked']} label={r['labelText']!r}")

        # ── 3. Categories ──
        print("\n" + "=" * 70)
        print("3. CATEGORIES")
        print("=" * 70)
        # First check the categories button
        cat_info = page.evaluate("""() => {
            const btn = document.querySelector('#categories-modal-button');
            if (!btn) {
                // Search for any button with 'categor' text
                const allBtns = [];
                for (const b of document.querySelectorAll('button, a, [role="button"]')) {
                    if (b.textContent.toLowerCase().includes('categor')) {
                        allBtns.push({tag: b.tagName, id: b.id, text: b.textContent.trim().substring(0, 60),
                            classes: b.className.substring(0, 80), disabled: b.disabled,
                            visible: b.getBoundingClientRect().width > 0});
                    }
                }
                return {found: false, alternatives: allBtns};
            }
            return {
                found: true, tag: btn.tagName, id: btn.id, 
                text: btn.textContent.trim().substring(0, 100),
                disabled: btn.disabled,
                classes: btn.className,
                visible: btn.getBoundingClientRect().width > 0,
                html: btn.outerHTML.substring(0, 300)
            };
        }""")
        print("Categories button:", json.dumps(cat_info, indent=2))

        # Answer adult content first (KDP requires it before enabling categories)
        print("\nTrying to answer adult content to enable categories...")
        adult_answer = page.evaluate("""() => {
            // Try clicking "No" radio in adult content section
            const radios = document.querySelectorAll('input[type="radio"]');
            for (const r of radios) {
                const label = r.closest('label') || document.querySelector('label[for="' + r.id + '"]');
                const labelText = label ? label.textContent.trim().toLowerCase() : '';
                if (labelText.includes('not contain') || labelText.includes('does not') || 
                    (r.name && r.name.includes('adult') && (r.value === 'false' || r.value === 'no'))) {
                    r.click();
                    r.checked = true;
                    r.dispatchEvent(new Event('change', {bubbles: true}));
                    return {clicked: true, name: r.name, id: r.id, value: r.value, labelText};
                }
            }
            return {clicked: false};
        }""")
        print("Adult answer result:", json.dumps(adult_answer, indent=2))
        time.sleep(3)

        # Also answer publishing rights
        print("\nTrying to answer publishing rights...")
        rights_answer = page.evaluate("""() => {
            const radios = document.querySelectorAll('input[type="radio"]');
            for (const r of radios) {
                const label = r.closest('label') || document.querySelector('label[for="' + r.id + '"]');
                const labelText = label ? label.textContent.trim().toLowerCase() : '';
                if (labelText.includes('i own the copyright') || labelText.includes('own copyright') ||
                    r.value === 'OWN_COPYRIGHT' || r.value === 'I_OWN') {
                    r.click();
                    r.checked = true;
                    r.dispatchEvent(new Event('change', {bubbles: true}));
                    return {clicked: true, name: r.name, id: r.id, value: r.value, labelText};
                }
            }
            return {clicked: false};
        }""")
        print("Rights answer result:", json.dumps(rights_answer, indent=2))
        time.sleep(2)

        # Now try clicking the categories button
        print("\nClicking categories button...")
        cat_click = page.evaluate("""() => {
            const btn = document.querySelector('#categories-modal-button');
            if (btn && !btn.disabled) {
                btn.click();
                return {clicked: true};
            }
            // Try any button with 'categor' text
            for (const b of document.querySelectorAll('button, [role="button"]')) {
                if (b.textContent.toLowerCase().includes('categor') && !b.disabled) {
                    b.click();
                    return {clicked: true, text: b.textContent.trim()};
                }
            }
            return {clicked: false, reason: btn ? 'disabled' : 'not found'};
        }""")
        print("Cat click result:", json.dumps(cat_click, indent=2))
        time.sleep(5)

        # Dump the modal content
        print("\nCategories modal content:")
        modal_info = page.evaluate("""() => {
            const results = {modals: [], selects: [], buttons: []};
            // Check all modals
            for (const m of document.querySelectorAll('.a-popover-modal[role="dialog"], .a-modal, [role="dialog"]')) {
                const vis = m.offsetWidth > 0;
                const display = window.getComputedStyle(m).display;
                results.modals.push({
                    id: m.id, classes: m.className.substring(0, 80),
                    visible: vis, display: display,
                    text: m.textContent.trim().substring(0, 500)
                });
            }
            // Check all selects inside modals
            for (const s of document.querySelectorAll('.a-popover-modal select, [role="dialog"] select')) {
                const opts = [];
                for (let i = 0; i < Math.min(s.options.length, 40); i++) {
                    const o = s.options[i];
                    opts.push({text: o.text.trim(), value: o.value.substring(0, 100), selected: o.selected});
                }
                results.selects.push({
                    name: s.name, id: s.id, 
                    classes: s.className.substring(0, 60),
                    visible: s.getBoundingClientRect().width > 0,
                    optionCount: s.options.length,
                    options: opts
                });
            }
            // Check buttons in modal
            for (const b of document.querySelectorAll('.a-popover-modal button, .a-popover-modal .a-button-text')) {
                if (b.getBoundingClientRect().width > 0) {
                    results.buttons.push({text: b.textContent.trim().substring(0, 60), tag: b.tagName});
                }
            }
            return results;
        }""")
        print(json.dumps(modal_info, indent=2))

        # If we see selects, try selecting Humor & Entertainment
        if modal_info["selects"]:
            print("\nAttempting to select 'Humor & Entertainment' in first dropdown...")
            select_result = page.evaluate("""() => {
                const selects = document.querySelectorAll('.a-popover-modal select, [role="dialog"] select');
                for (const s of selects) {
                    if (s.getBoundingClientRect().width > 0) {
                        // List all options for debugging
                        const opts = [];
                        for (const o of s.options) {
                            opts.push(o.text.trim());
                        }
                        // Try to find Humor & Entertainment
                        for (const o of s.options) {
                            if (o.text.trim().toLowerCase().includes('humor')) {
                                s.value = o.value;
                                s.dispatchEvent(new Event('change', {bubbles: true}));
                                return {found: true, selected: o.text.trim(), allOptions: opts};
                            }
                        }
                        return {found: false, allOptions: opts};
                    }
                }
                return {found: false, noVisibleSelect: true};
            }""")
            print(json.dumps(select_result, indent=2))
            time.sleep(3)

            # After selecting level 0, check what level 1 options appear
            print("\nChecking level 1 dropdown after selecting Humor & Entertainment:")
            level1_info = page.evaluate("""() => {
                const selects = document.querySelectorAll('.a-popover-modal select, [role="dialog"] select');
                let visibleSelects = [];
                for (const s of selects) {
                    if (s.getBoundingClientRect().width > 0) {
                        const opts = [];
                        for (const o of s.options) {
                            opts.push(o.text.trim());
                        }
                        visibleSelects.push({name: s.name, id: s.id, options: opts});
                    }
                }
                return visibleSelects;
            }""")
            print(json.dumps(level1_info, indent=2))

        # ── 4. Series ──
        print("\n" + "=" * 70)
        print("4. SERIES")
        print("=" * 70)
        # Dismiss categories modal first
        page.keyboard.press("Escape")
        time.sleep(2)
        page.evaluate("""() => {
            const lgtbox = document.getElementById('a-popover-lgtbox');
            if (lgtbox) { lgtbox.style.display = 'none'; lgtbox.style.pointerEvents = 'none'; }
            document.querySelectorAll('.a-modal-scroller').forEach(el => { el.style.display = 'none'; el.style.pointerEvents = 'none'; });
            document.querySelectorAll('.a-popover-modal').forEach(el => { el.style.display = 'none'; });
        }""")
        time.sleep(1)

        series_info = page.evaluate("""() => {
            const btn = document.querySelector('#add_series_button button');
            if (!btn) {
                // Search for any series-related button
                const alts = [];
                for (const b of document.querySelectorAll('button, a, [role="button"]')) {
                    if (b.textContent.toLowerCase().includes('series')) {
                        alts.push({tag: b.tagName, text: b.textContent.trim().substring(0, 60), 
                            id: b.id, classes: b.className.substring(0, 60),
                            visible: b.getBoundingClientRect().width > 0});
                    }
                }
                return {found: false, alternatives: alts};
            }
            return {
                found: true, tag: btn.tagName, text: btn.textContent.trim(),
                disabled: btn.disabled, visible: btn.getBoundingClientRect().width > 0,
                html: btn.outerHTML.substring(0, 300),
                parentHtml: btn.parentElement ? btn.parentElement.outerHTML.substring(0, 500) : ''
            };
        }""")
        print("Series button:", json.dumps(series_info, indent=2))

        # Click series button
        if series_info.get("found"):
            print("\nClicking series button...")
            try:
                series_btn = page.locator("#add_series_button button").first
                series_btn.scroll_into_view_if_needed()
                time.sleep(1)
                series_btn.click()
                time.sleep(4)
            except Exception as e:
                print(f"Click failed: {e}")

            # Dump popover content
            popover_info = page.evaluate("""() => {
                const results = [];
                for (const el of document.querySelectorAll('[id^="a-popover-content-"]')) {
                    const vis = el.getBoundingClientRect().width > 0;
                    const btns = [];
                    for (const b of el.querySelectorAll('.a-button, .a-button-text, button, a')) {
                        if (b.getBoundingClientRect().width > 0) {
                            btns.push({tag: b.tagName, text: b.textContent.trim().substring(0, 60),
                                classes: b.className.substring(0, 60),
                                dataAction: b.getAttribute('data-action') || ''});
                        }
                    }
                    const inputs = [];
                    for (const inp of el.querySelectorAll('input')) {
                        inputs.push({type: inp.type, name: inp.name, id: inp.id,
                            visible: inp.getBoundingClientRect().width > 0,
                            placeholder: inp.placeholder || ''});
                    }
                    results.push({
                        id: el.id, visible: vis,
                        text: el.textContent.trim().substring(0, 300),
                        buttons: btns,
                        inputs: inputs,
                        html: el.innerHTML.substring(0, 1000)
                    });
                }
                return results;
            }""")
            print("Series popover(s):")
            print(json.dumps(popover_info, indent=2))

        print("\n" + "=" * 70)
        print("PROBE COMPLETE — browser stays open for inspection")
        print("=" * 70)

        # Keep browser open
        input("Press Enter to close browser...")
        ctx.close()


if __name__ == "__main__":
    probe()
