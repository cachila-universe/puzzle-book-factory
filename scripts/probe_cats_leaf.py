"""Focused probe: walk category dropdowns and inspect the LEAF-level UI.
Goal: find checkboxes, add-buttons, or links that finalize a category selection."""
import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

PROFILE = Path("data/browser_profiles/amazon_kdp")

def probe():
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE), headless=False, channel="chrome",
            args=["--disable-blink-features=AutomationControlled"],
            no_viewport=True,
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://kdp.amazon.com/en_US/title-setup/paperback/new/details", timeout=60000)
        page.wait_for_load_state("domcontentloaded")
        time.sleep(5)

        # Prerequisite: title, rights, adult content
        page.fill("#data-print-book-title", "Cat Probe Leaf")
        time.sleep(1)
        page.evaluate("""() => {
            document.getElementById('non-public-domain')?.click();
        }""")
        time.sleep(1)
        page.evaluate("""() => {
            for (const r of document.querySelectorAll('input[type="radio"]'))
                if (r.name && r.name.includes('adult') && r.value === 'false') { r.click(); return; }
        }""")
        time.sleep(3)

        # Click categories button
        print("=== Clicking categories button...")
        page.click("#categories-modal-button", timeout=5000)
        time.sleep(4)

        # Dump the full modal HTML to understand structure
        modal_info = page.evaluate("""() => {
            const modal = document.querySelector('.a-popover-modal[role="dialog"]');
            if (!modal || modal.offsetWidth === 0) return null;
            return {
                text: modal.textContent.trim().substring(0, 2000),
                html: modal.innerHTML.substring(0, 5000)
            };
        }""")
        if not modal_info:
            print("NO MODAL FOUND!")
            input("Press Enter to close...")
            ctx.close()
            return

        print("Modal text (first 500):", modal_info['text'][:500])
        print("\n--- Modal HTML (first 2000) ---")
        print(modal_info['html'][:2000])

        # List all interactive elements in modal
        interactives = page.evaluate("""() => {
            const modal = document.querySelector('.a-popover-modal[role="dialog"]');
            if (!modal) return [];
            const result = [];
            // Selects
            for (const s of modal.querySelectorAll('select')) {
                const vis = s.getBoundingClientRect().width > 0;
                const opts = Array.from(s.options).map(o => o.text.trim());
                result.push({type: 'select', name: s.name, visible: vis, optCount: opts.length, opts: opts.slice(0, 15)});
            }
            // Checkboxes
            for (const c of modal.querySelectorAll('input[type="checkbox"]')) {
                result.push({type: 'checkbox', name: c.name, id: c.id, checked: c.checked, 
                    visible: c.getBoundingClientRect().width > 0,
                    label: c.closest('label')?.textContent?.trim()?.substring(0, 80) || ''});
            }
            // Radio buttons
            for (const r of modal.querySelectorAll('input[type="radio"]')) {
                result.push({type: 'radio', name: r.name, value: r.value, checked: r.checked,
                    visible: r.getBoundingClientRect().width > 0});
            }
            // Buttons
            for (const b of modal.querySelectorAll('button, .a-button-text, [role="button"]')) {
                const vis = b.getBoundingClientRect().width > 0;
                if (vis) result.push({type: 'button', text: b.textContent.trim().substring(0, 80), 
                    tag: b.tagName, id: b.id, classes: b.className?.substring?.(0, 80) || ''});
            }
            // Links
            for (const a of modal.querySelectorAll('a')) {
                const vis = a.getBoundingClientRect().width > 0;
                if (vis) result.push({type: 'link', text: a.textContent.trim().substring(0, 80),
                    href: a.href?.substring(0, 100) || ''});
            }
            return result;
        }""")
        print("\n=== Interactive elements in modal:")
        for el in interactives:
            print(f"  {json.dumps(el)}")

        # Now select level 0: "Humor & Entertainment" using Playwright's select_option
        print("\n=== Selecting L0: 'Humor & Entertainment'...")
        # Find the select inside the modal
        l0_result = page.evaluate("""() => {
            const modal = document.querySelector('.a-popover-modal[role="dialog"]');
            const selects = modal.querySelectorAll('select');
            const visible = [];
            for (const s of selects) {
                if (s.getBoundingClientRect().width > 0) visible.push(s);
            }
            if (visible.length === 0) return {error: 'no visible selects'};
            const s = visible[0];
            // Find the option
            for (const o of s.options) {
                if (o.text.trim() === 'Humor & Entertainment') {
                    // Use the nativeInputValueSetter + React events trick
                    const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
                    setter.call(s, o.value);
                    s.dispatchEvent(new Event('input', {bubbles: true}));
                    s.dispatchEvent(new Event('change', {bubbles: true}));
                    return {ok: true, name: s.name, value: o.value, text: o.text.trim()};
                }
            }
            return {error: 'option not found', available: Array.from(s.options).slice(0, 10).map(o => o.text.trim())};
        }""")
        print("L0 result:", json.dumps(l0_result))
        time.sleep(3)

        # Check what appeared after L0
        post_l0 = page.evaluate("""() => {
            const modal = document.querySelector('.a-popover-modal[role="dialog"]');
            const selects = modal.querySelectorAll('select');
            const visible = [];
            for (const s of selects) {
                if (s.getBoundingClientRect().width > 0) {
                    visible.push({name: s.name, opts: Array.from(s.options).map(o => o.text.trim())});
                }
            }
            return visible;
        }""")
        print(f"\n=== After L0, visible selects: {len(post_l0)}")
        for s in post_l0:
            print(f"  name={s['name']!r} options={s['opts']}")

        # Select L1: "Puzzles & Games"
        if len(post_l0) >= 2:
            print("\n=== Selecting L1: 'Puzzles & Games'...")
            l1_result = page.evaluate("""() => {
                const modal = document.querySelector('.a-popover-modal[role="dialog"]');
                const selects = modal.querySelectorAll('select');
                const visible = [];
                for (const s of selects) {
                    if (s.getBoundingClientRect().width > 0) visible.push(s);
                }
                const s = visible[1];
                for (const o of s.options) {
                    if (o.text.trim() === 'Puzzles & Games') {
                        const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
                        setter.call(s, o.value);
                        s.dispatchEvent(new Event('input', {bubbles: true}));
                        s.dispatchEvent(new Event('change', {bubbles: true}));
                        return {ok: true, name: s.name, value: o.value};
                    }
                }
                return {error: 'not found', available: Array.from(s.options).map(o => o.text.trim())};
            }""")
            print("L1 result:", json.dumps(l1_result))
            time.sleep(3)

            # Check L2
            post_l1 = page.evaluate("""() => {
                const modal = document.querySelector('.a-popover-modal[role="dialog"]');
                const selects = modal.querySelectorAll('select');
                const visible = [];
                for (const s of selects) {
                    if (s.getBoundingClientRect().width > 0) {
                        visible.push({name: s.name, opts: Array.from(s.options).map(o => o.text.trim())});
                    }
                }
                return visible;
            }""")
            print(f"\n=== After L1, visible selects: {len(post_l1)}")
            for s in post_l1:
                print(f"  name={s['name']!r} options={s['opts']}")

            # Select L2: "Word Search"
            if len(post_l1) >= 3:
                print("\n=== Selecting L2: 'Word Search'...")
                l2_result = page.evaluate("""() => {
                    const modal = document.querySelector('.a-popover-modal[role="dialog"]');
                    const selects = modal.querySelectorAll('select');
                    const visible = [];
                    for (const s of selects) {
                        if (s.getBoundingClientRect().width > 0) visible.push(s);
                    }
                    const s = visible[2];
                    for (const o of s.options) {
                        if (o.text.trim() === 'Word Search') {
                            const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
                            setter.call(s, o.value);
                            s.dispatchEvent(new Event('input', {bubbles: true}));
                            s.dispatchEvent(new Event('change', {bubbles: true}));
                            return {ok: true, name: s.name, value: o.value};
                        }
                    }
                    return {error: 'not found', available: Array.from(s.options).map(o => o.text.trim())};
                }""")
                print("L2 result:", json.dumps(l2_result))
                time.sleep(3)

        # NOW: look for leaf-level interactives — checkboxes, add buttons, links, etc.
        print("\n" + "="*60)
        print("=== LEAF-LEVEL INSPECTION ===")
        print("="*60)

        leaf_info = page.evaluate("""() => {
            const modal = document.querySelector('.a-popover-modal[role="dialog"]');
            if (!modal) return {error: 'no modal'};
            const result = {};

            // All checkboxes
            result.checkboxes = [];
            for (const c of modal.querySelectorAll('input[type="checkbox"]')) {
                const parent = c.closest('div') || c.parentElement;
                result.checkboxes.push({
                    name: c.name, id: c.id, checked: c.checked,
                    visible: c.getBoundingClientRect().width > 0 || c.getBoundingClientRect().height > 0,
                    parentText: parent?.textContent?.trim()?.substring(0, 100) || '',
                    parentHTML: parent?.outerHTML?.substring(0, 300) || ''
                });
            }

            // All current visible selects
            result.visibleSelects = [];
            for (const s of modal.querySelectorAll('select')) {
                if (s.getBoundingClientRect().width > 0) {
                    result.visibleSelects.push({
                        name: s.name,
                        selectedText: s.options[s.selectedIndex]?.text?.trim() || '',
                        selectedValue: s.value,
                        optCount: s.options.length,
                        opts: Array.from(s.options).map(o => ({t: o.text.trim(), v: o.value}))
                    });
                }
            }

            // All visible buttons
            result.buttons = [];
            for (const b of modal.querySelectorAll('button, .a-button, [role="button"]')) {
                if (b.getBoundingClientRect().width > 0) {
                    result.buttons.push({
                        text: b.textContent.trim().substring(0, 80),
                        id: b.id,
                        classes: b.className?.substring?.(0, 100) || '',
                        disabled: b.disabled || false
                    });
                }
            }

            // Links that might be "add" or category selections
            result.links = [];
            for (const a of modal.querySelectorAll('a, [data-action]')) {
                if (a.getBoundingClientRect().width > 0) {
                    result.links.push({
                        tag: a.tagName, text: a.textContent.trim().substring(0, 80),
                        action: a.dataset?.action || '', href: a.href?.substring(0, 100) || '',
                        classes: a.className?.substring?.(0, 80) || ''
                    });
                }
            }

            // Dump the modal's current inner HTML (last 3000 chars to get leaf area)
            const html = modal.innerHTML;
            result.modalHTMLEnd = html.substring(Math.max(0, html.length - 3000));

            // Also look for any rows that might represent selected categories
            result.selectedCategories = [];
            for (const row of modal.querySelectorAll('[class*="selected"], [class*="chosen"], .a-active, .a-selected')) {
                result.selectedCategories.push({
                    tag: row.tagName, text: row.textContent.trim().substring(0, 100),
                    classes: row.className?.substring?.(0, 80) || ''
                });
            }

            return result;
        }""")

        print("\n--- Checkboxes ---")
        for c in leaf_info.get('checkboxes', []):
            print(f"  name={c['name']!r} id={c['id']!r} checked={c['checked']} visible={c['visible']}")
            print(f"    parentText: {c['parentText'][:100]}")
            if c['visible']:
                print(f"    parentHTML: {c['parentHTML'][:200]}")

        print("\n--- Visible Selects (with full options) ---")
        for s in leaf_info.get('visibleSelects', []):
            print(f"  name={s['name']!r} selected={s['selectedText']!r} optCount={s['optCount']}")
            for o in s['opts']:
                marker = " <-- SELECTED" if o['v'] == s['selectedValue'] and o['v'] else ""
                print(f"    '{o['t']}' = {o['v']!r}{marker}")

        print("\n--- Buttons ---")
        for b in leaf_info.get('buttons', []):
            print(f"  text={b['text']!r} id={b['id']!r} disabled={b['disabled']}")

        print("\n--- Links/Actions ---")
        for l in leaf_info.get('links', []):
            print(f"  tag={l['tag']} text={l['text']!r} action={l['action']!r}")

        print("\n--- Selected Categories ---")
        for s in leaf_info.get('selectedCategories', []):
            print(f"  tag={s['tag']} text={s['text']!r}")

        print("\n--- Modal HTML End (last 1500 chars) ---")
        print(leaf_info.get('modalHTMLEnd', '')[:1500])

        print("\n=== PROBE DONE — press Enter to close ===")
        input()
        ctx.close()

if __name__ == "__main__":
    probe()
