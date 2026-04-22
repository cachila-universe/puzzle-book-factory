"""Orchestrator – coordinates the full puzzle book generation pipeline."""

import datetime
import json
import os
import threading
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .generators import (
    CrosswordGenerator,
    MazeGenerator,
    SudokuGenerator,
    WindowSudokuGenerator,
    StarSudokuGenerator,
    SamuraiSudokuGenerator,
    WordListGenerator,
    WordSearchGenerator,
)
from .metadata import DisclosureGenerator, MetadataEngine
from .metadata.templates import get_crossword_clues_batch_prompt
from .covers import CoverGenerator, CoverRecommender
from .covers import identity as cover_identity
from .layout import PDFBuilder
from .layout.ebook_builder import EbookBuilder, EBOOK_COMPATIBLE_TYPES
from .publishing import DailyLimiter, PackageBuilder, BookReviewer
from .cluster_builder import BookVariant, CHILDREN_AGE_RANGES, build_cluster_plan, print_cluster_plan
from .utils.helpers import (
    ensure_dir,
    generate_unique_id,
    get_project_root,
    load_banned_words,
    load_niches,
    load_settings,
    sanitize_filename,
)
from .utils.ollama_health import ensure_ollama

# Puzzle types that are purely algorithmic and never consume a word list.
# Generating a word list for these types wastes an Ollama call.
_NO_WORDLIST_TYPES = frozenset({
    "sudoku", "maze",
    "window_sudoku", "star_sudoku", "samurai_sudoku",
})

# Number of workers for CPU-bound parallel puzzle generation.
_PUZZLE_WORKERS = min(6, max(1, (os.cpu_count() or 1) - 2))

# Puzzle types slow enough to benefit from process-pool parallelism.
# Fast generators (sudoku <0.01s, maze <0.001s) are faster sequential.
_PARALLEL_SAFE_TYPES = frozenset({
    "window_sudoku", "samurai_sudoku",
})


def _generate_one_puzzle(args: tuple) -> Dict:
    """Top-level function for ProcessPoolExecutor — generates one puzzle.

    Accepts a tuple for pickle-ability:
      (puzzle_type, puzzle_seed, difficulty, puzzle_cfg)
    """
    puzzle_type, puzzle_seed, difficulty, puzzle_cfg = args

    if puzzle_type == "sudoku":
        diff = difficulty or "medium"
        gen = SudokuGenerator(difficulty=diff, seed=puzzle_seed)
        return gen.generate()

    elif puzzle_type == "window_sudoku":
        diff = difficulty or "medium"
        gen = WindowSudokuGenerator(difficulty=diff, seed=puzzle_seed)
        return gen.generate()

    elif puzzle_type == "star_sudoku":
        diff = difficulty or "medium"
        gen = StarSudokuGenerator(difficulty=diff, seed=puzzle_seed)
        return gen.generate()

    elif puzzle_type == "samurai_sudoku":
        diff = difficulty or "medium"
        gen = SamuraiSudokuGenerator(difficulty=diff, seed=puzzle_seed)
        return gen.generate()

    elif puzzle_type == "maze":
        maze_cfg = puzzle_cfg.get("maze", {})
        size = maze_cfg.get("default_size", 20)
        if difficulty == "hard":
            size = max(size, 30)
        elif difficulty == "easy":
            size = min(size, 15)
        gen = MazeGenerator(size=size, seed=puzzle_seed)
        return gen.generate()

    raise ValueError(f"Unsupported parallel type: {puzzle_type}")


class CancelledError(Exception):
    """Raised when a build job is cancelled by the user."""


