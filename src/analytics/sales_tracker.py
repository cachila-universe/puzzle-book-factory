"""Sales tracker — fetches and aggregates sales data from all platforms.

Supports:
  - Gumroad (REST API)
  - KDP (Playwright scraper)
  - Payhip (Playwright scraper)

Data is stored in data/sales_data.json alongside the existing publish_log.json.
"""

import datetime
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

logger = logging.getLogger(__name__)

SALES_FILE = Path("data/sales_data.json")


class SalesTracker:
    """Unified sales data aggregator across platforms."""

    def __init__(self, timezone: str = "America/Edmonton") -> None:
        self._tz = ZoneInfo(timezone)

    # ── Persistence ──────────────────────────────────────────────────

    def _load(self) -> Dict[str, Any]:
        if SALES_FILE.exists():
            try:
                return json.loads(SALES_FILE.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass
        return {"sales": [], "last_refresh": {}, "totals": {}}

    def _save(self, data: Dict[str, Any]) -> None:
        SALES_FILE.parent.mkdir(parents=True, exist_ok=True)
        SALES_FILE.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")

    # ── Record sales ─────────────────────────────────────────────────

    def record_sale(
        self,
        platform: str,
        product_name: str,
        sale_date: str,
        revenue: float,
        currency: str = "USD",
        quantity: int = 1,
        book_id: str = "",
        niche: str = "",
        puzzle_type: str = "",
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Record a single sale event."""
        data = self._load()
        entry = {
            "platform": platform,
            "product_name": product_name,
            "sale_date": sale_date,
            "revenue": revenue,
            "currency": currency,
            "quantity": quantity,
            "book_id": book_id,
            "niche": niche,
            "puzzle_type": puzzle_type,
            "recorded_at": datetime.datetime.now(self._tz).isoformat(),
        }
        if extra:
            entry["extra"] = extra

        # De-duplicate by platform + product + date + revenue
        key = (platform, product_name, sale_date, revenue)
        existing_keys = {
            (s["platform"], s["product_name"], s["sale_date"], s["revenue"])
            for s in data["sales"]
        }
        if key not in existing_keys:
            data["sales"].append(entry)
            self._save(data)

    def bulk_record(self, sales: List[Dict[str, Any]], platform: str) -> int:
        """Record multiple sales, de-duplicating. Returns count of new records."""
        data = self._load()
        existing_keys = {
            (s["platform"], s["product_name"], s["sale_date"], s.get("revenue", 0))
            for s in data["sales"]
        }
        added = 0
        now = datetime.datetime.now(self._tz).isoformat()
        for s in sales:
            key = (platform, s.get("product_name", ""), s.get("sale_date", ""), s.get("revenue", 0))
            if key not in existing_keys:
                s["platform"] = platform
                s["recorded_at"] = now
                data["sales"].append(s)
                existing_keys.add(key)
                added += 1
        if added:
            data["last_refresh"][platform] = now
            self._save(data)
        return added

    # ── Query ────────────────────────────────────────────────────────

    def get_all_sales(self, days: int = 0) -> List[Dict[str, Any]]:
        """Return all sales, optionally filtered to last N days."""
        data = self._load()
        sales = data.get("sales", [])
        if days > 0:
            cutoff = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
            sales = [s for s in sales if s.get("sale_date", "") >= cutoff]
        return sales

    def get_platform_sales(self, platform: str, days: int = 0) -> List[Dict[str, Any]]:
        return [s for s in self.get_all_sales(days) if s.get("platform") == platform]

    def get_summary(self, days: int = 30) -> Dict[str, Any]:
        """Return aggregated summary across all platforms."""
        sales = self.get_all_sales(days)
        total_revenue = sum(s.get("revenue", 0) for s in sales)
        total_units = sum(s.get("quantity", 1) for s in sales)

        by_platform: Dict[str, Dict[str, Any]] = {}
        by_niche: Dict[str, float] = {}
        by_type: Dict[str, float] = {}
        by_date: Dict[str, float] = {}
        by_book: Dict[str, Dict[str, Any]] = {}

        for s in sales:
            plat = s.get("platform", "unknown")
            if plat not in by_platform:
                by_platform[plat] = {"revenue": 0.0, "units": 0}
            by_platform[plat]["revenue"] += s.get("revenue", 0)
            by_platform[plat]["units"] += s.get("quantity", 1)

            niche = s.get("niche", "unknown")
            if niche:
                by_niche[niche] = by_niche.get(niche, 0) + s.get("revenue", 0)

            ptype = s.get("puzzle_type", "unknown")
            if ptype:
                by_type[ptype] = by_type.get(ptype, 0) + s.get("revenue", 0)

            date = s.get("sale_date", "unknown")
            by_date[date] = by_date.get(date, 0) + s.get("revenue", 0)

            name = s.get("product_name", "unknown")
            if name not in by_book:
                by_book[name] = {"revenue": 0, "units": 0, "niche": niche, "puzzle_type": ptype, "platform": plat}
            by_book[name]["revenue"] += s.get("revenue", 0)
            by_book[name]["units"] += s.get("quantity", 1)

        # Daily revenue for chart (last N days)
        today = datetime.date.today()
        daily_revenue = []
        for i in range(min(days, 30) - 1, -1, -1):
            d = (today - datetime.timedelta(days=i)).isoformat()
            daily_revenue.append({"date": d, "revenue": round(by_date.get(d, 0), 2)})

        # Top sellers
        top_books = sorted(by_book.items(), key=lambda x: x[1]["revenue"], reverse=True)[:20]

        data = self._load()
        return {
            "total_revenue": round(total_revenue, 2),
            "total_units": total_units,
            "total_sales": len(sales),
            "by_platform": dict(sorted(by_platform.items(), key=lambda x: x[1]["revenue"], reverse=True)),
            "by_niche": dict(sorted(by_niche.items(), key=lambda x: x[1], reverse=True)),
            "by_type": dict(sorted(by_type.items(), key=lambda x: x[1], reverse=True)),
            "daily_revenue": daily_revenue,
            "top_books": [{"product_name": k, "quantity": v["units"], "revenue": v["revenue"], "niche": v.get("niche", ""), "puzzle_type": v.get("puzzle_type", ""), "platform": v.get("platform", "")} for k, v in top_books],
            "last_refresh": data.get("last_refresh", {}),
        }

    # ── Profitability ────────────────────────────────────────────────

    @staticmethod
    def calculate_profit(
        list_price: float,
        page_count: int,
        trim_size: str = "6x9",
        ink_type: str = "bw",
        royalty_rate: float = 0.60,
    ) -> Dict[str, float]:
        """Calculate per-book profitability using KDP printing cost formula.

        KDP printing cost (2025):
          B&W 6x9:     $0.85 fixed + $0.012 per page
          B&W 8.5x11:  $0.85 fixed + $0.012 per page
          Color 6x9:   $0.85 fixed + $0.065 per page
          Hardcover:    $6.80 fixed + $0.012 per page (B&W)
        """
        # Fixed cost + per-page cost
        if "hardcover" in trim_size.lower():
            fixed = 6.80
            per_page = 0.012 if ink_type == "bw" else 0.065
        else:
            fixed = 0.85
            per_page = 0.012 if ink_type == "bw" else 0.065

        printing_cost = fixed + (per_page * page_count)
        royalty = list_price * royalty_rate
        profit = royalty - printing_cost

        return {
            "list_price": round(list_price, 2),
            "printing_cost": round(printing_cost, 2),
            "royalty_before_print": round(royalty, 2),
            "profit_per_sale": round(profit, 2),
            "margin_pct": round((profit / list_price * 100) if list_price > 0 else 0, 1),
            "break_even_sales": max(1, int(1 / profit)) if profit > 0 else 0,
        }

    def get_profitability_report(self, days: int = 30) -> Dict[str, Any]:
        """Return profitability analysis for each book that has sales."""
        summary = self.get_summary(days)
        books = []
        total_profit = 0.0
        total_revenue = 0.0
        total_printing = 0.0
        for book in summary["top_books"]:
            # Estimate page count and trim from niche defaults
            qty = book.get("quantity", 1)
            price = book["revenue"] / max(qty, 1)
            trim = "8.5x11" if price > 10 else "6x9"
            page_count = 120  # reasonable estimate for puzzle books
            profit_info = self.calculate_profit(price, page_count, trim)
            book_profit = profit_info["profit_per_sale"] * qty
            book_printing = profit_info["printing_cost"] * qty
            books.append({
                "product_name": book["product_name"],
                "niche": book.get("niche", ""),
                "units_sold": qty,
                "revenue": round(book["revenue"], 2),
                "printing_cost": round(book_printing, 2),
                "profit": round(book_profit, 2),
                "margin": profit_info["margin_pct"],
            })
            total_profit += book_profit
            total_revenue += book["revenue"]
            total_printing += book_printing
        return {
            "books": books,
            "total_profit": round(total_profit, 2),
            "total_revenue": round(total_revenue, 2),
            "total_printing": round(total_printing, 2),
        }
