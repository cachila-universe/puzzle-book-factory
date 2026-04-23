"""Test Gumroad Phase 2+3 fill against an EXISTING product.

Usage:
    .venv/bin/python scripts/test_gumroad_edit_only.py <product_id>

If no product_id is given, opens the products list so you can copy one.
This skips Phase 1 (product creation) entirely — useful when the daily
create limit has been reached.
"""
import sys
import os
import time
import logging

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

from pathlib import Path
from playwright.sync_api import sync_playwright
from src.utils.helpers import load_settings
from src.dashboard.automation import AutomationEngine

PROFILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "browser_profiles", "gumroad",
)

BOOK_DIR = "output/review_queue/cluster_nurses_v1/nurses_combo_0a8baf79"

settings = load_settings()
engine = AutomationEngine(settings=settings, mode="manual")

# Read the metadata the same way _fill_gumroad does
meta = engine._read_metadata(BOOK_DIR)
author = settings.get("author_name", "K. Publishing")
mod = "Meta"  # macOS

cover_png = Path(meta["cover_pdf"]).parent / "cover.png"
interior_pdf = Path(meta["interior_pdf"])

print(f"Book: {meta['title']}")
print(f"Price: ${meta.get('digital_price', '?')}")
print(f"Interior PDF exists: {interior_pdf.exists()}")
print(f"Cover PNG exists: {cover_png.exists()}")

