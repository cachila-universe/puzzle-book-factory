#!/usr/bin/env python3
"""Probe KDP Step 2 (Book Content) page DOM to map every form element.

Usage:
  1. Open KDP in your browser and fill Step 1 manually (or let automation do it).
  2. Once you're on the Step 2 "Paperback Content" page, run this script.
  
This script connects to an EXISTING KDP session (system Chrome profile)
and dumps:
  - All radio buttons with their name, value, id, and associated label text
  - All checkboxes similarly
  - All buttons with their text
  - All file inputs
  - All select elements with their options
  - Specific sections: ISBN, Cover, AI-generated content
"""
import json, sys, time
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
        
        # Navigate to the new paperback content page (Step 2)
        # If already on Step 2, this will just reload
        print("Current URL:", page.url)
        
        if "title-setup" not in page.url:
            print("Navigating to KDP new paperback setup...")
            page.goto("https://kdp.amazon.com/en_US/title-setup/paperback/new/details", timeout=60000)
            page.wait_for_load_state("domcontentloaded", timeout=30000)
            time.sleep(5)
            print("You need to fill Step 1 first, then click Save and Continue.")
            print("Once on Step 2, press Enter here to continue...")
            input()
        
        print("\n" + "=" * 80)
        print("PROBING KDP STEP 2 DOM")
        print("=" * 80)

        # Dump ALL radios
        radios = page.evaluate("""() => {
            const results = [];
            for (const r of document.querySelectorAll('input[type="radio"]')) {
                const lbl = document.querySelector('label[for="' + r.id + '"]');
                const closest_lbl = r.closest('label');
                let section = '';
                let node = r;
                for (let i = 0; i < 10; i++) {
                    node = node.parentElement;
                    if (!node) break;
                    const h = node.querySelector('h2, h3, h4, legend');
                    if (h) { section = h.textContent.trim(); break; }
                }
                results.push({
                    name: r.name,
                    value: r.value,
                    id: r.id,
                    checked: r.checked,
                    disabled: r.disabled,
                    visible: r.getBoundingClientRect().width > 0,
                    label_for: lbl ? lbl.textContent.trim().slice(0, 100) : null,
                    closest_label: closest_lbl ? closest_lbl.textContent.trim().slice(0, 100) : null,
                    section: section,
                });
            }
            return results;
        }""")
        print("\n=== RADIO BUTTONS ===")
        for r in radios:
            vis = "VISIBLE" if r["visible"] else "hidden"
            chk = " [CHECKED]" if r["checked"] else ""
            dis = " [DISABLED]" if r["disabled"] else ""
            print(f"  [{vis}]{chk}{dis} name={r['name']!r} value={r['value']!r} id={r['id']!r}")
            print(f"    label[for]: {r['label_for']}")
            print(f"    closest label: {r['closest_label']}")
            print(f"    section: {r['section']}")
            print()

        # Dump ALL checkboxes
        checkboxes = page.evaluate("""() => {
            const results = [];
            for (const c of document.querySelectorAll('input[type="checkbox"]')) {
                const lbl = document.querySelector('label[for="' + c.id + '"]');
                const closest_lbl = c.closest('label');
                let section = '';
                let node = c;
                for (let i = 0; i < 10; i++) {
                    node = node.parentElement;
                    if (!node) break;
                    const h = node.querySelector('h2, h3, h4, legend');
                    if (h) { section = h.textContent.trim(); break; }
                }
                results.push({
                    name: c.name,
                    value: c.value,
                    id: c.id,
                    checked: c.checked,
                    visible: c.getBoundingClientRect().width > 0,
                    label_for: lbl ? lbl.textContent.trim().slice(0, 100) : null,
                    closest_label: closest_lbl ? closest_lbl.textContent.trim().slice(0, 100) : null,
                    section: section,
                });
            }
            return results;
        }""")
        print("\n=== CHECKBOXES ===")
        for c in checkboxes:
            vis = "VISIBLE" if c["visible"] else "hidden"
            chk = " [CHECKED]" if c["checked"] else ""
            print(f"  [{vis}]{chk} name={c['name']!r} value={c['value']!r} id={c['id']!r}")
            print(f"    label[for]: {c['label_for']}")
            print(f"    closest label: {c['closest_label']}")
            print(f"    section: {c['section']}")
            print()

        # Dump ALL buttons
        buttons = page.evaluate("""() => {
            const results = [];
            for (const b of document.querySelectorAll(
                'button, input[type="submit"], input[type="button"], .a-button, [role="button"]'
            )) {
                results.push({
                    tag: b.tagName,
                    type: b.type || '',
                    text: (b.textContent || b.value || '').trim().slice(0, 120),
                    id: b.id,
                    'data-test-id': b.getAttribute('data-test-id') || '',
                    cls: b.className?.slice(0, 80) || '',
                    visible: b.getBoundingClientRect().width > 0,
                    disabled: b.disabled,
                });
            }
            return results;
        }""")
        print("\n=== BUTTONS ===")
        for b in buttons:
            vis = "VISIBLE" if b["visible"] else "hidden"
            dis = " [DISABLED]" if b.get("disabled") else ""
            print(f"  [{vis}]{dis} <{b['tag']}> id={b['id']!r} data-test-id={b.get('data-test-id','')} text={b['text']!r}")
            print()

        # Dump file inputs
        file_inputs = page.evaluate("""() => {
            const results = [];
            for (const f of document.querySelectorAll('input[type="file"]')) {
                results.push({
                    name: f.name,
                    id: f.id,
                    accept: f.accept,
                    visible: f.getBoundingClientRect().width > 0,
                    multiple: f.multiple,
                });
            }
            return results;
        }""")
        print("\n=== FILE INPUTS ===")
        for f in file_inputs:
            vis = "VISIBLE" if f["visible"] else "hidden"
            print(f"  [{vis}] name={f['name']!r} id={f['id']!r} accept={f['accept']!r}")
            print()

        # Dump select elements
        selects = page.evaluate("""() => {
            const results = [];
            for (const s of document.querySelectorAll('select')) {
                if (s.getBoundingClientRect().width === 0) continue;
                const opts = Array.from(s.options).map(o => ({
                    text: o.text.trim(),
                    value: o.value,
                    selected: o.selected,
                }));
                results.push({
                    name: s.name,
                    id: s.id,
                    options: opts.slice(0, 20),
                    totalOptions: s.options.length,
                });
            }
            return results;
        }""")
        print("\n=== SELECT DROPDOWNS ===")
        for s in selects:
            print(f"  name={s['name']!r} id={s['id']!r} ({s['totalOptions']} options)")
            for o in s["options"]:
                sel = " [SELECTED]" if o["selected"] else ""
                print(f"    {o['text']!r} -> {o['value']!r}{sel}")
            print()

        # Look specifically for ISBN, Cover, AI sections
        sections = page.evaluate("""() => {
            const results = [];
            for (const el of document.querySelectorAll('h2, h3, h4, h5, legend, .a-text-bold')) {
                if (el.getBoundingClientRect().width === 0) continue;
                results.push({
                    tag: el.tagName,
                    text: el.textContent.trim().slice(0, 150),
                    cls: el.className?.slice(0, 60) || '',
                });
            }
            return results;
        }""")
        print("\n=== SECTION HEADINGS ===")
        for s in sections:
            print(f"  <{s['tag']}> class={s['cls']!r} → {s['text']!r}")
        
        # Dump the ISBN section specifically  
        isbn_section = page.evaluate("""() => {
            const result = { html: '' };
            // Find the ISBN heading/container
            for (const el of document.querySelectorAll('*')) {
                const t = el.textContent?.toLowerCase() || '';
                if (t.includes('isbn') && el.getBoundingClientRect().width > 0) {
                    // Find the closest section container
                    let node = el;
                    for (let i = 0; i < 5; i++) {
                        node = node.parentElement;
                        if (!node) break;
                        if (node.querySelector('input[type="radio"]') || 
                            node.querySelector('button')) {
                            result.html = node.innerHTML.slice(0, 3000);
                            break;
                        }
                    }
                    if (result.html) break;
                }
            }
            return result;
        }""")
        print("\n=== ISBN SECTION HTML (first 3000 chars) ===")
        print(isbn_section.get("html", "NOT FOUND")[:3000])

        # Dump the AI content section
        ai_section = page.evaluate("""() => {
            const result = { html: '' };
            for (const el of document.querySelectorAll('h2, h3, h4, legend, p, span')) {
                const t = (el.textContent || '').toLowerCase();
                if ((t.includes('ai-generated') || t.includes('ai tool') || 
                     t.includes('artificial intelligence')) && el.getBoundingClientRect().width > 0) {
                    let node = el;
                    for (let i = 0; i < 8; i++) {
                        node = node.parentElement;
                        if (!node) break;
                        if (node.querySelector('input[type="radio"]') &&
                            node.querySelector('input[type="checkbox"]')) {
                            result.html = node.innerHTML.slice(0, 5000);
                            break;
                        }
                    }
                    if (result.html) break;
                }
            }
            return result;
        }""")
        print("\n=== AI CONTENT SECTION HTML (first 5000 chars) ===")
        print(ai_section.get("html", "NOT FOUND")[:5000])

        # Cover section
        cover_section = page.evaluate("""() => {
            const result = { html: '' };
            for (const el of document.querySelectorAll('h2, h3, h4, legend')) {
                const t = (el.textContent || '').toLowerCase();
                if (t.includes('cover') && el.getBoundingClientRect().width > 0) {
                    let node = el;
                    for (let i = 0; i < 5; i++) {
                        node = node.parentElement;
                        if (!node) break;
                        if (node.querySelector('input[type="radio"]') ||
                            node.querySelector('button')) {
                            result.html = node.innerHTML.slice(0, 3000);
                            break;
                        }
                    }
                    if (result.html) break;
                }
            }
            return result;
        }""")
        print("\n=== COVER SECTION HTML (first 3000 chars) ===")
        print(cover_section.get("html", "NOT FOUND")[:3000])
        
        print("\n\nProbe complete. Browser stays open — close manually when done.")
        input("Press Enter to exit...")
        ctx.close()

if __name__ == "__main__":
    main()
