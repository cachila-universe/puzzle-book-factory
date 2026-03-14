"""Word list generator – uses Ollama when available, falls back to built-in banks."""

import re
from typing import Dict, List, Optional

import requests


FALLBACK_WORD_BANKS: Dict[str, List[str]] = {
    "gardening": [
        "SOIL", "SEED", "PLANT", "WATER", "SUN", "FLOWER", "GARDEN", "WEED",
        "FERTILIZER", "COMPOST", "MULCH", "PRUNE", "HARVEST", "BLOOM", "ROOT",
        "STEM", "LEAF", "PETAL", "THORN", "BULB", "SPROUT", "VINE", "HEDGE",
        "TOPSOIL", "CLAY", "LOAM", "SPADE", "SHOVEL", "TROWEL", "RAKE", "HOE",
        "WATERING", "IRRIGATION", "GREENHOUSE", "NURSERY", "TRANSPLANT",
        "PERENNIAL", "ANNUAL", "BIENNIAL", "SHRUB", "SAPLING",
    ],
    "fishing": [
        "ROD", "REEL", "BAIT", "HOOK", "LINE", "LURE", "NET", "TACKLE", "CAST",
        "BITE", "CATCH", "RELEASE", "WADER", "BOBBER", "SINKER", "FLY", "TROUT",
        "BASS", "CATFISH", "SALMON", "PIKE", "PERCH", "CRAPPIE", "BLUEGILL",
        "WALLEYE", "LAKE", "RIVER", "STREAM", "POND", "SHORE", "DOCK", "BOAT",
        "KAYAK", "ANCHOR", "COOLER", "BUCKET", "FILLET", "SCALE", "GILL",
    ],
    "camping": [
        "TENT", "CAMPFIRE", "SLEEPING", "BAG", "TRAIL", "HIKE", "NATURE",
        "WOODS", "FOREST", "MOUNTAIN", "CREEK", "LAKE", "WILDLIFE", "BEAR",
        "DEER", "OWL", "EAGLE", "STARS", "MOON", "LANTERN", "FLASHLIGHT",
        "COMPASS", "MAP", "FIRST", "AID", "KINDLING", "LOG", "SMOKE", "ASH",
        "MARSHMALLOW", "SMORES", "GRANOLA", "CANTEEN", "BACKPACK", "TREKKING",
    ],
    "cooking": [
        "SAUTÉ", "BOIL", "SIMMER", "BAKE", "ROAST", "BROIL", "GRILL", "FRY",
        "CHOP", "DICE", "MINCE", "JULIENNE", "MARINADE", "SEASON", "SAUCE",
        "BROTH", "STOCK", "RECIPE", "INGREDIENT", "FLAVOR", "SPICE", "HERB",
        "GARLIC", "ONION", "TOMATO", "PEPPER", "BASIL", "OREGANO", "THYME",
        "PARSLEY", "CILANTRO", "CUMIN", "PAPRIKA", "TURMERIC", "CORIANDER",
        "BUTTER", "OLIVE", "OIL", "FLOUR", "SUGAR", "SALT",
    ],
    "baking": [
        "FLOUR", "SUGAR", "BUTTER", "EGG", "YEAST", "BAKING", "SODA", "POWDER",
        "VANILLA", "CHOCOLATE", "CREAM", "MILK", "GLUTEN", "KNEAD", "DOUGH",
        "PROOF", "RISE", "FOLD", "ROLL", "CUT", "SHAPE", "FROST", "GLAZE",
        "PIPE", "DECORATE", "OVEN", "TEMPERATURE", "TIMER", "RACK", "TRAY",
        "COOKIE", "CAKE", "BREAD", "PIE", "MUFFIN", "SCONE", "CROISSANT",
        "BAGUETTE", "SOURDOUGH", "BRIOCHE", "TART", "QUICHE",
    ],
    "default": [
        "ADVENTURE", "WONDER", "DISCOVER", "EXPLORE", "JOURNEY", "DREAM",
        "INSPIRE", "CREATE", "IMAGINE", "BELIEVE", "ACHIEVE", "SUCCESS",
        "CHALLENGE", "VICTORY", "WISDOM", "KNOWLEDGE", "LEARNING", "GROWTH",
        "CHANGE", "BALANCE", "HARMONY", "PEACE", "JOY", "HAPPY", "SMILE",
        "LAUGH", "SHARE", "CARE", "LOVE", "TRUST", "HOPE", "FAITH",
        "COURAGE", "STRENGTH", "POWER", "ENERGY", "FOCUS", "CLARITY",
        "PURPOSE", "MEANING", "VALUE", "RESPECT", "HONOR", "GRACE",
        "BEAUTY", "LIGHT", "COLOR", "MUSIC", "DANCE", "SONG",
    ],
    "nurses": [
        "PATIENT", "CARE", "MEDICINE", "HOSPITAL", "SCRUBS", "STETHOSCOPE",
        "VITAL", "SIGNS", "PULSE", "BLOOD", "PRESSURE", "TEMPERATURE",
        "CHART", "DIAGNOSIS", "TREATMENT", "RECOVERY", "THERAPY", "WELLNESS",
        "HEALTH", "ANATOMY", "VEIN", "ARTERY", "HEART", "LUNG", "KIDNEY",
        "LIVER", "BONE", "MUSCLE", "TISSUE", "ANTIBIOTICS", "VACCINE",
        "SYRINGE", "BANDAGE", "SUTURE", "SURGICAL", "STERILE", "TRIAGE",
    ],
    "teachers": [
        "LESSON", "CURRICULUM", "CLASSROOM", "STUDENT", "LEARNING", "TEACH",
        "EXPLAIN", "GRADE", "REPORT", "HOMEWORK", "PROJECT", "QUIZ", "TEST",
        "EXAM", "STUDY", "RESEARCH", "SCIENCE", "MATH", "HISTORY", "ENGLISH",
        "ART", "MUSIC", "PHYSICAL", "EDUCATION", "LIBRARY", "READING",
        "WRITING", "SPELLING", "VOCABULARY", "GRAMMAR", "ALGEBRA", "GEOMETRY",
        "BIOLOGY", "CHEMISTRY", "PHYSICS", "GEOGRAPHY", "LITERATURE",
    ],
    "seniors": [
        "MEMORIES", "WISDOM", "FAMILY", "GARDEN", "LEISURE", "HOBBY",
        "TRAVEL", "HISTORY", "STORIES", "FRIENDS", "BRIDGE", "GOLF",
        "WALKING", "SWIMMING", "READING", "COOKING", "KNITTING", "MUSIC",
        "DANCING", "GRANDCHILDREN", "RETIREMENT", "RELAXATION", "PEACE",
        "NATURE", "SUNRISE", "SUNSET", "SEASONS", "AUTUMN", "SPRING",
        "COMFORT", "HOME", "WARMTH", "GENTLE", "CALM", "SERENE",
    ],
    "dog_lovers": [
        "PUPPY", "BREED", "PAWS", "FETCH", "LEASH", "COLLAR", "KENNEL",
        "TRAINING", "OBEDIENCE", "GROOMING", "LABRADOR", "GOLDEN", "RETRIEVER",
        "POODLE", "BULLDOG", "TERRIER", "SHEPHERD", "BEAGLE", "HUSKY",
        "DACHSHUND", "BOXER", "POMERANIAN", "CHIHUAHUA", "DOBERMAN",
        "ROTTWEILER", "DALMATIAN", "SPANIEL", "SETTER", "POINTER", "HOUND",
        "BARK", "WOOF", "TAIL", "SNOUT", "PLAYFUL", "LOYAL", "LOVING",
    ],
    "cat_lovers": [
        "KITTEN", "PURR", "MEOW", "FELINE", "TABBY", "PERSIAN", "SIAMESE",
        "BENGAL", "MAINE", "COON", "RAGDOLL", "SPHYNX", "CALICO", "TORTOISESHELL",
        "WHISKER", "CLAW", "PAW", "FUR", "TAIL", "EARS", "EYES", "NOSE",
        "SCRATCH", "GROOM", "NAP", "HUNT", "POUNCE", "PLAY", "PROWL",
        "CATNIP", "LASER", "YARN", "BASKET", "WINDOW", "PERCH", "LITTER",
    ],
    "christmas": [
        "SANTA", "REINDEER", "RUDOLPH", "SLEIGH", "ELF", "WORKSHOP",
        "CHIMNEY", "STOCKING", "ORNAMENT", "TINSEL", "WREATH", "MISTLETOE",
        "POINSETTIA", "CANDLE", "CAROL", "JINGLE", "BELLS", "FESTIVE",
        "PRESENTS", "GIFTS", "RIBBON", "WRAPPING", "COOKIES", "EGGNOG",
        "GINGERBREAD", "SNOWMAN", "FROSTY", "BLIZZARD", "SNOWFLAKE",
        "NUTCRACKER", "TREE", "LIGHTS", "GARLAND", "ANGEL", "STAR",
    ],
    "halloween": [
        "PUMPKIN", "CARVE", "COSTUME", "CANDY", "TRICK", "TREAT", "GHOST",
        "GOBLIN", "WITCH", "WIZARD", "VAMPIRE", "WEREWOLF", "ZOMBIE",
        "SKELETON", "SKULL", "BONES", "GRAVEYARD", "HAUNTED", "SCARY",
        "SPOOKY", "CREEPY", "SPIDER", "COBWEB", "BAT", "OWL", "CROW",
        "CAULDRON", "POTION", "BROOMSTICK", "MAGIC", "LANTERN", "HORROR",
    ],
    "coffee_lovers": [
        "ESPRESSO", "LATTE", "CAPPUCCINO", "AMERICANO", "MOCHA", "MACCHIATO",
        "CORTADO", "RISTRETTO", "LUNGO", "FLAT", "WHITE", "COLD", "BREW",
        "POUR", "OVER", "FRENCH", "PRESS", "DRIP", "PERCOLATOR", "MOKA",
        "ARABICA", "ROBUSTA", "BLEND", "SINGLE", "ORIGIN", "ROAST",
        "GRIND", "BEANS", "CREMA", "BARISTA", "TAMPER", "PORTAFILTER",
    ],
    "travel": [
        "PASSPORT", "VISA", "ITINERARY", "DESTINATION", "ADVENTURE", "EXPLORE",
        "CULTURE", "CUISINE", "LANDMARK", "MONUMENT", "MUSEUM", "GALLERY",
        "BEACH", "MOUNTAIN", "FOREST", "DESERT", "ISLAND", "JUNGLE",
        "SAFARI", "CRUISE", "FLIGHT", "AIRPORT", "HOTEL", "HOSTEL",
        "BACKPACK", "SUITCASE", "TICKET", "BOOKING", "LANGUAGE", "SOUVENIR",
    ],
    "astronomy": [
        "GALAXY", "NEBULA", "CONSTELLATION", "PLANET", "COMET", "ASTEROID",
        "METEOR", "SUPERNOVA", "BLACKHOLE", "PULSAR", "QUASAR", "ORBIT",
        "GRAVITY", "LIGHT", "YEAR", "PARSEC", "TELESCOPE", "OBSERVATORY",
        "ASTRONOMER", "UNIVERSE", "COSMOS", "MILKY", "WAY", "ANDROMEDA",
        "SOLARSYSTEM", "MERCURY", "VENUS", "MARS", "JUPITER", "SATURN",
        "URANUS", "NEPTUNE", "PLUTO", "MOON", "SUN", "STAR",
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
                "options": {"temperature": 0.7, "num_predict": 512},
            }
            response = requests.post(url, json=payload, timeout=60)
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
