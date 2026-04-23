"""Comprehensive tests for the verification system.

Tests BookReviewer: all 9 checks, repair engine, fix_only, review_and_repair,
ClusterReviewReport, review_cluster, and cross-book consistency checks.
"""

import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest

from src.publishing.reviewer import (
    BookReviewer,
    ClusterReviewReport,
    Flag,
    RepairAction,
    RepairResult,
    ReviewReport,
    Severity,
)


# ── Fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def tmp_book(tmp_path):
    """Create a minimal valid book directory for testing."""
    book_dir = tmp_path / "nurses_word_search_001"
    book_dir.mkdir()
    kdp = book_dir / "kdp_upload_ready"
    kdp.mkdir()

    # Interior PDF (fake but > 1KB)
    (book_dir / "interior.pdf").write_bytes(b"%PDF-1.4 " + b"x" * 2000)
    # Cover PDF (fake but > 1KB)
    (book_dir / "cover.pdf").write_bytes(b"%PDF-1.4 " + b"x" * 2000)

    # KDP metadata files
    (kdp / "title.txt").write_text("Nurses Word Search Puzzle Book", encoding="utf-8")
    (kdp / "subtitle.txt").write_text(
        "Large Print Word Search Puzzles for Nursing Professionals", encoding="utf-8"
    )
    (kdp / "description.txt").write_text(
        "A fun and relaxing word search puzzle book designed for nurses and healthcare "
        "professionals. Features 100 large print puzzles with nursing-themed vocabulary. "
        "Perfect gift for nurse appreciation day or any occasion.",
        encoding="utf-8",
    )
    (kdp / "keywords.txt").write_text(
        "nurses word search puzzle book\n"
        "nursing gifts for women\n"
        "large print word search\n"
        "nurse appreciation gift\n"
        "word search for adults\n"
        "nursing puzzle book\n"
        "nurse brain games\n",
        encoding="utf-8",
    )
    (kdp / "categories.txt").write_text("Word Search Puzzles\nNursing", encoding="utf-8")
    (kdp / "price.txt").write_text("7.99", encoding="utf-8")
    (kdp / "ai_disclosure.txt").write_text(
        "Interior: Puzzles generated using proprietary algorithms. "
        "Metadata assisted by AI language model. Cover: AI image generation.",
        encoding="utf-8",
    )
    (kdp / "content_safety_guide.txt").write_text("Content is safe.", encoding="utf-8")
    (kdp / "build_log.txt").write_text(
        "niche: nurses\npuzzle_type: word_search\nstatus: success\nstarted_at: 2026-03-15",
        encoding="utf-8",
    )

    return book_dir


@pytest.fixture
def reviewer():
    """Create a BookReviewer with sample banned words."""
    return BookReviewer(
        banned_words=["fuck", "shit", "damn", "nike", "disney", "marvel"],
        ollama_host="http://localhost:11434",
        ollama_model="llama3",
    )


@pytest.fixture
def reviewer_no_banned():
    """Create a BookReviewer with no banned words."""
    return BookReviewer(banned_words=[])


@pytest.fixture
def tmp_cluster(tmp_path):
    """Create a cluster with 3 book directories."""
    cluster_dir = tmp_path / "cluster_nurses"
    cluster_dir.mkdir()

    niches = ["nurses", "nurses", "nurses"]
    types = ["word_search", "sudoku", "crossword"]
    titles = [
        "Nurses Word Search Puzzle Book",
        "Nurses Sudoku Puzzle Book",
        "Nurses Crossword Puzzle Book",
    ]

    book_dirs = []
    for i, (niche, ptype, title) in enumerate(zip(niches, types, titles)):
        book_dir = cluster_dir / f"{niche}_{ptype}_{i:03d}"
        book_dir.mkdir()
        kdp = book_dir / "kdp_upload_ready"
        kdp.mkdir()

        (book_dir / "interior.pdf").write_bytes(b"%PDF-1.4 " + b"x" * 2000)
        (book_dir / "cover.pdf").write_bytes(b"%PDF-1.4 " + b"x" * 2000)
        (kdp / "title.txt").write_text(title, encoding="utf-8")
        (kdp / "subtitle.txt").write_text(f"Fun {ptype.replace('_', ' ')} puzzles for nurses", encoding="utf-8")
        (kdp / "description.txt").write_text(
            f"A {ptype.replace('_', ' ')} puzzle book for nurses. Features 100 puzzles. "
            "Perfect gift for nurse appreciation day.",
            encoding="utf-8",
        )
        (kdp / "keywords.txt").write_text(
            f"nurses {ptype.replace('_', ' ')} puzzle book\n"
            "nursing gifts for women\n"
            "large print puzzles\n"
            "nurse appreciation gift\n"
            "puzzle book for adults\n"
            "nursing brain games\n"
            "nurse relaxation\n",
            encoding="utf-8",
        )
        (kdp / "categories.txt").write_text("Puzzles\nNursing", encoding="utf-8")
        (kdp / "price.txt").write_text("7.99", encoding="utf-8")
        (kdp / "ai_disclosure.txt").write_text("AI-generated content.", encoding="utf-8")
        (kdp / "content_safety_guide.txt").write_text("Safe.", encoding="utf-8")
        (kdp / "build_log.txt").write_text(
            f"niche: {niche}\npuzzle_type: {ptype}\nstatus: success\nseries_name: SharpMind Nurses Collection",
            encoding="utf-8",
        )
        book_dirs.append(book_dir)

    return cluster_dir, book_dirs


# ══════════════════════════════════════════════════════════════════════
# Test: Dataclass basics
# ══════════════════════════════════════════════════════════════════════


