"""Probe KDP series flow (FIRST, before categories) and categories dropdowns.

Separate flows to avoid popover conflicts.
"""
import time, json
from pathlib import Path
from playwright.sync_api import sync_playwright

PROFILE = str(Path(__file__).resolve().parent.parent / "data" / "browser_profiles" / "amazon_kdp")
URL = "https://kdp.amazon.com/en_US/title-setup/paperback/new/details"

def main():
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE,
            headless=False,
            args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
            ignore_default_args=["--enable-automation"],
            no_viewport=True,
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL, timeout=60000)
        page.wait_for_load_state("domcontentloaded")
        time.sleep(4)

        print("=" * 60)
        print("PROBE: SERIES FIRST, THEN CATEGORIES")
        print("=" * 60)

        # ── 1. SERIES — do this BEFORE anything else ──
        print("\n══ SERIES FLOW ══")
        add_btn = page.locator("#add_series_button button, #add_series_button .a-button-text")
        print(f"'Add to series' button count: {add_btn.count()}")

        if add_btn.count():
            add_btn.first.click()
            time.sleep(3)

            # Capture ALL visible popovers
            popovers = page.evaluate("""() => {
                const results = [];
                document.querySelectorAll('[id^="a-popover-content-"]').forEach(el => {
                    const rect = el.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        results.push({
                            id: el.id,
                            text: el.textContent?.trim()?.substring(0, 800),
                        });
                    }
                });
                return results;
            }""")
            print(f"Visible popovers: {json.dumps(popovers, indent=2)}")

            # Capture ALL buttons/links inside visible popovers
            buttons_in_popover = page.evaluate("""() => {
                const results = [];
                document.querySelectorAll('[id^="a-popover-content-"]').forEach(pop => {
                    const rect = pop.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        pop.querySelectorAll('.a-button, button, a').forEach(btn => {
                            results.push({
                                popoverId: pop.id,
                                tag: btn.tagName,
                                text: btn.textContent?.trim()?.substring(0, 100),
                                classes: btn.className?.substring(0, 200),
                                id: btn.id || null,
                            });
                        });
                    }
                });
                return results;
            }""")
            print(f"\nButtons in visible popovers: {json.dumps(buttons_in_popover, indent=2)}")

            page.screenshot(path="output/probe_series_step1.png", full_page=False)
            print("Screenshot: output/probe_series_step1.png")

            # ── Try clicking "Select series" / "Existing series" if it exists ──
            # Look for any button with "existing" or "select" in a visible popover
            for btn_info in buttons_in_popover:
                txt = btn_info.get("text", "").lower()
                if "existing" in txt or "select" in txt:
                    print(f"\nFound existing/select button: {btn_info['text']}")
                    # Click it
                    selector = f"#{btn_info['popoverId']} .a-button-text"
                    btns = page.locator(selector)
                    for i in range(btns.count()):
                        btn_text = (btns.nth(i).text_content() or "").strip().lower()
                        if "existing" in btn_text or "select" in btn_text:
                            btns.nth(i).click()
                            time.sleep(3)
                            break
                    break

            # After clicking "Existing/Select", what shows?
            after_data = page.evaluate("""() => {
                const results = [];
                document.querySelectorAll('[id^="a-popover-content-"]').forEach(el => {
                    const rect = el.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        results.push({
                            id: el.id,
                            text: el.textContent?.trim()?.substring(0, 1000),
                            html: el.innerHTML?.substring(0, 1500),
                        });
                    }
                });
                // Also check for series dropdown / list
                const dropdowns = [];
                document.querySelectorAll('select').forEach(s => {
                    const rect = s.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        const opts = [];
                        s.querySelectorAll('option').forEach(o => {
                            opts.push({value: o.value, text: o.textContent?.trim()});
                        });
                        dropdowns.push({id: s.id, name: s.name, optionCount: opts.length, options: opts.slice(0, 20)});
                    }
                });
                // Also look for any visible list of series names
                const listItems = [];
                document.querySelectorAll('.a-popover-modal li, [id^="a-popover-content-"] li').forEach(li => {
                    const rect = li.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        listItems.push(li.textContent?.trim()?.substring(0, 100));
                    }
                });
                return {popovers: results, dropdowns: dropdowns, listItems: listItems};
            }""")
            print(f"\nAfter existing/select click: {json.dumps(after_data, indent=2)}")

            page.screenshot(path="output/probe_series_step2.png", full_page=False)
            print("Screenshot: output/probe_series_step2.png")

            # ── Now also try "Create series" path ──
            # Dismiss everything first
            page.evaluate("""() => {
                const lgtbox = document.getElementById('a-popover-lgtbox');
                if (lgtbox) { lgtbox.style.display = 'none'; lgtbox.style.pointerEvents = 'none'; }
                document.querySelectorAll('.a-modal-scroller').forEach(el => {
                    el.style.display = 'none'; el.style.pointerEvents = 'none';
                });
                document.querySelectorAll('.a-popover-modal').forEach(el => { el.style.display = 'none'; });
                document.querySelectorAll('.a-popover-bg').forEach(el => { el.style.display = 'none'; });
            }""")
            time.sleep(1)

            # Click Add to series again
            print("\n── Reopening series popover for 'Create series' flow ──")
            add_btn.first.click()
            time.sleep(3)

            # Click "Create series" via primary button
            create_btns = page.evaluate("""() => {
                const results = [];
                document.querySelectorAll('[id^="a-popover-content-"]').forEach(pop => {
                    const rect = pop.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        pop.querySelectorAll('.a-button-primary .a-button-text').forEach(btn => {
                            results.push({
                                popoverId: pop.id,
                                text: btn.textContent?.trim(),
                            });
                        });
                    }
                });
                return results;
            }""")
            print(f"Primary buttons in popover: {json.dumps(create_btns, indent=2)}")

            for cb in create_btns:
                if "create" in cb.get("text", "").lower():
                    selector = f"#{cb['popoverId']} .a-button-primary .a-button-text"
                    page.locator(selector).first.click()
                    time.sleep(4)
                    break

            # What appears after "Create series"?
            create_result = page.evaluate("""() => {
                const results = [];
                document.querySelectorAll('[id^="a-popover-content-"]').forEach(el => {
                    const rect = el.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        results.push({
                            id: el.id,
                            text: el.textContent?.trim()?.substring(0, 1000),
                            html: el.innerHTML?.substring(0, 2000),
                        });
                    }
                });
                // Input fields visible
                const inputs = [];
                document.querySelectorAll('[id^="a-popover-content-"] input, .a-popover-modal input').forEach(inp => {
                    const rect = inp.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        inputs.push({
                            type: inp.type,
                            id: inp.id,
                            name: inp.name,
                            placeholder: inp.placeholder,
                            value: inp.value,
                        });
                    }
                });
                return {popovers: results, inputs: inputs};
            }""")
            print(f"\nAfter 'Create series': {json.dumps(create_result, indent=2)}")

            page.screenshot(path="output/probe_series_create.png", full_page=False)
            print("Screenshot: output/probe_series_create.png")

            # Dismiss again
            page.evaluate("""() => {
                const lgtbox = document.getElementById('a-popover-lgtbox');
                if (lgtbox) { lgtbox.style.display = 'none'; lgtbox.style.pointerEvents = 'none'; }
                document.querySelectorAll('.a-modal-scroller').forEach(el => {
                    el.style.display = 'none'; el.style.pointerEvents = 'none';
                });
                document.querySelectorAll('.a-popover-modal').forEach(el => { el.style.display = 'none'; });
                document.querySelectorAll('.a-popover-bg').forEach(el => { el.style.display = 'none'; });
            }""")
            time.sleep(1)

        # ── 2. CATEGORIES — answer adult content, then capture dropdown structure ──
        print("\n\n══ CATEGORIES FLOW ══")

        # Answer adult content
        adult_no = page.locator("input[name*='adult'][value='false'], input[name*='adult'][value='no'], label:has-text('not contain') input")
        if adult_no.count():
            adult_no.first.check()
            time.sleep(2)

        cat_btn = page.locator("#categories-modal-button")
        if cat_btn.count():
            cat_btn.click(timeout=5000)
            time.sleep(3)

            # Full modal structure
            modal_dom = page.evaluate("""() => {
                const modal = document.querySelector('.a-popover-modal[role="dialog"]:not([style*="display: none"])');
                if (!modal) return {found: false};

                // Find all select/dropdown elements
                const selects = [];
                modal.querySelectorAll('select').forEach(s => {
                    const opts = [];
                    s.querySelectorAll('option').forEach(o => {
                        opts.push({value: o.value, text: o.textContent?.trim()?.substring(0, 80)});
                    });
                    selects.push({
                        id: s.id,
                        name: s.name,
                        label: s.getAttribute('aria-label') || '',
                        optionCount: opts.length,
                        options: opts.slice(0, 30),
                    });
                });

                // Find Amazon-style dropdowns (span.a-dropdown-container)
                const aDropdowns = [];
                modal.querySelectorAll('.a-dropdown-container').forEach(dd => {
                    // The actual native select is inside
                    const nativeSelect = dd.querySelector('select.a-native-dropdown');
                    if (nativeSelect) {
                        const opts = [];
                        nativeSelect.querySelectorAll('option').forEach(o => {
                            opts.push({value: o.value, text: o.textContent?.trim()?.substring(0, 80)});
                        });
                        aDropdowns.push({
                            id: nativeSelect.id,
                            name: nativeSelect.name,
                            prompt: dd.querySelector('.a-dropdown-prompt')?.textContent?.trim(),
                            optionCount: opts.length,
                            options: opts.slice(0, 30),
                        });
                    }
                });

                // Find any "Add category" / "Choose" buttons
                const buttons = [];
                modal.querySelectorAll('.a-button, button').forEach(btn => {
                    const t = btn.textContent?.trim();
                    if (t) buttons.push({text: t.substring(0, 100), classes: btn.className?.substring(0, 100), id: btn.id || null});
                });

                // expander headers (click to add more entries)
                const expanders = [];
                modal.querySelectorAll('.a-expander-header').forEach(eh => {
                    expanders.push({text: eh.textContent?.trim()?.substring(0, 100)});
                });

                return {
                    found: true,
                    selectCount: selects.length,
                    selects: selects,
                    aDropdownCount: aDropdowns.length,
                    aDropdowns: aDropdowns,
                    buttons: buttons,
                    expanders: expanders,
                    textSnippet: modal.textContent?.substring(0, 300),
                };
            }""")
            print(f"Categories modal DOM: {json.dumps(modal_dom, indent=2)}")

            page.screenshot(path="output/probe_cats_dropdown.png", full_page=False)
            print("Screenshot: output/probe_cats_dropdown.png")

        print("\n" + "=" * 60)
        print("PROBE COMPLETE")
        print("=" * 60)

        try:
            page.wait_for_timeout(30000)
        except Exception:
            pass
        ctx.close()

if __name__ == "__main__":
    main()
