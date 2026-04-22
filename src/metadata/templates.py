"""Prompt templates and fallback metadata for the metadata engine."""

import random
from typing import Dict, List

# ---------------------------------------------------------------------------
# Niche-specific BISAC / KDP category overrides
# ---------------------------------------------------------------------------

NICHE_CATEGORIES: Dict[str, List[str]] = {
    # Professions
    "nurses": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Medical Books > Nursing",
    ],
    "teachers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Education & Teaching > Schools & Teaching",
    ],
    "firefighters": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Biographies & Memoirs > Professionals & Academics",
    ],
    # Hobbies
    "gardening": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > Gardening & Landscape Design",
    ],
    "fishing": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Sports & Outdoors > Hunting & Fishing > Fishing",
    ],
    "cooking": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Cookbooks, Food & Wine",
    ],
    "baking": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Cookbooks, Food & Wine > Baking",
    ],
    "camping": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Sports & Outdoors > Outdoor Recreation > Camping",
    ],
    "hiking": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Sports & Outdoors > Outdoor Recreation > Hiking",
    ],
    "birdwatching": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Science & Math > Biological Sciences > Zoology > Ornithology",
    ],
    "photography": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Arts & Photography > Photography & Video",
    ],
    "knitting": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > Crafts & Hobbies > Needlecrafts & Textile Crafts",
    ],
    # Animals
    "dog_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > Pets & Animal Care > Dogs",
    ],
    "cat_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > Pets & Animal Care > Cats",
    ],
    "horse_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > Pets & Animal Care > Horses",
    ],
    # Lifestyle
    "coffee_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Cookbooks, Food & Wine > Beverages & Wine > Coffee & Tea",
    ],
    "travel": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Travel",
    ],
    "yoga": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Health, Fitness & Dieting > Exercise & Fitness > Yoga",
    ],
    "astronomy": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Science & Math > Astronomy & Space Science",
    ],
    "seniors": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Health, Fitness & Dieting > Aging",
    ],
    # Additional hobbies
    "crocheting": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > Crafts & Hobbies > Needlecrafts & Textile Crafts",
    ],
    "painting": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Arts & Photography > Painting",
    ],
    "woodworking": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > How-to & Home Improvements > Woodworking",
    ],
    "quilting": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > Crafts & Hobbies > Needlecrafts & Textile Crafts > Quilting",
    ],
    "scrapbooking": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Crafts, Hobbies & Home > Crafts & Hobbies > Scrapbooking",
    ],
    # Additional professions
    "truck_drivers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Engineering & Transportation > Transportation",
    ],
    "doctors": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Medical Books > Medicine",
    ],
    "veterinarians": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Medical Books > Veterinary Medicine",
    ],
    "chefs": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Cookbooks, Food & Wine > Professional Cooking",
    ],
    "librarians": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Education & Teaching > Schools & Teaching > Instruction Methods",
    ],
    "mechanics": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Engineering & Transportation > Automotive",
    ],
    "pilots": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Engineering & Transportation > Transportation > Aviation",
    ],
    # Demographics
    "large_print_adults": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Large Print",
    ],
    "kids_6_to_8": [
        "Books > Children's Books > Activities, Crafts & Games > Activity Books",
        "Books > Children's Books > Activities, Crafts & Games > Games",
    ],
    "kids_8_to_10": [
        "Books > Children's Books > Activities, Crafts & Games > Activity Books",
        "Books > Children's Books > Activities, Crafts & Games > Games",
    ],
    "kids_10_to_12": [
        "Books > Children's Books > Activities, Crafts & Games > Activity Books",
        "Books > Children's Books > Activities, Crafts & Games > Games",
    ],
    "teens": [
        "Books > Teen & Young Adult > Games & Activities",
        "Books > Humor & Entertainment > Puzzles & Games",
    ],
    "retirees": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Health, Fitness & Dieting > Aging",
    ],
    "new_moms": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Parenting & Relationships > Parenting",
    ],
    # Interests
    "wine_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Cookbooks, Food & Wine > Beverages & Wine > Wine",
    ],
    "ocean_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Science & Math > Nature & Ecology > Oceans & Seas",
    ],
    "mountain_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Sports & Outdoors > Outdoor Recreation > Hiking",
    ],
    "beach_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Travel > Specialty Travel > Beach Travel",
    ],
    "music_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Arts & Photography > Music",
    ],
    "meditation": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Health, Fitness & Dieting > Mental Health > Meditation",
    ],
    "sports_fans": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Sports & Outdoors",
    ],
    # Seasonal
    "christmas": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Children's Books > Holidays & Celebrations > Christmas",
    ],
    "halloween": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Children's Books > Holidays & Celebrations > Halloween",
    ],
    "valentines_day": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Children's Books > Holidays & Celebrations > Valentine's Day",
    ],
    "summer": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Children's Books > Activities, Crafts & Games > Activity Books",
    ],
    "spring": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Children's Books > Activities, Crafts & Games > Activity Books",
    ],
    "thanksgiving": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Children's Books > Holidays & Celebrations > Thanksgiving",
    ],
    "easter": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Children's Books > Holidays & Celebrations > Easter",
    ],
    # Travel
    "rv_travelers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Travel > Specialty Travel",
    ],
    "road_trip": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Travel > United States",
    ],
    "cruise_lovers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Travel > Specialty Travel > Cruises",
    ],
    "backpackers": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Sports & Outdoors > Outdoor Recreation > Camping",
    ],
    "camping_road_trip": [
        "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
        "Books > Sports & Outdoors > Outdoor Recreation > Camping",
    ],
}

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

