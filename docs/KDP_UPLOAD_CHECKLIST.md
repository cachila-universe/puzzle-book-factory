# KDP Upload Checklist

## Pre-Upload Verification

Before opening KDP, confirm:
- [ ] `interior.pdf` opens correctly in a PDF viewer
- [ ] All puzzle pages render without blank or corrupt sections
- [ ] Solutions section is present at the back of the book
- [ ] `metadata.json` has been reviewed — title, subtitle, description look correct
- [ ] `ai_disclosure.txt` KDP text has been copied to your clipboard
- [ ] Cover image is sized correctly (see `docs/COVER_GUIDE.md`)
- [ ] Daily publish limit has not been reached (`python -m src.cli status`)

---

## Step 1 — Book Details

1. Log in at [kdp.amazon.com](https://kdp.amazon.com) → **+ Paperback**
2. **Language:** English
3. **Book Title:** paste from `metadata.json → title`
4. **Subtitle:** paste from `metadata.json → subtitle`
5. **Series:** enter series name and volume number if applicable
6. **Edition Number:** leave blank for first edition
7. **Author:** your publishing name or pen name
8. Click **Save and Continue**

## Step 2 — ISBN

- Select **Get a free KDP ISBN** unless you have your own
- If using your own ISBN, enter it and set publisher name
- Record the assigned ISBN in your tracking spreadsheet

## Step 3 — Interior PDF

1. **Print options:** Black & white interior, white paper (standard for puzzle books)
2. **Trim size:** 8.5 × 11 inches (matches factory default)
3. **Bleed:** No bleed
4. **Upload:** drag `interior.pdf` into the upload area
5. Wait for KDP preflight check — resolve any errors before continuing
6. Use the **Preview** tool to verify page layout at thumbnail and full size

## Step 4 — Cover

**Option A — Your own cover:**
1. Select **Upload a cover you already have**
2. Upload your cover PDF or JPEG (300 DPI minimum)
3. Verify the spine text is readable

**Option B — KDP Cover Creator:**
1. Select **Launch Cover Creator**
2. Choose a template, upload your background photo
3. Enter title and author name
4. Save and return to the upload flow

## Step 5 — AI Disclosure

1. In the **Book Description** field, write your description (from `metadata.json → description`)
2. At the **end** of the description, paste the full disclosure text from `ai_disclosure.txt`
3. The disclosure must be human-readable in the description — do not hide it in HTML comments

## Step 6 — Rights and Pricing

1. **Territories:** Worldwide rights (unless you have restrictions)
2. **Primary marketplace:** Amazon.com
3. **List price:** use value from `metadata.json → price` (typically $5.99–$7.99)
4. Other marketplaces auto-populate — adjust EU pricing if VAT affects net royalty
5. Verify **Royalty** shows 60% and **Estimated royalty** is above $2.00

## Step 7 — Review

1. Click **Save and Continue** → **Book Preview**
2. Page through the preview — check:
   - Title page correct
   - No overflow text or clipped puzzle grids
   - Solutions section present
   - Copyright page visible
3. Approve the preview

## Step 8 — Publish

1. Click **Publish Your Paperback Book**
2. KDP review typically takes 24–72 hours
3. Record the **ASIN** (shown in your KDP bookshelf) in your tracking spreadsheet
4. Set a calendar reminder to check review status after 3 days

---

## Post-Upload Verification

Within 3 days of publishing:
- [ ] Book appears in KDP bookshelf with status "Live"
- [ ] Search Amazon for the title — verify it appears
- [ ] Check that cover image displays correctly
- [ ] Order a proof copy to verify physical print quality (first time per trim size)
- [ ] Record ASIN, publish date, and niche in tracking spreadsheet

---

## Common Rejection Reasons

| Rejection | Fix |
|-----------|-----|
| Duplicate content | Change at least 20% of puzzles; edit title/description |
| Low-content book | Ensure 50+ pages with substantive puzzle content |
| Cover quality | Re-export at 300 DPI; check spine width matches KDP calculator |
| Interior formatting | Re-export PDF with correct trim size and no crop marks |
| Misleading title | Remove any claims not supported by the content |
| Missing AI disclosure | Add disclosure text to book description |

---

## Per-Book Checklist (Printable)

```
Book ID: __________ Niche: __________ Type: __________

PRE-UPLOAD
[ ] PDF verified in viewer
[ ] Metadata reviewed
[ ] Disclosure text ready
[ ] Cover ready at 300 DPI
[ ] Daily limit checked

KDP UPLOAD
[ ] Title/subtitle entered
[ ] ISBN assigned
[ ] Interior PDF uploaded + preflight passed
[ ] Cover uploaded
[ ] Disclosure in description
[ ] Price set
[ ] Preview approved
[ ] Published

POST-UPLOAD
[ ] ASIN recorded: ______________
[ ] Status "Live" confirmed
[ ] Appears in Amazon search
```
