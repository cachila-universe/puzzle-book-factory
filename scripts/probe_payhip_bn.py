"""Probe Payhip digital product add form."""
import time
import json
import sys
from playwright.sync_api import sync_playwright


def probe_payhip_digital():
    outf = open("output/debug_screenshots/payhip_digital_output.txt", "w")
    def log(msg):
        print(msg)
        outf.write(msg + "\n")
        outf.flush()

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir="data/browser_profiles/payhip",
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0]
        log("Navigating to /product/add/digital...")
        page.goto("https://payhip.com/product/add/digital", timeout=30000, wait_until="domcontentloaded")
        time.sleep(5)
        log(f"URL: {page.url}")
        log(f"Title: {page.title()}")

        elements = page.evaluate("""() => {
            const all = document.querySelectorAll('input, textarea, button, select, [contenteditable="true"], label');
            return Array.from(all)
                .filter(e => e.offsetWidth > 0 && e.offsetHeight > 0)
                .map(e => ({
                    tag: e.tagName,
                    id: e.id || '',
                    name: e.name || '',
                    type: e.type || '',
                    className: (e.className || '').toString().slice(0, 120),
                    placeholder: e.placeholder || '',
                    text: ['BUTTON', 'LABEL'].includes(e.tagName) ? e.textContent?.trim().slice(0, 80) : '',
                    forAttr: e.tagName === 'LABEL' ? (e.htmlFor || '') : '',
                    contentEditable: e.contentEditable === 'true',
                    role: e.getAttribute('role') || '',
                    ariaLabel: e.getAttribute('aria-label') || '',
                    accept: e.accept || ''
                }));
        }""")
        log(json.dumps(elements, indent=2))

        page.screenshot(path="output/debug_screenshots/payhip_digital.png", full_page=True)
        log("\nScreenshot saved")
        ctx.close()
        outf.close()


if __name__ == "__main__":
    probe_payhip_digital()
