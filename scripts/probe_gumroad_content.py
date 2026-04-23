"""Probe Gumroad Content tab and Cover upload mechanism."""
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

    # Go to the Content tab
    page.goto("https://gumroad.com/products/ofpnb/edit/content", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)
    print("=== URL:", page.url)

    # Dump all file inputs on Content page
    file_inputs = page.evaluate("""() => {
        const inputs = document.querySelectorAll('input[type="file"]');
        return Array.from(inputs).map((inp, i) => ({
            index: i,
            id: inp.id,
            name: inp.name,
            accept: inp.accept,
            multiple: inp.multiple,
            visible: inp.offsetWidth > 0 || inp.offsetHeight > 0,
            parentText: inp.parentElement?.textContent?.trim().substring(0, 100),
            closestSection: inp.closest('section')?.querySelector('h2,h3')?.textContent?.trim()
        }));
    }""")
    print(f"\n=== FILE INPUTS ON CONTENT TAB ({len(file_inputs)}):")
    for fi in file_inputs:
        print(json.dumps(fi, indent=2))

    # Dump sections
    sections = page.evaluate("""() => {
        const secs = document.querySelectorAll('section');
        return Array.from(secs).map((s, i) => ({
            index: i,
            headings: Array.from(s.querySelectorAll('h2,h3,h4')).map(h => h.textContent.trim()).slice(0, 5),
            hasFileInput: !!s.querySelector('input[type="file"]'),
            buttons: Array.from(s.querySelectorAll('button')).map(b => b.textContent.trim().substring(0, 50)).slice(0, 5),
            hidden: s.classList.contains('hidden')
        }));
    }""")
    print(f"\n=== SECTIONS ({len(sections)}):")
    for sec in sections:
        print(json.dumps(sec))

    # Dump buttons and upload areas
    buttons = page.evaluate("""() => {
        const btns = document.querySelectorAll('button, a.button, [role="button"]');
        return Array.from(btns).filter(b => {
            const txt = b.textContent.trim().toLowerCase();
            return txt.includes('upload') || txt.includes('add') || txt.includes('file') || txt.includes('content');
        }).map(b => ({
            tag: b.tagName,
            text: b.textContent.trim().substring(0, 60),
            type: b.type,
            className: b.className?.substring(0, 80),
            hasFileInput: !!b.querySelector('input[type="file"]')
        }));
    }""")
    print(f"\n=== UPLOAD/ADD BUTTONS:")
    print(json.dumps(buttons, indent=2))

    # Full page text outline to understand layout
    outline = page.evaluate("""() => {
        const main = document.querySelector('main') || document.body;
        function walk(el, depth) {
            if (depth > 3) return '';
            const tag = el.tagName?.toLowerCase();
            if (!tag || ['script','style','svg','path','noscript'].includes(tag)) return '';
            const id = el.id ? '#'+el.id : '';
            const cls = el.className && typeof el.className === 'string' ? '.'+el.className.split(' ').slice(0,2).join('.') : '';
            const text = el.childNodes.length === 1 && el.childNodes[0].nodeType === 3 ?
                ': "'+el.textContent.trim().substring(0,60)+'"' : '';
            let result = '  '.repeat(depth) + tag + id + cls + text + '\\n';
            for (const child of el.children) {
                result += walk(child, depth + 1);
            }
            return result;
        }
        return walk(main, 0).substring(0, 5000);
    }""")
    print(f"\n=== CONTENT TAB OUTLINE:")
    print(outline)

    # Now go back to edit page and probe the Cover button mechanism
    page.goto("https://gumroad.com/products/ofpnb/edit", timeout=30000, wait_until="domcontentloaded")
    time.sleep(3)

    # Check what happens when clicking the Cover upload button
    # First, set up a listener for file chooser dialog
    cover_btn_info = page.evaluate("""() => {
        // Find the Cover section button
        const sections = document.querySelectorAll('section');
        for (const s of sections) {
            const h = s.querySelector('h2');
            if (h && h.textContent.trim() === 'Cover') {
                const btn = s.querySelector('button');
                if (btn) {
                    // Check if any hidden file input is a sibling
                    const hiddenInputs = s.querySelectorAll('input[type="file"]');
                    const allInputs = s.querySelectorAll('input');
                    return {
                        btnText: btn.textContent.trim(),
                        btnType: btn.type,
                        btnOnClick: btn.getAttribute('onclick'),
                        hiddenFileInputCount: hiddenInputs.length,
                        allInputCount: allInputs.length,
                        parentHTML: s.innerHTML.substring(0, 500)
                    };
                }
            }
        }
        return null;
    }""")
    print(f"\n=== COVER BUTTON INFO:")
    print(json.dumps(cover_btn_info, indent=2))

    input("\nPress Enter to close...")
    ctx.close()
