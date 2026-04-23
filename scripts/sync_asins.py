"""sync_asins.py — Automatically match your live KDP books to their ASINs.

How it works:
  1. Scans every metadata.json under output/ to build a book_id → title index.
  2. Opens your KDP Bookshelf in a visible browser (same saved session as uploads,
     so you won't need to log in again).
  3. Scrapes every book listed on the bookshelf — extracts title + ASIN from
     the "Promote and advertise" link URLs (most reliable ASIN source on KDP).
  4. Fuzzy-matches local titles against KDP titles.
  5. By default runs a dry-run — prints every proposed match but writes nothing.
  6. Re-run with --write to commit the ASINs to data/publish_log.json.

Usage:
    python scripts/sync_asins.py            # dry-run (safe, shows matches)
    python scripts/sync_asins.py --write    # write ASINs to publish_log.json

Requirements:
    pip install playwright
    playwright install chromium
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
PUBLISH_LOG = ROOT / "data" / "publish_log.json"
PROFILE_DIR = str(ROOT / "data" / "browser_profiles" / "amazon_kdp")
KDP_BOOKSHELF_URL = "https://kdp.amazon.com/en_US/bookshelf"

# ── Similarity ─────────────────────────────────────────────────────────────────

def _normalise(s: str) -> str:
    """Lower-case, strip punctuation/articles for comparison."""
    s = s.lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(the|a|an|for|of|and|with|in|to)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _token_overlap(a: str, b: str) -> float:
    """Return Jaccard similarity on word tokens (0.0–1.0)."""
    sa = set(_normalise(a).split())
    sb = set(_normalise(b).split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _best_match(
    local_title: str,
    kdp_books: List[Dict[str, str]],
    threshold: float = 0.35,
) -> Optional[Tuple[str, str, float]]:
    """Return (asin, kdp_title, score) for the best matching KDP book, or None."""
    best: Optional[Tuple[str, str, float]] = None
    for book in kdp_books:
        score = _token_overlap(local_title, book["title"])
        if score >= threshold:
            if best is None or score > best[2]:
                best = (book["asin"], book["title"], score)
    return best

# ── Local metadata index ───────────────────────────────────────────────────────

def build_local_index() -> Dict[str, Dict[str, str]]:
    """Scan output/ for metadata.json files and return book_id → {title, path}.

    Folder names end with an 8-char hex book_id, e.g.
      nurses_combo_64f50a30  →  book_id = "64f50a30"
    """
    index: Dict[str, Dict[str, str]] = {}
    for meta_path in OUTPUT_DIR.rglob("metadata.json"):
        folder_name = meta_path.parent.name
        # book_id is the last _-delimited segment if it is 8 hex chars
        parts = folder_name.rsplit("_", 1)
        book_id = parts[-1] if len(parts[-1]) == 8 and re.fullmatch(r"[0-9a-f]{8}", parts[-1]) else None
        if not book_id:
            continue
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
            title = data.get("title", "").strip()
            if title:
                index[book_id] = {"title": title, "path": str(meta_path)}
        except (json.JSONDecodeError, OSError):
            continue
    return index

# ── KDP Bookshelf scraper ──────────────────────────────────────────────────────

def scrape_kdp_bookshelf(headless: bool = False) -> List[Dict[str, str]]:
    """Open the KDP Bookshelf and return list of {asin, title} dicts.

    Three extraction methods tried in order (most to least reliable):
      A. "Promote and advertise" href URLs — always contain the ASIN
      B. data-asin attributes on row elements
      C. Regex scan for B0XXXXXXXXX pattern in page text
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[ERROR] Playwright not installed. Run: pip install playwright && playwright install chromium")
        sys.exit(1)

    Path(PROFILE_DIR).mkdir(parents=True, exist_ok=True)
    books: List[Dict[str, str]] = []

    with sync_playwright() as pw:
        print("[KDP] Opening browser (reusing saved session)…")
        browser = pw.chromium.launch_persistent_context(
            PROFILE_DIR,
            headless=headless,
            viewport={"width": 1280, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = browser.pages[0] if browser.pages else browser.new_page()

        print(f"[KDP] Navigating to {KDP_BOOKSHELF_URL}…")
        page.goto(KDP_BOOKSHELF_URL, wait_until="networkidle", timeout=45000)
        time.sleep(4)

        if "signin" in page.url.lower() or "ap/signin" in page.url.lower():
            print("[KDP] ⚠  Not logged in.")
            print("      Open the KDP bookshelf in your browser, sign in, then re-run this script.")
            browser.close()
            sys.exit(1)

        # Scroll to load lazy content (KDP bookshelf lazy-loads rows)
        for _ in range(5):
            page.keyboard.press("End")
            time.sleep(1)

        raw = page.evaluate(r"""() => {
            const books = [];
            const seen = new Set();

            // Method A: "Promote and advertise" links always carry the ASIN
            document.querySelectorAll('a[href*="promote-and-advertise"], a[href*="promoteanddiscount"], a[href*="/marketing/"]').forEach(a => {
                const m = a.href.match(/\/([A-Z0-9]{10})(?:\/|$|\?)/);
                if (!m) return;
                const asin = m[1];
                if (!asin.startsWith('B') && !asin.startsWith('0')) return;
                if (seen.has(asin)) return;
                // Walk up to the book row to get its title
                let row = a.closest('tr, [data-asin], .book-item, .title-row');
                let title = '';
                if (row) {
                    const titleEl = row.querySelector('.book-title, .title-text, td:first-child strong, td:first-child a');
                    title = titleEl ? titleEl.textContent.trim() : '';
                }
                // Fallback: look for nearest heading/strong text
                if (!title) {
                    let el = a.parentElement;
                    for (let i = 0; i < 6 && el; i++, el = el.parentElement) {
                        const h = el.querySelector('strong, b, h2, h3, .book-title');
                        if (h) { title = h.textContent.trim(); break; }
                    }
                }
                seen.add(asin);
                books.push({ asin, title, method: 'promote_link' });
            });

            // Method B: data-asin attributes
            document.querySelectorAll('[data-asin]').forEach(el => {
                const asin = el.getAttribute('data-asin');
                if (!asin || seen.has(asin)) return;
                const titleEl = el.querySelector('.book-title, td:first-child a, .title-text');
                const title = titleEl ? titleEl.textContent.trim() : '';
                seen.add(asin);
                books.push({ asin, title, method: 'data_asin' });
            });

            // Method C: regex over full page text (last resort — no title)
            if (!books.length) {
                const asinRe = /\b(B0[A-Z0-9]{8})\b/g;
                let m;
                while ((m = asinRe.exec(document.body.innerText)) !== null) {
                    if (!seen.has(m[1])) {
                        seen.add(m[1]);
                        books.push({ asin: m[1], title: '', method: 'regex' });
                    }
                }
            }

            return books;
        }""")

        browser.close()

    # Deduplicate: if same ASIN appears via multiple methods, keep the one with a title
    asin_to_best: Dict[str, Dict[str, str]] = {}
    for b in (raw or []):
        asin = b.get("asin", "")
        if not asin:
            continue
        existing = asin_to_best.get(asin)
        if existing is None or (not existing["title"] and b.get("title")):
            asin_to_best[asin] = {"asin": asin, "title": b.get("title", "")}

    books = list(asin_to_best.values())
    print(f"[KDP] Found {len(books)} books on bookshelf.")
    return books

# ── Publish log helpers ────────────────────────────────────────────────────────

def load_publish_log() -> Dict:
    if not PUBLISH_LOG.exists():
        print(f"[ERROR] {PUBLISH_LOG} not found.")
        sys.exit(1)
    return json.loads(PUBLISH_LOG.read_text(encoding="utf-8"))


def save_publish_log(data: Dict) -> None:
    PUBLISH_LOG.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

# ── Main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Sync ASINs from KDP Bookshelf → publish_log.json")
    parser.add_argument("--write", action="store_true", help="Write ASINs to publish_log.json (default is dry-run)")
    parser.add_argument("--headless", action="store_true", help="Run browser headless (no visible window)")
    parser.add_argument("--threshold", type=float, default=0.35, help="Minimum fuzzy-match score 0.0–1.0 (default 0.35)")
    args = parser.parse_args()

    print("=" * 60)
    print("  ASIN Sync — KDP Bookshelf → publish_log.json")
    print(f"  Mode: {'WRITE' if args.write else 'DRY-RUN (pass --write to save)'}")
    print("=" * 60)

    # Step 1: Build local metadata index
    print("\n[1/4] Scanning output/ for metadata.json files…")
    local_index = build_local_index()
    print(f"      Found {len(local_index)} books with metadata.")

    # Step 2: Load publish log
    print("\n[2/4] Loading publish_log.json…")
    log_data = load_publish_log()
    publishes = log_data.get("publishes", [])
    missing_asin = [p for p in publishes if not p.get("asin", "").strip()]
    print(f"      Total entries: {len(publishes)}")
    print(f"      Missing ASIN:  {len(missing_asin)}")

    already_have = [p for p in publishes if p.get("asin", "").strip()]
    if already_have:
        print(f"      Already have ASIN: {len(already_have)} (will skip)")

    # Step 3: Scrape KDP bookshelf
    print("\n[3/4] Scraping KDP Bookshelf…")
    kdp_books = scrape_kdp_bookshelf(headless=args.headless)

    if not kdp_books:
        print("[WARN] No books found on KDP Bookshelf. Exiting.")
        sys.exit(0)

    # Step 4: Match and report
    print("\n[4/4] Matching local books to KDP listings…\n")

    matched: List[Tuple[str, str, str, float]] = []   # (book_id, local_title, asin, score)
    unmatched_no_meta: List[str] = []                  # book_ids with no metadata.json
    unmatched_no_title: List[str] = []                 # KDP titles matched nothing
    unmatched_low_score: List[Tuple[str, str]] = []    # (book_id, local_title)

    for entry in missing_asin:
        book_id = entry.get("book_id", "")
        meta = local_index.get(book_id)
        if not meta:
            unmatched_no_meta.append(book_id)
            continue

        local_title = meta["title"]
        result = _best_match(local_title, kdp_books, threshold=args.threshold)
        if result:
            asin, kdp_title, score = result
            matched.append((book_id, local_title, asin, score))
        else:
            unmatched_low_score.append((book_id, local_title))

    # Print results
    print(f"  {'BOOK ID':10}  {'SCORE':6}  {'ASIN':12}  LOCAL TITLE  →  KDP TITLE")
    print("  " + "-" * 90)
    for book_id, local_title, asin, score in sorted(matched, key=lambda x: -x[3]):
        kdp_title = next((b["title"] for b in kdp_books if b["asin"] == asin), "?")
        flag = "  ✓" if score >= 0.5 else "  ~"  # ~ = lower confidence
        print(f"  {book_id:10}  {score:.2f}   {asin:12}  {local_title[:35]:35} → {kdp_title[:35]}{flag}")

    print(f"\n  Matched:            {len(matched)}")
    print(f"  No metadata.json:   {len(unmatched_no_meta)}")
    print(f"  Score too low:      {len(unmatched_low_score)}")

    if unmatched_low_score:
        print("\n  Books that couldn't be matched (no close title on KDP bookshelf):")
        for book_id, title in unmatched_low_score[:20]:
            print(f"    {book_id}  {title}")
        if len(unmatched_low_score) > 20:
            print(f"    … and {len(unmatched_low_score) - 20} more")

    # Step 5: Write (if --write passed)
    if args.write:
        if not matched:
            print("\n[WRITE] Nothing to write.")
            return
        print(f"\n[WRITE] Writing {len(matched)} ASINs to publish_log.json…")
        # Build a quick lookup: book_id → asin for matched
        asin_lookup = {book_id: asin for book_id, _, asin, _ in matched}
        updated = 0
        for entry in log_data.get("publishes", []):
            bid = entry.get("book_id", "")
            if bid in asin_lookup and not entry.get("asin", "").strip():
                entry["asin"] = asin_lookup[bid]
                updated += 1
        save_publish_log(log_data)
        print(f"[WRITE] Done — {updated} entries updated in {PUBLISH_LOG}")
    else:
        print("\n[DRY-RUN] No changes written. Re-run with --write to save.")
        if matched:
            print("         Command: python scripts/sync_asins.py --write")


if __name__ == "__main__":
    main()
