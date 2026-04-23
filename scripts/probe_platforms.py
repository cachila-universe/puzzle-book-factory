"""Probe Gumroad and Payhip to find actual DOM elements."""
import time
import json
import sys
from playwright.sync_api import sync_playwright


def probe_gumroad():
    outf = open("output/debug_screenshots/gumroad_probe_output.txt", "w")
    def log(msg):
        print(msg)
        outf.write(msg + "\n")
        outf.flush()

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir="data/browser_profiles/gumroad",
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0]
        log("=" * 60)
        log("GUMROAD: /products/new")
        log("=" * 60)
        page.goto("https://app.gumroad.com/products/new", timeout=30000, wait_until="domcontentloaded")
        time.sleep(5)
        log(f"URL: {page.url}")

        if "login" in page.url or "sign_in" in page.url:
            log("NOT LOGGED IN - session expired")
            ctx.close()
            outf.close()
            return

        elements = page.evaluate("""() => {
            const all = document.querySelectorAll('input, textarea, button, select, [contenteditable="true"], a');
            return Array.from(all)
                .filter(e => e.offsetWidth > 0 && e.offsetHeight > 0)
                .map(e => ({
                    tag: e.tagName,
                    id: e.id || '',
                    name: e.name || '',
                    type: e.type || '',
                    className: (e.className || '').toString().slice(0, 100),
                    placeholder: e.placeholder || '',
                    text: (e.tagName === 'BUTTON' || e.tagName === 'A') ? e.textContent?.trim().slice(0, 60) : '',
                    href: e.tagName === 'A' ? (e.href || '').slice(0, 100) : '',
                    role: e.getAttribute('role') || '',
                    ariaLabel: e.getAttribute('aria-label') || ''
                }));
        }""")
        log(json.dumps(elements, indent=2))

        page.screenshot(path="output/debug_screenshots/gumroad_new.png", full_page=True)
        log("\nScreenshot saved")
        ctx.close()
        outf.close()


def probe_payhip():
    outf = open("output/debug_screenshots/payhip_probe_output.txt", "w")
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
        log("=" * 60)
        log("PAYHIP: /business")
        log("=" * 60)
        page.goto("https://payhip.com/business", timeout=30000, wait_until="domcontentloaded")
        time.sleep(5)
        log(f"URL: {page.url}")

        if "/auth/" in page.url or "/login" in page.url:
            log("NOT LOGGED IN - session expired")
            ctx.close()
            outf.close()
            return

        elements = page.evaluate("""() => {
            const all = document.querySelectorAll('input, textarea, button, select, [contenteditable="true"], a');
            return Array.from(all)
                .filter(e => e.offsetWidth > 0 && e.offsetHeight > 0)
                .map(e => ({
                    tag: e.tagName,
                    id: e.id || '',
                    name: e.name || '',
                    type: e.type || '',
                    className: (e.className || '').toString().slice(0, 120),
                    placeholder: e.placeholder || '',
                    text: (e.tagName === 'BUTTON' || e.tagName === 'A') ? e.textContent?.trim().slice(0, 80) : '',
                    href: e.tagName === 'A' ? (e.href || '').slice(0, 150) : '',
                    role: e.getAttribute('role') || '',
                    ariaLabel: e.getAttribute('aria-label') || '',
                    dataAttr: (() => {
                        const attrs = {};
                        for (const a of e.attributes) {
                            if (a.name.startsWith('data-')) attrs[a.name] = a.value?.slice(0, 50);
                        }
                        return Object.keys(attrs).length ? attrs : undefined;
                    })()
                }));
        }""")
        log(json.dumps(elements, indent=2))

        page.screenshot(path="output/debug_screenshots/payhip_business.png", full_page=True)
        log("\nScreenshot saved")
        ctx.close()
        outf.close()


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "all"
    if target in ("gumroad", "all"):
        probe_gumroad()
    if target in ("payhip", "all"):
        probe_payhip()
