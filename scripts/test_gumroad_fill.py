"""Test Gumroad fill with a real book from review queue."""
import sys
import os
import time
import logging
import threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(message)s")

from src.dashboard.automation import AutomationEngine
from src.utils.helpers import load_settings

settings = load_settings()
engine = AutomationEngine(settings=settings, mode="manual")

book_dir = "output/review_queue/cluster_nurses_v1/nurses_combo_0a8baf79"

print("Testing Gumroad fill...")
print("The browser will open, fill the form, and stay open.")
print("Close the browser window when done reviewing.")

result = engine.upload_single(book_dir, ["gumroad"])
print(f"\nResult: {result}")

while any(t.name.startswith("fill-") and t.is_alive() for t in threading.enumerate()):
    time.sleep(1)

print("All browser threads completed.")
