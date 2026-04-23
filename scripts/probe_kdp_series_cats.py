"""Probe KDP series modal (existing vs new) and categories modal DOM.

Opens a KDP draft, answers adult content, then captures:
1. Series popover: what options appear (existing series list vs create new)
2. Categories modal: button state after adult content answered, modal HTML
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
        time.sleep(3)

        print("=" * 60)
        print("KDP SERIES + CATEGORIES PROBE")
        print("=" * 60)

        # ── 1. Answer adult content question first ──
        print("\n── ADULT CONTENT ──")
        adult_no = page.locator("input[name*='adult'][value='false'], input[name*='adult'][value='no'], label:has-text('not contain') input")
        print(f"Adult 'No' radio count: {adult_no.count()}")
        if adult_no.count():
            adult_no.first.check()
            print("Checked 'No' for adult content")
            time.sleep(2)

        # ── 2. Check categories button state AFTER adult content ──
        print("\n── CATEGORIES BUTTON (after adult content answered) ──")
        cat_btn_info = page.evaluate("""() => {
            const btn = document.getElementById('categories-modal-button');
            if (!btn) return {found: false};
            const wrapper = btn.closest('.a-button');
            return {
                found: true,
                disabled: btn.disabled,
                ariaDisabled: btn.getAttribute('aria-disabled'),
                wrapperClasses: wrapper ? wrapper.className : null,
                innerText: btn.textContent?.trim()?.substring(0, 100),
            };
        }""")
        print(f"Categories button: {json.dumps(cat_btn_info, indent=2)}")

        # Check the React categories component status
        react_cats = page.evaluate("""() => {
            const el = document.querySelector('.react-categories');
            if (!el) return {found: false};
            return {
                found: true,
                textContent: el.textContent?.substring(0, 300),
                innerHTML: el.innerHTML?.substring(0, 500),
            };
        }""")
        print(f"\nReact categories: {json.dumps(react_cats, indent=2)}")

        # ── 3. Click categories button and see what happens ──
        print("\n── CLICKING CATEGORIES BUTTON ──")
        cat_btn = page.locator("#categories-modal-button")
        if cat_btn.count():
            try:
                cat_btn.click(timeout=3000)
                time.sleep(3)
                
                # Check for any new modals/popovers
                modals = page.evaluate("""() => {
                    const results = [];
                    // Check a-popover-modal dialogs
                    document.querySelectorAll('.a-popover-modal[role="dialog"]').forEach(m => {
                        results.push({
                            type: 'a-popover-modal',
                            visible: m.offsetWidth > 0 && m.offsetHeight > 0,
                            display: window.getComputedStyle(m).display,
                            text: m.textContent?.substring(0, 500),
                        });
                    });
                    // Check a-popover-content divs
                    document.querySelectorAll('[id^="a-popover-content-"]').forEach(m => {
                        results.push({
                            type: 'a-popover-content',
                            id: m.id,
                            visible: m.offsetWidth > 0 && m.offsetHeight > 0,
                            text: m.textContent?.substring(0, 500),
                            html: m.innerHTML?.substring(0, 800),
                        });
                    });
                    // Also check for any React portal modals
                    document.querySelectorAll('[class*="modal"], [class*="Modal"], [role="dialog"]').forEach(m => {
                        if (!m.classList.contains('a-popover-modal')) {
                            results.push({
                                type: 'other-modal',
                                classes: m.className?.substring(0, 200),
                                visible: m.offsetWidth > 0 && m.offsetHeight > 0,
                                text: m.textContent?.substring(0, 500),
                            });
                        }
                    });
                    return results;
                }""")
                print(f"Modals after clicking categories: {json.dumps(modals, indent=2)}")

                # Look for search inputs in any modal
                search_inputs = page.evaluate("""() => {
                    const inputs = [];
                    document.querySelectorAll('input[type="text"], input[type="search"], input[placeholder]').forEach(inp => {
                        const rect = inp.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            inputs.push({
                                type: inp.type,
                                placeholder: inp.placeholder,
                                id: inp.id,
                                name: inp.name,
                                visible: true,
                                parentClasses: inp.parentElement?.className?.substring(0, 100),
                            });
                        }
                    });
                    return inputs;
                }""")
                print(f"\nVisible inputs after categories click: {json.dumps(search_inputs, indent=2)}")

                # Screenshot the state
                page.screenshot(path="output/probe_cats_after_click.png", full_page=False)
                print("Screenshot saved: output/probe_cats_after_click.png")

                # Dismiss any modals
                page.evaluate("""() => {
                    const lgtbox = document.getElementById('a-popover-lgtbox');
                    if (lgtbox) { lgtbox.style.display = 'none'; lgtbox.style.pointerEvents = 'none'; }
                    document.querySelectorAll('.a-modal-scroller').forEach(el => {
                        el.style.display = 'none'; el.style.pointerEvents = 'none';
                    });
                    document.querySelectorAll('.a-popover-modal').forEach(el => {
                        el.style.display = 'none';
                    });
                }""")
                time.sleep(1)

            except Exception as e:
                print(f"Categories click failed: {e}")

        # ── 4. Series popover ──
        print("\n── SERIES POPOVER ──")
        add_btn = page.locator("#add_series_button button, #add_series_button .a-button-text")
        print(f"'Add to series' button count: {add_btn.count()}")
        if add_btn.count():
            add_btn.first.click()
            time.sleep(2)

            # Capture ALL popover content
            popover_data = page.evaluate("""() => {
                const results = [];
                document.querySelectorAll('[id^="a-popover-content-"]').forEach(el => {
                    const rect = el.getBoundingClientRect();
                    results.push({
                        id: el.id,
                        visible: rect.width > 0 && rect.height > 0,
                        text: el.textContent?.trim()?.substring(0, 1000),
                        html: el.innerHTML?.substring(0, 2000),
                    });
                });
                return results;
            }""")
            print(f"Popovers: {json.dumps(popover_data, indent=2)}")

            # Look for "Select series" / "Existing series" option specifically
            existing_option = page.evaluate("""() => {
                const texts = [];
                document.querySelectorAll('.a-button-text, button, a, span').forEach(el => {
                    const t = el.textContent?.trim();
                    if (t && (t.toLowerCase().includes('existing') || 
                              t.toLowerCase().includes('select') ||
                              t.toLowerCase().includes('choose'))) {
                        texts.push({
                            tag: el.tagName,
                            text: t.substring(0, 100),
                            classes: el.className?.substring(0, 100),
                            parentClasses: el.parentElement?.className?.substring(0, 100),
                        });
                    }
                });
                return texts;
            }""")
            print(f"\nExisting/Select buttons: {json.dumps(existing_option, indent=2)}")

            # Screenshot
            page.screenshot(path="output/probe_series_popover.png", full_page=False)
            print("Screenshot saved: output/probe_series_popover.png")

            # Now click "Select series" / "Existing series" if it exists
            select_btn = page.locator(
                "#a-popover-content-3 .a-button-secondary .a-button-text, "
                ".a-popover-content:visible .a-button-secondary .a-button-text"
            )
            print(f"\nSecondary buttons in popover: count={select_btn.count()}")
            if select_btn.count():
                for i in range(select_btn.count()):
                    txt = select_btn.nth(i).text_content() or ""
                    print(f"  [{i}] text='{txt.strip()}'")

                # Click the one that has "Select" or "Existing" in text
                for i in range(select_btn.count()):
                    txt = (select_btn.nth(i).text_content() or "").strip().lower()
                    if "select" in txt or "existing" in txt:
                        print(f"\nClicking 'Select/Existing' button index {i}")
                        select_btn.nth(i).click()
                        time.sleep(3)

                        # Capture what appears
                        after_select = page.evaluate("""() => {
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
                            // Also check for dropdowns / lists
                            const selects = [];
                            document.querySelectorAll('select:visible, .a-dropdown-container select').forEach(s => {
                                const opts = [];
                                s.querySelectorAll('option').forEach(o => opts.push(o.textContent?.trim()));
                                selects.push({id: s.id, name: s.name, options: opts});
                            });
                            return {popovers: results, selects: selects};
                        }""")
                        print(f"After 'Select series': {json.dumps(after_select, indent=2)}")

                        page.screenshot(path="output/probe_series_select.png", full_page=False)
                        print("Screenshot saved: output/probe_series_select.png")
                        break

        print("\n" + "=" * 60)
        print("PROBE COMPLETE — browser stays open for inspection")
        print("=" * 60)

        # Keep browser open for manual inspection
        try:
            page.wait_for_timeout(120000)
        except Exception:
            pass
        ctx.close()

if __name__ == "__main__":
    main()
