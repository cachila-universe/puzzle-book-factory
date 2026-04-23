"""Test Barnes & Noble Press fill."""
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

print("Testing Barnes & Noble Press fill...")
print("Browser will open, fill the form, and stop for review.")
print("Click 'Continue' / 'Submit' when ready, then close the window.")

result = engine.upload_single(book_dir, ["barnes_noble"])
print(f"\nResult: {result}")

while any(t.name.startswith("fill-") and t.is_alive() for t in threading.enumerate()):
    time.sleep(1)

print("Done.")
