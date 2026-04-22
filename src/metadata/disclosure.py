"""AI disclosure generator for KDP compliance."""

import datetime
from typing import Any, Dict, List, Optional


class DisclosureGenerator:
    """Generates KDP-compliant AI disclosure texts and copyright notices."""

    def __init__(self) -> None:
        pass

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(
        self,
        niche: str,
        puzzle_type: str,
        used_ollama: bool = True,
        has_personal_photos: bool = False,
        author_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return a complete disclosure dict with all required text fields.

        Returns:
            Dict with keys: kdp_text, copyright_notice, legal_notes, checklist.
        """
        year = datetime.datetime.now().year
        niche_display = niche.replace("_", " ").title()
        puzzle_display = puzzle_type.replace("_", " ").title()

        kdp_text = self.get_kdp_disclosure_text(
            niche=niche_display,
            puzzle_type=puzzle_display,
            used_ollama=used_ollama,
        )
        copyright_notice = self.get_copyright_notice(
            author_name=author_name or "SharpMind Press", year=year
        )
        legal_notes = self.get_legal_notes(
            niche=niche_display,
            puzzle_type=puzzle_display,
            used_ollama=used_ollama,
            has_personal_photos=has_personal_photos,
        )
        checklist = self._build_checklist(
            used_ollama=used_ollama,
            has_personal_photos=has_personal_photos,
        )
        disclosure_file = self.format_disclosure_file(
            niche=niche_display,
            puzzle_type=puzzle_display,
            used_ollama=used_ollama,
            has_personal_photos=has_personal_photos,
        )

        return {
            "kdp_text": kdp_text,
            "copyright_notice": copyright_notice,
            "legal_notes": legal_notes,
            "checklist": checklist,
            "disclosure_file": disclosure_file,
        }

    def get_kdp_disclosure_text(
        self,
        niche: str,
        puzzle_type: str,
        used_ollama: bool = True,
    ) -> str:
        """Return the exact disclosure text to paste into the KDP description field."""
        if used_ollama:
            ai_statement = (
                "This book's title, subtitle, description, and thematic word lists "
                "were generated with the assistance of AI language model software. "
                "The cover background image was generated using AI image generation "
                "software (Stable Diffusion XL). All puzzle content (grids, solutions, "
                "and layouts) was created programmatically using verified algorithms."
            )
        else:
            ai_statement = (
                "This book was created using automated puzzle-generation software. "
                "The cover background image was generated using AI image generation "
                "software (Stable Diffusion XL). All puzzle content (grids, solutions, "
                "and layouts) was generated programmatically using verified algorithms."
            )

        return (
            f"DISCLOSURE: {ai_statement} "
            "The puzzles have been reviewed for accuracy and completeness. "
            "This book is independently published."
        )

    def get_copyright_notice(
        self,
        author_name: str,
        year: Optional[int] = None,
    ) -> str:
        """Return a copyright notice string."""
        y = year or datetime.datetime.now().year
        return (
            f"Copyright © {y} {author_name}. All rights reserved.\n"
            "No part of this publication may be reproduced, distributed, or transmitted "
            "in any form or by any means, including photocopying, recording, or other "
            "electronic or mechanical methods, without the prior written permission of "
            "the publisher, except in the case of brief quotations embodied in critical "
            "reviews and certain other non-commercial uses permitted by copyright law."
        )

    def get_legal_notes(
        self,
        niche: str,
        puzzle_type: str,
        used_ollama: bool = True,
        has_personal_photos: bool = False,
    ) -> str:
        """Return detailed legal notes for internal documentation."""
        lines = [
            f"LEGAL NOTES – {niche} {puzzle_type} Book",
            "=" * 60,
            "",
            "1. AI CONTENT DISCLOSURE",
        ]
        if used_ollama:
            lines += [
                "   - Book title, subtitle, description, and keywords were generated",
                "     using an AI language model (Ollama/LLaMA).",
                "   - Thematic word lists were AI-generated and then filtered against",
                "     a banned-words database.",
                "   - Puzzle grids, solutions, and layouts are algorithmically generated",
                "     (no AI used for puzzle logic).",
            ]
        else:
            lines += [
                "   - All content was generated using deterministic algorithms.",
                "   - No AI language model was used in content creation.",
            ]

        lines += [
            "",
            "2. PUZZLE CONTENT",
            "   - All puzzle solutions have been verified algorithmically.",
            "   - Word search grids are generated with a seeded random number generator",
            "     to ensure reproducibility.",
            "",
            "3. COVER IMAGE",
        ]
        if has_personal_photos:
            lines += [
                "   - Cover background image is an original photograph.",
                "   - Photographer owns all rights to the image.",
            ]
        else:
            lines += [
                "   - Cover background image was generated using Stable Diffusion XL,",
                "     an AI image generation model, running locally.",
                "   - Typography and layout overlays were added programmatically.",
                "   - No third-party stock images or photographs were used.",
            ]

        lines += [
            "",
            "4. TRADEMARK & COPYRIGHT",
            "   - No trademarked names, logos, or copyrighted characters are included.",
            "   - All theme words are common English vocabulary.",
            "",
            "5. KDP COMPLIANCE",
            "   - Content meets KDP content guidelines as of publication date.",
            "   - AI disclosure has been included in the book description.",
        ]

        return "\n".join(lines)

    def format_disclosure_file(
        self,
        niche: str,
        puzzle_type: str,
        used_ollama: bool = True,
        has_personal_photos: bool = False,
    ) -> str:
        """Return the full content of the ai_disclosure.txt file."""
        year = datetime.datetime.now().year
        date_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M UTC")

        sections = [
            f"AI DISCLOSURE RECORD",
            f"Generated: {date_str}",
            f"Book: {niche} – {puzzle_type}",
            "=" * 60,
            "",
            "KDP DISCLOSURE TEXT (paste into book description):",
            "-" * 60,
            self.get_kdp_disclosure_text(niche, puzzle_type, used_ollama),
            "",
            "=" * 60,
            "",
            self.get_legal_notes(niche, puzzle_type, used_ollama, has_personal_photos),
            "",
            "=" * 60,
            "",
            f"Copyright © {year} – All Rights Reserved",
        ]

        return "\n".join(sections)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_checklist(
        self, used_ollama: bool, has_personal_photos: bool
    ) -> List[str]:
        """Return a list of compliance checklist items."""
        items = [
            "[ ] AI disclosure text added to KDP book description",
            "[ ] Copyright page included in interior PDF",
            "[ ] All puzzle solutions verified",
            "[ ] No trademarked words used in title or keywords",
            "[ ] Cover dimensions match KDP spine calculator",
            "[ ] Interior PDF passes KDP preflight check",
            "[ ] Price set within acceptable range ($0.99 – $9.99)",
            "[ ] Categories correctly assigned in KDP dashboard",
            "[ ] 7 keywords entered in KDP keyword fields",
            "[ ] ASIN recorded after publishing",
        ]
        if used_ollama:
            items.insert(1, "[ ] AI-generated metadata reviewed and approved")
        if has_personal_photos:
            items.append("[ ] Personal photo rights confirmed for cover image")
        return items