METADATA_PROMPT_TEMPLATE = """\
You are a KDP (Kindle Direct Publishing) bestseller metadata writer.
Generate high-converting book metadata for a puzzle book with these details:
- Niche/Theme: {niche}
- Puzzle Type: {puzzle_type}
- Content: {content_summary}
- Format: 8.5 x 11 inch paperback

Respond in valid JSON with exactly these fields:
{{
  "title": "Title that includes the niche name AND puzzle type (max 200 chars)",
  "subtitle": "A compelling subtitle (max 120 chars). Should be punchy and describe the value — e.g. 'Sharpen Your Mind, One Puzzle at a Time' or '100 Brain-Boosting Challenges for {niche} Enthusiasts'",
  "description": "4-6 sentence sales description (max 4000 chars)",
  "keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5", "keyword6", "keyword7"],
  "categories": ["Primary Category > Subcategory", "Secondary Category > Subcategory"],
  "price": "9.99"
}}

CRITICAL RULES:
- Title format: "[Puzzle Type] for [Niche]" — e.g. "Word Search for Dog Lovers" or "Sudoku for Nurses". Do NOT append words like "Fans", "Lovers", "Enthusiasts", or any other suffix to the niche — use the niche name exactly as provided.
- Subtitle should be compelling and descriptive (under 120 chars). Tell the reader what they get. Do NOT just list features.
- Description must mention: content quantity, full solutions included, skill level (all ages or specific), perfect gift, relaxation/brain training benefit
- Keywords must be BUYER INTENT phrases that someone would actually type into Amazon search, like "{niche} puzzle book", "{puzzle_type} book for adults", "{niche} gift", "large print {puzzle_type}", etc.
- Keywords: exactly 7 strings, each max 50 chars
- Categories: match KDP browse categories for puzzle/activity books
- Price: 9.99
- Do NOT use markdown, quotes around title, or extra formatting in values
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

CROSSWORD_CLUES_BATCH_PROMPT_TEMPLATE = """\
Write short crossword clues for the following words.
The puzzle theme is: {niche}

Words:
{word_list}

Respond with one line per word in the format:
WORD: clue text