class TestDataclasses:
    def test_severity_enum(self):
        assert Severity.CRITICAL.value == "CRITICAL"
        assert Severity.WARNING.value == "WARNING"
        assert Severity.INFO.value == "INFO"

    def test_flag_to_dict(self):
        f = Flag(Severity.CRITICAL, "banned_word", "Found bad word", "title.txt", "detail")
        d = f.to_dict()
        assert d["severity"] == "CRITICAL"
        assert d["category"] == "banned_word"
        assert d["message"] == "Found bad word"
        assert d["location"] == "title.txt"
        assert d["detail"] == "detail"

    def test_review_report_empty_passes(self):
        r = ReviewReport(book_dir="/tmp/test")
        assert r.passed is True
        assert r.critical_count == 0
        assert r.warning_count == 0
        assert r.info_count == 0
        assert "PASSED" in r.summary

    def test_review_report_with_critical_fails(self):
        r = ReviewReport(book_dir="/tmp/test")
        r.flags.append(Flag(Severity.CRITICAL, "test", "critical issue"))
        assert r.passed is False
        assert r.critical_count == 1
        assert "FAILED" in r.summary

    def test_review_report_warning_only_passes(self):
        r = ReviewReport(book_dir="/tmp/test")
        r.flags.append(Flag(Severity.WARNING, "test", "warning"))
        assert r.passed is True
        assert r.warning_count == 1

    def test_review_report_to_dict(self):
        r = ReviewReport(book_dir="/tmp/test", checks_run=["a", "b"])
        r.flags.append(Flag(Severity.INFO, "test", "info"))
        d = r.to_dict()
        assert d["passed"] is True
        assert d["info_count"] == 1
        assert len(d["checks_run"]) == 2
        assert len(d["flags"]) == 1

    def test_review_report_to_text(self):
        r = ReviewReport(book_dir="/tmp/test")
        r.flags.append(Flag(Severity.WARNING, "test", "a warning"))
        text = r.to_text()
        assert "CONTENT VERIFICATION REPORT" in text
        assert "a warning" in text

    def test_repair_action_to_dict(self):
        a = RepairAction("banned_word", "Removed word", "title.txt", "old", "new")
        d = a.to_dict()
        assert d["category"] == "banned_word"
        assert d["file_changed"] == "title.txt"

    def test_repair_result_empty(self):
        r = RepairResult(book_dir="/tmp/test")
        assert r.repairs_made == 0
        assert "0 repair(s)" in r.summary

    def test_repair_result_with_actions(self):
        r = RepairResult(book_dir="/tmp/test")
        r.actions.append(RepairAction("test", "fixed something"))
        assert r.repairs_made == 1

    def test_repair_result_to_dict(self):
        r = RepairResult(book_dir="/tmp/test")
        r.actions.append(RepairAction("test", "fixed"))
        r.unfixable.append(Flag(Severity.CRITICAL, "test", "can't fix"))
        d = r.to_dict()
        assert d["repairs_made"] == 1
        assert len(d["unfixable"]) == 1

    def test_repair_result_to_text(self):
        r = RepairResult(book_dir="/tmp/test")
        r.actions.append(RepairAction("test", "fixed something"))
        text = r.to_text()
        assert "AUTO-REPAIR REPORT" in text
        assert "fixed something" in text


class TestClusterReviewReport:
    def test_empty_cluster_passes(self):
        cr = ClusterReviewReport(cluster_name="test_cluster")
        assert cr.passed is True
        assert cr.total_books == 0
        assert cr.books_passed == 0
        assert cr.total_repairs == 0

    def test_cluster_with_all_passing(self):
        cr = ClusterReviewReport(cluster_name="test")
        cr.book_reports["book1"] = ReviewReport(book_dir="/tmp/b1")
        cr.book_reports["book2"] = ReviewReport(book_dir="/tmp/b2")
        assert cr.passed is True
        assert cr.total_books == 2
        assert cr.books_passed == 2

    def test_cluster_fails_when_book_fails(self):
        cr = ClusterReviewReport(cluster_name="test")
        r1 = ReviewReport(book_dir="/tmp/b1")
        r1.flags.append(Flag(Severity.CRITICAL, "x", "bad"))
        cr.book_reports["book1"] = r1
        cr.book_reports["book2"] = ReviewReport(book_dir="/tmp/b2")
        assert cr.passed is False
        assert cr.books_passed == 1

    def test_cluster_fails_on_cluster_flag(self):
        cr = ClusterReviewReport(cluster_name="test")
        cr.book_reports["book1"] = ReviewReport(book_dir="/tmp/b1")
        cr.cluster_flags.append(Flag(Severity.CRITICAL, "cluster", "dup titles"))
        assert cr.passed is False

    def test_cluster_to_dict(self):
        cr = ClusterReviewReport(cluster_name="my_cluster")
        cr.book_reports["b1"] = ReviewReport(book_dir="/tmp/b1")
        cr.book_repairs["b1"] = RepairResult(book_dir="/tmp/b1")
        cr.cluster_flags.append(Flag(Severity.WARNING, "test", "warn"))
        d = cr.to_dict()
        assert d["cluster_name"] == "my_cluster"
        assert d["total_books"] == 1
        assert len(d["cluster_flags"]) == 1
        assert "b1" in d["book_reports"]
        assert "b1" in d["book_repairs"]

    def test_cluster_total_repairs(self):
        cr = ClusterReviewReport(cluster_name="test")
        r1 = RepairResult(book_dir="/tmp/b1")
        r1.actions.append(RepairAction("a", "fix1"))
        r1.actions.append(RepairAction("b", "fix2"))
        r2 = RepairResult(book_dir="/tmp/b2")
        r2.actions.append(RepairAction("c", "fix3"))
        cr.book_repairs["b1"] = r1
        cr.book_repairs["b2"] = r2
        assert cr.total_repairs == 3


# ══════════════════════════════════════════════════════════════════════
# Test: Individual verification checks
# ══════════════════════════════════════════════════════════════════════


