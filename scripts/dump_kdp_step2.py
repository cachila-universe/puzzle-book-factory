#!/usr/bin/env python3
"""Diagnostic: dump KDP Step 2 page structure to understand the real DOM.

Run with the dashboard running and a KDP book open on Step 2 (Content page).
This connects to the existing browser session, navigates to any open KDP tab,
and dumps:
  1. All radio buttons (name, id, value, label text, surrounding text)
  2. All <select> elements (name, id, options, surrounding text)
  3. All section headings/legends near radio buttons
  4. The full text content of the AI-related area (if found)

Output goes to data/kdp_step2_dump.json
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright


def main():
    profile_dir = Path("data/browser_profiles/amazon_kdp")
    chrome_path = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(profile_dir),
            executable_path=chrome_path,
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )

        # Find the KDP tab
        page = None
        for pg in context.pages:
            if "kdp.amazon" in pg.url:
                page = pg
                break

        if not page:
            print("No KDP tab found. Open KDP Step 2 (Content) page first.")
            # List all open tabs
            for pg in context.pages:
                print(f"  Tab: {pg.url[:80]}")
            context.close()
            return

        print(f"Found KDP tab: {page.url[:80]}")
        print("Dumping page structure...\n")

        # Scroll to the bottom to force lazy-loading, then back to top
        page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        time.sleep(3)
        page.evaluate("() => window.scrollTo(0, 0)")
        time.sleep(1)

        dump = page.evaluate("""() => {
            const result = {
                url: location.href,
                title: document.title,
                radios: [],
                selects: [],
                sections: [],
                ai_area: null,
                all_headings: [],
                trim_size_area: null,
            };

            // 1. Dump ALL headings on the page
            for (const el of document.querySelectorAll('h1, h2, h3, h4, h5, legend, [class*="heading"], [class*="header"]')) {
                const t = (el.textContent || '').trim();
                if (t && t.length < 200) {
                    result.all_headings.push({
                        tag: el.tagName,
                        text: t.slice(0, 100),
                        id: el.id || '',
                        className: (el.className || '').toString().slice(0, 100),
                    });
                }
            }

            // 2. Dump ALL radio buttons
            for (const r of document.querySelectorAll('input[type="radio"]')) {
                const rect = r.getBoundingClientRect();
                const lbl = document.querySelector('label[for="' + r.id + '"]');
                const lblText = (lbl?.textContent || '').trim();

                // Get surrounding context (walk up 3 levels, collect headings)
                let context = '';
                let node = r;
                for (let i = 0; i < 5; i++) {
                    node = node.parentElement;
                    if (!node) break;
                    // Collect any direct headings, legends, labels
                    for (const child of node.children) {
                        const ct = (child.textContent || '').trim();
                        if (['H1','H2','H3','H4','H5','LEGEND','LABEL'].includes(child.tagName)
                            && ct.length < 200) {
                            context += child.tagName + ': ' + ct.slice(0, 80) + ' | ';
                        }
                    }
                    // Check for section-like classes
                    const cls = (node.className || '').toString();
                    if (cls.length > 0 && cls.length < 200) {
                        context += 'class: ' + cls.slice(0, 60) + ' | ';
                    }
                }

                result.radios.push({
                    id: r.id,
                    name: r.name,
                    value: r.value,
                    checked: r.checked,
                    disabled: r.disabled,
                    visible: rect.width > 0 && rect.height > 0,
                    labelText: lblText.slice(0, 100),
                    context: context.slice(0, 300),
                    y: Math.round(rect.top),
                });
            }

            // 3. Dump ALL <select> elements
            for (const s of document.querySelectorAll('select')) {
                const rect = s.getBoundingClientRect();
                const options = Array.from(s.options).map(o => ({
                    value: o.value,
                    text: o.text.trim().slice(0, 60),
                    selected: o.selected,
                }));

                // Surrounding text
                let context = '';
                let node = s;
                for (let i = 0; i < 5; i++) {
                    node = node.parentElement;
                    if (!node) break;
                    for (const child of node.children) {
                        const ct = (child.textContent || '').trim();
                        if (['H1','H2','H3','H4','H5','LEGEND','LABEL','SPAN'].includes(child.tagName)
                            && ct.length < 200) {
                            context += child.tagName + ': ' + ct.slice(0, 80) + ' | ';
                        }
                    }
                }

                result.selects.push({
                    id: s.id,
                    name: s.name,
                    visible: rect.width > 0 && rect.height > 0,
                    selectedValue: s.value,
                    options: options,
                    context: context.slice(0, 300),
                    y: Math.round(rect.top),
                });
            }

            // 4. Find the AI section specifically
            const allText = document.body.innerText.toLowerCase();
            const aiKeywords = ['ai-generated', 'ai tool', 'generative ai', 'artificial intelligence',
                                'did you use', 'use of ai'];
            const aiMatches = [];
            for (const kw of aiKeywords) {
                const idx = allText.indexOf(kw);
                if (idx >= 0) {
                    aiMatches.push({keyword: kw, position: idx, snippet: allText.slice(Math.max(0, idx - 50), idx + 100)});
                }
            }
            result.ai_area = {
                found: aiMatches.length > 0,
                matches: aiMatches,
            };

            // 5. Find trim size section
            const trimKeywords = ['trim size', 'different size', '8.5', '6 x 9', '6x9'];
            const trimMatches = [];
            for (const kw of trimKeywords) {
                const idx = allText.indexOf(kw.toLowerCase());
                if (idx >= 0) {
                    trimMatches.push({keyword: kw, position: idx, snippet: allText.slice(Math.max(0, idx - 30), idx + 80)});
                }
            }
            result.trim_size_area = {
                found: trimMatches.length > 0,
                matches: trimMatches,
            };

            // 6. Dump fieldsets and sections with class names
            for (const el of document.querySelectorAll('fieldset, section, [class*="section"], [id*="section"]')) {
                const t = (el.textContent || '').trim().slice(0, 150);
                if (t) {
                    result.sections.push({
                        tag: el.tagName,
                        id: el.id || '',
                        className: (el.className || '').toString().slice(0, 100),
                        textPreview: t.slice(0, 100),
                        y: Math.round(el.getBoundingClientRect().top),
                    });
                }
            }

            return result;
        }""")

        # Save the dump
        out_path = Path("data/kdp_step2_dump.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(dump, indent=2, ensure_ascii=False))
        print(f"Dump saved to {out_path}")

        # Print summary
        print(f"\nPage: {dump['url'][:80]}")
        print(f"Headings: {len(dump['all_headings'])}")
        print(f"Radios: {len(dump['radios'])}")
        print(f"Selects: {len(dump['selects'])}")
        print(f"Sections: {len(dump['sections'])}")

        print("\n=== RADIOS ===")
        for r in dump['radios']:
            vis = "V" if r['visible'] else "H"
            chk = "*" if r['checked'] else " "
            print(f"  [{vis}{chk}] name={r['name'][:30]} val={r['value'][:20]} label='{r['labelText'][:40]}' y={r['y']}")
            if r['context']:
                print(f"       ctx: {r['context'][:120]}")

        print("\n=== SELECTS ===")
        for s in dump['selects']:
            vis = "V" if s['visible'] else "H"
            print(f"  [{vis}] name={s['name'][:30]} id={s['id'][:30]} val={s['selectedValue'][:20]} opts={len(s['options'])} y={s['y']}")
            for o in s['options'][:5]:
                sel = " *" if o['selected'] else ""
                print(f"       {o['value'][:20]} = '{o['text'][:40]}'{sel}")
            if len(s['options']) > 5:
                print(f"       ... +{len(s['options'])-5} more")
            if s['context']:
                print(f"       ctx: {s['context'][:120]}")

        print("\n=== AI AREA ===")
        if dump['ai_area']['found']:
            for m in dump['ai_area']['matches']:
                print(f"  Keyword '{m['keyword']}' at pos {m['position']}")
                print(f"    ...{m['snippet']}...")
        else:
            print("  NOT FOUND on page")

        print("\n=== TRIM SIZE AREA ===")
        if dump['trim_size_area']['found']:
            for m in dump['trim_size_area']['matches']:
                print(f"  Keyword '{m['keyword']}' at pos {m['position']}")
                print(f"    ...{m['snippet']}...")
        else:
            print("  NOT FOUND on page")

        print("\n=== HEADINGS ===")
        for h in dump['all_headings']:
            print(f"  <{h['tag']}> {h['text'][:80]}  id={h['id'][:30]} class={h['className'][:40]}")

        context.close()
        print("\nDone. Full dump in data/kdp_step2_dump.json")


if __name__ == "__main__":
    main()
