"""Gumroad sales fetcher — uses the Gumroad API to pull product and sales data.

Setup:
  1. Go to https://app.gumroad.com/settings/advanced
  2. Under "Application API", create a new application or use an existing one
  3. Copy your Access Token
  4. Add to config/settings.yaml under:
       gumroad:
         access_token: "your_token_here"

API Docs: https://app.gumroad.com/api
"""

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import requests

logger = logging.getLogger(__name__)

GUMROAD_API = "https://api.gumroad.com/v2"


class GumroadClient:
    """Minimal Gumroad API client for sales tracking."""

    def __init__(self, access_token: str) -> None:
        if not access_token:
            raise ValueError("Gumroad access_token is required")
        self._token = access_token
        self._session = requests.Session()
        self._session.headers["Authorization"] = f"Bearer {access_token}"

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{GUMROAD_API}{path}"
        resp = self._session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("success"):
            raise RuntimeError(f"Gumroad API error: {data.get('message', 'unknown')}")
        return data

    # ── Products ─────────────────────────────────────────────────────

    def get_products(self) -> List[Dict[str, Any]]:
        """Return all products from your Gumroad account."""
        data = self._get("/products")
        return data.get("products", [])

    def get_product(self, product_id: str) -> Dict[str, Any]:
        """Return a single product by ID."""
        data = self._get(f"/products/{product_id}")
        return data.get("product", {})

    # ── Sales ────────────────────────────────────────────────────────

    def get_sales(
        self,
        after: str = "",
        before: str = "",
        page: int = 1,
    ) -> Dict[str, Any]:
        """Fetch sales with optional date filters (YYYY-MM-DD)."""
        params: Dict[str, Any] = {"page": page}
        if after:
            params["after"] = after
        if before:
            params["before"] = before
        return self._get("/sales", params)

    def get_all_sales(self, after: str = "", before: str = "") -> List[Dict[str, Any]]:
        """Fetch all sales across all pages."""
        all_sales: List[Dict[str, Any]] = []
        page = 1
        while True:
            data = self.get_sales(after=after, before=before, page=page)
            sales = data.get("sales", [])
            if not sales:
                break
            all_sales.extend(sales)
            # Gumroad paginates with next_page_url
            if not data.get("next_page_url"):
                break
            page += 1
            if page > 100:  # safety cap
                break
        return all_sales

    # ── Convenience ──────────────────────────────────────────────────

    def get_product_summary(self) -> List[Dict[str, Any]]:
        """Return a simplified summary of all products with sales counts."""
        products = self.get_products()
        result = []
        for p in products:
            result.append({
                "id": p.get("id", ""),
                "name": p.get("name", ""),
                "price": p.get("price", 0) / 100,  # Gumroad stores cents
                "sales_count": p.get("sales_count", 0),
                "revenue": p.get("sales_usd_cents", 0) / 100,
                "published": p.get("published", False),
                "url": p.get("short_url", ""),
                "views": p.get("views_count", 0),
            })
        return result


def fetch_gumroad_sales(settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    """High-level helper: fetch Gumroad sales and normalize for SalesTracker.

    Args:
        settings: Full settings dict (reads gumroad.access_token).

    Returns:
        List of normalized sale dicts ready for SalesTracker.bulk_record().
    """
    token = settings.get("gumroad", {}).get("access_token", "")
    if not token:
        logger.warning("[Gumroad] No access_token in settings — skipping")
        return []

    try:
        client = GumroadClient(token)
        products = {p["id"]: p for p in client.get_products()}
        raw_sales = client.get_all_sales()
    except Exception as exc:
        logger.error(f"[Gumroad] API error: {exc}")
        return []

    normalized = []
    for s in raw_sales:
        product_id = s.get("product_id", "")
        product = products.get(product_id, {})
        product_name = product.get("name", s.get("product_name", "Unknown"))

        # Parse niche/puzzle_type from product name if possible
        niche = ""
        puzzle_type = ""
        name_lower = product_name.lower()
        for pt in ["word_search", "sudoku", "crossword", "maze", "combo"]:
            if pt.replace("_", " ") in name_lower or pt in name_lower:
                puzzle_type = pt
                break

        normalized.append({
            "product_name": product_name,
            "sale_date": s.get("created_at", "")[:10],  # YYYY-MM-DD
            "revenue": s.get("price", 0) / 100,
            "currency": s.get("currency", "usd").upper(),
            "quantity": 1,
            "niche": niche,
            "puzzle_type": puzzle_type,
            "extra": {
                "gumroad_sale_id": s.get("id", ""),
                "email": s.get("email", ""),
                "refunded": s.get("refunded", False),
            },
        })
    logger.info(f"[Gumroad] Fetched {len(normalized)} sales")
    return normalized
