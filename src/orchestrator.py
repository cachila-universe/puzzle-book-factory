"""Orchestrator – coordinates the full puzzle book generation pipeline."""

import datetime
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

from .generators import (
    CrosswordGenerator,
    MazeGenerator,
    SudokuGenerator,
    WordListGenerator,
    WordSearchGenerator,
)
from .metadata import DisclosureGenerator, MetadataEngine
from .covers import CoverGenerator, CoverRecommender
from .layout import PDFBuilder
from .publishing import DailyLimiter, PackageBuilder
from .utils.helpers import (
    ensure_dir,
    generate_unique_id,
    get_project_root,
    load_banned_words,
    load_niches,
    load_settings,
    sanitize_filename,
)


class Orchestrator:
    """Coordinates all steps of the puzzle book production pipeline."""

    def __init__(self, settings: Optional[Dict] = None) -> None:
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
        self._price = book_cfg.get("price", "7.99")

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

        covers_cfg = self._settings.get("covers", {})
        photos_dir = str(
            get_project_root() / covers_cfg.get("photos_directory", "assets/backgrounds/")
        )
        self._cover_generator = CoverGenerator(
            photos_dir=photos_dir,
            dpi=covers_cfg.get("dpi", 300),
        )
        self._cover_recommender = CoverRecommender()
        self._metadata_engine = MetadataEngine(
            ollama_host=self._ollama_host,
            model=self._ollama_model,
            fallback=self._fallback,
        )
        self._disclosure_generator = DisclosureGenerator()

        try:
            self._banned_words = load_banned_words()
        except Exception:
            self._banned_words = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build_book(
        self,
        niche: str,
        puzzle_type: str,
        seed: Optional[int] = None,
        override_limit: bool = False,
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
        build_log: Dict[str, Any] = {
            "book_id": book_id,
            "niche": niche,
            "puzzle_type": puzzle_type,
            "seed": seed,
            "started_at": datetime.datetime.utcnow().isoformat() + "Z",
        }

        output_dir = str(Path(self._output_base) / f"{niche}_{puzzle_type}_{book_id}")
        ensure_dir(output_dir)

        try:
            # Step 1 – Word list
            word_list = self._generate_word_list(niche, puzzle_type)
            build_log["word_list_count"] = len(word_list)

            # Step 2 – Metadata
            metadata = self._generate_metadata(niche, puzzle_type)
            build_log["metadata_title"] = metadata.get("title", "")
            metadata["price"] = self._price

            # Step 3 – Puzzles
            puzzles = self._generate_puzzles(word_list, puzzle_type, self._puzzle_count, seed)
            build_log["puzzles_generated"] = len(puzzles)

            # Step 4 – PDF
            pdf_path = self._generate_pdf(puzzles, puzzle_type, niche, metadata, output_dir)
            build_log["interior_pdf"] = pdf_path

            # Step 5 – Cover
            cover_result = self._generate_cover(niche, puzzle_type, metadata, output_dir)
            cover_pdf = cover_result.get("cover_pdf") if cover_result else None
            build_log["cover_pdf"] = cover_pdf or ""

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
            build_log["completed_at"] = datetime.datetime.utcnow().isoformat() + "Z"
            build_log["status"] = "success"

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

        except Exception as exc:
            build_log["status"] = "failed"
            build_log["error"] = str(exc)
            build_log["traceback"] = traceback.format_exc()
            raise RuntimeError(f"Book build failed: {exc}") from exc

    def build_series(
        self, niche: str, override_limit: bool = False
    ) -> List[str]:
        """Build all recommended puzzle types for a niche.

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

        results = []
        for puzzle_type in puzzle_types:
            if not override_limit and not self._limiter.can_publish():
                print(f"  [LIMIT] Daily limit reached after {len(results)} books.")
                break
            try:
                path = self.build_book(niche, puzzle_type, override_limit=override_limit)
                results.append(path)
                print(f"  [OK] {puzzle_type} → {path}")
            except Exception as exc:
                print(f"  [FAIL] {puzzle_type}: {exc}")

        return results

    def generate_metadata_only(
        self, niche: str, puzzle_type: str
    ) -> Dict[str, Any]:
        """Generate and return metadata without building a full book."""
        return self._generate_metadata(niche, puzzle_type)

    # ------------------------------------------------------------------
    # Private pipeline steps
    # ------------------------------------------------------------------

    def _generate_word_list(self, niche: str, puzzle_type: str) -> List[str]:
        """Return a themed word list for the given niche."""
        wordlist_cfg = self._settings.get("puzzles", {}).get("word_search", {})
        count = wordlist_cfg.get("words_per_puzzle", 15) * 10  # ample supply

        generator = WordListGenerator(
            banned_words=self._banned_words,
            ollama_host=self._ollama_host,
            model=self._settings.get("ollama", {}).get("wordlist_model", "llama3"),
        )
        return generator.generate(niche, count=count)

    def _generate_puzzles(
        self,
        word_list: List[str],
        puzzle_type: str,
        count: int,
        seed: Optional[int],
    ) -> List[Dict]:
        """Generate `count` puzzles of the specified type."""
        puzzle_cfg = self._settings.get("puzzles", {})
        puzzles = []

        for i in range(count):
            puzzle_seed = (seed + i) if seed is not None else None
            try:
                if puzzle_type == "word_search":
                    ws_cfg = puzzle_cfg.get("word_search", {})
                    gen = WordSearchGenerator(
                        grid_size=ws_cfg.get("grid_size", 15),
                        directions=ws_cfg.get("directions"),
                        seed=puzzle_seed,
                    )
                    words_per = ws_cfg.get("words_per_puzzle", 15)
                    start = (i * words_per) % max(1, len(word_list) - words_per)
                    batch = word_list[start : start + words_per] or word_list[:words_per]
                    puzzles.append(gen.generate(batch))

                elif puzzle_type == "sudoku":
                    sdk_cfg = puzzle_cfg.get("sudoku", {})
                    difficulties = ["easy", "medium", "hard"]
                    difficulty = difficulties[i % len(difficulties)]
                    gen = SudokuGenerator(difficulty=difficulty, seed=puzzle_seed)
                    puzzles.append(gen.generate())

                elif puzzle_type == "maze":
                    maze_cfg = puzzle_cfg.get("maze", {})
                    size = maze_cfg.get("default_size", 20)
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
                    puzzles.append(gen.generate(batch))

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
    ) -> str:
        """Build the interior PDF and return its path."""
        pdf_path = str(Path(output_dir) / "interior.pdf")
        builder = PDFBuilder(
            output_path=pdf_path,
            title=metadata.get("title", self._settings.get("book_defaults", {}).get("author_name", "Puzzle Book")),
            author=self._author,
        )
        return builder.build(puzzles, puzzle_type, niche, metadata=metadata)

    def _generate_metadata(self, niche: str, puzzle_type: str) -> Dict[str, Any]:
        """Return KDP metadata for the given niche and puzzle type."""
        return self._metadata_engine.generate(niche, puzzle_type)

    def _generate_cover(
        self,
        niche: str,
        puzzle_type: str,
        metadata: Dict,
        output_dir: str,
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
                page_count=self._puzzle_count,
                output_dir=output_dir,
                palette_name=recommendation.get("palette"),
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
    ) -> str:
        """Package all outputs into the upload-ready folder."""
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
        )
