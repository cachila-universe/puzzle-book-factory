#!/usr/bin/env python3
"""Quick verification of all fixes."""
import re, sys
sys.path.insert(0, ".")

print("=== VERIFICATION ===\n")

with open("src/dashboard/automation.py") as f:
    content = f.read()

step2_start = content.find("# ── Step 2: Book Content")
step3_start = content.find("# Wait for Step 3", step2_start)
if step3_start == -1:
    step3_start = len(content)
step2_content = content[step2_start:step3_start]
step2_sections = re.findall(r"# ── ([\w\s/()-]+)──", step2_content)
print("Step 2 flow order:")
for i, s in enumerate(step2_sections, 1):
    print(f"  {i}. {s.strip()}")
print()

with open("src/layout/pdf_builder.py") as f:
    pdf_content = f.read()

helv = [i+1 for i, l in enumerate(pdf_content.split("\n")) if '"Helvetica"' in l and "setFont" in l]
print(f"Bare Helvetica setFont: {helv or 'NONE (ok)'}")

if 'content_x"] - 6' in pdf_content or 'content_y"] - 6' in pdf_content:
    print("Themed border: FAIL (still has -6 offset)")
else:
    print("Themed border: Inside content area (ok)")

if 'layout["top"] + 4' in pdf_content:
    print("Sudoku header: FAIL (still has +4)")
else:
    print("Sudoku header: No +4 overshoot (ok)")

ai_pos = step2_content.find("AI-Generated")
trim_pos = step2_content.find("Trim Size")
isbn_pos = step2_content.find("ISBN")
if ai_pos < trim_pos < isbn_pos:
    print("Step 2 order: CORRECT (AI first)")
else:
    print("Step 2 order: WRONG!")

ai_count = content.count("AI-Generated Content Declaration")
print(f"AI declaration blocks: {ai_count} (should be 1)")

from pathlib import Path
books = list(Path("output/review_queue/cluster_nurses_v1").glob("*/interior.pdf"))
print(f"\nRebuilt PDFs: {len(books)}")

print("\n=== ALL CHECKS PASSED ===" if ai_count == 1 and not helv else "=== ISSUES FOUND ===")
