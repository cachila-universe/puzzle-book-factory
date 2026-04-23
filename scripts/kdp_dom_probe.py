"""
kdp_dom_probe.py  (fully autonomous)
=====================================
Opens the real KDP Chrome profile, lands on the bookshelf,
finds the first paperback draft, navigates to its Step 2
(Content Details) page, and dumps the exact DOM state needed
to fix automation.py.

Output: stdout + /tmp/kdp_dom_probe.json + /tmp/kdp_step2_screenshot.png

Usage:
    .venv/bin/python scripts/kdp_dom_probe.py
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright

PROFILE_DIR = str(
    Path(__file__).parent.parent / "data" / "browser_profiles" / "amazon_kdp"
)


PROBE_JS = """() => {
    const out = {
        url: window.location.href,
        radios: [],
        selects: [],
        ai_elements: [],
        trim_elements: [],
        dim_elements: [],
        all_links: [],
    };

    for (const r of document.querySelectorAll('input[type="radio"]')) {
        const rect = r.getBoundingClientRect();
        const lbl  = document.querySelector('label[for="' + r.id + '"]');
        const chain = [];
        let node = r.parentElement;
        for (let i = 0; i < 8 && node && node !== document.body; i++) {
            const cls = (node.className || '').toString().replace(/\\s+/g,' ').slice(0,60);
            chain.push(node.tagName + '#' + (node.id||'-') + ' .' + cls);
            node = node.parentElement;
        }
        out.radios.push({
            id:           r.id,
            name:         r.name,
            value:        r.value,
            checked:      r.checked,
            disabled:     r.disabled,
            vis_w:        Math.round(rect.width),
            vis_h:        Math.round(rect.height),
            rect_top:     Math.round(rect.top),
            label_text:   (lbl?.textContent || '').trim().slice(0, 120),
            label_for:    (lbl?.htmlFor || ''),
            parent_chain: chain,
        });
    }

    for (const s of document.querySelectorAll('select')) {
        const rect = s.getBoundingClientRect();
        const chain = [];
        let node = s.parentElement;
        for (let i = 0; i < 4 && node && node !== document.body; i++) {
            chain.push(node.tagName + '#' + (node.id||'-'));
            node = node.parentElement;
        }
        out.selects.push({
            id:           s.id,
            name:         s.name,
            vis_w:        Math.round(rect.width),
            rect_top:     Math.round(rect.top),
            options:      Array.from(s.options).map(o => ({val: o.value, text: o.text.trim().slice(0,80)})),
            parent_chain: chain,
        });
    }

    const AI_RE = /\\bai\\b|artificial.intelligen|ai.generat|ai.tool|ai.content/i;
    for (const el of document.querySelectorAll('*')) {
        const t = (el.textContent || '').trim();
        if (!AI_RE.test(t)) continue;
        if (t.length > 600 || el.children.length > 8) continue;
        const rect = el.getBoundingClientRect();
        out.ai_elements.push({
            tag: el.tagName, id: el.id,
            cls: (el.className||'').toString().slice(0,60),
            text: t.slice(0, 200), vis_w: Math.round(rect.width),
            rect_top: Math.round(rect.top), children: el.children.length,
        });
    }

    const TRIM_RE = /trim\\s*size|different size|select.*size|change.*size|book size/i;
    for (const el of document.querySelectorAll('a, button, span, div, [role="button"], label')) {
        const t = (el.textContent || '').trim();
        if (!TRIM_RE.test(t) || t.length > 300) continue;
        const rect = el.getBoundingClientRect();
        out.trim_elements.push({
            tag: el.tagName, id: el.id,
            cls: (el.className||'').toString().slice(0,60),
            text: t.slice(0, 150), vis_w: Math.round(rect.width),
            rect_top: Math.round(rect.top), href: el.getAttribute('href') || '',
        });
    }

    const DIM_RE = /8[.,]5/;
    for (const el of document.querySelectorAll('*')) {
        const t = (el.textContent || '').trim();
        if (!DIM_RE.test(t) || t.length > 300 || el.children.length > 4) continue;
        const rect = el.getBoundingClientRect();
        out.dim_elements.push({
            tag: el.tagName, id: el.id,
            cls: (el.className||'').toString().slice(0,60),
            text: t.slice(0, 150), vis_w: Math.round(rect.width),
            rect_top: Math.round(rect.top),
        });
    }

    for (const a of document.querySelectorAll('a[href]')) {
        const h = a.href || '';
        const t = (a.textContent || '').trim().slice(0,80);
        if (h && (h.includes('content') || h.includes('print') || h.includes('paperback')
                  || t.toLowerCase().includes('edit') || t.toLowerCase().includes('content'))) {
            out.all_links.push({href: h, text: t});
        }
    }

    return out;
}"""


def has_file_input(page):
    try:
        return page.evaluate("() => document.querySelectorAll('input[type=\"file\"]').length") > 0
    except Exception:
        return False


def navigate_to_step2(page):
    for txt in ["Continue", "Accept", "Got it", "Dismiss", "Skip", "Close"]:
        try:
            btn = page.locator(f'button:has-text("{txt}"), a:has-text("{txt}")').first
            if btn.is_visible(timeout=400):
                btn.click()
                time.sleep(0.5)
        except Exception:
            pass

    if has_file_input(page):
        print(f"  Already on Step 2: {page.url}")
        return True

    print(f"  Current URL: {page.url}")

    links = page.evaluate("""() => {
        const out = [];
        for (const a of document.querySelectorAll('a')) {
            const h = a.href || '';
            const t = (a.textContent || '').trim().toLowerCase();
            if (h.includes('content') && (t.includes('edit') || t.includes('content'))) {
                out.push({href: h, text: (a.textContent||'').trim().slice(0,60)});
            }
        }
        for (const btn of document.querySelectorAll('button, [role="button"]')) {
            const t = (btn.textContent||'').trim().toLowerCase();
            if (t.includes('paperback content') || t.includes('edit content')) {
                const parent = btn.closest('a') || btn;
                out.push({href: parent.href||'', text: btn.textContent.trim().slice(0,60), isButton: true});
            }
        }
        return out;
    }""")

    print(f"  Found {len(links)} content links:")
    for lnk in links[:10]:
        print(f"    {lnk['text']!r}  ->  {lnk['href']}")

    for lnk in links:
        t = lnk["text"].lower()
        h = lnk["href"]
        if "paperback" in t or ("content" in h and "print" in h.lower()):
            print(f"  Navigating to: {lnk['text']!r}")
            try:
                page.goto(h, timeout=20000, wait_until="domcontentloaded")
                time.sleep(4)
            except Exception as e:
                print(f"  nav error: {e}")
            if has_file_input(page):
                return True
            for save_txt in ["Save and continue", "Save & Continue", "Continue"]:
                try:
                    btn = page.locator(f'button:has-text("{save_txt}")').first
                    if btn.is_visible(timeout=2000):
                        btn.click()
                        time.sleep(4)
                        break
                except Exception:
                    pass
            if has_file_input(page):
                return True

    print(f"  WARNING: Could not reach Step 2. Final URL: {page.url}")
    return has_file_input(page)


def main():
    print("=" * 70)
    print("KDP DOM PROBE — Fully Autonomous")
    print("=" * 70)
    print(f"Profile: {PROFILE_DIR}\n")

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            headless=False,
            channel="chrome",
            args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
            ignore_default_args=["--enable-automation"],
            no_viewport=True,
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        print("Step 1: Navigate to KDP bookshelf...")
        try:
            page.goto(
                "https://kdp.amazon.com/en_US/bookshelf",
                timeout=25000,
                wait_until="domcontentloaded",
            )
        except Exception as e:
            print(f"  (note: {e})")
        time.sleep(5)
        print(f"  Landed on: {page.url}")

        print("\nStep 2: Navigate to a book Content page...")
        on_step2 = navigate_to_step2(page)
        print(f"  On Step 2: {on_step2}  URL: {page.url}")

        print("\nStep 3: Scroll to trigger lazy loading...")
        for scroll_pos in [0.25, 0.5, 0.75, 1.0, 0.0]:
            page.evaluate(f"() => window.scrollTo(0, document.documentElement.scrollHeight * {scroll_pos})")
            time.sleep(1.5)

        ss_path = "/tmp/kdp_step2_screenshot.png"
        try:
            page.screenshot(path=ss_path, full_page=True)
            print(f"  Screenshot: {ss_path}")
        except Exception as e:
            print(f"  Screenshot failed: {e}")

        print("\nStep 4: Probing DOM...")
        data = page.evaluate(PROBE_JS)
        data["final_url"] = page.url
        data["on_step2"] = on_step2

        ctx.close()

    out_path = Path("/tmp/kdp_dom_probe.json")
    out_path.write_text(json.dumps(data, indent=2))

    print("\n" + "=" * 70)
    print(f"URL: {data['final_url']}")
    print(f"On Step 2 (has file inputs): {data['on_step2']}")
    print("=" * 70)

    print(f"\n-- RADIO INPUTS ({len(data['radios'])}) --")
    for r in data["radios"]:
        print(f"  id={r['id']!r}")
        print(f"    name={r['name']!r}  value={r['value']!r}  vis_w={r['vis_w']}  checked={r['checked']}")
        print(f"    label={r['label_text']!r}")
        print(f"    parents: {' > '.join(r['parent_chain'][:4])}")

    print(f"\n-- SELECT ELEMENTS ({len(data['selects'])}) --")
    for s in data["selects"]:
        print(f"  id={s['id']!r}  name={s['name']!r}  vis_w={s['vis_w']}  top={s['rect_top']}")
        print(f"    parents: {' > '.join(s['parent_chain'])}")
        for o in s["options"]:
            print(f"    opt  val={o['val']!r:30s}  text={o['text']!r}")

    print(f"\n-- AI-RELATED ELEMENTS ({len(data['ai_elements'])}) --")
    for e in data["ai_elements"]:
        print(f"  <{e['tag']}#'{e['id']}'> vis_w={e['vis_w']}  top={e['rect_top']}  children={e['children']}")
        print(f"    {e['text']!r}")

    print(f"\n-- TRIM/SIZE ELEMENTS ({len(data['trim_elements'])}) --")
    for e in data["trim_elements"]:
        print(f"  <{e['tag']}#'{e['id']}'> vis_w={e['vis_w']}  top={e['rect_top']}  href={e['href']!r}")
        print(f"    {e['text']!r}")

    print(f"\n-- DIMENSION ELEMENTS 8.5... ({len(data['dim_elements'])}) --")
    for e in data["dim_elements"]:
        print(f"  <{e['tag']}#'{e['id']}'> vis_w={e['vis_w']}  top={e['rect_top']}")
        print(f"    {e['text']!r}")

    print(f"\n-- CONTENT LINKS ON PAGE ({len(data['all_links'])}) --")
    for lnk in data["all_links"][:20]:
        print(f"  {lnk['text']!r}  ->  {lnk['href']}")

    print("\n" + "=" * 70)
    print(f"Full JSON: {out_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()
