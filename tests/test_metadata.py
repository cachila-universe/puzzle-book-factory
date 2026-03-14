"""Tests for MetadataEngine and DisclosureGenerator."""

import datetime
import pytest

from src.metadata.engine import MetadataEngine
from src.metadata.disclosure import DisclosureGenerator


# ---------------------------------------------------------------------------
# MetadataEngine tests (always use fallback – Ollama unavailable in CI)
# ---------------------------------------------------------------------------

def _engine():
    return MetadataEngine(ollama_host="http://localhost:9999", fallback=True)


def test_metadata_structure():
    """Result contains all required KDP fields."""
    metadata = _engine().generate("gardening", "word_search")
    required = {"title", "subtitle", "description", "keywords", "categories", "price"}
    assert required.issubset(metadata.keys())


def test_character_limits():
    """Title, subtitle, and description respect KDP character limits."""
    metadata = _engine().generate("fishing", "sudoku")
    assert len(metadata["title"]) <= 200
    assert len(metadata["subtitle"]) <= 200
    assert len(metadata["description"]) <= 4000


def test_keyword_count():
    """Metadata contains exactly 7 keywords."""
    metadata = _engine().generate("camping", "maze")
    assert len(metadata["keywords"]) == 7


def test_fallback_works():
    """Fallback metadata is a valid dict with all required fields."""
    engine = MetadataEngine(
        ollama_host="http://0.0.0.1:1", fallback=True
    )
    metadata = engine.generate("cooking", "word_search")
    assert isinstance(metadata, dict)
    assert "title" in metadata and metadata["title"]


# ---------------------------------------------------------------------------
# DisclosureGenerator tests
# ---------------------------------------------------------------------------

def _disclosure():
    return DisclosureGenerator()


def test_disclosure_structure():
    """generate() returns a dict with all required keys."""
    result = _disclosure().generate("gardening", "word_search")
    required = {"kdp_text", "copyright_notice", "legal_notes", "checklist"}
    assert required.issubset(result.keys())


def test_disclosure_kdp_text():
    """KDP disclosure text is a non-empty string containing 'DISCLOSURE'."""
    result = _disclosure().generate("fishing", "sudoku")
    assert isinstance(result["kdp_text"], str) and result["kdp_text"]
    assert "DISCLOSURE" in result["kdp_text"]


def test_copyright_notice():
    """Copyright notice includes the current year and an author name."""
    year = str(datetime.datetime.now().year)
    notice = _disclosure().get_copyright_notice(author_name="Test Author")
    assert year in notice
    assert "Test Author" in notice
