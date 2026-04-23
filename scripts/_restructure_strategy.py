#!/usr/bin/env python3
"""Restructure strategy.html: move Phase 2 to top, add all 58 niche groups."""
import re

FILE = 'src/dashboard/templates/strategy.html'
with open(FILE) as f:
    text = f.read()

print(f"Original: {len(text.splitlines())} lines")

# ── STEP 1: Update TOC ────────────────────────────────────────────────────────
old_toc = ('            <div class="col-md-4">\n'
           '                <a href="#formats" class="toc-link d-block mb-1">1. KDP Format Decision</a>\n'
           '                <a href="#series" class="toc-link d-block mb-1">2. Series Page Strategy &amp; Naming</a>\n'
           '                <a href="#series-table" class="toc-link d-block mb-1">3. Series Names \u2014 Full Reference</a>\n'
           '            </div>\n'
           '            <div class="col-md-4">\n'
           '                <a href="#pricing" class="toc-link d-block mb-1">4. Pricing ($9.99)</a>\n'
           '                <a href="#marketplaces" class="toc-link d-block mb-1">5. Multi-Marketplace Strategy</a>\n'
           '                <a href="#upload-order" class="toc-link d-block mb-1">6. Upload Order (Within Niche)</a>\n'
           '            </div>\n'
           '            <div class="col-md-4">\n'
           '                <a href="#niche-waves" class="toc-link d-block mb-1">7. Phase 2: Anchor Publishing Plan</a>\n'
           '                <a href="#timelines" class="toc-link d-block mb-1">8. Post-Upload Timelines</a>\n'
           '                <a href="#legal" class="toc-link d-block mb-1">9. Legal, Disclosure &amp; Copyright</a>\n'
           '                <a href="#children" class="toc-link d-block mb-1">10. Children\'s Content</a>\n'
           '            </div>')

new_toc = ('            <div class="col-md-4">\n'
           '                <a href="#formats" class="toc-link d-block mb-1">1. KDP Format Decision</a>\n'
           '                <a href="#niche-waves" class="toc-link d-block mb-1">2. Anchor Publishing Plan</a>\n'
           '                <a href="#series" class="toc-link d-block mb-1">3. Series Page Strategy &amp; Naming</a>\n'
           '            </div>\n'
           '            <div class="col-md-4">\n'
           '                <a href="#series-table" class="toc-link d-block mb-1">4. Series Names \u2014 Full Reference</a>\n'
           '                <a href="#pricing" class="toc-link d-block mb-1">5. Pricing ($9.99)</a>\n'
           '                <a href="#marketplaces" class="toc-link d-block mb-1">6. Multi-Marketplace Strategy</a>\n'
           '            </div>\n'
           '            <div class="col-md-4">\n'
           '                <a href="#upload-order" class="toc-link d-block mb-1">7. Upload Order (Within Niche)</a>\n'
           '                <a href="#timelines" class="toc-link d-block mb-1">8. Post-Upload Timelines</a>\n'
           '                <a href="#legal" class="toc-link d-block mb-1">9. Legal, Disclosure &amp; Copyright</a>\n'
           '                <a href="#children" class="toc-link d-block mb-1">10. Children\'s Content</a>\n'
           '            </div>')

if old_toc in text:
    text = text.replace(old_toc, new_toc)
    print("TOC updated ✓")
else:
    # Try without &amp;
    old_toc2 = old_toc.replace('&amp;', '&')
    if old_toc2 in text:
        text = text.replace(old_toc2, new_toc)
        print("TOC updated (without amp; entity) ✓")
    else:
        print("WARNING: TOC pattern not found - checking what's there...")
        idx = text.find('href="#niche-waves"')
        if idx >= 0:
            print(f"  niche-waves found at char {idx}: {text[idx:idx+80]!r}")

