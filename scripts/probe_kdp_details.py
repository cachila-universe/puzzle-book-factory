"""Probe KDP Book Details page to understand series, category, and description DOM."""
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

    print(f"URL: {page.url}")

    # ── 1. SERIES SECTION ─────────────────────────────────────────────
    print("\n=== SERIES ===")
    series_info = page.evaluate("""() => {
        const result = {};
        // Check for series title/number inputs
        const seriesTitle = document.getElementById('data-print-book-series-title');
        const seriesNum = document.getElementById('data-print-book-series-number');
        result.seriesTitleInput = seriesTitle ? {
            id: seriesTitle.id,
            type: seriesTitle.type,
            value: seriesTitle.value,
            visible: seriesTitle.offsetParent !== null,
            disabled: seriesTitle.disabled,
            display: window.getComputedStyle(seriesTitle).display,
            parentVisible: seriesTitle.parentElement?.offsetParent !== null,
        } : null;
        result.seriesNumInput = seriesNum ? {
            id: seriesNum.id,
            type: seriesNum.type,
            value: seriesNum.value,
            visible: seriesNum.offsetParent !== null,
        } : null;

        // Look for "Series" label/button/link
        const allButtons = document.querySelectorAll('button, a, span, div');
        const seriesElements = [];
        allButtons.forEach(el => {
            const txt = el.textContent?.trim().toLowerCase();
            if (txt && (txt.includes('series') || txt.includes('create series'))) {
                seriesElements.push({
                    tag: el.tagName,
                    text: el.textContent?.trim().substring(0, 80),
                    id: el.id,
                    className: el.className?.substring?.(0, 80) || '',
                    visible: el.offsetParent !== null,
                    role: el.getAttribute('role'),
                    ariaExpanded: el.getAttribute('aria-expanded'),
                });
            }
        });
        result.seriesElements = seriesElements;

        // Check for series section wrapper
        const sections = document.querySelectorAll('[class*="series"], [id*="series"]');
        result.seriesSections = Array.from(sections).map(s => ({
            tag: s.tagName,
            id: s.id,
            className: s.className?.substring?.(0, 100) || '',
            visible: s.offsetParent !== null,
            childCount: s.children.length,
            display: window.getComputedStyle(s).display,
        }));

        return result;
    }""")
    print(json.dumps(series_info, indent=2))

    # ── 2. CATEGORIES SECTION ─────────────────────────────────────────
    print("\n=== CATEGORIES ===")
    cat_info = page.evaluate("""() => {
        const result = {};

        // Categories button
        const catBtn = document.getElementById('categories-modal-button');
        if (catBtn) {
            result.categoriesButton = {
                text: catBtn.textContent?.trim()?.substring(0, 60),
                disabled: catBtn.disabled,
                visible: catBtn.offsetParent !== null,
                ariaLabel: catBtn.getAttribute('aria-label'),
                className: catBtn.className?.substring?.(0, 80),
                parentWrapper: catBtn.closest('.a-button')?.className?.substring?.(0, 80),
            };
        }

        // All elements with "category" or "categor" in text/id/class
        const catElements = [];
        document.querySelectorAll('[id*="categor"], [class*="categor"], button, a, span').forEach(el => {
            const txt = el.textContent?.trim().toLowerCase();
            if (txt && (txt.includes('categor') || txt.includes('browse') || txt.includes('bisac')) &&
                el.offsetParent !== null) {
                catElements.push({
                    tag: el.tagName,
                    text: el.textContent?.trim().substring(0, 80),
                    id: el.id,
                    className: el.className?.substring?.(0, 60) || '',
                    role: el.getAttribute('role'),
                });
            }
        });
        result.categoryElements = catElements.slice(0, 15);

        return result;
    }""")
    print(json.dumps(cat_info, indent=2))

    # ── 3. DESCRIPTION / CKEditor ─────────────────────────────────────
    print("\n=== DESCRIPTION / CKEditor ===")
    desc_info = page.evaluate("""() => {
        const result = {};

        // CKEditor iframe
        const iframe = document.querySelector('iframe.cke_wysiwyg_frame');
        result.ckeIframe = iframe ? {
            tagName: iframe.tagName,
            title: iframe.title,
            className: iframe.className,
            visible: iframe.offsetParent !== null,
        } : null;

        // CKEditor toolbar
        const toolbar = document.querySelector('.cke_top, .cke_toolbox');
        result.ckeToolbar = toolbar ? {
            visible: toolbar.offsetParent !== null,
            childCount: toolbar.children.length,
        } : null;

        // CKEditor wrapper
        const wrapper = document.querySelector('.cke, .cke_editor_data-print-book-description');
        result.ckeWrapper = wrapper ? {
            id: wrapper.id,
            className: wrapper.className?.substring?.(0, 80),
        } : null;

        // Hidden input for description
        const hidden = document.querySelector('input[name="data[print_book][description]"]');
        result.hiddenInput = hidden ? {
            type: hidden.type,
            value: hidden.value?.substring(0, 200),
        } : null;

        // Also check textarea
        const textarea = document.querySelector('#data-print-book-description, textarea[name*="description"]');
        result.descTextarea = textarea ? {
            tag: textarea.tagName,
            id: textarea.id,
            value: textarea.value?.substring(0, 200),
            visible: textarea.offsetParent !== null,
        } : null;

        // Check for KDP's "source" mode button (toggle HTML)
        const sourceBtn = document.querySelector('.cke_button__source, button[title*="Source"]');
        result.sourceButton = sourceBtn ? {
            text: sourceBtn.textContent?.trim(),
            title: sourceBtn.title,
            className: sourceBtn.className?.substring?.(0, 60),
        } : null;

        return result;
    }""")
    print(json.dumps(desc_info, indent=2))

    # ── 4. Try clicking "Set up series" / series button ───────────────
    print("\n=== ATTEMPTING SERIES BUTTON CLICK ===")
    try:
        # Look for any button/link with "series" text
        series_btns = page.locator("button:has-text('series'), a:has-text('series'), span:has-text('Create')").all()
        print(f"Found {len(series_btns)} series-related elements")
        for i, btn in enumerate(series_btns[:5]):
            txt = (btn.text_content() or "").strip()[:60]
            vis = btn.is_visible()
            print(f"  [{i}] text='{txt}' visible={vis} tag={btn.evaluate('el => el.tagName')}")
    except Exception as e:
        print(f"  Error: {e}")

    # ── 5. Try clicking categories button ─────────────────────────────
    print("\n=== ATTEMPTING CATEGORIES BUTTON CLICK ===")
    try:
        page.evaluate("""() => {
            const btn = document.getElementById('categories-modal-button');
            if (btn) {
                btn.disabled = false;
                const wrapper = btn.closest('.a-button');
                if (wrapper) {
                    wrapper.classList.remove('a-button-disabled');
                    wrapper.setAttribute('aria-disabled', 'false');
                }
            }
        }""")
        time.sleep(1)

        cat_btn = page.locator("#categories-modal-button")
        if cat_btn.count():
            print(f"Categories button found, disabled={cat_btn.is_disabled()}")
            cat_btn.click()
            time.sleep(3)

            # Check what opened
            modal_info = page.evaluate("""() => {
                const modals = document.querySelectorAll('[role="dialog"], .a-popover-modal, .a-popover-wrapper');
                return Array.from(modals).map(m => ({
                    tag: m.tagName,
                    id: m.id,
                    className: m.className?.substring?.(0, 80),
                    visible: m.offsetParent !== null,
                    display: window.getComputedStyle(m).display,
                    width: m.offsetWidth,
                    height: m.offsetHeight,
                    innerHTML: m.innerHTML?.substring(0, 300),
                })).filter(m => m.width > 0);
            }""")
            print(f"Visible modals after click: {len(modal_info)}")
            for m in modal_info[:3]:
                print(json.dumps(m, indent=2))

            # Look for search input inside the modal
            search_inp = page.locator("[role='dialog'] input[type='text'], [role='dialog'] input[type='search'], .a-popover-modal input").first
            if search_inp.count():
                print(f"\nSearch input found inside modal: visible={search_inp.is_visible()}")
            else:
                print("\nNo search input found inside modal")

            # Check for a tree / list structure
            tree_info = page.evaluate("""() => {
                const modal = document.querySelector('[role="dialog"]:not([style*="display: none"])');
                if (!modal) return { found: false };
                return {
                    found: true,
                    links: Array.from(modal.querySelectorAll('a, button, li, [role="treeitem"]')).slice(0, 10).map(el => ({
                        tag: el.tagName,
                        text: el.textContent?.trim()?.substring(0, 60),
                        role: el.getAttribute('role'),
                    })),
                    inputs: Array.from(modal.querySelectorAll('input')).map(i => ({
                        type: i.type,
                        placeholder: i.placeholder,
                        id: i.id,
                    })),
                };
            }""")
            print("\nModal tree/input structure:")
            print(json.dumps(tree_info, indent=2))
        else:
            print("Categories button: NOT FOUND")
    except Exception as e:
        print(f"  Error: {e}")

    # ── 6. Check CKEditor iframe content and API ──────────────────────
    print("\n=== CKEditor CONTENT ===")
    try:
        iframe_el = page.query_selector("iframe.cke_wysiwyg_frame")
        if iframe_el:
            frame = iframe_el.content_frame()
            if frame:
                body_html = frame.evaluate("() => document.body.innerHTML")
                print(f"Body HTML: {body_html[:300]}")
                body_text = frame.evaluate("() => document.body.textContent")
                print(f"Body text: {body_text[:200]}")
            else:
                print("content_frame() returned None")
        else:
            print("No CKEditor iframe found")
    except Exception as e:
        print(f"  Error: {e}")

    # ── 7. Test writing to CKEditor with proper approach ──────────────
    print("\n=== TESTING CKEditor WRITE ===")
    test_html = "<p><b>Test Bold</b> normal text</p><p>Second paragraph</p>"
    try:
        iframe_el = page.query_selector("iframe.cke_wysiwyg_frame")
        if iframe_el:
            frame = iframe_el.content_frame()
            if frame:
                # Method 1: innerHTML
                frame.evaluate(f"(html) => {{ document.body.innerHTML = html; }}", test_html)
                time.sleep(1)
                result1 = frame.evaluate("() => document.body.innerHTML")
                print(f"After innerHTML: {result1[:200]}")

                # Check if KDP's internal state picked it up
                hidden_val = page.evaluate("""() => {
                    const h = document.querySelector('input[name*="description"]');
                    return h ? h.value?.substring(0, 200) : 'NO HIDDEN INPUT';
                }""")
                print(f"Hidden input after innerHTML: {hidden_val}")

                # Try triggering CKEditor's internal sync
                synced = page.evaluate("""() => {
                    // Try CKEDITOR API
                    if (typeof CKEDITOR !== 'undefined') {
                        for (const name in CKEDITOR.instances) {
                            const editor = CKEDITOR.instances[name];
                            return {
                                name: name,
                                hasEditor: true,
                                data: editor.getData()?.substring(0, 200),
                            };
                        }
                    }
                    return { hasEditor: false };
                }""")
                print(f"CKEditor API: {json.dumps(synced)}")

                if synced.get("hasEditor"):
                    # Use CKEditor API to set data properly
                    editor_name = synced["name"]
                    page.evaluate(f"""(html) => {{
                        CKEDITOR.instances['{editor_name}'].setData(html);
                    }}""", test_html)
                    time.sleep(1)
                    verify = page.evaluate(f"""() => {{
                        return CKEDITOR.instances['{editor_name}'].getData()?.substring(0, 200);
                    }}""")
                    print(f"After setData: {verify}")
    except Exception as e:
        print(f"  Error: {e}")

    print("\nDONE — closing browser")
    ctx.close()
