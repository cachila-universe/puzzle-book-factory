"""Word list generator – uses Ollama when available, falls back to built-in banks."""

import logging
import re
from typing import Dict, List, Optional

import requests

_logger = logging.getLogger(__name__)


FALLBACK_WORD_BANKS: Dict[str, List[str]] = {
    # ── Hobbies ──────────────────────────────────────────────────────
    "gardening": [
        "SOIL", "SEED", "PLANT", "WATER", "FLOWER", "GARDEN", "WEED",
        "FERTILIZER", "COMPOST", "MULCH", "PRUNE", "HARVEST", "BLOOM", "ROOT",
        "STEM", "LEAF", "PETAL", "THORN", "BULB", "SPROUT", "VINE", "HEDGE",
        "TOPSOIL", "CLAY", "LOAM", "SPADE", "SHOVEL", "TROWEL", "RAKE", "HOE",
        "WATERING", "IRRIGATION", "GREENHOUSE", "NURSERY", "TRANSPLANT",
        "PERENNIAL", "ANNUAL", "SHRUB", "SAPLING", "ORCHID", "DAHLIA",
        "SUNFLOWER", "MARIGOLD", "LAVENDER", "ROSEMARY", "AZALEA", "TULIP",
        "BONSAI", "TERRACE", "WHEELBARROW", "POTTING", "TRELLIS", "ARBOR",
        "CLOVER", "FERN", "MOSS", "SUCCULENT", "CACTUS", "HEIRLOOM",
        "ORGANIC", "POLLINATOR", "BUTTERFLY", "LADYBUG", "EARTHWORM",
    ],
    "fishing": [
        "ROD", "REEL", "BAIT", "HOOK", "LINE", "LURE", "NET", "TACKLE", "CAST",
        "BITE", "CATCH", "RELEASE", "WADER", "BOBBER", "SINKER", "TROUT",
        "BASS", "CATFISH", "SALMON", "PIKE", "PERCH", "CRAPPIE", "BLUEGILL",
        "WALLEYE", "LAKE", "RIVER", "STREAM", "POND", "SHORE", "DOCK", "BOAT",
        "KAYAK", "ANCHOR", "COOLER", "BUCKET", "FILLET", "SCALE", "GILL",
        "MINNOW", "CRAYFISH", "MUSKIE", "STURGEON", "TUNA", "MARLIN",
        "CHARTER", "SPINNER", "CRANKBAIT", "JIGHEAD", "SWIVEL", "STRINGER",
        "SONAR", "TROLLING", "CHUMMING", "ANGLER", "RIGGING", "FLYLINE",
        "MAYFLY", "NYMPH", "STEELHEAD", "SPAWNING", "CURRENT",
    ],
    "camping": [
        "TENT", "CAMPFIRE", "SLEEPING", "TRAIL", "HIKE", "NATURE",
        "WOODS", "FOREST", "MOUNTAIN", "CREEK", "LAKE", "WILDLIFE", "BEAR",
        "DEER", "EAGLE", "STARS", "MOON", "LANTERN", "FLASHLIGHT",
        "COMPASS", "KINDLING", "SMOKE", "MARSHMALLOW", "GRANOLA",
        "CANTEEN", "BACKPACK", "TREKKING", "BIVOUAC", "HAMMOCK", "FIREWOOD",
        "EMBERS", "PINE", "CEDAR", "BIRCH", "MEADOW", "RIDGE", "VALLEY",
        "SUMMIT", "RAVINE", "CANOE", "PADDLE", "RAPIDS", "WATERFALL",
        "RANGER", "SURVIVAL", "SHELTER", "FLINT", "TINDER", "BINOCULARS",
        "THERMOS", "COOLER", "GRILL", "SUNRISE", "SUNSET", "TWILIGHT",
        "CAMPGROUND", "CABIN", "BONFIRE", "FIRESIDE", "STARGAZING",
    ],
    "hiking": [
        "TRAIL", "SUMMIT", "RIDGE", "VALLEY", "MOUNTAIN", "CANYON", "GORGE",
        "FOOTPATH", "SWITCHBACK", "ELEVATION", "ALTITUDE", "SCRAMBLE",
        "TRAVERSE", "DESCENT", "ASCENT", "CAIRN", "BLAZE", "WAYPOINT",
        "COMPASS", "TOPOGRAPHY", "CONTOUR", "WATERSHED", "TREELINE",
        "MEADOW", "ALPINE", "TUNDRA", "GLACIER", "MORAINE", "CLIFF",
        "LEDGE", "BOULDER", "SCREE", "TALUS", "SADDLE", "PEAK", "PLATEAU",
        "BOOTS", "GAITERS", "TREKKING", "POLES", "BACKPACK", "HYDRATION",
        "HEADLAMP", "SHELTER", "BIVOUAC", "WILDERNESS", "PANORAMA",
        "OVERLOOK", "VISTA", "RAVINE", "CREEK", "WATERFALL", "RAPIDS",
        "WILDLIFE", "FALCON", "MARMOT", "LYNX", "IBEX", "CHAMOIS",
    ],
    "birdwatching": [
        "ROBIN", "CARDINAL", "BLUEJAY", "FINCH", "SPARROW", "WREN", "WARBLER",
        "HERON", "EGRET", "OSPREY", "FALCON", "HAWK", "EAGLE", "OWL",
        "PELICAN", "FLAMINGO", "CRANE", "STORK", "HUMMINGBIRD", "KINGFISHER",
        "WOODPECKER", "SWALLOW", "ORIOLE", "TANAGER", "CHICKADEE", "NUTHATCH",
        "BINOCULARS", "SCOPE", "FIELD", "GUIDE", "PLUMAGE", "FEATHER",
        "MIGRATION", "HABITAT", "NESTING", "ROOSTING", "FORAGING", "PERCHING",
        "WINGSPAN", "TALON", "BEAK", "CREST", "BREAST", "THROAT",
        "SONGBIRD", "RAPTOR", "SHOREBIRD", "WATERFOWL", "AVIARY",
        "ORNITHOLOGY", "FLEDGLING", "CLUTCH", "BROOD", "COLONY",
    ],
    "cooking": [
        "SAUTE", "BOIL", "SIMMER", "BAKE", "ROAST", "BROIL", "GRILL", "FRY",
        "CHOP", "DICE", "MINCE", "JULIENNE", "MARINADE", "SEASON", "SAUCE",
        "BROTH", "STOCK", "RECIPE", "INGREDIENT", "FLAVOR", "SPICE", "HERB",
        "GARLIC", "ONION", "TOMATO", "PEPPER", "BASIL", "OREGANO", "THYME",
        "PARSLEY", "CILANTRO", "CUMIN", "PAPRIKA", "TURMERIC", "CORIANDER",
        "BUTTER", "OLIVE", "FLOUR", "SUGAR", "SALT", "UMAMI", "FENNEL",
        "SAFFRON", "CARDAMOM", "CINNAMON", "NUTMEG", "ALLSPICE", "CLOVE",
        "POACH", "BRAISE", "DEGLAZE", "REDUCE", "EMULSIFY", "BLANCH",
        "CARAMELIZE", "FLAMBE", "ZEST", "PUREE", "WHISK", "SEAR",
    ],
    "baking": [
        "FLOUR", "SUGAR", "BUTTER", "YEAST", "BAKING", "SODA", "POWDER",
        "VANILLA", "CHOCOLATE", "CREAM", "MILK", "GLUTEN", "KNEAD", "DOUGH",
        "PROOF", "RISE", "FOLD", "ROLL", "SHAPE", "FROST", "GLAZE",
        "PIPE", "DECORATE", "OVEN", "TEMPERATURE", "TIMER", "RACK", "TRAY",
        "COOKIE", "CAKE", "BREAD", "MUFFIN", "SCONE", "CROISSANT",
        "BAGUETTE", "SOURDOUGH", "BRIOCHE", "TART", "QUICHE", "MERINGUE",
        "FONDANT", "GANACHE", "CUSTARD", "MOUSSE", "TRUFFLE", "PRALINE",
        "MACARON", "ECLAIR", "STRUDEL", "TURNOVER", "PUFF", "PASTRY",
        "SPRINGFORM", "RAMEKIN", "SPATULA", "ROLLING", "SIFTER", "BENCH",
    ],
    "knitting": [
        "YARN", "NEEDLE", "STITCH", "PURL", "CAST", "BIND", "GAUGE",
        "PATTERN", "CABLE", "RIBBING", "STOCKINETTE", "GARTER", "MOSS",
        "SEED", "BOBBLE", "LACE", "INTARSIA", "FAIRISLE", "COLORWORK",
        "WORSTED", "FINGERING", "BULKY", "MERINO", "ALPACA", "CASHMERE",
        "MOHAIR", "BAMBOO", "COTTON", "SILK", "ACRYLIC", "SKEIN", "HANK",
        "BOBBIN", "BLOCKING", "SWATCH", "TENSION", "FROGGING", "TINKING",
        "CARDIGAN", "PULLOVER", "SCARF", "SHAWL", "MITTEN", "SOCK",
        "BEANIE", "COWL", "BLANKET", "SLEEVE", "RAGLAN", "SEAMING",
    ],
    "crocheting": [
        "HOOK", "YARN", "CHAIN", "SLIP", "SINGLE", "DOUBLE", "TREBLE",
        "BOBBLE", "POPCORN", "CLUSTER", "SHELL", "PICOT", "GRANNY",
        "SQUARE", "MOTIF", "ROUND", "GAUGE", "TENSION", "BLOCKING",
        "AMIGURUMI", "DOILY", "AFGHAN", "BLANKET", "SCARF", "SHAWL",
        "BEANIE", "COASTER", "BASKET", "PILLOW", "CUSHION", "GARLAND",
        "WORSTED", "FINGERING", "BULKY", "COTTON", "ACRYLIC", "MERINO",
        "PATTERN", "STITCH", "MARKER", "TAPESTRY", "NEEDLE", "WEAVE",
        "FRINGE", "TASSEL", "BORDER", "EDGING", "JOINING", "FROGGING",
    ],
    "photography": [
        "CAMERA", "LENS", "SHUTTER", "APERTURE", "EXPOSURE", "FOCUS",
        "BOKEH", "DEPTH", "FIELD", "TRIPOD", "FLASH", "FILTER", "MACRO",
        "PORTRAIT", "LANDSCAPE", "WILDLIFE", "STREET", "CANDID", "GOLDEN",
        "HOUR", "SHADOW", "CONTRAST", "SATURATION", "HIGHLIGHT", "DYNAMIC",
        "RANGE", "HISTOGRAM", "RESOLUTION", "MEGAPIXEL", "SENSOR", "PRIME",
        "ZOOM", "TELEPHOTO", "FISHEYE", "PANORAMA", "TIMELAPSE", "BURST",
        "BRACKET", "COMPOSITION", "THIRDS", "LEADING", "LINES", "SYMMETRY",
        "FRAMING", "SILHOUETTE", "REFLECTION", "VIGNETTE", "GRAIN", "LIGHT",
    ],
    "painting": [
        "CANVAS", "BRUSH", "PALETTE", "EASEL", "ACRYLIC", "WATERCOLOR",
        "GOUACHE", "TEMPERA", "FRESCO", "PIGMENT", "GESSO", "MEDIUM",
        "VARNISH", "TURPENTINE", "LINSEED", "STIPPLE", "GRADIENT", "WASH",
        "GLAZE", "IMPASTO", "BLENDING", "LAYERING", "TEXTURE", "STROKE",
        "COMPOSITION", "PERSPECTIVE", "VANISHING", "HORIZON", "FOREGROUND",
        "BACKGROUND", "SHADOW", "HIGHLIGHT", "CONTRAST", "TONE", "VALUE",
        "CHIAROSCURO", "ABSTRACT", "REALISM", "LANDSCAPE", "PORTRAIT",
        "STILL", "LIFE", "MURAL", "PLEIN", "STUDIO", "GALLERY", "FRAME",
    ],
    "woodworking": [
        "CHISEL", "PLANE", "JOINTER", "ROUTER", "LATHE", "BANDSAW",
        "TABLESAW", "MITER", "JIGSAW", "SANDER", "CLAMP", "VISE",
        "DOVETAIL", "MORTISE", "TENON", "DADO", "RABBET", "BISCUIT",
        "DOWEL", "GRAIN", "HARDWOOD", "SOFTWOOD", "PLYWOOD", "VENEER",
        "WALNUT", "CHERRY", "MAPLE", "MAHOGANY", "HICKORY", "BIRCH",
        "CEDAR", "TEAK", "FINISH", "STAIN", "VARNISH", "LACQUER",
        "SHELLAC", "SANDPAPER", "GRIT", "MEASURE", "SQUARE", "LEVEL",
        "DRAWER", "CABINET", "SHELF", "TABLE", "CHAIR", "BENCH", "BOX",
    ],
    "quilting": [
        "FABRIC", "THREAD", "PATCHWORK", "BLOCK", "SQUARE", "TRIANGLE",
        "DIAMOND", "HEXAGON", "STRIP", "BORDER", "SASHING", "BINDING",
        "BATTING", "BACKING", "APPLIQUE", "PIECING", "QUILTING", "STIPPLE",
        "FEATHER", "STITCH", "BOBBIN", "PRESSER", "ROTARY", "CUTTER",
        "RULER", "TEMPLATE", "SEAM", "PRESS", "IRON", "BASTING",
        "SAMPLER", "CHARM", "JELLY", "LAYER", "FAT", "QUARTER",
        "CATHEDRAL", "WINDOW", "WEDDING", "RING", "STAR", "PINWHEEL",
        "SUNFLOWER", "COMPASS", "BEAR", "CLAW", "TUMBLER", "DRUNKARD",
    ],
    "scrapbooking": [
        "ALBUM", "LAYOUT", "PAPER", "CARDSTOCK", "VELLUM", "STICKER",
        "EMBELLISHMENT", "RIBBON", "BUTTON", "BRAD", "EYELET", "DIE",
        "STAMP", "INKPAD", "PUNCH", "BORDER", "CORNER", "FRAME",
        "PHOTO", "JOURNAL", "CAPTION", "TITLE", "THEME", "COLOR",
        "PATTERN", "TEXTURE", "LAYER", "DIMENSION", "CHIPBOARD",
        "WASHI", "TAPE", "ADHESIVE", "GLITTER", "SEQUIN", "CHARM",
        "VINTAGE", "HERITAGE", "MEMORY", "KEEPSAKE", "TREASURE",
        "COLLAGE", "MONTAGE", "CROP", "TRIM", "EMBOSS", "DEBOSS",
    ],
    # ── Professions ──────────────────────────────────────────────────
    "nurses": [
        "PATIENT", "CARE", "MEDICINE", "HOSPITAL", "SCRUBS", "STETHOSCOPE",
        "VITAL", "SIGNS", "PULSE", "BLOOD", "PRESSURE", "TEMPERATURE",
        "CHART", "DIAGNOSIS", "TREATMENT", "RECOVERY", "THERAPY", "WELLNESS",
        "HEALTH", "ANATOMY", "VEIN", "ARTERY", "HEART", "LUNG", "KIDNEY",
        "LIVER", "BONE", "MUSCLE", "TISSUE", "ANTIBIOTICS", "VACCINE",
        "SYRINGE", "BANDAGE", "SUTURE", "SURGICAL", "STERILE", "TRIAGE",
        "CLINIC", "PHARMACY", "DOSAGE", "INFUSION", "CATHETER", "MONITOR",
        "OXYGEN", "DEFIBRILLATOR", "STRETCHER", "GURNEY", "WARD",
        "EMERGENCY", "INTENSIVE", "ROTATION", "CHARTING", "COMPASSION",
    ],
    "teachers": [
        "LESSON", "CURRICULUM", "CLASSROOM", "STUDENT", "LEARNING", "TEACH",
        "EXPLAIN", "GRADE", "REPORT", "HOMEWORK", "PROJECT", "QUIZ", "TEST",
        "EXAM", "STUDY", "RESEARCH", "SCIENCE", "MATH", "HISTORY", "ENGLISH",
        "MUSIC", "EDUCATION", "LIBRARY", "READING", "WRITING",
        "SPELLING", "VOCABULARY", "GRAMMAR", "ALGEBRA", "GEOMETRY",
        "BIOLOGY", "CHEMISTRY", "PHYSICS", "GEOGRAPHY", "LITERATURE",
        "SYLLABUS", "LECTURE", "SEMINAR", "TUTORIAL", "FEEDBACK",
        "ASSESSMENT", "RUBRIC", "DIPLOMA", "DEGREE", "MENTOR",
        "RECESS", "ASSEMBLY", "PRINCIPAL", "CAFETERIA", "TEXTBOOK",
    ],
    "firefighters": [
        "ENGINE", "LADDER", "PUMPER", "TANKER", "RESCUE", "STATION",
        "ALARM", "DISPATCH", "SIREN", "HYDRANT", "HOSE", "NOZZLE",
        "HELMET", "TURNOUT", "BUNKER", "BOOTS", "GLOVES", "MASK",
        "OXYGEN", "TANK", "AXE", "HALLIGAN", "PIKE", "POLE",
        "BACKDRAFT", "FLASHOVER", "EMBER", "INFERNO", "BLAZE", "SMOKE",
        "ARSON", "INCIDENT", "COMMAND", "CHIEF", "CAPTAIN", "LIEUTENANT",
        "PROBATIONARY", "VOLUNTEER", "MUTUAL", "HAZMAT", "DECON",
        "VENTILATE", "OVERHAUL", "SALVAGE", "SEARCH", "EXTRACT",
        "COURAGE", "BRAVERY", "TEAMWORK", "DRILL", "TRAINING",
    ],
    "truck_drivers": [
        "HIGHWAY", "INTERSTATE", "FREEWAY", "DIESEL", "ENGINE", "TRAILER",
        "FLATBED", "TANKER", "REEFER", "SLEEPER", "FIFTH", "WHEEL",
        "BRAKES", "CLUTCH", "GEARBOX", "TURBO", "MIRROR", "DASHBOARD",
        "MILEAGE", "ODOMETER", "LOGBOOK", "MANIFEST", "FREIGHT", "CARGO",
        "DISPATCH", "TERMINAL", "DEPOT", "LOADING", "DOCK", "WEIGH",
        "STATION", "CONVOY", "TRUCKER", "HAUL", "ROUTE", "DETOUR",
        "JUNCTION", "OVERPASS", "TOLLWAY", "RUMBLE", "STRIP", "JAKE",
        "BRAKE", "KINGPIN", "MUDFLAP", "CHROME", "GRILLE", "HORN",
    ],
    "doctors": [
        "DIAGNOSIS", "PROGNOSIS", "SYMPTOM", "TREATMENT", "SURGERY",
        "PRESCRIPTION", "STETHOSCOPE", "SCALPEL", "ANATOMY", "PHYSIOLOGY",
        "PATHOLOGY", "RADIOLOGY", "ONCOLOGY", "CARDIOLOGY", "NEUROLOGY",
        "ORTHOPEDIC", "PEDIATRIC", "GERIATRIC", "OBSTETRIC", "DERMATOLOGY",
        "OPHTHALMOLOGY", "UROLOGY", "GASTRIC", "PULMONARY", "ENDOCRINE",
        "RESIDENCY", "FELLOWSHIP", "ROUNDS", "CONSULT", "REFERRAL",
        "CLINIC", "HOSPITAL", "WARD", "OPERATING", "RECOVERY", "TRIAGE",
        "BIOPSY", "IMAGING", "ULTRASOUND", "FRACTURE", "SUTURE", "GRAFT",
        "VACCINE", "ANTIBIOTIC", "THERAPY", "REHAB", "VITALS", "CHART",
    ],
    "veterinarians": [
        "ANIMAL", "CLINIC", "EXAMINE", "VACCINE", "SPAY", "NEUTER",
        "SURGERY", "ANESTHESIA", "STETHOSCOPE", "MICROCHIP", "PARASITE",
        "HEARTWORM", "FELINE", "CANINE", "EQUINE", "AVIAN", "EXOTIC",
        "REPTILE", "MAMMAL", "PUPPY", "KITTEN", "FOAL", "GROOMING",
        "DENTAL", "CHECKUP", "NUTRITION", "DIET", "WEIGHT", "BEHAVIOR",
        "TRAINING", "LEASH", "COLLAR", "CARRIER", "CAGE", "KENNEL",
        "SHELTER", "RESCUE", "ADOPT", "FOSTER", "BREED", "PEDIGREE",
        "BLOODWORK", "XRAY", "ULTRASOUND", "BIOPSY", "SUTURE", "HEALING",
    ],
    "chefs": [
        "KITCHEN", "BRIGADE", "MISE", "PLACE", "STATION", "PLATING",
        "GARNISH", "DEGLAZE", "EMULSIFY", "REDUCTION", "CONSOMME",
        "BECHAMEL", "VELOUTE", "HOLLANDAISE", "ROUX", "STOCK",
        "BRAISE", "CONFIT", "FLAMBÉ", "POACH", "BLANCH", "SEAR",
        "JULIENNE", "BRUNOISE", "CHIFFONADE", "MANDOLINE", "TASTING",
        "MENU", "COURSE", "APPETIZER", "ENTREE", "DESSERT", "AMUSE",
        "BOUCHE", "SOUS", "CHEF", "PASTRY", "SAUCIER", "GRILL",
        "SAUTE", "GARDE", "MANGER", "COMMIS", "PREP", "SERVICE",
        "PALATE", "AROMA", "UMAMI", "INFUSION",
    ],
    "librarians": [
        "CATALOG", "DEWEY", "DECIMAL", "FICTION", "NONFICTION", "REFERENCE",
        "PERIODICAL", "JOURNAL", "ARCHIVE", "MANUSCRIPT", "FOLIO",
        "VOLUME", "EDITION", "SHELF", "STACK", "CIRCULATION", "CHECKOUT",
        "RENEWAL", "OVERDUE", "RESERVE", "INTERLIBRARY", "LOAN",
        "DATABASE", "INDEX", "ABSTRACT", "BIBLIOGRAPHY", "CITATION",
        "AUTHOR", "PUBLISHER", "GENRE", "SERIES", "ANTHOLOGY", "MEMOIR",
        "BIOGRAPHY", "ALMANAC", "ATLAS", "ENCYCLOPEDIA", "THESAURUS",
        "MICROFILM", "DIGITIZE", "LITERACY", "STORYTIME", "BOOKMARK",
        "SPINE", "COVER", "BINDING", "PAPERBACK", "HARDCOVER",
    ],
    "mechanics": [
        "ENGINE", "CYLINDER", "PISTON", "CRANKSHAFT", "CAMSHAFT", "VALVE",
        "GASKET", "MANIFOLD", "CARBURETOR", "INJECTOR", "SPARK", "PLUG",
        "ALTERNATOR", "STARTER", "BATTERY", "RADIATOR", "THERMOSTAT",
        "COOLANT", "ANTIFREEZE", "TRANSMISSION", "CLUTCH", "AXLE",
        "DIFFERENTIAL", "DRIVESHAFT", "BEARING", "BUSHING", "CALIPER",
        "ROTOR", "BRAKE", "STRUT", "SHOCK", "SPRING", "SWAY",
        "ALIGNMENT", "TORQUE", "WRENCH", "SOCKET", "RATCHET", "JACK",
        "LIFT", "DIAGNOSTIC", "SCANNER", "VOLTAGE", "COMPRESSION",
        "EXHAUST", "MUFFLER", "CATALYTIC", "TIMING", "BELT",
    ],
    "pilots": [
        "COCKPIT", "THROTTLE", "RUDDER", "AILERON", "ELEVATOR", "FLAP",
        "FUSELAGE", "NACELLE", "PROPELLER", "TURBINE", "ALTITUDE",
        "AIRSPEED", "HEADING", "BEARING", "COMPASS", "GYROSCOPE",
        "ALTIMETER", "TRANSPONDER", "RADAR", "BEACON", "RUNWAY",
        "TAXIWAY", "APPROACH", "DESCENT", "CLIMB", "CRUISE", "STALL",
        "TURBULENCE", "WINDSHEAR", "CROSSWIND", "TAILWIND", "CEILING",
        "VISIBILITY", "CLEARANCE", "VECTOR", "ROGER", "MAYDAY",
        "CHECKLIST", "PREFLIGHT", "HANGAR", "AVIONICS", "NAVIGATION",
        "WAYPOINT", "SQUAWK", "CALLSIGN", "CONTROL", "TOWER", "GROUND",
    ],
    # ── Demographics ─────────────────────────────────────────────────
    "seniors": [
        "MEMORIES", "WISDOM", "FAMILY", "GARDEN", "LEISURE", "HOBBY",
        "TRAVEL", "HISTORY", "STORIES", "FRIENDS", "BRIDGE", "GOLF",
        "WALKING", "SWIMMING", "READING", "COOKING", "KNITTING", "MUSIC",
        "DANCING", "GRANDCHILDREN", "RETIREMENT", "RELAXATION", "PEACE",
        "NATURE", "SUNRISE", "SUNSET", "SEASONS", "AUTUMN", "SPRING",
        "COMFORT", "HOME", "WARMTH", "GENTLE", "CALM", "SERENE",
        "HERITAGE", "LEGACY", "BINGO", "PUZZLE", "CROSSWORD", "CLASSIC",
        "VINTAGE", "ANTIQUE", "NOSTALGIA", "TRADITION", "COMMUNITY",
        "NEIGHBOR", "CHURCH", "VOLUNTEER", "GRATITUDE", "BLESSING",
    ],
    "large_print_adults": [
        "LEISURE", "RELAXATION", "COMFORT", "READING", "PUZZLE", "GAME",
        "CHALLENGE", "BRAIN", "MEMORY", "FOCUS", "CLARITY", "CALM",
        "ENJOY", "HOBBY", "PASTIME", "ACTIVITY", "ENTERTAIN", "DELIGHT",
        "PLEASANT", "PEACEFUL", "CHEERFUL", "BRIGHT", "CLEAR", "SIMPLE",
        "CLASSIC", "TIMELESS", "ELEGANT", "GENTLE", "SOOTHING", "REFRESH",
        "INSPIRE", "WONDER", "DISCOVER", "EXPLORE", "LEARN", "GROW",
        "CONNECT", "SHARE", "CELEBRATE", "TREASURE", "CHERISH", "SAVOR",
        "GRATEFUL", "THANKFUL", "BLESSED", "JOYFUL", "CONTENT", "SERENE",
    ],
    "retirees": [
        "RETIREMENT", "FREEDOM", "LEISURE", "TRAVEL", "CRUISE", "GOLF",
        "GARDEN", "FISHING", "PAINTING", "READING", "VOLUNTEER", "HOBBY",
        "GRANDCHILD", "MEMORIES", "LEGACY", "WISDOM", "ADVENTURE",
        "RELAXATION", "SUNSHINE", "BEACH", "COTTAGE", "PORCH", "SWING",
        "BRUNCH", "STROLL", "VINEYARD", "MUSEUM", "THEATER", "CONCERT",
        "BRIDGE", "CHESS", "PUZZLE", "MEMOIR", "JOURNAL", "POTTERY",
        "YOGA", "WALKING", "SWIMMING", "CYCLING", "BIRDWATCHING",
        "WOODWORKING", "COOKING", "BAKING", "QUILTING", "PHOTOGRAPHY",
        "COMMUNITY", "FRIENDSHIP", "GRATITUDE", "BLESSING", "PEACE",
    ],
    "new_moms": [
        "BABY", "NEWBORN", "INFANT", "TODDLER", "NURSERY", "CRADLE",
        "CRIB", "BASSINET", "SWADDLE", "BOTTLE", "DIAPER", "PACIFIER",
        "TEETHING", "LULLABY", "STROLLER", "CARRIER", "ONESIE", "BIB",
        "RATTLE", "MOBILE", "BLANKET", "BURP", "FEEDING", "NURSING",
        "MILESTONE", "CRAWLING", "WALKING", "BABBLE", "GIGGLE", "SMILE",
        "CUDDLE", "SNUGGLE", "BEDTIME", "NAPPING", "BATHTIME", "PLAYTIME",
        "MOTHER", "PARENT", "BONDING", "LOVE", "GENTLE", "TENDER",
        "PRECIOUS", "TINY", "ADORABLE", "BLESSING", "MIRACLE", "JOY",
    ],
    # ── Interests ────────────────────────────────────────────────────
    "dog_lovers": [
        "PUPPY", "BREED", "PAWS", "FETCH", "LEASH", "COLLAR", "KENNEL",
        "TRAINING", "OBEDIENCE", "GROOMING", "LABRADOR", "GOLDEN", "RETRIEVER",
        "POODLE", "BULLDOG", "TERRIER", "SHEPHERD", "BEAGLE", "HUSKY",
        "DACHSHUND", "BOXER", "POMERANIAN", "CHIHUAHUA", "DOBERMAN",
        "ROTTWEILER", "DALMATIAN", "SPANIEL", "SETTER", "POINTER", "HOUND",
        "BARK", "WOOF", "TAIL", "SNOUT", "PLAYFUL", "LOYAL", "LOVING",
        "TREAT", "KIBBLE", "CHEW", "BONE", "SQUEAKY", "FRISBEE",
        "AGILITY", "RALLY", "HERDING", "TRACKING", "THERAPY", "SERVICE",
        "SHELTER", "RESCUE", "ADOPT", "FOSTER", "MUTT", "PUREBRED",
    ],
    "cat_lovers": [
        "KITTEN", "PURR", "MEOW", "FELINE", "TABBY", "PERSIAN", "SIAMESE",
        "BENGAL", "RAGDOLL", "SPHYNX", "CALICO", "TORTOISESHELL",
        "WHISKER", "CLAW", "PAW", "FUR", "TAIL", "EARS", "EYES",
        "SCRATCH", "GROOM", "NAP", "HUNT", "POUNCE", "PLAY", "PROWL",
        "CATNIP", "LASER", "YARN", "BASKET", "WINDOW", "PERCH", "LITTER",
        "ABYSSINIAN", "BURMESE", "CHARTREUX", "MANX", "BIRMAN", "TONKINESE",
        "SCRATCHER", "TOWER", "TUNNEL", "FEATHER", "TREAT", "KIBBLE",
        "HARNESS", "CARRIER", "SHELTER", "RESCUE", "ADOPT", "FOSTER",
    ],
    "horse_lovers": [
        "STALLION", "MARE", "FOAL", "GELDING", "FILLY", "COLT", "MUSTANG",
        "THOROUGHBRED", "ARABIAN", "QUARTER", "APPALOOSA", "CLYDESDALE",
        "FRIESIAN", "MORGAN", "PALOMINO", "PINTO", "SADDLE", "BRIDLE",
        "REINS", "STIRRUP", "HALTER", "GIRTH", "BLANKET", "HOOF", "MANE",
        "TAIL", "GALLOP", "TROT", "CANTER", "WALK", "JUMP", "DRESSAGE",
        "BARREL", "RACING", "RODEO", "STABLE", "PADDOCK", "PASTURE",
        "CORRAL", "ARENA", "FARRIER", "HORSESHOE", "GROOMING", "CURRY",
        "EQUESTRIAN", "RIDER", "TRAIL", "WESTERN", "ENGLISH", "LUNGE",
    ],
    "coffee_lovers": [
        "ESPRESSO", "LATTE", "CAPPUCCINO", "AMERICANO", "MOCHA", "MACCHIATO",
        "CORTADO", "RISTRETTO", "LUNGO", "AFFOGATO", "COLD", "BREW",
        "POUR", "OVER", "FRENCH", "PRESS", "DRIP", "PERCOLATOR", "MOKA",
        "ARABICA", "ROBUSTA", "BLEND", "SINGLE", "ORIGIN", "ROAST",
        "GRIND", "BEANS", "CREMA", "BARISTA", "TAMPER", "PORTAFILTER",
        "AEROPRESS", "CHEMEX", "SIPHON", "TURKISH", "CUPPING", "ACIDITY",
        "BODY", "AROMA", "FLAVOR", "CHOCOLATE", "CARAMEL", "FRUITY",
        "NUTTY", "FLORAL", "EARTHY", "ETHIOPIA", "COLOMBIA", "SUMATRA",
    ],
    "wine_lovers": [
        "VINEYARD", "WINERY", "CELLAR", "BARREL", "VINTAGE", "ESTATE",
        "TERROIR", "HARVEST", "CRUSH", "FERMENT", "BOTTLE", "CORK",
        "DECANTER", "SOMMELIER", "TASTING", "AROMA", "BOUQUET", "PALATE",
        "TANNIN", "ACIDITY", "BODY", "FINISH", "LEGS", "SWIRL",
        "CABERNET", "MERLOT", "PINOT", "NOIR", "CHARDONNAY", "RIESLING",
        "SAUVIGNON", "BLANC", "SHIRAZ", "MALBEC", "ZINFANDEL", "TEMPRANILLO",
        "PROSECCO", "CHAMPAGNE", "ROSE", "PORT", "SHERRY", "MADEIRA",
        "BORDEAUX", "BURGUNDY", "NAPA", "TUSCANY", "RIOJA", "CHABLIS",
    ],
    "travel": [
        "PASSPORT", "VISA", "ITINERARY", "DESTINATION", "ADVENTURE", "EXPLORE",
        "CULTURE", "CUISINE", "LANDMARK", "MONUMENT", "MUSEUM", "GALLERY",
        "BEACH", "MOUNTAIN", "FOREST", "DESERT", "ISLAND", "JUNGLE",
        "SAFARI", "CRUISE", "FLIGHT", "AIRPORT", "HOTEL", "HOSTEL",
        "BACKPACK", "SUITCASE", "TICKET", "BOOKING", "LANGUAGE", "SOUVENIR",
        "TEMPLE", "CATHEDRAL", "BAZAAR", "MARKET", "HARBOR", "LIGHTHOUSE",
        "GONDOLA", "SAFARI", "TREKKING", "SNORKEL", "KAYAK", "ZIPLINE",
        "CURRENCY", "CUSTOMS", "BOARDING", "LAYOVER", "EXCURSION",
        "WANDERLUST", "NOMAD", "JOURNEY", "VOYAGE", "EXPEDITION",
    ],
    "astronomy": [
        "GALAXY", "NEBULA", "CONSTELLATION", "PLANET", "COMET", "ASTEROID",
        "METEOR", "SUPERNOVA", "PULSAR", "QUASAR", "ORBIT",
        "GRAVITY", "PARSEC", "TELESCOPE", "OBSERVATORY",
        "ASTRONOMER", "UNIVERSE", "COSMOS", "ANDROMEDA",
        "MERCURY", "VENUS", "MARS", "JUPITER", "SATURN",
        "URANUS", "NEPTUNE", "PLUTO", "MOON", "STAR", "ECLIPSE",
        "EQUINOX", "SOLSTICE", "ZENITH", "NADIR", "APOGEE", "PERIGEE",
        "AURORA", "CORONA", "PROMINENCE", "SUNSPOT", "CHROMOSPHERE",
        "DWARF", "GIANT", "BINARY", "CLUSTER", "REDSHIFT", "SPECTRUM",
        "HUBBLE", "KEPLER", "VOYAGER", "PHOTON", "PLASMA", "FUSION",
    ],
    "ocean_lovers": [
        "OCEAN", "WAVE", "TIDE", "CURRENT", "REEF", "CORAL", "ATOLL",
        "LAGOON", "ABYSS", "TRENCH", "SHELF", "COAST", "SHORE", "COVE",
        "HARBOR", "MARINA", "JETTY", "PIER", "LIGHTHOUSE", "BEACON",
        "DOLPHIN", "WHALE", "SHARK", "TURTLE", "OCTOPUS", "SEAHORSE",
        "JELLYFISH", "STARFISH", "URCHIN", "CLAM", "OYSTER", "MUSSEL",
        "KELP", "SEAWEED", "PLANKTON", "BARNACLE", "LOBSTER", "CRAB",
        "SNORKEL", "SCUBA", "DIVING", "SURFING", "KAYAK", "SAILING",
        "ANCHOR", "BUOY", "COMPASS", "NAUTICAL", "MARITIME", "HORIZON",
    ],
    "mountain_lovers": [
        "SUMMIT", "PEAK", "RIDGE", "VALLEY", "CANYON", "GORGE", "CLIFF",
        "GLACIER", "MORAINE", "ALPINE", "TREELINE", "TUNDRA", "MEADOW",
        "RAVINE", "PASS", "SADDLE", "BASIN", "CREST", "PLATEAU",
        "EVEREST", "DENALI", "RAINIER", "MATTERHORN", "FUJI", "KILIMANJARO",
        "ANDES", "ROCKIES", "ALPS", "HIMALAYAS", "SIERRA", "CASCADES",
        "AVALANCHE", "BLIZZARD", "SNOWFIELD", "CREVASSE", "RAPPEL",
        "BELAY", "CARABINER", "HARNESS", "PITON", "CRAMPON", "ICEAXE",
        "ALTITUDE", "ELEVATION", "EXPEDITION", "ASCENT", "DESCENT",
        "SCRAMBLE", "BOULDER", "SCREE", "TALUS", "SWITCHBACK",
    ],
    "beach_lovers": [
        "SAND", "SURF", "WAVE", "TIDE", "SHELL", "DUNE", "PALM",
        "COCONUT", "HAMMOCK", "UMBRELLA", "TOWEL", "SUNSCREEN", "LOUNGE",
        "BOARDWALK", "PIER", "JETTY", "LIGHTHOUSE", "LIFEGUARD", "FLOAT",
        "SNORKEL", "BOOGIE", "BOARD", "SANDCASTLE", "DRIFTWOOD", "SEAGULL",
        "PELICAN", "CONCH", "STARFISH", "CORAL", "LAGOON", "COVE",
        "ISLAND", "TROPICAL", "PARADISE", "SUNSET", "HORIZON", "BREEZE",
        "SALTWATER", "FOAM", "RIPPLE", "CURRENT", "INLET", "ESTUARY",
        "MANGROVE", "KAYAK", "PADDLE", "VOLLEYBALL", "BONFIRE", "COAST",
    ],
    "music_lovers": [
        "MELODY", "HARMONY", "RHYTHM", "TEMPO", "BEAT", "CHORD", "NOTE",
        "OCTAVE", "SCALE", "MINOR", "MAJOR", "SHARP", "FLAT", "REST",
        "TREBLE", "CLEF", "BASS", "SOPRANO", "ALTO", "TENOR", "BARITONE",
        "GUITAR", "PIANO", "VIOLIN", "DRUMS", "TRUMPET", "SAXOPHONE",
        "FLUTE", "CELLO", "HARP", "UKULELE", "BANJO", "HARMONICA",
        "ORCHESTRA", "BAND", "CHOIR", "ENSEMBLE", "SOLO", "DUET",
        "CONCERT", "RECITAL", "ENCORE", "OVERTURE", "SYMPHONY", "SONATA",
        "BALLAD", "VERSE", "CHORUS", "BRIDGE", "REFRAIN", "LYRIC",
    ],
    "yoga": [
        "ASANA", "VINYASA", "HATHA", "ASHTANGA", "KUNDALINI", "BIKRAM",
        "RESTORATIVE", "YIN", "FLOW", "SEQUENCE", "WARRIOR", "TRIANGLE",
        "TREE", "PLANK", "COBRA", "DOWNWARD", "LOTUS", "PIGEON",
        "BRIDGE", "HEADSTAND", "SHOULDER", "CHILD", "CORPSE", "SAVASANA",
        "PRANAYAMA", "BREATH", "INHALE", "EXHALE", "MEDITATION", "MANTRA",
        "CHAKRA", "NAMASTE", "MINDFUL", "PRESENT", "BALANCE", "STRENGTH",
        "FLEXIBILITY", "ALIGNMENT", "CORE", "STRETCH", "BOLSTER", "BLOCK",
        "STRAP", "STUDIO", "RETREAT", "PRACTICE", "GROUNDING", "CENTER",
    ],
    "meditation": [
        "MINDFUL", "BREATH", "PRESENT", "AWARENESS", "FOCUS", "CALM",
        "PEACE", "STILLNESS", "SILENCE", "SERENITY", "TRANQUIL", "CENTER",
        "GROUND", "ANCHOR", "MANTRA", "CHANT", "CHAKRA", "ENERGY",
        "HEALING", "RESTORE", "RENEW", "RELEASE", "SURRENDER", "ACCEPT",
        "GRATITUDE", "COMPASSION", "KINDNESS", "INSIGHT", "WISDOM",
        "CLARITY", "INTENTION", "SACRED", "GENTLE", "SOFT", "SLOW",
        "DEEP", "BODY", "SCAN", "OBSERVE", "NOTICE", "LISTEN", "FEEL",
        "RETREAT", "SANCTUARY", "REFUGE", "CUSHION", "INCENSE", "CANDLE",
    ],
    "sports_fans": [
        "TOUCHDOWN", "HOMERUN", "SLAM", "DUNK", "GOAL", "SCORE", "POINT",
        "QUARTER", "INNING", "PERIOD", "OVERTIME", "PLAYOFF", "CHAMPION",
        "TROPHY", "MEDAL", "LEAGUE", "DIVISION", "CONFERENCE", "SEASON",
        "DRAFT", "ROSTER", "COACH", "REFEREE", "UMPIRE", "PENALTY",
        "FOUL", "ASSIST", "REBOUND", "TACKLE", "INTERCEPTION", "FUMBLE",
        "STRIKEOUT", "PITCH", "SERVE", "VOLLEY", "SPRINT", "RELAY",
        "MARATHON", "HURDLE", "JAVELIN", "DISCUS", "STADIUM", "ARENA",
        "BENCH", "DUGOUT", "HALFTIME", "KICKOFF", "TIPOFF", "JERSEY",
    ],
    # ── Seasonal ─────────────────────────────────────────────────────
    "christmas": [
        "SANTA", "REINDEER", "RUDOLPH", "SLEIGH", "WORKSHOP",
        "CHIMNEY", "STOCKING", "ORNAMENT", "TINSEL", "WREATH", "MISTLETOE",
        "POINSETTIA", "CANDLE", "CAROL", "JINGLE", "BELLS", "FESTIVE",
        "PRESENTS", "GIFTS", "RIBBON", "WRAPPING", "COOKIES", "EGGNOG",
        "GINGERBREAD", "SNOWMAN", "FROSTY", "BLIZZARD", "SNOWFLAKE",
        "NUTCRACKER", "TREE", "LIGHTS", "GARLAND", "ANGEL", "STAR",
        "ADVENT", "MANGER", "NATIVITY", "HOLLY", "EVERGREEN", "PINE",
        "CIDER", "PEPPERMINT", "CINNAMON", "FIREPLACE", "MANTLE",
        "TOBOGGAN", "SKATING", "MITTENS", "SCARF", "CARRIAGE",
    ],
    "halloween": [
        "PUMPKIN", "CARVE", "COSTUME", "CANDY", "TRICK", "TREAT", "GHOST",
        "GOBLIN", "WITCH", "WIZARD", "VAMPIRE", "WEREWOLF", "ZOMBIE",
        "SKELETON", "SKULL", "BONES", "GRAVEYARD", "HAUNTED", "SCARY",
        "SPOOKY", "CREEPY", "SPIDER", "COBWEB", "BAT", "CROW",
        "CAULDRON", "POTION", "BROOMSTICK", "MAGIC", "LANTERN", "HORROR",
        "PHANTOM", "MUMMY", "GHOUL", "POLTERGEIST", "CRYPT", "COFFIN",
        "GARGOYLE", "SHADOW", "MIDNIGHT", "MOONLIGHT", "EERIE", "SINISTER",
        "COBBLESTONE", "RAVEN", "SCARECROW", "HARVEST", "HAYRIDE", "MAZE",
    ],
    "valentines_day": [
        "HEART", "LOVE", "CUPID", "ARROW", "ROMANCE", "ROSES", "BOUQUET",
        "CHOCOLATE", "CANDY", "SWEETHEART", "DARLING", "BELOVED", "ADORE",
        "CHERISH", "DEVOTION", "PASSION", "EMBRACE", "KISS", "HUG",
        "DATE", "DINNER", "CANDLELIGHT", "SERENADE", "POEM", "LETTER",
        "CARD", "GIFT", "JEWELRY", "DIAMOND", "RING", "PEARL", "LOCKET",
        "PERFUME", "FLOWER", "TULIP", "DAISY", "ORCHID", "LILY",
        "CHARM", "BLUSH", "VELVET", "SATIN", "LACE", "RIBBON",
        "FOREVER", "PROMISE", "TREASURE", "DELIGHT", "SPARKLE",
    ],
    "summer": [
        "SUNSHINE", "BEACH", "OCEAN", "POOL", "SWIM", "DIVE", "SPLASH",
        "SURFING", "SANDCASTLE", "SUNSCREEN", "UMBRELLA", "TOWEL",
        "BARBECUE", "PICNIC", "LEMONADE", "WATERMELON", "POPSICLE",
        "FIREWORKS", "CARNIVAL", "FESTIVAL", "CAMPFIRE", "HAMMOCK",
        "KAYAK", "CANOE", "SAILING", "FISHING", "HIKING", "BIKING",
        "FIREFLY", "CRICKET", "DRAGONFLY", "BUTTERFLY", "SUNFLOWER",
        "GARDEN", "HARVEST", "ORCHARD", "MEADOW", "BREEZE", "TWILIGHT",
        "BONFIRE", "STARGAZING", "CAMPING", "ROADTRIP", "VACATION",
    ],
    "spring": [
        "BLOOM", "BLOSSOM", "FLOWER", "TULIP", "DAFFODIL", "CROCUS",
        "HYACINTH", "IRIS", "LILAC", "PEONY", "AZALEA", "MAGNOLIA",
        "ROBIN", "NEST", "HATCH", "CHIRP", "SONGBIRD", "BUTTERFLY",
        "CATERPILLAR", "LADYBUG", "HONEYBEE", "POLLINATE", "GARDEN",
        "SEED", "SPROUT", "SHOOT", "GREEN", "RENEWAL", "REFRESH",
        "RAIN", "SHOWER", "PUDDLE", "RAINBOW", "BREEZE", "SUNSHINE",
        "EQUINOX", "THAW", "DEWDROP", "PASTURE", "MEADOW", "CLOVER",
        "PICNIC", "KITE", "SWING", "FROLIC", "EASTER", "BONNET",
    ],
    "thanksgiving": [
        "TURKEY", "STUFFING", "GRAVY", "CRANBERRY", "MASHED", "POTATO",
        "PUMPKIN", "PECAN", "APPLE", "FEAST", "HARVEST", "CORNUCOPIA",
        "PILGRIM", "MAYFLOWER", "PLYMOUTH", "GRATITUDE", "THANKFUL",
        "BLESSING", "FAMILY", "GATHERING", "TRADITION", "DINNER",
        "PRAYER", "GRACE", "ABUNDANCE", "BOUNTY", "AUTUMN", "LEAVES",
        "GOURD", "SQUASH", "CIDER", "HAYRIDE", "SCARECROW", "MAIZE",
        "BREAD", "BUTTER", "CASSEROLE", "DESSERT", "DRUMSTICK",
        "WISHBONE", "PLATTER", "NAPKIN", "CENTERPIECE", "CANDLE",
    ],
    "easter": [
        "BUNNY", "EGGS", "BASKET", "HUNT", "SPRING", "LILY", "CROSS",
        "CHURCH", "SUNRISE", "SERVICE", "BONNET", "PARADE", "PASTEL",
        "CHICK", "LAMB", "DAFFODIL", "TULIP", "CROCUS", "GARDEN",
        "CHOCOLATE", "CANDY", "JELLY", "BEAN", "PEEPS", "CARROT",
        "DECORATE", "DYE", "PAINT", "STICKER", "GLITTER", "RIBBON",
        "FAMILY", "BRUNCH", "DINNER", "PRAYER", "FAITH", "HOPE",
        "RENEWAL", "RESURRECTION", "BLOSSOM", "BLOOM", "BUTTERFLY",
        "MEADOW", "SUNSHINE", "RAINBOW", "CELEBRATION", "JOY",
    ],
    # ── Travel ───────────────────────────────────────────────────────
    "rv_travelers": [
        "MOTORHOME", "CAMPER", "TRAILER", "FIFTH", "WHEEL", "HOOKUP",
        "CAMPGROUND", "BOONDOCK", "DRYCAMP", "GENERATOR", "SOLAR",
        "BATTERY", "INVERTER", "PROPANE", "AWNING", "SLIDEOUT", "LEVELING",
        "HITCH", "TOWING", "DUMPING", "FRESHWATER", "GRAYWATER",
        "BLACKWATER", "FURNACE", "FRIDGE", "DINETTE", "BUNK", "STORAGE",
        "HIGHWAY", "INTERSTATE", "SCENIC", "BYWAY", "NATIONAL", "PARK",
        "RESERVOIR", "CANYON", "DESERT", "PRAIRIE", "REDWOOD", "MESA",
        "ROADSIDE", "OVERLOOK", "VISTA", "PULLOVER", "REST", "STOP",
    ],
    "road_trip": [
        "HIGHWAY", "INTERSTATE", "FREEWAY", "ROUTE", "SCENIC", "BYWAY",
        "DETOUR", "JUNCTION", "OVERPASS", "TUNNEL", "BRIDGE", "MILE",
        "MARKER", "ROADSIDE", "DINER", "MOTEL", "GAS", "STATION",
        "ATLAS", "COMPASS", "NAVIGATE", "ADVENTURE", "EXPLORE", "WANDER",
        "DISCOVER", "LANDMARK", "MONUMENT", "CANYON", "DESERT", "PRAIRIE",
        "MOUNTAIN", "VALLEY", "COAST", "SHORE", "BORDER", "STATE",
        "LICENSE", "PLATE", "COOLER", "SNACK", "PLAYLIST", "SUNROOF",
        "CONVERTIBLE", "CRUISING", "SUNSET", "SUNRISE", "HORIZON",
    ],
    "cruise_lovers": [
        "SHIP", "VESSEL", "LINER", "CABIN", "SUITE", "BALCONY", "DECK",
        "PORT", "STARBOARD", "BOW", "STERN", "BRIDGE", "CAPTAIN",
        "ANCHOR", "HARBOR", "DOCK", "EMBARK", "DISEMBARK", "TENDER",
        "EXCURSION", "ISLAND", "TROPICAL", "CARIBBEAN", "ATLANTIC",
        "PACIFIC", "MEDITERRANEAN", "FJORD", "GLACIER", "REEF",
        "BUFFET", "DINING", "POOL", "SPA", "CASINO", "THEATER",
        "LOUNGE", "PROMENADE", "LIDO", "GALLEY", "PORTHOLE", "MUSTER",
        "VOYAGE", "ITINERARY", "DESTINATION", "NAUTICAL", "SUNRISE",
    ],
    "backpackers": [
        "BACKPACK", "HOSTEL", "TREK", "TRAIL", "SUMMIT", "VALLEY",
        "BORDER", "CROSSING", "VISA", "PASSPORT", "CURRENCY", "EXCHANGE",
        "BUDGET", "ADVENTURE", "EXPLORE", "WANDER", "DISCOVER", "LOCAL",
        "CULTURE", "CUISINE", "MARKET", "BAZAAR", "TEMPLE", "RUINS",
        "WATERFALL", "JUNGLE", "DESERT", "COAST", "ISLAND", "VOLCANO",
        "GEAR", "BOOTS", "POLES", "TENT", "SLEEPING", "HAMMOCK",
        "FILTER", "HEADLAMP", "COMPASS", "ALTITUDE", "ELEVATION",
        "SCENIC", "PANORAMA", "VISTA", "SUNSET", "CAMPFIRE", "FREEDOM",
    ],
    # ── Default fallback ─────────────────────────────────────────────
    "default": [
        "ADVENTURE", "WONDER", "DISCOVER", "EXPLORE", "JOURNEY", "DREAM",
        "INSPIRE", "CREATE", "IMAGINE", "BELIEVE", "ACHIEVE", "SUCCESS",
        "CHALLENGE", "VICTORY", "WISDOM", "KNOWLEDGE", "LEARNING", "GROWTH",
        "CHANGE", "BALANCE", "HARMONY", "PEACE", "JOY", "HAPPY", "SMILE",
        "LAUGH", "SHARE", "CARE", "LOVE", "TRUST", "HOPE", "FAITH",
        "COURAGE", "STRENGTH", "POWER", "ENERGY", "FOCUS", "CLARITY",
        "PURPOSE", "MEANING", "VALUE", "RESPECT", "HONOR", "GRACE",
        "BEAUTY", "LIGHT", "COLOR", "MUSIC", "DANCE", "SONG",
        "NATURE", "GARDEN", "FOREST", "RIVER", "OCEAN", "MOUNTAIN",
        "BREEZE", "SUNRISE", "SUNSET", "TWILIGHT", "RAINBOW", "BLOSSOM",
    ],
}


