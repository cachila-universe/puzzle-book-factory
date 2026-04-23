"""Focused probe: KDP series button click debug.

Try multiple click strategies and detect ALL DOM changes.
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
        time.sleep(5)

        print("=" * 60)
        print("SERIES BUTTON DEBUG")
        print("=" * 60)

        # First, capture the exact DOM of #add_series_button
        series_dom = page.evaluate("""() => {
            const container = document.getElementById('add_series_button');
            if (!container) return {found: false};
            return {
                found: true,
                outerHTML: container.outerHTML?.substring(0, 1000),
                children: Array.from(container.querySelectorAll('*')).map(el => ({
                    tag: el.tagName,
                    id: el.id,
                    classes: el.className?.substring(0, 200),
                    text: el.textContent?.trim()?.substring(0, 100),
                })),
                rect: container.getBoundingClientRect(),
            };
        }""")
        print(f"#add_series_button DOM: {json.dumps(series_dom, indent=2)}")

        # Check what element we actually matched
        locator = page.locator("#add_series_button button, #add_series_button .a-button-text")
        print(f"\nLocator count: {locator.count()}")
        for i in range(min(locator.count(), 3)):
            el_info = locator.nth(i).evaluate("""el => ({
                tag: el.tagName,
                text: el.textContent?.trim(),
                class: el.className,
                id: el.id,
                rect: el.getBoundingClientRect(),
            })""")
            print(f"  [{i}] {json.dumps(el_info)}")

        # Snapshot before click
        before_snapshot = page.evaluate("""() => {
            return {
                popoverCount: document.querySelectorAll('[id^="a-popover-"]').length,
                visibleModals: Array.from(document.querySelectorAll('.a-popover-modal, [role="dialog"]'))
                    .filter(el => el.offsetWidth > 0 && el.offsetHeight > 0).length,
                bodyChildCount: document.body.children.length,
            };
        }""")
        print(f"\nBefore click snapshot: {json.dumps(before_snapshot)}")

        # Strategy 1: Direct Playwright click on the inner button/text
        print("\n── Strategy 1: Playwright click ──")
        inner_btn = page.locator("#add_series_button .a-button-inner button, #add_series_button button")
        if inner_btn.count():
            inner_btn.first.click()
            time.sleep(3)
        else:
            # Try clicking the container itself
            page.locator("#add_series_button").first.click()
            time.sleep(3)

        after1 = page.evaluate("""() => {
            const result = {
                popoverCount: document.querySelectorAll('[id^="a-popover-"]').length,
                visibleModals: [],
                newElements: [],
            };
            // Check ALL popovers
            document.querySelectorAll('[id^="a-popover-"]').forEach(el => {
                const rect = el.getBoundingClientRect();
                const display = window.getComputedStyle(el).display;
                if (display !== 'none' && rect.width > 0) {
                    result.visibleModals.push({
                        id: el.id,
                        text: el.textContent?.trim()?.substring(0, 300),
                    });
                }
            });
            // Also check for aria-expanded or data attributes that changed
            const btnContainer = document.getElementById('add_series_button');
            if (btnContainer) {
                result.btnState = {
                    ariaExpanded: btnContainer.getAttribute('aria-expanded'),
                    dataState: btnContainer.getAttribute('data-state'),
                    allAttrs: Array.from(btnContainer.attributes).map(a => `${a.name}=${a.value?.substring(0, 50)}`),
                };
            }
            return result;
        }""")
        print(f"After Playwright click: {json.dumps(after1, indent=2)}")
        page.screenshot(path="output/probe_series_click1.png", full_page=False)

        # Strategy 2: JS click
        print("\n── Strategy 2: JS click on a-declarative ──")
        # First dismiss anything
        page.evaluate("""() => {
            const lgtbox = document.getElementById('a-popover-lgtbox');
            if (lgtbox) { lgtbox.style.display = 'none'; lgtbox.style.pointerEvents = 'none'; }
            document.querySelectorAll('.a-modal-scroller').forEach(el => {
                el.style.display = 'none'; el.style.pointerEvents = 'none';
            });
        }""")
        time.sleep(1)

        page.evaluate("""() => {
            const container = document.getElementById('add_series_button');
            if (container) {
                // Find the a-declarative span and click it
                const declarative = container.querySelector('.a-declarative');
                if (declarative) {
                    declarative.click();
                    return 'clicked a-declarative';
                }
                // Or click the button directly
                const btn = container.querySelector('button');
                if (btn) {
                    btn.click();
                    return 'clicked button';
                }
                container.click();
                return 'clicked container';
            }
            return 'not found';
        }""")
        time.sleep(3)

        after2 = page.evaluate("""() => {
            const result = { visiblePopovers: [], allPopoverIds: [] };
            document.querySelectorAll('[id^="a-popover-"]').forEach(el => {
                result.allPopoverIds.push(el.id);
                const rect = el.getBoundingClientRect();
                const display = window.getComputedStyle(el).display;
                if (display !== 'none' && rect.width > 0) {
                    result.visiblePopovers.push({
                        id: el.id,
                        text: el.textContent?.trim()?.substring(0, 400),
                        html: el.innerHTML?.substring(0, 500),
                    });
                }
            });
            return result;
        }""")
        print(f"After JS click: {json.dumps(after2, indent=2)}")
        page.screenshot(path="output/probe_series_click2.png", full_page=False)

        # Strategy 3: a-popover trigger  
        print("\n── Strategy 3: Check if it's an a-popover-trigger ──")
        trigger_info = page.evaluate("""() => {
            const container = document.getElementById('add_series_button');
            if (!container) return null;
            const trigger = container.querySelector('.a-popover-trigger, [data-action*="popover"], [data-action*="series"]');
            if (trigger) {
                return {
                    tag: trigger.tagName,
                    text: trigger.textContent?.trim()?.substring(0, 100),
                    dataAction: trigger.getAttribute('data-action'),
                    allAttrs: Array.from(trigger.attributes).map(a => `${a.name}=${a.value?.substring(0, 100)}`),
                };
            }
            // Check all declarative elements in the container
            const declaratives = [];
            container.querySelectorAll('.a-declarative, [data-action]').forEach(el => {
                declaratives.push({
                    tag: el.tagName,
                    dataAction: el.getAttribute('data-action'),
                    classes: el.className?.substring(0, 100),
                    text: el.textContent?.trim()?.substring(0, 50),
                });
            });
            return {trigger: null, declaratives: declaratives};
        }""")
        print(f"Trigger info: {json.dumps(trigger_info, indent=2)}")

        # Strategy 4: scroll into view and use Playwright .click with force
        print("\n── Strategy 4: Scroll + force click ──")
        page.evaluate("""() => {
            const lgtbox = document.getElementById('a-popover-lgtbox');
            if (lgtbox) { lgtbox.remove(); }
            document.querySelectorAll('.a-modal-scroller, .a-popover-modal, .a-popover-bg').forEach(el => el.remove());
        }""")
        time.sleep(1)
        
        add_btn2 = page.locator("#add_series_button")
        if add_btn2.count():
            add_btn2.first.scroll_into_view_if_needed()
            time.sleep(1)
            add_btn2.first.click(force=True)
            time.sleep(4)

            after4 = page.evaluate("""() => {
                const result = { visiblePopovers: [] };
                document.querySelectorAll('[id^="a-popover-"], .a-popover-modal, [role="dialog"]').forEach(el => {
                    const rect = el.getBoundingClientRect();
                    const display = window.getComputedStyle(el).display;
                    const visibility = window.getComputedStyle(el).visibility;
                    if (display !== 'none' && visibility !== 'hidden' && rect.width > 0) {
                        result.visiblePopovers.push({
                            id: el.id,
                            classes: el.className?.substring(0, 100),
                            text: el.textContent?.trim()?.substring(0, 400),
                        });
                    }
                });
                // Check if URL changed (draft saved)
                result.url = window.location.href;
                return result;
            }""")
            print(f"After scroll + force click: {json.dumps(after4, indent=2)}")
            page.screenshot(path="output/probe_series_click4.png", full_page=False)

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
