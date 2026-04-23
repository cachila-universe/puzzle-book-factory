"""KDP Reports scraper — fetches sales data from the KDP Reports dashboard.

Uses the same Playwright browser profile that the upload automation uses,
so login sessions are shared. No extra authentication needed.

Scraped data:
  - Book title, ASIN
  - Units sold (by date range)
  - Royalties earned
  - KENP pages read (Kindle Unlimited)
  - Sales rank (via product detail page)
"""

import datetime
import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# New dedicated reports portal (launched 2024) — cleaner tables, proper CSV export.
# The legacy URL (kdp.amazon.com/en_US/reports) still works but shows less data.
KDP_REPORTS_URL = "https://kdpreports.amazon.com/dashboard"
KDP_REPORTS_URL_LEGACY = "https://kdp.amazon.com/en_US/reports"
KDP_BOOKSHELF_URL = "https://kdp.amazon.com/en_US/bookshelf"


PROFILE_DIR = str(Path(__file__).parents[2] / "data" / "browser_profiles" / "amazon_kdp")


def fetch_bsr_for_asin(asin: str) -> Optional[int]:
    """Fetch the Best Sellers Rank for a single ASIN using Playwright.

    Delegates to fetch_bsr_bulk() so the caller doesn't have to manage
    a browser session.  Use fetch_bsr_bulk() directly when fetching many
    ASINs to avoid opening a new browser for every book.
    """
    result = fetch_bsr_bulk([asin])
    return result.get(asin)


