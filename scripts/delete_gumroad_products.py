"""Delete ALL products from Gumroad dashboard using the existing browser profile."""
import sys, os, time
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

    # Navigate to the products dashboard
    page.goto("https://app.gumroad.com/products", timeout=30000, wait_until="domcontentloaded")
    time.sleep(3)

    # Fallback URL
    if "gumroad.com" not in page.url or "login" in page.url:
        print("Not logged in — aborting")
        ctx.close()
        sys.exit(1)

    print(f"On page: {page.url}")
    deleted = 0

    while True:
        # Re-query every iteration since DOM changes after each delete
        product_rows = page.locator("tr, [data-testid='product-row'], li:has(a[href*='/products/'])").all()

        # Use the edit links to find product IDs
        edit_links = page.locator("a[href*='/products/'][href*='/edit']").all()
        if not edit_links:
            # Try alternate: links with product edit href pattern
            edit_links = page.locator("a[href*='gumroad.com/products/']").all()

        print(f"\nFound {len(edit_links)} product links")

        if not edit_links:
            # Try the settings/delete via kebab menu approach
            menus = page.locator("button[aria-label='More options'], button[aria-label*='menu'], button:has(svg)").all()
            print(f"  Attempting via {len(menus)} menu buttons")
            if not menus:
                print("No products found — done!")
                break

        # Find each product's delete by navigating to its edit page and using the delete button
        # First collect all hrefs
        hrefs = []
        for link in edit_links:
            href = link.get_attribute("href") or ""
            if "/products/" in href and href not in hrefs:
                hrefs.append(href)

        if not hrefs:
            print("No product hrefs found — done!")
            break

        print(f"Product hrefs: {hrefs[:5]}{'...' if len(hrefs) > 5 else ''}")

        # Delete each product via its settings/edit page
        for href in hrefs:
            # Extract product ID from href like /products/abc123/edit
            parts = href.rstrip("/").split("/")
            if "products" not in parts:
                continue
            idx = parts.index("products")
            if idx + 1 >= len(parts):
                continue
            product_id = parts[idx + 1]
            # Skip non-product segments
            if product_id in ("new", "edit", "content"):
                continue

            print(f"\n  Deleting product: {product_id}")
            edit_url = f"https://app.gumroad.com/products/{product_id}/edit"
            try:
                page.goto(edit_url, timeout=20000, wait_until="domcontentloaded")
                time.sleep(2)

                # Look for a Delete button/link in various forms
                deleted_this = False

                # Pattern 1: "Delete product" button/link
                for sel in [
                    "button:has-text('Delete product')",
                    "a:has-text('Delete product')",
                    "button:has-text('Delete')",
                    "[data-testid='delete-product']",
                ]:
                    try:
                        btn = page.locator(sel).first
                        if btn.count() and btn.is_visible():
                            btn.click()
                            time.sleep(1)
                            # Confirm dialog if it appears
                            for confirm_sel in [
                                "button:has-text('Delete')",
                                "button:has-text('Yes')",
                                "button:has-text('Confirm')",
                                "button:has-text('OK')",
                            ]:
                                try:
                                    confirm = page.locator(confirm_sel).first
                                    if confirm.count() and confirm.is_visible():
                                        confirm.click()
                                        time.sleep(2)
                                        break
                                except Exception:
                                    pass
                            deleted += 1
                            deleted_this = True
                            print(f"    ✓ Deleted via '{sel}'")
                            break
                    except Exception as e:
                        pass

                if not deleted_this:
                    # Pattern 2: Use the Gumroad internal API DELETE endpoint
                    print(f"    Trying API delete for {product_id}...")
                    result = page.evaluate(f"""async () => {{
                        // Get CSRF token from meta tag or cookie
                        const meta = document.querySelector('meta[name="csrf-token"]');
                        const csrf = meta ? meta.content : '';

                        // Try DELETE via fetch
                        try {{
                            const resp = await fetch('/products/{product_id}', {{
                                method: 'DELETE',
                                headers: {{
                                    'X-CSRF-Token': csrf,
                                    'Accept': 'application/json',
                                    'Content-Type': 'application/json',
                                    'X-Requested-With': 'XMLHttpRequest',
                                }},
                            }});
                            return {{ status: resp.status, ok: resp.ok }};
                        }} catch(e) {{
                            return {{ error: e.toString() }};
                        }}
                    }}""")
                    print(f"    API result: {result}")
                    if result and result.get("ok"):
                        deleted += 1
                        deleted_this = True
                        print(f"    ✓ API deleted {product_id}")

                if not deleted_this:
                    print(f"    ✗ Could not delete {product_id} — manual action needed")

                # Go back to products list
                page.goto("https://app.gumroad.com/products", timeout=20000, wait_until="domcontentloaded")
                time.sleep(2)

            except Exception as e:
                print(f"    Error processing {product_id}: {e}")
                page.goto("https://app.gumroad.com/products", timeout=20000, wait_until="domcontentloaded")
                time.sleep(2)

        # After one full pass, check if any remain
        remaining = page.locator("a[href*='/products/'][href*='/edit']").count()
        print(f"\nAfter pass: {remaining} products remaining, {deleted} deleted so far")
        if remaining == 0:
            break
        # Safety: if no progress was made, stop to avoid infinite loop
        if deleted == 0:
            print("No products could be deleted automatically.")
            print("Please delete them manually at https://app.gumroad.com/products")
            break

    print(f"\n=== Done: deleted {deleted} products ===")
    print("Browser left open for review. Close it when done.")
    input("Press Enter to close...")
    ctx.close()
