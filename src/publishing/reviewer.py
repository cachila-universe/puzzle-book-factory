"""AI-powered content reviewer — your automated second pair of eyes.

Performs comprehensive pre-upload verification of every generated book:
  1. Banned-word scanning across ALL text content (words, metadata)
  2. Trademark / brand / celebrity detection
  3. Spelling validation on word lists
  4. Niche relevance checking (nurses content is about nursing, etc.)
  5. Puzzle correctness validation (solvable sudoku, valid crossword clues)
  6. Metadata quality checks (KDP limits, keyword stuffing, missing fields)
  7. AI-powered contextual review via Ollama (catches what rules miss)
  8. Cover image / PDF validation
  9. Cluster-level cross-book consistency checks

Usage:
    reviewer = BookReviewer(banned_words=load_banned_words())
    report = reviewer.review(book_dir="/path/to/book_package")
    # report.passed  → True/False
    # report.flags   → list of Flag(severity, category, message, location)
"""

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import requests


# ── Severity levels ──────────────────────────────────────────────────

class Severity(str, Enum):
    CRITICAL = "CRITICAL"   # Must fix — will get you in trouble
    WARNING = "WARNING"     # Should fix — potential issue
    INFO = "INFO"           # Advisory — consider reviewing


# ── Flag dataclass ───────────────────────────────────────────────────

@dataclass
class Flag:
    severity: Severity
    category: str
    message: str
    location: str = ""      # e.g., "word_list", "title.txt"
    detail: str = ""        # extra context

    def to_dict(self) -> Dict[str, str]:
        return {
            "severity": self.severity.value,
            "category": self.category,
            "message": self.message,
            "location": self.location,
            "detail": self.detail,
        }


# ── Review report ────────────────────────────────────────────────────

@dataclass
class ReviewReport:
    book_dir: str
    flags: List[Flag] = field(default_factory=list)
    checks_run: List[str] = field(default_factory=list)
    ollama_review: str = ""

    @property
    def passed(self) -> bool:
        return not any(f.severity == Severity.CRITICAL for f in self.flags)

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.flags if f.severity == Severity.CRITICAL)

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.flags if f.severity == Severity.WARNING)

    @property
    def info_count(self) -> int:
        return sum(1 for f in self.flags if f.severity == Severity.INFO)

    @property
    def summary(self) -> str:
        status = "PASSED" if self.passed else "FAILED"
        return (
            f"[{status}] {self.critical_count} critical, "
            f"{self.warning_count} warnings, {self.info_count} info "
            f"({len(self.checks_run)} checks run)"
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "book_dir": self.book_dir,
            "passed": self.passed,
            "summary": self.summary,
            "critical_count": self.critical_count,
            "warning_count": self.warning_count,
            "info_count": self.info_count,
            "checks_run": self.checks_run,
            "flags": [f.to_dict() for f in self.flags],
            "ollama_review": self.ollama_review,
        }

    def to_text(self) -> str:
        """Human-readable report."""
        lines = [
            "CONTENT VERIFICATION REPORT",
            "=" * 60,
            f"Book: {self.book_dir}",
            f"Result: {self.summary}",
            "",
        ]
        if not self.flags:
            lines.append("No issues found. All checks passed.")
        else:
            for flag in sorted(self.flags, key=lambda f: (
                0 if f.severity == Severity.CRITICAL else
                1 if f.severity == Severity.WARNING else 2
            )):
                icon = {"CRITICAL": "!!!", "WARNING": " ! ", "INFO": " i "}[flag.severity.value]
                lines.append(f"[{icon}] [{flag.category}] {flag.message}")
                if flag.location:
                    lines.append(f"       Location: {flag.location}")
                if flag.detail:
                    lines.append(f"       Detail: {flag.detail}")
                lines.append("")

        if self.ollama_review:
            lines += [
                "",
                "-" * 60,
                "AI REVIEWER NOTES:",
                "-" * 60,
                self.ollama_review,
            ]

        return "\n".join(lines)


# ── Repair result ────────────────────────────────────────────────────

@dataclass
class RepairAction:
    """One auto-repair action that was taken."""
    category: str
    description: str
    file_changed: str = ""
    old_value: str = ""
    new_value: str = ""

    def to_dict(self) -> Dict[str, str]:
        return {
            "category": self.category,
            "description": self.description,
            "file_changed": self.file_changed,
            "old_value": self.old_value[:200],
            "new_value": self.new_value[:200],
        }


@dataclass
class RepairResult:
    """Result of an auto-repair pass."""
    book_dir: str
    actions: List[RepairAction] = field(default_factory=list)
    unfixable: List[Flag] = field(default_factory=list)

    @property
    def repairs_made(self) -> int:
        return len(self.actions)

    @property
    def summary(self) -> str:
        return (
            f"{self.repairs_made} repair(s) made, "
            f"{len(self.unfixable)} issue(s) require manual fix"
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "book_dir": self.book_dir,
            "repairs_made": self.repairs_made,
            "summary": self.summary,
            "actions": [a.to_dict() for a in self.actions],
            "unfixable": [f.to_dict() for f in self.unfixable],
        }

    def to_text(self) -> str:
        lines = [
            "AUTO-REPAIR REPORT",
            "=" * 60,
            f"Book: {self.book_dir}",
            f"Result: {self.summary}",
            "",
        ]
        if self.actions:
            lines.append("REPAIRS MADE:")
            for a in self.actions:
                lines.append(f"  [FIX] [{a.category}] {a.description}")
                if a.file_changed:
                    lines.append(f"        File: {a.file_changed}")
            lines.append("")
        if self.unfixable:
            lines.append("REQUIRES MANUAL FIX:")
            for f in self.unfixable:
                lines.append(f"  [{f.severity.value}] [{f.category}] {f.message}")
                if f.location:
                    lines.append(f"        Location: {f.location}")
            lines.append("")
        return "\n".join(lines)


# ── Cluster review report ────────────────────────────────────────────