# ── STEP 2: Renumber section headers ──────────────────────────────────────────
renums = [
    ('7. Phase 2: Anchor Publishing Plan \u2014 10 Niches, 3 Books Each First',
     '2. Anchor Publishing Plan \u2014 Full Niche Rollout (58 Niches)'),
    ('>2. Series Page Strategy &amp; Naming Convention<',
     '>3. Series Page Strategy &amp; Naming Convention<'),
    ('>2. Series Page Strategy & Naming Convention<',
     '>3. Series Page Strategy & Naming Convention<'),
    ('>3. Series Names \u2014 Full Reference (Every Niche)<',
     '>4. Series Names \u2014 Full Reference (Every Niche)<'),
    ('>4. Pricing \u2014 $9.99 Standard Rate<',
     '>5. Pricing \u2014 $9.99 Standard Rate<'),
    ('>5. Multi-Marketplace Strategy \u2014 Where to Publish<',
     '>6. Multi-Marketplace Strategy \u2014 Where to Publish<'),
    ('>6. Upload Order \u2014 Within Each Niche Cluster<',
     '>7. Upload Order \u2014 Within Each Niche Cluster<'),
]
for old, new in renums:
    if old in text:
        text = text.replace(old, new)
        print(f"Renamed: {old[:55]!r} ✓")
    else:
        print(f"WARNING not found: {old[:55]!r}")

