#!/usr/bin/env python3
"""Probe the KDP Series popover to map its DOM structure.

Usage:
  1. Open KDP Step 1 page in browser.
  2. Run this script — it will click "Add to series" and dump the popover DOM.

Dumps:
  - The popover content (buttons like 'Select series', 'Create series')
  - After clicking 'Create series': the form fields (Main/Related content, 
    series title input, volume input, submit button)
"""
import sys, time
sys.path.insert(0, ".")
from pathlib import Path

def main():
    from playwright.sync_api import sync_playwright
    profile_dir = str(Path("data/browser_profiles/amazon_kdp").resolve())

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            headless=False,
            channel="chrome",
            args=["--start-maximized"],
            no_viewport=True,
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        print("Current URL:", page.url)

        if "title-setup" not in page.url:
            page.goto("https://kdp.amazon.com/en_US/title-setup/paperback/new/details", timeout=60000)
            page.wait_for_load_state("domcontentloaded", timeout=30000)
            time.sleep(5)

        print("\n=== Step 1: Finding 'Add to series' button ===")
        
        add_btn = page.evaluate("""() => {
            const results = [];
            // Look for the series button
            for (const sel of [
                '[data-test-id="add-series-details-button"]',
                '#add_series_button',
                '#add_series_button button',
            ]) {
                for (const el of document.querySelectorAll(sel)) {
                    results.push({
                        selector: sel,
                        tag: el.tagName,
                        text: el.textContent.trim().slice(0, 100),
                        id: el.id,
                        'data-test-id': el.getAttribute('data-test-id'),
                        outerHTML: el.outerHTML.slice(0, 500),
                        visible: el.getBoundingClientRect().width > 0,
                    });
                }
            }
            // Also search by text
            for (const el of document.querySelectorAll('button, a, span, .a-button')) {
                if ((el.textContent || '').toLowerCase().includes('series') &&
                    el.getBoundingClientRect().width > 0) {
                    results.push({
                        selector: 'text-search',
                        tag: el.tagName,
                        text: el.textContent.trim().slice(0, 100),
                        id: el.id,
                        outerHTML: el.outerHTML.slice(0, 500),
                        visible: true,
                    });
                }
            }
            return results;
        }""")
        print(f"Found {len(add_btn)} series-related elements:")
        for el in add_btn:
            print(f"  [{el.get('selector')}] <{el['tag']}> visible={el['visible']}")
            print(f"    text: {el['text']!r}")
            print(f"    html: {el.get('outerHTML', '')[:200]}")
            print()

        print("Clicking the 'Add to series' button...")
        page.evaluate("""() => {
            const btn = document.querySelector('[data-test-id="add-series-details-button"]')
                || document.querySelector('#add_series_button button');
            if (btn) btn.click();
        }""")
        time.sleep(4)

        # Dump all popovers
        print("\n=== Step 2: Popover content after click ===")
        popovers = page.evaluate("""() => {
            const results = [];
            for (const pop of document.querySelectorAll('[id^="a-popover-content-"]')) {
                const rect = pop.getBoundingClientRect();
                results.push({
                    id: pop.id,
                    visible: rect.width > 0,
                    html: pop.innerHTML.slice(0, 3000),
                    buttons: Array.from(pop.querySelectorAll('button, a, .a-button-text, [role="button"]'))
                        .map(b => ({
                            tag: b.tagName,
                            text: b.textContent.trim().slice(0, 100),
                            cls: (b.className || '').slice(0, 80),
                            visible: b.getBoundingClientRect().width > 0,
                        })),
                });
            }
            return results;
        }""")
        for p in popovers:
            vis = "VISIBLE" if p["visible"] else "hidden"
            print(f"  [{vis}] {p['id']}")
            print(f"  Buttons inside:")
            for b in p["buttons"]:
                bvis = "VISIBLE" if b["visible"] else "hidden"
                print(f"    [{bvis}] <{b['tag']}> cls={b['cls'][:50]!r} text={b['text']!r}")
            print(f"  HTML (first 1500 chars):")
            print(f"    {p['html'][:1500]}")
            print()

        # Also check modals
        modals = page.evaluate("""() => {
            const results = [];
            for (const m of document.querySelectorAll('.a-popover-modal')) {
                const rect = m.getBoundingClientRect();
                results.push({
                    visible: rect.width > 0,
                    cls: m.className,
                    html: m.innerHTML.slice(0, 3000),
                });
            }
            return results;
        }""")
        print(f"\n=== Modals ({len(modals)} found) ===")
        for m in modals:
            vis = "VISIBLE" if m["visible"] else "hidden"
            print(f"  [{vis}] class={m['cls']}")
            print(f"  HTML: {m['html'][:2000]}")
            print()

        # Try clicking "Create series"
        print("\n=== Step 3: Clicking 'Create series' ===")
        clicked = page.evaluate("""() => {
            for (const pop of document.querySelectorAll('[id^="a-popover-content-"]')) {
                if (pop.getBoundingClientRect().width === 0) continue;
                for (const el of pop.querySelectorAll('button, a, .a-button-text, span')) {
                    const t = el.textContent.trim().toLowerCase();
                    if (t.includes('create') && t.includes('series')) {
                        el.click();
                        return { found: true, text: el.textContent.trim() };
                    }
                }
            }
            return { found: false };
        }""")
        print(f"  Click result: {clicked}")
        time.sleep(5)

        # Now dump the create-series form
        print("\n=== Step 4: Create series form (after click) ===")
        form_dump = page.evaluate("""() => {
            const result = {
                popovers: [],
                modals: [],
                all_visible_inputs: [],
                all_visible_buttons: [],
            };
            // Popovers
            for (const pop of document.querySelectorAll('[id^="a-popover-content-"]')) {
                if (pop.getBoundingClientRect().width === 0) continue;
                result.popovers.push({
                    id: pop.id,
                    html: pop.innerHTML.slice(0, 5000),
                    inputs: Array.from(pop.querySelectorAll('input')).map(i => ({
                        type: i.type, name: i.name, id: i.id, value: i.value,
                        placeholder: i.placeholder,
                        visible: i.getBoundingClientRect().width > 0,
                    })),
                    radios: Array.from(pop.querySelectorAll('input[type="radio"]')).map(r => ({
                        name: r.name, value: r.value, id: r.id, checked: r.checked,
                        label: document.querySelector('label[for="' + r.id + '"]')?.textContent?.trim(),
                        visible: r.getBoundingClientRect().width > 0,
                    })),
                    buttons: Array.from(pop.querySelectorAll('button, .a-button-text')).map(b => ({
                        text: b.textContent.trim().slice(0, 100),
                        cls: (b.className || '').slice(0, 60),
                        visible: b.getBoundingClientRect().width > 0,
                    })),
                    links: Array.from(pop.querySelectorAll('a, span, label, div'))
                        .filter(el => el.getBoundingClientRect().width > 0)
                        .filter(el => el.textContent.trim().toLowerCase().includes('main') ||
                                      el.textContent.trim().toLowerCase().includes('related') ||
                                      el.textContent.trim().toLowerCase().includes('content') ||
                                      el.textContent.trim().toLowerCase().includes('add') ||
                                      el.textContent.trim().toLowerCase().includes('series'))
                        .map(el => ({
                            tag: el.tagName,
                            text: el.textContent.trim().slice(0, 100),
                            cls: (el.className || '').slice(0, 60),
                        })),
                });
            }
            // Modals  
            for (const m of document.querySelectorAll('.a-popover-modal[role="dialog"]')) {
                if (m.getBoundingClientRect().width === 0 && 
                    window.getComputedStyle(m).display === 'none') continue;
                result.modals.push({
                    html: m.innerHTML.slice(0, 5000),
                });
            }
            return result;
        }""")
        
        for p in form_dump.get("popovers", []):
            print(f"  Popover {p['id']}:")
            print(f"  Inputs:")
            for i in p.get("inputs", []):
                vis = "VISIBLE" if i["visible"] else "hidden"
                print(f"    [{vis}] type={i['type']} name={i['name']!r} id={i['id']!r} placeholder={i.get('placeholder','')!r}")
            print(f"  Radios:")
            for r in p.get("radios", []):
                vis = "VISIBLE" if r["visible"] else "hidden"
                chk = " [CHECKED]" if r["checked"] else ""
                print(f"    [{vis}]{chk} name={r['name']!r} value={r['value']!r} label={r.get('label','')!r}")
            print(f"  Buttons:")
            for b in p.get("buttons", []):
                vis = "VISIBLE" if b["visible"] else "hidden"
                print(f"    [{vis}] text={b['text']!r}")
            print(f"  Main/Related/Content/Add links:")
            for l in p.get("links", []):
                print(f"    <{l['tag']}> cls={l['cls']!r} text={l['text']!r}")
            print(f"\n  RAW HTML (first 3000):")
            print(f"  {p['html'][:3000]}")
            print()
        
        for m in form_dump.get("modals", []):
            print(f"  Modal HTML (first 3000):")
            print(f"  {m['html'][:3000]}")
            print()

        print("\nProbe complete. Browser stays open.")
        input("Press Enter to exit...")
        ctx.close()

if __name__ == "__main__":
    main()