product_id = sys.argv[1] if len(sys.argv) > 1 else None

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        PROFILE, headless=False, channel="chromium",
        args=["--disable-blink-features=AutomationControlled"],
        slow_mo=0,
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    if not product_id:
        # Show products list so user can pick an ID
        page.goto("https://app.gumroad.com/products", timeout=30000, wait_until="domcontentloaded")
        time.sleep(2)
        links = page.locator("a[href*='/products/'][href*='/edit']").all()
        if links:
            print("\nExisting products:")
            for lnk in links:
                href = lnk.get_attribute("href") or ""
                title = (lnk.text_content() or "").strip()[:60]
                print(f"  {href}  —  {title}")
            print("\nRe-run with: .venv/bin/python scripts/test_gumroad_edit_only.py <product_id>")
        else:
            print("No products found on the dashboard.")
        input("Press Enter to close...")
        ctx.close()
        sys.exit(0)

    edit_url = f"https://app.gumroad.com/products/{product_id}/edit"
    print(f"\nNavigating directly to edit page: {edit_url}")
    page.goto(edit_url, timeout=30000, wait_until="domcontentloaded")
    time.sleep(3)

    print(f"Current URL: {page.url}")
    if "login" in page.url or "sign_in" in page.url:
        print("Not logged in — aborting")
        ctx.close()
        sys.exit(1)

    # ── Phase 2: Description ──────────────────────────────────────────
    print("\n[Phase 2] Filling description...")
    try:
        desc_editor = page.locator(
            "div[aria-label='Description'][contenteditable='true'], "
            "div.tiptap.ProseMirror[contenteditable='true']"
        ).first
        desc_editor.wait_for(state="visible", timeout=8000)
        engine._paste_into_rich_editor(page, desc_editor, meta["description"].strip())
        print("  ✓ Description filled")
    except Exception as e:
        print(f"  ✗ Description failed: {e}")

    # ── Cover image ───────────────────────────────────────────────────
    if cover_png.exists():
        print("[Phase 2] Uploading cover image...")
        try:
            cover_section = page.locator("section:has(h2:text('Cover'))")
            cover_btn = cover_section.locator("button:has-text('Upload')").first
            if cover_btn.count():
                cover_btn.click()
                time.sleep(2)
                cover_file = cover_section.locator("input[type='file'][accept*='jpeg']").first
                if cover_file.count():
                    cover_file.set_input_files(str(cover_png))
                    time.sleep(5)
                    print("  ✓ Cover uploaded")
                else:
                    print("  ✗ Cover file input not found after button click")
            else:
                # Try file chooser approach
                with page.expect_file_chooser(timeout=5000) as fc_info:
                    cover_section.locator("button").first.click()
                file_chooser = fc_info.value
                file_chooser.set_files(str(cover_png))
                time.sleep(5)
                print("  ✓ Cover uploaded via file chooser")
        except Exception as e:
            print(f"  ✗ Cover upload failed: {e}")

    # ── Thumbnail ─────────────────────────────────────────────────────
    if cover_png.exists():
        print("[Phase 2] Uploading thumbnail...")
        try:
            thumb_section = page.locator("section:has(h2:text('Thumbnail'))")
            if thumb_section.count():
                thumb_inp = thumb_section.locator("input[type='file'][accept*='jpeg']").first
                if thumb_inp.count():
                    thumb_inp.set_input_files(str(cover_png))
                    time.sleep(3)
                    print("  ✓ Thumbnail uploaded")
                else:
                    print("  ✗ Thumbnail file input not found")
        except Exception as e:
            print(f"  ✗ Thumbnail failed: {e}")

    # ── Call to action ────────────────────────────────────────────────
    print("[Phase 2] Setting call to action...")
    try:
        cta_select = page.locator("fieldset:has(label:text('Call to action')) select").first
        if cta_select.count():
            cta_select.select_option("buy_this_prompt")
            print("  ✓ CTA set to 'Buy this'")
        else:
            print("  - CTA select not found (may not be present)")
    except Exception as e:
        print(f"  ✗ CTA failed: {e}")

    # ── Summary ───────────────────────────────────────────────────────
    print("[Phase 2] Filling summary...")
    try:
        summary_inp = page.locator("input[placeholder=\"You'll get...\"]").first
        if summary_inp.count():
            summary_text = meta.get("subtitle") or meta["title"]
            if meta.get("keywords"):
                kw_preview = ", ".join(meta["keywords"][:3])
                summary_text = f"{summary_text} — includes {kw_preview}"
            summary_inp.fill(summary_text[:250])
            print(f"  ✓ Summary: {summary_text[:60]}")
        else:
            print("  - Summary input not found")
    except Exception as e:
        print(f"  ✗ Summary failed: {e}")

    # ── Additional details ────────────────────────────────────────────
    print("[Phase 2] Adding additional details...")
    try:
        add_btn = page.locator(
            "fieldset:has(legend:text('Additional details')) button:has-text('Add detail')"
        ).first
        if add_btn.count():
            details = [
                ("Format", "Printable PDF eBook"),
                ("Author", author),
                ("Topics", ", ".join((meta.get("keywords") or [])[:5])),
                ("AI Disclosure", meta.get("disclosure", "AI-assisted content")),
            ]
            for detail_name, detail_val in details[:4]:
                try:
                    add_btn.click()
                    time.sleep(1)
                    name_inputs = page.locator(
                        "fieldset:has(legend:text('Additional details')) input"
                    )
                    count = name_inputs.count()
                    if count >= 2:
                        name_inputs.nth(count - 2).fill(detail_name)
                        name_inputs.nth(count - 1).fill(detail_val[:250])
                except Exception:
                    break
            print(f"  ✓ Added {len(details)} detail rows")
        else:
            print("  - 'Add detail' button not found")
    except Exception as e:
        print(f"  ✗ Additional details failed: {e}")

    # ── Save ──────────────────────────────────────────────────────────
    print("[Phase 2] Saving...")
    try:
        save_btn = page.locator(
            "button:has-text('Save'), button[type='submit']:has-text('Save')"
        ).first
        if save_btn.count() and save_btn.is_visible():
            save_btn.click()
            print("  ✓ Clicked Save button")
            time.sleep(3)
    except Exception:
        pass
    time.sleep(5)

    # ── Phase 3: Content tab ──────────────────────────────────────────
    content_url = edit_url.rstrip("/edit") + "/edit/content"
    # Normalise: handle both /products/id/edit and /products/id/edit/ forms
    if not content_url.endswith("/content"):
        content_url = f"https://app.gumroad.com/products/{product_id}/edit/content"
    print(f"\n[Phase 3] Navigating to content tab: {content_url}")
    page.goto(content_url, timeout=30000, wait_until="domcontentloaded")
    time.sleep(4)

    files_to_upload = []
    if interior_pdf.exists():
        files_to_upload.append(str(interior_pdf))
    if cover_png.exists():
        files_to_upload.append(str(cover_png))
    cover_pdf = Path(meta["cover_pdf"])
    if cover_pdf.exists():
        files_to_upload.append(str(cover_pdf))

    print(f"  Files to upload: {[os.path.basename(f) for f in files_to_upload]}")

    if files_to_upload:
        try:
            # Try direct file input first
            file_inp = page.locator("input[type='file'][name='file']").first
            if file_inp.count():
                file_inp.set_input_files(files_to_upload)
                time.sleep(8)
                print("  ✓ Files uploaded via file input")
            else:
                # Try "Upload files" button with file chooser
                upload_btn = page.locator(
                    "button:has-text('Upload files'), button:has-text('Upload your files')"
                ).first
                if upload_btn.count():
                    with page.expect_file_chooser(timeout=8000) as fc_info:
                        upload_btn.click()
                    fc_info.value.set_files(files_to_upload)
                    time.sleep(8)
                    print("  ✓ Files uploaded via file chooser")
                else:
                    print("  ✗ No file input or upload button found on content tab")
        except Exception as e:
            print(f"  ✗ Content upload failed: {e}")

    # ── Navigate back to edit and highlight ──────────────────────────
    print(f"\nNavigating back to edit page for review...")
    page.goto(edit_url, timeout=20000, wait_until="domcontentloaded")
    time.sleep(2)

    # Inject a "ready to publish" banner
    page.evaluate("""
        (function(){
            var b=document.createElement('div');
            b.style.cssText='position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#27ae60;color:#fff;padding:14px 18px;text-align:center;font-family:sans-serif;font-size:15px;font-weight:bold;';
            b.textContent='✅ Automation complete — review the product and click Publish when ready.';
            document.body.prepend(b);
        })();
    """)

    print("\n=== Fill complete. Browser left open for review. ===")
    print("Review the product, then close the browser window.")
    input("Press Enter to close the browser...")
    ctx.close()
