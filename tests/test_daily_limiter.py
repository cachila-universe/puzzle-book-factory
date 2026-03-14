"""Tests for DailyLimiter."""

import datetime
import json

import pytest

from src.publishing.daily_limiter import DailyLimiter


def _limiter(tmp_path, daily_limit=2, hard_limit=3):
    log_file = str(tmp_path / "publish_log.json")
    return DailyLimiter(
        log_file=log_file,
        daily_limit=daily_limit,
        hard_limit=hard_limit,
    )


def test_initial_status(tmp_path):
    """A fresh limiter has 0 publishes today."""
    limiter = _limiter(tmp_path)
    status = limiter.get_status()
    assert status["today_count"] == 0


def test_can_publish_fresh(tmp_path):
    """A fresh limiter reports that publishing is allowed."""
    limiter = _limiter(tmp_path)
    assert limiter.can_publish() is True


def test_record_publish(tmp_path):
    """Recording a publish increments today's count."""
    limiter = _limiter(tmp_path)
    limiter.record_publish("book_001", "gardening", "word_search", "/out/book_001")
    assert limiter.get_status()["today_count"] == 1


def test_limit_enforced(tmp_path):
    """After reaching the hard limit, can_publish() returns False."""
    limiter = _limiter(tmp_path, hard_limit=2)
    limiter.record_publish("b1", "gardening", "word_search", "/out/b1")
    limiter.record_publish("b2", "fishing", "sudoku", "/out/b2")
    assert limiter.can_publish() is False


def test_hard_limit(tmp_path):
    """can_publish() becomes False exactly when today_count reaches hard_limit."""
    limiter = _limiter(tmp_path, hard_limit=3)
    for i in range(3):
        assert limiter.can_publish() is True
        limiter.record_publish(f"b{i}", "camping", "maze", f"/out/b{i}")
    assert limiter.can_publish() is False


def test_resets_on_new_day(tmp_path):
    """Entries from a previous day do not count toward today's limit."""
    log_file = tmp_path / "publish_log.json"
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    old_data = {
        "publishes": [
            {
                "date": yesterday,
                "timestamp": f"{yesterday}T10:00:00Z",
                "book_id": "old_book",
                "niche": "fishing",
                "puzzle_type": "sudoku",
                "output_dir": "/out/old",
            }
        ]
    }
    log_file.write_text(json.dumps(old_data))
    limiter = DailyLimiter(
        log_file=str(log_file), daily_limit=2, hard_limit=3
    )
    assert limiter.get_status()["today_count"] == 0
    assert limiter.can_publish() is True


def test_get_history(tmp_path):
    """get_history() returns a list (possibly empty) for a fresh log."""
    limiter = _limiter(tmp_path)
    history = limiter.get_history(days=7)
    assert isinstance(history, list)


def test_get_history_includes_recent(tmp_path):
    """get_history() includes entries recorded today."""
    limiter = _limiter(tmp_path)
    limiter.record_publish("h1", "baking", "word_search", "/out/h1")
    history = limiter.get_history(days=1)
    assert len(history) == 1
    assert history[0]["book_id"] == "h1"