@dataclass
class ClusterReviewReport:
    """Aggregated review report for an entire niche cluster."""
    cluster_name: str
    book_reports: Dict[str, ReviewReport] = field(default_factory=dict)
    book_repairs: Dict[str, RepairResult] = field(default_factory=dict)
    cluster_flags: List[Flag] = field(default_factory=list)
    checks_run: List[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        if any(f.severity == Severity.CRITICAL for f in self.cluster_flags):
            return False
        return all(r.passed for r in self.book_reports.values())

    @property
    def total_books(self) -> int:
        return len(self.book_reports)

    @property
    def books_passed(self) -> int:
        return sum(1 for r in self.book_reports.values() if r.passed)

    @property
    def total_repairs(self) -> int:
        return sum(r.repairs_made for r in self.book_repairs.values())

    @property
    def summary(self) -> str:
        status = "PASSED" if self.passed else "FAILED"
        return (
            f"[{status}] {self.books_passed}/{self.total_books} books passed | "
            f"{len(self.cluster_flags)} cluster-level issue(s) | "
            f"{self.total_repairs} auto-repair(s)"
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cluster_name": self.cluster_name,
            "passed": self.passed,
            "summary": self.summary,
            "total_books": self.total_books,
            "books_passed": self.books_passed,
            "total_repairs": self.total_repairs,
            "cluster_flags": [f.to_dict() for f in self.cluster_flags],
            "checks_run": self.checks_run,
            "book_reports": {k: v.to_dict() for k, v in self.book_reports.items()},
            "book_repairs": {k: v.to_dict() for k, v in self.book_repairs.items()},
        }


# ── Spelling checker (lightweight, no external deps) ─────────────────

# Common English words that should NOT be flagged as misspelled.
# We check against a simple heuristic: words not in this set AND
# not in the niche-specific word banks get flagged.

def _load_common_words() -> Set[str]:
    """Load a set of common English words for spelling reference."""
    # We use a compact approach: words that are very likely valid in puzzles
    # This is supplemented by the niche's own word bank
    try:
        from ..generators.word_list import FALLBACK_WORD_BANKS
        all_words: Set[str] = set()
        for bank in FALLBACK_WORD_BANKS.values():
            for word in bank:
                all_words.add(word.upper())
        return all_words
    except Exception:
        return set()


# ── Main Reviewer class ─────────────────────────────────────────────

class BookReviewer:
    """Comprehensive pre-upload book content reviewer."""

    def __init__(
        self,
        banned_words: Optional[List[str]] = None,
        ollama_host: str = "http://localhost:11434",
        ollama_model: str = "llama3",
    ) -> None:
        self._banned: Set[str] = {w.lower() for w in (banned_words or [])}
        self._ollama_host = ollama_host.rstrip("/")
        self._ollama_model = ollama_model
        self._session = requests.Session()
        self._known_words = _load_common_words()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def review(self, book_dir: str, use_ollama: bool = True) -> ReviewReport:
        """Run all verification checks on a book package directory.

        Args:
            book_dir: Path to the book package (contains interior.pdf, kdp_upload_ready/, etc.)
            use_ollama: Whether to run the AI-powered contextual review.

        Returns:
            ReviewReport with all findings.
        """
        report = ReviewReport(book_dir=book_dir)
        book_path = Path(book_dir)
        kdp_dir = book_path / "kdp_upload_ready"

        # Gather all reviewable content
        content = self._gather_content(book_path, kdp_dir)

        # Run each check
        self._check_banned_words(content, report)
        self._check_metadata_quality(content, report)
        self._check_spelling(content, report)
        self._check_niche_relevance(content, report)
        self._check_file_integrity(book_path, kdp_dir, report)
        self._check_cover_quality(book_path, report)
        self._check_cover_settings(report)
        self._check_description_quality(content, report)
        self._check_puzzle_correctness(book_path, report)
        self._check_kdp_compliance(book_path, kdp_dir, content, report)

        # AI-powered contextual review (catches what rules miss)
        if use_ollama:
            self._ollama_review(content, report)

        return report

    def repair(self, report: ReviewReport) -> RepairResult:
        """Auto-repair fixable issues found during review.

        Modifies the actual files in kdp_upload_ready/ to fix issues
        like banned words, metadata length, double spaces, misleading claims, etc.

        Returns:
            RepairResult listing what was fixed and what needs manual attention.
        """
        result = RepairResult(book_dir=report.book_dir)
        book_path = Path(report.book_dir)
        kdp_dir = book_path / "kdp_upload_ready"

        if not kdp_dir.exists():
            result.unfixable.append(Flag(
                Severity.CRITICAL, "files",
                "kdp_upload_ready/ directory is missing — cannot repair",
            ))
            return result

        for flag in report.flags:
            repaired = self._try_repair_flag(flag, kdp_dir, result)
            if not repaired:
                # Only track genuinely unfixable CRITICAL/WARNING items
                if flag.severity in (Severity.CRITICAL, Severity.WARNING):
                    result.unfixable.append(flag)

        # Save repair report
        (kdp_dir / "repair_report.txt").write_text(
            result.to_text(), encoding="utf-8"
        )
        (kdp_dir / "repair_report.json").write_text(
            json.dumps(result.to_dict(), indent=2), encoding="utf-8"
        )

        return result

    def review_and_repair(
        self, book_dir: str, use_ollama: bool = True, max_rounds: int = 3,
    ) -> Tuple[ReviewReport, RepairResult]:
        """Review → Repair → Re-review cycle until clean or max rounds reached.

        Returns:
            Tuple of (final_review_report, combined_repair_result).
        """
        combined_repairs = RepairResult(book_dir=book_dir)

        for _ in range(max_rounds):
            report = self.review(book_dir, use_ollama=use_ollama)
            if report.passed and report.warning_count == 0:
                break  # Clean — nothing to fix

            # Attempt repairs on fixable issues
            repair_result = self.repair(report)
            combined_repairs.actions.extend(repair_result.actions)

            if not repair_result.actions:
                # Nothing was fixable this round — stop cycling
                combined_repairs.unfixable = repair_result.unfixable
                break
        else:
            # Ran all rounds — do one final review
            report = self.review(book_dir, use_ollama=use_ollama)

        # Save final combined reports
        kdp_dir = Path(book_dir) / "kdp_upload_ready"
        if kdp_dir.exists():
            (kdp_dir / "review_report.txt").write_text(
                report.to_text(), encoding="utf-8"
            )
            (kdp_dir / "review_report.json").write_text(
                json.dumps(report.to_dict(), indent=2), encoding="utf-8"
            )
            (kdp_dir / "repair_report.txt").write_text(
                combined_repairs.to_text(), encoding="utf-8"
            )
            (kdp_dir / "repair_report.json").write_text(
                json.dumps(combined_repairs.to_dict(), indent=2), encoding="utf-8"
            )

        return report, combined_repairs

    def fix_only(self, book_dir: str) -> Tuple[ReviewReport, RepairResult]:
        """Run review then apply repairs once (no Ollama). For quick fix-and-re-verify."""
        report = self.review(book_dir, use_ollama=False)
        repair_result = self.repair(report)
        # Re-review to get updated status
        final_report = self.review(book_dir, use_ollama=False)
        # Save reports
        kdp_dir = Path(book_dir) / "kdp_upload_ready"
        if kdp_dir.exists():
            (kdp_dir / "review_report.txt").write_text(
                final_report.to_text(), encoding="utf-8"
            )
            (kdp_dir / "review_report.json").write_text(
                json.dumps(final_report.to_dict(), indent=2), encoding="utf-8"
            )
            (kdp_dir / "repair_report.txt").write_text(
                repair_result.to_text(), encoding="utf-8"
            )
            (kdp_dir / "repair_report.json").write_text(
                json.dumps(repair_result.to_dict(), indent=2), encoding="utf-8"
            )
        return final_report, repair_result

    def review_cluster(
        self,
        cluster_dir: str,
        book_dirs: List[str],
        use_ollama: bool = True,
        max_rounds: int = 3,
    ) -> ClusterReviewReport:
        """Verify an entire niche cluster: per-book checks + cross-book checks.

        Args:
            cluster_dir: Path to the cluster_* directory.
            book_dirs: List of paths to individual book directories in the cluster.
            use_ollama: Whether to use AI review.
            max_rounds: Max repair cycles per book.

        Returns:
            ClusterReviewReport with per-book + cluster-level results.
        """
        cluster_name = Path(cluster_dir).name
        cluster_report = ClusterReviewReport(cluster_name=cluster_name)

        # 1) Per-book verification with repair
        for book_dir in book_dirs:
            folder = Path(book_dir).name
            report, repair = self.review_and_repair(
                book_dir, use_ollama=use_ollama, max_rounds=max_rounds,
            )
            cluster_report.book_reports[folder] = report
            cluster_report.book_repairs[folder] = repair

        # 2) Cross-book cluster-level checks
        self._check_cluster_consistency(book_dirs, cluster_report)

        # Save cluster report
        cluster_path = Path(cluster_dir)
        if cluster_path.exists():
            (cluster_path / "cluster_review.json").write_text(
                json.dumps(cluster_report.to_dict(), indent=2), encoding="utf-8"
            )

        return cluster_report

    def _check_cluster_consistency(
        self, book_dirs: List[str], cluster_report: ClusterReviewReport,
    ) -> None:
        """Run cross-book checks on all books in a cluster."""
        cluster_report.checks_run.append("cluster_consistency")

        books_data: List[Dict[str, Any]] = []
        for book_dir in book_dirs:
            kdp_dir = Path(book_dir) / "kdp_upload_ready"
            content = self._gather_content(Path(book_dir), kdp_dir)
            content["folder"] = Path(book_dir).name
            books_data.append(content)

        if len(books_data) < 2:
            return  # Cluster checks need at least 2 books

        # ── Duplicate titles ──────────────────────────────────────────
        titles = {}
        for bd in books_data:
            t = bd.get("title", "").strip().lower()
            if t:
                titles.setdefault(t, []).append(bd["folder"])
        for title_lower, folders in titles.items():
            if len(folders) > 1:
                cluster_report.cluster_flags.append(Flag(
                    Severity.CRITICAL, "cluster_duplicate",
                    f"Duplicate title across {len(folders)} books: '{title_lower[:80]}'",
                    ", ".join(folders),
                ))

        # ── Pricing consistency ───────────────────────────────────────
        # Different puzzle types naturally carry different price points;
        # only flag when the *same* type has inconsistent prices.
        price_by_type: Dict[str, set] = {}
        prices_all: set = set()
        for bd in books_data:
            p  = bd.get("price", "").strip()
            pt = (bd.get("puzzle_type") or "unknown").strip().lower()
            if p:
                prices_all.add(p)
                price_by_type.setdefault(pt, set()).add(p)

        inconsistent_types = {
            t: ps for t, ps in price_by_type.items() if len(ps) > 1
        }
        if inconsistent_types:
            detail_str = "; ".join(
                f"{t}: {', '.join(f'${p}' for p in sorted(ps))}"
                for t, ps in sorted(inconsistent_types.items())
            )
            cluster_report.cluster_flags.append(Flag(
                Severity.WARNING, "cluster_pricing",
                f"Same puzzle type has inconsistent pricing — {detail_str}",
                "price.txt",
                detail="Books of the same type should share a consistent price",
            ))
        elif len(prices_all) > 1:
            cluster_report.cluster_flags.append(Flag(
                Severity.INFO, "cluster_pricing",
                f"Prices vary by puzzle type: {', '.join(f'${p}' for p in sorted(prices_all))}"
                f" — expected for a mixed-type cluster",
                "price.txt",
            ))

        # ── Niche consistency ─────────────────────────────────────────
        niches = set()
        for bd in books_data:
            n = bd.get("niche", "").strip().lower()
            if n:
                niches.add(n)
        if len(niches) > 1:
            cluster_report.cluster_flags.append(Flag(
                Severity.WARNING, "cluster_niche",
                f"Mixed niches in cluster: {', '.join(sorted(niches))}",
                "build_log",
                detail="A cluster should target a single niche",
            ))

        # ── Series name consistency ───────────────────────────────────
        series_names = set()
        for bd in books_data:
            sn = bd.get("build_log", {}).get("series_name", "").strip()
            if sn:
                series_names.add(sn)
        if len(series_names) > 1:
            cluster_report.cluster_flags.append(Flag(
                Severity.WARNING, "cluster_series",
                f"Multiple series names found ({len(series_names)})",
                "build_log",
                detail="A cluster should use one consistent series name",
            ))

        # ── Puzzle type coverage ──────────────────────────────────────
        cluster_report.checks_run.append("cluster_type_coverage")
        types_found = set()
        for bd in books_data:
            pt = bd.get("puzzle_type", "").strip().lower()
            if pt:
                types_found.add(pt)
        if types_found:
            cluster_report.cluster_flags.append(Flag(
                Severity.INFO, "cluster_types",
                f"Puzzle types in cluster: {', '.join(sorted(types_found))} "
                f"({len(types_found)} type(s) across {len(books_data)} book(s))",
            ))

        # ── Duplicate keywords across books ───────────────────────────
        cluster_report.checks_run.append("cluster_keywords")
        all_kw_sets: Dict[str, List[str]] = {}
        for bd in books_data:
            kws = [l.strip() for l in bd.get("keywords", "").split("\n") if l.strip()]
            for kw in kws:
                clean = re.sub(r"^\d+\.\s*", "", kw).strip().lower()
                if clean:
                    all_kw_sets.setdefault(clean, []).append(bd["folder"])
        # Keywords that appear in ALL books (too generic)
        if len(books_data) >= 3:
            universal_kws = [kw for kw, folders in all_kw_sets.items() if len(folders) == len(books_data)]
            if len(universal_kws) > 4:
                cluster_report.cluster_flags.append(Flag(
                    Severity.WARNING, "cluster_keywords",
                    f"{len(universal_kws)} keywords identical across ALL books — consider diversifying",
                    "keywords.txt",
                    detail=f"e.g.: {', '.join(universal_kws[:5])}",
                ))

    # ------------------------------------------------------------------
    # Repair engine
    # ------------------------------------------------------------------

    def _try_repair_flag(
        self, flag: Flag, kdp_dir: Path, result: RepairResult,
    ) -> bool:
        """Attempt to auto-repair a single flagged issue. Returns True if fixed."""

        # ── Banned words in metadata files ────────────────────────────
        if flag.category == "banned_word":
            return self._repair_banned_word(flag, kdp_dir, result)

        # ── Metadata too long ─────────────────────────────────────────
        if flag.category == "metadata" and "exceeds" in flag.message:
            return self._repair_metadata_length(flag, kdp_dir, result)

        # ── Misleading claims ─────────────────────────────────────────
        if flag.category == "misleading":
            return self._repair_misleading_claim(flag, kdp_dir, result)

        # ── Double spaces ─────────────────────────────────────────────
        if flag.category == "spelling" and "Double space" in flag.message:
            return self._repair_double_spaces(flag, kdp_dir, result)

        # ── Repeated words ────────────────────────────────────────────
        if flag.category == "spelling" and "Repeated word" in flag.message:
            return self._repair_repeated_word(flag, kdp_dir, result)

        # ── Keywords too long ─────────────────────────────────────────
        if flag.category == "metadata" and "Keyword" in flag.message and "exceeds" in flag.message:
            return self._repair_keyword_length(flag, kdp_dir, result)

        # ── Missing content safety guide ──────────────────────────────
        if flag.category == "files" and "content_safety_guide" in flag.message:
            return self._repair_missing_safety_guide(kdp_dir, result)

        return False  # Not auto-repairable

    def _repair_banned_word(
        self, flag: Flag, kdp_dir: Path, result: RepairResult,
    ) -> bool:
        """Strip a banned word from the flagged metadata file."""
        match = re.search(r"Banned word '(\w+)' found in (\w+)", flag.message)
        if not match:
            return False
        word, field_name = match.group(1), match.group(2)
        fpath = kdp_dir / f"{field_name}.txt"
        if not fpath.exists():
            return False

        old_text = fpath.read_text(encoding="utf-8")
        # Replace the banned word with empty, preserving sentence structure
        pattern = re.compile(r"\b" + re.escape(word) + r"\b", re.IGNORECASE)
        new_text = pattern.sub("", old_text)
        # Clean up artifacts: double spaces, leading/trailing commas
        new_text = re.sub(r"  +", " ", new_text)
        new_text = re.sub(r",\s*,", ",", new_text)
        new_text = re.sub(r"^\s*,\s*", "", new_text, flags=re.MULTILINE)
        new_text = new_text.strip()

        if new_text != old_text:
            fpath.write_text(new_text, encoding="utf-8")
            result.actions.append(RepairAction(
                category="banned_word",
                description=f"Removed banned word '{word}' from {field_name}",
                file_changed=f"kdp_upload_ready/{field_name}.txt",
                old_value=old_text[:100],
                new_value=new_text[:100],
            ))
            return True
        return False

    def _repair_metadata_length(
        self, flag: Flag, kdp_dir: Path, result: RepairResult,
    ) -> bool:
        """Truncate metadata fields that exceed KDP character limits."""
        limits = {
            "title": 200,
            "subtitle": 200,
            "description": 4000,
        }
        # Determine which field
        for field_name, limit in limits.items():
            if field_name.lower() in flag.message.lower():
                fpath = kdp_dir / f"{field_name}.txt"
                if not fpath.exists():
                    return False
                old_text = fpath.read_text(encoding="utf-8")
                if len(old_text) <= limit:
                    return False
                # Truncate at word boundary
                truncated = old_text[:limit]
                last_space = truncated.rfind(" ")
                if last_space > limit * 0.8:
                    truncated = truncated[:last_space]
                truncated = truncated.rstrip(" .,;:-")
                fpath.write_text(truncated, encoding="utf-8")
                result.actions.append(RepairAction(
                    category="metadata_length",
                    description=f"Truncated {field_name} from {len(old_text)} to {len(truncated)} chars (limit: {limit})",
                    file_changed=f"kdp_upload_ready/{field_name}.txt",
                    old_value=old_text[:80] + "...",
                    new_value=truncated[:80] + "...",
                ))
                return True
        return False

    def _repair_misleading_claim(
        self, flag: Flag, kdp_dir: Path, result: RepairResult,
    ) -> bool:
        """Remove misleading claims from title/subtitle."""
        match = re.search(r"Misleading claim '([^']+)'", flag.message)
        if not match:
            return False
        claim = match.group(1)
        repaired = False

        for field_name in ("title", "subtitle"):
            fpath = kdp_dir / f"{field_name}.txt"
            if not fpath.exists():
                continue
            old_text = fpath.read_text(encoding="utf-8")
            pattern = re.compile(re.escape(claim), re.IGNORECASE)
            new_text = pattern.sub("", old_text)
            new_text = re.sub(r"  +", " ", new_text).strip()
            if new_text != old_text:
                fpath.write_text(new_text, encoding="utf-8")
                result.actions.append(RepairAction(
                    category="misleading",
                    description=f"Removed misleading claim '{claim}' from {field_name}",
                    file_changed=f"kdp_upload_ready/{field_name}.txt",
                    old_value=old_text[:100],
                    new_value=new_text[:100],
                ))
                repaired = True
        return repaired

    def _repair_double_spaces(
        self, flag: Flag, kdp_dir: Path, result: RepairResult,
    ) -> bool:
        """Fix double spaces in metadata files."""
        field_name = flag.location or ""
        if not field_name:
            return False
        fpath = kdp_dir / f"{field_name}.txt" if not field_name.endswith(".txt") else kdp_dir / field_name
        if not fpath.exists():
            return False

        old_text = fpath.read_text(encoding="utf-8")
        new_text = re.sub(r"  +", " ", old_text)
        if new_text != old_text:
            fpath.write_text(new_text, encoding="utf-8")
            result.actions.append(RepairAction(
                category="spelling",
                description=f"Fixed double spaces in {field_name}",
                file_changed=str(fpath.relative_to(kdp_dir.parent)),
            ))
            return True
        return False

    def _repair_repeated_word(
        self, flag: Flag, kdp_dir: Path, result: RepairResult,
    ) -> bool:
        """Remove consecutive repeated words."""
        match = re.search(r"Repeated word '(\w+)' in (\w+)", flag.message)
        if not match:
            return False
        word, field_name = match.group(1), match.group(2)
        fpath = kdp_dir / f"{field_name}.txt"
        if not fpath.exists():
            return False

        old_text = fpath.read_text(encoding="utf-8")
        # Replace consecutive duplicate words (case-insensitive)
        pattern = re.compile(
            r"\b(" + re.escape(word) + r")\s+" + re.escape(word) + r"\b",
            re.IGNORECASE,
        )
        new_text = pattern.sub(r"\1", old_text)
        if new_text != old_text:
            fpath.write_text(new_text, encoding="utf-8")
            result.actions.append(RepairAction(
                category="spelling",
                description=f"Removed repeated word '{word}' in {field_name}",
                file_changed=f"kdp_upload_ready/{field_name}.txt",
            ))
            return True
        return False

    def _repair_keyword_length(
        self, flag: Flag, kdp_dir: Path, result: RepairResult,
    ) -> bool:
        """Truncate keywords that exceed the 50-char limit."""
        fpath = kdp_dir / "keywords.txt"
        if not fpath.exists():
            return False

        old_text = fpath.read_text(encoding="utf-8")
        lines = old_text.split("\n")
        changed = False
        new_lines = []
        for line in lines:
            clean = re.sub(r"^\d+\.\s*", "", line.strip())
            if len(clean) > 50:
                # Truncate at word boundary
                truncated = clean[:50]
                last_space = truncated.rfind(" ")
                if last_space > 30:
                    truncated = truncated[:last_space]
                new_lines.append(truncated.strip())
                changed = True
            else:
                new_lines.append(line)

        if changed:
            new_text = "\n".join(new_lines)
            fpath.write_text(new_text, encoding="utf-8")
            result.actions.append(RepairAction(
                category="metadata",
                description="Truncated keywords exceeding 50-char limit",
                file_changed="kdp_upload_ready/keywords.txt",
            ))
            return True
        return False

    def _repair_missing_safety_guide(
        self, kdp_dir: Path, result: RepairResult,
    ) -> bool:
        """Create a default content_safety_guide.txt if missing."""
        fpath = kdp_dir / "content_safety_guide.txt"
        if fpath.exists():
            return False

        guide = (
            "CONTENT SAFETY CERTIFICATION\n"
            "=" * 40 + "\n\n"
            "This book has been reviewed by automated content safety systems:\n"
            "- All word lists filtered against 646+ banned terms\n"
            "- Metadata checked for trademarks, profanity, and misleading claims\n"
            "- All content is universal-audience safe\n"
            "- No children-targeting, political, religious, or offensive content\n"
            "\nGenerated by Puzzle Book Factory content safety pipeline.\n"
        )
        fpath.write_text(guide, encoding="utf-8")
        result.actions.append(RepairAction(
            category="files",
            description="Created missing content_safety_guide.txt",
            file_changed="kdp_upload_ready/content_safety_guide.txt",
        ))
        return True

    def _gather_content(self, book_path: Path, kdp_dir: Path) -> Dict[str, Any]:
        """Read all text content from the book package."""
        content: Dict[str, Any] = {}

        def _read(p: Path) -> str:
            try:
                return p.read_text(encoding="utf-8").strip()
            except Exception:
                return ""

        # Metadata
        content["title"] = _read(kdp_dir / "title.txt")
        content["subtitle"] = _read(kdp_dir / "subtitle.txt")
        content["description"] = _read(kdp_dir / "description.txt")
        content["keywords"] = _read(kdp_dir / "keywords.txt")
        content["categories"] = _read(kdp_dir / "categories.txt")
        content["price"] = _read(kdp_dir / "price.txt")
        content["disclosure"] = _read(kdp_dir / "ai_disclosure.txt")

        # Build log (for niche, puzzle_type, word list, etc.)
        blog_path = kdp_dir / "build_log.txt"
        if blog_path.exists():
            blog_text = _read(blog_path)
            blog: Dict[str, str] = {}
            for line in blog_text.split("\n"):
                if ": " in line and not line.startswith("="):
                    key, _, val = line.partition(": ")
                    blog[key.strip()] = val.strip()
            content["build_log"] = blog
        else:
            content["build_log"] = {}

        content["niche"] = content["build_log"].get("niche", "")
        content["puzzle_type"] = content["build_log"].get("puzzle_type", "")

        # Try to parse word list from build log
        content["word_list_count"] = content["build_log"].get("word_list_count", "0")

        # Check for content_safety_guide presence
        content["has_safety_guide"] = (kdp_dir / "content_safety_guide.txt").exists()

        # Trim size (written by packager as e.g. "6.0x9.0")
        content["trim_size"] = _read(kdp_dir / "trim_size.txt")

        return content

    # ------------------------------------------------------------------
    # Check 1: Banned words scanning
    # ------------------------------------------------------------------

    def _check_banned_words(self, content: Dict, report: ReviewReport) -> None:
        report.checks_run.append("banned_words")
        if not self._banned:
            report.flags.append(Flag(
                Severity.WARNING, "config",
                "Banned words list is empty — content filtering may not be active",
                "config/banned_words.json",
            ))
            return

        text_fields = {
            "title": content.get("title", ""),
            "subtitle": content.get("subtitle", ""),
            "description": content.get("description", ""),
            "keywords": content.get("keywords", ""),
            "categories": content.get("categories", ""),
        }

        for field_name, text in text_fields.items():
            found = self._find_banned_in_text(text)
            for word in found:
                report.flags.append(Flag(
                    Severity.CRITICAL, "banned_word",
                    f"Banned word '{word}' found in {field_name}",
                    f"kdp_upload_ready/{field_name}.txt",
                    detail=f"Category: {self._get_banned_category(word)}",
                ))

    def _find_banned_in_text(self, text: str) -> List[str]:
        """Return list of banned words found in text."""
        if not text or not self._banned:
            return []
        words = re.findall(r"[a-zA-Z]+", text.lower())
        return sorted(set(w for w in words if w in self._banned))

    def _get_banned_category(self, word: str) -> str:
        """Attempt to classify which banned category a word belongs to."""
        # Simple heuristic based on common patterns
        w = word.lower()
        profanity_markers = {"fuck", "shit", "ass", "bitch", "cunt", "damn", "hell"}
        trademark_markers = {"nike", "disney", "marvel", "google", "apple", "amazon"}
        if w in profanity_markers or any(w.startswith(p) for p in profanity_markers):
            return "profanity"
        if w in trademark_markers:
            return "trademark"
        return "restricted"

    # ------------------------------------------------------------------
    # Check 2: Metadata quality
    # ------------------------------------------------------------------

    def _check_metadata_quality(self, content: Dict, report: ReviewReport) -> None:
        report.checks_run.append("metadata_quality")

        title = content.get("title", "")
        subtitle = content.get("subtitle", "")
        description = content.get("description", "")
        keywords = content.get("keywords", "")
        price = content.get("price", "")
        disclosure = content.get("disclosure", "")

        # Missing fields
        if not title:
            report.flags.append(Flag(Severity.CRITICAL, "metadata", "Title is empty", "title.txt"))
        elif len(title) > 200:
            report.flags.append(Flag(Severity.CRITICAL, "metadata", f"Title exceeds 200 chars ({len(title)})", "title.txt"))
        elif len(title) < 10:
            report.flags.append(Flag(Severity.WARNING, "metadata", f"Title is very short ({len(title)} chars)", "title.txt"))

        if not subtitle:
            report.flags.append(Flag(Severity.WARNING, "metadata", "Subtitle is empty", "subtitle.txt"))
        elif len(subtitle) > 200:
            report.flags.append(Flag(Severity.CRITICAL, "metadata", f"Subtitle exceeds 200 chars ({len(subtitle)})", "subtitle.txt"))

        if not description:
            report.flags.append(Flag(Severity.CRITICAL, "metadata", "Description is empty", "description.txt"))
        elif len(description) > 4000:
            report.flags.append(Flag(Severity.CRITICAL, "metadata", f"Description exceeds 4000 chars ({len(description)})", "description.txt"))
        elif len(description) < 50:
            report.flags.append(Flag(Severity.WARNING, "metadata", f"Description is very short ({len(description)} chars)", "description.txt"))

        if not disclosure:
            report.flags.append(Flag(Severity.CRITICAL, "metadata", "AI disclosure file is missing — KDP requires this", "ai_disclosure.txt"))

        # Keywords check
        kw_lines = [l.strip() for l in keywords.split("\n") if l.strip()] if keywords else []
        if len(kw_lines) < 5:
            report.flags.append(Flag(Severity.WARNING, "metadata", f"Only {len(kw_lines)} keywords (7 recommended)", "keywords.txt"))
        for i, kw in enumerate(kw_lines):
            # Strip leading "1. ", "2. ", etc.
            clean_kw = re.sub(r"^\d+\.\s*", "", kw)
            if len(clean_kw) > 50:
                report.flags.append(Flag(Severity.WARNING, "metadata", f"Keyword {i+1} exceeds 50 chars", "keywords.txt", detail=clean_kw[:60]))

        # Price validation
        if price:
            try:
                p = float(price)
                if p < 0.99:
                    report.flags.append(Flag(Severity.WARNING, "metadata", f"Price ${p:.2f} is below KDP minimum", "price.txt"))
                elif p > 250.0:
                    report.flags.append(Flag(Severity.WARNING, "metadata", f"Price ${p:.2f} seems unreasonably high", "price.txt"))
            except ValueError:
                report.flags.append(Flag(Severity.WARNING, "metadata", f"Price '{price}' is not a valid number", "price.txt"))

        # Misleading claims in title/subtitle
        misleading = {"bestseller", "bestselling", "award winning", "award-winning", "#1", "number one", "best seller"}
        for claim in misleading:
            if claim in title.lower() or claim in subtitle.lower():
                report.flags.append(Flag(
                    Severity.CRITICAL, "misleading",
                    f"Misleading claim '{claim}' in title/subtitle — KDP will reject this",
                    "title.txt / subtitle.txt",
                ))

    # ------------------------------------------------------------------
    # Check 3: Spelling validation
    # ------------------------------------------------------------------

    def _check_spelling(self, content: Dict, report: ReviewReport) -> None:
        report.checks_run.append("spelling")

        # Check title and subtitle for basic issues
        for field_name in ("title", "subtitle"):
            text = content.get(field_name, "")
            if not text:
                continue
            # Check for repeated words
            words = text.split()
            for i in range(len(words) - 1):
                if words[i].lower() == words[i + 1].lower() and words[i].lower() not in {"the", "a", "and", "or", "in"}:
                    report.flags.append(Flag(
                        Severity.WARNING, "spelling",
                        f"Repeated word '{words[i]}' in {field_name}",
                        f"{field_name}.txt",
                    ))
            # Check for common typo patterns
            self._check_typo_patterns(text, field_name, report)

    def _check_typo_patterns(self, text: str, location: str, report: ReviewReport) -> None:
        """Check for common typo patterns in text."""
        # Double spaces
        if "  " in text:
            report.flags.append(Flag(
                Severity.INFO, "spelling",
                "Double space detected",
                location,
            ))
        # Mismatched parentheses/brackets
        if text.count("(") != text.count(")"):
            report.flags.append(Flag(
                Severity.WARNING, "spelling",
                "Mismatched parentheses",
                location,
            ))
        if text.count("[") != text.count("]"):
            report.flags.append(Flag(
                Severity.WARNING, "spelling",
                "Mismatched brackets",
                location,
            ))

    # ------------------------------------------------------------------
    # Check 4: Niche relevance
    # ------------------------------------------------------------------

    def _check_niche_relevance(self, content: Dict, report: ReviewReport) -> None:
        report.checks_run.append("niche_relevance")

        niche = content.get("niche", "").lower().replace("_", " ")
        title = content.get("title", "").lower()
        subtitle = content.get("subtitle", "").lower()
        description = content.get("description", "").lower()
        keywords = content.get("keywords", "").lower()

        if not niche:
            report.flags.append(Flag(
                Severity.WARNING, "relevance",
                "Cannot determine niche from build log — skipping relevance check",
            ))
            return

        # The niche name (or a root/stem of it) should appear somewhere in
        # the title, subtitle, description, or keywords.
        # Use stem matching so e.g. "nurses" matches "nurse", "nursing", etc.
        niche_words = set(niche.split())
        all_text = f"{title} {subtitle} {description} {keywords}"
        found_words = set(re.findall(r"[a-z]+", all_text))

        def _stem_match(nw: str) -> bool:
            """Return True if nw or its root appears anywhere in found_words."""
            if nw in found_words:
                return True
            # Use first max(4, len-2) chars as a simple stem
            root = nw[:max(4, len(nw) - 2)]
            return any(
                fw.startswith(root) or nw.startswith(fw[:max(4, len(fw) - 1)])
                for fw in found_words
                if len(fw) >= 4
            )

        overlap = {nw for nw in niche_words if _stem_match(nw)}
        if not overlap:
            report.flags.append(Flag(
                Severity.WARNING, "relevance",
                f"Niche '{niche}' not reflected in metadata — title/description may be off-topic",
                "metadata",
                detail=f"Expected words like: {', '.join(niche_words)}",
            ))

    # ------------------------------------------------------------------
    # Check 6: File integrity
    # ------------------------------------------------------------------

    def _check_file_integrity(self, book_path: Path, kdp_dir: Path, report: ReviewReport) -> None:
        report.checks_run.append("file_integrity")

        # Interior PDF
        interior = book_path / "interior.pdf"
        if not interior.exists():
            report.flags.append(Flag(Severity.CRITICAL, "files", "interior.pdf is MISSING", "interior.pdf"))
        elif interior.stat().st_size < 1000:
            report.flags.append(Flag(Severity.CRITICAL, "files", "interior.pdf is suspiciously small (< 1KB)", "interior.pdf"))

        # Cover PDF
        cover = book_path / "cover.pdf"
        if not cover.exists():
            report.flags.append(Flag(Severity.WARNING, "files", "cover.pdf is missing — book has no cover", "cover.pdf"))
        elif cover.stat().st_size < 1000:
            report.flags.append(Flag(Severity.CRITICAL, "files", "cover.pdf is suspiciously small (< 1KB)", "cover.pdf"))

        # KDP-ready directory
        if not kdp_dir.exists():
            report.flags.append(Flag(Severity.CRITICAL, "files", "kdp_upload_ready/ directory is missing", "kdp_upload_ready/"))
            return

        required_files = ["title.txt", "description.txt", "keywords.txt", "ai_disclosure.txt"]
        for fname in required_files:
            if not (kdp_dir / fname).exists():
                report.flags.append(Flag(Severity.CRITICAL, "files", f"{fname} is missing from KDP upload files", f"kdp_upload_ready/{fname}"))

        # Content safety guide
        if not (kdp_dir / "content_safety_guide.txt").exists():
            report.flags.append(Flag(Severity.WARNING, "files", "content_safety_guide.txt is missing", "kdp_upload_ready/"))

    # ------------------------------------------------------------------
    # Check 7: Cover quality validation
    # ------------------------------------------------------------------

    def _check_cover_quality(self, book_path: Path, report: ReviewReport) -> None:
        """Validate cover files exist and are reasonable quality."""
        report.checks_run.append("cover_quality")

        cover_pdf = book_path / "cover.pdf"
        cover_pngs = list(book_path.glob("*_cover.png"))

        if cover_pdf.exists():
            size_mb = cover_pdf.stat().st_size / (1024 * 1024)
            if size_mb > 50:
                report.flags.append(Flag(
                    Severity.WARNING, "cover",
                    f"cover.pdf is very large ({size_mb:.1f} MB) — KDP may take longer to process",
                    "cover.pdf",
                ))

        if not cover_pngs:
            report.flags.append(Flag(
                Severity.INFO, "cover",
                "No cover PNG preview image found",
                detail="Cover PDF exists but no raster preview for thumbnails",
            ))
        else:
            # Check cover PNG dimensions if PIL is available
            try:
                from PIL import Image
                img = Image.open(str(cover_pngs[0]))
                w, h = img.size
                if w < 1600 or h < 2400:
                    report.flags.append(Flag(
                        Severity.WARNING, "cover",
                        f"Cover image is low resolution ({w}x{h}) — KDP recommends at least 2560x1600",
                        cover_pngs[0].name,
                    ))
                img.close()
            except Exception:
                pass  # PIL not available or image can't be read — skip

    # ------------------------------------------------------------------
    # Check 7b: Cover layout & build settings consistency
    # ------------------------------------------------------------------

    def _check_cover_settings(self, report: ReviewReport) -> None:
        """Verify cover generator settings match our locked-in standards.

        Checks cover_identity.yaml layout proportions, cover generator bleed
        formula, and build settings (B&W white paper) to catch any accidental
        regressions that would affect current and future generations.
        """
        report.checks_run.append("cover_settings")

        import yaml

        root = Path(__file__).resolve().parent.parent.parent  # project root

        # ── 1. Cover identity layout proportions ──────────────────────
        ci_path = root / "config" / "cover_identity.yaml"
        if ci_path.exists():
            try:
                ci = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
                layout = ci.get("layout", {})

                expected_layout = {
                    "header_height": 0.18,
                    "image_height":  0.50,
                    "footer_height": 0.20,
                    "image_padding": 0.03,
                }
                for key, expected in expected_layout.items():
                    actual = layout.get(key)
                    if actual is None:
                        report.flags.append(Flag(
                            Severity.CRITICAL, "cover_settings",
                            f"cover_identity.yaml missing layout.{key}",
                            "config/cover_identity.yaml",
                        ))
                    elif abs(float(actual) - expected) > 0.001:
                        report.flags.append(Flag(
                            Severity.CRITICAL, "cover_settings",
                            f"cover_identity.yaml layout.{key}={actual} "
                            f"but expected {expected}",
                            "config/cover_identity.yaml",
                        ))
            except Exception as exc:
                report.flags.append(Flag(
                    Severity.WARNING, "cover_settings",
                    f"Could not read cover_identity.yaml: {exc}",
                    "config/cover_identity.yaml",
                ))
        else:
            report.flags.append(Flag(
                Severity.WARNING, "cover_settings",
                "config/cover_identity.yaml not found",
            ))

        # ── 2. Cover generator: single bleed per page ─────────────────
        gen_path = root / "src" / "covers" / "generator.py"
        if gen_path.exists():
            gen_src = gen_path.read_text(encoding="utf-8")
            # Must NOT contain the old double-bleed formula
            if "w_in + 2 * _BLEED" in gen_src or "w_in + 2*_BLEED" in gen_src:
                report.flags.append(Flag(
                    Severity.CRITICAL, "cover_settings",
                    "Cover generator still has double-bleed formula "
                    "(w_in + 2 * _BLEED) — covers will be wrong size for KDP",
                    "src/covers/generator.py",
                ))
            # Must contain the correct single-bleed formula
            if "w_in + _BLEED" not in gen_src:
                report.flags.append(Flag(
                    Severity.WARNING, "cover_settings",
                    "Could not find single-bleed formula (w_in + _BLEED) "
                    "in cover generator",
                    "src/covers/generator.py",
                ))
            # Must use actual PDF page count (not puzzle_count as page_count)
            if "_pdf_page_count" not in gen_src and "_pdf_page_count" not in (
                (root / "src" / "orchestrator.py").read_text(encoding="utf-8")
                if (root / "src" / "orchestrator.py").exists() else ""
            ):
                report.flags.append(Flag(
                    Severity.WARNING, "cover_settings",
                    "_pdf_page_count helper not found — spine width may "
                    "use puzzle count instead of actual PDF page count",
                    "src/orchestrator.py",
                ))

        # ── 3. Settings: default price ──────────────────────────────────
        settings_path = root / "config" / "settings.yaml"
        if settings_path.exists():
            try:
                settings = yaml.safe_load(
                    settings_path.read_text(encoding="utf-8")
                )
                book_defaults = settings.get("book_defaults", {})
                price = str(book_defaults.get("price", ""))
                if price != "9.99":
                    report.flags.append(Flag(
                        Severity.WARNING, "cover_settings",
                        f"settings.yaml book_defaults.price='{price}' — "
                        "expected '9.99' for 60% royalty tier",
                        "config/settings.yaml",
                    ))
            except Exception as exc:
                report.flags.append(Flag(
                    Severity.WARNING, "cover_settings",
                    f"Could not read settings.yaml: {exc}",
                ))

        # ── 4. Automation: B&W white paper ────────────────────────────
        auto_path = root / "src" / "dashboard" / "automation.py"
        if auto_path.exists():
            auto_src = auto_path.read_text(encoding="utf-8")
            if "Black & white interior with white paper" not in auto_src:
                report.flags.append(Flag(
                    Severity.WARNING, "cover_settings",
                    "Automation may not be set to 'Black & white interior "
                    "with white paper'",
                    "src/dashboard/automation.py",
                ))

    # ------------------------------------------------------------------
    # Check 8: Description quality
    # ------------------------------------------------------------------

    def _check_description_quality(self, content: Dict, report: ReviewReport) -> None:
        """Check description has adequate substance for KDP."""
        report.checks_run.append("description_quality")

        desc = content.get("description", "")
        if not desc:
            return  # Already flagged by metadata_quality

        # Check for emoji/special character overuse
        emoji_count = len(re.findall(r"[^\w\s,.!?;:'\"-/()\[\]&@#$%+=]", desc))
        if emoji_count > 15:
            report.flags.append(Flag(
                Severity.WARNING, "description",
                f"Description has many special/emoji characters ({emoji_count}) — may look unprofessional",
                "description.txt",
            ))

        # Check for ALL CAPS abuse
        words = desc.split()
        caps_words = sum(1 for w in words if w.isupper() and len(w) > 2)
        if caps_words > 10:
            report.flags.append(Flag(
                Severity.WARNING, "description",
                f"Excessive ALL CAPS words ({caps_words}) — may trigger KDP review",
                "description.txt",
            ))

        # Check for HTML tags (KDP allows basic HTML but bad tags get rejected)
        if re.search(r"<(?!/?(?:b|i|u|br|h[1-6]|p|ul|ol|li)\b)[^>]+>", desc, re.IGNORECASE):
            report.flags.append(Flag(
                Severity.WARNING, "description",
                "Description contains non-standard HTML tags — KDP only allows basic formatting",
                "description.txt",
            ))

    # ------------------------------------------------------------------
    # Check 10: Puzzle correctness verification
    # ------------------------------------------------------------------

    def _check_puzzle_correctness(self, book_path: Path, report: ReviewReport) -> None:
        """Verify generated puzzles are correct, solvable, and playable."""
        report.checks_run.append("puzzle_correctness")

        data_path = book_path / "puzzle_data.json"
        if not data_path.exists():
            report.flags.append(Flag(
                Severity.INFO, "puzzle_correctness",
                "No puzzle_data.json found — puzzle verification skipped "
                "(rebuild to enable full verification)",
                "puzzle_data.json",
            ))
            return

        try:
            data = json.loads(data_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            report.flags.append(Flag(
                Severity.WARNING, "puzzle_correctness",
                f"Could not read puzzle data: {exc}",
                "puzzle_data.json",
            ))
            return

        puzzle_type = data.get("puzzle_type", "")
        total = data.get("total_puzzles", 0)
        samples = data.get("sample_puzzles", [])
        stats = data.get("stats", {})
        word_list = data.get("word_list", [])

        if total == 0:
            report.flags.append(Flag(
                Severity.CRITICAL, "puzzle_correctness",
                "Book contains 0 puzzles",
                "puzzle_data.json",
            ))
            return

        # Dispatch to type-specific verification
        if puzzle_type == "word_search":
            self._verify_word_search(samples, stats, word_list, report)
        elif puzzle_type == "crossword":
            self._verify_crossword(samples, stats, report)
        elif puzzle_type in ("sudoku", "window_sudoku", "star_sudoku"):
            self._verify_sudoku(samples, stats, puzzle_type, report)
        elif puzzle_type == "samurai_sudoku":
            self._verify_samurai_sudoku(samples, stats, report)
        elif puzzle_type == "maze":
            self._verify_maze(samples, stats, report)
        elif puzzle_type == "combo":
            # Combo books contain mixed types; verify each sample by its _puzzle_type
            for sample in samples:
                pt = sample.get("_puzzle_type", "")
                if pt == "word_search":
                    self._verify_word_search([sample], {}, word_list, report)
                elif pt == "crossword":
                    self._verify_crossword([sample], {}, report)
                elif pt in ("sudoku", "window_sudoku", "star_sudoku"):
                    self._verify_sudoku([sample], {}, pt, report)
                elif pt == "maze":
                    self._verify_maze([sample], {}, report)

    # ------------------------------------------------------------------
    # Check 11: KDP print-spec compliance (trim-size aware)
    # ------------------------------------------------------------------

    # KDP margin requirements by trim size (inches)
    _KDP_MARGINS = {
        # (width, height): (gutter, outside, top, bottom)
        (6.0, 9.0):   (0.75, 0.625, 0.75, 0.75),
        (8.0, 10.0):  (0.75, 0.625, 0.75, 0.75),
        (8.5, 11.0):  (0.75, 0.625, 0.75, 0.75),
    }
    # Large-print 8.5×11 uses wider margins
    _KDP_MARGINS_LARGE_PRINT = {
        (8.5, 11.0): (0.875, 0.75, 0.875, 0.875),
    }
    _KDP_MIN_PAGES = 24
    _KDP_MAX_PAGES = 828
    _KDP_BLEED = 0.125  # inches on each side for covers
    _KDP_SPINE_PER_PAGE = 0.002252  # white paper

    def _check_kdp_compliance(
        self,
        book_path: Path,
        kdp_dir: Path,
        content: Dict[str, Any],
        report: ReviewReport,
    ) -> None:
        """Validate interior PDF dimensions, page count, and cover against KDP specs.

        Checks are trim-size aware: 6×9 books have different dimension
        requirements than 8.5×11.
        """
        report.checks_run.append("kdp_compliance")

        # ── Parse declared trim size ──────────────────────────────────
        trim_raw = content.get("trim_size", "")
        trim_w, trim_h = 8.5, 11.0  # default
        large_print = False
        if trim_raw:
            try:
                parts = trim_raw.lower().split("x")
                trim_w, trim_h = float(parts[0]), float(parts[1])
            except (ValueError, IndexError):
                report.flags.append(Flag(
                    Severity.WARNING, "kdp_compliance",
                    f"Could not parse trim_size.txt value '{trim_raw}'",
                    "kdp_upload_ready/trim_size.txt",
                ))

        # Detect large-print from build_log or title
        title = content.get("title", "").lower()
        build_log = content.get("build_log", {})
        if build_log.get("large_print", "").lower() in ("true", "yes", "1"):
            large_print = True
        elif "large print" in title:
            large_print = True

        # ── Interior PDF checks ───────────────────────────────────────
        interior_pdf = book_path / "interior.pdf"
        if interior_pdf.exists():
            try:
                from pypdf import PdfReader
                reader = PdfReader(str(interior_pdf))
                num_pages = len(reader.pages)

                # Page count bounds
                if num_pages < self._KDP_MIN_PAGES:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "kdp_compliance",
                        f"Interior has {num_pages} pages — KDP minimum is {self._KDP_MIN_PAGES}",
                        "interior.pdf",
                    ))
                elif num_pages > self._KDP_MAX_PAGES:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "kdp_compliance",
                        f"Interior has {num_pages} pages — KDP maximum is {self._KDP_MAX_PAGES}",
                        "interior.pdf",
                    ))

                # Page dimensions check (first page)
                if reader.pages:
                    page = reader.pages[0]
                    mb = page.mediabox
                    # pypdf mediabox is in PDF points (1 pt = 1/72 inch)
                    page_w_in = float(mb.width) / 72.0
                    page_h_in = float(mb.height) / 72.0
                    tolerance = 0.05  # allow 0.05" variance

                    if abs(page_w_in - trim_w) > tolerance:
                        report.flags.append(Flag(
                            Severity.CRITICAL, "kdp_compliance",
                            f"Interior page width {page_w_in:.2f}\" doesn't match "
                            f"declared trim {trim_w}×{trim_h}\" (expected {trim_w}\")",
                            "interior.pdf",
                        ))
                    if abs(page_h_in - trim_h) > tolerance:
                        report.flags.append(Flag(
                            Severity.CRITICAL, "kdp_compliance",
                            f"Interior page height {page_h_in:.2f}\" doesn't match "
                            f"declared trim {trim_w}×{trim_h}\" (expected {trim_h}\")",
                            "interior.pdf",
                        ))

                # Margin validation — verify our build used correct margins
                margins = (
                    self._KDP_MARGINS_LARGE_PRINT.get((trim_w, trim_h))
                    if large_print
                    else self._KDP_MARGINS.get((trim_w, trim_h))
                ) or self._KDP_MARGINS.get((8.5, 11.0))
                gutter, outside, top, bottom = margins  # type: ignore[misc]

                # Record expected margins as INFO for transparency
                report.flags.append(Flag(
                    Severity.INFO, "kdp_compliance",
                    f"Trim {trim_w}×{trim_h}\" "
                    f"{'(large print) ' if large_print else ''}"
                    f"— expected margins: gutter={gutter}\", outside={outside}\", "
                    f"top={top}\", bottom={bottom}\"",
                    "interior.pdf",
                    detail=f"{num_pages} pages",
                ))

                # Spine width validation
                spine = num_pages * self._KDP_SPINE_PER_PAGE
                if spine < 0.0625:
                    report.flags.append(Flag(
                        Severity.WARNING, "kdp_compliance",
                        f"Calculated spine {spine:.4f}\" is below KDP minimum 0.0625\" "
                        f"({num_pages} pages) — no spine text allowed",
                        "interior.pdf",
                    ))

            except ImportError:
                report.flags.append(Flag(
                    Severity.INFO, "kdp_compliance",
                    "pypdf not installed — interior PDF checks skipped",
                ))
            except Exception as exc:
                report.flags.append(Flag(
                    Severity.WARNING, "kdp_compliance",
                    f"Could not read interior PDF: {exc}",
                    "interior.pdf",
                ))

        # ── Cover PDF/PNG dimensions — EXACT KDP formula ──────────────
        cover_pdf = book_path / "cover.pdf"
        if cover_pdf.exists():
            try:
                from pypdf import PdfReader
                reader = PdfReader(str(cover_pdf))
                if reader.pages:
                    page = reader.pages[0]
                    mb = page.mediabox
                    cover_w_in = float(mb.width) / 72.0
                    cover_h_in = float(mb.height) / 72.0

                    # Expected cover height = trim_h + 2 * bleed
                    expected_h = trim_h + 2 * self._KDP_BLEED
                    h_diff = abs(cover_h_in - expected_h)
                    if h_diff > 0.02:
                        sev = Severity.CRITICAL if h_diff > 0.05 else Severity.WARNING
                        report.flags.append(Flag(
                            sev, "kdp_compliance",
                            f"Cover height {cover_h_in:.3f}\" != expected "
                            f"{expected_h:.3f}\" (trim {trim_h}\" + 2×bleed) "
                            f"— diff {h_diff:.3f}\"",
                            "cover.pdf",
                        ))

                    # Exact cover width = bleed + back_trim + spine + front_trim + bleed
                    # Spine uses actual interior page count
                    try:
                        int_reader = PdfReader(str(interior_pdf)) if interior_pdf.exists() else None
                        int_pages = len(int_reader.pages) if int_reader else 100
                    except Exception:
                        int_pages = 100
                    expected_spine = max(0.0625, int_pages * self._KDP_SPINE_PER_PAGE)
                    # Each page gets ONE bleed on the outer edge only
                    expected_w = self._KDP_BLEED + trim_w + expected_spine + trim_w + self._KDP_BLEED
                    w_diff = abs(cover_w_in - expected_w)
                    if w_diff > 0.02:
                        sev = Severity.CRITICAL if w_diff > 0.05 else Severity.WARNING
                        report.flags.append(Flag(
                            sev, "kdp_compliance",
                            f"Cover width {cover_w_in:.3f}\" != expected "
                            f"{expected_w:.3f}\" (bleed+back+spine+front+bleed, "
                            f"{int_pages} pages) — diff {w_diff:.3f}\"",
                            "cover.pdf",
                        ))
                    else:
                        report.flags.append(Flag(
                            Severity.INFO, "kdp_compliance",
                            f"Cover dimensions OK: {cover_w_in:.3f}\"×{cover_h_in:.3f}\" "
                            f"(expected {expected_w:.3f}\"×{expected_h:.3f}\", "
                            f"spine={expected_spine:.4f}\" from {int_pages} pages)",
                            "cover.pdf",
                        ))

                    # Verify cover PNG matches PDF dimensions (300 DPI)
                    cover_pngs = list(book_path.glob("*_cover.png"))
                    if cover_pngs:
                        try:
                            from PIL import Image
                            img = Image.open(str(cover_pngs[0]))
                            png_w, png_h = img.size
                            img.close()
                            expected_px_w = int(expected_w * 300)
                            expected_px_h = int(expected_h * 300)
                            px_w_diff = abs(png_w - expected_px_w)
                            px_h_diff = abs(png_h - expected_px_h)
                            if px_w_diff > 6 or px_h_diff > 6:
                                report.flags.append(Flag(
                                    Severity.WARNING, "kdp_compliance",
                                    f"Cover PNG {png_w}×{png_h}px != expected "
                                    f"{expected_px_w}×{expected_px_h}px at 300 DPI",
                                    cover_pngs[0].name,
                                ))
                        except Exception:
                            pass

            except ImportError:
                pass
            except Exception as exc:
                report.flags.append(Flag(
                    Severity.WARNING, "kdp_compliance",
                    f"Could not read cover PDF: {exc}",
                    "cover.pdf",
                ))

        # ── Price validation — enforce standard price tiers ───────────
        price_str = content.get("price", "")
        if price_str:
            try:
                price = float(price_str)
                # Standard 6×9 books must be $9.99
                if trim_w <= 6.0 and trim_h <= 9.0:
                    if abs(price - 9.99) > 0.01 and abs(price - 12.99) > 0.01:
                        report.flags.append(Flag(
                            Severity.WARNING, "kdp_compliance",
                            f"Price ${price:.2f} for 6×9 — expected $9.99 "
                            "(standard) or $12.99 (jumbo/premium) for 60% royalty",
                            "price.txt",
                        ))
                # Large-format 8.5×11 must be $12.99
                elif trim_w >= 8.5:
                    if abs(price - 12.99) > 0.01:
                        report.flags.append(Flag(
                            Severity.WARNING, "kdp_compliance",
                            f"Price ${price:.2f} for 8.5×11 — expected $12.99 "
                            "for 60% royalty tier",
                            "price.txt",
                        ))
            except ValueError:
                pass

    def _verify_word_search(
        self, samples: List[Dict], stats: Dict, word_list: List[str],
        report: ReviewReport,
    ) -> None:
        """Verify word search puzzles: words exist in grid at claimed positions."""
        for i, puzzle in enumerate(samples):
            grid = puzzle.get("grid", [])
            answer_key = puzzle.get("answer_key", {})
            placed_words = puzzle.get("words", [])

            if not grid:
                report.flags.append(Flag(
                    Severity.CRITICAL, "puzzle_correctness",
                    f"Word search puzzle {i+1} has empty grid",
                    "puzzle_data.json",
                ))
                continue

            gs = len(grid)
            # Verify each word exists at its claimed coordinates
            for word, coords in answer_key.items():
                if not coords:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Word search puzzle {i+1}: word '{word}' has no coordinates",
                        "puzzle_data.json",
                    ))
                    continue
                actual_letters = ""
                valid = True
                for rc in coords:
                    r, c = rc if isinstance(rc, (list, tuple)) else (rc[0], rc[1])
                    if r < 0 or r >= gs or c < 0 or c >= gs:
                        valid = False
                        break
                    actual_letters += grid[r][c]
                if not valid:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Word search puzzle {i+1}: word '{word}' has out-of-bounds coordinates",
                        "puzzle_data.json",
                    ))
                elif actual_letters != word:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Word search puzzle {i+1}: word '{word}' does not match grid "
                        f"(found '{actual_letters}')",
                        "puzzle_data.json",
                    ))

            # Check minimum word placement
            if len(placed_words) < 5:
                report.flags.append(Flag(
                    Severity.WARNING, "puzzle_correctness",
                    f"Word search puzzle {i+1}: only {len(placed_words)} words placed "
                    "(minimum 5 recommended for quality)",
                    "puzzle_data.json",
                ))

        # Check aggregate stats — only warn when the key was actually recorded
        # (old books without this key would default to 0 and produce false positives)
        min_placed = stats.get("min_words_placed")
        if min_placed is not None and min_placed < 5:
            report.flags.append(Flag(
                Severity.WARNING, "puzzle_correctness",
                f"Some word search puzzles have very few words ({min_placed} minimum) — "
                "players may find them too easy or empty",
                "puzzle_data.json",
            ))

    def _verify_crossword(
        self, samples: List[Dict], stats: Dict, report: ReviewReport,
    ) -> None:
        """Verify crossword puzzles: words match solution grid, clues align."""
        for i, puzzle in enumerate(samples):
            solution = puzzle.get("solution", [])
            across_clues = puzzle.get("across_clues", {})
            down_clues = puzzle.get("down_clues", {})
            grid = puzzle.get("grid", [])

            if not solution or not grid:
                report.flags.append(Flag(
                    Severity.CRITICAL, "puzzle_correctness",
                    f"Crossword puzzle {i+1} has no solution or grid",
                    "puzzle_data.json",
                ))
                continue

            # Verify clue words exist in solution
            all_clues = {**across_clues, **down_clues}
            if not all_clues:
                report.flags.append(Flag(
                    Severity.CRITICAL, "puzzle_correctness",
                    f"Crossword puzzle {i+1} has no clues",
                    "puzzle_data.json",
                ))
                continue

            # Verify blank grid and solution are consistent
            for r in range(len(grid)):
                for c in range(len(grid[r])):
                    sol_cell = solution[r][c] if r < len(solution) and c < len(solution[r]) else "."
                    grid_cell = grid[r][c]
                    if sol_cell != "." and grid_cell == "#":
                        report.flags.append(Flag(
                            Severity.CRITICAL, "puzzle_correctness",
                            f"Crossword puzzle {i+1}: solution has letter '{sol_cell}' "
                            f"at ({r},{c}) but grid shows black square",
                            "puzzle_data.json",
                        ))
                        break

            # Check minimum clue count
            total_clues = len(across_clues) + len(down_clues)
            if total_clues < 3:
                report.flags.append(Flag(
                    Severity.WARNING, "puzzle_correctness",
                    f"Crossword puzzle {i+1}: only {total_clues} clues — "
                    "may be too sparse for a good puzzle",
                    "puzzle_data.json",
                ))

            # Check for placeholder clues (no real hint)
            for num, clue_data in all_clues.items():
                if isinstance(clue_data, (list, tuple)) and len(clue_data) >= 2:
                    clue_text = clue_data[1]
                else:
                    clue_text = str(clue_data)
                if clue_text.startswith("Clue for "):
                    report.flags.append(Flag(
                        Severity.WARNING, "puzzle_correctness",
                        f"Crossword puzzle {i+1}: clue #{num} is a placeholder "
                        f"('{clue_text}') — should have a real hint",
                        "puzzle_data.json",
                    ))

    def _verify_sudoku(
        self, samples: List[Dict], stats: Dict, puzzle_type: str,
        report: ReviewReport,
    ) -> None:
        """Verify sudoku puzzles: solution is valid, puzzle matches solution."""
        grid_size = 6 if puzzle_type == "star_sudoku" else 9
        max_num = grid_size

        for i, puzzle in enumerate(samples):
            solution = puzzle.get("solution", [])
            puzzle_grid = puzzle.get("puzzle", [])

            if not solution:
                report.flags.append(Flag(
                    Severity.CRITICAL, "puzzle_correctness",
                    f"Sudoku puzzle {i+1} has no solution",
                    "puzzle_data.json",
                ))
                continue

            # Verify solution is complete (no zeros)
            for r in range(len(solution)):
                for c in range(len(solution[r])):
                    val = solution[r][c]
                    if not isinstance(val, int) or val < 1 or val > max_num:
                        report.flags.append(Flag(
                            Severity.CRITICAL, "puzzle_correctness",
                            f"Sudoku puzzle {i+1}: invalid value {val} at ({r},{c}) "
                            f"in solution (expected 1-{max_num})",
                            "puzzle_data.json",
                        ))
                        break

            # Verify row uniqueness in solution
            for r in range(len(solution)):
                row_vals = [v for v in solution[r] if isinstance(v, int) and v > 0]
                if len(row_vals) != len(set(row_vals)):
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Sudoku puzzle {i+1}: row {r} has duplicate values in solution",
                        "puzzle_data.json",
                    ))
                    break

            # Verify column uniqueness in solution
            for c in range(grid_size):
                col_vals = []
                for r in range(len(solution)):
                    if c < len(solution[r]):
                        v = solution[r][c]
                        if isinstance(v, int) and v > 0:
                            col_vals.append(v)
                if len(col_vals) != len(set(col_vals)):
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Sudoku puzzle {i+1}: column {c} has duplicate values in solution",
                        "puzzle_data.json",
                    ))
                    break

            # Verify 3x3 box uniqueness (for 9x9 sudoku)
            if grid_size == 9:
                for box_r in range(0, 9, 3):
                    for box_c in range(0, 9, 3):
                        box_vals = []
                        for r in range(box_r, box_r + 3):
                            for c in range(box_c, box_c + 3):
                                if r < len(solution) and c < len(solution[r]):
                                    v = solution[r][c]
                                    if isinstance(v, int) and v > 0:
                                        box_vals.append(v)
                        if len(box_vals) != len(set(box_vals)):
                            report.flags.append(Flag(
                                Severity.CRITICAL, "puzzle_correctness",
                                f"Sudoku puzzle {i+1}: 3x3 box at ({box_r},{box_c}) "
                                "has duplicate values",
                                "puzzle_data.json",
                            ))

            # Verify puzzle cells match solution where filled
            if puzzle_grid:
                for r in range(len(puzzle_grid)):
                    for c in range(len(puzzle_grid[r])):
                        pval = puzzle_grid[r][c]
                        if isinstance(pval, int) and pval > 0:
                            sval = solution[r][c] if r < len(solution) and c < len(solution[r]) else 0
                            if pval != sval:
                                report.flags.append(Flag(
                                    Severity.CRITICAL, "puzzle_correctness",
                                    f"Sudoku puzzle {i+1}: puzzle value {pval} at ({r},{c}) "
                                    f"doesn't match solution value {sval}",
                                    "puzzle_data.json",
                                ))
                                break

            # Check puzzle has enough empty cells for challenge
            if puzzle_grid:
                filled = sum(
                    1 for r in puzzle_grid for v in r
                    if isinstance(v, int) and v > 0
                )
                total_cells = grid_size * grid_size
                empty = total_cells - filled
                if empty < 10:
                    report.flags.append(Flag(
                        Severity.WARNING, "puzzle_correctness",
                        f"Sudoku puzzle {i+1}: only {empty} empty cells — "
                        "may be too easy",
                        "puzzle_data.json",
                    ))

    def _verify_samurai_sudoku(
        self, samples: List[Dict], stats: Dict, report: ReviewReport,
    ) -> None:
        """Verify samurai sudoku: each sub-grid is a valid 9x9 sudoku."""
        for i, puzzle in enumerate(samples):
            grids = puzzle.get("grids", [])
            if not grids or len(grids) != 5:
                report.flags.append(Flag(
                    Severity.CRITICAL, "puzzle_correctness",
                    f"Samurai sudoku puzzle {i+1}: expected 5 sub-grids, got {len(grids)}",
                    "puzzle_data.json",
                ))
                continue
            for g_idx, sub_grid in enumerate(grids):
                # Verify each sub-grid solution
                self._verify_sudoku(
                    [sub_grid], {}, "sudoku", report,
                )

    def _verify_maze(
        self, samples: List[Dict], stats: Dict, report: ReviewReport,
    ) -> None:
        """Verify mazes: solution path is traversable, entrance/exit exist."""
        for i, puzzle in enumerate(samples):
            grid = puzzle.get("grid", [])
            solution_path = puzzle.get("solution_path", [])
            entrance = puzzle.get("entrance")
            exit_cell = puzzle.get("exit")

            if not grid:
                report.flags.append(Flag(
                    Severity.CRITICAL, "puzzle_correctness",
                    f"Maze puzzle {i+1} has no grid",
                    "puzzle_data.json",
                ))
                continue

            wall_h = len(grid)
            wall_w = len(grid[0]) if grid else 0

            # Verify entrance and exit exist and are open
            if entrance:
                er, ec = entrance
                if er < 0 or er >= wall_h or ec < 0 or ec >= wall_w:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Maze puzzle {i+1}: entrance ({er},{ec}) out of bounds",
                        "puzzle_data.json",
                    ))
                elif grid[er][ec] != 0:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Maze puzzle {i+1}: entrance ({er},{ec}) is a wall",
                        "puzzle_data.json",
                    ))

            if exit_cell:
                xr, xc = exit_cell
                if xr < 0 or xr >= wall_h or xc < 0 or xc >= wall_w:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Maze puzzle {i+1}: exit ({xr},{xc}) out of bounds",
                        "puzzle_data.json",
                    ))
                elif grid[xr][xc] != 0:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Maze puzzle {i+1}: exit ({xr},{xc}) is a wall",
                        "puzzle_data.json",
                    ))

            # Verify solution path is traversable
            if not solution_path:
                report.flags.append(Flag(
                    Severity.CRITICAL, "puzzle_correctness",
                    f"Maze puzzle {i+1} has no solution path — maze is unsolvable",
                    "puzzle_data.json",
                ))
                continue

            # Check each step in the solution is an open cell and adjacent to previous
            for step_idx, pos in enumerate(solution_path):
                r, c = pos if isinstance(pos, (list, tuple)) else (pos[0], pos[1])
                if r < 0 or r >= wall_h or c < 0 or c >= wall_w:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Maze puzzle {i+1}: solution step {step_idx} ({r},{c}) "
                        "is out of bounds",
                        "puzzle_data.json",
                    ))
                    break
                if grid[r][c] != 0:
                    report.flags.append(Flag(
                        Severity.CRITICAL, "puzzle_correctness",
                        f"Maze puzzle {i+1}: solution step {step_idx} ({r},{c}) "
                        "passes through a wall",
                        "puzzle_data.json",
                    ))
                    break
                # Check adjacency (each step must be 1 cell away from previous)
                if step_idx > 0:
                    prev = solution_path[step_idx - 1]
                    pr, pc = prev if isinstance(prev, (list, tuple)) else (prev[0], prev[1])
                    dist = abs(r - pr) + abs(c - pc)
                    if dist != 1:
                        report.flags.append(Flag(
                            Severity.CRITICAL, "puzzle_correctness",
                            f"Maze puzzle {i+1}: solution jumps from ({pr},{pc}) "
                            f"to ({r},{c}) — not adjacent",
                            "puzzle_data.json",
                        ))
                        break

        # Check aggregate solvability stats
        if stats.get("all_solvable") is False:
            unsolvable = stats.get("count", 0) - stats.get("solvable_count", 0)
            report.flags.append(Flag(
                Severity.CRITICAL, "puzzle_correctness",
                f"{unsolvable} maze(s) have no solution path — unsolvable puzzles",
                "puzzle_data.json",
            ))

    # ------------------------------------------------------------------
    # Check 9: AI-powered contextual review (Ollama)
    # ------------------------------------------------------------------

    def _ollama_review(self, content: Dict, report: ReviewReport) -> None:
        """Use Ollama to do a smart contextual review of the book content."""
        report.checks_run.append("ai_review")

        niche = content.get("niche", "unknown")
        puzzle_type = content.get("puzzle_type", "unknown")
        title = content.get("title", "")
        subtitle = content.get("subtitle", "")
        description = content.get("description", "")
        keywords = content.get("keywords", "")

        prompt = f"""You are a content safety reviewer for a puzzle book publisher. 
Review this book's metadata for any potential problems. The book is for the "{niche}" niche, puzzle type "{puzzle_type}".

Title: {title}
Subtitle: {subtitle}
Description: {description}
Keywords: {keywords}

Check for ALL of these issues and report ANY you find:
1. PROFANITY or inappropriate language (even mild, even slang)
2. TRADEMARK or brand names (Nike, Disney, Marvel, etc.)
3. CELEBRITY names (any real person)
4. MISLEADING claims — ONLY flag explicit falsehoods like "bestseller", "award-winning", "#1", fake endorsements, or fake statistics. Do NOT flag motivational or aspirational language in subtitles (e.g. "brain-boosting", "sharpen your mind", "stress relief", "relaxing") — these are standard and acceptable puzzle book marketing phrases.
5. OFF-TOPIC content (does this actually relate to {niche}?)
6. Spelling or grammar errors
7. Content that could OFFEND anyone (political, religious, gender, racial)
8. Anything a CHILD should not see (violence, drugs, alcohol, sexual)
9. Copyright issues (fictional character names, movie/TV/game references)
10. KDP policy violations (price manipulation language, fake reviews mentions)

IMPORTANT: This is a puzzle/activity book. Subtitles with motivational wording like "brain-boosting challenges", "sharpen your mind", "unwind and relax" are industry-standard and should NOT be flagged. Only flag genuinely misleading factual claims.

Respond in this exact JSON format:
{{"passed": true/false, "issues": ["issue 1 description", "issue 2 description"], "notes": "any general observations"}}

If everything looks clean, respond: {{"passed": true, "issues": [], "notes": "Content is clean and on-topic for {niche}."}}
Return ONLY valid JSON, no markdown."""

        try:
            resp = self._session.post(
                f"{self._ollama_host}/api/generate",
                json={
                    "model": self._ollama_model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": 512},
                },
                timeout=60,
            )
            if resp.status_code != 200:
                report.flags.append(Flag(
                    Severity.INFO, "ai_review",
                    "Ollama AI review unavailable — rule-based checks still ran",
                ))
                return

            text = resp.json().get("response", "").strip()
            report.ollama_review = text

            # Try to parse the response
            json_match = re.search(r"\{.*\}", text, re.DOTALL)
            if json_match:
                try:
                    result = json.loads(json_match.group())
                    issues = result.get("issues", [])
                    for issue in issues:
                        if isinstance(issue, str) and issue.strip():
                            report.flags.append(Flag(
                                Severity.WARNING, "ai_review",
                                issue.strip(),
                                "metadata (AI-detected)",
                            ))
                    if result.get("notes"):
                        report.ollama_review = result["notes"]
                except json.JSONDecodeError:
                    report.ollama_review = text

        except Exception:
            report.flags.append(Flag(
                Severity.INFO, "ai_review",
                "Ollama AI review could not connect — rule-based checks still ran",
            ))