# ── STEP 3: Extra niche tables ────────────────────────────────────────────────
EXTRA = '''
        <!-- Phase 3 Niches (11-20) -->
        <h6 class="mb-2 mt-4"><i class="bi bi-pin me-1"></i> Phase 3 \u2014 Niches 11\u201320 (Start After Phase 2 Complete)</h6>
        <p class="small text-muted mb-2">Target after Phase 2 is fully launched (~14 weeks in). Same rotation strategy: 3 anchor books per niche, round-by-round.</p>
        <table class="table table-sm table-dark pricing-table mb-3">
            <thead><tr><th>#</th><th>Niche</th><th>Score</th><th>Gift Calendar</th><th>Why This Niche</th></tr></thead>
            <tbody>
                <tr><td>11</td><td><strong>doctors</strong></td><td><span style="color:#28a745;">71</span></td><td>Doctor's Day (Mar 30), graduation</td><td>High-income gift buyer; strong identity niche; occupational pride similar to nurses</td></tr>
                <tr><td>12</td><td><strong>new_moms</strong></td><td><span style="color:#28a745;">70</span></td><td>Mother's Day, baby showers, year-round</td><td>Milestone gift occasion; bought by partners, parents, baby shower guests</td></tr>
                <tr><td>13</td><td><strong>christmas</strong></td><td><span style="color:#28a745;">68</span></td><td>Nov\u2013Dec peak; upload Oct</td><td>Largest single seasonal spike; gift sets dominate; any niche + Christmas = double demand</td></tr>
                <tr><td>14</td><td><strong>yoga</strong></td><td><span style="color:#28a745;">67</span></td><td>Year-round (New Year, wellness gifts)</td><td>30 M+ US practitioners; wellness gift culture strong; year-round searches</td></tr>
                <tr><td>15</td><td><strong>cooking</strong></td><td><span style="color:#ffc107;">66</span></td><td>Mother's Day, Christmas, birthdays</td><td>Universal hobby; massive audience; crossover with baking buyers</td></tr>
                <tr><td>16</td><td><strong>camping</strong></td><td><span style="color:#ffc107;">65</span></td><td>Spring/summer (March\u2013August)</td><td>50 M+ US campers; seasonal spike; outdoor identity niche</td></tr>
                <tr><td>17</td><td><strong>hiking</strong></td><td><span style="color:#ffc107;">64</span></td><td>Spring/summer, year-round warm climates</td><td>Large outdoor-enthusiast market; overlaps camping but distinct buyer</td></tr>
                <tr><td>18</td><td><strong>music_lovers</strong></td><td><span style="color:#ffc107;">63</span></td><td>Year-round (birthdays, holidays)</td><td>Huge demographic; multiple sub-niches (genres, instruments); broad gift appeal</td></tr>
                <tr><td>19</td><td><strong>meditation</strong></td><td><span style="color:#17a2b8;">62</span></td><td>Year-round (New Year, wellness gifts)</td><td>Mindfulness trend growing; wellness gift culture; overlaps yoga but distinct buyer</td></tr>
                <tr><td>20</td><td><strong>travel</strong></td><td><span style="color:#17a2b8;">61</span></td><td>Year-round, summer peak</td><td>Universal pastime; perfect puzzle companion for airports and waiting rooms</td></tr>
            </tbody>
        </table>

        <!-- Phase 4 Niches (21-30) -->
        <h6 class="mb-2 mt-4"><i class="bi bi-pin me-1"></i> Phase 4 \u2014 Niches 21\u201330</h6>
        <table class="table table-sm table-dark pricing-table mb-3">
            <thead><tr><th>#</th><th>Niche</th><th>Score</th><th>Gift Calendar</th><th>Why This Niche</th></tr></thead>
            <tbody>
                <tr><td>21</td><td><strong>large_print_adults</strong></td><td><span style="color:#17a2b8;">60</span></td><td>Year-round (caregivers, holidays)</td><td>Accessibility market growing; bought by adult children for elderly parents</td></tr>
                <tr><td>22</td><td><strong>baking</strong></td><td><span style="color:#17a2b8;">59</span></td><td>Christmas, Mother's Day, year-round</td><td>Baking resurgence post-2020; highly giftable; distinct from cooking audience</td></tr>
                <tr><td>23</td><td><strong>wine_lovers</strong></td><td><span style="color:#17a2b8;">58</span></td><td>Year-round (birthday, housewarming, Christmas)</td><td>Premium gift culture; strong search volume; affluent buyer demographic</td></tr>
                <tr><td>24</td><td><strong>birdwatching</strong></td><td><span style="color:#17a2b8;">57</span></td><td>Spring (migration season), year-round</td><td>45 M+ US birders; dedicated hobbyist community; high gift purchase intent</td></tr>
                <tr><td>25</td><td><strong>ocean_lovers</strong></td><td><span style="color:#17a2b8;">56</span></td><td>Summer, year-round (coastal residents)</td><td>Strong coastal lifestyle identity; large audience; summer gift spike</td></tr>
                <tr><td>26</td><td><strong>astronomy</strong></td><td><span style="color:#17a2b8;">55</span></td><td>Year-round (space/sci-fi culture)</td><td>Growing interest (SpaceX, NASA); "space lover gift" trending; STEM gift overlap</td></tr>
                <tr><td>27</td><td><strong>sports_fans</strong></td><td><span style="color:#6c757d;">54</span></td><td>Year-round (game days, Father's Day)</td><td>Broad market; sub-niches by sport; Father's Day overlap strong</td></tr>
                <tr><td>28</td><td><strong>photography</strong></td><td><span style="color:#6c757d;">53</span></td><td>Year-round (birthdays, Christmas)</td><td>Hobbyist market; photography community active; giftable to anyone with a camera</td></tr>
                <tr><td>29</td><td><strong>teens</strong></td><td><span style="color:#6c757d;">52</span></td><td>Back to School (Aug), Christmas, birthdays</td><td>Parent-bought; defined age demographic; school year gift spikes</td></tr>
                <tr><td>30</td><td><strong>valentines_day</strong></td><td><span style="color:#6c757d;">51</span></td><td>Jan\u2013Feb peak; upload Dec</td><td>Second biggest gift holiday; romantic gifting; upload by late November</td></tr>
            </tbody>
        </table>

        <!-- Phase 5 Niches (31-40) -->
        <h6 class="mb-2 mt-4"><i class="bi bi-pin me-1"></i> Phase 5 \u2014 Niches 31\u201340</h6>
        <table class="table table-sm table-dark pricing-table mb-3">
            <thead><tr><th>#</th><th>Niche</th><th>Score</th><th>Gift Calendar</th><th>Why This Niche</th></tr></thead>
            <tbody>
                <tr><td>31</td><td><strong>beach_lovers</strong></td><td><span style="color:#6c757d;">50</span></td><td>Summer, year-round (coastal)</td><td>Seasonal spike; vacation gift; pairs well with travel niche</td></tr>
                <tr><td>32</td><td><strong>mountain_lovers</strong></td><td><span style="color:#6c757d;">49</span></td><td>Ski season (Nov\u2013Feb), hiking season</td><td>Outdoor identity; mountain culture strong across many US regions</td></tr>
                <tr><td>33</td><td><strong>knitting</strong></td><td><span style="color:#6c757d;">48</span></td><td>Fall/winter, year-round (craft season)</td><td>Loyal craft community; older demographic with purchasing power</td></tr>
                <tr><td>34</td><td><strong>librarians</strong></td><td><span style="color:#6c757d;">47</span></td><td>School Library Month (Apr), year-round</td><td>Book-adjacent audience; natural puzzle book buyers; occupational gift niche</td></tr>
                <tr><td>35</td><td><strong>horse_lovers</strong></td><td><span style="color:#6c757d;">46</span></td><td>Year-round (equestrian culture)</td><td>Dedicated equestrian community; high spend on hobby gifts; strong identity niche</td></tr>
                <tr><td>36</td><td><strong>veterinarians</strong></td><td><span style="color:#6c757d;">45</span></td><td>Vet graduation, year-round</td><td>Occupational pride; animal lover crossover; graduation gift opportunity</td></tr>
                <tr><td>37</td><td><strong>truck_drivers</strong></td><td><span style="color:#6c757d;">44</span></td><td>Year-round (trucker appreciation)</td><td>Strong occupational identity; puzzle books ideal for rest stops and downtime</td></tr>
                <tr><td>38</td><td><strong>halloween</strong></td><td><span style="color:#6c757d;">43</span></td><td>Sep\u2013Oct peak; upload Aug</td><td>Strong seasonal demand; party gift; cross-promote with spooky themes</td></tr>
                <tr><td>39</td><td><strong>thanksgiving</strong></td><td><span style="color:#6c757d;">42</span></td><td>Oct\u2013Nov peak; upload Sep</td><td>Family gathering gift; activity book for kids; complements Christmas push</td></tr>
                <tr><td>40</td><td><strong>pilots</strong></td><td><span style="color:#6c757d;">41</span></td><td>Year-round (aviation buffs, graduation)</td><td>Aviation enthusiast community; pilot gift culture strong; hobby + occupation crossover</td></tr>
            </tbody>
        </table>

        <!-- Phase 6 Niches (41-50) -->
        <h6 class="mb-2 mt-4"><i class="bi bi-pin me-1"></i> Phase 6 \u2014 Niches 41\u201350</h6>
        <table class="table table-sm table-dark pricing-table mb-3">
            <thead><tr><th>#</th><th>Niche</th><th>Score</th><th>Gift Calendar</th><th>Why This Niche</th></tr></thead>
            <tbody>
                <tr><td>41</td><td><strong>spring</strong></td><td><span style="color:#6c757d;">40</span></td><td>Mar\u2013Apr; upload Feb</td><td>Seasonal refresh gift; Mother's Day overlap; garden + renewal themes</td></tr>
                <tr><td>42</td><td><strong>summer</strong></td><td><span style="color:#6c757d;">39</span></td><td>Jun\u2013Aug; upload Apr</td><td>Vacation activity; kids out of school; beach bag book</td></tr>
                <tr><td>43</td><td><strong>easter</strong></td><td><span style="color:#6c757d;">38</span></td><td>Mar\u2013Apr; upload Feb</td><td>Spring gifting; family activity; Easter basket filler for adults</td></tr>
                <tr><td>44</td><td><strong>chefs</strong></td><td><span style="color:#6c757d;">37</span></td><td>Year-round (culinary graduation, birthdays)</td><td>Occupational identity; culinary school graduation gift; foodie culture</td></tr>
                <tr><td>45</td><td><strong>kids_8_to_10</strong></td><td><span style="color:#6c757d;">36</span></td><td>Back to School, Christmas, birthdays</td><td>Parent-purchased; age-appropriate difficulty; school gift spikes</td></tr>
                <tr><td>46</td><td><strong>kids_10_to_12</strong></td><td><span style="color:#6c757d;">35</span></td><td>Back to School, Christmas, birthdays</td><td>Pre-teen market; harder puzzles; parental purchase decision</td></tr>
                <tr><td>47</td><td><strong>mechanics</strong></td><td><span style="color:#6c757d;">34</span></td><td>Year-round (Mechanic's Day: Jul 29)</td><td>Trade occupation identity; Father's Day overlap; hands-on community</td></tr>
                <tr><td>48</td><td><strong>crocheting</strong></td><td><span style="color:#6c757d;">33</span></td><td>Fall/winter, year-round</td><td>Loyal crafting community; overlaps knitting but distinct; older female demographic</td></tr>
                <tr><td>49</td><td><strong>quilting</strong></td><td><span style="color:#6c757d;">32</span></td><td>Year-round (quilt shows, craft fairs)</td><td>Dedicated quilt community; older demographic; strong hobby identity</td></tr>
                <tr><td>50</td><td><strong>scrapbooking</strong></td><td><span style="color:#6c757d;">31</span></td><td>Year-round (milestones, memory-keeping)</td><td>Memory-keeping hobby; craft fair overlap; loyal niche community</td></tr>
            </tbody>
        </table>

        <!-- Phase 7 Niches (51-58) -->
        <h6 class="mb-2 mt-4"><i class="bi bi-pin me-1"></i> Phase 7 \u2014 Niches 51\u201358 (Long-Tail)</h6>
        <table class="table table-sm table-dark pricing-table mb-3">
            <thead><tr><th>#</th><th>Niche</th><th>Score</th><th>Gift Calendar</th><th>Why This Niche</th></tr></thead>
            <tbody>
                <tr><td>51</td><td><strong>kids_6_to_8</strong></td><td><span style="color:#6c757d;">30</span></td><td>Christmas, Back to School, birthdays</td><td>Early reader; parent-purchased; simpler puzzle types (mazes, simple word search)</td></tr>
                <tr><td>52</td><td><strong>painting</strong></td><td><span style="color:#6c757d;">29</span></td><td>Year-round (art community)</td><td>Artist hobby community; creative identity; "painter gift" culture</td></tr>
                <tr><td>53</td><td><strong>woodworking</strong></td><td><span style="color:#6c757d;">28</span></td><td>Father's Day, Christmas, birthdays</td><td>Maker/DIY culture; Father's Day gift; strong hobbyist identity</td></tr>
                <tr><td>54</td><td><strong>rv_travelers</strong></td><td><span style="color:#6c757d;">27</span></td><td>Spring/summer (RV season)</td><td>RV lifestyle growing; long-haul downtime reading; community-strong niche</td></tr>
                <tr><td>55</td><td><strong>road_trip</strong></td><td><span style="color:#6c757d;">26</span></td><td>Summer, Memorial/Labor Day weekends</td><td>Car passenger activity; seasonal travel spike; family road trip gift</td></tr>
                <tr><td>56</td><td><strong>cruise_lovers</strong></td><td><span style="color:#6c757d;">25</span></td><td>Year-round (cruise season peaks Jan, summer)</td><td>Onboard entertainment; cruise passengers need downtime activities; affluent demographic</td></tr>
                <tr><td>57</td><td><strong>backpackers</strong></td><td><span style="color:#6c757d;">24</span></td><td>Summer, gap year</td><td>Trail downtime; lightweight entertainment; young adventurer demographic</td></tr>
                <tr><td>58</td><td><strong>camping_road_trip</strong></td><td><span style="color:#6c757d;">23</span></td><td>Summer, Memorial/Labor Day</td><td>Combines camping + road trip audiences; dual-appeal niche; campfire activity gift</td></tr>
            </tbody>
        </table>
'''

