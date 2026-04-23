"""Probe KDP series modal — better selectors, explicit popover targeting."""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from playwright.sync_api import sync_playwright

PROFILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "browser_profiles", "amazon_kdp")

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        PROFILE, headless=False, channel="chromium",
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    page.goto("https://kdp.amazon.com/en_US/title-setup/paperback/new/details",
              timeout=60000)
    page.wait_for_load_state("domcontentloaded", timeout=30000)
    time.sleep(5)

    # Fill bare minimum
    page.fill("#data-print-book-title", "Series Probe 3")
    page.fill("#data-print-book-primary-author-last-name", "ProbeAuthor3")
    time.sleep(1)

    # ── 1. Click "Add to series" ──────────────────────────────────────
    print("=== CLICKING 'Add to series' ===")
    page.locator("button:has-text('Add to series')").first.click()
    time.sleep(4)  # give modal time to render

    # Dump ALL popovers
    popovers = page.evaluate("""() => {
        const all = document.querySelectorAll('[id^="a-popover-"]');
        return Array.from(all).map(el => ({
            id: el.id,
            tag: el.tagName,
            display: window.getComputedStyle(el).display,
            visible: el.offsetWidth > 0,
            text: el.textContent?.trim()?.substring(0, 200),
            className: el.className?.substring?.(0, 80) || '',
        }));
    }""")
    print(f"All a-popover elements: {len(popovers)}")
    for pop in popovers:
        print(json.dumps(pop, indent=2))

    # ── 2. Find and click "Create series" ─────────────────────────────
    print("\n=== FINDING 'Create series' BUTTON ===")
    # Look for it in any visible popover
    create_info = page.evaluate("""() => {
        // Search all visible popovers for "Create series"
        const popovers = document.querySelectorAll('.a-popover');
        for (const pop of popovers) {
            if (pop.offsetWidth === 0) continue;
            const btns = pop.querySelectorAll('button, a, span.a-button, [role="button"]');
            for (const btn of btns) {
                if (btn.textContent?.trim()?.includes('Create series')) {
                    return {
                        found: true,
                        tag: btn.tagName,
                        id: btn.id,
                        text: btn.textContent?.trim()?.substring(0, 60),
                        className: btn.className?.substring?.(0, 80) || '',
                        visible: btn.offsetParent !== null,
                        parentId: btn.parentElement?.id,
                    };
                }
            }
        }
        // Also search globally
        const allBtns = document.querySelectorAll('button, [role="button"]');
        for (const btn of allBtns) {
            if (btn.textContent?.trim()?.includes('Create series') && btn.offsetParent !== null) {
                return {
                    found: true,
                    tag: btn.tagName,
                    id: btn.id,
                    text: btn.textContent?.trim()?.substring(0, 60),
                    className: btn.className?.substring?.(0, 80) || '',
                    visible: true,
                    parentId: btn.parentElement?.id,
                    scope: 'global',
                };
            }
        }
        return { found: false };
    }""")
    print(json.dumps(create_info, indent=2))

    if create_info.get("found"):
        # Click "Create series"
        print("\nClicking 'Create series'...")
        try:
            page.locator("button:has-text('Create series')").first.click()
        except Exception:
            # JS fallback 
            page.evaluate("""() => {
                const btns = document.querySelectorAll('button');
                for (const b of btns) {
                    if (b.textContent?.trim() === 'Create series' && b.offsetParent !== null) {
                        b.click();
                        return;
                    }
                }
            }""")
        time.sleep(6)

        # Check what happened
        print(f"URL after Create series: {page.url}")

        # Check for series name input
        series_state = page.evaluate("""() => {
            const result = {};
            // Check for navigation to series setup
            result.url = window.location.href;

            // Check for new modals
            const modals = document.querySelectorAll('.a-popover');
            result.visibleModals = Array.from(modals)
                .filter(m => m.offsetWidth > 0)
                .map(m => ({
                    id: m.id,
                    text: m.textContent?.trim()?.substring(0, 300),
                }));

            // Check for series name input anywhere on page
            const allInputs = document.querySelectorAll('input[type="text"]');
            result.visibleTextInputs = Array.from(allInputs)
                .filter(i => i.offsetParent !== null)
                .map(i => ({
                    id: i.id, name: i.name, placeholder: i.placeholder,
                    value: i.value, label: i.labels?.[0]?.textContent?.trim()?.substring(0, 40),
                }));

            // Check hidden series inputs
            result.seriesTitle = document.getElementById('data-print-book-series-title')?.value;
            result.seriesNum = document.getElementById('data-print-book-series-number')?.value;

            // Check series section visibility
            const seriesInfo = document.getElementById('series_info');
            result.seriesInfoVisible = seriesInfo?.offsetParent !== null;

            return result;
        }""")
        print(json.dumps(series_state, indent=2))

        # If we navigated to a series setup page, check the form
        if "series-setup" in page.url or "series" in page.url.lower():
            print("\n=== SERIES SETUP PAGE ===")
            series_page = page.evaluate("""() => {
                const inputs = document.querySelectorAll('input, textarea, select');
                return Array.from(inputs).filter(i => i.offsetParent !== null).map(i => ({
                    tag: i.tagName, type: i.type, id: i.id,
                    name: i.name, placeholder: i.placeholder || '',
                    value: i.value,
                }));
            }""")
            print(json.dumps(series_page, indent=2))
    else:
        print("Create series button still not found — trying Playwright click on visible text")
        try:
            page.locator("text='Create series'").first.click(timeout=5000)
            time.sleep(5)
            print(f"URL after text click: {page.url}")
        except Exception as e:
            print(f"Text click failed: {e}")

    # ── 3. Now dismiss everything and try categories ──────────────────
    print("\n=== DISMISS MODALS ===")
    page.evaluate("""() => {
        const lgtbox = document.getElementById('a-popover-lgtbox');
        if (lgtbox) lgtbox.style.display = 'none';
        document.querySelectorAll('.a-modal-scroller').forEach(el => el.style.display = 'none');
        document.querySelectorAll('.a-popover-modal').forEach(el => el.style.display = 'none');
        document.querySelectorAll('.a-popover-bg').forEach(el => el.style.display = 'none');
        document.querySelectorAll('.a-popover').forEach(el => {
            if (el.offsetWidth > 0) el.style.display = 'none';
        });
    }""")
    time.sleep(1)

    # Force-enable categories button
    page.evaluate("""() => {
        const btn = document.getElementById('categories-modal-button');
        if (btn) {
            btn.disabled = false;
            const w = btn.closest('.a-button');
            if (w) {
                w.classList.remove('a-button-disabled');
                w.classList.add('a-button-base');
                w.setAttribute('aria-disabled', 'false');
            }
        }
    }""")
    time.sleep(1)

    print("=== CLICKING CATEGORIES ===")
    try:
        page.locator("#categories-modal-button").click(timeout=8000)
        time.sleep(5)

        # Check what opened
        cat_modals = page.evaluate("""() => {
            const modals = document.querySelectorAll('.a-popover, [role="dialog"]');
            return Array.from(modals).filter(m => m.offsetWidth > 0).map(m => ({
                id: m.id,
                text: m.textContent?.trim()?.substring(0, 500),
                width: m.offsetWidth,
                innerHTML: m.innerHTML?.substring(0, 1000),
            }));
        }""")
        print(f"Category modals: {len(cat_modals)}")
        for m in cat_modals[:3]:
            print(f"  id={m['id']} width={m['width']}")
            print(f"  text: {m['text'][:200]}")
    except Exception as e:
        print(f"Categories click failed: {e}")

        # Try JS click
        print("Trying JS click...")
        page.evaluate("""() => {
            const btn = document.getElementById('categories-modal-button');
            if (btn) btn.click();
        }""")
        time.sleep(5)
        cat_modals2 = page.evaluate("""() => {
            const modals = document.querySelectorAll('.a-popover, [role="dialog"]');
            return Array.from(modals).filter(m => m.offsetWidth > 0).map(m => ({
                id: m.id, text: m.textContent?.trim()?.substring(0, 300),
            }));
        }""")
        print(f"After JS click: {len(cat_modals2)} modals")
        for m in cat_modals2:
            print(f"  id={m['id']} text={m['text'][:100]}")

    print("\nDONE")
    ctx.close()