Rules:
- Each clue must be max 60 characters
- Do NOT use the word itself in the clue
- Keep clues themed around {niche} when possible
- Every word in the list MUST have a clue
"""

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def get_metadata_prompt(niche: str, puzzle_type: str) -> str:
    """Return a formatted metadata generation prompt."""
    content_summary = "100 puzzles with full solutions"
    return METADATA_PROMPT_TEMPLATE.format(
        niche=niche.replace("_", " ").title(),
        puzzle_type=puzzle_type.replace("_", " ").title(),
        content_summary=content_summary,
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


def get_crossword_clues_batch_prompt(words: list, niche: str) -> str:
    """Return a formatted batch crossword clue generation prompt."""
    word_list = "\n".join(w.upper() for w in words)
    return CROSSWORD_CLUES_BATCH_PROMPT_TEMPLATE.format(
        word_list=word_list,
        niche=niche.replace("_", " ").title(),
    )


# ---------------------------------------------------------------------------
# Fallback metadata templates (deterministic, no AI required)
# ---------------------------------------------------------------------------

FALLBACK_METADATA_TEMPLATES: Dict[str, Dict] = {
    "word_search": {
        "title_template": "Word Search for {niche}",
        "subtitle_template": "Sharpen Your Mind, One Word at a Time",
        "subtitle_pool": [
            "Sharpen Your Mind, One Word at a Time",
            "100 Themed Puzzles for Hours of Fun",
            "The Ultimate {niche} Word Hunt",
            "Find Every Word, Feed Your Brain",
            "Large Print Puzzles for {niche} Fans",
            "A Brain-Training Adventure for Word Lovers",
        ],
        "description_pool": [
            (
                "Looking for the perfect gift for {niche} fans? "
                "This {niche} Word Search Puzzle Book features 100 carefully crafted, themed puzzles "
                "packed with vocabulary from the world of {niche}. "
                "Each large print grid is designed with clean, easy-to-read letters on quality paper. "
                "Words are hidden horizontally, vertically, diagonally — even backwards! "
                "Complete solutions are included at the back for every puzzle. "
                "Whether you're relaxing at home, traveling, or looking for a screen-free activity, "
                "this book delivers hours of satisfying brain-training fun. "
                "A wonderful birthday, holiday, or retirement gift for any {niche} enthusiast."
            ),
            (
                "Dive into 100 themed word search puzzles built around the world of {niche}! "
                "Each grid is packed with carefully chosen words that celebrate everything {niche}. "
                "Large print letters on high-quality paper make solving comfortable for all ages. "
                "Words hide in every direction — horizontally, vertically, diagonally, and backwards. "
                "Full solutions at the back mean you'll never get stuck. "
                "Perfect for unwinding after a long day or keeping your mind sharp on the go. "
                "An ideal gift for birthdays, holidays, or just because."
            ),
            (
                "Keep your brain active and entertained with this {niche}-themed word search collection! "
                "100 unique puzzles feature words drawn from the wonderful world of {niche}. "
                "Every grid is printed in large, easy-to-read format on premium paper. "
                "Hunt for words hidden in all directions — some are trickier than you think! "
                "Complete answer keys are included so you can check your work. "
                "Great for travel, waiting rooms, or cozy evenings at home. "
                "A thoughtful gift for any {niche} enthusiast who loves a good challenge."
            ),
        ],
        "description_template": (
            "Looking for the perfect gift for {niche} fans? "
            "This {niche} Word Search Puzzle Book features 100 carefully crafted, themed puzzles "
            "packed with vocabulary from the world of {niche}. "
            "Each large print grid is designed with clean, easy-to-read letters on quality paper. "
            "Words are hidden horizontally, vertically, diagonally — even backwards! "
            "Complete solutions are included at the back for every puzzle. "
            "Whether you're relaxing at home, traveling, or looking for a screen-free activity, "
            "this book delivers hours of satisfying brain-training fun. "
            "A wonderful birthday, holiday, or retirement gift for any {niche} enthusiast."
        ),
        "keywords_template": [
            "{niche} word search puzzle book",
            "word search books for adults large print",
            "{niche} gifts for adults",
            "word search puzzle books for adults",
            "{niche} activity book",
            "large print word search",
            "word find puzzle books",
        ],
        "categories": [
            "Books > Humor & Entertainment > Puzzles & Games > Word Searches",
            "Books > Education & Reference > Puzzles & Games",
        ],
        "price": "9.99",
    },
    "sudoku": {
        "title_template": "Sudoku for {niche}",
        "subtitle_template": "Brain-Boosting Number Puzzles for Every Level",
        "subtitle_pool": [
            "Brain-Boosting Number Puzzles for Every Level",
            "100 Sudoku Puzzles from Easy to Hard",
            "Train Your Brain, One Grid at a Time",
            "The Perfect Number Challenge for {niche} Fans",
            "Logic Puzzles to Sharpen Your Mind",
            "Easy, Medium & Hard — Something for Everyone",
        ],
        "description_pool": [
            (
                "Sharpen your mind with this {niche}-inspired Sudoku Puzzle Book! "
                "Inside you'll find 100 Sudoku puzzles across three difficulty levels: Easy, Medium, and Hard — "
                "perfect for beginners and seasoned solvers alike. "
                "Each puzzle is printed large and clear on quality paper for comfortable solving. "
                "Full solutions are included at the back of the book. "
                "Sudoku is proven to improve focus, logical thinking, and memory — "
                "making this book both fun and beneficial. "
                "A wonderful gift for any {niche} enthusiast who enjoys a good brain workout."
            ),
            (
                "Challenge yourself with 100 Sudoku puzzles themed for {niche} lovers! "
                "Three difficulty levels — Easy, Medium, and Hard — ensure there's always a puzzle "
                "that matches your mood. "
                "Large print format on quality paper keeps solving comfortable and enjoyable. "
                "Every puzzle has a verified solution at the back of the book. "
                "Sudoku strengthens logical thinking, concentration, and memory recall. "
                "An excellent gift for anyone who loves both {niche} and a satisfying number challenge."
            ),
            (
                "Take a break and train your brain with 100 Sudoku puzzles! "
                "This {niche}-inspired collection features Easy, Medium, and Hard grids "
                "designed for puzzle fans of every skill level. "
                "Each page is clearly printed in large format for strain-free solving. "
                "Complete solutions are provided at the back — no frustrating dead ends. "
                "Whether at home or on the go, this book delivers hours of focused, screen-free fun. "
                "The perfect gift for any {niche} fan who loves a good mental workout."
            ),
        ],
        "description_template": (
            "Sharpen your mind with this {niche}-inspired Sudoku Puzzle Book! "
            "Inside you'll find 100 Sudoku puzzles across three difficulty levels: Easy, Medium, and Hard — "
            "perfect for beginners and seasoned solvers alike. "
            "Each puzzle is printed large and clear on quality paper for comfortable solving. "
            "Full solutions are included at the back of the book. "
            "Sudoku is proven to improve focus, logical thinking, and memory — "
            "making this book both fun and beneficial. "
            "A wonderful gift for any {niche} enthusiast who enjoys a good brain workout."
        ),
        "keywords_template": [
            "{niche} sudoku puzzle book",
            "sudoku books for adults",
            "{niche} gifts",
            "easy medium hard sudoku",
            "sudoku puzzle books large print",
            "brain games for adults",
            "number puzzle book",
        ],
        "categories": [
            "Books > Humor & Entertainment > Puzzles & Games > Sudoku",
            "Books > Education & Reference > Puzzles & Games",
        ],
        "price": "9.99",
    },
    "maze": {
        "title_template": "Maze Book for {niche}",
        "subtitle_template": "Find Your Way Through 100 Fun Challenges",
        "subtitle_pool": [
            "Find Your Way Through 100 Fun Challenges",
            "Twist, Turn & Solve — 100 Unique Mazes",
            "A Maze Adventure for {niche} Enthusiasts",
            "100 Brain-Bending Paths to Explore",
            "Navigate, Solve & Relax — Screen-Free Fun",
            "The Ultimate Maze Collection for Puzzle Lovers",
        ],
        "description_pool": [
            (
                "Get lost in the fun with this {niche}-themed Maze Puzzle Book! "
                "This collection features 100 unique mazes ranging from quick warm-ups to satisfying brain benders. "
                "Each maze is cleanly printed with generous white space for comfortable solving. "
                "Mazes are proven to improve problem-solving skills, spatial reasoning, and concentration. "
                "Full solutions are provided at the back of the book. "
                "Perfect for road trips, rainy days, and screen-free relaxation. "
                "Makes a fantastic gift for any {niche} lover who enjoys a good puzzle challenge."
            ),
            (
                "Navigate your way through 100 unique mazes in this {niche}-themed collection! "
                "From gentle warm-ups to mind-bending challenges, there's a maze for every mood. "
                "Clean layouts with plenty of white space make tracing your path easy and enjoyable. "
                "Solutions are included at the back so you're never stuck for long. "
                "Mazes strengthen spatial thinking, focus, and problem-solving skills. "
                "Take it on road trips, enjoy it during downtime, or gift it to a {niche} fan. "
                "Hours of satisfying, screen-free entertainment await!"
            ),
            (
                "This {niche}-inspired maze book is packed with 100 puzzles for hours of fun! "
                "Work through mazes that range from beginner-friendly to seriously challenging. "
                "Each page features a cleanly printed maze on quality paper with room to trace your path. "
                "Complete answer keys at the back keep the fun going even when you're stuck. "
                "Improve your focus, patience, and spatial reasoning one maze at a time. "
                "An ideal gift for puzzle lovers and {niche} enthusiasts alike."
            ),
        ],
        "description_template": (
            "Get lost in the fun with this {niche}-themed Maze Puzzle Book! "
            "This collection features 100 unique mazes ranging from quick warm-ups to satisfying brain benders. "
            "Each maze is cleanly printed with generous white space for comfortable solving. "
            "Mazes are proven to improve problem-solving skills, spatial reasoning, and concentration. "
            "Full solutions are provided at the back of the book. "
            "Perfect for road trips, rainy days, and screen-free relaxation. "
            "Makes a fantastic gift for any {niche} lover who enjoys a good puzzle challenge."
        ),
        "keywords_template": [
            "{niche} maze book",
            "maze puzzle book for adults",
            "{niche} activity book",
            "maze books for adults",
            "brain game puzzle book",
            "fun maze puzzles",
            "{niche} gift book",
        ],
        "categories": [
            "Books > Humor & Entertainment > Puzzles & Games > Mazes",
            "Books > Children's Books > Activities, Crafts & Games",
        ],
        "price": "9.99",
    },
    "crossword": {
        "title_template": "Crossword Book for {niche}",
        "subtitle_template": "Test Your Knowledge, Expand Your Vocabulary",
        "subtitle_pool": [
            "Test Your Knowledge, Expand Your Vocabulary",
            "100 Themed Crosswords for {niche} Fans",
            "Clues, Words & Hours of Brain-Boosting Fun",
            "The Ultimate {niche} Crossword Challenge",
            "Solve, Learn & Enjoy — One Clue at a Time",
            "A Crossword Collection for Curious Minds",
        ],
        "description_pool": [
            (
                "Put your {niche} knowledge to the test with 100 themed crossword puzzles! "
                "Each puzzle is packed with words and clues carefully chosen from the world of {niche}. "
                "Crossword puzzles are proven to boost memory, expand vocabulary, and keep your mind sharp. "
                "Puzzles are printed large and clear on quality paper for comfortable solving. "
                "Complete answer keys included at the back — no frustrating dead ends. "
                "Whether you're a crossword beginner or a seasoned pro, this book delivers "
                "hours of satisfying mental stimulation. The perfect gift for {niche} enthusiasts."
            ),
            (
                "Love {niche}? Love crosswords? This book combines both! "
                "100 crossword puzzles feature clues and answers drawn from {niche} vocabulary. "
                "Large print grids on quality paper make solving easy on the eyes. "
                "Full solutions are at the back so you can verify every answer. "
                "Crosswords are one of the best ways to build vocabulary and sharpen memory. "
                "Take it on trips, enjoy it over coffee, or gift it to a fellow {niche} fan. "
                "Brain-boosting fun that never gets old!"
            ),
            (
                "Expand your vocabulary and challenge your brain with 100 {niche}-themed crosswords! "
                "Every puzzle features carefully crafted clues that celebrate the world of {niche}. "
                "Printed in large, clear format for comfortable solving at any time of day. "
                "Complete answer keys are included at the back of the book. "
                "Whether you solve one a day or binge an entire weekend, this collection delivers "
                "hours of smart entertainment. A wonderful gift for crossword lovers and {niche} enthusiasts."
            ),
        ],
        "description_template": (
            "Put your {niche} knowledge to the test with 100 themed crossword puzzles! "
            "Each puzzle is packed with words and clues carefully chosen from the world of {niche}. "
            "Crossword puzzles are proven to boost memory, expand vocabulary, and keep your mind sharp. "
            "Puzzles are printed large and clear on quality paper for comfortable solving. "
            "Complete answer keys included at the back — no frustrating dead ends. "
            "Whether you're a crossword beginner or a seasoned pro, this book delivers "
            "hours of satisfying mental stimulation. The perfect gift for {niche} enthusiasts."
        ),
        "keywords_template": [
            "{niche} crossword puzzle book",
            "crossword puzzles for adults",
            "{niche} gift book",
            "crossword books large print",
            "themed crossword puzzles",
            "brain games for adults",
            "word puzzle book for adults",
        ],
        "categories": [
            "Books > Humor & Entertainment > Puzzles & Games > Crosswords",
            "Books > Education & Reference > Puzzles & Games",
        ],
        "price": "9.99",
    },
}
