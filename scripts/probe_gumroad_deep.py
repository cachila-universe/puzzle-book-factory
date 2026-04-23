"""Deep probe of Gumroad edit page: Cover, Content (file), Summary, Additional details."""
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

    page.goto("https://gumroad.com/products/ofpnb/edit", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)
    print("=== URL:", page.url)

    # 1. COVER section details
    cover_section = page.evaluate("""() => {
        const sections = document.querySelectorAll('section');
        for (const s of sections) {
            const h = s.querySelector('h2,h3,h4,label,legend');
            if (h && h.textContent.trim() === 'Cover') {
                return {
                    innerHTML: s.innerHTML.substring(0, 2000),
                    buttons: Array.from(s.querySelectorAll('button')).map(b => ({
                        text: b.textContent.trim().substring(0, 50),
                        className: b.className?.substring(0, 80),
                        type: b.type
                    })),
                    links: Array.from(s.querySelectorAll('a')).map(a => ({
                        text: a.textContent.trim().substring(0, 50),
                        href: a.href
                    })),
                    fileInputs: Array.from(s.querySelectorAll('input[type="file"]')).length,
                    allInputs: Array.from(s.querySelectorAll('input')).map(i => ({
                        type: i.type, id: i.id, name: i.name, accept: i.accept
                    })),
                    hasDropzone: !!s.querySelector('[data-dropzone], .dropzone, [ondrop]')
                };
            }
        }
        return null;
    }""")
    print(f"\n=== COVER SECTION:")
    print(json.dumps(cover_section, indent=2))

    # 2. Check for Content/File section (digital product file upload)
    content_section = page.evaluate("""() => {
        const sections = document.querySelectorAll('section');
        const results = [];
        for (const s of sections) {
            const headings = Array.from(s.querySelectorAll('h2,h3,h4,label,legend')).map(h => h.textContent.trim());
            if (headings.some(h => /content|file|digital|product|upload|version/i.test(h))) {
                results.push({
                    headings: headings,
                    innerHTML: s.innerHTML.substring(0, 1000),
                    fileInputs: Array.from(s.querySelectorAll('input[type="file"]')).map(i => ({
                        accept: i.accept, name: i.name, id: i.id
                    })),
                    buttons: Array.from(s.querySelectorAll('button')).map(b => b.textContent.trim().substring(0, 50))
                });
            }
        }
        return results;
    }""")
    print(f"\n=== CONTENT/FILE SECTIONS:")
    print(json.dumps(content_section, indent=2))

    # 3. Check for tabs at top (Gumroad often has Product/Content/Share tabs)
    tabs = page.evaluate("""() => {
        const navs = document.querySelectorAll('nav a, nav button, [role="tablist"] *, .tabs a, .tabs button');
        return Array.from(navs).slice(0, 20).map(t => ({
            tag: t.tagName,
            text: t.textContent.trim().substring(0, 50),
            href: t.href || '',
            ariaSelected: t.getAttribute('aria-selected'),
            className: t.className?.substring(0, 60)
        }));
    }""")
    print(f"\n=== NAV/TABS:")
    print(json.dumps(tabs, indent=2))

    # 4. Summary input details
    summary_input = page.evaluate("""() => {
        const fieldsets = document.querySelectorAll('fieldset');
        for (const fs of fieldsets) {
            const lbl = fs.querySelector('label');
            if (lbl && lbl.textContent.trim() === 'Summary') {
                const inp = fs.querySelector('input, textarea');
                if (inp) return {
                    tag: inp.tagName,
                    type: inp.type,
                    id: inp.id,
                    name: inp.name,
                    placeholder: inp.placeholder,
                    value: inp.value?.substring(0, 100),
                    maxLength: inp.maxLength
                };
            }
        }
        return null;
    }""")
    print(f"\n=== SUMMARY INPUT:")
    print(json.dumps(summary_input, indent=2))

    # 5. "Add details" button and additional details structure
    add_details = page.evaluate("""() => {
        const fieldsets = document.querySelectorAll('fieldset');
        for (const fs of fieldsets) {
            const legend = fs.querySelector('legend');
            if (legend && legend.textContent.trim().includes('Additional details')) {
                const btn = fs.querySelector('button');
                return {
                    innerHTML: fs.innerHTML.substring(0, 1500),
                    buttonText: btn?.textContent?.trim(),
                    buttonClass: btn?.className?.substring(0, 80),
                    allInputs: Array.from(fs.querySelectorAll('input, textarea')).map(i => ({
                        tag: i.tagName, type: i.type, id: i.id, placeholder: i.placeholder
                    }))
                };
            }
        }
        return null;
    }""")
    print(f"\n=== ADDITIONAL DETAILS:")
    print(json.dumps(add_details, indent=2))

    # 6. All remaining sections headings
    all_sections = page.evaluate("""() => {
        const sections = document.querySelectorAll('section');
        return Array.from(sections).map((s, i) => ({
            index: i,
            headings: Array.from(s.querySelectorAll('h2,h3,h4,label,legend')).map(h => h.textContent.trim()).slice(0, 5),
            hidden: s.classList.contains('hidden') || window.getComputedStyle(s).display === 'none',
            className: s.className?.substring(0, 60)
        }));
    }""")
    print(f"\n=== ALL SECTIONS ({len(all_sections)}):")
    for sec in all_sections:
        print(json.dumps(sec))

    # 7. Check the full page for any "Content" tab/link
    content_links = page.evaluate("""() => {
        const all = document.querySelectorAll('a, button');
        const results = [];
        for (const el of all) {
            const txt = el.textContent?.trim().toLowerCase();
            if (txt && (txt === 'content' || txt === 'files' || txt === 'versions')) {
                results.push({
                    tag: el.tagName,
                    text: el.textContent.trim(),
                    href: el.href || '',
                    className: el.className?.substring(0, 60)
                });
            }
        }
        return results;
    }""")
    print(f"\n=== CONTENT/FILES LINKS:")
    print(json.dumps(content_links, indent=2))

    # 8. Check for any drag-and-drop / upload areas not visible as file inputs
    drop_areas = page.evaluate("""() => {
        const results = [];
        const allEls = document.querySelectorAll('*');
        for (const el of allEls) {
            const txt = el.textContent?.trim().toLowerCase() || '';
            if ((txt.includes('drag') || txt.includes('drop') || txt.includes('upload a file') || 
                 txt.includes('add file') || txt.includes('add content')) && el.children.length < 5) {
                results.push({
                    tag: el.tagName,
                    text: el.textContent.trim().substring(0, 80),
                    className: el.className?.substring(0, 60),
                    parentTag: el.parentElement?.tagName
                });
            }
        }
        return results.slice(0, 10);
    }""")
    print(f"\n=== DRAG/DROP/UPLOAD AREAS:")
    print(json.dumps(drop_areas, indent=2))

    input("\nPress Enter to close...")
    ctx.close()
