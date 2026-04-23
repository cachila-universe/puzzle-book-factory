"""Deep probe: walk the category tree step by step, reporting everything."""
import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

PROFILE = Path("data/browser_profiles/amazon_kdp")

def probe():
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE), headless=False,
            channel="chrome",
            args=["--disable-blink-features=AutomationControlled"],
            no_viewport=True,
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://kdp.amazon.com/en_US/title-setup/paperback/new/details", timeout=60000)
        page.wait_for_load_state("domcontentloaded")
        time.sleep(5)

        print("URL:", page.url)

        # Fill title
        page.fill("#data-print-book-title", "Category Probe Book")
        time.sleep(1)

        # Rights
        page.evaluate("""() => {
            const r = document.getElementById('non-public-domain');
            if (r) { r.click(); r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }
        }""")
        time.sleep(1)

        # Adult content = No
        page.evaluate("""() => {
            for (const r of document.querySelectorAll('input[type="radio"]')) {
                if (r.name && r.name.includes('adult') && r.value === 'false') {
                    r.click(); r.checked = true;
                    r.dispatchEvent(new Event('change', {bubbles: true}));
                    return;
                }
            }
        }""")
        time.sleep(3)

        # Check if categories button is now enabled
        cat_state = page.evaluate("""() => {
            const btn = document.querySelector('#categories-modal-button');
            if (!btn) return {found: false};
            return {found: true, disabled: btn.disabled, text: btn.textContent.trim()};
        }""")
        print("\n=== Categories button state:", json.dumps(cat_state))

        if cat_state.get("disabled"):
            print("Button still disabled! Checking what's blocking...")
            # Try clicking the button's parent span-wrapper (Amazon wraps buttons)
            page.evaluate("""() => {
                const wrapper = document.querySelector('#categories-modal-button')?.closest('.a-button');
                if (wrapper) { console.log('wrapper classes:', wrapper.className); }
            }""")
            # Check if there's a different categories trigger
            alts = page.evaluate("""() => {
                const results = [];
                for (const el of document.querySelectorAll('[class*="categor" i], [id*="categor" i], [data-feature*="categor" i]')) {
                    results.push({tag: el.tagName, id: el.id, classes: el.className?.substring?.(0, 80) || '',
                        text: el.textContent?.trim()?.substring(0, 60) || '', disabled: el.disabled});
                }
                return results;
            }""")
            print("Category-related elements:", json.dumps(alts, indent=2))

        # Click the categories button
        print("\n=== Clicking categories button...")
        click_result = page.evaluate("""() => {
            const btn = document.querySelector('#categories-modal-button');
            if (!btn) return 'not found';
            if (btn.disabled) {
                // Try clicking the wrapper span that Amazon uses
                const wrapper = btn.closest('.a-button');
                if (wrapper) {
                    wrapper.click();
                    return 'clicked wrapper (button was disabled)';
                }
                return 'disabled, no wrapper';
            }
            btn.click();
            return 'clicked';
        }""")
        print("Click result:", click_result)
        time.sleep(4)

        # Check what modals/popovers opened
        modal_state = page.evaluate("""() => {
            const modals = [];
            for (const m of document.querySelectorAll('.a-popover-modal, [role="dialog"]')) {
                const vis = m.offsetWidth > 0 && window.getComputedStyle(m).display !== 'none';
                modals.push({id: m.id, visible: vis, classes: m.className?.substring?.(0, 80) || '',
                    text: m.textContent?.trim()?.substring(0, 200) || ''});
            }
            return modals;
        }""")
        print("\n=== Modals after click:")
        for m in modal_state:
            print(f"  id={m['id']!r} visible={m['visible']} text={m['text'][:100]!r}")

        # Count visible selects
        selects_info = page.evaluate("""() => {
            const result = [];
            const allSelects = document.querySelectorAll('select');
            for (const s of allSelects) {
                const vis = s.getBoundingClientRect().width > 0;
                const inModal = !!s.closest('.a-popover-modal, [role="dialog"]');
                if (vis || inModal) {
                    const opts = [];
                    for (let i = 0; i < Math.min(s.options.length, 40); i++) {
                        opts.push(s.options[i].text.trim());
                    }
                    result.push({name: s.name, visible: vis, inModal: inModal,
                        optionCount: s.options.length, options: opts,
                        rect: {w: s.getBoundingClientRect().width, h: s.getBoundingClientRect().height}});
                }
            }
            return result;
        }""")
        print(f"\n=== All relevant selects ({len(selects_info)}):")
        for s in selects_info:
            print(f"  name={s['name']!r} visible={s['visible']} inModal={s['inModal']} opts={s['optionCount']} rect={s['rect']}")
            if s['visible']:
                print(f"    options: {s['options'][:10]}...")

        if not any(s['visible'] for s in selects_info):
            print("\nNo visible selects! Let's check if the modal has a different UI...")
            inner = page.evaluate("""() => {
                for (const m of document.querySelectorAll('.a-popover-modal, [role="dialog"]')) {
                    if (m.offsetWidth > 0) {
                        return {html: m.innerHTML.substring(0, 3000), text: m.textContent.trim().substring(0, 1000)};
                    }
                }
                return null;
            }""")
            if inner:
                print("Visible modal text:", inner['text'][:500])
                print("\nVisible modal HTML:", inner['html'][:1500])

        # === Now try selecting level 0: Humor & Entertainment ===
        visible_selects = [s for s in selects_info if s['visible']]
        if visible_selects:
            print("\n=== Selecting 'Humor & Entertainment' in first visible select...")
            r0 = page.evaluate("""() => {
                const selects = document.querySelectorAll('.a-popover-modal select, [role="dialog"] select');
                for (const s of selects) {
                    if (s.getBoundingClientRect().width <= 0) continue;
                    for (const o of s.options) {
                        if (o.text.trim() === 'Humor & Entertainment') {
                            // Use native setter to trigger React change detection
                            const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                                window.HTMLSelectElement.prototype, 'value').set;
                            nativeInputValueSetter.call(s, o.value);
                            s.dispatchEvent(new Event('change', {bubbles: true}));
                            s.dispatchEvent(new Event('input', {bubbles: true}));
                            return {ok: true, value: o.value};
                        }
                    }
                    return {ok: false, firstOpts: Array.from(s.options).slice(0,5).map(o => o.text.trim())};
                }
                return {ok: false, noSelect: true};
            }""")
            print("Level 0 result:", json.dumps(r0))
            time.sleep(3)

            # Check level 1 selects
            print("\n=== After selecting L0, checking new selects...")
            l1 = page.evaluate("""() => {
                const selects = document.querySelectorAll('.a-popover-modal select, [role="dialog"] select');
                const visible = [];
                for (const s of selects) {
                    if (s.getBoundingClientRect().width > 0) {
                        visible.push({name: s.name, opts: Array.from(s.options).map(o => o.text.trim())});
                    }
                }
                return visible;
            }""")
            print(f"Visible selects now: {len(l1)}")
            for s in l1:
                print(f"  name={s['name']!r} options={s['opts']}")

            if len(l1) >= 2:
                # Select "Puzzles & Games" in second select
                print("\n=== Selecting 'Puzzles & Games' in second select...")
                r1 = page.evaluate("""() => {
                    const selects = document.querySelectorAll('.a-popover-modal select, [role="dialog"] select');
                    const visible = [];
                    for (const s of selects) {
                        if (s.getBoundingClientRect().width > 0) visible.push(s);
                    }
                    if (visible.length < 2) return {ok: false, count: visible.length};
                    const s = visible[1];
                    for (const o of s.options) {
                        if (o.text.trim() === 'Puzzles & Games') {
                            const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                                window.HTMLSelectElement.prototype, 'value').set;
                            nativeInputValueSetter.call(s, o.value);
                            s.dispatchEvent(new Event('change', {bubbles: true}));
                            s.dispatchEvent(new Event('input', {bubbles: true}));
                            return {ok: true, value: o.value};
                        }
                    }
                    return {ok: false, available: Array.from(s.options).map(o => o.text.trim())};
                }""")
                print("Level 1 result:", json.dumps(r1))
                time.sleep(3)

                # Check level 2 selects
                print("\n=== After selecting L1, checking level 2...")
                l2 = page.evaluate("""() => {
                    const selects = document.querySelectorAll('.a-popover-modal select, [role="dialog"] select');
                    const visible = [];
                    for (const s of selects) {
                        if (s.getBoundingClientRect().width > 0) {
                            visible.push({name: s.name, opts: Array.from(s.options).map(o => o.text.trim())});
                        }
                    }
                    return visible;
                }""")
                print(f"Visible selects now: {len(l2)}")
                for s in l2:
                    print(f"  name={s['name']!r} options={s['opts']}")

                if len(l2) >= 3:
                    # Select "Word Search" in third select
                    print("\n=== Selecting 'Word Search' in third select...")
                    r2 = page.evaluate("""() => {
                        const selects = document.querySelectorAll('.a-popover-modal select, [role="dialog"] select');
                        const visible = [];
                        for (const s of selects) {
                            if (s.getBoundingClientRect().width > 0) visible.push(s);
                        }
                        if (visible.length < 3) return {ok: false, count: visible.length};
                        const s = visible[2];
                        for (const o of s.options) {
                            if (o.text.trim() === 'Word Search') {
                                const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                                    window.HTMLSelectElement.prototype, 'value').set;
                                nativeInputValueSetter.call(s, o.value);
                                s.dispatchEvent(new Event('change', {bubbles: true}));
                                s.dispatchEvent(new Event('input', {bubbles: true}));
                                return {ok: true, value: o.value};
                            }
                        }
                        return {ok: false, available: Array.from(s.options).map(o => o.text.trim())};
                    }""")
                    print("Level 2 result:", json.dumps(r2))
                    time.sleep(2)

            # Now try clicking "Save categories"
            print("\n=== Clicking 'Save categories'...")
            save_r = page.evaluate("""() => {
                const modals = document.querySelectorAll('.a-popover-modal, [role="dialog"]');
                for (const m of modals) {
                    if (m.offsetWidth <= 0) continue;
                    for (const btn of m.querySelectorAll('button, .a-button-text, span.a-button-inner button')) {
                        const t = btn.textContent.trim().toLowerCase();
                        if (t.includes('save') && t.includes('categor')) {
                            btn.click();
                            return {clicked: true, text: btn.textContent.trim()};
                        }
                    }
                    // Try any primary button
                    for (const btn of m.querySelectorAll('.a-button-primary button, .a-button-primary .a-button-text')) {
                        const t = btn.textContent.trim().toLowerCase();
                        if (t.includes('save')) {
                            btn.click();
                            return {clicked: true, text: btn.textContent.trim()};
                        }
                    }
                }
                return {clicked: false};
            }""")
            print("Save result:", json.dumps(save_r))
            time.sleep(3)

            # Check if categories were actually set
            print("\n=== Checking if categories were saved...")
            after = page.evaluate("""() => {
                const btn = document.querySelector('#categories-modal-button');
                // Check for category labels/badges near the button
                const container = btn?.closest('.a-section') || btn?.parentElement?.parentElement;
                return {
                    btnText: btn?.textContent?.trim() || '',
                    containerText: container?.textContent?.trim()?.substring(0, 300) || '',
                    // Check for validation errors
                    errors: Array.from(document.querySelectorAll('.a-alert-content, .a-box-alert, [class*="error"]'))
                        .filter(e => e.offsetWidth > 0)
                        .map(e => e.textContent.trim().substring(0, 100))
                };
            }""")
            print(json.dumps(after, indent=2))

        print("\n=== PROBE DONE — press Enter to close ===")
        input()
        ctx.close()

if __name__ == "__main__":
    probe()
