"""Cover generator – creates KDP-compliant cover PNG and PDF.

Supports two background modes:
- **sdxl**: Generates a unique AI background via Stable Diffusion XL (Apple MPS).
- **gradient**: Fast deterministic gradient (no GPU required).

Set ``covers.background_source`` in settings.yaml to choose.
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

from ..utils.helpers import load_palettes, load_settings, get_project_root, ensure_dir
from ..utils.image_library import ImageLibrary
from .typography import Typography
from . import identity


# KDP spine width constants (inches per page)
_SPINE_WHITE = 0.002252
_SPINE_CREAM = 0.0025
_SPINE_MIN = 0.0625
_BLEED = 0.125  # inches

# Toggle ISBN barcode placeholder on the back cover.
# Set to True to render a barcode box; False to leave the area clear for KDP.
_DRAW_ISBN_PLACEHOLDER = False

# SDXL niche-aware prompt fragments organised by image style.
# Three styles per niche:
#   "iconic"   – focus on recognisable objects & tools (no people)
#   "scenic"   – an activity scene with a stylised cartoon/animated figure
#   "whimsical"– a cute animated character embodying the niche
# Art style is appended separately via _ART_STYLE.
_NICHE_PROMPTS: Dict[str, Dict[str, str]] = {
    # ── Hobbies ──
    "gardening": {
        "iconic": "lush garden scene with blooming roses, watering can, terracotta pots, green foliage, garden trowel, morning sunlight through a trellis",
        "scenic": "person in garden gloves sitting on a garden bench with an open puzzle book, trowel and terracotta pot beside them, lush green garden backdrop, warm morning sunlight",
        "whimsical": "cute animated character in overalls and sun hat, holding a watering can in a whimsical garden, giant sunflowers, happy bees",
        "puzzle_art": "gardening-themed desk with terracotta pots and seed packets, bright green sprouts, garden trowel and floral gloves, colorful flower illustrations decorating the edges",
    },
    "fishing": {
        "iconic": "calm lake at golden sunrise, fishing rod resting on a wooden dock, tackle box, bobber floating on still water, misty reflections",
        "scenic": "person in a fishing vest sitting on a wooden dock with an open puzzle book on their knees, fishing rod propped beside them, still lake at golden sunrise in background",
        "whimsical": "adorable animated character in a fishing vest, proudly holding a big cartoon fish, lakeside setting, reeds and dragonflies",
        "puzzle_art": "fishing-themed desk with tackle box full of colorful lures, bobber and fishing line, worn leather fishing journal, lake map pinned down, wooden dock plank surface",
    },
    "camping": {
        "iconic": "cozy campfire in a forest clearing, canvas tent, starry night sky, pine trees, warm lantern glow, marshmallows on sticks",
        "scenic": "person in a flannel shirt sitting on a log by a campfire with an open puzzle book, tent visible in the background, pine forest silhouette, warm firelight glow at dusk",
        "whimsical": "cute cartoon character peeking out of a tent with a flashlight, campfire, smiling moon, forest animals watching",
        "puzzle_art": "overhead flat-lay on a camping blanket, open puzzle book showing a grid page, pencil beside it, tin camp mug, small lantern, and pine cone arranged nearby, warm campfire light from the side",
    },
    "hiking": {
        "iconic": "mountain trail with golden hour light, hiking boots on rocky path, wildflowers, panoramic mountain vista, wooden trail marker",
        "scenic": "person in hiking gear sitting on a mountain rock with an open puzzle book, backpack leaned against the rock, panoramic mountain vista behind them, golden hour light",
        "whimsical": "cheerful cartoon adventurer at a mountain summit, planting a tiny flag, panoramic view, clouds below, sunrise glow",
        "puzzle_art": "overhead flat-lay on a trail map spread open on a rock, open puzzle book showing a grid page, pencil beside it, compass, worn hiking glove, and small wildflower arranged nearby, crisp daylight",
    },
    "birdwatching": {
        "iconic": "pair of binoculars resting on a log, colorful songbirds perched on branches, field guide notebook, forest canopy, morning dew",
        "scenic": "person with binoculars around their neck sitting quietly on a log with an open puzzle book, colorful birds perched on branches around them, soft dappled morning forest light",
        "whimsical": "cute animated character with oversized binoculars, colourful birds landing on their arms and hat, lush tree branches",
        "puzzle_art": "overhead flat-lay on a wooden table outdoors, open puzzle book showing a grid page, pencil beside it, binoculars, small field guide, and two feathers arranged nearby, soft natural morning light",
    },
    "cooking": {
        "iconic": "rustic kitchen scene with fresh herbs, copper pots on a stove, wooden cutting board with vegetables, warm golden lighting",
        "scenic": "person in a kitchen apron sitting at a kitchen island with an open puzzle book, steaming mug beside them, bunches of fresh herbs in background, warm golden kitchen light",
        "whimsical": "adorable cartoon cook character in a tall chef hat, juggling colourful vegetables, steaming pots, cozy kitchen",
        "puzzle_art": "overhead flat-lay on a rustic kitchen table, open puzzle book showing a grid page, pencil beside it, wooden spoon, sprigs of fresh rosemary and thyme, and a small ceramic bowl arranged nearby, warm kitchen light",
    },
    "baking": {
        "iconic": "fresh baked bread and croissants on wooden table, flour dusted rolling pin, mixing bowl, oven mitts, warm bakery atmosphere",
        "scenic": "person in a flour-dusted apron sitting at a kitchen table with an open puzzle book, rolling pin and mixing bowl visible on the counter behind them, warm bakery light",
        "whimsical": "cute animated character covered in flour, surrounded by towering cupcakes and pastries, happy bakery scene, sweet aromas",
        "puzzle_art": "overhead flat-lay on a flour-dusted wooden surface, open puzzle book showing a grid page, pencil beside it, small rolling pin, a cookie cutter, and a scattered recipe card arranged nearby, warm light",
    },
    "knitting": {
        "iconic": "colorful yarn balls in a wicker basket, wooden knitting needles, cozy knitted blanket draped over armchair, soft warm light",
        "scenic": "person in a cozy sweater sitting in an armchair with an open puzzle book on their lap, balls of colorful yarn in a basket beside them, cat curled up nearby, warm fireplace glow",
        "whimsical": "cute animated character tangled in a rainbow of yarn, knitting needles in hand, playful cat, oversized knitted hat",
        "puzzle_art": "overhead flat-lay on a cozy knitted blanket, open puzzle book showing a grid page, pencil resting on it, two colorful yarn balls, wooden knitting needles, and a small knitted swatch arranged around, warm soft light",
    },
    "crocheting": {
        "iconic": "crochet hooks and colorful yarn skeins, handmade granny squares, cozy craft corner, soft pastel colors, warm afternoon light",
        "scenic": "person in a cozy cardigan sitting in a sunlit window nook with an open puzzle book, crochet hook and yarn skein in a basket beside them, warm afternoon light",
        "whimsical": "cute animated character with giant crochet hook, creating a rainbow blanket, yarn skeins floating around, pastel dream scene",
        "puzzle_art": "overhead flat-lay on a soft pastel blanket, open puzzle book showing a grid page, pencil beside it, crochet hook, two colorful yarn skeins, and a small granny square arranged nearby, warm soft light",
    },
    "photography": {
        "iconic": "vintage camera on tripod, camera lenses, film rolls, golden hour landscape through viewfinder, photography studio backdrop",
        "scenic": "person with a camera bag slung over one shoulder sitting on a hilltop at sunset with an open puzzle book on their lap, camera and lens beside them, warm golden sky behind them",
        "whimsical": "adorable animated character peeping through an oversized camera, flash going off, photos flying around, studio lights",
        "puzzle_art": "overhead flat-lay on a dark wood table, open puzzle book showing a grid page, pencil beside it, vintage film camera, empty film canister, and lens cap arranged nearby, warm studio light",
    },
    "painting": {
        "iconic": "artist easel with canvas, palette of vibrant oil paints, paintbrushes in a jar, art studio with natural window light, splashes of color",
        "scenic": "person in a paint-splattered smock sitting at an easel with an open puzzle book on their knee, paintbrushes in a jar and a palette on a stool nearby, studio with large window, warm afternoon light",
        "whimsical": "cute animated character with a giant paintbrush, rainbow paint dripping everywhere, happy art studio, canvas coming to life",
        "puzzle_art": "overhead flat-lay on a wooden artist table, open puzzle book showing a grid page, pencil beside it, watercolor palette, a paintbrush, and a paint-speckled cloth arranged nearby, natural window light",
    },
    "woodworking": {
        "iconic": "woodworking workshop with hand tools, wooden shavings, hand plane on oak board, saw, wood grain close-up, warm workshop lighting",
        "scenic": "person in work overalls sitting on a workshop stool with an open puzzle book, workbench with hand tools behind them, wood shavings on the floor, warm workshop lighting",
        "whimsical": "cute animated character with oversized saw building a birdhouse, wood shavings, cozy workshop, sawdust in the air",
        "puzzle_art": "overhead flat-lay on a wood grain workbench surface, open puzzle book showing a grid page, pencil beside it, small hand plane, measuring tape, and fresh wood shavings arranged naturally nearby, warm workshop light",
    },
    "quilting": {
        "iconic": "colorful patchwork quilt squares laid out, sewing machine, fabric swatches, thread spools, quilting frame, cozy craft room",
        "scenic": "person in a flannel shirt sitting beside a quilting frame with an open puzzle book, colorful fabric squares spread around them, sewing basket nearby, warm afternoon light",
        "whimsical": "cute animated character wrapped in a giant patchwork quilt, sewing needle and thread, colourful fabric squares floating",
        "puzzle_art": "overhead flat-lay on colorful quilting fabric swatches spread on a table, open puzzle book showing a grid page, pencil beside it, small pincushion, two thread spools, and fabric scissors arranged nearby, soft natural light",
    },
    "scrapbooking": {
        "iconic": "scrapbook open on table with photos, decorative washi tape, scissors, stickers, colorful paper cutouts, crafting supplies",
        "scenic": "person in a casual sweater sitting at a craft table with an open puzzle book, scissors and washi tape rolls beside them, scattered photos and stickers around, warm desk lamp light",
        "whimsical": "cute animated character surrounded by floating photos and stickers, giant scissors cutting decorative paper, sparkles",
        "puzzle_art": "overhead flat-lay on a craft table, open puzzle book showing a grid page, pencil beside it, two washi tape rolls, small scissors, and decorative sticker sheets arranged nearby, warm craft light",
    },
    # ── Professions ──
    "nurses": {
        "iconic": "stethoscope draped over medical textbooks, nurse cap, clipboard with heart monitor chart, soft blue scrubs folded neatly, calming hospital flowers, first aid kit",
        "scenic": "person in blue scrubs sitting at a hospital break room table with an open puzzle book, stethoscope draped over their shoulder, coffee mug beside them, soft warm window light",
        "whimsical": "cute animated nurse character with oversized stethoscope, big caring eyes, first aid kit, hearts floating around, cheerful hospital",
        "puzzle_art": "overhead flat-lay on a clean white desk, open puzzle book showing a grid page, pencil resting on it, stethoscope coiled beside, nurse ID badge, and a small succulent plant arranged nearby, warm soft light",
    },
    "teachers": {
        "iconic": "wooden desk with red apple, stack of colorful textbooks, pencil holder, chalkboard with equations, globe, cheerful classroom",
        "scenic": "person in a casual blazer sitting at a teacher's desk with an open puzzle book, stack of colorful textbooks and a red apple beside them, bright classroom in background",
        "whimsical": "cute animated teacher character with giant pencil, books flying around, apple on head, bright stars and sparkles floating",
        "puzzle_art": "overhead flat-lay on a wooden teacher's desk, open puzzle book showing a grid page, pencil beside it, red apple, a few gold star stickers, and a small globe arranged nearby, warm classroom light",
    },
    "firefighters": {
        "iconic": "shiny red fire helmet, fire truck ladder, coiled fire hose, firefighter axe, dalmatian, brave red and orange dramatic sky",
        "scenic": "person in a navy station uniform sitting on a fire station bench with an open puzzle book, fire helmet and gloves on the bench nearby, fire truck visible in background, bold warm light",
        "whimsical": "cute animated firefighter character with oversized helmet, riding a dalmatian, fire truck, bright red and gold, action pose",
        "puzzle_art": "overhead flat-lay on a firehouse bench, open puzzle book showing a grid page, pencil beside it, fire helmet, folded station jacket sleeve, and a small rubber dalmatian figurine arranged nearby, warm light",
    },
    "truck_drivers": {
        "iconic": "big rig truck on open highway at sunset, steering wheel, road stretching to horizon, mile marker sign, CB radio, wide sky",
        "scenic": "person in a trucker cap seen from three-quarter behind, sitting in a roadside diner booth with an open puzzle book, coffee mug and folded road map beside them, wide diner window with highway visible outside",
        "whimsical": "cute animated trucker character waving from cab window, giant colourful big rig, open road, desert sunset, mile markers",
        "puzzle_art": "overhead flat-lay on a diner table, open puzzle book showing a grid page, pencil beside it, trucker cap, folded road map, and a diner coffee mug arranged nearby, warm highway window light",
    },
    "doctors": {
        "iconic": "stethoscope on white coat pocket, medical bag, prescription pad, anatomical heart model, clean clinic desk, calming blue and white tones",
        "scenic": "person in a white doctor's coat sitting in a clinic office with an open puzzle book, stethoscope on the desk, medical diplomas on the wall behind them, calm blue and white interior light",
        "whimsical": "cute animated doctor character with oversized stethoscope and head mirror, holding a heart model, medical bag, warm caring scene",
        "puzzle_art": "overhead flat-lay on a clean clinical desk, open puzzle book showing a grid page, pencil resting on it, stethoscope, medical pen, and a small anatomical heart model arranged nearby, cool clean white light",
    },
    "veterinarians": {
        "iconic": "veterinary clinic with stethoscope, paw print chart, pet carrier, friendly dog and cat toys, medical supplies, warm caring atmosphere",
        "scenic": "person in a vet coat seen from three-quarter behind, sitting in a clinic with an open puzzle book, a friendly cat perched on the counter nearby, paw print artwork on the wall, warm caring light",
        "whimsical": "cute animated vet character surrounded by happy cartoon animals, puppy licking their face, kitten on shoulder, paw prints",
        "puzzle_art": "overhead flat-lay on a clinic examination table, open puzzle book showing a grid page, pencil beside it, stethoscope, small pet toy, and a paw print chart arranged nearby, warm care light",
    },
    "chefs": {
        "iconic": "professional chef knife on cutting board, tall white chef hat, copper pans, fresh ingredients, kitchen flames, gourmet plating",
        "scenic": "person in chef whites sitting on a kitchen stool with an open puzzle book, tall toque on the counter beside them, copper pans hanging in background, warm professional kitchen light",
        "whimsical": "adorable animated chef character with giant chef hat, riding a frying pan, food fireworks, kitchen utensils dancing",
        "puzzle_art": "overhead flat-lay on a chef's wooden cutting board, open puzzle book showing a grid page, pencil beside it, small paring knife edge away, sprig of rosemary, and a folded kitchen towel arranged nearby, warm kitchen light",
    },
    "librarians": {
        "iconic": "towering bookshelves in grand library, reading lamp, open antique book, library card catalog, cozy reading nook, warm golden light",
        "scenic": "person in a cozy cardigan sitting in a reading nook between towering bookshelves with an open puzzle book, reading glasses resting on the page, warm library lamp glow around them",
        "whimsical": "cute animated librarian character with round glasses, balancing a tower of books, magical library, books flying off shelves",
        "puzzle_art": "overhead flat-lay on a library reading table, open puzzle book showing a grid page, pencil beside it, small stack of hardcover books, reading glasses, and a library card arranged nearby, warm golden lamp light",
    },
    "mechanics": {
        "iconic": "auto repair garage with open hood, wrenches and socket set, engine parts, oil can, lift rack, industrial workshop lighting",
        "scenic": "person in a mechanic's work shirt seen from three-quarter behind, sitting on a garage step with an open puzzle book, toolbox and oil can nearby, workshop with car on a lift in background, industrial warm light",
        "whimsical": "cute animated mechanic character with oversized wrench, grease on cheeks, friendly robot car, colourful garage setting",
        "puzzle_art": "overhead flat-lay on a clean section of workshop bench, open puzzle book showing a grid page, pencil beside it, a small wrench, handful of nuts and bolts, and a folded shop rag arranged nearby, warm workshop light",
    },
    "pilots": {
        "iconic": "airplane cockpit instruments, aviator sunglasses on flight map, clear blue sky above clouds, control yoke, aviation compass, runway at dawn",
        "scenic": "person in a pilot uniform sitting in an airport lounge with an open puzzle book, aviator cap and flight bag on the seat beside them, wide window with aircraft visible outside, calm light",
        "whimsical": "cute animated pilot character with oversized aviator goggles, waving from a colourful propeller plane, clouds and birds",
        "puzzle_art": "overhead flat-lay on a flight crew table, open puzzle book showing a grid page, pencil beside it, aviator sunglasses, folded navigation chart, and a small airline wings pin arranged nearby, clean bright light",
    },
    # ── Demographics ──
    "seniors": {
        "iconic": "peaceful garden bench, soft morning light, reading glasses on open book, cup of tea, lavender flowers, gentle leisure scene",
        "scenic": "person with silver hair sitting on a peaceful garden porch swing with an open puzzle book, teacup on the side table, songbird on the railing, lavender garden behind them, warm morning light",
        "whimsical": "cute animated elderly character with reading glasses, giant puzzle book on lap, cat curled beside, cozy porch swing",
        "puzzle_art": "overhead flat-lay on a cozy side table, open puzzle book showing a large clear grid page, pencil beside it, reading glasses, teacup on a saucer, and a small sprig of lavender arranged nearby, warm morning light",
    },
    "large_print_adults": {
        "iconic": "comfortable reading chair, large clear book pages, magnifying glass, warm table lamp, cozy living room, soft natural light",
        "scenic": "person in a cozy cardigan sitting in a comfortable reading chair with a large open puzzle book, warm table lamp beside them, reading glasses on, cozy living room setting",
        "whimsical": "cute animated character with giant magnifying glass over a big book, oversized cozy chair, warm light, cup of tea",
        "puzzle_art": "overhead flat-lay on a side table, large-format open puzzle book showing a bold clear grid page, thick pencil beside it, magnifying glass, reading glasses, and a bookmark arranged nearby, warm lamp light",
    },
    "kids_6_to_8": {
        "iconic": "colorful crayons, building blocks, bright rainbow, playful stars, toy rocket, cheerful playground scene, happy cartoon style",
        "scenic": "child sitting cross-legged on a colorful rug with an open puzzle book, crayons and a small toy rocket scattered around them, bright window light, cheerful bedroom setting",
        "whimsical": "adorable animated character riding a giant crayon rocket through a rainbow, stars and building blocks floating, pure joy",
        "puzzle_art": "overhead flat-lay on a colorful play mat, open puzzle book showing a grid page, chunky pencil beside it, bright crayons, a small building block, and a gold star sticker sheet arranged nearby, bright cheerful light",
    },
    "kids_8_to_10": {
        "iconic": "adventure map with compass, colorful backpack, magnifying glass, treasure chest, puzzle pieces, bright exploratory scene",
        "scenic": "child in an explorer hat sitting at a wooden desk with an open puzzle book, compass and magnifying glass beside them, hand-drawn treasure map pinned on the wall, warm adventurous light",
        "whimsical": "cute animated explorer character with oversized compass, treasure map hat, puzzle piece path leading to a glowing chest",
        "puzzle_art": "overhead flat-lay on a wooden desk, open puzzle book showing a grid page, pencil beside it, compass, small magnifying glass, and a hand-drawn treasure map arranged nearby, warm adventurous light",
    },
    "kids_10_to_12": {
        "iconic": "science beakers, robotics kit, skateboard, comic books, bright neon accents, cool tech gadgets, dynamic youthful energy",
        "scenic": "child in a hoodie sitting at a desk with an open puzzle book, small robot toy and science beakers on the desk beside them, neon desk light, cool bedroom setting",
        "whimsical": "cute animated character riding a skateboard alongside a friendly robot they built, neon lights, science beakers bubbling",
        "puzzle_art": "overhead flat-lay on a bedroom desk, open puzzle book showing a grid page, pencil beside it, small robot toy, a science beaker, and colorful sticky notes arranged nearby, cool neon accent light",
    },
    "teens": {
        "iconic": "headphones, skateboard, neon lights, geometric patterns, urban graffiti art, cool vibrant colors, modern street style",
        "scenic": "teenager in casual streetwear sitting on a bed with an open puzzle book, headphones around their neck, skateboard against the wall, urban bedroom with neon light accents",
        "whimsical": "cool animated character with oversized headphones, surfing on a skateboard through neon geometric patterns, street art",
        "puzzle_art": "overhead flat-lay on a concrete floor, open puzzle book showing a grid page, pencil beside it, headphones, a small skateboard wheel, and a geometric sticker sheet arranged nearby, cool neon urban light",
    },
    "retirees": {
        "iconic": "rocking chair on a porch, sunrise over calm lake, crossword on lap, warm coffee mug, peaceful countryside, golden morning",
        "scenic": "person in comfortable casual clothes sitting in a porch rocking chair with an open puzzle book, coffee mug on the armrest, calm lake and sunrise visible in background, peaceful golden morning",
        "whimsical": "cute animated character in a cozy rocking chair, giant puzzle book, wise owl companion, peaceful lakeside porch",
        "puzzle_art": "overhead flat-lay on a porch side table, open puzzle book showing a grid page, pencil beside it, warm coffee mug, folded newspaper, and a pair of reading glasses arranged nearby, golden sunrise light",
    },
    "new_moms": {
        "iconic": "soft baby blanket, tiny booties, pastel nursery, gentle mobile above crib, warm soft pink and blue tones, loving cozy atmosphere",
        "scenic": "person in comfortable pajamas sitting in a glider rocker with an open puzzle book, baby monitor on the side table, soft pastel nursery setting behind them, gentle warm night light",
        "whimsical": "cute animated mom character with baby in a cozy blanket, floating stars and moons, pastel dreamscape nursery, gentle glow",
        "puzzle_art": "overhead flat-lay on a soft nursing side table, open puzzle book showing a grid page, pencil beside it, tiny baby booties, a gentle pastel flower, and a baby monitor arranged nearby, soft warm night light",
    },
    # ── Interests ──
    "dog_lovers": {
        "iconic": "playful golden retriever in sunny park, dog paw prints, tennis ball, red collar and leash, dog bone treats, warm happy scene",
        "scenic": "person in casual clothes sitting on a sunny porch with an open puzzle book on their lap, golden retriever curled up beside them, garden in background, warm afternoon light",
        "whimsical": "adorable animated character being pulled by a giant happy dog on a leash, tennis balls everywhere, paw print path, sunshine",
        "puzzle_art": "overhead flat-lay on a wooden porch floor, open puzzle book showing a grid page, pencil beside it, dog paw resting on the corner of the book, tennis ball and dog collar arranged nearby, warm golden afternoon light",
    },
    "cat_lovers": {
        "iconic": "cute tabby cat curled on cushion, ball of yarn, warm fireplace glow, cat toys, whiskers close-up, cozy domestic scene",
        "scenic": "person in a cozy sweater sitting in a window seat with an open puzzle book, tabby cat draped over their shoulder, steaming mug beside them, warm afternoon light through curtains",
        "whimsical": "cute animated character crowned by a fluffy cat on their head, kittens playing around feet, yarn tangles, cozy living room",
        "puzzle_art": "overhead flat-lay on a knitted blanket, open puzzle book showing a grid page, pencil beside it, cat toy mouse, small yarn ball, and a sleeping cat paw resting on the corner, warm fireplace side light",
    },
    "horse_lovers": {
        "iconic": "majestic horse in open meadow, brown leather saddle, horseshoe, barn with hay bales, golden sunset riding trail",
        "scenic": "person in riding boots seen from three-quarter behind, sitting on a fence post with an open puzzle book, horse grazing in the meadow behind them, golden sunset atmosphere",
        "whimsical": "cute animated character on a friendly cartoon horse, flowing mane, meadow with wildflowers, golden sunset, horseshoe path",
        "puzzle_art": "overhead flat-lay on a stable ledge, open puzzle book showing a grid page, pencil beside it, riding gloves, a horseshoe, and a small carrot arranged nearby, warm barn lantern light",
    },
    "coffee_lovers": {
        "iconic": "steaming latte art in ceramic mug, roasted coffee beans, espresso machine, cafe window, warm brown and cream tones, cozy morning",
        "scenic": "person in casual clothes sitting at a café window table with an open puzzle book, steaming latte beside them, espresso machine visible in background, warm morning café light",
        "whimsical": "cute animated character sitting on a giant coffee mug, steam rising in swirls, coffee beans raining, warm cafe dreamscape",
        "puzzle_art": "overhead flat-lay on a cafe table, open puzzle book showing a grid page, pencil beside it, steaming ceramic coffee mug, scattered whole coffee beans, and a small spoon arranged nearby, warm morning café light",
    },
    "wine_lovers": {
        "iconic": "elegant wine glass with red wine, vineyard rows at sunset, wine barrel, grape clusters, corkscrew, sophisticated warm tones",
        "scenic": "person in a light linen outfit sitting on a vineyard terrace with an open puzzle book, wine glass and small cheese board beside them, vineyard rows at sunset behind them",
        "whimsical": "cute animated character sitting atop a wine barrel in a vineyard, grape clusters, sunset glow, elegant but playful",
        "puzzle_art": "overhead flat-lay on a rustic wine barrel top, open puzzle book showing a grid page, pencil beside it, wine glass, a small grape cluster, and a cork arranged nearby, warm golden vineyard sunset light",
    },
    "travel": {
        "iconic": "vintage leather suitcase, world map with pushpins, passport and boarding pass, compass, iconic landmarks silhouettes, adventure spirit",
        "scenic": "person with a travel backpack sitting on a plaza bench with an open puzzle book, passport and boarding pass beside them, landmark silhouettes in the distance, warm travel light",
        "whimsical": "cute animated globe-trotter character with oversized suitcase covered in stickers, landmarks popping up, compass, boarding pass",
        "puzzle_art": "overhead flat-lay on a travel journal, open puzzle book showing a grid page, pencil beside it, compass, passport with stamps visible, and a vintage postage stamp arranged nearby, natural travel light",
    },
    "astronomy": {
        "iconic": "deep space nebula with swirling purple and blue, telescope pointed at stars, planets, moon craters, cosmic wonder, starfield",
        "scenic": "person in a cozy jacket sitting on a hillside at night with an open puzzle book, telescope set up beside them, vast starry sky and nebula above, cool moonlit atmosphere",
        "whimsical": "cute animated character riding a rocket through colourful nebula, friendly planets waving, telescope hat, star trail",
        "puzzle_art": "overhead flat-lay on a dark star chart map spread open, open puzzle book showing a grid page, pencil beside it, small telescope eyepiece, a star constellation guide, and a star ornament arranged nearby, soft night blue light",
    },
    "ocean_lovers": {
        "iconic": "tropical ocean waves meeting sandy beach, colorful coral reef, seashells, starfish, lighthouse in distance, turquoise and teal",
        "scenic": "person in casual coastal wear sitting on a sandy beach with an open puzzle book, seashells beside them, turquoise waves and a lighthouse in the distance, warm coastal light",
        "whimsical": "cute animated character in a tiny submarine, colourful fish and coral outside, starfish waving, underwater treasure chest",
        "puzzle_art": "overhead flat-lay on a weathered dock, open puzzle book showing a grid page, pencil beside it, a large seashell, a small starfish, and a piece of frosted sea glass arranged nearby, warm coastal turquoise light",
    },
    "mountain_lovers": {
        "iconic": "dramatic mountain peaks with snow caps, alpine wildflowers, hiking trail, crystal clear mountain lake reflection, fresh air",
        "scenic": "person in hiking gear sitting on a mountain summit rock with an open puzzle book, panoramic snow-capped peaks surrounding them, crisp dawn light",
        "whimsical": "cute animated character planting a flag on a snowy mountain peak, mountain goat companion, clouds below, sunrise",
        "puzzle_art": "overhead flat-lay on a granite rock surface, open puzzle book showing a grid page, pencil beside it, compass, folded trail map, and a small alpine wildflower arranged nearby, crisp bright mountain light",
    },
    "beach_lovers": {
        "iconic": "sandy beach with palm trees, surfboard, flip flops, seashells, bright sunshine, turquoise water, tropical paradise vibes",
        "scenic": "person in beach clothes sitting under a palm tree shade with an open puzzle book, coconut drink and sunglasses beside them, turquoise ocean and sandy beach stretching out behind them",
        "whimsical": "cute animated character building a giant sandcastle, surfboard stuck in sand, crab friend, palm tree shade, turquoise ocean",
        "puzzle_art": "overhead flat-lay on a beach towel spread on sand, open puzzle book showing a grid page, pencil beside it, a seashell, sunglasses, and a small tropical flower arranged nearby, bright tropical sunlight",
    },
    "music_lovers": {
        "iconic": "electric guitar and piano keys collage, musical notes flowing, vinyl record, headphones, concert stage lights, vibrant rhythm",
        "scenic": "person with headphones around their neck sitting in a cozy music room with an open puzzle book, vinyl record collection on the shelf behind them, warm vintage lamp light",
        "whimsical": "cute animated character conducting an orchestra of floating instruments, musical notes dancing, colourful stage lights",
        "puzzle_art": "overhead flat-lay on a vinyl record sleeve used as a backdrop, open puzzle book showing a grid page, pencil beside it, guitar pick, partial vinyl record label visible, and a music note keychain arranged nearby, warm vintage amber light",
    },
    "yoga": {
        "iconic": "zen garden with smooth stacked stones, bamboo, lotus flower on still water, yoga mat, soft lavender and green, peaceful minimal",
        "scenic": "person in yoga attire sitting cross-legged on a yoga mat with an open puzzle book, bamboo and lotus flowers nearby, soft morning light through gauze curtains, peaceful atmosphere",
        "whimsical": "cute animated character meditating on a floating lotus flower, zen stones orbiting, bamboo forest, peaceful golden light",
        "puzzle_art": "overhead flat-lay on a yoga mat, open puzzle book showing a grid page, pencil beside it, a smooth zen stone, bamboo sprig, and a small lotus candle arranged nearby, soft diffused morning light",
    },
    "meditation": {
        "iconic": "serene candle light, incense smoke spiraling, zen stones balanced, lotus position silhouette, calm water reflection, peaceful twilight",
        "scenic": "person in comfortable meditation clothes sitting on a cushion with an open puzzle book, candles and incense smoke spiraling beside them, twilight room with soft glow, peaceful atmosphere",
        "whimsical": "cute animated character floating in meditation, glowing aura, zen stones balancing around them, cosmic peaceful backdrop",
        "puzzle_art": "overhead flat-lay on a meditation cushion fabric, open puzzle book showing a grid page, pencil beside it, small lit candle, two balanced zen stones, and a slim incense holder arranged nearby, soft golden twilight glow",
    },
    "sports_fans": {
        "iconic": "stadium under bright lights, various sports balls, trophy, sneakers, scoreboard, dynamic energy, bold competitive colors",
        "scenic": "person in a sports jersey sitting in stadium seats with an open puzzle book, popcorn cup and team pennant flag beside them, lit stadium field in the background, energetic evening atmosphere",
        "whimsical": "cute animated character juggling sports balls, oversized golden trophy, stadium lights, confetti, dynamic action pose",
        "puzzle_art": "overhead flat-lay on a stadium seat, open puzzle book showing a grid page, pencil beside it, small team pennant flag, a ticket stub, and a sealed popcorn bag arranged nearby, bright arena lighting",
    },
    # ── Seasonal ──
    "christmas": {
        "iconic": "festive christmas tree with ornaments, gift boxes with ribbons, snow falling, warm fireplace, red and gold, twinkling lights",
        "scenic": "person in a cozy holiday sweater sitting beside a beautifully decorated Christmas tree with an open puzzle book, warm fireplace glowing, gifts and twinkling fairy lights surrounding them",
        "whimsical": "cute animated elf character decorating a giant christmas tree, ornaments floating, snow falling, warm cozy room, twinkling",
        "puzzle_art": "overhead flat-lay on a holiday tablecloth, open puzzle book showing a grid page, pencil beside it, a small ornament ball, sprig of holly, candy cane, and gold ribbon arranged nearby, warm festive light",
    },
    "halloween": {
        "iconic": "carved jack-o-lanterns glowing, full moon, friendly bats, autumn leaves, spooky haunted house, purple and orange mist, fun not scary",
        "scenic": "person in a fun costume seen from three-quarter behind, sitting on a porch step with an open puzzle book, glowing jack-o-lanterns flanking them, autumn leaves on the ground, purple and orange moonlit night, fun not scary",
        "whimsical": "cute animated character in a pumpkin costume, friendly ghost companion, glowing jack-o-lanterns, purple moonlit scene, playful",
        "puzzle_art": "overhead flat-lay on a wooden porch step, open puzzle book showing a grid page, pencil beside it, small glowing jack-o-lantern, candy corn, and autumn leaves arranged nearby, warm orange Halloween lantern light",
    },
    "valentines_day": {
        "iconic": "red roses bouquet, heart-shaped chocolates, sealed love envelope, pink and red confetti, romantic candlelight, sweet valentine atmosphere",
        "scenic": "person in a cozy outfit sitting at a café table with an open puzzle book, red roses and a heart-shaped chocolate box beside them, warm romantic candlelight setting",
        "whimsical": "cute animated character holding a giant heart, cupid arrows, roses blooming, pink and red confetti, sweet dreamy scene",
        "puzzle_art": "overhead flat-lay on a table with rose petals scattered, open puzzle book showing a grid page, pencil beside it, single red rose, heart-shaped chocolate, and a sealed envelope with heart sticker arranged nearby, warm romantic candlelight",
    },
    "summer": {
        "iconic": "bright sunshine, popsicles, sunglasses, beach umbrella, pool float, tropical fruits, vibrant warm colors, carefree summer vibes",
        "scenic": "person in summer clothes reclining on a pool deck chair with an open puzzle book, sunglasses and a tropical drink beside them, sparkling pool and palm trees in background, bright sunshine",
        "whimsical": "cute animated character surfing on a giant popsicle, sunglasses, beach umbrella, tropical explosion, pure summer fun",
        "puzzle_art": "overhead flat-lay on a beach towel, open puzzle book showing a grid page, pencil beside it, sunglasses, a popsicle stick, and a tropical hibiscus flower arranged nearby, bright summer sunlight",
    },
    "spring": {
        "iconic": "cherry blossoms in bloom, butterfly garden, fresh rain drops on petals, watering can, pastel colors, renewal and growth",
        "scenic": "person in a light spring jacket sitting on a garden bench with an open puzzle book, cherry blossoms falling gently around them, butterfly nearby, fresh pastel spring garden, gentle morning light",
        "whimsical": "cute animated character riding a giant butterfly through cherry blossoms, watering can trailing raindrops, pastel dreamscape",
        "puzzle_art": "overhead flat-lay on soft garden grass, open puzzle book showing a grid page, pencil beside it, cherry blossom branch, a small butterfly ornament, and rain-wet flower petals arranged nearby, soft spring morning light",
    },
    "thanksgiving": {
        "iconic": "harvest cornucopia, pumpkins, autumn leaves, warm pie on table, golden wheat field, family dinner setting, warm amber tones",
        "scenic": "person in casual autumn clothes sitting at a harvest table with an open puzzle book, small pumpkins and autumn leaves around them, warm golden amber light, countryside window view behind",
        "whimsical": "cute animated character carrying an oversized pumpkin pie, cornucopia overflowing, autumn leaves swirling, warm amber glow",
        "puzzle_art": "overhead flat-lay on a rustic wooden table, open puzzle book showing a grid page, pencil beside it, a small pumpkin, two autumn maple leaves, and a wheat sprig arranged nearby, warm amber harvest light",
    },
    "easter": {
        "iconic": "colorful painted easter eggs in basket, spring tulips, bunny ears, pastel ribbons, green grass, cherry blossoms, joyful spring",
        "scenic": "person in spring casual clothes sitting in a sunny garden with an open puzzle book, colorful Easter eggs and spring tulips beside them, cherry blossoms in background, joyful morning light",
        "whimsical": "cute animated character with bunny ears in a field of giant colourful eggs, spring flowers, pastel rainbow, joyful scene",
        "puzzle_art": "overhead flat-lay on fresh green garden grass, open puzzle book showing a grid page, pencil beside it, a pastel painted Easter egg, spring tulip, and a small bunny figurine arranged nearby, soft joyful morning light",
    },
    # ── Travel ──
    "rv_travelers": {
        "iconic": "classic RV motorhome parked at scenic overlook, campsite with awning, mountain backdrop, road map, adventure freedom",
        "scenic": "person in casual travel clothes sitting in a camp chair outside an RV with an open puzzle book, mountains and pine trees behind them, warm afternoon light, adventure atmosphere",
        "whimsical": "cute animated character driving a colourful RV through mountains, awning and chairs on roof, road map flying, freedom vibes",
        "puzzle_art": "overhead flat-lay on a folding camp table outdoors, open puzzle book showing a grid page, pencil beside it, folded road map, small RV keychain, and a pine cone arranged nearby, warm outdoor afternoon light",
    },
    "road_trip": {
        "iconic": "open highway stretching to horizon, classic car dashboard, roadside diner sign, sunglasses, road map, Americana vibes, sunset drive",
        "scenic": "person in sunglasses and casual clothes seen from three-quarter behind, leaning against a convertible hood with an open puzzle book, open highway stretching to the horizon, roadside diner sign, warm sunset light",
        "whimsical": "cute animated character riding in a colourful vintage car, giant road map, roadside attractions, sunset drive, Americana",
        "puzzle_art": "overhead flat-lay on a roadside diner table, open puzzle book showing a grid page, pencil beside it, folded highway road map, car keys, and retro sunglasses arranged nearby, warm diner sunset light",
    },
    "cruise_lovers": {
        "iconic": "cruise ship deck overlooking ocean, tropical island in distance, life preserver ring, cocktail, sunset over calm sea, luxury voyage",
        "scenic": "person in a light linen shirt sitting on a cruise ship deck chair with an open puzzle book, tropical ocean horizon and island visible, warm golden sea light",
        "whimsical": "cute animated captain character on a colourful cruise ship, tropical island ahead, dolphins jumping, golden sunset voyage",
        "puzzle_art": "overhead flat-lay on a deck chair side table, open puzzle book showing a grid page, pencil beside it, a small life preserver ring, a seashell, and a tropical cocktail umbrella arranged nearby, warm sea sunset light",
    },
    "backpackers": {
        "iconic": "hiking backpack on mountain pass, worn trail boots, travel journal, mountain vista, compass, rugged adventure spirit, dawn light",
        "scenic": "person in hiking clothes sitting on a mountain trail rock with an open puzzle book, large backpack leaned against a tree behind them, crisp dawn mountain light in background",
        "whimsical": "cute animated adventurer with oversized backpack, compass spinning, mountain trail, dawn breaking, trail map in hand",
        "puzzle_art": "overhead flat-lay on a hiker's journal spread open, open puzzle book showing a grid page, pencil beside it, compass, worn trail map segment, and a small mountain wildflower arranged nearby, crisp dawn mountain light",
    },
    "camping_road_trip": {
        "iconic": "campervan at forest campsite, campfire ring, folding chairs, mountain road, kayak on roof rack, outdoor adventure at twilight",
        "scenic": "person in flannel and jeans sitting in a folding chair beside a campervan with an open puzzle book, campfire ring glowing nearby, forest at twilight, warm peaceful outdoor atmosphere",
        "whimsical": "cute animated character roasting marshmallows on van roof, kayak and chairs, forest campsite, stars appearing, cozy twilight",
        "puzzle_art": "overhead flat-lay on a camp blanket outdoors, open puzzle book showing a grid page, pencil beside it, tin coffee mug, a small lantern, pine cone, and a folded trail map arranged nearby, warm campfire twilight light",
    },
}

_PUZZLE_TYPE_PROMPTS: Dict[str, str] = {
    "word_search": "word search grid paper with rows and columns of small squares, pencil circling a highlighted row, neat illustrated grid pattern",
    "sudoku": "sudoku grid paper, nine-by-nine grid with some filled and empty white cells, eraser nearby, clean illustrated grid puzzle",
    "maze": "maze puzzle page with winding paths and dead ends, pencil tracing a route through the labyrinth, entrance and exit, intricate paths",
    "crossword": "crossword puzzle page with black and white blocked grid pattern, pencil resting on squares, neat structured grid",
    "combo": "open puzzle book spread with multiple puzzle types visible, grid pattern on one page, maze on another, pencil beside it",
    "window_sudoku": "window sudoku grid paper with highlighted shaded window regions, colored cells, grid puzzle with grouped subsections",
    "star_sudoku": "star-shaped puzzle grid paper with geometric hexagonal cells, pencil resting on it, star pattern grid puzzle",
    "samurai_sudoku": "samurai sudoku page with five overlapping nine-by-nine grids, pencil, large complex interlocking grid puzzle spread",
}

# Short visual labels per puzzle type — substituted into niche scene prompts
# to replace generic "grid page" references with specific puzzle visuals so the
# AI model clearly sees both the niche AND the chosen puzzle type.
_PUZZLE_VISUALS: Dict[str, str] = {
    "word_search": "word search grid",
    "sudoku": "sudoku grid",
    "maze": "maze puzzle",
    "crossword": "crossword grid",
    "combo": "multi-puzzle activity book",
    "window_sudoku": "window sudoku grid",
    "star_sudoku": "star sudoku grid",
    "samurai_sudoku": "samurai sudoku overlapping grid",
}

# Available image styles — exposed to the dashboard as user choices
IMAGE_STYLES = ["iconic", "scenic", "scenic_group", "whimsical", "puzzle_art", "puzzle_scene", "flat_vector"]
IMAGE_STYLE_LABELS = {
    "iconic": "Iconic Objects",
    "scenic": "Scenic (with figures)",
    "scenic_group": "Scenic Group (multiple figures)",
    "whimsical": "Whimsical Character",
    "puzzle_art": "Puzzle Art (Grid-Integrated)",
    "puzzle_scene": "Puzzle Scene (character + puzzle elements)",
    "flat_vector": "Flat Vector (bold shapes, poster style)",
}

# Available cover layouts — exposed to the dashboard as user choices
COVER_LAYOUTS = ["framed", "full_bleed"]
COVER_LAYOUT_LABELS = {
    "framed": "Framed (gold border)",
    "full_bleed": "Full Bleed (edge-to-edge)",
}

# Enforced art style for ALL SDXL prompts — ensures visual consistency
_ART_STYLE = (
    "flat digital illustration, clean vector lines, bold vibrant colors, "
    "smooth gradients, modern graphic design, editorial illustration, "
    "centered composition, balanced layout, professional book cover art"
)

# Scenic people need a richer, more dimensional rendering — flat vector makes
# humans look like cheap clipart and produces unreliable skin tones.
_ART_STYLE_SCENIC = (
    "modern flat digital illustration with soft shading, "
    "Pixar-inspired stylized character design, bold vivid colors, "
    "clean cartoon rendering, cute approachable book cover character, "
    "bright warm lighting, centered composition, professional book cover art"
)

# Puzzle-art flat-lays benefit from a more tactile, dimensional look —
# styled product illustration rather than a flat vector diagram.
_ART_STYLE_PUZZLE_ART = (
    "colorful illustrated flat-lay, hand-drawn editorial illustration, "
    "warm rich pastel textures, bold outlines, soft illustrated shadows, "
    "bold saturated playful colors, cute stationery illustration style, "
    "professional book cover art"
)

# Puzzle-scene style: character interacting with oversized puzzle elements.
# Shorter art block to stay within CLIP's 77-token window.
_ART_STYLE_PUZZLE_SCENE = (
    "modern flat digital illustration with soft shading, "
    "stylized character design, clean cartoon rendering, "
    "soft warm lighting, centered composition, professional book cover art"
)

# Flat-vector style: bold poster-graphic rendering of niche objects.
# Uses the same niche-specific objects as "iconic" but enforces a hard
# flat-vector / graphic-poster visual language — no gradients, no realism,
# bold solid fills, clean silhouette-style shapes.
_ART_STYLE_FLAT_VECTOR = (
    "flat vector illustration, bold solid color fills, clean sharp outlines, "
    "minimal detail, high contrast, geometric shapes, modern graphic poster style, "
    "bold limited color palette, scalable vector design aesthetic, "
    "professional book cover art"
)

# ── Puzzle-scene character descriptions per niche ──────────────────────
_PUZZLE_SCENE_CHARACTERS: Dict[str, str] = {
    # Professions
    "nurses": "nurse in colorful scrubs",
    "teachers": "teacher with glasses",
    "firefighters": "firefighter in red gear",
    "truck_drivers": "truck driver with cap",
    "doctors": "doctor in white coat",
    "veterinarians": "vet with stethoscope",
    "chefs": "chef in white hat and apron",
    "librarians": "librarian with glasses",
    "mechanics": "mechanic in overalls",
    "pilots": "pilot in uniform",
    # Hobbies
    "gardening": "gardener in sun hat",
    "fishing": "angler in fishing vest",
    "camping": "camper with backpack",
    "hiking": "hiker with boots",
    "birdwatching": "birdwatcher with binoculars",
    "cooking": "home cook in apron",
    "baking": "baker in flour-dusted apron",
    "knitting": "knitter with yarn",
    "crocheting": "crafter with crochet hook",
    "photography": "photographer with camera",
    "painting": "artist with paintbrush",
    "woodworking": "woodworker with goggles",
    "quilting": "quilter with fabric",
    "scrapbooking": "crafter with scissors",
    # Demographics
    "seniors": "cheerful elderly person",
    "large_print_adults": "friendly adult with reading glasses",
    "kids_6_to_8": "excited young child",
    "kids_8_to_10": "curious school-age child",
    "kids_10_to_12": "enthusiastic tween",
    "teens": "cool teenager",
    "retirees": "happy retired person",
    "new_moms": "mom with baby",
    # Interests
    "dog_lovers": "person with golden retriever",
    "cat_lovers": "person cuddling a cat",
    "horse_lovers": "equestrian in riding helmet",
    "coffee_lovers": "person holding coffee mug",
    "wine_lovers": "person with wine glass",
    "travel": "traveler with suitcase",
    "astronomy": "stargazer with telescope",
    "ocean_lovers": "person in beach outfit",
    "mountain_lovers": "mountaineer with poles",
    "beach_lovers": "beachgoer in summer wear",
    "music_lovers": "musician with headphones",
    "yoga": "yogi in yoga outfit",
    "meditation": "person in peaceful pose",
    "sports_fans": "sports fan with foam finger",
    # Seasonal
    "christmas": "person in holiday sweater",
    "halloween": "person in fun costume",
    "valentines_day": "person with hearts",
    "summer": "person in sunglasses",
    "spring": "person surrounded by flowers",
    "thanksgiving": "person with autumn decor",
    "easter": "person with easter basket",
    # Travel
    "rv_travelers": "RV traveler with map",
    "road_trip": "road tripper with sunglasses",
    "cruise_lovers": "cruise passenger",
    "backpackers": "backpacker with pack",
    "camping_road_trip": "camper-traveler",
}

# ── Puzzle-scene action descriptions per puzzle type ───────────────────
_PUZZLE_SCENE_ACTIONS: Dict[str, str] = {
    "word_search": "holding a magnifying glass and exploring a giant illustrated grid on a wall",
    "sudoku": "playfully arranging oversized colored blocks in a giant illustrated grid",
    "maze": "standing at the entrance of a large illustrated maze looking ahead",
    "crossword": "standing beside a giant illustrated crossword grid with colored squares",
    "combo": "surrounded by floating puzzle pieces including maze paths and colored shapes",
    "window_sudoku": "arranging colored blocks in window-shaped grid frames",
    "star_sudoku": "placing colored shapes in a star-shaped grid pattern",
    "samurai_sudoku": "navigating between overlapping illustrated grids",
}

# Extra style modifiers injected per image_style
_STYLE_MODIFIERS = {
    "iconic": "",
    "scenic": "warm cozy lifestyle illustration, single stylized cartoon character with pale white skin and light complexion, light skin tone, fair-skinned illustrated person, the character is reading an open puzzle book, cute simplified face with rosy cheeks, soft warm lighting, ",
    "scenic_group": "warm cozy lifestyle illustration, two to three stylized cartoon characters with pale white skin and light complexion, light skin tone, fair-skinned illustrated people, the characters are reading open puzzle books together, cute simplified faces with rosy cheeks, soft warm lighting, group scene, ",
    "whimsical": "cute kawaii character, chibi style, adorable cartoon mascot, ",
    "puzzle_art": "illustrated overhead birds-eye flat-lay view, hand-drawn top-down desk scene, colorful illustrated objects arranged on a wooden desk surface, warm soft illustrated lighting from above, no people, no characters, no photographs, ",
    "puzzle_scene": "",  # puzzle_scene uses a custom prompt path in _build_sdxl_prompt
    "flat_vector": "flat vector graphic poster, bold solid color fills, no gradients, no shading, clean sharp silhouettes, minimal background, high contrast color blocks, ",
}


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    hex_color = hex_color.lstrip("#")
    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)
    return (r, g, b)


# Module-level SDXL pipeline cache — avoids reloading 7 GB model per request
_sdxl_pipe_cache = None
_sdxl_img2img_cache = None
_sdxl_pipe_lock = __import__("threading").Lock()

import logging as _logging
_cover_logger = _logging.getLogger("dashboard.covers")


class CoverGenerator:
    """Generates print-ready KDP book covers as PNG and PDF.

    When ``background_source`` is ``"sdxl"``, a Stable Diffusion XL pipeline
    generates a unique niche-themed background image on Apple MPS. Falls back
    to gradient mode if SDXL is unavailable or fails.
    """

    def __init__(
        self,
        photos_dir: Optional[str] = None,
        dpi: int = 300,
        cancel_event=None,
    ) -> None:
        self.photos_dir = Path(photos_dir) if photos_dir else None
        self.dpi = dpi
        self._typography = Typography()
        self._sdxl_pipe = None  # lazy-loaded (uses module-level cache)
        self._cancel_event = cancel_event

        try:
            self._settings = load_settings()
        except Exception:
            self._settings = {}

        covers_cfg = self._settings.get("covers", {})
        self._background_source = covers_cfg.get("background_source", "gradient")
        self._sdxl_model = covers_cfg.get("sdxl_model", "stabilityai/stable-diffusion-xl-base-1.0")
        self._sdxl_steps = covers_cfg.get("sdxl_steps", 30)
        self._sdxl_guidance = covers_cfg.get("sdxl_guidance_scale", 7.5)
        self._tint_opacity = max(0.0, min(1.0, float(covers_cfg.get("tint_opacity", 0.0))))

        try:
            self._palettes = load_palettes().get("palettes", {})
        except Exception:
            self._palettes = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(
        self,
        title: str,
        subtitle: str,
        author: str,
        niche: str,
        puzzle_type: str,
        page_count: int = 100,
        output_dir: Optional[str] = None,
        palette_name: Optional[str] = None,
        shared_background: Optional[Image.Image] = None,
        tier_color: Optional[str] = None,
        badge_label: Optional[str] = None,
        age_target: Optional[str] = None,
        description: Optional[str] = None,
        cover_layout: str = "framed",
        image_style: str = "iconic",
        variant_key: str = "standard",
        title_size_scale: float = 1.0,
        subtitle_size_scale: float = 1.0,
        brightness: float = 1.0,
        contrast: float = 1.0,
        saturation: float = 1.0,
        hue_shift: float = 0.0,
        temperature: float = 0.0,
        color_channels: Optional[Dict[str, float]] = None,
        layout_overrides: Optional[Dict] = None,
        trim_size: Optional[Tuple[float, float]] = None,
    ) -> Dict[str, Any]:
        """Generate a branded-frame cover PNG and PDF.

        The cover follows the SharpMind Press branded frame layout:
        - Tier colour header (18%) with title + subtitle
        - Framed SDXL niche image (55%)
        - Tier colour footer (15%) with badge (left) + logo (right)

        Args:
            shared_background: Pre-generated SDXL 1024×1024 image (raw, unframed).
            tier_color: Override hex colour for header/footer bands.
            badge_label: Override badge text (e.g. "EASY SUDOKU").
            description: Book description for the back cover blurb.

        Returns:
            Dict with keys: cover_png, cover_pdf, dimensions, background, sdxl_raw, tier_color.
        """
        if output_dir is None:
            output_dir = str(get_project_root() / "output" / "covers")
        ensure_dir(output_dir)

        width_px, height_px, spine_px = self._calculate_dimensions(page_count, trim_size=trim_size)
        total_width = width_px * 2 + spine_px  # back + spine + front

        # Resolve tier colour from identity system
        if tier_color is None:
            tier_color = identity.derive_tier_color(puzzle_type)
        if badge_label is None:
            badge_label = identity.derive_badge_label(puzzle_type)

        # Get or generate the SDXL raw art (1024×1024, shared across cluster)
        sdxl_raw = None
        if shared_background is not None:
            sdxl_raw = shared_background
            _cover_logger.info(f"[Cover] Using shared SDXL background for '{niche}'")
        else:
            sdxl_raw = self._generate_sdxl_raw(niche, puzzle_type, age_target=age_target,
                                                image_style=image_style)
            if sdxl_raw is not None:
                _cover_logger.info(f"[Cover] SDXL art generated for '{niche}' ({sdxl_raw.size})")
            else:
                _cover_logger.warning(f"[Cover] SDXL unavailable for '{niche}' — falling back to gradient")

        # Apply optional image color grade adjustments before compositing
        if sdxl_raw is not None:
            sdxl_raw = CoverGenerator.grade_image(
                sdxl_raw, brightness, contrast, saturation,
                hue_shift, temperature, color_channels
            )

        # Adaptive tint: boost tier-colour overlay when SDXL art hue conflicts
        # with the tier colour (e.g. warm orange art vs. cobalt blue tier).
        # Temporarily override self._tint_opacity for this render pass.
        _original_tint = self._tint_opacity
        if sdxl_raw is not None:
            self._tint_opacity = CoverGenerator._compute_adaptive_tint(
                sdxl_raw, tier_color, self._tint_opacity
            )

        # Build the cover using the selected layout
        _palette = palette_name or "calm"
        if cover_layout == "full_bleed":
            img = self._build_full_bleed_frame(
                total_width, height_px, spine_px, width_px,
                sdxl_raw, tier_color, badge_label,
                title, subtitle, author,
                description=description,
                page_count=page_count,
                puzzle_type=puzzle_type,
                variant_key=variant_key,
                palette_name=_palette,
                niche=niche,
                title_size_scale=title_size_scale,
                subtitle_size_scale=subtitle_size_scale,
                layout_overrides=layout_overrides,
                trim_size=trim_size,
            )
        else:
            img = self._build_branded_frame(
                total_width, height_px, spine_px, width_px,
                sdxl_raw, tier_color, badge_label,
                title, subtitle, author,
                description=description,
                page_count=page_count,
                puzzle_type=puzzle_type,
                variant_key=variant_key,
                palette_name=_palette,
                niche=niche,
                title_size_scale=title_size_scale,
                subtitle_size_scale=subtitle_size_scale,
                layout_overrides=layout_overrides,
                trim_size=trim_size,
            )

        # Save files
        safe_title = re.sub(r"[^\w]", "_", title.lower())[:40]
        png_path = str(Path(output_dir) / f"{safe_title}_cover.png")
        pdf_path = str(Path(output_dir) / f"{safe_title}_cover.pdf")

        img.save(png_path, "PNG", dpi=(self.dpi, self.dpi))
        img.save(pdf_path, "PDF", resolution=self.dpi)

        # Save raw SDXL art for future cover regeneration
        if sdxl_raw is not None:
            raw_path = str(Path(output_dir) / "sdxl_raw.png")
            sdxl_raw.save(raw_path, "PNG")

        dimensions = {
            "total_width_px": total_width,
            "height_px": height_px,
            "spine_px": spine_px,
            "front_width_px": width_px,
            "back_width_px": width_px,
            "dpi": self.dpi,
        }

        # Restore original tint setting (adaptive override was per-render only)
        self._tint_opacity = _original_tint

        return {
            "cover_png": png_path,
            "cover_pdf": pdf_path,
            "dimensions": dimensions,
            "background": sdxl_raw,
            "sdxl_raw": sdxl_raw,
            "tier_color": tier_color,
        }

    @staticmethod
    def _compute_adaptive_tint(
        sdxl_raw: "Image.Image",
        tier_color: str,
        base_tint: float,
    ) -> float:
        """Return a tint opacity that keeps the tier colour visually dominant.

        Compares the average hue of the SDXL art to the tier colour's hue.
        When they conflict (hue distance > 30°) the tint is boosted so the
        tier colour bleeds through and unifies the composition.

        Rules:
          - Desaturated (greyscale-ish) art never conflicts → baseline 0.12
          - 0–30° hue harmony → min(base_tint, 0.12)
          - 30–60° mild conflict → boost to max(0.20, base_tint)
          - 60°+ strong conflict → boost to max(0.35, base_tint)
        """
        import colorsys
        try:
            tier_r, tier_g, tier_b = identity.hex_to_rgb(tier_color)
            tier_h, tier_s, _tier_v = colorsys.rgb_to_hsv(
                tier_r / 255.0, tier_g / 255.0, tier_b / 255.0
            )
            # Sample a tiny thumbnail for speed (64×64 = 4096 pixels)
            thumb = sdxl_raw.convert("RGB").resize((64, 64), Image.Resampling.NEAREST)
            pixels = list(thumb.getdata())
            n = len(pixels)
            avg_r = sum(p[0] for p in pixels) / n
            avg_g = sum(p[1] for p in pixels) / n
            avg_b = sum(p[2] for p in pixels) / n
            img_h, img_s, _img_v = colorsys.rgb_to_hsv(
                avg_r / 255.0, avg_g / 255.0, avg_b / 255.0
            )
            # Low-saturation images (grey/neutral) don't conflict
            if img_s < 0.20:
                return max(0.12, base_tint)
            # Circular hue distance (0.0–0.5 on the unit circle)
            hue_diff = min(abs(img_h - tier_h), 1.0 - abs(img_h - tier_h))
            # Map distance to tint boost
            if hue_diff > 1 / 6:       # >60° strong conflict
                return max(0.35, base_tint)
            elif hue_diff > 1 / 12:    # >30° moderate conflict
                return max(0.20, base_tint)
            else:                       # <30° harmony
                return max(0.12, base_tint)
        except Exception:
            return base_tint

    @staticmethod
    def grade_image(
        img: Image.Image,
        brightness: float = 1.0,
        contrast: float = 1.0,
        saturation: float = 1.0,
        hue_shift: float = 0.0,
        temperature: float = 0.0,
        color_channels: Optional[Dict[str, float]] = None,
    ) -> Image.Image:
        """Apply colour grade adjustments to a PIL image (returns a new image).

        Supports brightness/contrast/saturation via PIL ImageEnhance, global
        hue shift and warm/cool temperature via numpy HSV round-trip, and
        per-channel Lightroom-style HSL hue adjustments.
        """
        _needs = (
            any(abs(v - 1.0) > 0.01 for v in [brightness, contrast, saturation])
            or abs(hue_shift) > 0.5
            or abs(temperature) > 0.5
            or bool(color_channels)
        )
        if not _needs:
            return img
        from PIL import ImageEnhance as _IE
        _img = img.copy().convert("RGB")
        if abs(brightness - 1.0) > 0.01:
            _img = _IE.Brightness(_img).enhance(brightness)
        if abs(contrast - 1.0) > 0.01:
            _img = _IE.Contrast(_img).enhance(contrast)
        if abs(saturation - 1.0) > 0.01:
            _img = _IE.Color(_img).enhance(saturation)
        if abs(hue_shift) > 0.5:
            import numpy as _np
            _arr = _np.array(_img, dtype=_np.float32) / 255.0
            _r, _g, _b = _arr[..., 0], _arr[..., 1], _arr[..., 2]
            _maxc = _np.maximum(_np.maximum(_r, _g), _b)
            _delta = _maxc - _np.minimum(_np.minimum(_r, _g), _b)
            _v = _maxc
            _s = _np.where(_maxc > 1e-5, _delta / _maxc, 0.0)
            _h = _np.zeros_like(_maxc)
            _m = _delta > 1e-5
            _mr = _m & (_maxc == _r)
            _mg = _m & (_maxc == _g) & ~_mr
            _mb = _m & (_maxc == _b) & ~_mr & ~_mg
            _h = _np.where(_mr, ((_g - _b) / (_delta + 1e-10)) % 6.0, _h)
            _h = _np.where(_mg, 2.0 + (_b - _r) / (_delta + 1e-10), _h)
            _h = _np.where(_mb, 4.0 + (_r - _g) / (_delta + 1e-10), _h)
            _h = (_h / 6.0 + hue_shift / 360.0) % 1.0
            _h6 = _h * 6.0
            _hi = _np.floor(_h6).astype(_np.int32) % 6
            _f  = _h6 - _np.floor(_h6)
            _p, _q, _t = _v * (1 - _s), _v * (1 - _f * _s), _v * (1 - (1 - _f) * _s)
            _rows = [
                _np.stack([_v, _q, _p, _p, _t, _v], axis=-1),
                _np.stack([_t, _v, _v, _q, _p, _p], axis=-1),
                _np.stack([_p, _p, _t, _v, _v, _q], axis=-1),
            ]
            _out = _np.stack([
                _np.take_along_axis(_rows[_ch], _hi[..., None], axis=-1)[..., 0]
                for _ch in range(3)
            ], axis=-1)
            _img = Image.fromarray((_np.clip(_out, 0, 1) * 255).astype(_np.uint8))
        if abs(temperature) > 0.5:
            _shift_r = int(30 * temperature / 100.0)
            _shift_b = int(-20 * temperature / 100.0)
            _rc, _gc, _bc = _img.split()
            _lut_r = [min(255, max(0, i + _shift_r)) for i in range(256)]
            _lut_b = [min(255, max(0, i + _shift_b)) for i in range(256)]
            _img = Image.merge("RGB", [_rc.point(_lut_r), _gc, _bc.point(_lut_b)])
        if color_channels:
            import numpy as _np2
            _CH_DEFS: Dict[str, Tuple[float, float]] = {
                "reds":    (0.042, 0.125),
                "oranges": (0.111, 0.069),
                "yellows": (0.181, 0.061),
                "greens":  (0.375, 0.153),
                "aquas":   (0.542, 0.078),
                "blues":   (0.653, 0.117),
                "purples": (0.792, 0.083),
            }
            _arr2 = _np2.array(_img, dtype=_np2.float32) / 255.0
            _r2, _g2, _b2 = _arr2[..., 0], _arr2[..., 1], _arr2[..., 2]
            _maxc2 = _np2.maximum(_np2.maximum(_r2, _g2), _b2)
            _delta2 = _maxc2 - _np2.minimum(_np2.minimum(_r2, _g2), _b2)
            _v2 = _maxc2
            _s2 = _np2.where(_maxc2 > 1e-5, _delta2 / _maxc2, 0.0)
            _h2 = _np2.zeros_like(_maxc2)
            _m2 = _delta2 > 1e-5
            _mr2 = _m2 & (_maxc2 == _r2)
            _mg2 = _m2 & (_maxc2 == _g2) & ~_mr2
            _mb2 = _m2 & (_maxc2 == _b2) & ~_mr2 & ~_mg2
            _h2 = _np2.where(_mr2, ((_g2 - _b2) / (_delta2 + 1e-10)) % 6.0, _h2)
            _h2 = _np2.where(_mg2, 2.0 + (_b2 - _r2) / (_delta2 + 1e-10), _h2)
            _h2 = _np2.where(_mb2, 4.0 + (_r2 - _g2) / (_delta2 + 1e-10), _h2)
            _h2 = _h2 / 6.0
            _h_delta = _np2.zeros_like(_h2)
            for _ch_name, _ch_shift in color_channels.items():
                if abs(_ch_shift) < 0.5:
                    continue
                _center, _hw = _CH_DEFS.get(_ch_name, (0.0, 0.0))
                _diff = _np2.abs((_h2 - _center + 0.5) % 1.0 - 0.5)
                _weight = _np2.clip(1.0 - _diff / (_hw + 1e-10), 0.0, 1.0)
                _h_delta += _weight * (_ch_shift / 360.0)
            _h2 = (_h2 + _h_delta) % 1.0
            _h6b = _h2 * 6.0
            _hib = _np2.floor(_h6b).astype(_np2.int32) % 6
            _fb  = _h6b - _np2.floor(_h6b)
            _pb, _qb, _tb = _v2 * (1 - _s2), _v2 * (1 - _fb * _s2), _v2 * (1 - (1 - _fb) * _s2)
            _rows2 = [
                _np2.stack([_v2, _qb, _pb, _pb, _tb, _v2], axis=-1),
                _np2.stack([_tb, _v2, _v2, _qb, _pb, _pb], axis=-1),
                _np2.stack([_pb, _pb, _tb, _v2, _v2, _qb], axis=-1),
            ]
            _out2 = _np2.stack([
                _np2.take_along_axis(_rows2[_ch], _hib[..., None], axis=-1)[..., 0]
                for _ch in range(3)
            ], axis=-1)
            _img = Image.fromarray((_np2.clip(_out2, 0, 1) * 255).astype(_np2.uint8))
        return _img

    def generate_candidates(
        self,
        niche: str,
        puzzle_type: str,
        count: int = 3,
        progress_cb=None,
        image_style: str = "iconic",
    ) -> List[Image.Image]:
        """Generate multiple SDXL candidate images for cover selection.

        Returns a list of raw 1024×1024 SDXL images (no framing yet).
        *progress_cb(i, count)* is called after each candidate finishes.
        """
        candidates = []
        for i in range(count):
            _cover_logger.info(f"[SDXL] Generating candidate {i+1}/{count} for '{niche}' (style={image_style})...")
            raw = self._generate_sdxl_raw(niche, puzzle_type, image_style=image_style)
            if raw is not None:
                candidates.append(raw)
            if progress_cb:
                progress_cb(i + 1, count)
        if not candidates:
            # Gradient fallback — generate a simple placeholder
            _cover_logger.info(f"[SDXL] All candidates failed — using gradient fallback for '{niche}'")
            palette = self._get_palette(niche)
            fb = self._create_gradient_image(1024, 1024, palette)
            candidates.append(fb)
        return candidates

    def generate_variant_previews(
        self,
        sdxl_raw: Image.Image,
        puzzle_type: str,
        variant_keys: Optional[List[str]] = None,
        preview_width: int = 400,
        cluster_mode: bool = False,
        cover_layout: str = "framed",
    ) -> List[Dict[str, Any]]:
        """Generate small cover previews for ALL variants of one SDXL image.

        When *cluster_mode* is True, generates previews across all puzzle types
        and their variant modifiers (matching a full niche cluster).

        Returns list of dicts: {variant_key, puzzle_type, tier_color, badge_label, preview_image}
        """
        # Build the list of (puzzle_type, variant_key) pairs to preview
        type_variant_pairs: List[Tuple[str, str]] = []

        # All 9 puzzle types — always shown so users can compare colours
        _all_types = [
            "word_search", "sudoku", "crossword", "maze",
            "combo",
            "window_sudoku", "star_sudoku", "samurai_sudoku",
        ]

        if cluster_mode:
            # Show ALL puzzle types in standard, then variant modifiers
            # for the primary puzzle type
            _all_variant_keys = [
                "standard", "easy", "hard", "large_print",
                "volume_2", "budget", "jumbo",
                "christmas", "retirement", "travel", "sub_niche",
            ]
            for pt in _all_types:
                type_variant_pairs.append((pt, "standard"))
            for vk in _all_variant_keys:
                if vk == "standard":
                    continue  # already shown above per-type
                type_variant_pairs.append((puzzle_type, vk))
        else:
            if variant_keys is None:
                variant_keys = [
                    "standard", "easy", "hard", "large_print",
                    "volume_2", "budget", "jumbo",
                    "christmas", "retirement", "travel",
                ]
            for vk in variant_keys:
                type_variant_pairs.append((puzzle_type, vk))
            # Also include all OTHER puzzle types so user sees colour palette
            for pt in _all_types:
                if pt != puzzle_type:
                    type_variant_pairs.append((pt, "standard"))

        previews = []
        # Render at HIGH resolution internally so fonts, borders, gold lines,
        # badges, and logos all look pixel-perfect. Then downsample to the
        # requested preview_width for display.  This avoids every px-based
        # value in _build_branded_frame looking wrong at tiny sizes.
        _RENDER_SCALE = 6  # 6× output → sharp LANCZOS downsample
        _hi_w = preview_width * _RENDER_SCALE          # e.g. 2400
        _hi_spine = int(_hi_w * 0.02)
        _hi_page_w = (_hi_w - _hi_spine) // 2
        _hi_total_w = _hi_page_w * 2 + _hi_spine
        _hi_height = int(_hi_page_w * (11.0 / 8.5))   # correct KDP portrait ratio

        # Target output page dimensions for the final thumbnail
        _out_spine = int(preview_width * 0.02)
        _out_page_w = (preview_width - _out_spine) // 2
        _out_height = int(_out_page_w * (11.0 / 8.5))

        for pt, vk in type_variant_pairs:
            tc = identity.derive_tier_color(pt, vk)
            bl = identity.derive_badge_label(pt, vk)

            build_fn = self._build_full_bleed_frame if cover_layout == "full_bleed" else self._build_branded_frame
            img = build_fn(
                _hi_total_w, _hi_height, _hi_spine, _hi_page_w,
                sdxl_raw, tc, bl,
                "Preview Title", "", "",
            )
            # Crop to front and back at high-res, then downsample
            front_hi = img.crop((_hi_page_w + _hi_spine, 0, _hi_total_w, _hi_height))
            back_hi = img.crop((0, 0, _hi_page_w, _hi_height))

            front = front_hi.resize((_out_page_w, _out_height), Image.Resampling.LANCZOS)
            back = back_hi.resize((_out_page_w, _out_height), Image.Resampling.LANCZOS)

            previews.append({
                "variant_key": vk,
                "puzzle_type": pt,
                "tier_color": tc,
                "badge_label": bl,
                "preview_image": front,
                "back_image": back,
            })

        return previews

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _calculate_dimensions(
        self, page_count: int, paper_type: str = "white",
        trim_size: Optional[Tuple[float, float]] = None,
    ) -> Tuple[int, int, int]:
        """Return (page_width_px, page_height_px, spine_px) for the given trim size.

        KDP cover formula:
            Cover Width  = bleed + back_trim_w + spine + front_trim_w + bleed
            Cover Height = bleed + trim_h + bleed

        Each page zone includes ONE bleed (outer edge only); the spine side
        has no bleed because it is a fold, not a trim.
        """
        per_page = _SPINE_WHITE if paper_type == "white" else _SPINE_CREAM
        spine_inches = max(_SPINE_MIN, page_count * per_page)
        w_in, h_in = trim_size if trim_size else (8.5, 11.0)
        page_w_in = w_in + _BLEED          # ONE bleed on outer edge only
        page_h_in = h_in + 2 * _BLEED      # bleed on top + bottom
        page_width_px = int(page_w_in * self.dpi)
        page_height_px = int(page_h_in * self.dpi)
        spine_px = int(spine_inches * self.dpi)
        return (page_width_px, page_height_px, spine_px)

    def _get_palette(self, palette_name: str) -> Dict[str, Any]:
        """Return palette dict, falling back to 'calm'."""
        return self._palettes.get(palette_name, self._palettes.get("calm", {
            "primary": "#6B7FA8",
            "secondary": "#3D4E6B",
            "accent": "#A8B4C8",
            "text_color": "#FFFFFF",
            "overlay_color": "#6B7FA8",
            "overlay_opacity": 0.6,
        }))

    # ------------------------------------------------------------------
    # Branded frame layout
    # ------------------------------------------------------------------

    @staticmethod
    def _build_back_cover_bullets(
        page_count: int, puzzle_type: str, badge_label: str,
        trim_size: Optional[Tuple[float, float]] = None,
    ) -> list:
        """Return dynamic bullet strings based on actual book content."""
        name = puzzle_type.replace("_", " ").title()
        # Handle irregular plurals
        if name.endswith("ch") or name.endswith("sh") or name.endswith("x"):
            puzzle_name = name + "es"
        else:
            puzzle_name = name + "s"
        is_large_print = "large" in (badge_label or "").lower()
        bullets = [
            f"\u2713  {page_count} Unique {puzzle_name}",
            "\u2713  Complete Solutions Included",
        ]
        if is_large_print:
            bullets.append("\u2713  Large Print, Easy-to-Read")
        w, h = trim_size if trim_size else (8.5, 11.0)
        bullets.append(f"\u2713  Quality Paper \u2014 {w:g} x {h:g} inches")
        bullets.append("\u2713  Perfect Gift Idea")
        return bullets

    # ------------------------------------------------------------------
    # Typography helper — shared by branded_frame and full_bleed_frame
    # ------------------------------------------------------------------
    def _draw_header_text(
        self,
        draw: ImageDraw.ImageDraw,
        title: str,
        subtitle: str,
        x: int,
        text_w: int,
        header_h: int,
        text_color: Tuple[int, int, int],
        page_w: int,
        title_size_scale: float = 1.0,
        subtitle_size_scale: float = 1.0,
        title_x_nudge: int = 0,
        title_y_nudge: int = 0,
        subtitle_x_nudge: int = 0,
        subtitle_y_nudge: int = 0,
        add_shadow: bool = False,
    ) -> None:
        """Draw title + subtitle into the header band.

        Both elements are scaled together (maintaining a 2.2:1 ratio) until
        the combined block fits within header_h with top and bottom padding.
        The gold divider sits at y = header_h, so nothing may exceed that row.
        When add_shadow=True a dark drop-shadow pass is drawn first so text
        remains legible over full-bleed art.
        """
        _TITLE_SUB_RATIO = 2.2
        top_pad = int(header_h * 0.05)   # 5 % clearance from top edge
        bot_pad = int(header_h * 0.10)   # 10 % safety margin above gold line
        gap     = int(header_h * 0.08)   # gap between title and subtitle
        avail_h = header_h - top_pad - bot_pad

        # --- Shrink both elements together until total block fits in avail_h ---
        # Starting size raised from 0.080 → 0.095 for bolder visual impact;
        # the shrink loop below still guarantees long titles always fit.
        title_size = max(4, int(page_w * 0.095 * title_size_scale))
        _tf = self._typography.get_font("bold", title_size)
        _tlines: list = []
        total_h: int = 0
        for _ in range(30):
            _tf      = self._typography.get_font("bold", title_size)
            _tlines  = self._typography.wrap_text(title, _tf, text_w, draw)
            _title_h = int(sum(
                (draw.textbbox((0, 0), _tl, font=_tf)[3]
                 - draw.textbbox((0, 0), _tl, font=_tf)[1])
                + int(title_size * 0.15)
                for _tl in _tlines
            ))

            if subtitle:
                sub_size = max(4, int(title_size / _TITLE_SUB_RATIO
                                      * subtitle_size_scale))
                _sf     = self._typography.get_font("regular", sub_size)
                _slines = self._typography.wrap_text(subtitle, _sf, text_w, draw)
                _sub_h  = int(sum(
                    (draw.textbbox((0, 0), _sl, font=_sf)[3]
                     - draw.textbbox((0, 0), _sl, font=_sf)[1])
                    + int(sub_size * 0.15)
                    for _sl in _slines
                ))
                total_h = _title_h + gap + _sub_h
            else:
                total_h = _title_h

            if total_h <= avail_h or title_size <= 4:
                break
            title_size = max(4, int(title_size * 0.88))

        # Orphan-line prevention: if title wraps with a very short last line (e.g. "Vol. 2")
        # reduce font size further until it fits on a single line.
        if len(_tlines) > 1 and title_size > 8:
            _last_bb = draw.textbbox((0, 0), _tlines[-1], font=_tf)
            _last_w = _last_bb[2] - _last_bb[0]
            if _last_w < text_w * 0.40:   # short orphaned tail
                for _ in range(25):
                    title_size = max(8, int(title_size * 0.92))
                    _tf = self._typography.get_font("bold", title_size)
                    _check = self._typography.wrap_text(title, _tf, text_w, draw)
                    if len(_check) <= 1:
                        _tlines = _check
                        _th2 = int(sum(
                            (draw.textbbox((0, 0), tl, font=_tf)[3]
                             - draw.textbbox((0, 0), tl, font=_tf)[1])
                            + int(title_size * 0.15)
                            for tl in _tlines
                        ))
                        if subtitle:
                            _ss2 = max(4, int(title_size / _TITLE_SUB_RATIO * subtitle_size_scale))
                            _sf2 = self._typography.get_font("regular", _ss2)
                            _sl2 = self._typography.wrap_text(subtitle, _sf2, text_w, draw)
                            _sh2 = int(sum(
                                (draw.textbbox((0, 0), sl, font=_sf2)[3]
                                 - draw.textbbox((0, 0), sl, font=_sf2)[1])
                                + int(_ss2 * 0.15)
                                for sl in _sl2
                            ))
                            total_h = _th2 + gap + _sh2
                        else:
                            total_h = _th2
                        break

        # Position text block in upper portion of band (35/65 split, not centred)
        y_start = top_pad + max(0, int((avail_h - total_h) * 0.35)) + title_y_nudge

        # --- Draw title (with optional drop shadow for full-bleed legibility) ---
        if add_shadow:
            shadow_color = (0, 0, 0)
            self._typography.draw_title(
                draw, title, x + title_x_nudge + 2, y_start + 2,
                text_w, title_size, shadow_color
            )
        title_end_y = self._typography.draw_title(
            draw, title, x + title_x_nudge, y_start, text_w, title_size, text_color
        )

        if not subtitle:
            return

        # --- Draw subtitle directly below title ---
        sub_size = max(4, int(title_size / _TITLE_SUB_RATIO * subtitle_size_scale))
        if add_shadow:
            self._typography.draw_subtitle(
                draw, subtitle, x + subtitle_x_nudge + 2,
                title_end_y + gap + subtitle_y_nudge + 2,
                text_w, sub_size, shadow_color
            )
        self._typography.draw_subtitle(
            draw, subtitle, x + subtitle_x_nudge, title_end_y + gap + subtitle_y_nudge, text_w, sub_size, text_color
        )

    def _build_branded_frame(
        self,
        total_width: int,
        height: int,
        spine_px: int,
        page_w: int,
        sdxl_raw: Optional[Image.Image],
        tier_color: str,
        badge_label: str,
        title: str,
        subtitle: str,
        author: str,
        description: Optional[str] = None,
        page_count: int = 100,
        puzzle_type: str = "word_search",
        variant_key: str = "standard",
        palette_name: str = "calm",
        niche: str = "",
        title_size_scale: float = 1.0,
        subtitle_size_scale: float = 1.0,
        layout_overrides: Optional[Dict] = None,
        trim_size: Optional[Tuple[float, float]] = None,
    ) -> Image.Image:
        """Build the full wrap-around cover with the branded frame layout.

        Front cover layout (within page_w):
          header_band (18%) — tier colour + title + subtitle (top-biased)
          image_area  (62%) — framed SDXL art (optical centre ~49%)
          footer_band (20%) — tier colour + type badge (upper third)

        Back cover: centred layout with description, features, logo, barcode area.
        Safe margins keep content away from spine fold on both sides.
        """
        layout = identity.get_layout()
        brand = identity.get_brand()
        tier_rgb = identity.hex_to_rgb(tier_color)
        navy_rgb = identity.hex_to_rgb(brand["navy"])
        gold_rgb = identity.hex_to_rgb(brand["gold"])
        cream_rgb = (245, 240, 232)  # neutral warm cream — fits all niches

        lo = layout_overrides or {}  # layout override dict from editor
        # Read proportions from identity YAML config
        header_h = int(height * float(lo.get("header_pct", layout.get("header_height", 0.22))))
        image_h = int(height * layout.get("image_height", 0.55))
        footer_h = int(height * layout.get("footer_height", 0.15))
        img_pad = int(height * layout["image_padding"])
        border_w = layout.get("image_border_width", 6)

        # Safe zone near spine fold — keeps text/design away from the fold
        fold_safe = int(page_w * 0.05)  # 5% of page width

        canvas = Image.new("RGB", (total_width, height), cream_rgb)
        draw = ImageDraw.Draw(canvas)

        # === BACK COVER (left half) — Professional editorial layout ===
        back_x0 = 0
        back_w = page_w
        back_header_h = int(height * 0.10)  # tier band at top
        back_footer_h = int(height * 0.22)  # tier band at bottom — room for KDP barcode
        text_dark = (40, 40, 50)

        # Tier colour fill
        draw.rectangle([back_x0, 0, back_x0 + back_w, height], fill=tier_rgb)
        draw.rectangle([back_x0, 0, back_x0 + back_w, back_header_h], fill=tier_rgb)
        draw.rectangle([back_x0, height - back_footer_h, back_x0 + back_w, height], fill=tier_rgb)

        # White body with gold border — symmetric within safe printable area
        # Equal padding on both edges for visual horizontal balance
        back_pad = fold_safe + int(back_w * 0.02)  # same margin both sides
        white_x0 = back_x0 + back_pad
        white_y0 = back_header_h + 4
        white_x1 = back_x0 + back_w - back_pad
        white_y1 = height - back_footer_h - 4

        gold_border_w = 4
        draw.rectangle(
            [white_x0 - gold_border_w, white_y0 - gold_border_w,
             white_x1 + gold_border_w, white_y1 + gold_border_w],
            fill=gold_rgb,
        )
        draw.rectangle(
            [white_x0, white_y0, white_x1, white_y1],
            fill=(255, 255, 255),
        )

        # Content margins — equal padding on both sides for visual balance
        text_inset = max(int((white_x1 - white_x0) * 0.06), 15)
        back_left = white_x0 + text_inset
        back_right = white_x1 - text_inset
        back_text_w = back_right - back_left
        back_text_x = back_left
        back_centre_x = back_left + back_text_w // 2
        white_inner_h = white_y1 - white_y0

        # --- Editorial top-down layout (not centred) ---
        cur_y = white_y0 + int(white_inner_h * 0.06)

        # 1. Headline tagline — niche-themed, centred
        niche_display = niche.replace('_', ' ').title() if niche else "Puzzle"
        tagline = f"For {niche_display} Enthusiasts Who Love a Challenge"
        tagline_size = max(9, int(page_w * 0.024))
        tagline_font = self._typography.get_font("bold", tagline_size)
        tagline_lines = self._typography.wrap_text(tagline, tagline_font, back_text_w, draw)
        for tl in tagline_lines[:2]:
            bbox = draw.textbbox((0, 0), tl, font=tagline_font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw.text((back_centre_x - tw // 2, cur_y), tl, font=tagline_font, fill=tier_rgb)
            cur_y += th + int(tagline_size * 0.25)

        # 2. Gold decorative rule under headline
        cur_y += int(height * 0.012)
        rule_w = int(back_text_w * 0.40)
        draw.rectangle(
            [back_centre_x - rule_w // 2, cur_y,
             back_centre_x + rule_w // 2, cur_y + 3],
            fill=gold_rgb,
        )
        cur_y += 3 + int(height * 0.020)

        # 3. Description blurb — left-aligned for readability
        if description:
            blurb_text = description
        else:
            blurb_text = (
                f"Hours of brain-boosting fun for {niche_display} enthusiasts! "
                "This carefully crafted collection features puzzles designed to entertain, "
                "challenge, and sharpen your mind. Perfect for relaxing at home "
                "or on the go."
            )
        blurb_size = max(8, int(page_w * 0.022))
        blurb_font = self._typography.get_font("regular", blurb_size)
        blurb_lines = self._typography.wrap_text(blurb_text, blurb_font, back_text_w, draw)
        for line in blurb_lines[:10]:
            bbox = draw.textbbox((0, 0), line, font=blurb_font)
            lh = bbox[3] - bbox[1]
            draw.text((back_text_x, cur_y), line, font=blurb_font, fill=text_dark)
            cur_y += lh + int(blurb_size * 0.40)

        cur_y += int(height * 0.015)

        # 4. SDXL art thumbnail (centred, with gold frame, aspect ratio preserved)
        if sdxl_raw is not None:
            art_area_h = int(white_inner_h * 0.22)
            art_area_w = int(back_text_w * 0.50)
            # Preserve original aspect ratio
            orig_ratio = sdxl_raw.width / sdxl_raw.height
            fit_w = art_area_w
            fit_h = int(fit_w / orig_ratio)
            if fit_h > art_area_h:
                fit_h = art_area_h
                fit_w = int(fit_h * orig_ratio)
            art_area_w, art_area_h = fit_w, fit_h
            back_art = sdxl_raw.resize((art_area_w, art_area_h), Image.Resampling.LANCZOS).convert("RGBA")
            tint_alpha = int(self._tint_opacity * 0.4 * 255)
            if tint_alpha > 0:
                tint = Image.new("RGBA", (art_area_w, art_area_h), tier_rgb + (tint_alpha,))
                back_art = Image.alpha_composite(back_art, tint)
            art_x = back_centre_x - art_area_w // 2
            art_border = 3
            draw.rectangle(
                [art_x - art_border, cur_y - art_border,
                 art_x + art_area_w + art_border, cur_y + art_area_h + art_border],
                fill=gold_rgb,
            )
            canvas.paste(back_art.convert("RGB"), (art_x, int(cur_y)))
            cur_y += art_area_h + int(height * 0.020)
        else:
            cur_y += int(height * 0.010)

        # 5. Feature bullets — left-aligned with tier colour
        bullet_size = max(7, int(page_w * 0.020))
        bullet_font = self._typography.get_font("bold", bullet_size)
        bullets = self._build_back_cover_bullets(page_count, puzzle_type, badge_label, trim_size=trim_size)

        for bullet in bullets:
            bbox = draw.textbbox((0, 0), bullet, font=bullet_font)
            lh = bbox[3] - bbox[1]
            if cur_y + lh > white_y1 - int(height * 0.12):
                break
            draw.text((back_text_x, cur_y), bullet, font=bullet_font, fill=tier_rgb)
            cur_y += lh + int(bullet_size * 0.55)

        # 6. Brand footer — anchored near bottom of white area, centred
        brand_size = max(7, int(page_w * 0.018))
        brand_font = self._typography.get_font("bold", brand_size)
        brand_text = "Published by"
        brand_bbox = draw.textbbox((0, 0), brand_text, font=brand_font)
        brand_text_h = brand_bbox[3] - brand_bbox[1]
        brand_text_w_px = brand_bbox[2] - brand_bbox[0]

        brand_name = "SHARPMIND PRESS"
        brand_name_size = max(8, int(page_w * 0.022))
        brand_name_font = self._typography.get_font("bold", brand_name_size)
        brand_name_bbox = draw.textbbox((0, 0), brand_name, font=brand_name_font)
        brand_name_h = brand_name_bbox[3] - brand_name_bbox[1]
        brand_name_w_px = brand_name_bbox[2] - brand_name_bbox[0]

        # Load logo icon for brand block
        back_logo = identity.load_logo("icon")
        back_logo_resized = None
        back_logo_h = 0
        if back_logo is not None:
            back_logo_h = int(height * 0.030)
            lr = back_logo.width / back_logo.height
            back_logo_w = int(back_logo_h * lr)
            max_logo_w = int(back_text_w * 0.35)
            if back_logo_w > max_logo_w:
                back_logo_w = max_logo_w
                back_logo_h = int(back_logo_w / lr)
            back_logo_resized = back_logo.resize((back_logo_w, back_logo_h), Image.Resampling.LANCZOS)

        # Position brand block near bottom of white area, centred
        brand_block_h = brand_text_h + int(height * 0.008) + brand_name_h + int(height * 0.008) + back_logo_h
        brand_y = white_y1 - brand_block_h - int(height * 0.025)

        # Gold divider before brand
        divider_y = brand_y - int(height * 0.012)
        draw.rectangle([back_text_x, divider_y, back_text_x + back_text_w, divider_y + 2], fill=gold_rgb)

        brand_y += int(height * 0.005)
        draw.text((back_centre_x - brand_text_w_px // 2, brand_y), brand_text, font=brand_font, fill=(120, 120, 120))
        brand_y += brand_text_h + int(height * 0.008)
        draw.text((back_centre_x - brand_name_w_px // 2, brand_y), brand_name, font=brand_name_font, fill=tier_rgb)
        brand_y += brand_name_h + int(height * 0.008)

        # Logo centred below brand name
        if back_logo_resized is not None:
            logo_x = back_centre_x - back_logo_resized.width // 2
            canvas.paste(back_logo_resized, (logo_x, int(brand_y)), back_logo_resized)

        # 7. Barcode placeholder — only rendered when ISBN is active
        if _DRAW_ISBN_PLACEHOLDER:
            barcode_w = min(int(2.0 * 300), int(back_text_w * 0.35))
            barcode_h = min(int(1.2 * 300), int(height * 0.06))
            barcode_x = white_x1 - int(back_pad * 0.5) - barcode_w
            barcode_y = white_y1 - barcode_h - int(height * 0.012)
            draw.rounded_rectangle(
                [barcode_x, barcode_y, barcode_x + barcode_w, barcode_y + barcode_h],
                radius=4,
                fill=(255, 255, 255),
                outline=(200, 200, 200),
                width=1,
            )
            bc_label = "ISBN"
            bc_font = self._typography.get_font("regular", max(6, int(page_w * 0.012)))
            bc_bbox = draw.textbbox((0, 0), bc_label, font=bc_font)
            bc_tw = bc_bbox[2] - bc_bbox[0]
            bc_th = bc_bbox[3] - bc_bbox[1]
            draw.text(
                (barcode_x + (barcode_w - bc_tw) // 2, barcode_y + (barcode_h - bc_th) // 2),
                bc_label, font=bc_font, fill=(180, 180, 180),
            )

        # === SPINE ===
        spine_x0 = page_w
        draw.rectangle([spine_x0, 0, spine_x0 + spine_px, height], fill=tier_rgb)

        # === FRONT COVER (right side) ===
        front_x0 = page_w + spine_px

        # Fill entire front cover area with tier colour (no cream showing)
        draw.rectangle([front_x0, 0, front_x0 + page_w, height], fill=tier_rgb)

        # Header band
        draw.rectangle([front_x0, 0, front_x0 + page_w, header_h], fill=tier_rgb)

        # Footer band
        draw.rectangle([front_x0, height - footer_h, front_x0 + page_w, height], fill=tier_rgb)

        # Gold accent line between header and image area
        gold_line_y = header_h
        draw.rectangle([front_x0, gold_line_y, front_x0 + page_w, gold_line_y + 4], fill=gold_rgb)

        # Gold accent line between image area and footer
        gold_line_y2 = height - footer_h - 4
        draw.rectangle([front_x0, gold_line_y2, front_x0 + page_w, gold_line_y2 + 4], fill=gold_rgb)

        # Image area — centred box with symmetric padding on all sides
        front_h_pad = int(page_w * 0.06)  # horizontal padding each side
        front_v_pad = img_pad  # vertical padding (uses config image_padding)
        img_x0 = front_x0 + fold_safe + front_h_pad + border_w
        img_y0 = header_h + 4 + front_v_pad + border_w
        img_x1 = front_x0 + page_w - fold_safe - front_h_pad - border_w
        img_y1 = height - footer_h - 4 - front_v_pad - border_w
        # Layout override: scale and/or nudge the image frame
        if lo:
            _iscale = float(lo.get("image_scale", 1.0))
            _ixn = int(page_w * float(lo.get("image_x_nudge", 0.0)))
            _iyn = int(height * float(lo.get("image_y_nudge", 0.0)))
            if _iscale != 1.0 or _ixn or _iyn:
                _cx = (img_x0 + img_x1) // 2
                _cy = (img_y0 + img_y1) // 2
                _hw = int((img_x1 - img_x0) * _iscale / 2)
                _hh = int((img_y1 - img_y0) * _iscale / 2)
                img_x0 = _cx - _hw + _ixn
                img_x1 = _cx + _hw + _ixn
                img_y0 = _cy - _hh + _iyn
                img_y1 = _cy + _hh + _iyn
        # Gold border around frame
        draw.rectangle([img_x0 - border_w, img_y0 - border_w,
                         img_x1 + border_w, img_y1 + border_w],
                        fill=gold_rgb)

        # Place SDXL art in the frame with an optional tier-colour tint overlay
        if sdxl_raw is not None:
            art_w = img_x1 - img_x0
            art_h = img_y1 - img_y0
            art = sdxl_raw.resize((art_w, art_h), Image.Resampling.LANCZOS).convert("RGBA")
            tint_alpha = int(self._tint_opacity * 255)
            if tint_alpha > 0:
                tint = Image.new("RGBA", (art_w, art_h), tier_rgb + (tint_alpha,))
                art = Image.alpha_composite(art, tint)
            canvas.paste(art.convert("RGB"), (img_x0, img_y0))
        else:
            # Gradient fallback inside frame
            palette = self._get_palette(palette_name)
            gradient = self._create_gradient_image(img_x1 - img_x0, img_y1 - img_y0, palette)
            canvas.paste(gradient, (img_x0, img_y0))

        # --- Variant accent rendering ---
        _mod = identity.get_variant_modifier(variant_key)
        _accent = _mod.get("accent") if _mod else None
        if _accent == "white_inner_border":
            # White inset border inside the gold frame for large_print
            inset = max(4, int(border_w * 2.5))
            draw.rectangle(
                [img_x0, img_y0, img_x1, img_y1],
                outline=(255, 255, 255), width=inset,
            )
        elif _accent == "accent_stripe":
            # Thin gold stripe just below the header band for sub_niche
            stripe_y = header_h + 6
            draw.rectangle(
                [front_x0 + fold_safe, stripe_y,
                 front_x0 + page_w - fold_safe, stripe_y + 3],
                fill=gold_rgb,
            )

        # === TYPOGRAPHY — FRONT COVER ===
        # Symmetric margins: fold_safe on both spine and outer edge for centred content
        margin = int(page_w * 0.06)
        front_text_x = front_x0 + fold_safe + margin
        text_w = page_w - 2 * fold_safe - 2 * margin

        text_color = self._typography.get_contrast_color(tier_rgb)

        # === TYPOGRAPHY — proportional header layout (title 60% : subtitle 30%) ===
        self._draw_header_text(
            draw, title, subtitle,
            front_text_x, text_w, header_h, text_color, page_w,
            title_size_scale=title_size_scale,
            subtitle_size_scale=subtitle_size_scale,
            title_x_nudge=int(page_w * float(lo.get("title_x_nudge", 0.0))),
            title_y_nudge=int(header_h * float(lo.get("title_y_nudge", 0.0))),
            subtitle_x_nudge=int(page_w * float(lo.get("subtitle_x_nudge", 0.0))),
            subtitle_y_nudge=int(header_h * float(lo.get("subtitle_y_nudge", 0.0))),
        )
        footer_top = height - footer_h
        front_centre = front_x0 + page_w // 2

        # Draw puzzle type text (e.g. "WORD SEARCH") in upper third of footer
        if badge_label:
            badge_font_size = max(14, int(footer_h * 0.30))
            badge_font = self._typography.get_font("bold", badge_font_size)
            badge_bbox = draw.textbbox((0, 0), badge_label, font=badge_font)
            badge_tw = badge_bbox[2] - badge_bbox[0]
            badge_th = badge_bbox[3] - badge_bbox[1]
            # Position: horizontally centred, vertically in upper third of footer
            badge_x = front_centre - badge_tw // 2
            badge_y = (footer_top + int((footer_h - badge_th) * 0.35)
                       + int(footer_h * float(lo.get("badge_y_nudge", 0.0))))
            draw.text((badge_x, badge_y), badge_label, font=badge_font, fill=text_color)

        # === SPINE TEXT — title only, no author/publisher ===
        self._add_spine_text(canvas, title, "", spine_px, height,
                             spine_text_scale=float(lo.get("spine_text_scale", 1.0)),
                             spine_title_x=float(lo.get("spine_title_x", 0.0)),
                             spine_title_y=float(lo.get("spine_title_y", 0.0)),
                             spine_sub_x=float(lo.get("spine_sub_x", 0.0)),
                             spine_sub_y=float(lo.get("spine_sub_y", 0.0)))

        return canvas

    def _build_full_bleed_frame(
        self,
        total_width: int,
        height: int,
        spine_px: int,
        page_w: int,
        sdxl_raw: Optional[Image.Image],
        tier_color: str,
        badge_label: str,
        title: str,
        subtitle: str,
        author: str,
        description: Optional[str] = None,
        page_count: int = 100,
        puzzle_type: str = "word_search",
        variant_key: str = "standard",
        palette_name: str = "calm",
        niche: str = "",
        title_size_scale: float = 1.0,
        subtitle_size_scale: float = 1.0,
        layout_overrides: Optional[Dict] = None,
        trim_size: Optional[Tuple[float, float]] = None,
    ) -> Image.Image:
        """Build a full-bleed cover where the SDXL art fills the entire front panel.

        The image spans edge-to-edge on the front cover.  Semi-transparent
        tier-colour bands overlay the top (header) and bottom (footer) for text.
        Back cover and spine match the branded-frame layout for consistency.
        """
        layout = identity.get_layout()
        brand = identity.get_brand()
        tier_rgb = identity.hex_to_rgb(tier_color)
        gold_rgb = identity.hex_to_rgb(brand["gold"])
        cream_rgb = (245, 240, 232)

        lo = layout_overrides or {}  # layout override dict from editor
        fold_safe = int(page_w * 0.05)

        canvas = Image.new("RGB", (total_width, height), cream_rgb)
        draw = ImageDraw.Draw(canvas)

        # === BACK COVER — Professional editorial layout (same as branded frame) ===
        back_x0 = 0
        back_w = page_w
        back_header_h = int(height * 0.10)
        back_footer_h = int(height * 0.22)  # room for KDP barcode
        text_dark = (40, 40, 50)

        draw.rectangle([back_x0, 0, back_x0 + back_w, height], fill=tier_rgb)
        # Back cover: equal padding on both edges for horizontal balance
        back_pad = fold_safe + int(back_w * 0.02)
        white_x0_fb = back_x0 + back_pad
        white_x1_fb = back_x0 + back_w - back_pad
        draw.rectangle(
            [white_x0_fb, back_header_h + 4,
             white_x1_fb, height - back_footer_h - 4],
            fill=(255, 255, 255),
        )
        draw.rectangle([back_x0, 0, back_x0 + back_w, back_header_h], fill=tier_rgb)
        draw.rectangle([back_x0, height - back_footer_h, back_x0 + back_w, height], fill=tier_rgb)
        draw.rectangle([back_x0, back_header_h, back_x0 + back_w, back_header_h + 4], fill=gold_rgb)
        draw.rectangle([back_x0, height - back_footer_h - 4, back_x0 + back_w, height - back_footer_h], fill=gold_rgb)

        # Equal text padding on both sides
        text_inset = max(int((white_x1_fb - white_x0_fb) * 0.06), 15)
        back_left = white_x0_fb + text_inset
        back_right = white_x1_fb - text_inset
        back_text_w = back_right - back_left
        back_text_x = back_left
        back_centre_x = back_left + back_text_w // 2

        fb_white_y0 = back_header_h + 4
        fb_white_y1 = height - back_footer_h - 4
        fb_white_inner_h = fb_white_y1 - fb_white_y0

        # --- Editorial top-down layout ---
        cur_y = fb_white_y0 + int(fb_white_inner_h * 0.06)

        # 1. Headline tagline
        niche_display = niche.replace('_', ' ').title() if niche else "Puzzle"
        tagline = f"For {niche_display} Enthusiasts Who Love a Challenge"
        tagline_size = max(9, int(page_w * 0.024))
        tagline_font = self._typography.get_font("bold", tagline_size)
        tagline_lines = self._typography.wrap_text(tagline, tagline_font, back_text_w, draw)
        for tl in tagline_lines[:2]:
            bbox = draw.textbbox((0, 0), tl, font=tagline_font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw.text((back_centre_x - tw // 2, cur_y), tl, font=tagline_font, fill=tier_rgb)
            cur_y += th + int(tagline_size * 0.25)

        # 2. Gold decorative rule
        cur_y += int(height * 0.012)
        rule_w = int(back_text_w * 0.40)
        draw.rectangle(
            [back_centre_x - rule_w // 2, cur_y,
             back_centre_x + rule_w // 2, cur_y + 3],
            fill=gold_rgb,
        )
        cur_y += 3 + int(height * 0.020)

        # 3. Description blurb
        if description:
            blurb_text = description
        else:
            blurb_text = (
                f"Hours of brain-boosting fun for {niche_display} enthusiasts! "
                "This carefully crafted collection features puzzles designed to entertain, "
                "challenge, and sharpen your mind. Perfect for relaxing at home or on the go."
            )
        blurb_size = max(8, int(page_w * 0.022))
        blurb_font = self._typography.get_font("regular", blurb_size)
        blurb_lines = self._typography.wrap_text(blurb_text, blurb_font, back_text_w, draw)
        for line in blurb_lines[:10]:
            bbox = draw.textbbox((0, 0), line, font=blurb_font)
            lh = bbox[3] - bbox[1]
            draw.text((back_text_x, cur_y), line, font=blurb_font, fill=text_dark)
            cur_y += lh + int(blurb_size * 0.40)

        cur_y += int(height * 0.015)

        # 4. SDXL art thumbnail (aspect ratio preserved)
        if sdxl_raw is not None:
            art_area_h = int(fb_white_inner_h * 0.22)
            art_area_w = int(back_text_w * 0.50)
            # Preserve original aspect ratio
            orig_ratio = sdxl_raw.width / sdxl_raw.height
            fit_w = art_area_w
            fit_h = int(fit_w / orig_ratio)
            if fit_h > art_area_h:
                fit_h = art_area_h
                fit_w = int(fit_h * orig_ratio)
            art_area_w, art_area_h = fit_w, fit_h
            fb_back_art = sdxl_raw.resize((art_area_w, art_area_h), Image.Resampling.LANCZOS).convert("RGBA")
            tint_alpha = int(self._tint_opacity * 0.4 * 255)
            if tint_alpha > 0:
                tint = Image.new("RGBA", (art_area_w, art_area_h), tier_rgb + (tint_alpha,))
                fb_back_art = Image.alpha_composite(fb_back_art, tint)
            art_x = back_centre_x - art_area_w // 2
            art_border = 3
            draw.rectangle(
                [art_x - art_border, cur_y - art_border,
                 art_x + art_area_w + art_border, cur_y + art_area_h + art_border],
                fill=gold_rgb,
            )
            canvas.paste(fb_back_art.convert("RGB"), (art_x, int(cur_y)))
            cur_y += art_area_h + int(height * 0.020)
        else:
            cur_y += int(height * 0.010)

        # 5. Feature bullets
        bullet_size = max(7, int(page_w * 0.020))
        bullet_font = self._typography.get_font("bold", bullet_size)
        bullets = self._build_back_cover_bullets(page_count, puzzle_type, badge_label, trim_size=trim_size)

        for bullet in bullets:
            bbox = draw.textbbox((0, 0), bullet, font=bullet_font)
            lh = bbox[3] - bbox[1]
            if cur_y + lh > fb_white_y1 - int(height * 0.12):
                break
            draw.text((back_text_x, cur_y), bullet, font=bullet_font, fill=tier_rgb)
            cur_y += lh + int(bullet_size * 0.55)

        # 6. Brand footer — anchored near bottom, centred
        brand_size = max(7, int(page_w * 0.018))
        brand_font = self._typography.get_font("bold", brand_size)
        brand_text = "Published by"
        brand_bbox = draw.textbbox((0, 0), brand_text, font=brand_font)
        brand_text_h = brand_bbox[3] - brand_bbox[1]

        brand_name = "SHARPMIND PRESS"
        brand_name_size = max(8, int(page_w * 0.022))
        brand_name_font = self._typography.get_font("bold", brand_name_size)
        brand_name_bbox = draw.textbbox((0, 0), brand_name, font=brand_name_font)
        brand_name_h = brand_name_bbox[3] - brand_name_bbox[1]
        brand_name_w_px = brand_name_bbox[2] - brand_name_bbox[0]
        brand_text_w_px = brand_bbox[2] - brand_bbox[0]

        # Load logo icon for brand block
        back_logo = identity.load_logo("icon")
        back_logo_resized = None
        back_logo_h = 0
        if back_logo is not None:
            back_logo_h = int(height * 0.030)
            lr = back_logo.width / back_logo.height
            back_logo_w = int(back_logo_h * lr)
            max_logo_w = int(back_text_w * 0.35)
            if back_logo_w > max_logo_w:
                back_logo_w = max_logo_w
                back_logo_h = int(back_logo_w / lr)
            back_logo_resized = back_logo.resize((back_logo_w, back_logo_h), Image.Resampling.LANCZOS)

        # Position brand block near bottom of white area
        brand_block_h = brand_text_h + int(height * 0.008) + brand_name_h + int(height * 0.008) + back_logo_h
        brand_y = fb_white_y1 - brand_block_h - int(height * 0.025)
        divider_y = brand_y - int(height * 0.012)
        draw.rectangle([back_text_x, divider_y, back_text_x + back_text_w, divider_y + 2], fill=gold_rgb)

        brand_y += int(height * 0.005)
        draw.text((back_centre_x - brand_text_w_px // 2, brand_y), brand_text, font=brand_font, fill=(120, 120, 120))
        brand_y += brand_text_h + int(height * 0.008)
        draw.text((back_centre_x - brand_name_w_px // 2, brand_y), brand_name, font=brand_name_font, fill=tier_rgb)
        brand_y += brand_name_h + int(height * 0.008)

        # Logo centred below brand name
        if back_logo_resized is not None:
            logo_x = back_centre_x - back_logo_resized.width // 2
            canvas.paste(back_logo_resized, (logo_x, int(brand_y)), back_logo_resized)

        # 7. Barcode placeholder — only rendered when ISBN is active
        if _DRAW_ISBN_PLACEHOLDER:
            barcode_w = min(int(2.0 * 300), int(back_text_w * 0.35))
            barcode_h = min(int(1.2 * 300), int(height * 0.06))
            barcode_x = back_x0 + back_w - back_pad - int(back_pad * 0.5) - barcode_w
            barcode_y = fb_white_y1 - barcode_h - int(height * 0.012)
            draw.rounded_rectangle(
                [barcode_x, barcode_y, barcode_x + barcode_w, barcode_y + barcode_h],
                radius=4, fill=(255, 255, 255), outline=(200, 200, 200), width=1,
            )
            bc_label = "ISBN"
            bc_font = self._typography.get_font("regular", max(6, int(page_w * 0.012)))
            bc_bbox = draw.textbbox((0, 0), bc_label, font=bc_font)
            bc_tw = bc_bbox[2] - bc_bbox[0]
            bc_th = bc_bbox[3] - bc_bbox[1]
            draw.text(
                (barcode_x + (barcode_w - bc_tw) // 2, barcode_y + (barcode_h - bc_th) // 2),
                bc_label, font=bc_font, fill=(180, 180, 180),
            )

        # === SPINE ===
        spine_x0 = page_w
        draw.rectangle([spine_x0, 0, spine_x0 + spine_px, height], fill=tier_rgb)

        # === FRONT COVER — Full-bleed SDXL image ===
        front_x0 = page_w + spine_px
        header_h = int(height * float(lo.get("header_pct", layout.get("header_height", 0.22))))
        footer_h = int(height * layout.get("footer_height", 0.15))

        if sdxl_raw is not None:
            art = sdxl_raw.resize((page_w, height), Image.Resampling.LANCZOS).convert("RGBA")
            # Light tint for cohesion
            tint_alpha = int(self._tint_opacity * 0.5 * 255)  # half tint for full-bleed
            if tint_alpha > 0:
                tint = Image.new("RGBA", (page_w, height), tier_rgb + (tint_alpha,))
                art = Image.alpha_composite(art, tint)
            canvas.paste(art.convert("RGB"), (front_x0, 0))
        else:
            palette = self._get_palette(palette_name)
            gradient = self._create_gradient_image(page_w, height, palette)
            canvas.paste(gradient, (front_x0, 0))

        # Semi-transparent header overlay for title legibility.
        # Opacity 222/255 (~87%) ensures tier colour dominates the top band
        # even when SDXL art is very bright or high-contrast.
        overlay = Image.new("RGBA", (page_w, header_h), tier_rgb + (222,))
        canvas_rgba = canvas.convert("RGBA")
        header_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        header_layer.paste(overlay, (front_x0, 0))
        canvas_rgba = Image.alpha_composite(canvas_rgba, header_layer)

        # Semi-transparent footer overlay (210/255 ≈ 82% — slightly lighter
        # than header so the art still bleeds through as accent).
        footer_overlay = Image.new("RGBA", (page_w, footer_h), tier_rgb + (210,))
        footer_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        footer_layer.paste(footer_overlay, (front_x0, height - footer_h))
        canvas_rgba = Image.alpha_composite(canvas_rgba, footer_layer)

        # Gold accent lines
        gold_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        gold_draw = ImageDraw.Draw(gold_layer)
        gold_draw.rectangle([front_x0, header_h, front_x0 + page_w, header_h + 4],
                            fill=gold_rgb + (255,))
        gold_draw.rectangle([front_x0, height - footer_h - 4, front_x0 + page_w, height - footer_h],
                            fill=gold_rgb + (255,))
        canvas_rgba = Image.alpha_composite(canvas_rgba, gold_layer)

        canvas = canvas_rgba.convert("RGB")
        draw = ImageDraw.Draw(canvas)

        # --- Variant accent rendering ---
        _mod = identity.get_variant_modifier(variant_key)
        _accent = _mod.get("accent") if _mod else None
        if _accent == "white_inner_border":
            # White inset border around front cover edge for large_print
            inset = max(4, int(page_w * 0.012))
            draw.rectangle(
                [front_x0 + inset, inset, front_x0 + page_w - inset, height - inset],
                outline=(255, 255, 255), width=inset,
            )
        elif _accent == "accent_stripe":
            # Thin gold stripe below header overlay for sub_niche
            stripe_y = header_h + 6
            draw.rectangle(
                [front_x0 + fold_safe, stripe_y,
                 front_x0 + page_w - fold_safe, stripe_y + 3],
                fill=gold_rgb,
            )

        # === TYPOGRAPHY — FRONT COVER ===
        margin = int(page_w * 0.06)
        front_text_x = front_x0 + fold_safe + margin
        text_w = page_w - 2 * fold_safe - 2 * margin
        text_color = self._typography.get_contrast_color(tier_rgb)

        # === TYPOGRAPHY — proportional header layout (title 60% : subtitle 30%) ===
        # add_shadow=True: draws a dark drop-shadow pass first so white text
        # stays crisp over the full-bleed art even where the overlay fades.
        self._draw_header_text(
            draw, title, subtitle,
            front_text_x, text_w, header_h, text_color, page_w,
            title_size_scale=title_size_scale,
            subtitle_size_scale=subtitle_size_scale,
            title_x_nudge=int(page_w * float(lo.get("title_x_nudge", 0.0))),
            title_y_nudge=int(header_h * float(lo.get("title_y_nudge", 0.0))),
            subtitle_x_nudge=int(page_w * float(lo.get("subtitle_x_nudge", 0.0))),
            subtitle_y_nudge=int(header_h * float(lo.get("subtitle_y_nudge", 0.0))),
            add_shadow=True,
        )

        # Footer: puzzle type text centred (no logo)
        footer_top = height - footer_h
        front_centre = front_x0 + page_w // 2

        # Draw puzzle type text (e.g. "WORD SEARCH") in upper third of footer
        if badge_label:
            badge_font_size = max(14, int(footer_h * 0.30))
            badge_font = self._typography.get_font("bold", badge_font_size)
            badge_bbox = draw.textbbox((0, 0), badge_label, font=badge_font)
            badge_tw = badge_bbox[2] - badge_bbox[0]
            badge_th = badge_bbox[3] - badge_bbox[1]
            badge_x = front_centre - badge_tw // 2
            badge_y = (footer_top + int((footer_h - badge_th) * 0.35)
                       + int(footer_h * float(lo.get("badge_y_nudge", 0.0))))
            draw.text((badge_x, badge_y), badge_label, font=badge_font, fill=text_color)

        # === SPINE TEXT — title only, no author/publisher ===
        self._add_spine_text(canvas, title, "", spine_px, height,
                             spine_text_scale=float(lo.get("spine_text_scale", 1.0)),
                             spine_title_x=float(lo.get("spine_title_x", 0.0)),
                             spine_title_y=float(lo.get("spine_title_y", 0.0)),
                             spine_sub_x=float(lo.get("spine_sub_x", 0.0)),
                             spine_sub_y=float(lo.get("spine_sub_y", 0.0)))

        return canvas

    def _generate_sdxl_raw(
        self, niche: str, puzzle_type: str,
        age_target: Optional[str] = None,
        image_style: str = "iconic",
    ) -> Optional[Image.Image]:
        """Generate a raw 1024×1024 SDXL image (no wrap-around, no overlay)."""
        if self._background_source != "sdxl":
            return None

        pipe = self._load_sdxl_pipeline()
        if pipe is None:
            return None

        prompt = self._build_sdxl_prompt(niche, puzzle_type, image_style=image_style)

        # Children's content: add child-safe prompt modifiers
        if age_target:
            prompt = (
                f"{prompt}, child-friendly, bright cheerful colors, "
                "cartoon illustration style, G-rated, safe for children, "
                "playful, educational, wholesome, no scary imagery"
            )

        negative = (
            "text, letters, words, typography, writing, numbers, digits, "
            "font, caption, title, label, logo, inscription, alphabet, symbols, "
            "gibberish text, random letters, illegible writing, scribbles, glyphs, "
            "watermark, signature, blurry, low quality, deformed, ugly, disfigured, "
            "3d render, oil painting, watercolor, pencil sketch, crayon, anime, manga"
        )
        # Style-specific negative reinforcement
        if image_style == "puzzle_scene":
            negative += (
                ", dark skin, dark complexion, brown skin, tanned skin, "
                "photo, photograph, realistic, photorealistic, "
                "oversaturated, neon colors, garish, "
                "creepy face, distorted face, extra fingers, extra limbs"
            )
        elif image_style in ("scenic", "scenic_group"):
            negative += (
                ", dark skin, dark complexion, brown skin, tanned skin, "
                "photo, photograph, realistic, photorealistic, "
                "creepy face, distorted face, extra fingers, extra limbs"
            )
        elif image_style == "puzzle_art":
            negative += (
                ", photo, photograph, realistic, photorealistic, stock photo, "
                "real objects, camera, people, person, hands, fingers"
            )
        else:
            negative += (
                ", photo, photograph, realistic, photorealistic"
            )
        # Children's content: extra negative prompts
        if age_target:
            negative += (
                ", violence, weapons, blood, gore, horror, scary, dark, "
                "mature, suggestive, alcohol, drugs, smoking, nudity"
            )
        try:
            import torch

            _cover_logger.info(f"[SDXL] Starting generation for '{niche}' ({image_style})")

            # Free residual MPS memory before allocation-heavy generation
            if torch.backends.mps.is_available():
                torch.mps.empty_cache()

            # Check for cancellation before expensive SDXL generation
            if self._cancel_event is not None and self._cancel_event.is_set():
                _cover_logger.info("[SDXL] Skipped — job cancelled")
                return None

            result = pipe(
                prompt=prompt,
                negative_prompt=negative,
                num_inference_steps=self._sdxl_steps,
                guidance_scale=self._sdxl_guidance,
                width=1024,
                height=1024,
            )

            raw_img = result.images[0]  # type: ignore[union-attr]
            _cover_logger.info(f"[SDXL] Generated image for '{niche}': {raw_img.size}")
            # Free MPS memory after generation so subsequent runs don't slow down
            if torch.backends.mps.is_available():
                torch.mps.empty_cache()
            # Auto-save to image library
            try:
                lib = ImageLibrary()
                lib.save(raw_img, niche=niche, image_style=image_style,
                         puzzle_type=puzzle_type, prompt=prompt, source="sdxl")
                _cover_logger.info(f"[Library] Saved SDXL image for '{niche}' to image library")
            except Exception as lib_exc:
                _cover_logger.warning(f"[Library] Failed to save to library: {lib_exc}")
            return raw_img
        except Exception as exc:
            import traceback as _tb
            _cover_logger.error(f"[SDXL] Generation failed for '{niche}': {exc}\n{_tb.format_exc()}")
            # Free MPS memory even on failure to prevent leak
            try:
                import torch
                if torch.backends.mps.is_available():
                    torch.mps.empty_cache()
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    # SDXL background
    # ------------------------------------------------------------------

    def _load_sdxl_pipeline(self):
        """Lazy-load the SDXL pipeline on first use (module-level cache)."""
        global _sdxl_pipe_cache
        if self._sdxl_pipe is not None:
            return self._sdxl_pipe
        with _sdxl_pipe_lock:
            # Double-check after acquiring lock
            if _sdxl_pipe_cache is not None:
                self._sdxl_pipe = _sdxl_pipe_cache
                return _sdxl_pipe_cache
            try:
                import torch
                from diffusers import StableDiffusionXLPipeline  # type: ignore[attr-defined]
                from diffusers import DPMSolverMultistepScheduler  # type: ignore[attr-defined]
                _cover_logger.info("[SDXL] Loading model (first run downloads ~7 GB) ...")
                pipe = StableDiffusionXLPipeline.from_pretrained(
                    self._sdxl_model,
                    torch_dtype=torch.float16,
                    variant="fp16",
                    use_safetensors=True,
                )
                # DPM++ 2M Karras — same quality in ~25 steps vs 40 with default scheduler
                pipe.scheduler = DPMSolverMultistepScheduler.from_config(
                    pipe.scheduler.config,
                    use_karras_sigmas=True,
                    algorithm_type="dpmsolver++",
                )
                if torch.backends.mps.is_available():
                    pipe = pipe.to("mps")
                elif torch.cuda.is_available():
                    pipe = pipe.to("cuda")
                else:
                    pipe = pipe.to("cpu")
                # Reduce peak VRAM usage — critical on MPS with limited memory
                pipe.enable_vae_slicing()
                pipe.set_progress_bar_config(disable=True)
                _sdxl_pipe_cache = pipe
                self._sdxl_pipe = pipe
                _cover_logger.info("[SDXL] Model loaded with DPM++ 2M Karras scheduler.")
                return pipe
            except Exception as exc:
                _cover_logger.error(f"[SDXL] Failed to load pipeline: {exc}")
                return None

    def _load_sdxl_img2img_pipeline(self):
        """Lazy-load the SDXL img2img pipeline (module-level cache).

        Always loads the txt2img pipeline first so img2img can share its
        weights — this avoids having two full ~7 GB model copies on MPS.
        """
        global _sdxl_img2img_cache
        if _sdxl_img2img_cache is not None:
            return _sdxl_img2img_cache

        # Ensure txt2img is loaded first (it manages its own lock).
        # This MUST happen outside _sdxl_pipe_lock to avoid deadlock.
        if _sdxl_pipe_cache is None:
            _cover_logger.info("[SDXL-Edit] Loading txt2img first to share weights …")
            self._load_sdxl_pipeline()

        with _sdxl_pipe_lock:
            # Double-check after acquiring lock
            if _sdxl_img2img_cache is not None:
                return _sdxl_img2img_cache
            if _sdxl_pipe_cache is None:
                _cover_logger.error("[SDXL-Edit] txt2img failed to load — cannot create img2img")
                return None
            try:
                from diffusers import StableDiffusionXLImg2ImgPipeline  # type: ignore[attr-defined]

                _cover_logger.info("[SDXL-Edit] Creating img2img pipeline from existing txt2img …")
                pipe = StableDiffusionXLImg2ImgPipeline(
                    vae=_sdxl_pipe_cache.vae,
                    text_encoder=_sdxl_pipe_cache.text_encoder,
                    text_encoder_2=_sdxl_pipe_cache.text_encoder_2,
                    tokenizer=_sdxl_pipe_cache.tokenizer,
                    tokenizer_2=_sdxl_pipe_cache.tokenizer_2,
                    unet=_sdxl_pipe_cache.unet,
                    scheduler=_sdxl_pipe_cache.scheduler,
                )
                pipe.set_progress_bar_config(disable=True)
                _sdxl_img2img_cache = pipe
                _cover_logger.info("[SDXL-Edit] img2img pipeline ready (shared weights).")
                return pipe
            except Exception as exc:
                _cover_logger.error(f"[SDXL-Edit] Failed to load img2img pipeline: {exc}")
                return None

    def edit_image_sdxl(
        self,
        source_image: "Image.Image",
        edit_instruction: str,
        niche: str = "",
        strength: float = 0.35,
    ) -> Optional["Image.Image"]:
        """Apply an AI edit to an existing image using SDXL img2img.

        Parameters
        ----------
        source_image : PIL Image (any size — will be resized to 1024×1024)
        edit_instruction : natural-language description of the desired change
        niche : optional niche for library auto-save
        strength : 0.0 = identical to source, 1.0 = total regeneration.
                   0.35 keeps most of the original while applying the edit.
        """
        pipe = self._load_sdxl_img2img_pipeline()
        if pipe is None:
            return None

        # Ensure the source is 1024×1024 RGB for SDXL
        src = source_image.convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS)

        # Build a prompt that preserves the source while applying the edit.
        # "same composition and style" anchors the model to the input image.
        prompt = (
            f"no text no letters no words, same composition and style, {edit_instruction}, "
            "high quality, detailed, professional book cover art, 4k resolution"
        )
        negative = (
            "text, letters, words, typography, writing, numbers, digits, "
            "font, caption, title, label, logo, inscription, alphabet, symbols, "
            "gibberish text, random letters, illegible writing, scribbles, glyphs, "
            "watermark, signature, blurry, low quality, deformed, ugly, "
            "3d render, anime, manga"
        )
        try:
            import torch
            _cover_logger.info(f"[SDXL-Edit] Starting edit (strength={strength}): {edit_instruction[:100]}")

            # Use lower guidance (5.0) than txt2img to let the source
            # image influence the result more than the text prompt.
            result = pipe(
                prompt=prompt,
                negative_prompt=negative,
                image=src,
                strength=strength,
                num_inference_steps=self._sdxl_steps,
                guidance_scale=5.0,
            )

            edited = result.images[0]  # type: ignore[union-attr]
            _cover_logger.info(f"[SDXL-Edit] Edit complete: {edited.size}")

            if torch.backends.mps.is_available():
                torch.mps.empty_cache()

            # Auto-save edited image to the library
            if niche:
                try:
                    lib = ImageLibrary()
                    lib.save(edited, niche=niche, image_style="edited",
                             prompt=f"EDIT: {edit_instruction}", source="sdxl_edit")
                    _cover_logger.info(f"[Library] Saved edited image for '{niche}'")
                except Exception as lib_exc:
                    _cover_logger.warning(f"[Library] Failed to save edited image: {lib_exc}")
            return edited
        except Exception as exc:
            import traceback as _tb
            _cover_logger.error(f"[SDXL-Edit] Edit failed: {exc}\n{_tb.format_exc()}")
            return None

    def generate_sdxl_custom(
        self,
        prompt: str,
        niche: str = "",
        negative_prompt: str = "",
    ) -> Optional[Image.Image]:
        """Generate a 1024×1024 SDXL image from a fully custom user prompt.

        The user provides the entire prompt; we only prepend text-suppression
        tokens and append quality boosters.  A sensible negative prompt is
        used when the caller doesn't supply one.
        """
        pipe = self._load_sdxl_pipeline()
        if pipe is None:
            return None

        # Prepend text suppression + append quality (keep user intent central)
        full_prompt = (
            f"no text no letters no words, {prompt}, "
            "high quality, detailed, professional book cover art, 4k resolution"
        )
        negative = negative_prompt.strip() if negative_prompt.strip() else (
            "text, letters, words, typography, writing, numbers, digits, "
            "font, caption, title, label, logo, inscription, alphabet, symbols, "
            "gibberish text, random letters, illegible writing, scribbles, glyphs, "
            "watermark, signature, blurry, low quality, deformed, ugly, disfigured, "
            "3d render, anime, manga, photo, photograph, realistic, photorealistic"
        )

        try:
            import torch
            _cover_logger.info(f"[SDXL-Custom] Generating from custom prompt: {prompt[:120]}")

            result = pipe(
                prompt=full_prompt,
                negative_prompt=negative,
                num_inference_steps=self._sdxl_steps,
                guidance_scale=self._sdxl_guidance,
                width=1024,
                height=1024,
            )

            raw_img = result.images[0]  # type: ignore[union-attr]
            _cover_logger.info(f"[SDXL-Custom] Generated: {raw_img.size}")

            if torch.backends.mps.is_available():
                torch.mps.empty_cache()

            # Auto-save
            save_niche = niche or "custom"
            try:
                lib = ImageLibrary()
                lib.save(raw_img, niche=save_niche, image_style="custom_prompt",
                         prompt=prompt, source="sdxl_custom")
                _cover_logger.info(f"[Library] Saved custom-prompt image for '{save_niche}'")
            except Exception as lib_exc:
                _cover_logger.warning(f"[Library] Failed to save custom image: {lib_exc}")
            return raw_img
        except Exception as exc:
            import traceback as _tb
            _cover_logger.error(f"[SDXL-Custom] Generation failed: {exc}\n{_tb.format_exc()}")
            return None

    def _build_sdxl_prompt(self, niche: str, puzzle_type: str,
                           image_style: str = "iconic") -> str:
        """Build a niche-specific SDXL prompt with enforced art style.

        The prompt is structured so both the *niche* and the *puzzle type* are
        unmistakably present:
          1. A leading anchor phrase ("nurses themed crossword puzzle book cover")
             so the model cannot miss either concept.
          2. Generic "open puzzle book showing a grid page" tokens inside niche
             prompts are replaced with the specific puzzle visual (e.g.
             "open crossword grid puzzle book") so every style variant reflects
             the user's actual puzzle selection.
          3. The detailed puzzle_frag rounds out the puzzle visual description.
        """
        niche_lower = niche.lower().replace(" ", "_")
        niche_human = niche.replace("_", " ")
        puzzle_label = puzzle_type.replace("_", " ")
        puzzle_visual = _PUZZLE_VISUALS.get(
            puzzle_type, f"{puzzle_label} puzzle"
        )

        # ── puzzle_scene: custom prompt path with character + puzzle action ──
        if image_style == "puzzle_scene":
            character = _PUZZLE_SCENE_CHARACTERS.get(
                niche_lower, f"{niche_human} enthusiast"
            )
            action = _PUZZLE_SCENE_ACTIONS.get(
                puzzle_type, "interacting with giant puzzle elements"
            )
            return (
                f"no text no letters no words, "
                f"{niche_human} {puzzle_label} puzzle book cover, "
                f"cartoon {character} {action}, "
                f"{_ART_STYLE_PUZZLE_SCENE}, "
                f"book cover background, high quality, 4k"
            )

        # ── scenic_group: compact prompt with multiple people ─────────
        # Uses the scenic niche fragment but condenses it to stay within
        # CLIP's 77-token window.  Extracts just the setting from the
        # niche dict and pairs it with a short group descriptor.
        if image_style == "scenic_group":
            niche_dict = _NICHE_PROMPTS.get(niche_lower)
            scenic_frag = ""
            if isinstance(niche_dict, dict):
                scenic_frag = niche_dict.get("scenic", niche_dict.get("iconic", ""))
            if not scenic_frag:
                scenic_frag = f"cozy {niche_human} themed setting"
            # Strip the leading "person …" descriptor — we supply our own
            # group phrasing.  Most scenic fragments start with "person in …"
            # or "person with …".
            for prefix in ("person in ", "person with ", "child sitting ",
                           "child in ", "teenager in "):
                if scenic_frag.lower().startswith(prefix):
                    scenic_frag = scenic_frag[len(prefix):]
                    break
            # Truncate niche frag to ~18 words so total stays under 77 tokens
            frag_words = scenic_frag.split()
            if len(frag_words) > 18:
                scenic_frag = " ".join(frag_words[:18])
            # Swap generic puzzle references to specific type
            scenic_frag = scenic_frag.replace("open puzzle book", f"open {puzzle_visual} puzzle book")
            return (
                f"no text no letters no words, "
                f"{niche_human} {puzzle_label} puzzle book cover, "
                f"two cute cartoon characters together in {scenic_frag}, "
                f"{_ART_STYLE_PUZZLE_SCENE}, "
                f"book cover background, high quality, 4k"
            )

        niche_dict = _NICHE_PROMPTS.get(niche_lower)
        if isinstance(niche_dict, dict):
            # flat_vector reuses the "iconic" objects (same niche content) but
            # the _ART_STYLE_FLAT_VECTOR constant drives the graphic rendering.
            _style_key = "iconic" if image_style == "flat_vector" else image_style
            niche_frag = niche_dict.get(_style_key, niche_dict.get("iconic",
                         f"beautiful {niche_human} themed scene, artistic, vibrant colors"))
        else:
            niche_frag = f"beautiful {niche_human} themed scene, artistic, vibrant colors"

        # Replace every generic puzzle-book reference in the niche fragment
        # with the specific puzzle type so the image reflects the user's choice.
        niche_frag = (
            niche_frag
            .replace(
                "open puzzle book showing a large clear grid page",
                f"open {puzzle_visual} puzzle book with large clear grid",
            )
            .replace(
                "open puzzle book showing a grid page",
                f"open {puzzle_visual} puzzle book",
            )
            .replace(
                "an open puzzle book",
                f"an open {puzzle_visual} puzzle book",
            )
            .replace(
                "open puzzle book",
                f"open {puzzle_visual} puzzle book",
            )
        )

        puzzle_frag = _PUZZLE_TYPE_PROMPTS.get(puzzle_type, "")
        style_mod = _STYLE_MODIFIERS.get(image_style, "")

        # Use style-specific art constant when available
        if image_style in ("scenic", "scenic_group"):
            art = _ART_STYLE_SCENIC
        elif image_style == "puzzle_art":
            art = _ART_STYLE_PUZZLE_ART
        elif image_style == "flat_vector":
            art = _ART_STYLE_FLAT_VECTOR
        else:
            art = _ART_STYLE

        # Leading anchor ties niche + puzzle type together before any other
        # descriptors, giving SDXL maximum signal on both subjects.
        anchor = f"{niche_human} themed {puzzle_label} puzzle book cover, "

        # "no text" tokens MUST appear early — CLIP truncates at 77 tokens
        # and long prompts lose trailing instructions.
        base = (
            f"no text no letters no words, {anchor}{style_mod}{niche_frag}, "
            f"{puzzle_frag}, {art}, "
            "book cover background, high quality, detailed, professional, "
            "4k resolution"
        )
        return base

    # ------------------------------------------------------------------
    # Gradient fallback
    # ------------------------------------------------------------------

    def _create_gradient_image(
        self, width: int, height: int, palette: Dict[str, Any]
    ) -> Image.Image:
        """Create a gradient cover image with the given palette."""
        img = Image.new("RGB", (width, height))
        primary = _hex_to_rgb(palette.get("primary", "#6B7FA8"))
        secondary = _hex_to_rgb(palette.get("secondary", "#3D4E6B"))
        accent = _hex_to_rgb(palette.get("accent", "#A8B4C8"))

        draw = ImageDraw.Draw(img)

        # Top-to-bottom gradient from secondary to primary
        for y in range(height):
            ratio = y / height
            r = int(secondary[0] + (primary[0] - secondary[0]) * ratio)
            g = int(secondary[1] + (primary[1] - secondary[1]) * ratio)
            b = int(secondary[2] + (primary[2] - secondary[2]) * ratio)
            draw.line([(0, y), (width, y)], fill=(r, g, b))

        # Decorative accent band across the lower third
        band_y = int(height * 0.7)
        band_h = int(height * 0.05)
        for y in range(band_y, band_y + band_h):
            opacity = 1.0 - abs((y - band_y) / band_h - 0.5) * 2
            ar = int(accent[0] * opacity + primary[0] * (1 - opacity))
            ag = int(accent[1] * opacity + primary[1] * (1 - opacity))
            ab = int(accent[2] * opacity + primary[2] * (1 - opacity))
            draw.line([(0, y), (width, y)], fill=(ar, ag, ab))

        return img

    def _add_spine_text(
        self,
        img: Image.Image,
        title: str,
        author: str,
        spine_px: int,
        height: int,
        spine_text_scale: float = 1.0,
        spine_title_x: float = 0.0,
        spine_title_y: float = 0.0,
        spine_sub_x: float = 0.0,
        spine_sub_y: float = 0.0,
    ) -> None:
        """Add rotated title (and optional author) text on the spine.

        Canvas: width = height (spine length), height = spine_px (spine width).
        After rotate(90) CCW: canvas-x → spine top-to-bottom.

        When author is provided, title sits in the upper portion (~40% along the
        spine) and author in the lower portion (~72%).  Both can be nudged
        independently via spine_title_x/y and spine_sub_x/y (fractional offsets
        relative to height and spine_px respectively).
        """
        if spine_px < 60:
            return

        back_w = (img.width - spine_px) // 2
        pad = max(8, int(height * 0.025))
        available = height - 2 * pad

        # --- Title font ---
        title_fs = max(8, int(spine_px * 0.40 * spine_text_scale))
        title_font = self._typography.get_font("bold", title_fs)
        _tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        t_bb = _tmp.textbbox((0, 0), title, font=title_font)
        t_w = t_bb[2] - t_bb[0]
        t_h = t_bb[3] - t_bb[1]
        while t_w > available and title_fs > 7:
            title_fs = max(7, int(title_fs * 0.90))
            title_font = self._typography.get_font("bold", title_fs)
            t_bb = _tmp.textbbox((0, 0), title, font=title_font)
            t_w = t_bb[2] - t_bb[0]
            t_h = t_bb[3] - t_bb[1]

        # --- Sub/author font (only if author is provided) ---
        has_sub = bool(author and author.strip())
        sub_font = None
        a_w = a_h = 0
        a_x_base = 0
        if has_sub:
            sub_fs = max(6, int(spine_px * 0.22 * spine_text_scale))
            sub_font = self._typography.get_font("regular", sub_fs)
            a_bb = _tmp.textbbox((0, 0), author, font=sub_font)
            a_w = a_bb[2] - a_bb[0]
            a_h = a_bb[3] - a_bb[1]
            while a_w > available and sub_fs > 6:
                sub_fs = max(6, int(sub_fs * 0.90))
                sub_font = self._typography.get_font("regular", sub_fs)
                a_bb = _tmp.textbbox((0, 0), author, font=sub_font)
                a_w = a_bb[2] - a_bb[0]
                a_h = a_bb[3] - a_bb[1]

        # --- Build spine canvas and draw ---
        canvas = Image.new("RGBA", (height, spine_px), (0, 0, 0, 0))
        cdraw = ImageDraw.Draw(canvas)

        if has_sub:
            # Title in upper portion (~40% along spine), author in lower (~72%)
            t_x_base = max(pad, int(height * 0.40) - t_w // 2)
            a_x_base = max(pad, int(height * 0.72) - a_w // 2)
        else:
            t_x_base = max(pad, (height - t_w) // 2)

        t_x = t_x_base + int(height * spine_title_x)
        t_y = max(0, (spine_px - t_h) // 2) + int(spine_px * spine_title_y)
        cdraw.text((t_x, t_y), title, font=title_font, fill=(255, 255, 255, 220))

        if has_sub:
            a_x = a_x_base + int(height * spine_sub_x)
            a_y = max(0, (spine_px - a_h) // 2) + int(spine_px * spine_sub_y)
            cdraw.text((a_x, a_y), author, font=sub_font, fill=(255, 255, 255, 180))

        rotated = canvas.rotate(90, expand=True)
        rx = max(0, (rotated.width - spine_px) // 2)
        ry = max(0, (rotated.height - height) // 2)
        rotated = rotated.crop((rx, ry, rx + spine_px, ry + height))

        base = img.convert("RGBA")
        base.paste(rotated, (back_w, 0), rotated)
        img.paste(base.convert("RGB"))


# ======================================================================
# Standalone utility: Gumroad square thumbnail
# ======================================================================

def generate_gumroad_thumbnail(
    book_dir: str,
    size: int = 1200,
    trim_size: Optional[Tuple[float, float]] = None,
) -> Optional[str]:
    """Create a square Gumroad thumbnail from the wrap-around cover PNG.

    Extracts the front panel of the cover image and centres it on a
    white square background.  The result is saved as ``thumbnail.jpg``
    in *book_dir* (and copied to ``kdp_upload_ready/`` if present).

    Args:
        book_dir: Path to the book output folder.
        size: Output dimension in pixels (square).  Gumroad requires
            at least 600×600; 1200 gives good quality.
        trim_size: ``(width, height)`` in inches.  If *None*, read
            from ``metadata.json`` (falls back to 8.5×11).

    Returns:
        Path to the saved thumbnail, or *None* if no cover PNG found.
    """
    d = Path(book_dir)

    # Find cover PNG (same logic as _generate_cover_jpg)
    src = None
    cover_pngs = list(d.glob("*_cover.png"))
    if cover_pngs:
        src = cover_pngs[0]
    elif (d / "cover.png").exists():
        src = d / "cover.png"
    if src is None:
        return None

    # Determine trim size
    if trim_size is None:
        meta_file = d / "metadata.json"
        if meta_file.exists():
            import json
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            ts = meta.get("trim_size")
            if ts and len(ts) == 2:
                trim_size = (float(ts[0]), float(ts[1]))
        if trim_size is None:
            trim_size = (8.5, 11.0)

    img = Image.open(str(src))
    total_w, total_h = img.size
    dpi = 300

    # Calculate front panel width (same formula as _calculate_dimensions)
    page_w = int((trim_size[0] + _BLEED) * dpi)

    # Front panel is the rightmost page_w pixels
    front_x = total_w - page_w
    front = img.crop((front_x, 0, total_w, total_h))

    # Centre on a white square
    fw, fh = front.size
    sq = max(fw, fh)
    thumb = Image.new("RGB", (sq, sq), (255, 255, 255))
    thumb.paste(front, ((sq - fw) // 2, (sq - fh) // 2))

    # Resize to target
    if sq != size:
        thumb = thumb.resize((size, size), Image.Resampling.LANCZOS)

    out = d / "thumbnail.jpg"
    thumb.save(str(out), "JPEG", quality=95)

    # Copy to kdp_upload_ready/ if present
    kdp_dir = d / "kdp_upload_ready"
    if kdp_dir.exists():
        import shutil
        shutil.copy2(str(out), str(kdp_dir / "thumbnail.jpg"))

    return str(out)
