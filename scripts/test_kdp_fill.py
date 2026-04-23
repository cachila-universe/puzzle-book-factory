"""Test KDP fill with a real book from review queue."""
import sys
import os
import time
import logging
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(message)s")

from src.dashboard.automation import AutomationEngine
from src.utils.helpers import load_settings

settings = load_settings()
engine = AutomationEngine(settings=settings, mode="manual")

# Use the first book in review queue
book_dir = "output/review_queue/cluster_nurses_v1/nurses_combo_0a8baf79"

# Test just KDP
print("Testing KDP fill...")
print("The browser will open, fill the form, and stay open.")
print("Close the browser window when done reviewing.")

result = engine.upload_single(book_dir, ["amazon_kdp"])
print(f"\nResult: {result}")

# Keep main thread alive while daemon threads run
import threading
while any(t.name.startswith("fill-") and t.is_alive() for t in threading.enumerate()):
    time.sleep(1)

print("All browser threads completed.")