marker = '\n        <!-- 3 Anchor Books per Niche -->'
if marker in text:
    text = text.replace(marker, EXTRA + '\n        <!-- 3 Anchor Books per Niche -->')
    print("Extra niche tables inserted ✓")
else:
    print("WARNING: Anchor Books marker not found")

# ── STEP 4: Update portfolio projection ────────────────────────────────────────
old_proj = (
    '                <tr style="background:#1a3320;"><td><strong>Phase 2 \u2014 Rounds 1\u20137</strong></td>'
    '<td>10</td><td>~200</td><td>200</td><td><strong>~14 weeks</strong></td></tr>\n'
    '                <tr><td>Phase 3 \u2014 Next 10 niches</td><td>10</td><td>~200</td><td>400</td><td>~28 weeks</td></tr>\n'
    '                <tr><td>Phase 4 \u2014 Remaining niches</td><td>~38</td><td>~760</td><td>~1,160</td><td>~18 months</td></tr>'
)
new_proj = (
    '                <tr style="background:#1a3320;"><td><strong>Phase 2 \u2014 Rounds 1\u20137</strong></td>'
    '<td>10</td><td>~200</td><td>200</td><td><strong>~14 weeks</strong></td></tr>\n'
    '                <tr><td>Phase 3 \u2014 Niches 11\u201320</td><td>10</td><td>~200</td><td>400</td><td>~28 weeks</td></tr>\n'
    '                <tr><td>Phase 4 \u2014 Niches 21\u201330</td><td>10</td><td>~200</td><td>600</td><td>~42 weeks</td></tr>\n'
    '                <tr><td>Phase 5 \u2014 Niches 31\u201340</td><td>10</td><td>~200</td><td>800</td><td>~56 weeks</td></tr>\n'
    '                <tr><td>Phase 6 \u2014 Niches 41\u201350</td><td>10</td><td>~200</td><td>1,000</td><td>~70 weeks</td></tr>\n'
    '                <tr><td>Phase 7 \u2014 Niches 51\u201358</td><td>8</td><td>~160</td><td>~1,160</td><td>~82 weeks</td></tr>'
)
if old_proj in text:
    text = text.replace(old_proj, new_proj)
    print("Portfolio projection updated ✓")
