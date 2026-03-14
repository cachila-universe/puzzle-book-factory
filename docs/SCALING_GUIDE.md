# Scaling Guide

## Overview

This guide describes a proven trajectory from your first puzzle book to a portfolio of 1,000+ titles generating meaningful passive income. The strategy is built on three pillars: **algorithmic production at scale**, **niche clustering for discoverability**, and **compound portfolio growth** through systematic reinvestment.

---

## Phase 1 — Foundation (Months 1–3)

**Goal:** Establish a repeatable workflow and publish 30–50 books.

### Week 1–2: Environment and Process
- Complete setup (see `SETUP_MANUAL.md`)
- Publish your first 3 books manually, following every step of the KDP upload checklist
- Time each stage to identify bottlenecks

### Week 3–4: Niche Research
Select 5–6 starter niches using these criteria:
- **Search volume:** Use KDP category browsers and Amazon autocomplete
- **Low competition:** Avoid oversaturated niches like generic "brain teasers"
- **Buyer intent:** Choose niches where the audience buys books as gifts or for personal use (nurses, teachers, retirement themes)
- **Seasonality awareness:** Mother's Day / Christmas niches spike seasonally — start 8 weeks ahead

### Months 2–3: First Series Cluster
Build your first "niche cluster" — 3 puzzle types across the same theme:
```
Gardening Word Search Vol. 1-3
Gardening Sudoku Vol. 1-2
Gardening Maze Book Vol. 1
```
Six books from one niche cluster cross-promote each other in Amazon's "customers also bought" algorithm.

**Month 1–3 targets:**
- 30–50 books published
- 3–5 niche clusters
- First organic sales (typically weeks 4–8)

---

## Phase 2 — Expansion (Months 4–6)

**Goal:** Scale to 150+ books and identify your 3–5 best-performing niches.

### Optimising the Batch Pipeline
By month 4, your batch YAML should generate 5–10 books per run:

```yaml
# config/weekly_batch.yaml
books:
  - niche: nurses
    type: word_search
    volumes: 3
  - niche: fishing
    type: sudoku
    difficulty: easy
    volumes: 2
  - niche: camping
    type: maze
    volumes: 2
  - niche: gardening
    type: word_search
    volumes: 3
```

Run this weekly. Upload 2 books per day (within KDP's safe limits).

### Cover Quality Improvement
Invest in better cover photography at this stage:
- Source 20–30 personal landscape photos or license-free images
- Build a cover template library in Canva (one per niche cluster)
- A/B test two cover styles for your best-selling niche

### Analytics and Iteration
- Export your KDP sales report monthly (CSV)
- Calculate revenue per niche per puzzle type
- Double down on what sells; pause or drop what doesn't

**Month 4–6 targets:**
- 100–150 books published
- First $100–$500 monthly royalties
- 3 proven "anchor niches" identified

---

## Phase 3 — Portfolio Compounding (Months 7–12)

**Goal:** Reach 300–500+ books. Monthly royalties compound as the catalogue grows because older books accumulate reviews and Amazon ranking authority.

### Automation Investment
At this stage, set up a scheduled batch job (cron or Windows Task Scheduler):

```bash
# Every weekday at 9pm, generate tomorrow's upload queue
0 21 * * 1-5 /path/to/.venv/bin/python -m src.cli batch \
    --config config/daily_batch.yaml \
    --output output/$(date +%Y-%m-%d)
```

### Series Depth Strategy
Extend successful series to 10+ volumes:
- Each new volume refreshes the series in Amazon's "new releases" feed
- Longer series commands more shelf space in search results
- Buyers of volume 1 are automatically notified of new volumes

### Platform Expansion
After establishing KDP presence, expand to:

| Platform | Notes |
|----------|-------|
| **IngramSpark** | Wholesale distribution to bookstores; same PDFs |
| **Barnes & Noble Press** | Low-competition vs Amazon |
| **Lulu** | Global distribution, especially EU |
| **Etsy (digital download)** | Printable PDF puzzles; no printing costs |

**Month 7–12 targets:**
- 300–500 books published
- $500–$2,000+ monthly royalties
- Multi-platform presence

---

## Niche Selection Strategy

Prioritise niches that satisfy all of the following:
1. **Gift-able:** People buy puzzle books as gifts (birthdays, Christmas, retirement)
2. **Identity-based:** "Nurses Word Search" sells to nurses AND to people buying gifts for nurses
3. **Seasonal upside:** Can be promoted around a holiday or event
4. **Low IP risk:** Avoid celebrity names, trademarked characters, and licensed properties

**Top-performing niche categories (2024):**
- Profession-themed: nurses, teachers, firefighters, police, military
- Retirement / milestone: retirement gift books, 60th birthday puzzles
- Hobby: gardening, fishing, cooking, baking, knitting
- Location: state-themed, national parks, city word searches
- Pet lovers: dog breeds, cat lovers, bird watchers

---

## Series Clustering

A cluster is 6–12 books on the same theme, mixing puzzle types and difficulty levels:

```
FISHING CLUSTER (12 books)
├── Fishing Word Search — Easy (Vol. 1, 2, 3)
├── Fishing Word Search — Large Print (Vol. 1, 2)
├── Fishing Sudoku — Easy (Vol. 1, 2)
├── Fishing Sudoku — Medium (Vol. 1)
├── Fishing Maze Book (Vol. 1)
└── Fishing Puzzle Sampler (mixed types)
```

Amazon's A9 algorithm treats these as a coherent series, boosting discoverability for all titles in the cluster when any one title gains traction.

---

## Hiring a Virtual Assistant

Once you reach 150+ books and steady revenue, delegate KDP upload tasks to a VA:

**VA tasks (2–3 hours/day):**
- Upload generated PDFs to KDP using the checklist
- Design covers from your Canva template
- Monitor KDP dashboard for review requests or quality issues
- Maintain a spreadsheet tracking all ASINs, niches, and pricing

**Hire on:** Upwork, OnlineJobs.ph (best for English-proficient VAs)
**Cost:** $5–$10/hour; budget $200–$400/month at the start

---

## Tracking and Reinvestment

### Track these KPIs monthly:
- Total books live
- New books published
- Total royalties (KDP dashboard → Reports → Prior Month Royalties)
- Revenue per niche (requires manual spreadsheet)
- Best-selling puzzle type

### Reinvestment allocation (suggested):
| Royalties | Reinvest in |
|-----------|------------|
| First $500 | Cover design tools (Canva Pro) |
| $500–$1,500 | VA for uploads (10 hrs/week) |
| $1,500–$3,000 | Expanded niche research tools |
| $3,000+ | Additional VA, platform expansion, ads |

---

## The 1,000-Book Portfolio Strategy

At 1,000 published titles, even a modest average of $0.50/book/month generates $500/month in fully passive royalties — with no ongoing work beyond occasional uploads and price adjustments.

**Timeline to 1,000 books (publishing 5/week):**
- Week 1–4: Setup, first 20 books
- Month 3: 60 books
- Month 6: 120 books
- Month 12: 240 books
- Month 18: 360 books (with VA at 10/week)
- Month 24: 600 books
- Month 30: 1,000 books

The key insight: the **catalogue compounds**. Every book you published 18 months ago is still earning. Your hourly rate increases every month even if your daily output stays constant.