class WordListGenerator:
    """Generates themed word lists using Ollama or built-in fallback banks."""

    def __init__(
        self,
        banned_words: Optional[List[str]] = None,
        ollama_host: str = "http://localhost:11434",
        model: str = "llama3",
    ) -> None:
        self.banned_words = set(w.lower() for w in (banned_words or []))
        self.ollama_host = ollama_host.rstrip("/")
        self.model = model
        self._session = requests.Session()
        # Fallback tracking — set after generate() completes
        self.used_fallback: bool = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, niche: str, count: int = 50) -> List[str]:
        """Return a themed, filtered list of uppercase words.

        Tries Ollama first; falls back to built-in word banks.
        """
        prompt = (
            f"Generate a list of {count} single words related to the theme '{niche}'. "
            "Return ONLY the words, one per line, no numbers, no punctuation, no explanations. "
            "Words should be 3-15 letters, common English words appropriate for all ages."
        )
        raw_words = self._call_ollama(prompt)
        if raw_words:
            filtered = self._filter_words(raw_words)
            if len(filtered) >= max(5, count // 4):
                return filtered[:count]

        self.used_fallback = True
        return self._get_fallback_words(niche, count)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _call_ollama(self, prompt: str) -> Optional[List[str]]:
        """Call Ollama generate API; return list of words or None on failure."""
        try:
            url = f"{self.ollama_host}/api/generate"
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.7, "num_predict": 1024},
            }
            response = self._session.post(url, json=payload, timeout=60)
            response.raise_for_status()
            data = response.json()
            text = data.get("response", "")
            return self._parse_word_lines(text)
        except Exception:
            return None

    def _parse_word_lines(self, text: str) -> List[str]:
        """Parse line-separated words from Ollama response."""
        words = []
        for line in text.splitlines():
            line = line.strip()
            # Remove leading list markers like "1.", "-", "*"
            line = re.sub(r"^[\d]+[.)]\s*", "", line)
            line = re.sub(r"^[-*•]\s*", "", line)
            word = re.sub(r"[^A-Za-z]", "", line)
            if word:
                words.append(word.upper())
        return words

    def _filter_words(self, words: List[str]) -> List[str]:
        """Remove banned words, non-alpha, and words outside length bounds."""
        seen: set = set()
        result = []
        for word in words:
            clean = re.sub(r"[^A-Za-z]", "", word).upper()
            if self._is_safe_word(clean) and clean not in seen:
                seen.add(clean)
                result.append(clean)
        return result

    def _get_fallback_words(self, niche: str, count: int) -> List[str]:
        """Return words from built-in word banks for the given niche."""
        niche_lower = niche.lower().replace(" ", "_")
        words = FALLBACK_WORD_BANKS.get(niche_lower, FALLBACK_WORD_BANKS["default"])

        # Supplement with default words if the bank is too small
        if len(words) < count:
            extra = [
                w for w in FALLBACK_WORD_BANKS["default"]
                if w not in words
            ]
            words = words + extra

        filtered = self._filter_words(words)
        return filtered[:count]

    def _is_safe_word(self, word: str) -> bool:
        """Return True if word is alpha-only, 3-15 chars, and not banned."""
        if not word.isalpha():
            return False
        if not (3 <= len(word) <= 15):
            return False
        if word.lower() in self.banned_words:
            return False
        return True