else:
    print("WARNING: Portfolio projection old pattern not found - trying alternate search...")
    if 'Phase 3 \u2014 Next 10 niches' in text:
        # it's already partially updated perhaps
        print("  'Phase 3 - Next 10 niches' string found, manual check needed")
    elif '~760' in text:
        print("  '~760' still present")

# ── STEP 5: Physically move niche-waves section to position 2 ─────────────────
# The section includes its preceding comment block.
# We find the block using regex and move it to after section 1.

COMMENT_PATTERN = (
    r'(\n<!-- [=\u2550]{30,} -->\n<!-- 7\. NICHE WAVE PRIORITY[^\n]*-->\n<!-- [=\u2550]{30,} -->\n'
    r'<div id="niche-waves"[\s\S]+?</div>\n</div>)\n'
)

m7 = re.search(COMMENT_PATTERN, text)

SEC1_END_PATTERN = (
    r'(    </div>\n</div>)\n\n(<!-- [=\u2550]{30,} -->\n<!-- 2\. SERIES PAGE)'
)
m1 = re.search(SEC1_END_PATTERN, text)

if m7 and m1:
    sec7_block = m7.group(1)
    # Build new section 2 comment block
    new_comment = (
        '\n<!-- =============================================================== -->\n'
        '<!-- 2. ANCHOR PUBLISHING PLAN -->\n'
        '<!-- =============================================================== -->\n'
    )
    # Update the comment inside sec7_block from 7 to 2
    sec7_updated = re.sub(
        r'<!-- 7\. NICHE WAVE PRIORITY[^\n]*-->',
        '<!-- 2. ANCHOR PUBLISHING PLAN -->',
        sec7_block
    )
    # Build the insertion: <end of sec1>\n\n<new sec2 block>\n\n<old sec2 comment>
    old_boundary = m1.group(0)
    new_boundary = (
        m1.group(1) + '\n\n'
        + sec7_updated
        + '\n\n'
        + m1.group(2)
    )
    text = text.replace(old_boundary, new_boundary, 1)

    # Now remove the original section 7 from its old position
    m7b = re.search(COMMENT_PATTERN, text)
    if m7b:
        # Check it's still at its old location (after series, series-table, etc.)
        old_idx = m7b.start()
        series_idx = text.find('id="series"')
        if old_idx > series_idx:
            text = text[:m7b.start()] + '\n' + text[m7b.end():]
            print("Section 7 physically moved to position 2 ✓")
        else:
            print("Section 7 is already at the right position ✓")
    else:
        print("Second section 7 match not found - may already be moved")
else:
    print(f"WARNING: Physical move failed (m7={bool(m7)}, m1={bool(m1)})")
    if not m7:
        # Try simpler match
        idx = text.find('<div id="niche-waves"')
        print(f"  niche-waves div at char {idx}")
        if idx >= 0:
            print(f"  Context before: {text[max(0,idx-200):idx]!r}")

# ── STEP 6: Write back ────────────────────────────────────────────────────────
with open(FILE, 'w') as f:
    f.write(text)
print(f"\nFile written: {len(text.splitlines())} lines")
