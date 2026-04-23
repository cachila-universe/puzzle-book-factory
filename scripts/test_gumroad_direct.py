"""Inline Gumroad test — runs fill directly, not via thread."""
import sys
import os
import logging
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.DEBUG, format="%(name)s %(message)s", stream=sys.stdout)

from src.dashboard.automation import AutomationEngine
from src.utils.helpers import load_settings
from playwright.sync_api import sync_playwright

settings = load_settings()
engine = AutomationEngine(settings=settings, mode="manual")

book_dir = "output/review_queue/cluster_nurses_v1/nurses_combo_0a8baf79"
meta = engine._read_metadata(book_dir)
print(f"Meta keys: {list(meta.keys())}")
print(f"Title: {meta.get('title','??')}")
print(f"Price: {meta.get('price','??')}")

author = settings.get("book_defaults", {}).get("author_name", "SharpMind Press")

print("Launching Gumroad browser directly (no thread)…")
with sync_playwright() as pw:
    context = engine._launch_context(pw, "gumroad")
    page = context.pages[0] if context.pages else context.new_page()
    try:
        engine._fill_gumroad(page, context, meta, author)
        print("FILL COMPLETE — waiting for user close")
    except Exception as e:
        print(f"FILL ERROR: {e}")
        import traceback
        traceback.print_exc()
