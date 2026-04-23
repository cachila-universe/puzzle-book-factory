# Puzzle Book Factory — Launch Plan & Scaling Strategy

> SharpMind Press  
> Last updated: June 2025

---

## Table of Contents

1. [Core Strategy](#1--core-strategy)
2. [Niche Expansion Framework](#2--niche-expansion-framework)
3. [Book Variants Per Niche](#3--book-variants-per-niche)
4. [Phase-by-Phase Execution](#4--phase-by-phase-execution)
5. [Cluster Architecture](#5--cluster-architecture)
6. [KDP Rules & Compliance](#6--kdp-rules--compliance)
7. [Pricing Strategy](#7--pricing-strategy)
8. [Revenue Projections](#8--revenue-projections)
9. [Daily Operations Checklist](#9--daily-operations-checklist)
10. [Niche Priority Rankings](#10--niche-priority-rankings)

---

## 1 — Core Strategy

**One niche at a time. Cluster, then expand, then move on.**

The goal is not "make lots of random books." The goal is to build **tightly connected clusters** that Amazon's algorithm treats as a related product family. When a customer buys one book in your cluster, Amazon starts recommending the others.

This is called **catalog compounding** — each new book increases sales for every existing book in the cluster.

### The Flywheel

```
Pick niche → Generate 4 base books → Publish cluster
     ↓
Amazon links them via "also bought"
     ↓
Add variant books (difficulty, format, combos)
     ↓
Cluster dominates niche search results
     ↓
Revenue funds next niche → Repeat
```

---

## 2 — Niche Expansion Framework

**You do NOT need thousands of niches.** A single niche can produce 15-25 legitimately different books. Here's how:

### Expansion Axes (All KDP-Compliant)

| Axis | Example | Why It's a Unique Product |
|------|---------|--------------------------|
| **Puzzle Type** | Nurse Word Search / Nurse Sudoku / Nurse Crossword / Nurse Maze | Completely different puzzle mechanics |
| **Difficulty Level** | Easy Sudoku for Nurses / Hard Sudoku for Nurses | Different target buyer (beginner vs experienced) |
| **Format** | Large Print Nurse Word Search / Travel Size Nurse Puzzles | Different physical use case |
| **Volume Series** | Nurse Word Search Vol. 1 / Vol. 2 / Vol. 3 | Fresh content each volume — very common on KDP |
| **Combo/Variety** | Nurse Brain Games (Word Search + Sudoku + Mazes) | Mixed puzzles = different product category |
| **Seasonal Edition** | Nurse Puzzle Book: Christmas Edition | Different seasonal keywords, different buyer intent |
| **Sub-niche** | ER Nurse Word Search / Pediatric Nurse Puzzles | Tighter keyword targeting |
| **Demographic Cross** | Nurse Word Search for Seniors / Nurse Activity Book for Kids | Different audience entirely |
| **Page Count** | 50 Puzzles (thin/cheap) / 200 Puzzles (premium) | Different price points, different gift appeal |

### Example: Full "Nurses" Niche Expansion

Starting from just 1 niche, here are 20+ unique, KDP-compliant books:

```
NURSES PUZZLE CLUSTER
│
├── BASE PUZZLE TYPES (4 books)
│   ├── Nurse Word Search Puzzle Book
│   ├── Nurse Sudoku Puzzle Book
│   ├── Nurse Crossword Puzzle Book
│   └── Nurse Maze Puzzle Book
│
├── DIFFICULTY VARIANTS (4 books)
│   ├── Easy Sudoku for Nurses (50 easy puzzles)
│   ├── Hard Sudoku for Nurses (50 hard puzzles)
│   ├── Easy Large Print Crossword for Nurses
│   └── Challenging Word Search for Nurses (bigger grids, harder words)
│
├── FORMAT VARIANTS (3 books)
│   ├── Large Print Nurse Word Search (bigger font, fewer puzzles per page)
│   ├── Travel Size Nurse Puzzle Book (6x9 instead of 8.5x11)
│   └── Nurse Puzzle Book: Jumbo Edition (200 puzzles)
│
├── COMBO / VARIETY BOOKS (2 books)
│   ├── Nurse Brain Games: Word Search, Sudoku & Mazes
│   └── The Ultimate Nurse Puzzle Collection (all 4 types)
│
├── VOLUME SERIES (3 books)
│   ├── Nurse Word Search Vol. 2 (all new words/grids)
│   ├── Nurse Word Search Vol. 3
│   └── Nurse Sudoku Vol. 2
│
├── SEASONAL / GIFT EDITIONS (3 books)
│   ├── Nurse Puzzle Book: Christmas Edition
│   ├── Nurses Week Gift: Puzzle Book Celebration
│   └── Nurse Retirement Puzzle Book
│
└── SUB-NICHE DRILLING (3 books)
    ├── ER Nurse Word Search Puzzle Book
    ├── Pediatric Nurse Puzzle Book
    └── Travel Nurse Activity Book
```

**That's 22 books from ONE niche.** Each has genuinely different content, different metadata, and targets a different search query on Amazon.

### What This Means for You

Instead of needing 50 niches at 4 books each, you can build:

| Approach | Niches | Books/Niche | Total Books |
|----------|--------|-------------|-------------|
| Wide & shallow | 50 | 4 | 200 |
| **Deep & clustered** | **10-15** | **15-22** | **150-330** |

The deep approach is better because:
- Fewer niches to research and validate
- Stronger "also bought" connections
- You dominate the niche instead of being a random single book in 50 categories
- Less metadata/keyword research per book (you already know the niche)

---

## 3 — Book Variants Per Niche

### Variant Matrix

For implementation, here's exactly what changes per variant type:

| Variant | Content Changes | Metadata Changes | Config Changes |
|---------|----------------|------------------|----------------|
| New puzzle type | Different generator | New title/keywords | `puzzle_type` param |
| Difficulty level | Generator difficulty param | "Easy/Hard" in title & keywords | Grid size, word count |
| Large print | Larger font, fewer items per page | "Large Print" in title & keywords | Font size in pdf_builder |
| Volume series | New random seed = new puzzles | "Vol. 2" in title | Same config, new `--seed` |
| Combo book | Multiple generators per book | "Brain Games" / "Variety" in title | Multi-type build mode |
| Seasonal edition | Seasonal word banks | Season in title & keywords | Seasonal word list override |
| Sub-niche | Sub-niche word bank | Sub-niche in title & keywords | Custom word list |
| Page count variant | Fewer/more puzzles | "50 Puzzles" or "200 Puzzles" in description | `--count` param |

### Implementation Priority

**All variant capabilities are now built and working:**

1. ✅ **4 base puzzle types** per niche (word_search, sudoku, crossword, maze)
2. ✅ **Volume series** — different seed = unique puzzles
3. ✅ **Difficulty variants** — easy/medium/hard parameter supported
4. ✅ **Page count variants** — 50/100/200 puzzles via `--count`
5. ✅ **Large print variant** — bigger fonts, fewer items per page
6. ✅ **Combo/variety books** — multiple puzzle types in one PDF
7. ✅ **Seasonal editions** — seasonal word bank override
8. ✅ **Sub-niche drilling** — sub-niche word lists
9. ✅ **Niche cluster builder** — `cluster` command generates 15-22 variants at once
10. ✅ **Shared SDXL covers** — cluster books share one AI background for brand cohesion

---

## 4 — Phase-by-Phase Execution

### Phase 1 — Proof of Concept (Week 1)

**Goal:** Publish your first complete cluster and validate quality.

**Niche:** Nurses

**Books to generate:**
1. Nurse Word Search Puzzle Book (100 puzzles)
2. Nurse Sudoku Puzzle Book (100 puzzles)
3. Nurse Crossword Puzzle Book (100 puzzles)
4. Nurse Maze Puzzle Book (100 puzzles)

**Before publishing, manually verify each book:**
- [ ] Open interior PDF — check title page, instructions, first 3 puzzles, solutions
- [ ] Open cover PNG — confirm SDXL image rendered, text is readable, no artifacts
- [ ] Read metadata files — title makes sense, description mentions 100 puzzles, keywords are buyer-intent
- [ ] Print one book at home or order a proof copy — check trim, margins, readability
- [ ] Proofread: no typos in title/subtitle, no duplicate words in word search grids

**Daily limit:** Publish all 4 on the same day (within KDP's review capacity).

### Phase 2 — Second & Third Clusters (Week 2)

**Goal:** Get 12 books live. Start seeing "also bought" connections.

**Niches:** Dog Lovers + Seniors

**Books:**
- Dog Lover Word Search / Sudoku / Crossword / Maze (4 books)
- Senior Word Search / Sudoku / Crossword / Maze (4 books)

**While waiting for KDP review on cluster 1, generate and review clusters 2-3.**

Publish 3 books/day maximum across the week.

### Phase 3 — Expand First Cluster (Weeks 3-4)

**Goal:** Go deep on Nurses before going wide. Add variant books.

**New Nurses books:**
- Easy Large Print Nurse Word Search (bigger font, 50 puzzles, lower price at $6.99)
- Nurse Brain Games Variety Book (25 word search + 25 sudoku + 25 mazes + 25 crossword)
- Nurse Word Search Vol. 2 (100 new puzzles, different seed)

**Also generate base clusters for:**
- Camping (4 base books)
- Christmas (4 base books — time-sensitive, publish ASAP for holiday ramp)

**End of Phase 3: ~27 books live**

### Phase 4 — Systematic Scaling (Month 2)

**Goal:** 2-3 new clusters per week + 1-2 variant expansions on existing clusters.

**Weekly rhythm:**
- Monday: Generate new cluster (4 books)
- Tuesday: Review & fix generated books
- Wednesday: Publish new cluster + generate variants for an older cluster
- Thursday: Generate next cluster
- Friday: Review, publish variants, plan next week's niches

**Target: 50-60 books by end of Month 2**

### Phase 5 — Portfolio Maturity (Month 3+)

**Goal:** Shift from pure creation to optimization.

- Identify best-selling niches from KDP reports → add more variants there
- Identify underperforming books → improve covers, update keywords
- Add seasonal clusters 6-8 weeks before each holiday
- Begin cross-listing to Etsy (printable PDFs) and other platforms
- Consider adding new puzzle types (number search, cryptograms, etc.)

---

## 5 — Cluster Architecture

### How Amazon's Algorithm Works For You

When Amazon sees multiple books from the same publisher in the same category with similar keywords, it starts creating connections:

```
Customer buys "Nurse Word Search" →
  Amazon shows "Customers also bought":
    → Nurse Sudoku Puzzle Book (your book)
    → Nurse Crossword Puzzle Book (your book)
    → Nurse Maze Puzzle Book (your book)
```

**This is free advertising.** Every sale in the cluster promotes every other book.

### Cluster Strength Scoring

| Cluster Size | Algorithm Effect |
|-------------|-----------------|
| 1-2 books | No cross-promotion |
| 3-4 books | Weak "also bought" links begin |
| 5-8 books | Moderate cross-promotion, shows in "more from this author" |
| 9-15 books | Strong cluster — dominates niche search results |
| 16+ books | Category authority — Amazon treats you as the go-to publisher for this niche |

**Sweet spot: 8-12 books per cluster before moving to the next niche.**

### Keyword Strategy Per Cluster

Every book in a cluster shares a **core keyword stem** plus **unique long-tail keywords**:

**Core stem:** "nurse puzzle book"

| Book | Unique Keywords |
|------|----------------|
| Word Search | "nurse word search", "word search for nurses", "nursing word find" |
| Sudoku | "nurse sudoku", "sudoku for nurses", "number puzzles for nurses" |
| Large Print | "large print nurse puzzle", "easy nurse word search" |
| Variety | "nurse brain games", "nurse activity book", "mixed puzzles for nurses" |
| Vol. 2 | "nurse word search volume 2", "more nurse puzzles" |
| Christmas | "nurse christmas gift", "holiday nurse puzzle book" |

Each book targets different search queries, but they all reinforce the cluster.

---

## 6 — KDP Rules & Compliance

### What's Allowed

- Multiple books in the same niche (this is normal publishing)
- Multiple difficulty levels of the same puzzle type
- Volume series with new content
- Seasonal editions
- Different page counts / formats
- AI-generated interior content (puzzles are explicitly allowed)
- AI-generated cover images (must be disclosed — our system already does this)

### What's NOT Allowed

| Violation | What It Means | How We Avoid It |
|-----------|---------------|-----------------|
| **Undifferentiated content** | Same puzzles repackaged with a different title | Every build uses a different random seed = unique puzzles |
| **Misleading metadata** | Title says "200 puzzles" but book has 50 | Our metadata template matches actual puzzle count |
| **Keyword stuffing** | Cramming unrelated keywords | Use 7 keywords max, all relevant to the actual content |
| **Copyright infringement** | Using trademarked names/characters | Banned words filter catches these; no trademarked terms in word lists |
| **Excessive publishing velocity** | Flooding the platform with low-quality books | Daily limiter caps at 3 books/day; manual review before each publish |
| **Identical covers** | Same cover image on multiple books | Each build generates a unique SDXL image with different prompt |

### The Golden Rule

**Every book must provide genuine value to the buyer.** If someone bought all 4 books in your Nurses cluster, they should get 4 genuinely different experiences. Our system ensures this because:

- Word search books have different word lists and grid layouts
- Sudoku books have different number arrangements
- Crossword books have different clues and grids
- Maze books have different maze structures

All generated algorithmically with random seeds, so no two books are the same.

### AI Disclosure Requirements

Amazon requires disclosure of AI-generated content. Our system automatically adds to each book's metadata and copyright page:

```
Interior: Puzzles generated using proprietary algorithms. Metadata (title,
description, keywords) assisted by AI language model (Ollama/Llama 3).
Cover: Background artwork created with AI image generation (Stable Diffusion XL).
Typography and layout applied programmatically.
Published by SharpMind Press.
```

This is included in the copyright page, ai_disclosure.txt, and KDP metadata files automatically.

---

## 7 — Pricing Strategy

### Competitive Pricing — Mass-Production Advantage

Your zero-labor, algorithmic production means you can undercut competitors who pay $50–$150 per cover and hours per book. **Price aggressively to capture market share, then hold.**

### Pricing Tiers

| Book Type | Page Count | Your Price | Competitor Avg | Est. Royalty |
|-----------|-----------|------------|---------------|-------------|
| Standard (100 puzzles) | ~120 pages | **$6.99** | $7.99–$9.99 | ~$2.04 |
| Budget / Slim (50 puzzles) | ~65 pages | **$4.99** | $5.99–$6.99 | ~$1.09 |
| Premium / Jumbo (200 puzzles) | ~230 pages | **$8.99** | $9.99–$12.99 | ~$2.59 |
| Large Print (50 puzzles) | ~65 pages | **$5.99** | $6.99–$8.99 | ~$1.69 |
| Combo / Variety (100 mixed) | ~120 pages | **$7.99** | $8.99–$11.99 | ~$2.64 |

Est. royalty = 60% of list price minus ~$2.15 printing cost (8.5×11, ~120 pages, white paper). Exact print cost varies by page count.

### Why $6.99 (Not $7.99) for Standard Books

- **Lower price = higher volume.** Books priced at $6.99 outsell $9.99 books by 2–3x in the puzzle category.
- Still below the $10 psychological barrier
- Meaningful royalty (~$2.04 per standard sale)
- Volume compensates: 3 sales at $6.99 > 1 sale at $9.99 in royalty terms
- Undercuts 80% of competitors who price at $7.99+

### Multi-Platform Pricing

| Platform | Format | Price Range | Logic |
|----------|--------|------------|-------|
| Amazon KDP | Paperback | $4.99–$8.99 | See tier table above |
| Etsy | Printable PDF | $3.99–$4.99 | Lower: no print cost. 100% digital margin. |
| Gumroad | Bundle PDF | $14.99–$24.99 | Full cluster bundles (20 books at steep discount) |

### Occasional Price Drops

Amazon allows temporary price reductions. After a book has been live for 60+ days with slow sales, try dropping $1 for 2 weeks to boost ranking velocity, then return to original price.

Never drop below $4.99 for paperback — below this, printing cost consumes most of your royalty.

---

## 8 — Revenue Projections

### Conservative Estimates (Competitive Pricing)

Based on typical KDP puzzle book performance with aggressive pricing:

| Portfolio Size | Avg Sales/Book/Month | Monthly Royalty | Annual |
|---------------|---------------------|-----------------|--------|
| 20 books | 2–3 copies | $80–$120 | $960–$1,440 |
| 50 books | 2–3 copies | $200–$300 | $2,400–$3,600 |
| 100 books | 2–4 copies | $400–$800 | $4,800–$9,600 |
| 200 books | 2–5 copies | $800–$2,000 | $9,600–$24,000 |
| 500 books | 1.5–3 copies | $1,500–$3,000 | $18,000–$36,000 |

### Multi-Platform Revenue Split

| Platform | % of Total | Monthly at 200 Books |
|----------|-----------|---------------------|
| Amazon KDP | 90% | $720–$1,800 |
| Etsy (printable) | 5% | $40–$100 |
| Gumroad/Payhip | 5% | $40–$100 |

### Catalog Compounding Effect

These are **conservative** because they don't account for compounding:
- As clusters grow, cross-promotion increases per-book sales
- Seasonal books spike 3–5x during their season (Christmas books in Nov-Dec)
- Reviews accumulate over time, improving conversion rate
- Amazon's algorithm rewards consistent publishers with better visibility
- Lower prices drive higher conversion rates, accelerating the flywheel

### Realistic Year 1 Target

| Month | Total Books | Est. Monthly Royalty |
|-------|------------|---------------------|
| 1 | 12–20 | $25–$60 |
| 2 | 40–60 | $100–$300 |
| 3 | 70–100 | $250–$600 |
| 6 | 120–150 | $500–$1,500 |
| 12 | 200–300 | $1,000–$4,000 |

Revenue is lumpy early on. Books take 2–4 weeks to get indexed and start showing in search. Months 4–6 is when compounding typically kicks in.

---

## 9 — Daily Operations Checklist

### Option A: Dashboard (Recommended)

```
[ ] Open dashboard: http://127.0.0.1:5005
[ ] Go to Generate → Niche Cluster tab
[ ] Pick niche → set max books (15-22) → Generate
[ ] Wait for build to complete (books land in Review Queue)
[ ] Go to Review Queue → check cover thumbnails, preview each book
[ ] Delete / reject any books that don't meet quality standards
[ ] Upload 2-3 books/day via Upload button → select marketplace
[ ] Repeat daily until cluster is fully uploaded (10-day strategy)
```

### Option B: CLI

```bash
# Generate full niche cluster (15-22 variant books)
python -m src.cli cluster --niche nurses --max-books 22

# Or generate a single book
python -m src.cli build --niche nurses --puzzle-type word_search
```

### Option C: Auto Mode

```
[ ] Open dashboard → Automation page
[ ] Set mode to Auto
[ ] Pick a niche from the Niche Cluster dropdown
[ ] Click Run Automation Cycle
[ ] System generates full cluster, uploads daily_limit immediately, queues the rest
[ ] Check Review Queue next day for remaining books → continue uploading 2/day
```

### Review Checklist (per book)

```
[ ] Cover thumbnail looks good (SDXL image visible, text readable)
[ ] Open Preview → verify title page, instructions, first 3 puzzles, solutions
[ ] Metadata: title makes sense, description mentions correct puzzle count
[ ] Keywords are buyer-intent phrases
[ ] AI disclosure is included
[ ] Price is set correctly
```

---

## 10 — Niche Priority Rankings

### Tier 1 — Launch First (Highest Demand + Gift Appeal)

| # | Niche | Why |
|---|-------|-----|
| 1 | **Nurses** | Huge gift market (Nurses Week, graduation, holidays). Passionate community. |
| 2 | **Dog Lovers** | Evergreen, massive audience, strong emotional connection. |
| 3 | **Seniors / Large Print** | High-volume search terms ("large print puzzle book"), consistent demand. |
| 4 | **Teachers** | Strong gift market (Teacher Appreciation, back to school, holidays). |
| 5 | **Christmas** | Seasonal goldmine. Publish by September for Nov-Dec peak. |

### Tier 2 — Build Depth (Strong Niches)

| # | Niche | Why |
|---|-------|-----|
| 6 | **Cat Lovers** | Second-largest pet niche. Loyal, passionate buyers. |
| 7 | **Firefighters** | Gift-driven profession. Less competition than nurses. |
| 8 | **Camping** | Seasonal bump in summer. Perfect "bring on the trip" product. |
| 9 | **Gardening** | Spring/summer seasonal. Strong hobbyist community. |
| 10 | **Coffee Lovers** | Lifestyle niche with crossover gift appeal. |

### Tier 3 — Expand Portfolio (Solid Performers)

| # | Niche | Why |
|---|-------|-----|
| 11 | **Truck Drivers** | Underserved niche. Great "waiting at the dock" product. |
| 12 | **Retirees** | Overlaps with Seniors but different keyword targeting. |
| 13 | **Horse Lovers** | Passionate niche, willing to spend. |
| 14 | **Wine Lovers** | Adult gift market. Pairs well with elegant cover design. |
| 15 | **Fishing** | Strong male demographic. Father's Day gift potential. |

### Tier 4 — Seasonal (Time Your Launches)

| Niche | Publish By | Peak Sales |
|-------|-----------|------------|
| **Christmas** | September 1 | November-December |
| **Halloween** | August 1 | September-October |
| **Valentine's Day** | December 1 | January-February |
| **Easter** | January 15 | February-March |
| **Thanksgiving** | September 15 | October-November |
| **Summer** | April 1 | May-August |
| **Spring** | February 1 | March-May |

### Tier 5 — Long-Tail Expansion

| Niche | Notes |
|-------|-------|
| Pilots | Small but passionate; less competition |
| Mechanics | Blue-collar gift niche |
| Veterinarians | Smaller than nurses but dedicated |
| Librarians | Book lovers who buy books — meta appeal |
| Yoga/Meditation | Wellness crossover |
| Music Lovers | Large audience, diverse keywords |
| RV Travelers | Growing demographic, great for "road companion" positioning |
| New Moms | Baby shower gift angle |

---

## Appendix A — System Commands Reference

### Generate a single book
```bash
python -m src.cli build --niche nurses --puzzle-type word_search
```

### Generate a full 15-22 book niche cluster
```bash
python -m src.cli cluster --niche nurses --max-books 22
```

### Dry-run a cluster plan (see what would be built)
```bash
python -m src.cli cluster --niche nurses --dry-run
```

### Generate a Volume 2 (different seed = different puzzles)
```bash
python -m src.cli build --niche nurses --puzzle-type word_search --seed 42
```

### Launch the dashboard
```bash
.venv/bin/python -m src.dashboard
# Open http://127.0.0.1:5005
```

---

## Appendix B — System Capabilities (All Built)

| Feature | Status | Notes |
|---------|--------|-------|
| 4 base puzzle types | ✅ Built | word_search, sudoku, crossword, maze |
| Difficulty levels | ✅ Built | easy/medium/hard via variant system |
| Page count variants | ✅ Built | 50/100/200 puzzles |
| Large print format | ✅ Built | Larger fonts, fewer items per page |
| Travel size (6x9) | ✅ Built | `format: travel` in variant system |
| Combo/variety books | ✅ Built | Multi-type PDF builder |
| Volume series | ✅ Built | Seed offsets generate unique content |
| Seasonal editions | ✅ Built | Christmas, summer, etc. |
| Sub-niche drilling | ✅ Built | ER Nurse, Pediatric Nurse, etc. |
| Niche cluster builder | ✅ Built | 15-22 variants per niche, 1 command |
| Shared SDXL covers | ✅ Built | One AI background shared across cluster |
| SDXL cover generation | ✅ Built | Full-bleed covers with AI art + typography |
| Ollama AI metadata | ✅ Built | Title, subtitle, description, keywords |
| AI disclosure system | ✅ Built | SDXL + Ollama disclosed in all outputs |
| Dashboard (Flask) | ✅ Built | Generate, Review, Upload, Analytics, Automation |
| Cover thumbnails | ✅ Built | Actual cover PNG shown in Review Queue |
| Delete/reject books | ✅ Built | Remove unwanted books from Review Queue |
| Cluster grouping | ✅ Built | Cluster books grouped in Review Queue |
| Auto upload mode | ✅ Built | Playwright uploads to Amazon KDP |
| Niche cluster auto mode | ✅ Built | Pick niche → auto-generate all variants → upload daily |
| Daily publish limiter | ✅ Built | Caps at 2-3 books/day |
| Publishing name | ✅ Set | "SharpMind Press" |

---

## Summary

**You don't need 50+ niches.** Start with 5 niches, go 8-12 books deep on each, and you'll have 40-60 books that cross-promote each other aggressively on Amazon.

The formula:

```
5 niches × 4 base types = 20 books (Month 1)
5 niches × 8-12 variants = 40-60 books (Month 2-3)
10 niches × 10-15 variants = 100-150 books (Month 4-6)
```

**Focus beats breadth.** A niche with 12 tightly clustered books outsells a niche with 4 scattered books every time.
