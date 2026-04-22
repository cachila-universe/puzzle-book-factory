"""Package builder – assembles the upload-ready folder for a finished book."""

import datetime
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from .aplus_content import APlusContentGenerator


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
        age_target: Optional[str] = None,
        existing_dir: Optional[str] = None,
    ) -> str:
        """Create the complete upload-ready package directory.

        Args:
            existing_dir: When provided, use this directory as the
                package root instead of reconstructing the path from
                niche/puzzle_type/book_id.  The orchestrator passes the
                full ``output_dir`` here so that files already saved
                there (puzzle_data.json, cover PNG) remain accessible
                to the reviewer without an extra copy step.

        Returns:
            Absolute path to the created package directory.
        """
        if existing_dir:
            package_dir = Path(existing_dir)
        else:
            folder_name = f"{niche}_{puzzle_type}_{book_id}"
            package_dir = Path(self.output_base_dir) / folder_name
        package_dir.mkdir(parents=True, exist_ok=True)

        kdp_dir = package_dir / "kdp_upload_ready"
        kdp_dir.mkdir(exist_ok=True)

        # Copy interior PDF (skip if already in place)
        if interior_pdf and Path(interior_pdf).exists():
            dest = package_dir / "interior.pdf"
            if Path(interior_pdf).resolve() != dest.resolve():
                shutil.copy2(interior_pdf, dest)

        # Copy cover PDF (skip if already in place)
        if cover_pdf and Path(cover_pdf).exists():
            dest = package_dir / "cover.pdf"
            if Path(cover_pdf).resolve() != dest.resolve():
                shutil.copy2(cover_pdf, dest)

        # Generate Gumroad square thumbnail from wrap-around cover
        try:
            from ..covers.generator import generate_gumroad_thumbnail
            generate_gumroad_thumbnail(str(package_dir))
        except Exception:
            pass  # Non-critical — thumbnail can be generated later

        # Write metadata files
        if metadata:
            self._write_metadata_files(kdp_dir, metadata)
            # Also write JSON version at package root for regeneration
            (package_dir / "metadata.json").write_text(
                json.dumps(metadata, indent=2, default=str), encoding="utf-8"
            )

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
        self._write_upload_checklist(kdp_dir, niche, puzzle_type, age_target=age_target)

        # Children's content instructions (always included as a reminder)
        self._write_children_instructions(kdp_dir, age_target=age_target)

        # A+ Content templates
        if metadata:
            self._write_aplus_content(kdp_dir, niche, puzzle_type, metadata)

        # Build log
        if build_log:
            self._write_build_log(kdp_dir, build_log)
            # Also write JSON version for dashboard and regeneration
            (kdp_dir / "build_log.json").write_text(
                json.dumps(build_log, indent=2, default=str), encoding="utf-8"
            )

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
        trim_size = metadata.get("trim_size", [8.5, 11.0])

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
        (directory / "trim_size.txt").write_text(
            f"{trim_size[0]}x{trim_size[1]}", encoding="utf-8"
        )

        # Combined metadata summary
        summary_lines = [
            "KDP METADATA SUMMARY",
            "=" * 50,
            f"Title:       {title}",
            f"Subtitle:    {subtitle}",
            f"Price:       ${price}",
            f"Trim Size:   {trim_size[0]} x {trim_size[1]} in",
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

        # A/B title variants for testing (if available)
        title_variants = metadata.get("title_variants", [])
        if title_variants:
            variant_lines = [
                "A/B TITLE VARIANTS",
                "=" * 50,
                "Test these title/subtitle combinations to find the highest-converting option:",
                "",
            ]
            for i, v in enumerate(title_variants, start=1):
                variant_lines.append(f"Variant {i} ({v.get('variant_id', '')}):")
                variant_lines.append(f"  Title:    {v.get('title', '')}")
                variant_lines.append(f"  Subtitle: {v.get('subtitle', '')}")
                variant_lines.append("")
            (directory / "title_variants.txt").write_text(
                "\n".join(variant_lines), encoding="utf-8"
            )

    def _write_disclosure_files(self, directory: Path, disclosure: Dict) -> None:
        """Write AI disclosure and legal notes files."""
        kdp_text = str(disclosure.get("kdp_text", ""))
        legal_notes = str(disclosure.get("legal_notes", ""))
        disclosure_file = str(disclosure.get("disclosure_file", ""))
        checklist: List[str] = disclosure.get("checklist", [])

        if kdp_text:
            (directory / "ai_disclosure.txt").write_text(
                kdp_text, encoding="utf-8"
            )

        if legal_notes:
            (directory / "legal_notes.txt").write_text(legal_notes, encoding="utf-8")

        if checklist:
            (directory / "compliance_checklist.txt").write_text(
                "\n".join(checklist), encoding="utf-8"
            )

    def _write_upload_checklist(
        self, directory: Path, niche: str, puzzle_type: str,
        age_target: Optional[str] = None,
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
        ]

        # Children's content: MANDATORY KDP declaration steps
        if age_target:
            lines += [
                "\u2501" * 60,
                "\u26a0\ufe0f  CHILDREN'S CONTENT — REQUIRED STEPS",
                "\u2501" * 60,
                f"This book targets: {age_target}",
                "",
                "[ ] 16. CHECK the 'This is a children's book' box in KDP",
                f"[ ] 17. Set Age Range to: {age_target}",
                "[ ] 18. Select a CHILDREN'S category (not adult)",
                "[ ] 19. Verify description is PARENT-FACING (not child-facing)",
                "[ ] 20. Confirm NO behavioural/targeted ad keywords",
                "[ ] 21. Confirm NO QR codes or links to data-collection sites",
                "[ ] 22. Verify all content is age-appropriate (see content_safety_guide.txt)",
                "",
            ]

        lines += [
            "",
            "CONTENT SAFETY REMINDER:",
            "All content is auto-filtered for universally safe language.",
            "[ ] Verify no profanity, violence, or mature themes in puzzles",
            "[ ] Review content_safety_guide.txt for full compliance details",
            "",
            "If listing in a children's category, see content_safety_guide.txt",
            "for mandatory KDP declaration steps.",
            "",
        ]

        lines += [
            "POST-PUBLISH:",
            "[ ] Record ASIN",
            "[ ] Check listing is live within 72 hours",
            "[ ] Verify cover thumbnail at small size",
        ]

        (directory / "upload_checklist.txt").write_text(
            "\n".join(lines), encoding="utf-8"
        )

    def _write_children_instructions(
        self, directory: Path, age_target: Optional[str] = None,
    ) -> None:
        """Write content safety & compliance guide (always generated)."""
        lines = [
            "CONTENT SAFETY & COMPLIANCE GUIDE",
            "=" * 60,
            "",
            "All SharpMind Press puzzle books are designed to be universally",
            "safe and appropriate for all audiences, including children.",
            "",
            "BUILT-IN SAFETY MEASURES:",
            "- All word lists are auto-filtered through a banned-words list",
            "- SDXL cover prompts include negative-prompt safety filters",
            "- Content is educational and inoffensive by design",
            "",
            "CONTENT REVIEW CHECKLIST (applies to ALL books):",
            "[ ] No profanity, slang, or inappropriate language",
            "[ ] No violence, weapons, or scary imagery",
            "[ ] No mature themes, romance, or suggestive content",
            "[ ] No alcohol, drug, or tobacco references",
            "[ ] No political or controversial topics",
            "[ ] No horror or dark themes",
            "[ ] All vocabulary is clean and universally appropriate",
            "",
        ]

        if age_target:
            lines += [
                "\u2501" * 60,
                f"CHILDREN'S LISTING — EXTRA KDP STEPS (Age Target: {age_target})",
                "\u2501" * 60,
                "",
                "If listing this book in a CHILDREN'S category on KDP:",
                "",
                "1. In KDP Bookshelf > Book Details:",
                '   - CHECK the "This is a children\'s book" checkbox',
                f"   - Set Age Range: {age_target}",
                "   - Select a children's browse category",
                "",
                "2. Description & Marketing:",
                "   - Description must be PARENT-FACING (written for parents, not kids)",
                "   - NO urgency/FOMO marketing language",
                "   - NO behavioural targeting keywords",
                "   - Example: 'Give your child hours of screen-free fun...'",
                "",
                "3. Legal Compliance:",
                "   - COPPA: No QR codes, no companion apps, no data collection",
                "   - CPSIA: KDP Print is compliant by default (non-toxic materials)",
                "   - FTC: No deceptive advertising to children",
                "   - GDPR-K (EU): No digital interaction components",
                "",
                "4. Additional Checks:",
                "   [ ] Puzzles are solvable at the target age level",
                "   [ ] All vocabulary is age-appropriate",
                "",
            ]
        else:
            lines += [
                "IF LISTING IN A CHILDREN'S CATEGORY:",
                "If you choose to list this book under a children's category on KDP,",
                "you MUST check the 'This is a children's book' box and set an",
                "age range. See docs/MANUAL.md for full legal requirements.",
                "",
            ]

        lines += [
            "PENALTIES FOR NON-COMPLIANCE (children's listings):",
            "- COPPA: $50,120 per violation",
            "- KDP: Book removal and potential account suspension",
            "- FTC: Federal enforcement action",
            "- GDPR-K (EU): Fines up to \u20ac20M+",
            "",
            "SAFE APPROACH: Print-only puzzle books with NO digital interaction",
            "have minimal legal burden beyond content appropriateness.",
            "Our system ensures all content is clean by default.",
        ]

        (directory / "content_safety_guide.txt").write_text(
            "\n".join(lines), encoding="utf-8"
        )

    def _write_aplus_content(
        self, directory: Path, niche: str, puzzle_type: str, metadata: Dict,
    ) -> None:
        """Generate A+ Content HTML templates for Amazon enhanced listing."""
        try:
            gen = APlusContentGenerator()
            result = gen.generate(
                niche=niche,
                puzzle_type=puzzle_type,
                title=metadata.get("title", ""),
                puzzle_count=100,
            )
            full_html = result.get("full_html", "")
            if full_html:
                (directory / "aplus_content.html").write_text(
                    full_html, encoding="utf-8"
                )
        except Exception:
            pass  # Non-critical — skip if generation fails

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
