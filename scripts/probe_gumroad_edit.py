"""Probe Gumroad edit page DOM for file uploads, thumbnail, and call-to-action fields."""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.sync_api import sync_playwright

PROFILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "browser_profiles", "gumroad")

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        PROFILE, headless=False, channel="chromium",
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    # Go to gumroad products page to find an existing product to inspect
    page.goto("https://gumroad.com/products", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)

    print("=== Current URL:", page.url)
    print("=== Title:", page.title())

    # Check if we're logged in
    if "login" in page.url.lower() or "sign" in page.title().lower():
        print("NOT LOGGED IN - need to log in first")
        input("Press Enter after logging in...")
        page.goto("https://gumroad.com/products", timeout=30000, wait_until="domcontentloaded")
        time.sleep(3)

    # Find any existing product edit link
    edit_links = page.evaluate("""() => {
        const links = document.querySelectorAll('a[href*="/edit"]');
        return Array.from(links).slice(0, 5).map(l => ({
            href: l.href,
            text: l.textContent.trim().substring(0, 50)
        }));
    }""")
    print(f"\n=== Edit links: {json.dumps(edit_links, indent=2)}")

    # If there's an edit link, go to it
    if edit_links:
        page.goto(edit_links[0]["href"], timeout=30000, wait_until="domcontentloaded")
        time.sleep(5)
    else:
        # Create a test product to inspect
        print("No existing products. Creating a test one...")
        page.goto("https://gumroad.com/products/new", timeout=30000, wait_until="domcontentloaded")
        time.sleep(3)
        # Fill name and submit
        try:
            page.locator("input[placeholder='Name of product']").first.fill("TEST PROBE DELETE ME")
            time.sleep(1)
            page.locator("button[type='submit']").first.click()
            time.sleep(5)
        except Exception as e:
            print(f"Create failed: {e}")

    print(f"\n=== On page: {page.url}")

    # Dump all file inputs
    file_inputs = page.evaluate("""() => {
        const inputs = document.querySelectorAll('input[type="file"]');
        return Array.from(inputs).map((inp, i) => ({
            index: i,
            id: inp.id,
            name: inp.name,
            accept: inp.accept,
            multiple: inp.multiple,
            visible: inp.offsetWidth > 0 || inp.offsetHeight > 0,
            parentClass: inp.parentElement?.className?.substring(0, 80),
            parentText: inp.parentElement?.textContent?.trim().substring(0, 80),
            nearbyLabels: Array.from(inp.closest('section,div.group,div')?.querySelectorAll('label,h2,h3,h4,legend') || []).map(l => l.textContent.trim().substring(0, 50))
        }));
    }""")
    print(f"\n=== FILE INPUTS ({len(file_inputs)}):")
    for fi in file_inputs:
        print(json.dumps(fi, indent=2))

    # Dump all contenteditable elements
    editables = page.evaluate("""() => {
        const eds = document.querySelectorAll('[contenteditable="true"]');
        return Array.from(eds).map((ed, i) => ({
            index: i,
            tag: ed.tagName,
            id: ed.id,
            className: ed.className?.substring(0, 80),
            role: ed.getAttribute('role'),
            text: ed.textContent.trim().substring(0, 100),
            parentSection: ed.closest('section')?.querySelector('h2,h3,h4,label')?.textContent?.trim().substring(0, 50),
            ariaLabel: ed.getAttribute('aria-label'),
            placeholder: ed.getAttribute('data-placeholder') || ed.getAttribute('placeholder')
        }));
    }""")
    print(f"\n=== CONTENTEDITABLE ELEMENTS ({len(editables)}):")
    for ed in editables:
        print(json.dumps(ed, indent=2))

    # Find "Call to action" related elements
    cta_elements = page.evaluate("""() => {
        const results = [];
        // Find all elements with text matching call to action
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
        while (walker.nextNode()) {
            const el = walker.currentNode;
            const text = el.textContent?.trim().toLowerCase() || '';
            if ((text.includes('call to action') || text.includes('i want this') ||
                 text.includes('summary') || text.includes("you'll get") ||
                 text.includes('additional detail')) &&
                el.children.length < 5) {
                results.push({
                    tag: el.tagName,
                    id: el.id,
                    className: el.className?.substring(0, 60),
                    text: el.textContent.trim().substring(0, 100),
                    type: el.type || el.getAttribute('type'),
                    contentEditable: el.contentEditable,
                    inputChild: el.querySelector('input,textarea,[contenteditable]')?.tagName,
                    role: el.getAttribute('role')
                });
            }
        }
        return results.slice(0, 30);
    }""")
    print(f"\n=== CALL TO ACTION / SUMMARY ELEMENTS ({len(cta_elements)}):")
    for ct in cta_elements:
        print(json.dumps(ct, indent=2))

    # Look for sections / form groups
    sections = page.evaluate("""() => {
        const secs = document.querySelectorAll('section, [data-section], .section, form > div');
        return Array.from(secs).slice(0, 20).map(s => ({
            tag: s.tagName,
            id: s.id,
            className: s.className?.substring(0, 80),
            headings: Array.from(s.querySelectorAll('h1,h2,h3,h4,label')).map(h => h.textContent.trim().substring(0, 50)).slice(0, 5),
            hasFileInput: !!s.querySelector('input[type="file"]'),
            hasContentEditable: !!s.querySelector('[contenteditable]'),
            hasInput: !!s.querySelector('input:not([type="file"]):not([type="hidden"])')
        }));
    }""")
    print(f"\n=== SECTIONS/GROUPS ({len(sections)}):")
    for sec in sections:
        print(json.dumps(sec, indent=2))

    # Look for all inputs (text, textarea) to map the form
    all_inputs = page.evaluate("""() => {
        const inputs = document.querySelectorAll('input:not([type="hidden"]):not([type="file"]):not([type="checkbox"]):not([type="radio"]), textarea');
        return Array.from(inputs).map((inp, i) => ({
            index: i,
            tag: inp.tagName,
            id: inp.id,
            name: inp.name,
            type: inp.type,
            placeholder: inp.placeholder,
            value: inp.value?.substring(0, 50),
            ariaLabel: inp.getAttribute('aria-label'),
            nearbyLabel: inp.closest('label, .field, .group, div')?.querySelector('label, span.label')?.textContent?.trim().substring(0, 50)
        }));
    }""")
    print(f"\n=== TEXT INPUTS ({len(all_inputs)}):")
    for inp in all_inputs:
        print(json.dumps(inp, indent=2))

    # Look for thumbnail/cover upload area
    thumb_area = page.evaluate("""() => {
        const results = [];
        const els = document.querySelectorAll('img, [style*="background-image"], .thumbnail, .cover, [data-testid*="cover"], [data-testid*="thumb"]');
        for (const el of Array.from(els).slice(0, 10)) {
            results.push({
                tag: el.tagName,
                id: el.id,
                className: el.className?.substring(0, 60),
                src: el.src?.substring(0, 80),
                alt: el.alt,
                parentText: el.parentElement?.textContent?.trim().substring(0, 60)
            });
        }
        return results;
    }""")
    print(f"\n=== IMAGES/THUMBNAILS ({len(thumb_area)}):")
    for ta in thumb_area:
        print(json.dumps(ta, indent=2))

    # Dump the complete page structure as a simplified outline
    outline = page.evaluate("""() => {
        function walk(el, depth) {
            if (depth > 4) return '';
            const tag = el.tagName?.toLowerCase();
            if (!tag || ['script','style','svg','path','noscript'].includes(tag)) return '';
            const id = el.id ? '#'+el.id : '';
            const cls = el.className && typeof el.className === 'string' ? '.'+el.className.split(' ').slice(0,2).join('.') : '';
            const text = el.childNodes.length === 1 && el.childNodes[0].nodeType === 3 ?
                ': "'+el.textContent.trim().substring(0,40)+'"' : '';
            let result = '  '.repeat(depth) + tag + id + cls + text + '\\n';
            for (const child of el.children) {
                result += walk(child, depth + 1);
            }
            return result;
        }
        return walk(document.body, 0).substring(0, 8000);
    }""")
    print(f"\n=== PAGE OUTLINE (first 8000 chars):")
    print(outline)

    input("\nPress Enter to close browser...")
    ctx.close()
