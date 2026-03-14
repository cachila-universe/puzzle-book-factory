"""Utility helpers for Puzzle Book Factory."""

import json
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

import yaml


def get_project_root() -> Path:
    """Return the project root path (parent of src/)."""
    return Path(__file__).resolve().parent.parent.parent


def get_config_path(filename: str) -> Path:
    """Return the full path to a config file."""
    return get_project_root() / "config" / filename


def load_config(path: str) -> Any:
    """Load a YAML config file and return its contents."""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(config_path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_settings() -> Dict[str, Any]:
    """Load the main settings.yaml and return as a dict."""
    return load_config(str(get_config_path("settings.yaml")))


def load_niches() -> Dict[str, Any]:
    """Load niches.yaml and return as a dict."""
    return load_config(str(get_config_path("niches.yaml")))


def load_banned_words() -> list:
    """Load banned_words.json and return a flat list of banned words."""
    banned_path = get_config_path("banned_words.json")
    if not banned_path.exists():
        return []
    with open(banned_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    words: list = []
    for key, value in data.items():
        if key.startswith("_"):
            continue
        if isinstance(value, list):
            words.extend([str(w).lower() for w in value])
        elif isinstance(value, dict):
            for sub_value in value.values():
                if isinstance(sub_value, list):
                    words.extend([str(w).lower() for w in sub_value])
    return list(set(words))


def load_palettes() -> Dict[str, Any]:
    """Load palettes.yaml and return as a dict."""
    return load_config(str(get_config_path("palettes.yaml")))


def load_kdp_specs() -> Dict[str, Any]:
    """Load kdp_specs.yaml and return as a dict."""
    return load_config(str(get_config_path("kdp_specs.yaml")))


def sanitize_filename(name: str) -> str:
    """Convert a string to a safe filename."""
    name = name.lower().strip()
    name = re.sub(r"[^\w\s-]", "", name)
    name = re.sub(r"[\s_-]+", "_", name)
    name = re.sub(r"^[-_]+|[-_]+$", "", name)
    return name or "untitled"


def ensure_dir(path: str) -> Path:
    """Create a directory if it does not exist and return the Path."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def generate_unique_id() -> str:
    """Return a short unique ID using the first 8 characters of a UUID4."""
    return str(uuid.uuid4())[:8]


def get_niche_info(niche_key: str) -> Optional[Dict[str, Any]]:
    """Return niche info dict for a given niche key, or None if not found."""
    niches = load_niches()
    for _category, niche_map in niches.items():
        if isinstance(niche_map, dict) and niche_key in niche_map:
            return niche_map[niche_key]
    return None
