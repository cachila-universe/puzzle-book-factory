"""Tests for WordListGenerator."""

import pytest

from src.generators.word_list import WordListGenerator


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _generator(banned=None):
    return WordListGenerator(
        banned_words=banned or [],
        ollama_host="http://localhost:9999",  # unreachable → forces fallback
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_filter_removes_banned_words():
    """Words in the banned list must not appear in the output."""
    banned = ["FLOWER", "SOIL"]
    gen = _generator(banned=banned)
    words = gen.generate("gardening", count=40)
    for bw in banned:
        assert bw.upper() not in words


def test_filter_removes_short_words():
    """No word in the output may be shorter than 3 characters."""
    gen = _generator()
    words = gen.generate("camping", count=40)
    for word in words:
        assert len(word) >= 3, f"Short word found: {word!r}"


def test_filter_removes_long_words():
    """No word in the output may be longer than 15 characters."""
    gen = _generator()
    words = gen.generate("cooking", count=40)
    for word in words:
        assert len(word) <= 15, f"Long word found: {word!r}"


def test_filter_alpha_only():
    """All words in the output must be purely alphabetic."""
    gen = _generator()
    words = gen.generate("baking", count=40)
    for word in words:
        assert word.isalpha(), f"Non-alpha word found: {word!r}"


def test_fallback_returns_list():
    """Fallback returns a non-empty list for a known niche."""
    gen = _generator()
    words = gen.generate("gardening", count=20)
    assert isinstance(words, list)
    assert len(words) > 0


def test_no_duplicates():
    """Output contains no duplicate words."""
    gen = _generator()
    words = gen.generate("fishing", count=50)
    assert len(words) == len(set(words)), "Duplicate words found in output"


def test_fallback_unknown_niche():
    """Unknown niche falls back to the default word bank and returns words."""
    gen = _generator()
    words = gen.generate("underwater_basket_weaving", count=10)
    assert isinstance(words, list) and len(words) > 0
