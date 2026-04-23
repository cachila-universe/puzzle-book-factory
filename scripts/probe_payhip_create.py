"""Probe Payhip /product/create page for actual form elements."""
import time
import json
from playwright.sync_api import sync_playwright

PROFILE = "data/browser_profiles/payhip"


def main():
    outf = open("output/debug_screenshots/payhip_create_output.txt", "w")
    def log(msg):
        print(msg)
        outf.write(msg + "\n")
        outf.flush()

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=PROFILE,
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0]
        log("Navigating to /product/create...")
        page.goto("https://payhip.com/product/create", timeout=30000, wait_until="domcontentloaded")
        time.sleep(5)
        log(f"URL: {page.url}")
        log(f"Title: {page.title()}")

        elements = page.evaluate("""() => {
            const all = document.querySelectorAll('input, textarea, button, select, [contenteditable="true"], a, label');
            return Array.from(all)
                .filter(e => e.offsetWidth > 0 && e.offsetHeight > 0)
                .map(e => ({
                    tag: e.tagName,
                    id: e.id || '',
                    name: e.name || '',
                    type: e.type || '',
                    className: (e.className || '').toString().slice(0, 120),
                    placeholder: e.placeholder || '',
                    text: (e.tagName === 'BUTTON' || e.tagName === 'A' || e.tagName === 'LABEL') ? e.textContent?.trim().slice(0, 80) : '',
                    href: e.tagName === 'A' ? (e.href || '').slice(0, 150) : '',
                    forAttr: e.tagName === 'LABEL' ? (e.htmlFor || '') : '',
                    role: e.getAttribute('role') || '',
                    ariaLabel: e.getAttribute('aria-label') || ''
                }));
        }""")
        log(json.dumps(elements, indent=2))

        page.screenshot(path="output/debug_screenshots/payhip_create.png", full_page=True)
        log("\nScreenshot saved")
        ctx.close()
        outf.close()


if __name__ == "__main__":
    main()
