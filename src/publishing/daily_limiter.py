"""Daily publish limiter – enforces KDP-safe daily upload limits."""

import datetime
import json
import os
from pathlib import Path
from typing import Any, Dict, List

try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]


class DailyLimiter:
    """Tracks daily publishing events and enforces configurable limits."""

    def __init__(
        self,
        log_file: str = "data/publish_log.json",
        daily_limit: int = 2,
        hard_limit: int = 3,
        warn_at: int = 2,
        timezone: str = "America/Edmonton",
    ) -> None:
        self.log_file = log_file
        self.daily_limit = daily_limit
        self.hard_limit = hard_limit
        self.warn_at = warn_at
        self._tz = ZoneInfo(timezone)

    def _today(self) -> datetime.date:
        """Return today's date in the configured timezone."""
        return datetime.datetime.now(self._tz).date()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def can_publish(self) -> bool:
        """Return True if today's publish count is under the hard limit."""
        return self._get_today_count() < self.hard_limit

    def get_status(self) -> Dict[str, Any]:
        """Return current publish status dict.

        Returns:
            Dict with keys: today_count, remaining, limit, hard_limit, warn.
        """
        today_count = self._get_today_count()
        remaining = max(0, self.hard_limit - today_count)
        warn = today_count >= self.warn_at

        return {
            "today_count": today_count,
            "remaining": remaining,
            "limit": self.daily_limit,
            "hard_limit": self.hard_limit,
            "warn": warn,
            "can_publish": today_count < self.hard_limit,
        }

    def record_publish(
        self,
        book_id: str,
        niche: str,
        puzzle_type: str,
        output_dir: str,
        asin: str = "",
        title_variant_id: str = "",
    ) -> None:
        """Record a publish event to the log file."""
        data = self._load_log()
        if "publishes" not in data:
            data["publishes"] = []

        entry = {
            "date": self._today().isoformat(),
            "timestamp": datetime.datetime.now(self._tz).isoformat(),
            "book_id": book_id,
            "niche": niche,
            "puzzle_type": puzzle_type,
            "output_dir": str(output_dir),
            "asin": asin,
            "title_variant_id": title_variant_id,
            "rating": None,
            "review_count": 0,
            "sales_rank": None,
        }
        data["publishes"].append(entry)
        self._save_log(data)

    def get_history(self, days: int = 30) -> List[Dict[str, Any]]:
        """Return publishing events from the last `days` days."""
        data = self._load_log()
        publishes = data.get("publishes", [])
        cutoff = self._today() - datetime.timedelta(days=days)
        result = []
        for entry in publishes:
            try:
                entry_date = datetime.date.fromisoformat(entry["date"])
                if entry_date >= cutoff:
                    result.append(entry)
            except (KeyError, ValueError):
                pass
        return result

    def update_book_tracking(
        self,
        book_id: str,
        *,
        asin: str = "",
        rating: float | None = None,
        review_count: int | None = None,
        sales_rank: int | None = None,
    ) -> bool:
        """Update tracking fields for a previously published book.

        Returns True if the book_id was found and updated.
        """
        data = self._load_log()
        for entry in data.get("publishes", []):
            if entry.get("book_id") == book_id:
                if asin:
                    entry["asin"] = asin
                if rating is not None:
                    entry["rating"] = rating
                if review_count is not None:
                    entry["review_count"] = review_count
                if sales_rank is not None:
                    entry["sales_rank"] = sales_rank
                entry["last_tracked"] = datetime.datetime.now(self._tz).isoformat()
                self._save_log(data)
                return True
        return False

    def get_tracked_books(self) -> List[Dict[str, Any]]:
        """Return all published books that have an ASIN recorded."""
        data = self._load_log()
        return [
            e for e in data.get("publishes", [])
            if e.get("asin")
        ]

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _load_log(self) -> Dict[str, Any]:
        """Load the JSON log file, returning an empty dict if not found."""
        path = Path(self.log_file)
        if not path.exists():
            return {}
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (json.JSONDecodeError, OSError):
            return {}

    def _save_log(self, data: Dict[str, Any]) -> None:
        """Save data to the JSON log file, creating directories as needed."""
        path = Path(self.log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)

    def _get_today_count(self) -> int:
        """Return the number of publishes recorded for today."""
        data = self._load_log()
        today = self._today().isoformat()
        return sum(
            1
            for entry in data.get("publishes", [])
            if entry.get("date") == today
        )