class TestBannedWordsCheck:
    def test_clean_book_passes(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        banned_flags = [f for f in report.flags if f.category == "banned_word"]
        assert len(banned_flags) == 0

    def test_banned_word_in_title(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses Damn Word Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        banned = [f for f in report.flags if f.category == "banned_word"]
        assert len(banned) >= 1
        assert any("damn" in f.message.lower() for f in banned)
        assert banned[0].severity == Severity.CRITICAL

    def test_banned_word_in_description(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "description.txt").write_text(
            "This is a shit book about nurses", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        banned = [f for f in report.flags if f.category == "banned_word"]
        assert len(banned) >= 1

    def test_banned_word_in_keywords(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "keywords.txt").write_text(
            "nurses fuck puzzles\nnursing gifts", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        banned = [f for f in report.flags if f.category == "banned_word"]
        assert len(banned) >= 1

    def test_trademark_in_title(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Disney Nurses Word Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        banned = [f for f in report.flags if f.category == "banned_word"]
        assert len(banned) >= 1
        assert any("disney" in f.message.lower() for f in banned)

    def test_empty_banned_list_warns(self, reviewer_no_banned, tmp_book):
        report = reviewer_no_banned.review(str(tmp_book), use_ollama=False)
        config_flags = [f for f in report.flags if f.category == "config"]
        assert len(config_flags) >= 1
        assert any("empty" in f.message.lower() for f in config_flags)


class TestMetadataQualityCheck:
    def test_clean_metadata_no_critical(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        meta_crits = [f for f in report.flags if f.category == "metadata" and f.severity == Severity.CRITICAL]
        assert len(meta_crits) == 0

    def test_empty_title_critical(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text("", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any(f.category == "metadata" and "Title is empty" in f.message for f in report.flags)
        assert not report.passed

    def test_title_too_long(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text("A" * 210, encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("exceeds 200" in f.message for f in report.flags if f.category == "metadata")

    def test_short_title_warning(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text("Hi", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("very short" in f.message for f in report.flags if f.category == "metadata")

    def test_empty_description_critical(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "description.txt").write_text("", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert not report.passed

    def test_description_too_long(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "description.txt").write_text("A " * 2500, encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("exceeds 4000" in f.message for f in report.flags)

    def test_missing_disclosure_critical(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "ai_disclosure.txt").unlink()
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("disclosure" in f.message.lower() for f in report.flags if f.severity == Severity.CRITICAL)

    def test_few_keywords_warning(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "keywords.txt").write_text(
            "nurses puzzle\nnursing", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("keywords" in f.message.lower() and "recommended" in f.message.lower()
                    for f in report.flags if f.category == "metadata")

    def test_keyword_too_long(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "keywords.txt").write_text(
            "a" * 60, encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("exceeds 50" in f.message for f in report.flags)

    def test_price_below_minimum(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "price.txt").write_text("0.50", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("below KDP minimum" in f.message for f in report.flags)

    def test_price_too_high(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "price.txt").write_text("999.99", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("unreasonably high" in f.message for f in report.flags)

    def test_misleading_bestseller(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Bestseller Nurses Word Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any(f.category == "misleading" for f in report.flags)
        assert any(f.severity == Severity.CRITICAL for f in report.flags if f.category == "misleading")


class TestSpellingCheck:
    def test_repeated_word(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses Nurses Word Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("Repeated word" in f.message for f in report.flags)

    def test_double_space(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses  Word Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("Double space" in f.message for f in report.flags)

    def test_mismatched_parentheses(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "subtitle.txt").write_text(
            "Large Print (Word Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("Mismatched parentheses" in f.message for f in report.flags)

    def test_clean_text_no_spelling_flags(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        spelling_flags = [f for f in report.flags if f.category == "spelling"]
        assert len(spelling_flags) == 0


class TestNicheRelevance:
    def test_relevant_content_passes(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        relevance_warns = [f for f in report.flags if f.category == "relevance"]
        assert len(relevance_warns) == 0

    def test_offtopic_content_warns(self, reviewer, tmp_book):
        kdp = tmp_book / "kdp_upload_ready"
        (kdp / "title.txt").write_text("Fun Car Racing Book", encoding="utf-8")
        (kdp / "subtitle.txt").write_text("Automotive Adventures", encoding="utf-8")
        (kdp / "description.txt").write_text("A book about fast cars and racing", encoding="utf-8")
        (kdp / "keywords.txt").write_text("cars\nracing\nautomotive", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        relevance_flags = [f for f in report.flags if f.category == "relevance"]
        assert len(relevance_flags) >= 1


class TestFileIntegrity:
    def test_missing_interior_critical(self, reviewer, tmp_book):
        (tmp_book / "interior.pdf").unlink()
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("interior.pdf is MISSING" in f.message for f in report.flags)
        assert not report.passed

    def test_tiny_interior_critical(self, reviewer, tmp_book):
        (tmp_book / "interior.pdf").write_bytes(b"tiny")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("suspiciously small" in f.message and "interior" in f.message for f in report.flags)

    def test_missing_cover_warning(self, reviewer, tmp_book):
        (tmp_book / "cover.pdf").unlink()
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("cover.pdf is missing" in f.message for f in report.flags)

    def test_missing_kdp_dir_critical(self, reviewer, tmp_book):
        import shutil
        shutil.rmtree(str(tmp_book / "kdp_upload_ready"))
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("kdp_upload_ready/" in f.message for f in report.flags)
        assert not report.passed

    def test_missing_required_files(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "keywords.txt").unlink()
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("keywords.txt" in f.message for f in report.flags)

    def test_missing_safety_guide_warning(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "content_safety_guide.txt").unlink()
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("content_safety_guide" in f.message for f in report.flags)


class TestCoverQuality:
    def test_large_cover_pdf_warning(self, reviewer, tmp_book):
        # Create a large (>50MB) fake cover
        (tmp_book / "cover.pdf").write_bytes(b"x" * (51 * 1024 * 1024))
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("very large" in f.message for f in report.flags if f.category == "cover")

    def test_no_cover_png_info(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        cover_flags = [f for f in report.flags if f.category == "cover"]
        # Should note no PNG preview
        png_flags = [f for f in cover_flags if "PNG" in f.message or "preview" in f.message]
        assert len(png_flags) >= 1

    def test_checks_run_includes_cover(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert "cover_quality" in report.checks_run


class TestDescriptionQuality:
    def test_caps_abuse(self, reviewer, tmp_book):
        desc = "THIS IS A GREAT BOOK FOR NURSES WHO LOVE PUZZLES AND WANT FUN GAMES EVERY DAY FOREVER"
        (tmp_book / "kdp_upload_ready" / "description.txt").write_text(desc, encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("ALL CAPS" in f.message for f in report.flags if f.category == "description")

    def test_bad_html_tags(self, reviewer, tmp_book):
        desc = 'A nice book <script>alert("xss")</script> for nurses with 100 puzzles included.'
        (tmp_book / "kdp_upload_ready" / "description.txt").write_text(desc, encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert any("HTML tags" in f.message for f in report.flags if f.category == "description")

    def test_allowed_html_ok(self, reviewer, tmp_book):
        desc = "A <b>great</b> book for <i>nurses</i> with <br> 100 puzzles. It is wonderful and fun."
        (tmp_book / "kdp_upload_ready" / "description.txt").write_text(desc, encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        html_flags = [f for f in report.flags if f.category == "description" and "HTML" in f.message]
        assert len(html_flags) == 0

    def test_checks_run_includes_description(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert "description_quality" in report.checks_run


# ══════════════════════════════════════════════════════════════════════
# Test: Repair engine
# ══════════════════════════════════════════════════════════════════════


class TestRepairEngine:
    def test_repair_banned_word(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses Damn Word Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        result = reviewer.repair(report)
        assert result.repairs_made >= 1
        assert any("damn" in a.description.lower() for a in result.actions)
        # Verify the word was actually removed from file
        title = (tmp_book / "kdp_upload_ready" / "title.txt").read_text(encoding="utf-8")
        assert "damn" not in title.lower()

    def test_repair_metadata_length(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text("A" * 250, encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        result = reviewer.repair(report)
        assert any("Truncated" in a.description for a in result.actions)
        title = (tmp_book / "kdp_upload_ready" / "title.txt").read_text(encoding="utf-8")
        assert len(title) <= 200

    def test_repair_misleading_claim(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Bestseller Nurses Word Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        result = reviewer.repair(report)
        assert any("misleading" in a.category for a in result.actions)
        title = (tmp_book / "kdp_upload_ready" / "title.txt").read_text(encoding="utf-8")
        assert "bestseller" not in title.lower()

    def test_repair_double_space(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses  Word  Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        result = reviewer.repair(report)
        title = (tmp_book / "kdp_upload_ready" / "title.txt").read_text(encoding="utf-8")
        assert "  " not in title

    def test_repair_missing_safety_guide(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "content_safety_guide.txt").unlink()
        report = reviewer.review(str(tmp_book), use_ollama=False)
        result = reviewer.repair(report)
        assert any("safety_guide" in a.description for a in result.actions)
        assert (tmp_book / "kdp_upload_ready" / "content_safety_guide.txt").exists()

    def test_repair_saves_reports(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses Damn Search", encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        reviewer.repair(report)
        assert (tmp_book / "kdp_upload_ready" / "repair_report.json").exists()
        assert (tmp_book / "kdp_upload_ready" / "repair_report.txt").exists()

    def test_unfixable_tracked(self, reviewer, tmp_book):
        # Missing interior is not auto-repairable
        (tmp_book / "interior.pdf").unlink()
        report = reviewer.review(str(tmp_book), use_ollama=False)
        result = reviewer.repair(report)
        assert len(result.unfixable) >= 1


# ══════════════════════════════════════════════════════════════════════
# Test: review_and_repair cycle
# ══════════════════════════════════════════════════════════════════════


class TestReviewAndRepair:
    def test_clean_book_single_round(self, reviewer, tmp_book):
        report, repair = reviewer.review_and_repair(str(tmp_book), use_ollama=False, max_rounds=3)
        assert report.passed
        assert repair.repairs_made == 0

    def test_repairs_applied_across_rounds(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses Damn Word Search", encoding="utf-8"
        )
        report, repair = reviewer.review_and_repair(str(tmp_book), use_ollama=False, max_rounds=3)
        # The banned word should have been repaired
        assert repair.repairs_made >= 1
        title = (tmp_book / "kdp_upload_ready" / "title.txt").read_text(encoding="utf-8")
        assert "damn" not in title.lower()

    def test_saves_final_reports(self, reviewer, tmp_book):
        reviewer.review_and_repair(str(tmp_book), use_ollama=False)
        kdp = tmp_book / "kdp_upload_ready"
        assert (kdp / "review_report.json").exists()
        assert (kdp / "review_report.txt").exists()
        assert (kdp / "repair_report.json").exists()
        assert (kdp / "repair_report.txt").exists()

    def test_report_json_valid(self, reviewer, tmp_book):
        reviewer.review_and_repair(str(tmp_book), use_ollama=False)
        data = json.loads((tmp_book / "kdp_upload_ready" / "review_report.json").read_text())
        assert "passed" in data
        assert "flags" in data
        assert "summary" in data
        assert "checks_run" in data


# ══════════════════════════════════════════════════════════════════════
# Test: fix_only method
# ══════════════════════════════════════════════════════════════════════


class TestFixOnly:
    def test_fix_only_repairs_and_reverifies(self, reviewer, tmp_book):
        (tmp_book / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses Damn Word Search", encoding="utf-8"
        )
        report, repair = reviewer.fix_only(str(tmp_book))
        # Repair was made
        assert repair.repairs_made >= 1
        # Final report reflects repaired state
        title = (tmp_book / "kdp_upload_ready" / "title.txt").read_text(encoding="utf-8")
        assert "damn" not in title.lower()

    def test_fix_only_saves_reports(self, reviewer, tmp_book):
        reviewer.fix_only(str(tmp_book))
        kdp = tmp_book / "kdp_upload_ready"
        assert (kdp / "review_report.json").exists()
        assert (kdp / "repair_report.json").exists()

    def test_fix_only_no_ollama(self, reviewer, tmp_book):
        report, _ = reviewer.fix_only(str(tmp_book))
        assert "ai_review" not in report.checks_run

    def test_fix_only_clean_book(self, reviewer, tmp_book):
        report, repair = reviewer.fix_only(str(tmp_book))
        assert report.passed
        assert repair.repairs_made == 0


# ══════════════════════════════════════════════════════════════════════
# Test: Cluster-level verification
# ══════════════════════════════════════════════════════════════════════


class TestClusterVerification:
    def test_review_cluster_runs_all_books(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        assert cr.total_books == 3
        assert len(cr.book_reports) == 3
        assert len(cr.book_repairs) == 3

    def test_review_cluster_saves_json(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        assert (cluster_dir / "cluster_review.json").exists()
        data = json.loads((cluster_dir / "cluster_review.json").read_text())
        assert "cluster_name" in data
        assert "book_reports" in data

    def test_cluster_consistency_checks_run(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        assert "cluster_consistency" in cr.checks_run
        assert "cluster_type_coverage" in cr.checks_run
        assert "cluster_keywords" in cr.checks_run

    def test_cluster_type_coverage_info(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        type_flags = [f for f in cr.cluster_flags if f.category == "cluster_types"]
        assert len(type_flags) == 1
        assert "3 type(s)" in type_flags[0].message

    def test_cluster_detects_duplicate_titles(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        # Make two books have the same title
        (book_dirs[1] / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses Word Search Puzzle Book", encoding="utf-8"
        )
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        dup_flags = [f for f in cr.cluster_flags if f.category == "cluster_duplicate"]
        assert len(dup_flags) >= 1
        assert dup_flags[0].severity == Severity.CRITICAL
        assert not cr.passed

    def test_cluster_detects_pricing_inconsistency(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        (book_dirs[0] / "kdp_upload_ready" / "price.txt").write_text("7.99", encoding="utf-8")
        (book_dirs[1] / "kdp_upload_ready" / "price.txt").write_text("9.99", encoding="utf-8")
        (book_dirs[2] / "kdp_upload_ready" / "price.txt").write_text("7.99", encoding="utf-8")
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        price_flags = [f for f in cr.cluster_flags if f.category == "cluster_pricing"]
        assert len(price_flags) >= 1

    def test_cluster_consistent_pricing_no_flag(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        price_flags = [f for f in cr.cluster_flags if f.category == "cluster_pricing"]
        assert len(price_flags) == 0

    def test_cluster_detects_mixed_niches(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        # Change one book's niche
        (book_dirs[2] / "kdp_upload_ready" / "build_log.txt").write_text(
            "niche: teachers\npuzzle_type: crossword\nstatus: success",
            encoding="utf-8",
        )
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        niche_flags = [f for f in cr.cluster_flags if f.category == "cluster_niche"]
        assert len(niche_flags) >= 1

    def test_cluster_detects_series_inconsistency(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        (book_dirs[2] / "kdp_upload_ready" / "build_log.txt").write_text(
            "niche: nurses\npuzzle_type: crossword\nstatus: success\nseries_name: Different Series",
            encoding="utf-8",
        )
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        series_flags = [f for f in cr.cluster_flags if f.category == "cluster_series"]
        assert len(series_flags) >= 1

    def test_cluster_all_pass_reports_passed(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        assert cr.passed
        assert cr.books_passed == 3
        assert "PASSED" in cr.summary

    def test_cluster_single_book_ok(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        # Cluster with only 1 book should still work (skip cross-book checks)
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(book_dirs[0])],
            use_ollama=False,
        )
        assert cr.total_books == 1
        assert cr.passed

    def test_cluster_per_book_repairs(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        # Add a banned word to one book
        (book_dirs[0] / "kdp_upload_ready" / "title.txt").write_text(
            "Nurses Damn Word Search", encoding="utf-8"
        )
        cr = reviewer.review_cluster(
            str(cluster_dir),
            [str(d) for d in book_dirs],
            use_ollama=False,
        )
        assert cr.total_repairs >= 1
        # The specific book's repair should have actions
        b0_folder = book_dirs[0].name
        assert cr.book_repairs[b0_folder].repairs_made >= 1


# ══════════════════════════════════════════════════════════════════════
# Test: Puzzle correctness — all puzzle types
# ══════════════════════════════════════════════════════════════════════


class TestPuzzleCorrectnessWordSearch:
    """Verify word search puzzle correctness checks."""

    def test_valid_word_search_passes(self, reviewer, tmp_book):
        grid = [
            ["N", "U", "R", "S", "E"],
            ["A", "B", "C", "D", "F"],
            ["G", "H", "I", "J", "K"],
            ["L", "M", "O", "P", "Q"],
            ["T", "V", "W", "X", "Y"],
        ]
        puzzle_data = {
            "puzzle_type": "word_search",
            "total_puzzles": 1,
            "word_list": ["NURSE"],
            "word_list_count": 1,
            "sample_puzzles": [{
                "grid": grid,
                "words": ["NURSE"],
                "answer_key": {"NURSE": [[0, 0], [0, 1], [0, 2], [0, 3], [0, 4]]},
            }],
            "stats": {"min_words_placed": 1},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) == 0

    def test_word_not_at_claimed_position(self, reviewer, tmp_book):
        grid = [
            ["X", "X", "X", "X", "X"],
            ["A", "B", "C", "D", "F"],
            ["G", "H", "I", "J", "K"],
            ["L", "M", "O", "P", "Q"],
            ["T", "V", "W", "X", "Y"],
        ]
        puzzle_data = {
            "puzzle_type": "word_search",
            "total_puzzles": 1,
            "word_list": ["NURSE"],
            "word_list_count": 1,
            "sample_puzzles": [{
                "grid": grid,
                "words": ["NURSE"],
                "answer_key": {"NURSE": [[0, 0], [0, 1], [0, 2], [0, 3], [0, 4]]},
            }],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1
        assert any("does not match grid" in f.message for f in critical)

    def test_empty_grid_flagged(self, reviewer, tmp_book):
        puzzle_data = {
            "puzzle_type": "word_search",
            "total_puzzles": 1,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{"grid": [], "words": [], "answer_key": {}}],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1


class TestPuzzleCorrectnessSudoku:
    """Verify sudoku puzzle correctness checks."""

    def test_valid_sudoku_passes(self, reviewer, tmp_book):
        # Minimal valid 9x9 sudoku solution
        solution = [
            [5, 3, 4, 6, 7, 8, 9, 1, 2],
            [6, 7, 2, 1, 9, 5, 3, 4, 8],
            [1, 9, 8, 3, 4, 2, 5, 6, 7],
            [8, 5, 9, 7, 6, 1, 4, 2, 3],
            [4, 2, 6, 8, 5, 3, 7, 9, 1],
            [7, 1, 3, 9, 2, 4, 8, 5, 6],
            [9, 6, 1, 5, 3, 7, 2, 8, 4],
            [2, 8, 7, 4, 1, 9, 6, 3, 5],
            [3, 4, 5, 2, 8, 6, 1, 7, 9],
        ]
        puzzle = [row[:] for row in solution]
        # Remove some cells to create the puzzle
        for r in range(9):
            for c in range(0, 9, 3):
                puzzle[r][c] = 0
        puzzle_data = {
            "puzzle_type": "sudoku",
            "total_puzzles": 1,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{"solution": solution, "puzzle": puzzle}],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) == 0

    def test_duplicate_row_flagged(self, reviewer, tmp_book):
        solution = [
            [5, 3, 4, 6, 7, 8, 9, 1, 2],
            [6, 7, 2, 1, 9, 5, 3, 4, 8],
            [1, 9, 8, 3, 4, 2, 5, 6, 7],
            [8, 5, 9, 7, 6, 1, 4, 2, 3],
            [4, 2, 6, 8, 5, 3, 7, 9, 1],
            [7, 1, 3, 9, 2, 4, 8, 5, 6],
            [9, 6, 1, 5, 3, 7, 2, 8, 4],
            [2, 8, 7, 4, 1, 9, 6, 3, 5],
            [3, 4, 5, 2, 8, 6, 1, 7, 9],
        ]
        # Introduce a duplicate in row 0
        solution[0][0] = solution[0][1]  # 3 appears twice in row 0
        puzzle_data = {
            "puzzle_type": "sudoku",
            "total_puzzles": 1,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{"solution": solution, "puzzle": []}],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1
        assert any("duplicate" in f.message.lower() or "row" in f.message.lower() for f in critical)

    def test_missing_solution_flagged(self, reviewer, tmp_book):
        puzzle_data = {
            "puzzle_type": "sudoku",
            "total_puzzles": 1,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{"solution": [], "puzzle": []}],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1


class TestPuzzleCorrectnessCrossword:
    """Verify crossword puzzle correctness checks."""

    def test_valid_crossword_passes(self, reviewer, tmp_book):
        solution = [
            ["N", "U", "R", "S", "E"],
            [".", ".", ".", ".", "."],
            [".", ".", ".", ".", "."],
            [".", ".", ".", ".", "."],
            [".", ".", ".", ".", "."],
        ]
        grid = [
            [" ", " ", " ", " ", " "],
            ["#", "#", "#", "#", "#"],
            ["#", "#", "#", "#", "#"],
            ["#", "#", "#", "#", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        puzzle_data = {
            "puzzle_type": "crossword",
            "total_puzzles": 1,
            "word_list": ["NURSE"],
            "word_list_count": 1,
            "sample_puzzles": [{
                "solution": solution,
                "grid": grid,
                "across_clues": {"1": ["NURSE", "A healthcare professional"]},
                "down_clues": {},
            }],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) == 0

    def test_no_clues_flagged(self, reviewer, tmp_book):
        puzzle_data = {
            "puzzle_type": "crossword",
            "total_puzzles": 1,
            "word_list": ["NURSE"],
            "word_list_count": 1,
            "sample_puzzles": [{
                "solution": [["N"]], "grid": [[" "]],
                "across_clues": {}, "down_clues": {},
            }],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1
        assert any("no clues" in f.message.lower() or "clue" in f.message.lower() for f in critical)

    def test_placeholder_clues_warned(self, reviewer, tmp_book):
        puzzle_data = {
            "puzzle_type": "crossword",
            "total_puzzles": 1,
            "word_list": ["NURSE", "CARE", "HEAL"],
            "word_list_count": 3,
            "sample_puzzles": [{
                "solution": [["N", "U", "R", "S", "E"]],
                "grid": [[" ", " ", " ", " ", " "]],
                "across_clues": {
                    "1": ["NURSE", "Clue for NURSE"],
                    "2": ["CARE", "Clue for CARE"],
                    "3": ["HEAL", "Clue for HEAL"],
                },
                "down_clues": {},
            }],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        warnings = [f for f in correctness_flags if f.severity == Severity.WARNING]
        assert len(warnings) >= 1
        assert any("placeholder" in f.message.lower() for f in warnings)


class TestPuzzleCorrectnessMaze:
    """Verify maze puzzle correctness checks."""

    def test_valid_maze_passes(self, reviewer, tmp_book):
        # Simple 5x5 maze: 0 = open, 1 = wall
        grid = [
            [0, 1, 0, 0, 0],
            [0, 1, 0, 1, 0],
            [0, 0, 0, 1, 0],
            [1, 1, 0, 0, 0],
            [0, 0, 0, 1, 0],
        ]
        solution_path = [[0, 0], [1, 0], [2, 0], [2, 1], [2, 2], [3, 2], [4, 2], [4, 1], [4, 0]]
        puzzle_data = {
            "puzzle_type": "maze",
            "total_puzzles": 1,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{
                "grid": grid,
                "entrance": [0, 0],
                "exit": [4, 0],
                "solution_path": solution_path,
            }],
            "stats": {"all_solvable": True, "count": 1, "solvable_count": 1},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) == 0

    def test_wall_entrance_flagged(self, reviewer, tmp_book):
        grid = [
            [1, 0, 0],
            [0, 0, 0],
            [0, 0, 0],
        ]
        puzzle_data = {
            "puzzle_type": "maze",
            "total_puzzles": 1,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{
                "grid": grid,
                "entrance": [0, 0],  # This is a wall
                "exit": [2, 2],
                "solution_path": [[0, 0], [1, 0]],
            }],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1
        assert any("is a wall" in f.message for f in critical)

    def test_no_solution_path_flagged(self, reviewer, tmp_book):
        grid = [
            [0, 0, 0],
            [0, 0, 0],
            [0, 0, 0],
        ]
        puzzle_data = {
            "puzzle_type": "maze",
            "total_puzzles": 1,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{
                "grid": grid,
                "entrance": [0, 0],
                "exit": [2, 2],
                "solution_path": [],
            }],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1
        assert any("no solution path" in f.message for f in critical)

    def test_non_adjacent_solution_flagged(self, reviewer, tmp_book):
        grid = [
            [0, 0, 0],
            [0, 0, 0],
            [0, 0, 0],
        ]
        puzzle_data = {
            "puzzle_type": "maze",
            "total_puzzles": 1,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{
                "grid": grid,
                "entrance": [0, 0],
                "exit": [2, 2],
                "solution_path": [[0, 0], [2, 2]],  # Jump — not adjacent
            }],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1
        assert any("not adjacent" in f.message for f in critical)

    def test_unsolvable_stats_flagged(self, reviewer, tmp_book):
        grid = [[0, 0], [0, 0]]
        puzzle_data = {
            "puzzle_type": "maze",
            "total_puzzles": 10,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [{
                "grid": grid, "entrance": [0, 0], "exit": [1, 1],
                "solution_path": [[0, 0], [0, 1], [1, 1]],
            }],
            "stats": {"all_solvable": False, "count": 10, "solvable_count": 8},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1
        assert any("unsolvable" in f.message.lower() or "no solution path" in f.message for f in critical)


class TestPuzzleCorrectnessCombo:
    """Verify combo (mixed puzzle type) correctness checks."""

    def test_combo_delegates_to_type_verifiers(self, reviewer, tmp_book):
        """Each puzzle in a combo should be verified by its type-specific checker."""
        grid = [
            ["N", "U", "R", "S", "E"],
            ["A", "B", "C", "D", "F"],
            ["G", "H", "I", "J", "K"],
            ["L", "M", "O", "P", "Q"],
            ["T", "V", "W", "X", "Y"],
        ]
        puzzle_data = {
            "puzzle_type": "combo",
            "total_puzzles": 2,
            "word_list": ["NURSE"],
            "word_list_count": 1,
            "sample_puzzles": [
                {
                    "_puzzle_type": "word_search",
                    "grid": grid,
                    "words": ["NURSE"],
                    "answer_key": {"NURSE": [[0, 0], [0, 1], [0, 2], [0, 3], [0, 4]]},
                },
                {
                    "_puzzle_type": "word_search",
                    "grid": grid,
                    "words": ["NURSE"],
                    "answer_key": {"NURSE": [[0, 0], [0, 1], [0, 2], [0, 3], [0, 4]]},
                },
            ],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert "puzzle_correctness" in report.checks_run
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        # Both puzzles are valid — no critical issues
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) == 0

    def test_combo_flags_bad_sub_puzzle(self, reviewer, tmp_book):
        """A bad sub-puzzle in a combo should be caught."""
        puzzle_data = {
            "puzzle_type": "combo",
            "total_puzzles": 2,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [
                {
                    "_puzzle_type": "word_search",
                    "grid": [],
                    "words": ["NURSE"],
                    "answer_key": {},
                },
            ],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1


class TestPuzzleCorrectnessZeroPuzzles:
    """Edge case: 0 puzzles should always be flagged."""

    def test_zero_puzzles_critical(self, reviewer, tmp_book):
        puzzle_data = {
            "puzzle_type": "word_search",
            "total_puzzles": 0,
            "word_list": [],
            "word_list_count": 0,
            "sample_puzzles": [],
            "stats": {},
        }
        (tmp_book / "puzzle_data.json").write_text(
            json.dumps(puzzle_data), encoding="utf-8"
        )
        report = reviewer.review(str(tmp_book), use_ollama=False)
        correctness_flags = [f for f in report.flags if f.category == "puzzle_correctness"]
        critical = [f for f in correctness_flags if f.severity == Severity.CRITICAL]
        assert len(critical) >= 1
        assert any("0 puzzles" in f.message for f in critical)

    def test_missing_puzzle_data_info(self, reviewer, tmp_book):
        """Books without puzzle_data.json should get an INFO flag, not a crash."""
        # Remove puzzle_data.json if it exists
        pd = tmp_book / "puzzle_data.json"
        if pd.exists():
            pd.unlink()
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert "puzzle_correctness" in report.checks_run
        info_flags = [
            f for f in report.flags
            if f.category == "puzzle_correctness" and f.severity == Severity.INFO
        ]
        assert len(info_flags) >= 1


class TestBulkClusterVerifyFix:
    """Ensure bulk cluster operations verify/fix ALL books and collect results."""

    def test_cluster_verify_runs_all_books(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        dirs_str = [str(d) for d in book_dirs]
        cluster_report = reviewer.review_cluster(str(cluster_dir), dirs_str,
                                                  use_ollama=False, max_rounds=1)
        # All 3 books should have been reviewed
        assert len(cluster_report.book_reports) == 3
        assert len(cluster_report.book_repairs) == 3
        # Each book should have checks run
        for folder, report in cluster_report.book_reports.items():
            assert len(report.checks_run) >= 5

    def test_cluster_fix_only_each_book(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        # fix_only should succeed without error for each book
        for bd in book_dirs:
            report, repair = reviewer.fix_only(str(bd))
            assert report is not None
            assert repair is not None

    def test_cluster_saves_report_json(self, reviewer, tmp_cluster):
        cluster_dir, book_dirs = tmp_cluster
        dirs_str = [str(d) for d in book_dirs]
        reviewer.review_cluster(str(cluster_dir), dirs_str,
                                use_ollama=False, max_rounds=1)
        report_path = cluster_dir / "cluster_review.json"
        assert report_path.exists()
        data = json.loads(report_path.read_text(encoding="utf-8"))
        assert "book_reports" in data
        assert "cluster_flags" in data

    def test_single_book_verify_saves_report(self, reviewer, tmp_book):
        report, repair = reviewer.review_and_repair(str(tmp_book), use_ollama=False, max_rounds=1)
        report_path = tmp_book / "kdp_upload_ready" / "review_report.json"
        assert report_path.exists()
        data = json.loads(report_path.read_text(encoding="utf-8"))
        assert "passed" in data
        assert "flags" in data


# ══════════════════════════════════════════════════════════════════════
# Test: Full integration — review all checks together
# ══════════════════════════════════════════════════════════════════════


class TestFullIntegration:
    def test_all_checks_run_on_clean_book(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        expected_checks = [
            "banned_words", "metadata_quality", "spelling",
            "niche_relevance", "file_integrity",
            "cover_quality", "cover_settings", "description_quality",
        ]
        for check in expected_checks:
            assert check in report.checks_run, f"Missing check: {check}"

    def test_multiple_issues_all_found(self, reviewer, tmp_book):
        kdp = tmp_book / "kdp_upload_ready"
        # Banned word + misleading + too long title
        (kdp / "title.txt").write_text("Bestseller " + "A" * 200, encoding="utf-8")
        # Missing description
        (kdp / "description.txt").write_text("", encoding="utf-8")
        # Missing interior
        (tmp_book / "interior.pdf").unlink()

        report = reviewer.review(str(tmp_book), use_ollama=False)
        categories = {f.category for f in report.flags}
        assert "misleading" in categories
        assert "metadata" in categories
        assert "files" in categories
        assert not report.passed

    def test_to_dict_serializable(self, reviewer, tmp_book):
        report = reviewer.review(str(tmp_book), use_ollama=False)
        d = report.to_dict()
        # Must be JSON-serializable
        serialized = json.dumps(d)
        assert isinstance(serialized, str)
        parsed = json.loads(serialized)
        assert parsed["passed"] == report.passed

    def test_full_cycle_on_bad_book(self, reviewer, tmp_book):
        kdp = tmp_book / "kdp_upload_ready"
        (kdp / "title.txt").write_text("Nurses Damn Word Search  Book", encoding="utf-8")
        (kdp / "content_safety_guide.txt").unlink()

        report, repair = reviewer.review_and_repair(str(tmp_book), use_ollama=False, max_rounds=3)
        # Issues should have been repaired
        assert repair.repairs_made >= 2  # banned word + safety guide at minimum
        # Final title should be clean
        title = (kdp / "title.txt").read_text(encoding="utf-8")
        assert "damn" not in title.lower()
        assert (kdp / "content_safety_guide.txt").exists()


# ── Cover settings and KDP dimension verification ────────────────────

class TestCoverSettings:
    """Verify _check_cover_settings catches regressions in layout, bleed, pricing."""

    def test_cover_settings_passes_with_current_config(self, reviewer, tmp_book):
        """The check should pass with actual project config files."""
        report = ReviewReport(book_dir=str(tmp_book))
        reviewer._check_cover_settings(report)
        assert "cover_settings" in report.checks_run
        critical = [f for f in report.flags
                    if f.category == "cover_settings" and f.severity == Severity.CRITICAL]
        assert len(critical) == 0, (
            f"cover_settings has CRITICAL flags with current config: "
            f"{[f.message for f in critical]}"
        )

    def test_cover_settings_in_review_flow(self, reviewer, tmp_book):
        """_check_cover_settings is included in the review() pipeline."""
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert "cover_settings" in report.checks_run


class TestKDPCoverDimensionsTight:
    """Verify tightened KDP cover dimension checks."""

    def test_exact_cover_width_formula_documented(self):
        """Ensure the reviewer uses the correct KDP cover width formula."""
        from src.publishing.reviewer import BookReviewer
        # Spine constant must match KDP white paper spec
        assert BookReviewer._KDP_SPINE_PER_PAGE == 0.002252
        assert BookReviewer._KDP_BLEED == 0.125

    def test_all_checks_run_includes_cover_settings(self, reviewer, tmp_book):
        """Full review includes cover_settings and kdp_compliance."""
        report = reviewer.review(str(tmp_book), use_ollama=False)
        assert "cover_settings" in report.checks_run

    def test_price_check_warns_wrong_6x9_price(self, reviewer, tmp_book):
        """6×9 books not at $9.99 or $12.99 should trigger WARNING."""
        kdp = tmp_book / "kdp_upload_ready"
        (kdp / "price.txt").write_text("6.99", encoding="utf-8")
        (kdp / "trim_size.txt").write_text("6.0x9.0", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        price_flags = [f for f in report.flags
                       if f.category == "kdp_compliance" and "price" in f.location.lower()]
        warnings = [f for f in price_flags if f.severity == Severity.WARNING]
        assert len(warnings) >= 1, "Should warn about non-standard 6×9 price"

    def test_price_check_ok_for_999(self, reviewer, tmp_book):
        """$9.99 for 6×9 should NOT trigger price warning."""
        kdp = tmp_book / "kdp_upload_ready"
        (kdp / "price.txt").write_text("9.99", encoding="utf-8")
        (kdp / "trim_size.txt").write_text("6.0x9.0", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        price_warns = [f for f in report.flags
                       if f.category == "kdp_compliance"
                       and "price" in f.location.lower()
                       and f.severity == Severity.WARNING]
        assert len(price_warns) == 0, "Should NOT warn about $9.99 on 6×9"

    def test_price_check_warns_wrong_8511_price(self, reviewer, tmp_book):
        """8.5×11 books not at $12.99 should trigger WARNING."""
        kdp = tmp_book / "kdp_upload_ready"
        (kdp / "price.txt").write_text("9.99", encoding="utf-8")
        (kdp / "trim_size.txt").write_text("8.5x11.0", encoding="utf-8")
        report = reviewer.review(str(tmp_book), use_ollama=False)
        price_flags = [f for f in report.flags
                       if f.category == "kdp_compliance" and "price" in f.location.lower()
                       and f.severity == Severity.WARNING]
        assert len(price_flags) >= 1, "Should warn about non-standard 8.5×11 price"
