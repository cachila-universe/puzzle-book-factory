"""Probe what happens when clicking the Gumroad Cover upload button."""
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

    # Use the product we just created
    page.goto("https://gumroad.com/products/hjjql/edit", timeout=30000, wait_until="domcontentloaded")
    time.sleep(5)

    # Click the Cover upload button and see what appears
    cover_btn = page.locator("section:has(h2:text('Cover')) button").first
    print(f"Cover button text: {cover_btn.text_content()}")
    cover_btn.click()
    time.sleep(3)

    # Check for any new modals, overlays, file inputs
    new_state = page.evaluate("""() => {
        const results = {};
        
        // Check for new file inputs
        const fileInputs = document.querySelectorAll('input[type="file"]');
        results.fileInputs = Array.from(fileInputs).map((inp, i) => ({
            index: i, accept: inp.accept, id: inp.id, name: inp.name,
            visible: inp.offsetWidth > 0 || inp.offsetHeight > 0,
            parentText: inp.parentElement?.textContent?.trim().substring(0, 80)
        }));
        
        // Check for dialogs/modals
        results.dialogs = Array.from(document.querySelectorAll('[role="dialog"], .modal, [class*="modal"], [class*="overlay"]')).map(d => ({
            tag: d.tagName, className: d.className?.substring(0, 80),
            visible: d.offsetWidth > 0 && d.offsetHeight > 0,
            text: d.textContent?.trim().substring(0, 200)
        }));
        
        // Check for any new elements on the page
        const coverSection = Array.from(document.querySelectorAll('section')).find(s => {
            const h = s.querySelector('h2');
            return h && h.textContent.trim() === 'Cover';
        });
        if (coverSection) {
            results.coverHTML = coverSection.innerHTML.substring(0, 3000);
            results.coverFileInputs = Array.from(coverSection.querySelectorAll('input[type="file"]')).length;
            results.coverButtons = Array.from(coverSection.querySelectorAll('button')).map(b => b.textContent.trim().substring(0, 50));
        }
        
        return results;
    }""")
    
    print(f"\n=== FILE INPUTS after clicking Cover button ({len(new_state.get('fileInputs', []))}):")
    for fi in new_state.get("fileInputs", []):
        print(json.dumps(fi, indent=2))
    
    print(f"\n=== DIALOGS/MODALS ({len(new_state.get('dialogs', []))}):")
    for d in new_state.get("dialogs", []):
        print(json.dumps(d, indent=2))
    
    print(f"\n=== COVER SECTION AFTER CLICK:")
    print(f"File inputs in cover: {new_state.get('coverFileInputs')}")
    print(f"Buttons in cover: {new_state.get('coverButtons')}")
    print(f"Cover HTML: {new_state.get('coverHTML', '')[:2000]}")

    input("\nPress Enter to close...")
    ctx.close()
