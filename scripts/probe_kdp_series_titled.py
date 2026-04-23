"""Probe KDP series: fill title first, then click series button.

The series handler may require title to be present before it opens.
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
        print("SERIES WITH TITLE FILLED")
        print("=" * 60)

        # Fill title first (the series handler may need this)
        title_el = page.locator("#data-print-book-title")
        if title_el.count():
            title_el.fill("Test Puzzle Book Vol. 1")
            time.sleep(1)

        # Count popovers before
        before = page.evaluate("""() => {
            return document.querySelectorAll('[id^="a-popover"]').length;
        }""")
        print(f"Popover elements before: {before}")

        # Click "Add to series"
        print("\n── Clicking 'Add to series' ──")
        # Use the exact button ID from the DOM probe
        btn = page.locator("button#a-autoid-2-announce, #add_series_button button")
        print(f"Button count: {btn.count()}")
        if btn.count():
            btn.first.scroll_into_view_if_needed()
            time.sleep(1)
            btn.first.click()
            time.sleep(4)

        # Count after
        after_count = page.evaluate("""() => {
            return document.querySelectorAll('[id^="a-popover"]').length;
        }""")
        print(f"Popover elements after: {after_count}")

        # Check ALL popover-like elements for visibility
        all_popovers = page.evaluate("""() => {
            const results = [];
            document.querySelectorAll('[id^="a-popover"]').forEach(el => {
                const rect = el.getBoundingClientRect();
                const cs = window.getComputedStyle(el);
                results.push({
                    id: el.id,
                    display: cs.display,
                    visibility: cs.visibility,
                    opacity: cs.opacity,
                    width: rect.width,
                    height: rect.height,
                    top: rect.top,
                    text: (rect.width > 0 || cs.display !== 'none') ? el.textContent?.trim()?.substring(0, 200) : '(hidden)',
                });
            });
            return results;
        }""")
        print(f"\nAll popover elements:")
        for pop in all_popovers:
            print(f"  {pop['id']}: display={pop['display']}, vis={pop['visibility']}, "
                  f"opacity={pop['opacity']}, size={pop['width']}x{pop['height']}, "
                  f"text={pop['text'][:80] if pop['text'] != '(hidden)' else '(hidden)'}")

        # Check if there's a loading indicator or pending AJAX
        pending = page.evaluate("""() => {
            return {
                // Check for any loading spinners
                spinners: document.querySelectorAll('.a-spinner, .a-loading, [class*="loading"], [class*="spinner"]').length,
                // Check for pending XHR
                readyState: document.readyState,
            };
        }""")
        print(f"\nPending state: {json.dumps(pending)}")

        page.screenshot(path="output/probe_series_titled.png", full_page=False)

        # Wait longer and check again
        print("\n── Waiting 5 more seconds... ──")
        time.sleep(5)

        visible_after_wait = page.evaluate("""() => {
            const results = [];
            document.querySelectorAll('[id^="a-popover"]').forEach(el => {
                const rect = el.getBoundingClientRect();
                const cs = window.getComputedStyle(el);
                if (cs.display !== 'none' && rect.width > 0 && rect.height > 0) {
                    results.push({
                        id: el.id,
                        text: el.textContent?.trim()?.substring(0, 300),
                    });
                }
            });
            return results;
        }""")
        print(f"Visible popovers after longer wait: {json.dumps(visible_after_wait, indent=2)}")

        # Try triggering the action via Amazon's declarative system
        print("\n── Strategy: Trigger via a-action system ──")
        triggered = page.evaluate("""() => {
            // Amazon uses P.when('A') to register actions
            // The a-declarative system fires when click propagates
            // Try dispatching a proper mouse event
            const container = document.querySelector('[data-action="add-title-to-series"]');
            if (!container) return 'no container found';
            
            // Try dispatching 'click' event
            const evt = new MouseEvent('click', {bubbles: true, cancelable: true, view: window});
            container.dispatchEvent(evt);
            return 'dispatched click on declarative';
        }""")
        print(f"Trigger result: {triggered}")
        time.sleep(4)

        visible_after_trigger = page.evaluate("""() => {
            const results = [];
            document.querySelectorAll('[id^="a-popover"]').forEach(el => {
                const rect = el.getBoundingClientRect();
                const cs = window.getComputedStyle(el);
                if (cs.display !== 'none' && rect.width > 0 && rect.height > 0) {
                    results.push({
                        id: el.id,
                        width: rect.width,
                        height: rect.height,
                        text: el.textContent?.trim()?.substring(0, 300),
                    });
                }
            });
            return results;
        }""")
        print(f"Visible popovers after dispatch: {json.dumps(visible_after_trigger, indent=2)}")
        page.screenshot(path="output/probe_series_dispatch.png", full_page=False)

        # Check if the issue is that the popover opens but immediately closes
        print("\n── Strategy: Listen for popover open ──")
        page.evaluate("""() => {
            window.__popoverLog = [];
            const observer = new MutationObserver(mutations => {
                mutations.forEach(m => {
                    m.addedNodes.forEach(n => {
                        if (n.id && n.id.includes('popover')) {
                            window.__popoverLog.push({type: 'added', id: n.id, time: Date.now()});
                        }
                    });
                    if (m.type === 'attributes' && m.target.id?.includes('popover')) {
                        window.__popoverLog.push({
                            type: 'attr-change',
                            id: m.target.id,
                            attr: m.attributeName,
                            value: m.target.getAttribute(m.attributeName)?.substring(0, 100),
                            time: Date.now(),
                        });
                    }
                });
            });
            observer.observe(document.body, {childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class']});
        }""")
        time.sleep(1)

        # Click again
        btn = page.locator("#add_series_button button")
        if btn.count():
            btn.first.click()
            time.sleep(3)

        popover_log = page.evaluate("window.__popoverLog || []")
        print(f"Popover mutation log: {json.dumps(popover_log, indent=2)}")

        print("\n" + "=" * 60)
        print("PROBE COMPLETE")
        print("=" * 60)

        try:
            page.wait_for_timeout(60000)
        except Exception:
            pass
        ctx.close()

if __name__ == "__main__":
    main()
