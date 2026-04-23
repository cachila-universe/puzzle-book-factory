"""Find the correct Payhip seller dashboard URL."""
import time
import json
from playwright.sync_api import sync_playwright

PROFILE = "data/browser_profiles/payhip"

URLS_TO_TRY = [
    "https://payhip.com/seller/dashboard",
    "https://payhip.com/seller/products",
    "https://payhip.com/seller",
    "https://payhip.com/dashboard",
    "https://payhip.com/products",
    "https://payhip.com/account",
    "https://payhip.com/seller/products/add",
    "https://payhip.com/product/add",
]


def main():
    outf = open("output/debug_screenshots/payhip_urls_output.txt", "w")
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

        for url in URLS_TO_TRY:
            log(f"\n--- Trying: {url}")
            try:
                page.goto(url, timeout=15000, wait_until="domcontentloaded")
                time.sleep(2)
                final = page.url
                title = page.title()
                log(f"    Final URL: {final}")
                log(f"    Title: {title}")

                # Check for login indicators
                if "/auth/" in final or "/login" in final:
                    log("    -> REDIRECTED TO LOGIN")
                    continue

                # Look for seller dashboard indicators
                has_add = page.evaluate("""() => {
                    const all = document.querySelectorAll('a, button');
                    const found = [];
                    for (const el of all) {
                        const text = el.textContent?.trim().toLowerCase() || '';
                        if (text.includes('add') || text.includes('create') || text.includes('new product')) {
                            found.push({tag: el.tagName, text: el.textContent.trim().slice(0, 60), href: el.href?.slice(0, 100) || ''});
                        }
                    }
                    return found;
                }""")
                if has_add:
                    log(f"    Add/Create buttons found: {json.dumps(has_add)}")
                    page.screenshot(path=f"output/debug_screenshots/payhip_dashboard.png", full_page=True)
                    log("    Screenshot saved!")
            except Exception as e:
                log(f"    ERROR: {e}")

        ctx.close()
        outf.close()


if __name__ == "__main__":
    main()