class Orchestrator:
    """Coordinates all steps of the puzzle book production pipeline."""

    def __init__(self, settings: Optional[Dict] = None,
                 cancel_event: Optional[threading.Event] = None,
                 cover_layout: str = "framed",
                 image_style: str = "iconic") -> None:
        self._cancel_event = cancel_event
        self._cover_layout = cover_layout
        self._image_style = image_style
        try:
            self._settings = settings or load_settings()
        except Exception:
            self._settings = {}

        ollama_cfg = self._settings.get("ollama", {})
        self._ollama_host = ollama_cfg.get("host", "http://localhost:11434")
        self._ollama_model = ollama_cfg.get("metadata_model", "llama3")
        self._fallback = ollama_cfg.get("fallback_to_templates", True)

        book_cfg = self._settings.get("book_defaults", {})
        self._puzzle_count = book_cfg.get("puzzle_count", 100)
        self._author = book_cfg.get("author_name", "Puzzle Book Factory")
        self._price = book_cfg.get("price", "9.99")

        output_cfg = self._settings.get("output", {})
        self._output_base = str(
            get_project_root() / output_cfg.get("base_dir", "output")
        )
        log_file = str(
            get_project_root() / output_cfg.get("publish_log", "data/publish_log.json")
        )

        pub_cfg = self._settings.get("publishing", {})
        self._limiter = DailyLimiter(
            log_file=log_file,
            daily_limit=pub_cfg.get("daily_limit", 2),
            hard_limit=pub_cfg.get("hard_limit", 3),
            warn_at=pub_cfg.get("warn_at", 2),
        )

        # Niche-level word list cache — avoids redundant Ollama calls
        # in cluster/series builds where many books share the same niche.
        self._word_list_cache: Dict[str, List[str]] = {}
        self._http_session = __import__("requests").Session()

        covers_cfg = self._settings.get("covers", {})
        photos_dir = str(
            get_project_root() / covers_cfg.get("photos_directory", "assets/backgrounds/")
        )
        self._cover_generator = CoverGenerator(
            photos_dir=photos_dir,
            dpi=covers_cfg.get("dpi", 300),
            cancel_event=self._cancel_event,
        )
        self._cover_recommender = CoverRecommender()

        try:
            self._banned_words = load_banned_words()
        except Exception:
            self._banned_words = []

        self._metadata_engine = MetadataEngine(
            ollama_host=self._ollama_host,
            model=self._ollama_model,
            fallback=self._fallback,
            banned_words=self._banned_words,
        )
        self._disclosure_generator = DisclosureGenerator()

        self._reviewer = BookReviewer(
            banned_words=self._banned_words,
            ollama_host=self._ollama_host,
            ollama_model=self._ollama_model,
        )

    def _check_cancelled(self) -> None:
        """Raise CancelledError if the cancel event has been set."""
        if self._cancel_event is not None and self._cancel_event.is_set():
            raise CancelledError("Job cancelled by user")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build_book(
        self,
        niche: str,
        puzzle_type: str,
        seed: Optional[int] = None,
        override_limit: bool = False,
        shared_background=None,
    ) -> str:
        """Run the full pipeline for one book.

        Args:
            niche: Niche key (e.g. 'gardening').
            puzzle_type: One of word_search, sudoku, maze, crossword.
            seed: Optional RNG seed for reproducibility.
            override_limit: Skip daily limit check when True.

        Returns:
            Path to the completed package directory.

        Raises:
            RuntimeError: If the daily limit is exceeded or pipeline fails.
        """
        if not override_limit and not self._limiter.can_publish():
            raise RuntimeError(
                "Daily publishing limit reached. "
                "Use --override-limit to bypass (not recommended)."
            )

        book_id = generate_unique_id()
        _t_start = time.perf_counter()
        step_times: Dict[str, float] = {}
        build_log: Dict[str, Any] = {
            "book_id": book_id,
            "niche": niche,
            "puzzle_type": puzzle_type,
            "seed": seed,
            "started_at": datetime.datetime.utcnow().isoformat() + "Z",
        }
        build_warnings: List[str] = []

        output_dir = str(Path(self._output_base) / f"{niche}_{puzzle_type}_{book_id}")
        ensure_dir(output_dir)

        try:
            # Pre-flight: ensure Ollama is running (auto-restart if needed)
            ollama_ok, was_restarted = ensure_ollama(self._ollama_host)
            if not ollama_ok:
                build_warnings.append(
                    "[Ollama] Could not reach Ollama — all AI-generated content will use fallback templates."
                )
            elif was_restarted:
                build_warnings.append(
                    "[Ollama] Ollama was down and was auto-restarted."
                )

            # Derive branded identity for this book
            tier_color = cover_identity.derive_tier_color(puzzle_type)
            badge_label = cover_identity.derive_badge_label(puzzle_type)

            # Step 1 – Word list (skip for types that don't use words)
            _t_step = time.perf_counter()
            self._check_cancelled()
            self._current_niche = niche
            if puzzle_type in _NO_WORDLIST_TYPES:
                word_list = []
            else:
                word_list = self._generate_word_list(niche, puzzle_type,
                                                      _build_warnings=build_warnings)
            build_log["word_list_count"] = len(word_list)
            step_times["word_list"] = round(time.perf_counter() - _t_step, 2)

            # Step 2 – Metadata
            _t_step = time.perf_counter()
            self._check_cancelled()
            metadata = self._generate_metadata(niche, puzzle_type)
            if self._metadata_engine.used_fallback:
                build_warnings.append(
                    "[Metadata] Fallback metadata templates used — Ollama was unavailable."
                )
            build_log["metadata_title"] = metadata.get("title", "")
            metadata["price"] = self._price

            # A/B title variants for testing
            title_variants = self._metadata_engine.generate_title_variants(niche, puzzle_type)
            metadata["title_variants"] = title_variants
            step_times["metadata"] = round(time.perf_counter() - _t_step, 2)

            # Step 3 – Puzzles
            _t_step = time.perf_counter()
            self._check_cancelled()
            puzzles = self._generate_puzzles(word_list, puzzle_type, self._puzzle_count, seed,
                                                _build_warnings=build_warnings)
            build_log["puzzles_generated"] = len(puzzles)
            step_times["puzzles"] = round(time.perf_counter() - _t_step, 2)

            # Save puzzle data for verification
            self._save_puzzle_data(output_dir, puzzles, puzzle_type, word_list)

            # Step 4 – PDF (with tier colour consistency)
            _t_step = time.perf_counter()
            self._check_cancelled()
            pdf_path = self._generate_pdf(
                puzzles, puzzle_type, niche, metadata, output_dir,
                tier_color=tier_color,
            )
            build_log["interior_pdf"] = pdf_path
            step_times["pdf"] = round(time.perf_counter() - _t_step, 2)

            # Step 5 – Cover (with branded frame)
            _t_step = time.perf_counter()
            self._check_cancelled()
            cover_result = self._generate_cover(
                niche, puzzle_type, metadata, output_dir,
                shared_background=shared_background,
                tier_color=tier_color, badge_label=badge_label,
            )
            cover_pdf = cover_result.get("cover_pdf") if cover_result else None
            build_log["cover_pdf"] = cover_pdf or ""
            step_times["cover"] = round(time.perf_counter() - _t_step, 2)

            # Step 6 – Cover recommendation
            recommendation = self._cover_recommender.recommend(niche, puzzle_type)
            rec_md = self._cover_recommender.format_recommendation_md(
                recommendation, niche, puzzle_type
            )
            recommendation["markdown"] = rec_md

            # Step 7 – Disclosure
            disclosure = self._generate_disclosure(niche, puzzle_type)
            metadata["copyright_notice"] = disclosure.get("copyright_notice", "")
            metadata["disclosure_text"] = disclosure.get("kdp_text", "")

            # Step 8 – Package
            self._check_cancelled()
            _total_seconds = round(time.perf_counter() - _t_start, 2)
            build_log["completed_at"] = datetime.datetime.utcnow().isoformat() + "Z"
            build_log["generation_time_seconds"] = _total_seconds
            build_log["step_times"] = step_times
            build_log["status"] = "success"
            build_log["build_warnings"] = build_warnings

            package_dir = self._package(
                book_id=book_id,
                niche=niche,
                puzzle_type=puzzle_type,
                interior_pdf=pdf_path,
                cover_pdf=cover_pdf,
                cover_recommendation=recommendation,
                metadata=metadata,
                disclosure=disclosure,
                build_log=build_log,
            )

            # Record in publish log
            self._limiter.record_publish(book_id, niche, puzzle_type, package_dir)

            return package_dir

        except CancelledError:
            build_log["status"] = "cancelled"
            raise
        except Exception as exc:
            build_log["status"] = "failed"
            build_log["error"] = str(exc)
            build_log["traceback"] = traceback.format_exc()
            raise RuntimeError(f"Book build failed: {exc}") from exc

    def build_series(
        self, niche: str, override_limit: bool = False,
        shared_background=None,
    ) -> List[str]:
        """Build all recommended puzzle types for a niche.

        Uses the branded frame system with a shared SDXL background
        across all books in the series, and includes cross-promotion.

        Returns:
            List of completed package directory paths.
        """
        niches = load_niches()
        niche_info: Dict = {}
        for _cat, niche_map in niches.items():
            if isinstance(niche_map, dict) and niche in niche_map:
                niche_info = niche_map[niche]
                break

        puzzle_types = niche_info.get(
            "recommended_puzzles", ["word_search", "sudoku", "maze", "crossword"]
        )

        # Build BookVariant specs for each puzzle type
        variants = [
            BookVariant(
                puzzle_type=pt, niche=niche,
                label=f"{niche.replace('_', ' ').title()} {pt.replace('_', ' ').title()}",
                seed_offset=i * 1000,
            )
            for i, pt in enumerate(puzzle_types)
        ]

        # ── Two-phase build: Ollama first, then SDXL ──────────────
        # Phase 1 — Ollama content: word list + each variant's metadata,
        # puzzles, and interior PDF.
        shared_words = self._generate_word_list(niche, "word_search")

        # Build sibling list for cross-promotion (uploaded books only)
        siblings = self._build_sibling_list(variants)

        deferred: List[Dict[str, Any]] = []
        for i, variant in enumerate(variants):
            self._check_cancelled()
            if not override_limit and not self._limiter.can_publish():
                print(f"  [LIMIT] Daily limit reached after {len(deferred)} books.")
                break
            try:
                ctx = self.build_book_variant(
                    variant, override_limit=override_limit,
                    sibling_books=siblings,
                    shared_word_list=shared_words,
                    defer_cover=True,
                )
                deferred.append(ctx)
                print(f"  [OK] Content ready: {variant.puzzle_type}")
            except CancelledError:
                print(f"  [CANCELLED] Job cancelled after {len(deferred)} books.")
                break
            except Exception as exc:
                print(f"  [FAIL] {variant.puzzle_type}: {exc}")

        if not deferred:
            return []

        # Phase 2 — SDXL covers: generate shared background + covers.
        shared_bg = shared_background or self._generate_shared_background(
            niche, puzzle_types[0] if puzzle_types else "word_search",
        )

        results = []
        for i, ctx in enumerate(deferred):
            self._check_cancelled()
            pt = ctx["puzzle_type"]
            try:
                path = self._finalize_variant(ctx, shared_background=shared_bg)
                results.append(path)
                print(f"  [OK] {pt} → {path}")
            except CancelledError:
                print(f"  [CANCELLED] Job cancelled after {len(results)} covers.")
                break
            except Exception as exc:
                print(f"  [FAIL] Cover {pt}: {exc}")

        return results

    def generate_metadata_only(
        self, niche: str, puzzle_type: str
    ) -> Dict[str, Any]:
        """Generate and return metadata without building a full book."""
        return self._generate_metadata(niche, puzzle_type)

    # ------------------------------------------------------------------
    # Variant & cluster builders
    # ------------------------------------------------------------------

    def build_book_variant(
        self,
        variant: BookVariant,
        base_seed: int = 0,
        override_limit: bool = False,
        shared_background=None,
        sibling_books: Optional[List[Dict[str, str]]] = None,
        shared_word_list: Optional[List[str]] = None,
        defer_cover: bool = False,
    ) -> str:
        """Build a single book from a BookVariant spec.

        Handles all variant axes: difficulty, format, volume, combo,
        seasonal, sub-niche, and page count tiers. Uses the branded
        frame system with tier colours and cross-promotion.

        Args:
            defer_cover: If True, skip cover generation + packaging and
                return a context dict for later completion via
                ``_finalize_variant()``.  Used by cluster/series builds
                to separate Ollama (content) from SDXL (cover) phases.

        Returns:
            Path to the completed package directory (or context dict
            when ``defer_cover=True``).
        """
        if not override_limit and not self._limiter.can_publish():
            raise RuntimeError("Daily publishing limit reached.")

        book_id = generate_unique_id()
        seed = base_seed + variant.seed_offset
        niche = variant.effective_niche()
        puzzle_type = variant.puzzle_type
        puzzle_count = variant.puzzle_count

        # Derive branded identity from cover identity system
        variant_key = cover_identity.classify_variant(variant)
        tier_color = cover_identity.derive_tier_color(puzzle_type, variant_key)
        badge_label = cover_identity.derive_badge_label(puzzle_type, variant_key)

        # Slug for the output directory
        slug_parts = [variant.niche, puzzle_type]
        if variant.difficulty:
            slug_parts.append(variant.difficulty)
        if variant.volume > 1:
            slug_parts.append(f"vol{variant.volume}")
        if variant.format != "standard":
            slug_parts.append(variant.format)
        if variant.seasonal:
            slug_parts.append(variant.seasonal)
        if variant.sub_niche:
            slug_parts.append(variant.sub_niche)
        if variant.age_target:
            slug_parts.append(f"ages_{variant.age_target.replace('-', '_')}")
        slug_parts.append(book_id)
        output_dir = str(Path(self._output_base) / "_".join(slug_parts))
        ensure_dir(output_dir)

        # Children's content safety enforcement
        is_children = variant.age_target is not None
        age_cfg = CHILDREN_AGE_RANGES.get(variant.age_target, {}) if is_children else {}
        if is_children:
            # Force safe difficulty
            if not variant.difficulty:
                variant.difficulty = age_cfg.get("difficulty", "easy")

        _t_start = time.perf_counter()
        step_times: Dict[str, float] = {}
        build_log: Dict[str, Any] = {
            "book_id": book_id,
            "niche": variant.niche,
            "effective_niche": niche,
            "puzzle_type": puzzle_type,
            "variant_label": variant.label,
            "difficulty": variant.difficulty,
            "volume": variant.volume,
            "puzzle_count": puzzle_count,
            "format": variant.format,
            "seasonal": variant.seasonal,
            "sub_niche": variant.sub_niche,
            "age_target": variant.age_target,
            "is_children": is_children,
            "upload_order": variant.upload_order,
            "series_name": variant.series_name,
            "series_description": variant.series_description,
            "seed": seed,
            "started_at": datetime.datetime.utcnow().isoformat() + "Z",
        }
        build_warnings: List[str] = []

        try:
            # Pre-flight: ensure Ollama is running (auto-restart if needed)
            ollama_ok, was_restarted = ensure_ollama(self._ollama_host)
            if not ollama_ok:
                build_warnings.append(
                    "[Ollama] Could not reach Ollama — all AI-generated content will use fallback templates."
                )
            elif was_restarted:
                build_warnings.append(
                    "[Ollama] Ollama was down and was auto-restarted."
                )

            # Step 1 – Word list (skip for types that don't use words;
            #          reuse shared list from cluster/series when available)
            _t_step = time.perf_counter()
            self._check_cancelled()
            self._current_niche = niche
            if puzzle_type in _NO_WORDLIST_TYPES:
                word_list = []
            elif shared_word_list is not None:
                word_list = list(shared_word_list)
            else:
                word_list = self._generate_word_list(niche, puzzle_type,
                                                      _build_warnings=build_warnings)

            # Universal content safety: double-check banned-word filtering
            if self._banned_words:
                word_list = [
                    w for w in word_list
                    if w.lower() not in {b.lower() for b in self._banned_words}
                ]
                build_log["content_safety_filter"] = True

            build_log["word_list_count"] = len(word_list)
            step_times["word_list"] = round(time.perf_counter() - _t_step, 2)

            # Step 2 – Metadata (variant-aware)
            _t_step = time.perf_counter()
            self._check_cancelled()
            format_label = variant.format_label()
            metadata = self._metadata_engine.generate_variant(
                niche=variant.niche,
                puzzle_type=puzzle_type,
                difficulty=variant.difficulty,
                volume=variant.volume,
                puzzle_count=puzzle_count,
                format_label=format_label,
                seasonal=variant.seasonal,
                sub_niche=variant.sub_niche,
                combo_types=variant.combo_types or None,
                custom_label=variant.label,
                price=variant.price,
            )
            build_log["metadata_title"] = metadata.get("title", "")
            if self._metadata_engine.used_fallback:
                build_warnings.append(
                    "[Metadata] Fallback metadata templates used — Ollama was unavailable."
                )
            metadata["price"] = variant.price

            # A/B title variants for testing
            title_variants = self._metadata_engine.generate_title_variants(niche, puzzle_type)
            metadata["title_variants"] = title_variants
            step_times["metadata"] = round(time.perf_counter() - _t_step, 2)

            # Step 3 – Determine trim size (from variant spec)
            trim_size = variant.trim_size
            large_print = variant.format == "large_print"
            metadata["trim_size"] = list(trim_size)  # [w, h] for JSON serialization

            # Step 4 – Generate puzzles
            _t_step = time.perf_counter()
            self._check_cancelled()
            if puzzle_type == "combo":
                combo_types = variant.combo_types or ["word_search", "sudoku", "maze", "crossword"]
                build_log["combo_types"] = combo_types
                per_type = puzzle_count // len(combo_types)
                remainder = puzzle_count % len(combo_types)
                puzzle_groups: List[Tuple[str, List[Dict]]] = []
                type_seed_offset = 0

                for ct in combo_types:
                    ct_count = per_type + (1 if remainder > 0 else 0)
                    remainder = max(0, remainder - 1)
                    ct_seed = seed + type_seed_offset
                    ct_puzzles = self._generate_puzzles(
                        word_list, ct, ct_count, ct_seed,
                        difficulty=variant.difficulty,
                        _build_warnings=build_warnings,
                    )
                    puzzle_groups.append((ct, ct_puzzles))
                    type_seed_offset += 10000

                build_log["puzzles_generated"] = sum(len(p) for _, p in puzzle_groups)

                # Build combo PDF
                pdf_path = str(Path(output_dir) / "interior.pdf")
                builder = PDFBuilder(
                    output_path=pdf_path,
                    title=metadata.get("title", "Puzzle Book"),
                    author=self._author,
                    trim_size=trim_size,
                    large_print=large_print,
                    tier_color=tier_color,
                    sibling_books=sibling_books,
                    puzzle_type="combo",
                    niche=niche,
                )
                builder.build_combo(puzzle_groups, niche, metadata=metadata)
                build_log["interior_pdf"] = pdf_path

                # Save combo puzzle data for verification
                combo_puzzles = []
                for ct, plist in puzzle_groups:
                    for p in plist:
                        p_copy = dict(p)
                        p_copy["_puzzle_type"] = ct
                        combo_puzzles.append(p_copy)
                self._save_puzzle_data(output_dir, combo_puzzles, "combo", word_list)

            else:
                puzzles = self._generate_puzzles(
                    word_list, puzzle_type, puzzle_count, seed,
                    difficulty=variant.difficulty,
                    _build_warnings=build_warnings,
                )
                build_log["puzzles_generated"] = len(puzzles)

                # Save puzzle data for verification
                self._save_puzzle_data(output_dir, puzzles, puzzle_type, word_list)

                pdf_path = str(Path(output_dir) / "interior.pdf")
                builder = PDFBuilder(
                    output_path=pdf_path,
                    title=metadata.get("title", "Puzzle Book"),
                    author=self._author,
                    trim_size=trim_size,
                    large_print=large_print,
                    tier_color=tier_color,
                    sibling_books=sibling_books,
                    puzzle_type=puzzle_type,
                    niche=niche,
                )
                builder.build(puzzles, puzzle_type, niche, metadata=metadata)
                build_log["interior_pdf"] = pdf_path

                # Kindle ebook for compatible types (crossword)
                if puzzle_type in EBOOK_COMPATIBLE_TYPES:
                    ebook_path = str(Path(output_dir) / "ebook.html")
                    ebook = EbookBuilder(
                        output_path=ebook_path,
                        title=metadata.get("title", "Puzzle Book"),
                        author=self._author,
                        niche=niche,
                    )
                    ebook.build_crossword(puzzles, metadata=metadata)
                    build_log["ebook_html"] = ebook_path

            # Step 5 – Cover
            step_times["puzzles_and_pdf"] = round(time.perf_counter() - _t_step, 2)

            # ── Deferred cover mode (cluster/series two-phase builds) ──
            # When defer_cover=True, all Ollama-dependent work is done.
            # Return context so the caller can generate covers in a
            # separate SDXL phase without competing for GPU memory.
            if defer_cover:
                return {
                    "_deferred": True,
                    "variant": variant,
                    "book_id": book_id,
                    "niche": niche,
                    "puzzle_type": puzzle_type,
                    "puzzle_count": puzzle_count,
                    "output_dir": output_dir,
                    "metadata": metadata,
                    "build_log": build_log,
                    "build_warnings": build_warnings,
                    "step_times": step_times,
                    "tier_color": tier_color,
                    "badge_label": badge_label,
                    "variant_key": variant_key,
                    "is_children": is_children,
                    "pdf_path": pdf_path,
                    "trim_size": trim_size,
                    "_t_start": _t_start,
                }

            _t_step = time.perf_counter()
            self._check_cancelled()
            # If age_target is set, SDXL uses child-friendly prompt modifiers
            cover_age_target = variant.age_target if is_children else None
            # Use actual interior PDF page count for accurate spine width
            _cover_page_count = self._pdf_page_count(pdf_path) or puzzle_count
            cover_result = self._generate_cover(
                variant.niche, puzzle_type, metadata, output_dir,
                shared_background=shared_background,
                tier_color=tier_color,
                badge_label=badge_label,
                age_target=cover_age_target,
                variant_key=variant_key,
                page_count=_cover_page_count,
                trim_size=trim_size,
            )
            cover_pdf = cover_result.get("cover_pdf") if cover_result else None
            build_log["cover_pdf"] = cover_pdf or ""
            step_times["cover"] = round(time.perf_counter() - _t_step, 2)

            # Step 6 – Cover recommendation
            recommendation = self._cover_recommender.recommend(variant.niche, puzzle_type)
            rec_md = self._cover_recommender.format_recommendation_md(
                recommendation, variant.niche, puzzle_type
            )
            recommendation["markdown"] = rec_md

            # Step 7 – Disclosure
            disclosure = self._generate_disclosure(variant.niche, puzzle_type)
            metadata["copyright_notice"] = disclosure.get("copyright_notice", "")
            metadata["disclosure_text"] = disclosure.get("kdp_text", "")

            # Step 8 – Package
            self._check_cancelled()
            _total_seconds = round(time.perf_counter() - _t_start, 2)
            build_log["completed_at"] = datetime.datetime.utcnow().isoformat() + "Z"
            build_log["generation_time_seconds"] = _total_seconds
            build_log["step_times"] = step_times
            build_log["status"] = "success"
            build_log["build_warnings"] = build_warnings
            build_log["trim_size"] = list(trim_size)

            package_dir = self._package(
                book_id=book_id,
                niche=variant.niche,
                puzzle_type=puzzle_type,
                interior_pdf=pdf_path,
                cover_pdf=cover_pdf,
                cover_recommendation=recommendation,
                metadata=metadata,
                disclosure=disclosure,
                build_log=build_log,
                age_target=variant.age_target,
                output_dir=output_dir,
            )

            # Step 9 – Auto-review + repair (content verification)
            try:
                review_report, repair_result = self._reviewer.review_and_repair(
                    package_dir, use_ollama=True, max_rounds=3,
                )
                build_log["review_passed"] = review_report.passed
                build_log["review_summary"] = review_report.summary
                build_log["repairs_made"] = repair_result.repairs_made
                build_log["repair_summary"] = repair_result.summary
            except Exception:
                build_log["review_passed"] = None
                build_log["review_summary"] = "Review could not run"
                build_log["repairs_made"] = 0
                build_log["repair_summary"] = ""

            self._limiter.record_publish(book_id, variant.niche, puzzle_type, package_dir)
            return package_dir

        except CancelledError:
            build_log["status"] = "cancelled"
            raise
        except Exception as exc:
            build_log["status"] = "failed"
            build_log["error"] = str(exc)
            build_log["traceback"] = traceback.format_exc()
            raise RuntimeError(f"Variant build failed ({variant.label}): {exc}") from exc

    def _finalize_variant(
        self,
        ctx: Dict[str, Any],
        shared_background=None,
    ) -> str:
        """Complete cover generation + packaging for a deferred variant.

        Called during the SDXL phase of a two-phase cluster/series build,
        after all Ollama work is finished.

        Args:
            ctx: Context dict returned by ``build_book_variant(defer_cover=True)``.
            shared_background: Pre-generated SDXL background image.

        Returns:
            Path to the completed package directory.
        """
        variant = ctx["variant"]
        book_id = ctx["book_id"]
        niche = ctx["niche"]
        puzzle_type = ctx["puzzle_type"]
        puzzle_count = ctx["puzzle_count"]
        output_dir = ctx["output_dir"]
        metadata = ctx["metadata"]
        build_log = ctx["build_log"]
        build_warnings = ctx["build_warnings"]
        step_times = ctx["step_times"]
        tier_color = ctx["tier_color"]
        badge_label = ctx["badge_label"]
        variant_key = ctx["variant_key"]
        is_children = ctx["is_children"]
        pdf_path = ctx["pdf_path"]
        trim_size = ctx.get("trim_size", (6.0, 9.0))
        _t_start = ctx["_t_start"]

        _t_step = time.perf_counter()
        self._check_cancelled()
        cover_age_target = variant.age_target if is_children else None
        # Use actual interior PDF page count for accurate spine width
        _cover_page_count = self._pdf_page_count(pdf_path) or puzzle_count
        cover_result = self._generate_cover(
            niche, puzzle_type, metadata, output_dir,
            shared_background=shared_background,
            tier_color=tier_color,
            badge_label=badge_label,
            age_target=cover_age_target,
            variant_key=variant_key,
            page_count=_cover_page_count,
            trim_size=trim_size,
        )
        cover_pdf = cover_result.get("cover_pdf") if cover_result else None
        build_log["cover_pdf"] = cover_pdf or ""
        step_times["cover"] = round(time.perf_counter() - _t_step, 2)

        # Cover recommendation
        recommendation = self._cover_recommender.recommend(niche, puzzle_type)
        rec_md = self._cover_recommender.format_recommendation_md(
            recommendation, niche, puzzle_type
        )
        recommendation["markdown"] = rec_md

        # Disclosure
        disclosure = self._generate_disclosure(niche, puzzle_type)
        metadata["copyright_notice"] = disclosure.get("copyright_notice", "")
        metadata["disclosure_text"] = disclosure.get("kdp_text", "")

        # Package
        self._check_cancelled()
        _total_seconds = round(time.perf_counter() - _t_start, 2)
        build_log["completed_at"] = datetime.datetime.utcnow().isoformat() + "Z"
        build_log["generation_time_seconds"] = _total_seconds
        build_log["step_times"] = step_times
        build_log["status"] = "success"
        build_log["build_warnings"] = build_warnings
        build_log["trim_size"] = list(trim_size)

        package_dir = self._package(
            book_id=book_id,
            niche=niche,
            puzzle_type=puzzle_type,
            interior_pdf=pdf_path,
            cover_pdf=cover_pdf,
            cover_recommendation=recommendation,
            metadata=metadata,
            disclosure=disclosure,
            build_log=build_log,
            age_target=variant.age_target,
            output_dir=output_dir,
        )

        # Auto-review + repair
        try:
            review_report, repair_result = self._reviewer.review_and_repair(
                package_dir, use_ollama=True, max_rounds=3,
            )
            build_log["review_passed"] = review_report.passed
            build_log["review_summary"] = review_report.summary
            build_log["repairs_made"] = repair_result.repairs_made
            build_log["repair_summary"] = repair_result.summary
        except Exception:
            build_log["review_passed"] = None
            build_log["review_summary"] = "Review could not run"
            build_log["repairs_made"] = 0
            build_log["repair_summary"] = ""

        self._limiter.record_publish(book_id, niche, puzzle_type, package_dir)
        return package_dir

    def build_niche_cluster(
        self,
        niche: str,
        max_books: int = 22,
        base_seed: int = 0,
        override_limit: bool = False,
        dry_run: bool = False,
        shared_background=None,
    ) -> List[str]:
        """Build a full cluster of 15-22 variant books for a single niche.

        Args:
            niche: Niche key (e.g. 'nurses').
            max_books: Maximum number of variants to produce.
            base_seed: Base seed for reproducibility.
            override_limit: Bypass the daily publish limit.
            dry_run: If True, only print the plan without building.

        Returns:
            List of completed package directory paths.
        """
        variants = build_cluster_plan(niche, max_books=max_books)

        plan_text = print_cluster_plan(niche, variants)
        print(plan_text)

        if dry_run:
            return []

        # ── Two-phase build: Ollama first, then SDXL ──────────────
        # SDXL and Ollama compete for GPU memory on Apple Silicon.
        # Phase 1 generates all content (word lists, metadata, puzzles,
        # PDFs) using Ollama.  Phase 2 generates all covers using SDXL
        # after Ollama work is finished so the models never compete.

        # Phase 1 — Ollama content: word list + each variant's metadata,
        # puzzles, and interior PDF.
        shared_words = self._generate_word_list(niche, "word_search")

        # Build sibling list for cross-promotion
        siblings = self._build_sibling_list(variants)

        deferred: List[Dict[str, Any]] = []
        for i, variant in enumerate(variants, start=1):
            self._check_cancelled()
            if not override_limit and not self._limiter.can_publish():
                print(f"\n  [LIMIT] Daily limit reached after {len(deferred)} books.")
                break

            print(f"\n  [{i}/{len(variants)}] Content: {variant.label}")
            try:
                ctx = self.build_book_variant(
                    variant, base_seed=base_seed, override_limit=override_limit,
                    sibling_books=siblings,
                    shared_word_list=shared_words,
                    defer_cover=True,
                )
                deferred.append(ctx)
                print(f"  ✅ Content ready")
            except CancelledError:
                print(f"\n  [CANCELLED] Job cancelled after {len(deferred)} books.")
                break
            except Exception as exc:
                print(f"  ❌ Failed: {exc}")

        if not deferred:
            print("\n  Cluster complete: 0 books built.")
            return []

        # Phase 2 — SDXL covers: generate shared background + each
        # variant's cover, packaging, and review.
        print(f"\n  Generating shared SDXL background …")
        shared_bg = shared_background or self._generate_shared_background(
            niche, variants[0].puzzle_type if variants else "word_search",
        )

        results: List[str] = []
        for i, ctx in enumerate(deferred, start=1):
            self._check_cancelled()
            label = ctx["variant"].label
            print(f"\n  [{i}/{len(deferred)}] Cover: {label}")
            try:
                path = self._finalize_variant(ctx, shared_background=shared_bg)
                results.append(path)
                print(f"  ✅ → {path}")
            except CancelledError:
                print(f"\n  [CANCELLED] Job cancelled after {len(results)} covers.")
                break
            except Exception as exc:
                print(f"  ❌ Cover failed: {exc}")

        print(f"\n  Cluster complete: {len(results)}/{len(variants)} books built.")
        return results

    def regenerate_interior(self, book_dir: str) -> str:
        """Re-generate only the interior (puzzles + PDF) for an existing book.

        The cover, metadata, and package structure are preserved.  Only
        puzzles are re-generated and a new interior PDF is produced.

        Args:
            book_dir: Path to the existing book package directory.

        Returns:
            Path to the updated book directory.
        """
        book_path = Path(book_dir)
        kdp_dir = book_path / "kdp_upload_ready"

        # Load metadata — try JSON at root, then reconstruct from KDP text files
        metadata_path = book_path / "metadata.json"
        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        elif kdp_dir.exists():
            metadata = {}
            for fname, key in [("title.txt", "title"), ("subtitle.txt", "subtitle"),
                                ("description.txt", "description"), ("price.txt", "price")]:
                fp = kdp_dir / fname
                if fp.exists():
                    metadata[key] = fp.read_text(encoding="utf-8").strip()
            kw_path = kdp_dir / "keywords.txt"
            if kw_path.exists():
                import re as _re
                metadata["keywords"] = [
                    _re.sub(r"^\d+\.\s*", "", line).strip()
                    for line in kw_path.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
        else:
            raise FileNotFoundError(f"No metadata found in {book_dir}")

        # Load build log — try JSON in kdp_upload_ready, then root, then parse txt
        old_build_log: Dict[str, Any] = {}
        for log_candidate in [kdp_dir / "build_log.json", book_path / "build_log.json"]:
            if log_candidate.exists():
                try:
                    old_build_log = json.loads(log_candidate.read_text(encoding="utf-8"))
                    break
                except Exception:
                    pass

        niche = old_build_log.get("niche") or old_build_log.get("effective_niche") or "general"
        puzzle_type = old_build_log.get("puzzle_type", "word_search")
        puzzle_count = old_build_log.get("puzzle_count") or self._puzzle_count
        seed = old_build_log.get("seed")
        difficulty = old_build_log.get("difficulty")
        tier_color = cover_identity.derive_tier_color(puzzle_type)
        saved_trim = old_build_log.get("trim_size")
        trim_size = tuple(saved_trim) if saved_trim and len(saved_trim) == 2 else (6.0, 9.0)
        large_print = old_build_log.get("format") == "large_print"

        build_warnings: List[str] = []
        self._current_niche = niche

        # Pre-flight: ensure Ollama is running
        ollama_ok, was_restarted = ensure_ollama(self._ollama_host)
        if not ollama_ok:
            build_warnings.append(
                "[Ollama] Could not reach Ollama — regenerated content will use fallback templates."
            )
        elif was_restarted:
            build_warnings.append("[Ollama] Ollama was down and was auto-restarted.")

        # Step 1 — Word list (skip for types that don't need words)
        self._check_cancelled()
        if puzzle_type in _NO_WORDLIST_TYPES:
            word_list: List[str] = []
        else:
            word_list = self._generate_word_list(niche, puzzle_type,
                                                  _build_warnings=build_warnings)

        # Step 2 — Generate puzzles
        self._check_cancelled()
        pdf_path = str(book_path / "interior.pdf")

        if puzzle_type == "combo":
            # Combo books: regenerate each sub-type separately
            combo_types = old_build_log.get("combo_types",
                                            ["word_search", "sudoku", "maze", "crossword"])
            per_type = puzzle_count // len(combo_types)
            remainder = puzzle_count % len(combo_types)
            puzzle_groups: List[Tuple[str, List[Dict]]] = []
            type_seed_offset = 0
            for ct in combo_types:
                ct_count = per_type + (1 if remainder > 0 else 0)
                remainder = max(0, remainder - 1)
                ct_seed = (seed or 0) + type_seed_offset
                ct_puzzles = self._generate_puzzles(
                    word_list, ct, ct_count, ct_seed,
                    difficulty=difficulty,
                    _build_warnings=build_warnings,
                )
                puzzle_groups.append((ct, ct_puzzles))
                type_seed_offset += 10000

            # Save combo puzzle data for verification
            combo_puzzles = []
            for ct, plist in puzzle_groups:
                for p in plist:
                    p_copy = dict(p)
                    p_copy["_puzzle_type"] = ct
                    combo_puzzles.append(p_copy)
            self._save_puzzle_data(book_dir, combo_puzzles, "combo", word_list)

            builder = PDFBuilder(
                output_path=pdf_path,
                title=metadata.get("title", "Puzzle Book"),
                author=self._author,
                tier_color=tier_color,
                puzzle_type="combo",
                niche=niche,
                trim_size=trim_size,
                large_print=large_print,
            )
            builder.build_combo(puzzle_groups, niche, metadata=metadata)
            total_generated = sum(len(p) for _, p in puzzle_groups)
        else:
            puzzles = self._generate_puzzles(
                word_list, puzzle_type, puzzle_count, seed,
                difficulty=difficulty,
                _build_warnings=build_warnings,
            )

            # Step 3 — Save puzzle data
            self._save_puzzle_data(book_dir, puzzles, puzzle_type, word_list)

            # Step 4 — Build interior PDF (overwrite existing)
            self._check_cancelled()
            builder = PDFBuilder(
                output_path=pdf_path,
                title=metadata.get("title", "Puzzle Book"),
                author=self._author,
                tier_color=tier_color,
                puzzle_type=puzzle_type,
                niche=niche,
                trim_size=trim_size,
                large_print=large_print,
            )
            builder.build(puzzles, puzzle_type, niche, metadata=metadata)
            total_generated = len(puzzles)

        # Update build log
        old_build_log["interior_regenerated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
        old_build_log["build_warnings"] = build_warnings
        old_build_log["puzzles_generated"] = total_generated
        # Write updated build log to kdp_upload_ready (where dashboard reads it)
        log_json = json.dumps(old_build_log, indent=2, default=str)
        if kdp_dir.exists():
            (kdp_dir / "build_log.json").write_text(log_json, encoding="utf-8")
        else:
            (book_path / "build_log.json").write_text(log_json, encoding="utf-8")

        return book_dir

    def regenerate_cover(
        self,
        book_dir: str,
        title: Optional[str] = None,
        subtitle: Optional[str] = None,
        author: Optional[str] = None,
        tier_color: Optional[str] = None,
        badge_label: Optional[str] = None,
        tint_opacity: Optional[float] = None,
        cover_layout: Optional[str] = None,
        image_style: Optional[str] = None,
        new_art: bool = False,
        title_size_scale: float = 1.0,
        subtitle_size_scale: float = 1.0,
        brightness: float = 1.0,
        contrast: float = 1.0,
        saturation: float = 1.0,
        hue_shift: float = 0.0,
        temperature: float = 0.0,
        color_channels: Optional[Dict[str, float]] = None,
        layout_overrides: Optional[Dict] = None,
    ) -> str:
        """Re-generate only the cover for an existing book.

        The interior PDF, puzzles, and metadata text files are preserved.
        Only the cover PNG/PDF is rebuilt with the given overrides.

        Args:
            book_dir: Path to the existing book package directory.
            title: Override title text on cover.
            subtitle: Override subtitle text on cover.
            author: Override author text on cover.
            tier_color: Override hex colour for header/footer bands.
            badge_label: Override badge text (e.g. "EASY SUDOKU").
            tint_opacity: Override tint opacity (0.0–1.0).
            cover_layout: Override layout ("framed" or "full_bleed").
            image_style: Override SDXL image style ("iconic", etc.).
            new_art: If True, generate fresh SDXL art; otherwise reuse existing.

        Returns:
            Path to the updated book directory.
        """
        book_path = Path(book_dir)
        kdp_dir = book_path / "kdp_upload_ready"

        # Load metadata
        metadata_path = book_path / "metadata.json"
        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        elif kdp_dir.exists():
            metadata = {}
            for fname, key in [("title.txt", "title"), ("subtitle.txt", "subtitle"),
                                ("description.txt", "description"), ("price.txt", "price")]:
                fp = kdp_dir / fname
                if fp.exists():
                    metadata[key] = fp.read_text(encoding="utf-8").strip()
        else:
            raise FileNotFoundError(f"No metadata found in {book_dir}")

        # Load build log for niche/puzzle_type info
        old_build_log: Dict[str, Any] = {}
        for log_candidate in [kdp_dir / "build_log.json", book_path / "build_log.json"]:
            if log_candidate.exists():
                try:
                    old_build_log = json.loads(log_candidate.read_text(encoding="utf-8"))
                    break
                except Exception:
                    pass

        niche = old_build_log.get("niche") or old_build_log.get("effective_niche") or "general"
        puzzle_type = old_build_log.get("puzzle_type", "word_search")

        # Page count must come from the actual interior PDF so the cover
        # spine width matches what KDP calculates after upload.
        page_count = None
        interior_pdf_str = old_build_log.get("interior_pdf", "")
        for pdf_candidate in [
            Path(interior_pdf_str) if interior_pdf_str else None,
            book_path / "interior.pdf",
            kdp_dir / "interior.pdf",
        ]:
            if pdf_candidate and pdf_candidate.exists():
                try:
                    import pypdf
                    page_count = len(pypdf.PdfReader(str(pdf_candidate)).pages)
                except Exception:
                    pass
                break
        if page_count is None:
            page_count = old_build_log.get("puzzle_count") or self._puzzle_count

        variant_key = old_build_log.get("variant_key", "standard")
        saved_trim = old_build_log.get("trim_size")
        trim_size = tuple(saved_trim) if saved_trim else None

        # Apply overrides
        effective_title = title if title is not None else metadata.get("title", "Puzzle Book")
        effective_subtitle = subtitle if subtitle is not None else metadata.get("subtitle", "")
        effective_author = author if author is not None else self._author
        effective_tier_color = tier_color if tier_color is not None else cover_identity.derive_tier_color(puzzle_type)
        effective_badge = badge_label if badge_label is not None else cover_identity.derive_badge_label(puzzle_type)
        effective_layout = cover_layout if cover_layout is not None else self._cover_layout
        effective_style = image_style if image_style is not None else self._image_style

        if tint_opacity is not None:
            self._cover_generator._tint_opacity = max(0.0, min(1.0, tint_opacity))

        # SDXL art: reuse or generate new
        shared_bg = None
        if not new_art:
            # Try to load existing SDXL raw from saved file
            for img_candidate in [book_path / "sdxl_raw.png", book_path / "cover_art.png"]:
                if img_candidate.exists():
                    from PIL import Image
                    shared_bg = Image.open(str(img_candidate)).convert("RGB")
                    break

        # Generate cover
        try:
            recommendation = self._cover_recommender.recommend(niche, puzzle_type)
            result = self._cover_generator.generate(
                title=effective_title,
                subtitle=effective_subtitle,
                author=effective_author,
                niche=niche,
                puzzle_type=puzzle_type,
                page_count=page_count,
                output_dir=str(book_path),
                palette_name=recommendation.get("palette"),
                shared_background=shared_bg,
                tier_color=effective_tier_color,
                badge_label=effective_badge,
                description=metadata.get("description", ""),
                cover_layout=effective_layout,
                image_style=effective_style,
                variant_key=variant_key,
                title_size_scale=title_size_scale,
                subtitle_size_scale=subtitle_size_scale,
                brightness=brightness,
                contrast=contrast,
                saturation=saturation,
                hue_shift=hue_shift,
                temperature=temperature,
                color_channels=color_channels,
                layout_overrides=layout_overrides,
                trim_size=trim_size,
            )
        except Exception as exc:
            raise RuntimeError(f"Cover regeneration failed: {exc}") from exc

        if result is None:
            raise RuntimeError("Cover generation returned None")

        # Copy new cover files into book root and kdp_upload_ready
        cover_pdf = result.get("cover_pdf")
        if cover_pdf:
            import shutil
            # Ensure cover.pdf exists at book root
            root_dest = book_path / "cover.pdf"
            if Path(cover_pdf).resolve() != root_dest.resolve():
                shutil.copy2(cover_pdf, str(root_dest))
            if kdp_dir.exists():
                kdp_dest = kdp_dir / "cover.pdf"
                if Path(cover_pdf).resolve() != kdp_dest.resolve():
                    shutil.copy2(cover_pdf, str(kdp_dest))

        # Update metadata with new title/subtitle if changed
        if title is not None or subtitle is not None:
            if title is not None:
                metadata["title"] = title
            if subtitle is not None:
                metadata["subtitle"] = subtitle
            metadata_path.write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
            if kdp_dir.exists():
                if title is not None:
                    (kdp_dir / "title.txt").write_text(title, encoding="utf-8")
                if subtitle is not None:
                    (kdp_dir / "subtitle.txt").write_text(subtitle, encoding="utf-8")

        # Update build log
        old_build_log["cover_regenerated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
        if cover_layout is not None:
            old_build_log["cover_layout"] = cover_layout
        if layout_overrides:
            old_build_log["layout_overrides"] = layout_overrides
        log_json = json.dumps(old_build_log, indent=2, default=str)
        if kdp_dir.exists():
            (kdp_dir / "build_log.json").write_text(log_json, encoding="utf-8")
        else:
            (book_path / "build_log.json").write_text(log_json, encoding="utf-8")

        return book_dir

    # ------------------------------------------------------------------
    # Private pipeline steps
    # ------------------------------------------------------------------

    def _generate_shared_background(self, niche: str, puzzle_type: str):
        """Generate a single shared SDXL background for cohesion across a cluster/series."""
        import logging
        _logger = logging.getLogger("dashboard.covers")
        _logger.info(f"Generating shared SDXL background for '{niche}' ({puzzle_type}) style={self._image_style}...")
        try:
            raw = self._cover_generator._generate_sdxl_raw(niche, puzzle_type,
                                                            image_style=self._image_style)
            if raw is not None:
                _logger.info("Shared background generated successfully")
            return raw
        except Exception as exc:
            _logger.warning(f"Shared background failed, each cover will be unique: {exc}")
            return None

    def _build_sibling_list(self, variants: List[BookVariant]) -> List[Dict[str, str]]:
        """Build cross-promotion list from already-uploaded books in the same niche.

        Only books that have been moved to ``output/uploaded/`` are included
        so we never advertise a title that doesn't exist on the marketplace yet.
        """
        niche = variants[0].niche if variants else ""
        if not niche:
            return []

        uploaded_dir = Path(self._output_base) / "uploaded"
        if not uploaded_dir.exists():
            return []

        siblings: List[Dict[str, str]] = []
        # Scan top-level and cluster sub-folders
        for book_dir in sorted(uploaded_dir.rglob("metadata.json")):
            folder = book_dir.parent
            folder_name = folder.name
            # Match niche from folder name (e.g. nurses_sudoku_abc123)
            if not folder_name.startswith(niche + "_"):
                continue
            try:
                meta = json.loads(book_dir.read_text())
                title = meta.get("title", "")
                if not title:
                    continue
                # Extract puzzle type from folder name
                remainder = folder_name[len(niche) + 1:]  # e.g. "sudoku_abc123"
                pt = remainder.rsplit("_", 1)[0] if "_" in remainder else remainder
                siblings.append({
                    "title": title,
                    "badge_label": pt.replace("_", " ").upper(),
                    "puzzle_type": pt,
                })
            except (json.JSONDecodeError, OSError):
                continue
        return siblings

    def _generate_word_list(self, niche: str, puzzle_type: str,
                            _build_warnings: Optional[List[str]] = None) -> List[str]:
        """Return a themed word list for the given niche.

        Results are cached per niche so that cluster/series builds only
        call Ollama once for all books sharing the same niche.
        If Ollama fails, auto-restarts and retries before falling back.
        """
        if niche in self._word_list_cache:
            return list(self._word_list_cache[niche])

        wordlist_cfg = self._settings.get("puzzles", {}).get("word_search", {})
        count = wordlist_cfg.get("words_per_puzzle", 15) * 10  # ample supply

        generator = WordListGenerator(
            banned_words=self._banned_words,
            ollama_host=self._ollama_host,
            model=self._settings.get("ollama", {}).get("wordlist_model", "llama3"),
        )
        words = generator.generate(niche, count=count)

        # If fallback was used, restart Ollama and retry once
        if generator.used_fallback:
            ok, _ = ensure_ollama(self._ollama_host)
            if ok:
                generator.used_fallback = False
                retry_words = generator.generate(niche, count=count)
                if not generator.used_fallback:
                    words = retry_words

        self._word_list_cache[niche] = words

        if _build_warnings is not None and generator.used_fallback:
            _build_warnings.append(
                "[Word List] Fallback word bank used — Ollama was unavailable or returned insufficient words."
            )

        return list(words)

    def _generate_crossword_clues(self, words: List[str], niche: str,
                                   _build_warnings: Optional[List[str]] = None) -> Dict[str, str]:
        """Generate crossword clues for a batch of words via Ollama.

        Returns a dict mapping UPPERCASED word -> clue string.
        Retries once with ensure_ollama if the first attempt fails.
        """
        import re
        clues = self._try_crossword_clues(words, niche)

        # If we got nothing or very few clues, restart Ollama and retry
        if len(clues) < max(1, len(words) // 4):
            ok, _ = ensure_ollama(self._ollama_host)
            if ok:
                retry_clues = self._try_crossword_clues(words, niche)
                if len(retry_clues) > len(clues):
                    clues = retry_clues

        return clues

    def _try_crossword_clues(self, words: List[str], niche: str) -> Dict[str, str]:
        """Single attempt at generating crossword clues via Ollama."""
        import re
        prompt = get_crossword_clues_batch_prompt(words, niche)
        clues: Dict[str, str] = {}
        try:
            url = f"{self._ollama_host}/api/generate"
            payload = {
                "model": self._ollama_model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.7, "num_predict": 2048},
            }
            response = self._http_session.post(url, json=payload, timeout=60)
            response.raise_for_status()
            raw_text = response.json().get("response", "")

            # Parse "WORD: clue text" lines
            for line in raw_text.strip().splitlines():
                line = line.strip()
                if not line or ":" not in line:
                    continue
                # Handle formats like "WORD: clue" or "1. WORD: clue"
                cleaned = re.sub(r"^\d+[\.\)]\s*", "", line)
                parts = cleaned.split(":", 1)
                if len(parts) == 2:
                    word_key = parts[0].strip().upper()
                    clue_val = parts[1].strip()
                    if word_key and clue_val:
                        clues[word_key] = clue_val[:60]
        except Exception:
            pass  # Fall through to return whatever we have

        return clues

    def _generate_puzzles(
        self,
        word_list: List[str],
        puzzle_type: str,
        count: int,
        seed: Optional[int],
        difficulty: Optional[str] = None,
        _build_warnings: Optional[List[str]] = None,
    ) -> List[Dict]:
        """Generate `count` puzzles of the specified type."""
        if _build_warnings is None:
            _build_warnings = []
        puzzle_cfg = self._settings.get("puzzles", {})

        # ----------------------------------------------------------
        # Fast-path: dispatch CPU-bound types to process pool
        # ----------------------------------------------------------
        if puzzle_type in _PARALLEL_SAFE_TYPES and count > 1:
            difficulties = ["easy", "medium", "hard"]
            args_list = []
            for i in range(count):
                puzzle_seed = (seed + i) if seed is not None else None
                diff = difficulty or difficulties[i % 3]
                args_list.append((puzzle_type, puzzle_seed, diff, puzzle_cfg))

            workers = min(_PUZZLE_WORKERS, count)
            puzzles: List[Dict] = [{}] * count  # pre-allocate ordered slots
            try:
                with ProcessPoolExecutor(max_workers=workers) as pool:
                    futures = {pool.submit(_generate_one_puzzle, a): idx
                               for idx, a in enumerate(args_list)}
                    for future in as_completed(futures):
                        idx = futures[future]
                        try:
                            puzzles[idx] = future.result()
                        except Exception as exc:
                            print(f"  [WARN] Puzzle {idx+1} generation failed: {exc}")
            except Exception:
                # Fallback to sequential if process pool fails
                puzzles = []
                for i, a in enumerate(args_list):
                    try:
                        puzzles.append(_generate_one_puzzle(a))
                    except Exception as exc:
                        print(f"  [WARN] Puzzle {i+1} generation failed: {exc}")

            puzzles = [p for p in puzzles if p]
            if not puzzles:
                raise RuntimeError(f"Failed to generate any {puzzle_type} puzzles")
            return puzzles

        # ----------------------------------------------------------
        # Sequential path for types that need shared state or I/O
        # ----------------------------------------------------------
        puzzles = []
        _cw_clues: Dict[str, str] = {}  # Crossword clues cache (populated on first iteration)

        for i in range(count):
            puzzle_seed = (seed + i) if seed is not None else None
            try:
                if puzzle_type == "word_search":
                    ws_cfg = puzzle_cfg.get("word_search", {})
                    grid_size = ws_cfg.get("grid_size", 15)
                    if difficulty == "hard":
                        grid_size = max(grid_size, 18)
                    elif difficulty == "easy":
                        grid_size = min(grid_size, 12)
                    gen = WordSearchGenerator(
                        grid_size=grid_size,
                        directions=ws_cfg.get("directions"),
                        seed=puzzle_seed,
                    )
                    words_per = ws_cfg.get("words_per_puzzle", 15)
                    if difficulty == "hard":
                        words_per = min(words_per + 5, 25)
                    elif difficulty == "easy":
                        words_per = max(words_per - 5, 8)
                    start = (i * words_per) % max(1, len(word_list) - words_per)
                    batch = word_list[start : start + words_per] or word_list[:words_per]
                    puzzles.append(gen.generate(batch))

                elif puzzle_type == "sudoku":
                    sdk_cfg = puzzle_cfg.get("sudoku", {})
                    if difficulty:
                        diff = difficulty
                    else:
                        difficulties = ["easy", "medium", "hard"]
                        diff = difficulties[i % len(difficulties)]
                    gen = SudokuGenerator(difficulty=diff, seed=puzzle_seed)
                    puzzles.append(gen.generate())

                elif puzzle_type == "window_sudoku":
                    if difficulty:
                        diff = difficulty
                    else:
                        diff = ["easy", "medium", "hard"][i % 3]
                    gen = WindowSudokuGenerator(difficulty=diff, seed=puzzle_seed)
                    puzzles.append(gen.generate())

                elif puzzle_type == "star_sudoku":
                    if difficulty:
                        diff = difficulty
                    else:
                        diff = ["easy", "medium", "hard"][i % 3]
                    gen = StarSudokuGenerator(difficulty=diff, seed=puzzle_seed)
                    puzzles.append(gen.generate())

                elif puzzle_type == "samurai_sudoku":
                    if difficulty:
                        diff = difficulty
                    else:
                        diff = ["easy", "medium", "hard"][i % 3]
                    gen = SamuraiSudokuGenerator(difficulty=diff, seed=puzzle_seed)
                    puzzles.append(gen.generate())

                elif puzzle_type == "maze":
                    maze_cfg = puzzle_cfg.get("maze", {})
                    size = maze_cfg.get("default_size", 20)
                    if difficulty == "hard":
                        size = max(size, 30)
                    elif difficulty == "easy":
                        size = min(size, 15)
                    gen = MazeGenerator(size=size, seed=puzzle_seed)
                    puzzles.append(gen.generate())

                elif puzzle_type == "crossword":
                    cw_cfg = puzzle_cfg.get("crossword", {})
                    gen = CrosswordGenerator(
                        grid_size=cw_cfg.get("grid_size", 15),
                        seed=puzzle_seed,
                    )
                    max_w = cw_cfg.get("max_words", 20)
                    start = (i * max_w) % max(1, len(word_list) - max_w)
                    batch = word_list[start : start + max_w] or word_list[:max_w]

                    # Generate clues for all words once on first iteration
                    if i == 0:
                        niche_name = getattr(self, "_current_niche", "general knowledge")
                        _cw_clues = self._generate_crossword_clues(word_list, niche_name,
                                                                       _build_warnings=_build_warnings)

                    puzzles.append(gen.generate(batch, clues=_cw_clues))

            except Exception as exc:
                print(f"  [WARN] Puzzle {i+1} generation failed: {exc}")

        if not puzzles:
            raise RuntimeError(f"Failed to generate any {puzzle_type} puzzles")

        return puzzles

    def _generate_pdf(
        self,
        puzzles: List[Dict],
        puzzle_type: str,
        niche: str,
        metadata: Dict,
        output_dir: str,
        tier_color: Optional[str] = None,
        sibling_books: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        """Build the interior PDF and return its path."""
        pdf_path = str(Path(output_dir) / "interior.pdf")
        builder = PDFBuilder(
            output_path=pdf_path,
            title=metadata.get("title", "Puzzle Book"),
            author=self._author,
            tier_color=tier_color,
            sibling_books=sibling_books,
            puzzle_type=puzzle_type,
            niche=niche,
        )
        return builder.build(puzzles, puzzle_type, niche, metadata=metadata)

    def _generate_metadata(self, niche: str, puzzle_type: str) -> Dict[str, Any]:
        """Return KDP metadata for the given niche and puzzle type.

        If Ollama fails, auto-restarts and retries once before raising.
        """
        try:
            return self._metadata_engine.generate(niche, puzzle_type)
        except RuntimeError:
            # Ollama probably crashed — restart and retry
            ok, _ = ensure_ollama(self._ollama_host)
            if ok:
                return self._metadata_engine.generate(niche, puzzle_type)
            raise

    @staticmethod
    def _pdf_page_count(pdf_path) -> Optional[int]:
        """Return page count of a PDF file, or None on failure."""
        try:
            from pathlib import Path
            p = Path(pdf_path)
            if not p.exists():
                return None
            import pypdf
            return len(pypdf.PdfReader(str(p)).pages)
        except Exception:
            return None

    def _generate_cover(
        self,
        niche: str,
        puzzle_type: str,
        metadata: Dict,
        output_dir: str,
        shared_background=None,
        tier_color: Optional[str] = None,
        badge_label: Optional[str] = None,
        age_target: Optional[str] = None,
        variant_key: str = "standard",
        page_count: Optional[int] = None,
        trim_size: Optional[Tuple[float, float]] = None,
    ) -> Optional[Dict]:
        """Generate cover files; return result dict or None on failure."""
        try:
            recommendation = self._cover_recommender.recommend(niche, puzzle_type)
            return self._cover_generator.generate(
                title=metadata.get("title", "Puzzle Book"),
                subtitle=metadata.get("subtitle", ""),
                author=self._author,
                niche=niche,
                puzzle_type=puzzle_type,
                page_count=page_count or self._puzzle_count,
                output_dir=output_dir,
                palette_name=recommendation.get("palette"),
                shared_background=shared_background,
                tier_color=tier_color,
                badge_label=badge_label,
                age_target=age_target,
                description=metadata.get("description", ""),
                cover_layout=self._cover_layout,
                image_style=self._image_style,
                variant_key=variant_key,
                trim_size=trim_size,
            )
        except Exception as exc:
            print(f"  [WARN] Cover generation failed: {exc}")
            return None

    def _generate_disclosure(self, niche: str, puzzle_type: str) -> Dict[str, Any]:
        """Generate AI disclosure texts."""
        used_ollama = self._fallback is False  # If fallback=False, Ollama was required
        return self._disclosure_generator.generate(
            niche=niche,
            puzzle_type=puzzle_type,
            used_ollama=True,  # Always disclose AI assistance conservatively
        )

    def _package(
        self,
        book_id: str,
        niche: str,
        puzzle_type: str,
        interior_pdf: str,
        cover_pdf: Optional[str],
        cover_recommendation: Optional[Dict],
        metadata: Dict,
        disclosure: Dict,
        build_log: Dict,
        age_target: Optional[str] = None,
        output_dir: Optional[str] = None,
    ) -> str:
        """Package all outputs into the upload-ready folder.

        Args:
            output_dir: When provided, use this directory as the package
                root.  This ensures puzzle_data.json and cover PNGs
                already saved to ``output_dir`` are visible to the
                reviewer without an extra copy step.
        """
        packager = PackageBuilder(output_base_dir=self._output_base)
        return packager.build(
            book_id=book_id,
            niche=niche,
            puzzle_type=puzzle_type,
            interior_pdf=interior_pdf,
            cover_pdf=cover_pdf,
            cover_recommendation=cover_recommendation,
            metadata=metadata,
            disclosure=disclosure,
            build_log=build_log,
            age_target=age_target,
            existing_dir=output_dir,
        )

    def _save_puzzle_data(
        self,
        output_dir: str,
        puzzles: List[Dict],
        puzzle_type: str,
        word_list: List[str],
    ) -> None:
        """Save puzzle data snapshot for verification checks."""
        try:
            # Save a compact verification snapshot (first 3 puzzles + stats)
            snapshot: Dict[str, Any] = {
                "puzzle_type": puzzle_type,
                "total_puzzles": len(puzzles),
                "word_list": word_list[:100],  # Cap to avoid huge files
                "word_list_count": len(word_list),
                "sample_puzzles": [],
            }
            # Save full data for first 3 puzzles for deep verification
            for p in puzzles[:3]:
                snapshot["sample_puzzles"].append(self._serialize_puzzle(p))
            # Save summary stats for remaining puzzles
            stats = self._compute_puzzle_stats(puzzles, puzzle_type)
            snapshot["stats"] = stats

            data_path = Path(output_dir) / "puzzle_data.json"
            data_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
        except Exception:
            pass  # Non-critical — don't break build if save fails

    def _serialize_puzzle(self, puzzle: Dict) -> Dict:
        """Convert a puzzle dict to JSON-serializable format."""
        result: Dict[str, Any] = {}
        for key, val in puzzle.items():
            if isinstance(val, (str, int, float, bool, type(None))):
                result[key] = val
            elif isinstance(val, list):
                result[key] = val
            elif isinstance(val, dict):
                result[key] = {str(k): v for k, v in val.items()}
            elif isinstance(val, tuple):
                result[key] = list(val)
            else:
                result[key] = str(val)
        return result

    def _compute_puzzle_stats(self, puzzles: List[Dict], puzzle_type: str) -> Dict[str, Any]:
        """Compute summary statistics for puzzle verification."""
        stats: Dict[str, Any] = {"count": len(puzzles)}
        if puzzle_type == "word_search":
            placed_counts = [len(p.get("words", [])) for p in puzzles]
            stats["min_words_placed"] = min(placed_counts) if placed_counts else 0
            stats["max_words_placed"] = max(placed_counts) if placed_counts else 0
            stats["avg_words_placed"] = sum(placed_counts) / len(placed_counts) if placed_counts else 0
        elif puzzle_type == "crossword":
            clue_counts = [
                len(p.get("across_clues", {})) + len(p.get("down_clues", {}))
                for p in puzzles
            ]
            stats["min_clues"] = min(clue_counts) if clue_counts else 0
            stats["max_clues"] = max(clue_counts) if clue_counts else 0
        elif puzzle_type in ("sudoku", "window_sudoku", "star_sudoku"):
            stats["difficulties"] = list(set(p.get("difficulty", "") for p in puzzles))
        elif puzzle_type == "maze":
            has_solution = [bool(p.get("solution_path")) for p in puzzles]
            stats["all_solvable"] = all(has_solution)
            stats["solvable_count"] = sum(has_solution)
        return stats
