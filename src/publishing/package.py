"""Package builder – assembles the upload-ready folder for a finished book."""

import datetime
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional


class PackageBuilder:
    """Creates structured output directories with all KDP upload files."""

    def __init__(self, output_base_dir: str = "output") -> None:
        self.output_base_dir = output_base_dir

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build(
        self,
        book_id: str,
        niche: str,
        puzzle_type: str,
        interior_pdf: str,
        cover_pdf: Optional[str] = None,
        cover_recommendation: Optional[Dict] = None,
        metadata: Optional[Dict] = None,
        disclosure: Optional[Dict] = None,
        build_log: Optional[Dict] = None,
    ) -> str:
        """Create the complete upload-ready package directory.

        Returns:
            Absolute path to the created package directory.
        """
        folder_name = f"{niche}_{puzzle_type}_{book_id}"
        package_dir = Path(self.output_base_dir) / folder_name
        package_dir.mkdir(parents=True, exist_ok=True)

        kdp_dir = package_dir / "kdp_upload_ready"
        kdp_dir.mkdir(exist_ok=True)

        # Copy interior PDF
        if interior_pdf and Path(interior_pdf).exists():
            shutil.copy2(interior_pdf, package_dir / "interior.pdf")

        # Copy cover PDF
        if cover_pdf and Path(cover_pdf).exists():
            shutil.copy2(cover_pdf, package_dir / "cover.pdf")

        # Write metadata files
        if metadata:
            self._write_metadata_files(kdp_dir, metadata)

        # Write disclosure files
        if disclosure:
            self._write_disclosure_files(kdp_dir, disclosure)

        # Cover recommendation
        if cover_recommendation:
            rec_path = kdp_dir / "cover_recommendation.md"
            rec_path.write_text(
                cover_recommendation.get("markdown", str(cover_recommendation)),
                encoding="utf-8",
            )

        # Upload checklist
        self._write_upload_checklist(kdp_dir, niche, puzzle_type)

        # Build log
        if build_log:
            self._write_build_log(kdp_dir, build_log)

        return str(package_dir.resolve())

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _write_metadata_files(self, directory: Path, metadata: Dict) -> None:
        """Write individual metadata text files for KDP copy-paste convenience."""
        title = str(metadata.get("title", ""))
        subtitle = str(metadata.get("subtitle", ""))
        description = str(metadata.get("description", ""))
        keywords: List[str] = metadata.get("keywords", [])
        categories: List[str] = metadata.get("categories", [])
        price = str(metadata.get("price", "7.99"))

        (directory / "title.txt").write_text(title, encoding="utf-8")
        (directory / "subtitle.txt").write_text(subtitle, encoding="utf-8")
        (directory / "description.txt").write_text(description, encoding="utf-8")
        (directory / "keywords.txt").write_text(
            "\n".join(f"{i+1}. {kw}" for i, kw in enumerate(keywords)),
            encoding="utf-8",
        )
        (directory / "categories.txt").write_text(
            "\n".join(categories), encoding="utf-8"
        )
        (directory / "price.txt").write_text(price, encoding="utf-8")

        # Combined metadata summary
        summary_lines = [
            "KDP METADATA SUMMARY",
            "=" * 50,
            f"Title:       {title}",
            f"Subtitle:    {subtitle}",
            f"Price:       ${price}",
            "",
            "Description:",
            description,
            "",
            "Keywords:",
        ]
        for i, kw in enumerate(keywords, start=1):
            summary_lines.append(f"  {i}. {kw}")
        summary_lines += [
            "",
            "Categories:",
        ]
        for cat in categories:
            summary_lines.append(f"  - {cat}")

        (directory / "metadata_summary.txt").write_text(
            "\n".join(summary_lines), encoding="utf-8"
        )

    def _write_disclosure_files(self, directory: Path, disclosure: Dict) -> None:
        """Write AI disclosure and legal notes files."""
        kdp_text = str(disclosure.get("kdp_text", ""))
        legal_notes = str(disclosure.get("legal_notes", ""))
        disclosure_file = str(disclosure.get("disclosure_file", ""))
        checklist: List[str] = disclosure.get("checklist", [])

        if kdp_text:
            (directory / "ai_disclosure.txt").write_text(
                disclosure_file or kdp_text, encoding="utf-8"
            )

        if legal_notes:
            (directory / "legal_notes.txt").write_text(legal_notes, encoding="utf-8")

        if checklist:
            (directory / "compliance_checklist.txt").write_text(
                "\n".join(checklist), encoding="utf-8"
            )

    def _write_upload_checklist(
        self, directory: Path, niche: str, puzzle_type: str
    ) -> None:
        """Generate the human-readable upload checklist file."""
        niche_display = niche.replace("_", " ").title()
        puzzle_display = puzzle_type.replace("_", " ").title()
        today = datetime.date.today().isoformat()

        lines = [
            f"KDP UPLOAD CHECKLIST – {niche_display} {puzzle_display}",
            f"Generated: {today}",
            "=" * 60,
            "",
            "BEFORE UPLOADING:",
            "[ ] Review interior.pdf – check all puzzles render correctly",
            "[ ] Review cover.pdf – verify title, spine width, and resolution",
            "[ ] Verify all metadata in kdp_upload_ready/",
            "[ ] Read ai_disclosure.txt and add KDP disclosure to description",
            "[ ] Confirm price is correct",
            "",
            "KDP DASHBOARD STEPS:",
            "[ ] 1. Log in to kdp.amazon.com",
            "[ ] 2. Click 'Create' > 'Paperback'",
            "[ ] 3. Enter title from title.txt",
            "[ ] 4. Enter subtitle from subtitle.txt",
            "[ ] 5. Enter author name",
            "[ ] 6. Check 'This is not a public domain work'",
            "[ ] 7. Paste description from description.txt",
            "[ ] 8. Add AI disclosure text (see ai_disclosure.txt) to description",
            "[ ] 9. Enter keywords 1-7 from keywords.txt",
            "[ ] 10. Select categories from categories.txt",
            "[ ] 11. Set price from price.txt",
            "[ ] 12. Upload interior.pdf (interior file)",
            "[ ] 13. Upload cover.pdf (cover file)",
            "[ ] 14. Preview using KDP previewer",
            "[ ] 15. Submit for publishing",
            "",
            "POST-PUBLISH:",
            "[ ] Record ASIN",
            "[ ] Check listing is live within 72 hours",
            "[ ] Verify cover thumbnail at small size",
        ]

        (directory / "upload_checklist.txt").write_text(
            "\n".join(lines), encoding="utf-8"
        )

    def _write_build_log(self, directory: Path, log_data: Dict) -> None:
        """Write the build log to build_log.txt."""
        lines = [
            "BUILD LOG",
            "=" * 60,
        ]
        for key, value in log_data.items():
            lines.append(f"{key}: {value}")

        (directory / "build_log.txt").write_text(
            "\n".join(lines), encoding="utf-8"
        )
