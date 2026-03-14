"""Tests for CoverRecommender."""

import pytest

from src.covers.recommender import CoverRecommender

# PIL is optional – skip cover-generation tests if not installed
PIL = pytest.importorskip("PIL", reason="Pillow not installed")


def test_recommendation_structure():
    """recommend() returns a dict with all required keys."""
    rec = CoverRecommender().recommend("gardening", "word_search")
    required = {
        "palette",
        "background_style",
        "typography_style",
        "suggestions",
        "specific_recommendation",
    }
    assert required.issubset(rec.keys())


def test_recommendation_for_niche():
    """A known niche returns a non-empty palette and background style."""
    rec = CoverRecommender().recommend("fishing", "sudoku")
    assert isinstance(rec["palette"], str) and rec["palette"]
    assert isinstance(rec["background_style"], str) and rec["background_style"]


def test_recommendation_suggestions_list():
    """Suggestions field is a non-empty list of strings."""
    rec = CoverRecommender().recommend("camping", "maze")
    assert isinstance(rec["suggestions"], list)
    assert len(rec["suggestions"]) > 0
    assert all(isinstance(s, str) for s in rec["suggestions"])


def test_recommendation_markdown():
    """format_recommendation_md() returns a non-empty markdown string."""
    recommender = CoverRecommender()
    rec = recommender.recommend("cooking", "word_search")
    md = recommender.format_recommendation_md(rec, "cooking", "word_search")
    assert isinstance(md, str) and len(md) > 50
    assert "Cover Recommendation" in md


def test_recommendation_fallback_niche():
    """Unknown niche still returns a valid recommendation (does not raise)."""
    rec = CoverRecommender().recommend("unicorn_themed_puzzles", "sudoku")
    assert "background_style" in rec
    assert "typography_style" in rec
