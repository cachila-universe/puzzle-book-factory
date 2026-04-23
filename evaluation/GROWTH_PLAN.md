# KDP Growth & Optimization Plan
**Created:** 2026-04-20  
**Purpose:** Progress tracker for all strategic and technical improvements following the KDP growth strategy review.  
**Current state:** 22 books live on KDP · 243 entries in `publish_log.json` · 0 ASINs recorded · 3 active niches (nurses, dog_lovers, teachers)

---

## Progress Legend
- `[ ]` Not started  
- `[~]` In progress  
- ✅ Completed  

---

## PHASE 0 — ASIN Population *(Prerequisite for everything)*
**Status:** ✅ Complete  
**Type:** Manual (you do this, not the code)  
**Effort:** ~30–60 minutes  
**Blocks:** Phase 1 (BSR tracker), A+ content cross-links, sales correlation

### What is an ASIN?
Every product sold on Amazon receives a unique 10-character identifier called an **ASIN** (Amazon Standard Identification Number).  
For your KDP paperbacks it looks like: `B0D3X7KFMN`

When your book is uploaded and goes live on KDP, Amazon assigns it an ASIN automatically. Your system's `data/publish_log.json` has an `"asin": ""` field for every book — but every single one is currently empty. The system never wrote them back after upload.

### Why this matters (what breaks without it)
Every feature that connects your local system to Amazon's real-world data requires the ASIN as the link:

| Feature | File | What it does | Broken without ASIN? |
|---|---|---|---|
| BSR tracker (Phase 1) | `src/analytics/kdp_scraper.py` | Fetches sales rank by hitting `amazon.com/dp/{ASIN}` | ✅ Completely blocked |
| Sales correlation | `src/analytics/sales_tracker.py` | Links a sale record to a specific book entry | ✅ Completely blocked |
| `get_tracked_books()` | `src/publishing/daily_limiter.py` line 138 | Returns books that have performance data — used by automation to prioritise proven niches | ✅ Returns empty list |
| A+ content cross-links | `src/publishing/aplus_content.py` | Puts sibling book ASINs in the A+ description HTML (cross-sells within your series) | ✅ Generates empty cross-sell tables |
| Performance dashboard (Phase 1) | `src/dashboard/app.py` | Shows BSR trends per book — needs ASIN as lookup key | ✅ Can't work yet |

**In plain terms:** right now your system generates and uploads books, but it has no way to know how any of those books are performing on Amazon. You are flying completely blind. Phase 0 connects the two halves.

### How to find your ASINs
You have 22 live books. For each one:

**Method A — KDP Bookshelf (fastest):**
1. Go to [kdp.amazon.com](https://kdp.amazon.com) → Bookshelf  
2. Click the 3-dot `(…)` menu on any book  
3. Click **"Promote and advertise"** — the URL will contain `asin=B0XXXXXXXXX`  
4. OR look at the book's detail page — the ASIN is displayed in the Book Details section

**Method B — Amazon product page:**
1. Search your book title on amazon.com  
2. Click through to the product — the URL will be `amazon.com/dp/B0XXXXXXXXX`  
3. The `B0XXXXXXXXX` part is the ASIN

**Method C — Auto-scrape (the system can do this for you):**
Your `src/analytics/kdp_scraper.py` already has a `_scrape_bookshelf_asins()` function that logs into KDP and reads all ASINs from your bookshelf automatically. This can be wired up as a one-time setup script. **Ask Copilot to build a `scripts/sync_asins.py` script** that runs this and writes the ASINs back into `publish_log.json` by matching on book title.

### What to do with the ASINs
Once you have them, write each ASIN into the matching entry in `data/publish_log.json`:
```json
{
  "book_id": "faa2fb38",
  "niche": "nurses",
  "puzzle_type": "crossword",
  "asin": "B0D3X7KFMN",   ← add this
  ...
}
```

### Checklist
- ✅ Find ASINs for all 22 live KDP books  
- ✅ Add ASINs to `data/publish_log.json` using the automated sync (built — see below)  
- ✅ Run Sync ASINs and verify 22 live books all have an ASIN recorded

### Automated ASIN sync (built ✓)
Two ways to trigger — both do the same thing:

**Option A — Dashboard button (primary method):**  
Go to `localhost:5005/uploaded` → click the **"Sync ASINs"** button (top-right corner).  
A browser window opens showing your KDP Bookshelf. The system reads all ASINs, fuzzy-matches them to your local book titles, and writes results back to `publish_log.json`. The page updates live then reloads.

**Option B — CLI script (if dashboard is not running):**
```bash
python scripts/sync_asins.py          # dry-run (safe)
python scripts/sync_asins.py --write  # write to publish_log.json
```

**ASIN column in the Uploaded view:**
- Green `✓ B0XXXXXXXXX` (links to amazon.com/dp/{asin}) — ASIN recorded
- Yellow `⚠ Missing` — needs sync

**What to do after running:**
- Books marked `✓` (score ≥ 0.50) — confident match  
- Books marked `~` (score 0.35–0.49) — spot-check manually  
- Any remaining "Missing" after sync — title too different; add ASIN manually via the book detail page

---

## PHASE 1 — BSR Tracker *(Performance feedback loop)*
**Status:** ✅ Complete  
**Type:** Code build  
**Blocks:** Ability to judge cover quality, keyword quality, niche viability  
**Requires:** Phase 0 complete first

### Goal
Add a "Performance" tab to the dashboard that shows each live book's **Best Sellers Rank (BSR)**, trend direction, and days live — so you can see at a glance which books are getting traction and which are dead.

### BSR as a signal
| BSR in sub-category | What it probably means |
|---|---|
| < 50,000 | Several sales per week — this niche/keyword is working |
| 50k–200k | 1–3 sales per week — some traction, worth continuing |
| 200k–500k | Occasional sale — Amazon is indexing it but weak keyword match |
| > 500k or never moves | No organic traffic — keyword or cover problem |
| Sudden drop (e.g. 800k → 120k) | A sale just happened |

### Tasks
- ✅ Extend `src/analytics/kdp_scraper.py` — add `fetch_bsr_for_asin(asin)` that hits `amazon.com/dp/{asin}` and parses the BSR from `#productDetails_detailBulletsSections`
- ✅ Add `bsr_history: []` list field to each entry schema in `data/publish_log.json`
- ✅ Add `/api/performance` endpoint to `src/dashboard/app.py` — returns all books with ASINs, latest BSR, trend arrow (↑↓→), days live
- ✅ Add "Performance" navigation tab in `src/dashboard/templates/base.html`
- ✅ Add `performance.html` template — table: Title | Niche | ASIN | BSR Today | Trend | Days Live | Flag
- ✅ Add alert logic: book live > 56 days (8 weeks) + BSR never below 500k → flag as "Needs Rework"

---

## PHASE 2 — Strategy Shift: Anchor Publishing Plan *(Breadth-first rotation across 10 niches)*
**Status:** ✅ Complete  
**Type:** Strategy + Code  
**Why:** Publishing a full cluster (20+ variants) per niche before moving on concentrates all books in the same narrow keyword cluster. A rotation-first approach plants a flag in 10 different keyword spaces within the first 10 publishing days, seeding the Amazon algorithm and generating BSR data across all 10 niches simultaneously.

### The model change
**Old model:** Complete nurses (20 variants) → dog_lovers → teachers → …  
**New model:** 3 anchor books across 10 top-demand niches simultaneously → repeat per round → build full cluster only for niches showing BSR movement

### 10 chosen anchor niches (top demand, year-round gift intent)
| # | Niche | Score | Why |
|---|---|---|---|
| 1 | nurses | 95 | #1 KDP gift niche; Nurses Week + graduation spikes |
| 2 | teachers | 92 | 3.5 M US teachers; Teacher Appreciation Week + Back to School |
| 3 | dog_lovers | 89 | 69 M US dog households; year-round gift purchases |
| 4 | seniors | 87 | Large-print demand +14%/yr; bought by adult children |
| 5 | gardening | 84 | 55 M US gardeners; Spring + Mother's Day + Christmas |
| 6 | retirees | 81 | Specific milestone = high purchase intent |
| 7 | firefighters | 78 | Strong occupational identity; hero gift market |
| 8 | cat_lovers | 77 | 45 M US cat households; fully separate from dog_lovers |
| 9 | coffee_lovers | 75 | Universal gift target; transcends demographics |
| 10 | fishing | 73 | 55 M+ US anglers; Father's Day spike |

### 3 anchor books per niche
| Anchor | Type | Why |
|---|---|---|
| A1 | Word Search — Standard | Most-searched puzzle type; establishes primary keyword cluster |
| A2 | Word Search — Large Print | Captures senior buyers + gift purchasers via separate search query |
| A3 | Sudoku — Standard | 2nd most popular type; independent BSR + keyword cluster from WS |

### KDP publishing limit
No official daily limit published. Community-verified safe zone: **3 books/day maximum** (KBoards, ALLi, r/selfpublish). Rotation rule: **never 2 books from the same niche on the same day** — cross-niche daily mixing reduces duplicate-content flag risk.

### Round schedule (3 books/day pace)
- **Round 1** — 30 books, ~10 publishing days (~2 weeks) → anchor books only; check BSR after 14 days
- **Rounds 2–7** — +3 books/niche per round → fill remaining cluster; prioritise niches showing BSR movement
- **Phase 2 complete** — ~200 books, ~14 weeks → all 10 niches fully launched

### Tasks
- ✅ Updated `src/dashboard/templates/strategy.html` Section 7 — Phase 2 Anchor Publishing Plan with KDP limit callout, 10 niche table, anchor book specs, round-by-round schedule
- ✅ Strategy page pricing aligned to $9.99 flat rate (matches `config/settings.yaml`)
- ✅ Sections 10 & 11 (Market Data, Content Uniqueness) removed from strategy page — focused to publishing reference only
- ✅ Redundant demand indicator widget removed from Section 7
- ✅ TOC updated and renumbered (10 sections)

---

## PHASE 3 — Keyword Improvement *(Per-niche targeting)*
**Status:** ✅ Complete  
**Type:** Config + Code  
**Parallel with:** Phase 2

### Goal
Make the keyword system category-aware and niche-specific. High-demand niches (nurses, teachers) get profession-specific gift/occasion keywords. Lifestyle and hobby niches get gift phrases without the "appreciation" pattern (which only suits professions). Kids/teen/senior audiences auto-receive audience-appropriate language.

### What was fixed
- `src/metadata/keywords.py` — complete rewrite. All 60+ niches now correctly handled.
- `_NICHE_GIFT_KEYWORDS` dict — 50+ manually-researched gift phrases per niche at score 10 (top priority)
- `_NICHE_CATEGORY` dict — 27 niches tagged `profession | kids | teen | senior | seasonal`; default = `lifestyle`
- `_NICHE_DISPLAY` dict — 20+ display overrides: `rv_travelers → "RV travelers"`, `kids_6_to_8 → "kids ages 6-8"`
- Category guards — `"{niche} appreciation"` pattern blocked unless `category == "profession"` (camping, dog_lovers, etc. no longer produce "camping appreciation maze book")
- Kids/teen audience substitution — `_KIDS_REPLACEMENTS` / `_TEEN_REPLACEMENTS` dicts replace "for adults" → "for kids"/"for teens"
- Senior auto-boost — `category == "senior"` sets `is_large_print = True` automatically, injecting large-print keyword patterns
- `scripts/_kw_audit.py` — extended to 10 test cases; verified all 10 niche types produce correct output

### Tasks
- ✅ Audit and update high-competition niches (nurses, teachers, dog_lovers) — added gift/occasion keywords: "nurse graduation gift puzzle", "teacher appreciation puzzle book", "dog mom gift puzzle book"
- ✅ Add category-tier weighting in `src/metadata/keywords.py` — gift keywords score 10, category-guarded core patterns score 8, long-tail fillers score 3
- ✅ Category-aware guards prevent wrong patterns for lifestyle/hobby niches
- ✅ Kids/teen niches receive audience-correct phrasing throughout
- ✅ Seniors receive large-print keyword injection automatically
- ✅ All 7 existing `tests/test_metadata.py` tests pass (7 passed in 0.08s)
- ✅ 10-case niche audit confirms correct behavior across all category types

---

## PHASE 4 — Cover Improvements *(Thumbnail legibility)*
**Status:** `[ ]` Not started  
**Type:** Code  
**Parallel with:** Phase 3

### The core problem
Your covers are judged at **thumbnail size** (~200×300 px). At that size:
- SDXL photorealistic art inside a small gold frame becomes muddy/unreadable
- Two-band + framed-art layout is associated with bulk/low-quality KDP books by experienced buyers
- Title text in the header band is likely too small to read at thumbnail

### Improvements
- [ ] Increase title font scale in `src/covers/generator.py` header band by ~40–60% — title must be legible at 200px wide
- [ ] Update SDXL niche prompts to prefer **flat vector, bold simple shapes, minimal detail** style: append `"flat vector illustration, bold simple shapes, high contrast, minimal detail, graphic design style"` to all niche prompts in `src/covers/generator.py`
- [ ] A/B test: for the 10 new anchor niches, generate one cover with the current branded-frame layout AND one with full-bleed layout — use Phase 5 ad data to pick the winner per niche
- [ ] Ensure the primary tier colour (cobalt blue, emerald green, crimson) is the dominant visual — if SDXL art uses conflicting color temperature, apply a stronger tint overlay

---

## PHASE 5 — Amazon Ads for Impression Data *(Signal gathering)*
**Status:** `[ ]` Not started  
**Type:** Manual action (Amazon Ads console)  
**Requires:** Phase 2 anchor books live for at least 2 weeks

### Why ads at this stage
The only way to get impression data without a paid tool like Publisher Rocket is to run Amazon Sponsored Product ads. Even at $1/day, auto-targeting gives you:
- **Impressions:** how many times your book appeared in search — if low, keywords are wrong
- **CTR (click-through rate):** % of impressions that got clicks — if < 0.2%, cover/title is not compelling
- **Conversions:** clicks that became sales — if CTR is good but no sales, description/price is wrong

This turns guessing into a feedback loop.

### Diagnostic targets
| Metric | What it means | Action |
|---|---|---|
| Impressions < 100/week | Keywords not matching any searches | Rework keywords for that niche |
| CTR < 0.2% | Cover/title not clickable | Redesign cover or change title |
| CTR > 0.5%, no sales | Description or price problem | Rewrite description, check price |
| CTR > 0.5% + sales | Working — invest more | Build full series for this niche |

### Tasks
- [ ] Wait for 10 anchor books (Phase 2) to be live for ≥ 2 weeks
- [ ] Create Sponsored Product campaign per book, auto-targeting, $1/day budget
- [ ] Run for 14 days minimum
- [ ] Record impression + CTR data in this document per niche
- [ ] Use results to decide which niches graduate to full series (Phase 2B)
- [ ] Cancel ads on books with < 100 impressions after 14 days — pivot to keyword rework instead

### Impression Results Log
*(Fill this in after Phase 5 runs)*

| Niche | Book | Days Live | Impressions | CTR | Sales | Verdict |
|---|---|---|---|---|---|---|
| rv_travelers | TBD | — | — | — | — | — |
| birdwatching | TBD | — | — | — | — | — |
| astronomy | TBD | — | — | — | — | — |
| quilting | TBD | — | — | — | — | — |
| horse_lovers | TBD | — | — | — | — | — |
| librarians | TBD | — | — | — | — | — |
| backpackers | TBD | — | — | — | — | — |
| knitting | TBD | — | — | — | — | — |
| woodworking | TBD | — | — | — | — | — |
| pilots | TBD | — | — | — | — | — |

---

## KDP Series Manager (Ongoing)
**Status:** `[ ]` Not started  
**Type:** Manual action  
**Why:** Linking Vol 1 / Vol 2 / Vol 3 variants under a KDP Series ties them together in Amazon's recommendation engine — "Customers also bought" and "Books in this series" widgets appear, multiplying visibility.

### Tasks
- [ ] For each niche that has volume_2 or volume_3 variants published, go to KDP → "Series Manager" and link them into a series
- [ ] Series name format: `SharpMind Press [Niche] Puzzle Collection`

---

## Open Decisions
These require your input before work can start:

| # | Decision | Options | Status |
|---|---|---|---|
| 1 | SDXL prompt style change | (A) Change globally for all niches, (B) A/B test on new niches only | **Awaiting your call** |
| 2 | Phase 0 method | ~~(A) Manual lookup~~, (B) `scripts/sync_asins.py` built ✓ | **Resolved — use the script** |
| 3 | Weekly book target split | (A) 20 new anchor pairs across Tier 1 niches, (B) Mix anchors + nurse/dog variants | **Awaiting your call** |

---

## Current KDP Catalog Snapshot
*As of 2026-04-20 — based on `publish_log.json`*

| Niche | Books Generated | Books Live on KDP | ASINs Recorded |
|---|---|---|---|
| nurses | 170 | ~15 (est.) | 0 |
| dog_lovers | 19 | ~3 (est.) | 0 |
| teachers | 19 | ~3 (est.) | 0 |
| er_nurse | 9 | ~1 (est.) | 0 |
| pediatric_nurse | 9 | 0 | 0 |
| travel_nurse | 9 | 0 | 0 |
| gardening | 2 | ~1 (est.) | 0 |
| sub-niches (dog/teacher) | 4 | 0 | 0 |
| **TOTAL** | **243** | **~22** | **0** |

*"Books Live" estimates are based on user's stated count of 22 — update this table once ASINs are populated.*

---

## Change Log
| Date | Phase | Change |
|---|---|---|
| 2026-04-20 | All | Document created, plan finalized |
| 2026-04-20 | Phase 0 | Built `scripts/sync_asins.py` — automated ASIN sync CLI |
| 2026-04-20 | Phase 0 | Added **Sync ASINs button** to `/uploaded` dashboard view |
| 2026-04-20 | Phase 0 | Added ASIN column to `/uploaded` table (green ✓ or yellow ⚠ Missing) |
| 2026-04-20 | Phase 0 | Added `/api/sync-asins` background job endpoint to `app.py` |
| 2026-04-28 | Phase 0 | Marked Phase 0 complete — bulk sync, per-book sync, manual ASIN entry all built and verified |
| 2026-04-28 | Phase 1 | Added `fetch_bsr_for_asin(asin)` to `src/analytics/kdp_scraper.py` — scrapes `amazon.com/dp/{asin}` via requests |
| 2026-04-28 | Phase 1 | Added `/performance` page route and `/api/performance/refresh` background job to `app.py` |
| 2026-04-28 | Phase 1 | Added `bsr_history` list lazily to publish_log entries on each refresh run |
| 2026-04-28 | Phase 1 | Added "Performance" nav tab to `base.html` |
| 2026-04-28 | Phase 1 | Created `performance.html` — BSR table with trend arrows, colour-coded ranks, "Needs Rework" flag |
