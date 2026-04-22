"""Cover generation for Puzzle Book Factory."""
from .generator import CoverGenerator, IMAGE_STYLES, IMAGE_STYLE_LABELS, COVER_LAYOUTS, COVER_LAYOUT_LABELS, generate_gumroad_thumbnail
from .recommender import CoverRecommender
from .typography import Typography
from . import identity

__all__ = [
    "CoverGenerator", "CoverRecommender", "Typography", "identity",
    "IMAGE_STYLES", "IMAGE_STYLE_LABELS", "COVER_LAYOUTS", "COVER_LAYOUT_LABELS",
    "generate_gumroad_thumbnail",
]
