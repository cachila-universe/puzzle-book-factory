"""Prompt templates and fallback metadata for the metadata engine."""

from typing import Dict

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

METADATA_PROMPT_TEMPLATE = """\
You are a KDP (Kindle Direct Publishing) metadata specialist.
Generate compelling book metadata for a puzzle book with these details:
- Niche/Theme: {niche}
- Puzzle Type: {puzzle_type}

Respond in valid JSON with exactly these fields:
{{
  "title": "Engaging book title (max 200 chars)",
  "subtitle": "Descriptive subtitle (max 200 chars)",
  "description": "Compelling 3-5 sentence sales description (max 4000 chars)",
  "keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5", "keyword6", "keyword7"],
  "categories": ["Primary Category > Subcategory", "Secondary Category > Subcategory"],
  "price": "7.99"
}}

Rules:
- Title should be catchy and niche-specific
- Keywords must be 7 strings, each max 50 chars, targeting buyer intent
- Categories should match KDP's browse categories for puzzle books
- Price between 6.99 and 9.99
- Description should mention puzzle count, skill level, and benefits
- No markdown formatting in the JSON values
"""

WORDLIST_PROMPT_TEMPLATE = """\
Generate a list of {count} single English words related to the theme: {niche}

Requirements:
- One word per line
- No numbers, punctuation, or explanations
- Words must be 3-15 letters long
- Appropriate for all ages
- Common, recognizable English words
- Themed strongly around: {niche}
"""

CROSSWORD_CLUES_PROMPT_TEMPLATE = """\
Write a short crossword clue for the word: {word}
The puzzle theme is: {niche}

Respond with ONLY the clue text (1 line, max 60 characters).
The clue should hint at the word without using the word itself.
"""

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def get_metadata_prompt(niche: str, puzzle_type: str) -> str:
    """Return a formatted metadata generation prompt."""
    return METADATA_PROMPT_TEMPLATE.format(
        niche=niche.replace("_", " ").title(),
        puzzle_type=puzzle_type.replace("_", " ").title(),
    )


def get_wordlist_prompt(niche: str, count: int) -> str:
    """Return a formatted word list generation prompt."""
    return WORDLIST_PROMPT_TEMPLATE.format(
        niche=niche.replace("_", " ").title(),
        count=count,
    )


def get_crossword_clues_prompt(word: str, niche: str) -> str:
    """Return a formatted crossword clue generation prompt."""
    return CROSSWORD_CLUES_PROMPT_TEMPLATE.format(
        word=word.upper(),
        niche=niche.replace("_", " ").title(),
    )


# ---------------------------------------------------------------------------
# Fallback metadata templates (deterministic, no AI required)
# ---------------------------------------------------------------------------

FALLBACK_METADATA_TEMPLATES: Dict[str, Dict] = {
    "word_search": {
        "title_template": "{niche} Word Search Puzzles",
        "subtitle_template": "100 Fun Word Search Puzzles for {niche} Lovers",
        "description_template": (
            "Discover the joy of {niche}-themed word search puzzles! "
            "This entertaining book features 100 carefully crafted word search grids "
            "packed with vocabulary you know and love. "
            "Each puzzle is designed to challenge and delight, making it perfect for "
            "relaxing evenings, road trips, or any downtime. "
            "Whether you are a beginner or an experienced puzzler, "
            "these word searches offer hours of brain-stimulating fun. "
            "Large, clear grids ensure a comfortable solving experience for all ages."
        ),
        "keywords_template": [
            "{niche} word search",
            "word search puzzle book",
            "{niche} activity book",
            "word search for adults",
            "puzzle book gift",
            "{niche} puzzles",
            "word find book",
        ],
        "categories": [
            "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
            "Books > Education & Reference > Puzzles & Games",
        ],
        "price": "7.99",
    },
    "sudoku": {
        "title_template": "{niche} Sudoku Puzzles",
        "subtitle_template": "100 Sudoku Puzzles Inspired by {niche}",
        "description_template": (
            "Challenge your mind with 100 Sudoku puzzles crafted for {niche} enthusiasts! "
            "This collection features carefully balanced puzzles ranging from approachable "
            "to challenging, with each puzzle uniquely themed around {niche}. "
            "Sudoku is one of the world's most popular number puzzles, proven to enhance "
            "concentration, logical thinking, and mental agility. "
            "Complete solutions are included at the back for reference. "
            "A perfect gift for any {niche} fan who loves a great mental workout."
        ),
        "keywords_template": [
            "{niche} sudoku book",
            "sudoku puzzle book",
            "sudoku for adults",
            "{niche} gift book",
            "number puzzles",
            "logic puzzles",
            "sudoku activity book",
        ],
        "categories": [
            "Books > Humor & Entertainment > Puzzles & Games > Sudoku",
            "Books > Education & Reference > Puzzles & Games",
        ],
        "price": "7.99",
    },
    "maze": {
        "title_template": "{niche} Maze Adventure",
        "subtitle_template": "100 Challenging Mazes for {niche} Fans",
        "description_template": (
            "Embark on a maze adventure with 100 uniquely crafted puzzles celebrating {niche}! "
            "From easy warm-ups to mind-bending challenges, this maze book keeps you "
            "entertained and engaged for hours. "
            "Perfect for all ages, mazes are a fantastic way to improve problem-solving "
            "skills, spatial reasoning, and focus. "
            "Each maze is cleanly printed with generous white space for easy solving. "
            "Solutions are provided at the back of the book."
        ),
        "keywords_template": [
            "{niche} maze book",
            "maze puzzle book",
            "maze book for adults",
            "{niche} activity book",
            "maze puzzles",
            "brain maze book",
            "puzzle gift book",
        ],
        "categories": [
            "Books > Humor & Entertainment > Puzzles & Games > Mazes",
            "Books > Children's Books > Activities, Crafts & Games",
        ],
        "price": "7.99",
    },
    "crossword": {
        "title_template": "{niche} Crossword Puzzles",
        "subtitle_template": "100 {niche}-Themed Crossword Puzzles",
        "description_template": (
            "Test your vocabulary and knowledge with 100 {niche}-themed crossword puzzles! "
            "Each puzzle is filled with words and clues carefully chosen to celebrate "
            "the world of {niche}, making this the ideal gift for any enthusiast. "
            "Crossword puzzles are clinically proven to sharpen memory, boost vocabulary, "
            "and provide satisfying mental stimulation. "
            "Generously sized grids ensure comfortable solving at any age. "
            "Complete answer keys are included for every puzzle."
        ),
        "keywords_template": [
            "{niche} crossword puzzle book",
            "crossword puzzles for adults",
            "{niche} puzzle book",
            "crossword book gift",
            "word puzzle book",
            "{niche} trivia puzzle",
            "crossword activity book",
        ],
        "categories": [
            "Books > Humor & Entertainment > Puzzles & Games > Crosswords",
            "Books > Education & Reference > Puzzles & Games",
        ],
        "price": "8.99",
    },
}
