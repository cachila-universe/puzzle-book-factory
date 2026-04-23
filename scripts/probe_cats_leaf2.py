"""Probe: walk all the way to leaf, find the checkmark mechanism, also dump full option tree."""
import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

PROFILE = Path("data/browser_profiles/amazon_kdp")

def select_option(page, select_index, label):
    """Select an option in the N-th visible modal select using nativeInputValueSetter."""
    return page.evaluate("""([idx, label]) => {
        const modal = document.querySelector('.a-popover-modal[role="dialog"]');
        if (!modal) return {error: 'no modal'};
        const selects = Array.from(modal.querySelectorAll('select')).filter(
            s => s.getBoundingClientRect().width > 0);
        if (idx >= selects.length) return {error: 'no select at index ' + idx, count: selects.length};
        const s = selects[idx];
        for (const o of s.options) {
            if (o.text.trim() === label) {
                const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
                setter.call(s, o.value);
                s.dispatchEvent(new Event('input', {bubbles: true}));
                s.dispatchEvent(new Event('change', {bubbles: true}));
                return {ok: true, name: s.name, value: o.value};
            }
        }
        return {error: 'not found', available: Array.from(s.options).map(o => o.text.trim())};
    }""", [select_index, label])

def dump_modal_state(page, label=""):
    """Dump all visible selects, checkboxes, buttons, and links in the modal."""
    info = page.evaluate("""() => {
        const modal = document.querySelector('.a-popover-modal[role="dialog"]');
        if (!modal) return null;
        const r = {};

        // Visible selects
        r.selects = Array.from(modal.querySelectorAll('select'))
            .filter(s => s.getBoundingClientRect().width > 0)
            .map(s => ({
                name: s.name,
                selected: s.options[s.selectedIndex]?.text?.trim() || '',
                opts: Array.from(s.options).map(o => o.text.trim())
            }));

        // ALL checkboxes (visible or not — some may be hidden behind custom UI)
        r.checkboxes = Array.from(modal.querySelectorAll('input[type="checkbox"]'))
            .map(c => ({
                name: c.name, id: c.id, checked: c.checked,
                vis: c.offsetWidth > 0 || c.offsetHeight > 0,
                label: c.labels?.[0]?.textContent?.trim()?.substring(0, 80) || '',
                nearText: c.closest('div,label,span')?.textContent?.trim()?.substring(0, 80) || ''
            }));

        // Visible buttons
        r.buttons = Array.from(modal.querySelectorAll('button'))
            .filter(b => b.offsetWidth > 0)
            .map(b => ({text: b.textContent.trim().substring(0, 60), id: b.id, disabled: b.disabled}));

        // Spans that act as buttons (Amazon uses span.a-button)
        r.spanButtons = Array.from(modal.querySelectorAll('.a-button:not(button)'))
            .filter(b => b.offsetWidth > 0)
            .map(b => ({text: b.textContent.trim().substring(0, 60), id: b.id, 
                classes: b.className?.substring(0, 80) || ''}));

        // Links
        r.links = Array.from(modal.querySelectorAll('a'))
            .filter(a => a.offsetWidth > 0)
            .map(a => ({text: a.textContent.trim().substring(0, 60), href: (a.href || '').substring(0, 80)}));

        // Look for anything with "add" or "select" or "choose" text
        r.actionElements = [];
        modal.querySelectorAll('*').forEach(el => {
            const t = el.textContent?.trim().toLowerCase() || '';
            if (el.offsetWidth > 0 && el.children.length === 0 && 
                (t.includes('add category') || t.includes('select this') || t.includes('choose this') ||
                 t === 'add' || t === 'select' || t === 'choose')) {
                r.actionElements.push({tag: el.tagName, text: el.textContent.trim(), 
                    id: el.id, classes: el.className?.substring(0, 60) || ''});
            }
        });

        // Modal inner HTML sections: look for .a-row elements that might be category rows
        r.categoryRows = [];
        for (const row of modal.querySelectorAll('.a-row, [class*="category-row"], [class*="bisac"]')) {
            if (row.offsetWidth > 0 && row.textContent.trim().length > 0 && row.textContent.trim().length < 200) {
                const hasCheck = !!row.querySelector('input[type="checkbox"], .a-checkbox');
                const hasLink  = !!row.querySelector('a');
                if (hasCheck || hasLink) {
                    r.categoryRows.push({text: row.textContent.trim().substring(0, 100), hasCheck, hasLink});
                }
            }
        }

        return r;
    }""")
    if info:
        print(f"\n{'='*60}")
        print(f"=== MODAL STATE: {label}")
        print(f"{'='*60}")
        print(f"Selects ({len(info['selects'])}):")
        for s in info['selects']:
            print(f"  {s['name']}: selected='{s['selected']}' opts={s['opts']}")
        print(f"Checkboxes ({len(info['checkboxes'])}):")
        for c in info['checkboxes']:
            print(f"  name={c['name']!r} id={c['id']!r} checked={c['checked']} vis={c['vis']} label={c['label']!r} near={c['nearText'][:60]!r}")
        print(f"Buttons ({len(info['buttons'])}):")
        for b in info['buttons']:
            print(f"  text={b['text']!r} id={b['id']!r} disabled={b['disabled']}")
        print(f"Span buttons ({len(info['spanButtons'])}):")
        for b in info['spanButtons']:
            print(f"  text={b['text']!r} id={b['id']!r}")
        print(f"Action elements: {info['actionElements']}")
        print(f"Category rows: {info['categoryRows']}")
    return info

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

        # Prerequisite fields
        page.fill("#data-print-book-title", "Cat Probe Leaf2")
        time.sleep(1)
        page.evaluate("() => document.getElementById('non-public-domain')?.click()")
        time.sleep(1)
        page.evaluate("""() => {
            for (const r of document.querySelectorAll('input[type="radio"]'))
                if (r.name && r.name.includes('adult') && r.value === 'false') { r.click(); return; }
        }""")
        time.sleep(3)

        # Open categories modal
        print("=== Opening categories modal...")
        page.click("#categories-modal-button", timeout=5000)
        time.sleep(4)

        dump_modal_state(page, "INITIAL (before any selection)")

        # L0: Humor & Entertainment
        print("\n>>> Selecting L0: Humor & Entertainment")
        r = select_option(page, 0, "Humor & Entertainment")
        print(f"    result: {r}")
        time.sleep(3)
        dump_modal_state(page, "After L0")

        # L1: Puzzles & Games
        print("\n>>> Selecting L1: Puzzles & Games")
        r = select_option(page, 1, "Puzzles & Games")
        print(f"    result: {r}")
        time.sleep(3)
        dump_modal_state(page, "After L1 (Puzzles & Games)")

        # L2: Try Crosswords (it exists!) to see if L3 appears
        print("\n>>> Selecting L2: Crosswords (to see if L3 appears)")
        r = select_option(page, 2, "Crosswords")
        print(f"    result: {r}")
        time.sleep(3)
        state_after_l2 = dump_modal_state(page, "After L2 (Crosswords)")

        # Check if there are MORE selects now at L3
        if state_after_l2 and len(state_after_l2['selects']) > 3:
            print("\n>>> L3 appeared! Checking options...")
            l3_opts = state_after_l2['selects'][3]['opts']
            print(f"    L3 options: {l3_opts}")

        # Now dump the modal's full HTML to see everything
        print("\n" + "="*60)
        print("=== FULL MODAL HTML DUMP ===")
        print("="*60)
        html = page.evaluate("""() => {
            const modal = document.querySelector('.a-popover-modal[role="dialog"]');
            return modal ? modal.innerHTML : 'NO MODAL';
        }""")
        # Print first 4000 chars
        print(html[:4000])
        if len(html) > 4000:
            print(f"\n... [{len(html) - 4000} more chars] ...")
            # Also print last 2000 chars
            print(html[-2000:])

        print("\n=== DONE — press Enter to close ===")
        input()
        ctx.close()

if __name__ == "__main__":
    probe()
