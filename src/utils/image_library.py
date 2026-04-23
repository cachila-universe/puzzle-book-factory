"""Image Library — central storage for reusable SDXL cover art.

Images are stored under ``output/image_library/{niche}/`` with a sidecar
JSON file containing metadata (niche, style, date, prompt, etc.).

Usage::

    from src.utils.image_library import ImageLibrary

    lib = ImageLibrary()
    entry = lib.save(pil_image, niche="nurses", image_style="iconic",
                     puzzle_type="word_search", prompt="...")
    # entry == {"id": "abc123", "niche": "nurses", "path": "...", ...}

    images = lib.list_images(niche="nurses")
    lib.delete(image_id)
"""

from __future__ import annotations

import datetime
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

from .helpers import get_project_root, load_settings


def _library_root() -> Path:
    settings = load_settings()
    base = settings.get("output", {}).get("base_dir", "output")
    return get_project_root() / base / "image_library"


class ImageLibrary:
    """Manage reusable SDXL images organised by niche."""

    def __init__(self, root: Optional[Path] = None) -> None:
        self._root = root or _library_root()
        self._root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------

    def save(
        self,
        image: Image.Image,
        niche: str,
        image_style: str = "iconic",
        puzzle_type: str = "",
        prompt: str = "",
        source: str = "sdxl",
    ) -> Dict[str, Any]:
        """Save a PIL Image to the library. Returns the metadata dict."""
        niche_dir = self._root / niche
        niche_dir.mkdir(parents=True, exist_ok=True)

        short_id = uuid.uuid4().hex[:8]
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        basename = f"{niche}_{ts}_{short_id}"

        img_path = niche_dir / f"{basename}.png"
        meta_path = niche_dir / f"{basename}.json"

        image.save(str(img_path), "PNG")

        meta: Dict[str, Any] = {
            "id": short_id,
            "niche": niche,
            "image_style": image_style,
            "puzzle_type": puzzle_type,
            "prompt": prompt,
            "source": source,
            "created_at": datetime.datetime.now().isoformat(),
            "filename": img_path.name,
        }
        meta_path.write_text(json.dumps(meta, indent=2))
        return meta

    # ------------------------------------------------------------------
    # List / Filter
    # ------------------------------------------------------------------

    def list_niches(self) -> List[str]:
        """Return sorted list of niche names that have images."""
        if not self._root.exists():
            return []
        return sorted(
            d.name for d in self._root.iterdir()
            if d.is_dir() and any(d.glob("*.png"))
        )

    def list_images(
        self,
        niche: Optional[str] = None,
        image_style: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return metadata dicts for matching images, newest first."""
        results: List[Dict[str, Any]] = []
        dirs = [self._root / niche] if niche else self._niche_dirs()
        for d in dirs:
            if not d.exists():
                continue
            for meta_file in sorted(d.glob("*.json"), reverse=True):
                try:
                    meta = json.loads(meta_file.read_text())
                except (json.JSONDecodeError, OSError):
                    continue
                if image_style and meta.get("image_style") != image_style:
                    continue
                # Ensure the image file still exists
                img_file = d / meta.get("filename", "")
                if not img_file.exists():
                    continue
                meta["path"] = str(img_file)
                meta["niche_dir"] = d.name
                results.append(meta)
        results.sort(key=lambda m: m.get("created_at", ""), reverse=True)
        return results

    def get_image(self, image_id: str) -> Optional[Dict[str, Any]]:
        """Look up a single image by its short ID."""
        for d in self._niche_dirs():
            for meta_file in d.glob("*.json"):
                try:
                    meta = json.loads(meta_file.read_text())
                except (json.JSONDecodeError, OSError):
                    continue
                if meta.get("id") == image_id:
                    img_file = d / meta.get("filename", "")
                    if img_file.exists():
                        meta["path"] = str(img_file)
                        return meta
        return None

    def load_pil(self, image_id: str) -> Optional[Image.Image]:
        """Load and return a PIL Image by its short ID."""
        entry = self.get_image(image_id)
        if entry and Path(entry["path"]).exists():
            return Image.open(entry["path"]).convert("RGB")
        return None

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    def delete(self, image_id: str) -> bool:
        """Delete an image and its sidecar by ID. Returns True if found."""
        for d in self._niche_dirs():
            for meta_file in d.glob("*.json"):
                try:
                    meta = json.loads(meta_file.read_text())
                except (json.JSONDecodeError, OSError):
                    continue
                if meta.get("id") == image_id:
                    img_file = d / meta.get("filename", "")
                    if img_file.exists():
                        img_file.unlink()
                    meta_file.unlink()
                    # Remove empty niche dir
                    if not any(d.glob("*.png")):
                        try:
                            d.rmdir()
                        except OSError:
                            pass
                    return True
        return False

    # ------------------------------------------------------------------
    # Import (user-supplied images)
    # ------------------------------------------------------------------

    def import_image(
        self,
        file_path: str,
        niche: str,
        image_style: str = "custom",
    ) -> Dict[str, Any]:
        """Import an external image file into the library."""
        img = Image.open(file_path).convert("RGB")
        return self.save(
            img, niche=niche, image_style=image_style,
            source="import",
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _niche_dirs(self) -> List[Path]:
        if not self._root.exists():
            return []
        return [d for d in sorted(self._root.iterdir()) if d.is_dir()]

    def count(self, niche: Optional[str] = None) -> int:
        """Quick image count without loading metadata."""
        if niche:
            d = self._root / niche
            return len(list(d.glob("*.png"))) if d.exists() else 0
        return sum(
            len(list(d.glob("*.png")))
            for d in self._niche_dirs()
        )