def fetch_bsr_bulk(
    asins: List[str],
    headless: bool = True,
    progress_cb=None,
) -> Dict[str, Optional[int]]:
    """Open ONE Playwright browser session and fetch BSR for all given ASINs.

    Amazon blocks raw HTTP requests with a bot-detection page (~5 KB response).
    A real browser session (using the shared KDP profile so we appear logged-in)
    reliably returns the full product page.

    Args:
        asins: List of 10-char Amazon ASINs to look up.
        headless: Hide the browser window (default True).
        progress_cb: Optional callable(current, total, asin) for progress reporting.

    Returns:
        Dict mapping each ASIN to its BSR (int) or None if not found.
    """
    import re
    results: Dict[str, Optional[int]] = {a: None for a in asins}
    if not asins:
        return results

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("[BSR] Playwright not installed — run: pip install playwright && playwright install chromium")
        return results

    Path(PROFILE_DIR).mkdir(parents=True, exist_ok=True)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch_persistent_context(
                PROFILE_DIR,
                headless=headless,
                viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = browser.pages[0] if browser.pages else browser.new_page()

            for i, asin in enumerate(asins):
                if progress_cb:
                    progress_cb(i + 1, len(asins), asin)
                try:
                    page.goto(
                        f"https://www.amazon.com/dp/{asin}",
                        wait_until="domcontentloaded",
                        timeout=25_000,
                    )
                    # Scroll down gradually to trigger Amazon's lazy-loaded
                    # product detail sections (BSR lives there).
                    for scroll_y in [600, 1200, 2000, 3000, 4000]:
                        page.evaluate(f"window.scrollTo(0, {scroll_y})")
                        time.sleep(0.3)
                    time.sleep(2)

                    # Extract BSR from the page.
                    # Amazon embeds it in several possible containers:
                    #   #detailBullets_feature_div  → "Amazon Best Sellers Rank:\n#1,234 in Books"
                    #   #productDetails_db_sections → table row  "Best Sellers Rank  #1,234 in..."
                    #   body text fallback
                    text = ""
                    for sel in [
                        "#detailBullets_feature_div",
                        "#productDetails_detailBullets_sections1",
                        "#productDetails_db_sections",
                        "#productDetails_detailBullets_sections",
                        "#centerCol",
                    ]:
                        try:
                            el = page.query_selector(sel)
                            if el:
                                candidate = el.inner_text()
                                if "Best Sellers Rank" in candidate or "#" in candidate:
                                    text = candidate
                                    break
                        except Exception:
                            continue

                    if not text:
                        text = page.inner_text("body") or ""

                    # Match "#1,234,567" rank patterns
                    matches = re.findall(r"#([\d,]+)", text)
                    if matches:
                        ranks = [int(m.replace(",", "")) for m in matches
                                 if int(m.replace(",", "")) > 0]
                        if ranks:
                            bsr = min(ranks)
                            results[asin] = bsr
                            logger.info(f"[BSR] {asin} → #{bsr:,}")
                        else:
                            logger.info(f"[BSR] {asin} → no valid rank in page")
                    else:
                        if "Best Sellers Rank" in text:
                            logger.info(f"[BSR] {asin} → section present but rank not parseable")
                        else:
                            logger.info(f"[BSR] {asin} → no rank (book likely has no sales yet)")

                except Exception as exc:
                    logger.warning(f"[BSR] Failed for {asin}: {exc}")

                # Polite delay between requests
                if i < len(asins) - 1:
                    time.sleep(1.5)

            browser.close()

    except Exception as exc:
        logger.error(f"[BSR] Browser session failed: {exc}")

    return results


def fetch_kdp_sales(
    settings: Dict[str, Any],
    days: int = 30,
    headless: bool = False,
) -> List[Dict[str, Any]]:
    """Scrape KDP Reports for recent sales data.

    Args:
        settings: Full settings dict (reads browser profile path).
        days: Number of days of history to fetch.
        headless: Run browser hidden (True) or visible (False).

    Returns:
        List of normalized sale dicts for SalesTracker.bulk_record().
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("[KDP] Playwright not installed — run: pip install playwright && playwright install chromium")
        return []

    profile_dir = str(Path("data/browser_profiles/amazon_kdp").resolve())
    Path(profile_dir).mkdir(parents=True, exist_ok=True)

    sales: List[Dict[str, Any]] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch_persistent_context(
                profile_dir,
                headless=headless,
                viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = browser.pages[0] if browser.pages else browser.new_page()

            # Navigate to the KDP Reports portal (kdpreports.amazon.com/dashboard)
            logger.info("[KDP] Navigating to kdpreports.amazon.com/dashboard…")
            page.goto(KDP_REPORTS_URL, wait_until="domcontentloaded", timeout=30000)
            time.sleep(3)

            # Check for redirect to sign-in (not logged in)
            if "signin" in page.url.lower() or "ap/signin" in page.url.lower():
                logger.warning("[KDP] Not logged in to kdpreports — falling back to legacy reports URL")
                page.goto(KDP_REPORTS_URL_LEGACY, wait_until="networkidle", timeout=30000)
                time.sleep(3)
                if "signin" in page.url.lower() or "ap/signin" in page.url.lower():
                    logger.error("[KDP] Not logged in to either reports URL — log in via Platforms page first")
                    browser.close()
                    return []

            # Try to extract sales data from the reports table
            sales = _scrape_reports_table(page, days)

            # Also try to get ASIN mapping from bookshelf
            asin_map = _scrape_bookshelf_asins(page)

            # Enrich sales with ASINs
            for s in sales:
                title = s.get("product_name", "").lower()
                for asin, info in asin_map.items():
                    if info.get("title", "").lower() in title or title in info.get("title", "").lower():
                        s["extra"] = s.get("extra", {})
                        s["extra"]["asin"] = asin
                        break

            browser.close()

    except Exception as exc:
        logger.error(f"[KDP] Scraping failed: {exc}")

    logger.info(f"[KDP] Fetched {len(sales)} sales records")
    return sales


def _scrape_reports_table(page: Any, days: int) -> List[Dict[str, Any]]:
    """Extract sales data from KDP Reports page."""
    sales: List[Dict[str, Any]] = []

    try:
        # kdpreports.amazon.com uses React — wait for the data table to render.
        # The dashboard summary card selector works for both the new and legacy pages.
        page.wait_for_selector(
            "[data-testid='report-table'], #report-table, .report-table, table",
            timeout=15000,
        )
        time.sleep(2)

        # Try to set date range to last N days
        _set_date_range(page, days)
        time.sleep(3)

        # kdpreports.amazon.com exposes summary rows in React-rendered divs as well as
        # a classic <table>.  We try the summary card approach first (new portal), then
        # fall back to the generic table scrape used by the legacy page.
        raw = page.evaluate("""() => {
            // ── New portal (kdpreports.amazon.com) ──────────────────────────────
            // Title rows live inside a grid with data-testid="title-row" or
            // inside table rows with specific column order:
            //   Title | ASIN | Marketplace | Units Ordered | Units Refunded | Net Units | KENP | Royalty
            const newRows = document.querySelectorAll('[data-testid="title-row"]');
            if (newRows.length) {
                const results = [];
                newRows.forEach(row => {
                    const cells = Array.from(row.querySelectorAll('[data-testid], td, [class*="cell"]'));
                    const texts = cells.map(c => c.textContent.trim()).filter(Boolean);
                    if (texts.length >= 3) results.push(texts);
                });
                if (results.length) return results;
            }
            // ── Generic table fallback (legacy page + new portal table view) ──
            const rows = [];
            const tables = document.querySelectorAll('table');
            for (const table of tables) {
                for (const tr of table.querySelectorAll('tbody tr')) {
                    const cells = Array.from(tr.querySelectorAll('td'));
                    if (cells.length >= 3) {
                        rows.push(cells.map(c => c.textContent.trim()));
                    }
                }
            }
            return rows;
        }""")

        for row in (raw or []):
            if len(row) < 3:
                continue
            # Column order (new portal):  Title | ASIN | Marketplace | Units Ordered | … | Royalty
            # Column order (legacy page): Title | Marketplace | Units Ordered | … | Royalty
            # Detect new-portal layout by checking if row[1] looks like a B0 ASIN.
            import re as _re
            if _re.match(r'^B0[A-Z0-9]{8}$', row[1] if len(row) > 1 else ""):
                # New portal layout
                title   = row[0]
                asin_in_row = row[1]
                units   = _parse_int(row[3] if len(row) > 3 else "0")   # Units Ordered
                royalty = _parse_float(row[-1])
            else:
                # Legacy layout
                title   = row[0]
                asin_in_row = ""
                units   = _parse_int(row[2] if len(row) > 2 else "0")
                royalty = _parse_float(row[-1])

            if not title or title.lower() in ("total", ""):
                continue

            if units > 0 or royalty > 0:
                extra: Dict[str, Any] = {"source": "kdp_reports", "period_days": days}
                if asin_in_row:
                    extra["asin"] = asin_in_row
                sales.append({
                    "product_name": title,
                    "sale_date": datetime.date.today().isoformat(),
                    "revenue": royalty,
                    "currency": "USD",
                    "quantity": units,
                    "niche": _guess_niche(title),
                    "puzzle_type": _guess_type(title),
                    "extra": extra,
                })

    except Exception as exc:
        logger.warning(f"[KDP] Table extraction failed: {exc}")

        # Fallback: try to get summary numbers from the page
        try:
            summary = page.evaluate("""() => {
                const text = document.body.innerText;
                const royaltyMatch = text.match(/Total[^$]*\\$([\\d,.]+)/i);
                const unitsMatch = text.match(/Units[^\\d]*(\\d+)/i);
                return {
                    royalty: royaltyMatch ? royaltyMatch[1] : '0',
                    units: unitsMatch ? unitsMatch[1] : '0',
                };
            }""")
            if summary:
                royalty = _parse_float(summary.get("royalty", "0"))
                units = _parse_int(summary.get("units", "0"))
                if royalty > 0 or units > 0:
                    sales.append({
                        "product_name": "KDP Total (aggregate)",
                        "sale_date": datetime.date.today().isoformat(),
                        "revenue": royalty,
                        "currency": "USD",
                        "quantity": units,
                        "niche": "",
                        "puzzle_type": "",
                        "extra": {"source": "kdp_summary", "period_days": days},
                    })
        except Exception:
            pass

    return sales


def _set_date_range(page: Any, days: int) -> None:
    """Try to set the report date range."""
    try:
        # Look for date range selectors
        page.evaluate(f"""() => {{
            // Try dropdown for "Last 30 days" or "Last 90 days"
            const selects = document.querySelectorAll('select');
            for (const sel of selects) {{
                for (const opt of sel.options) {{
                    const t = opt.textContent.toLowerCase();
                    if ({days} <= 30 && (t.includes('last 30') || t.includes('prior 30'))) {{
                        sel.value = opt.value;
                        sel.dispatchEvent(new Event('change', {{bubbles: true}}));
                        return;
                    }}
                    if ({days} <= 90 && (t.includes('last 90') || t.includes('prior 90'))) {{
                        sel.value = opt.value;
                        sel.dispatchEvent(new Event('change', {{bubbles: true}}));
                        return;
                    }}
                }}
            }}
        }}""")
    except Exception:
        pass


def _scrape_bookshelf_asins(page: Any) -> Dict[str, Dict[str, str]]:
    """Navigate to bookshelf and extract ASIN → title mapping."""
    asin_map: Dict[str, Dict[str, str]] = {}
    try:
        page.goto(KDP_BOOKSHELF_URL, wait_until="networkidle", timeout=30000)
        time.sleep(3)

        raw = page.evaluate("""() => {
            const books = [];
            // KDP bookshelf shows books in expandable rows
            const rows = document.querySelectorAll('[data-asin], tr[id*="title"]');
            for (const r of rows) {
                const asin = r.getAttribute('data-asin') || '';
                const titleEl = r.querySelector('.book-title, td:first-child a, .title-text');
                const title = titleEl ? titleEl.textContent.trim() : '';
                if (asin && title) {
                    books.push({asin, title});
                }
            }
            // Fallback: scan page text for ASINs (B0 prefix, 10 chars)
            if (!books.length) {
                const text = document.body.innerText;
                const asinPattern = /\\b(B0[A-Z0-9]{8})\\b/g;
                let m;
                while ((m = asinPattern.exec(text)) !== null) {
                    books.push({asin: m[1], title: ''});
                }
            }
            return books;
        }""")

        for b in (raw or []):
            if b.get("asin"):
                asin_map[b["asin"]] = {"title": b.get("title", "")}

    except Exception as exc:
        logger.warning(f"[KDP] Bookshelf scrape failed: {exc}")

    return asin_map


def _parse_float(s: str) -> float:
    try:
        return float(s.replace(",", "").replace("$", "").replace("£", "").replace("€", "").strip())
    except (ValueError, AttributeError):
        return 0.0


def _parse_int(s: str) -> int:
    try:
        return int(s.replace(",", "").strip())
    except (ValueError, AttributeError):
        return 0


def _guess_niche(title: str) -> str:
    """Try to extract niche from book title."""
    title_l = title.lower()
    niches = ["nurses", "teachers", "dog", "cat", "garden", "senior", "retire",
              "fishing", "golf", "yoga", "travel", "camp", "cook", "bird",
              "horse", "music", "soccer", "basketball", "baseball"]
    for n in niches:
        if n in title_l:
            return n
    return ""


def _guess_type(title: str) -> str:
    """Try to extract puzzle type from book title."""
    title_l = title.lower()
    for pt in ["word search", "sudoku", "crossword", "maze"]:
        if pt in title_l:
            return pt.replace(" ", "_")
    return ""
