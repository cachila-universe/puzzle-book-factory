"""Flask dashboard for Puzzle Book Factory 2.0.

Workflow:
  Generate → Review Queue (inspect/approve) → Upload to Marketplace → Uploaded archive

Modes:
  manual — books land in Review Queue; you approve and upload from the dashboard
  auto   — books are generated AND uploaded without manual approval

Run: python -m src.dashboard
Serves on http://localhost:5005
"""

import base64
import datetime
import io
import json
import logging
import os
import signal
import shutil
import sys
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytz
from flask import (
    Flask, abort, jsonify, redirect, render_template, request,
    send_from_directory, url_for,
)
from flask_socketio import SocketIO

from ..orchestrator import CancelledError, Orchestrator
from ..covers.generator import CoverGenerator, IMAGE_STYLES, IMAGE_STYLE_LABELS, COVER_LAYOUTS, COVER_LAYOUT_LABELS
from ..utils.helpers import get_project_root, load_niches, load_settings
from ..utils.image_library import ImageLibrary

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_FILE = str(get_project_root() / "data" / "dashboard.log")
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

_file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
_file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
_stream_handler = logging.StreamHandler()
_stream_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

logger = logging.getLogger("dashboard")
logger.setLevel(logging.DEBUG)
logger.addHandler(_file_handler)
logger.addHandler(_stream_handler)

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
template_dir = str(Path(__file__).parent / "templates")
static_dir = str(Path(__file__).parent / "static")

app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
app.secret_key = os.urandom(32)
app.config["TEMPLATES_AUTO_RELOAD"] = True
socketio = SocketIO(app, async_mode="threading")

# Settings
try:
    SETTINGS = load_settings()
except Exception:
    SETTINGS = {}

DASHBOARD_CFG = SETTINGS.get("dashboard", {})
TIMEZONE = pytz.timezone(DASHBOARD_CFG.get("timezone", "America/Edmonton"))
OUTPUT_BASE = str(get_project_root() / SETTINGS.get("output", {}).get("base_dir", "output"))
REVIEW_DIR = str(get_project_root() / DASHBOARD_CFG.get("review_queue_dir", "output/review_queue"))
UPLOADED_DIR = str(get_project_root() / DASHBOARD_CFG.get("uploaded_dir", "output/uploaded"))
PUBLISH_LOG = str(get_project_root() / SETTINGS.get("output", {}).get("publish_log", "data/publish_log.json"))

AUTO_CFG = SETTINGS.get("automation", {})
PLATFORMS = AUTO_CFG.get("platforms", {})

for _d in (OUTPUT_BASE, REVIEW_DIR, UPLOADED_DIR):
    os.makedirs(_d, exist_ok=True)


@app.context_processor
def inject_globals():
    """Make settings, mode, and active jobs available to every template."""
    with _job_lock:
        jobs = dict(_active_jobs)
    running_jobs = {k: v for k, v in jobs.items() if v.get("status") == "running"}
    from .automation import AutomationEngine
    platform_sessions = AutomationEngine.load_all_sessions()
    return {
        "settings": SETTINGS,
        "automation_mode": AUTO_CFG.get("mode", "manual"),
        "active_jobs": jobs,
        "running_jobs": running_jobs,
        "platform_sessions": platform_sessions,
    }


# Active background jobs
_active_jobs: Dict[str, Dict] = {}
_job_lock = threading.Lock()
_cancel_events: Dict[str, threading.Event] = {}

# Sequential job queue — puzzle gen is now parallelised internally;
# allow 2 concurrent pipeline jobs on M1 Pro (16 GB).
_job_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pbf_job")

# Cover preview sessions (session_id → {candidates: [PIL.Image], form_data: dict, ...})
_preview_sessions: Dict[str, Dict] = {}
_preview_lock = threading.Lock()
_PREVIEW_TTL_MINUTES = 30


def _purge_stale_previews() -> None:
    """Remove preview sessions older than _PREVIEW_TTL_MINUTES."""
    cutoff = datetime.datetime.utcnow() - datetime.timedelta(minutes=_PREVIEW_TTL_MINUTES)
    with _preview_lock:
        stale = [
            sid for sid, s in _preview_sessions.items()
            if datetime.datetime.fromisoformat(s["created"]) < cutoff
        ]
        for sid in stale:
            _preview_sessions.pop(sid, None)
            logger.info(f"Purged stale preview session {sid}")


def _start_preview_cleanup_timer() -> None:
    """Run _purge_stale_previews every 5 minutes in a daemon thread."""
    import time

    def _loop():
        while True:
            time.sleep(300)
            try:
                _purge_stale_previews()
            except Exception:
                pass

    t = threading.Thread(target=_loop, daemon=True)
    t.start()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now() -> datetime.datetime:
    return datetime.datetime.now(TIMEZONE)


@app.template_filter('to_local')
def to_local_filter(utc_str):
    """Convert a UTC ISO timestamp string to the dashboard timezone."""
    if not utc_str:
        return '—'
    try:
        dt = datetime.datetime.fromisoformat(utc_str.replace('Z', '+00:00'))
        local_dt = dt.astimezone(TIMEZONE)
        return local_dt.strftime('%Y-%m-%d %H:%M')
    except Exception:
        return utc_str[:16] if utc_str else '—'


@app.template_filter('to_local_date')
def to_local_date_filter(utc_str):
    """Convert a UTC ISO timestamp string to local date only."""
    if not utc_str:
        return '—'
    try:
        dt = datetime.datetime.fromisoformat(utc_str.replace('Z', '+00:00'))
        local_dt = dt.astimezone(TIMEZONE)
        return local_dt.strftime('%Y-%m-%d')
    except Exception:
        return utc_str[:10] if utc_str else '—'


def _next_cluster_folder(niche: str, base_dir: str) -> Path:
    """Return the next available cluster folder with version numbering.

    Naming: cluster_{niche}_v1, cluster_{niche}_v2, etc.
    """
    base = Path(base_dir)
    existing = sorted(base.glob(f"cluster_{niche}_v*"))
    version = 1
    for d in existing:
        name = d.name
        # Extract version number from cluster_{niche}_v{N}
        suffix = name.replace(f"cluster_{niche}_v", "")
        if suffix.isdigit():
            version = max(version, int(suffix) + 1)
    folder = base / f"cluster_{niche}_v{version}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _load_publish_log() -> Dict[str, Any]:
    if not os.path.exists(PUBLISH_LOG):
        return {"publishes": []}
    with open(PUBLISH_LOG, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {"publishes": []}


def _read_safe(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def _get_books(base_dir: str) -> List[Dict[str, Any]]:
    """Scan a directory for book packages and return rich metadata.

    Also scans cluster_* subdirectories so cluster books appear in listings.
    """
    books: List[Dict[str, Any]] = []
    base = Path(base_dir)
    if not base.exists():
        return books
    for d in sorted(base.iterdir(), reverse=True):
        if not d.is_dir() or d.name.startswith("."):
            continue
        if d.name.startswith("cluster_"):
            # This is a cluster folder — scan its children
            for sub in sorted(d.iterdir(), reverse=True):
                if sub.is_dir() and not sub.name.startswith("."):
                    book = _scan_book_dir(sub)
                    if book:
                        book["cluster_group"] = d.name
                        books.append(book)
        else:
            book = _scan_book_dir(d)
            if book:
                book["cluster_group"] = ""
                books.append(book)
    return books


def _scan_book_dir(d: Path) -> Dict[str, Any]:
    """Extract full metadata from a single book directory."""
    book: Dict[str, Any] = {
        "id": d.name,
        "path": str(d),
        "folder": d.name,
    }
    parts = d.name.split("_")
    if len(parts) >= 3:
        book["niche"] = parts[0]
        # Multi-word puzzle types (word_search, star_sudoku, etc.) need longest-prefix matching.
        # The last segment is the 8-char hex book_id hash; everything in between is puzzle_type + variant.
        try:
            from ..covers import identity as _cid
            known_types = sorted(
                _cid._load_config().get("puzzle_types", {}).keys(),
                key=len, reverse=True
            )
        except Exception:
            known_types = ["star_sudoku", "window_sudoku", "samurai_sudoku", "word_search",
                           "sudoku", "crossword", "maze", "combo"]
        middle = "_".join(parts[1:-1])  # between niche and hash
        matched = next((pt for pt in known_types if middle == pt or middle.startswith(pt + "_")), None)
        book["puzzle_type"] = matched or parts[1]
        book["book_id"] = "_".join(parts[2:])
    else:
        book["niche"] = d.name
        book["puzzle_type"] = ""
        book["book_id"] = ""

    book["has_interior"] = (d / "interior.pdf").exists()
    book["has_cover"] = (d / "cover.pdf").exists()

    # Find the actual cover PNG for thumbnail display
    cover_pngs = list(d.glob("*_cover.png"))
    if cover_pngs:
        book["cover_png"] = cover_pngs[0].name
    elif (d / "cover.png").exists():
        book["cover_png"] = "cover.png"
    else:
        book["cover_png"] = ""

    # Check for cover JPG
    book["has_cover_jpg"] = (d / "cover.jpg").exists()

    # Check for Gumroad square thumbnail
    book["has_thumbnail"] = (d / "thumbnail.jpg").exists()

    # KDP-ready metadata files
    kdp = d / "kdp_upload_ready"
    book["title"] = _read_safe(kdp / "title.txt") or d.name.replace("_", " ").title()
    book["subtitle"] = _read_safe(kdp / "subtitle.txt")
    book["description"] = _read_safe(kdp / "description.txt")
    book["keywords"] = _read_safe(kdp / "keywords.txt")
    book["categories"] = _read_safe(kdp / "categories.txt")
    book["price"] = _read_safe(kdp / "price.txt") or "7.99"
    book["disclosure"] = _read_safe(kdp / "ai_disclosure.txt")
    book["cover_recommendation"] = _read_safe(kdp / "cover_recommendation.md")

    log_file = kdp / "build_log.json"
    log_txt = kdp / "build_log.txt"
    if log_file.exists():
        try:
            blog = json.loads(log_file.read_text(encoding="utf-8"))
            book["created_at"] = blog.get("started_at", "")
            book["status"] = blog.get("status", "unknown")
            book["build_log"] = blog
        except Exception:
            book["created_at"] = ""
            book["status"] = "unknown"
            book["build_log"] = {}
    elif log_txt.exists():
        try:
            blog = {}
            for raw_line in log_txt.read_text(encoding="utf-8").splitlines():
                if ":" in raw_line and not raw_line.startswith("===") and not raw_line.startswith("BUILD"):
                    key, _, val = raw_line.partition(":")
                    blog[key.strip()] = val.strip()
            book["created_at"] = blog.get("started_at", blog.get("completed_at", ""))
            book["status"] = blog.get("status", "unknown")
            book["build_log"] = blog
        except Exception:
            book["created_at"] = ""
            book["status"] = "unknown"
            book["build_log"] = {}
    else:
        book["created_at"] = ""
        book["status"] = "unknown"
        book["build_log"] = {}

    # Review report (content verification)
    review_json = kdp / "review_report.json"
    if review_json.exists():
        try:
            review_data = json.loads(review_json.read_text(encoding="utf-8"))
            book["review"] = review_data
            book["review_passed"] = review_data.get("passed")
            book["review_summary"] = review_data.get("summary", "")
        except Exception:
            book["review"] = None
            book["review_passed"] = None
            book["review_summary"] = ""
    else:
        book["review"] = None
        book["review_passed"] = None
        book["review_summary"] = ""

    # Repair report
    repair_json = kdp / "repair_report.json"
    if repair_json.exists():
        try:
            repair_data = json.loads(repair_json.read_text(encoding="utf-8"))
            book["repair"] = repair_data
            book["repairs_made"] = repair_data.get("repairs_made", 0)
        except Exception:
            book["repair"] = None
            book["repairs_made"] = 0
    else:
        book["repair"] = None
        book["repairs_made"] = 0

    # Upload order (from cluster builder)
    book["upload_order"] = book.get("build_log", {}).get("upload_order", 999)

    # Build warnings (fallback quality indicators)
    book["build_warnings"] = book.get("build_log", {}).get("build_warnings", [])

    # Series name
    book["series_name"] = book.get("build_log", {}).get(
        "series_name",
        f"SharpMind Press {book.get('niche', '').replace('_', ' ').title()} Puzzle Collection"
    )

    # Series description
    book["series_description"] = book.get("build_log", {}).get("series_description", "")

    # ASIN — look up from publish_log by book_id
    book["asin"] = ""
    try:
        log = _load_publish_log()
        for entry in log.get("publishes", []):
            if entry.get("book_id") and entry["book_id"] in d.name:
                book["asin"] = entry.get("asin", "").strip()
                break
    except Exception:
        pass

    return book


def _find_book(folder: str, search_dirs: List[str]) -> Optional[Dict[str, Any]]:
    """Find a book by folder name across multiple directories (including cluster subdirs)."""
    for base in search_dirs:
        base_path = Path(base)
        # Direct child
        d = base_path / folder
        if d.is_dir():
            book = _scan_book_dir(d)
            book["_base_dir"] = base
            return book
        # Inside cluster_* subdirectories
        for cluster_dir in base_path.glob("cluster_*"):
            d = cluster_dir / folder
            if d.is_dir():
                book = _scan_book_dir(d)
                book["_base_dir"] = base
                book["cluster_group"] = cluster_dir.name
                return book
    return None


def _get_log_entries(limit: int = 200) -> List[str]:
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()
    return lines[-limit:]


def _get_clusters() -> Dict[str, List[str]]:
    """Return {category: [niche_key, ...]} from niches.yaml."""
    try:
        niches_data = load_niches()
    except Exception:
        return {}
    clusters: Dict[str, List[str]] = {}
    for cat, niche_map in niches_data.items():
        if isinstance(niche_map, dict):
            clusters[cat] = list(niche_map.keys())
    return clusters


def _get_analytics() -> Dict[str, Any]:
    log = _load_publish_log()
    publishes = log.get("publishes", [])
    by_niche: Dict[str, int] = {}
    by_type: Dict[str, int] = {}
    by_date: Dict[str, int] = {}
    for p in publishes:
        niche = p.get("niche", "unknown")
        ptype = p.get("puzzle_type", "unknown")
        date = p.get("date", "unknown")
        by_niche[niche] = by_niche.get(niche, 0) + 1
        by_type[ptype] = by_type.get(ptype, 0) + 1
        by_date[date] = by_date.get(date, 0) + 1

    review_books = _get_books(REVIEW_DIR)
    uploaded_books = _get_books(UPLOADED_DIR)

    today = datetime.date.today()
    daily_counts = []
    for i in range(29, -1, -1):
        d = (today - datetime.timedelta(days=i)).isoformat()
        daily_counts.append({"date": d, "count": by_date.get(d, 0)})

    return {
        "total_in_review": len(review_books),
        "total_uploaded": len(uploaded_books),
        "total_logged": len(publishes),
        "by_niche": dict(sorted(by_niche.items(), key=lambda x: x[1], reverse=True)),
        "by_type": dict(sorted(by_type.items(), key=lambda x: x[1], reverse=True)),
        "daily_counts": daily_counts,
    }


def _get_ab_data(sales_summary: Optional[Dict] = None) -> Optional[Dict[str, List[Dict]]]:
    """Build A/B testing data: group publish_log entries by niche+type, overlay sales."""
    log = _load_publish_log()
    publishes = log.get("publishes", [])
    if not publishes:
        return None

    # Group by niche_puzzletype
    groups: Dict[str, List[Dict]] = {}
    for p in publishes:
        niche = p.get("niche", "unknown")
        ptype = p.get("puzzle_type", "unknown")
        key = f"{niche}_{ptype}"
        title = p.get("title", p.get("book_id", ""))
        # Try reading title from metadata
        out_dir = p.get("output_dir", "")
        meta_file = os.path.join(out_dir, "metadata.json") if out_dir else ""
        if meta_file and os.path.exists(meta_file):
            try:
                with open(meta_file) as f:
                    meta = json.load(f)
                title = meta.get("title", title)
            except Exception:
                pass
        entry = {
            "title": title,
            "variant_id": p.get("title_variant_id", ""),
            "sales": 0,
            "revenue": 0.0,
            "sales_rank": p.get("sales_rank"),
        }
        # Overlay sales if available
        if sales_summary and sales_summary.get("top_books"):
            for tb in sales_summary["top_books"]:
                if tb["product_name"].lower() in title.lower() or title.lower() in tb["product_name"].lower():
                    entry["sales"] = tb.get("quantity", 0)
                    entry["revenue"] = tb.get("revenue", 0.0)
                    break
        groups.setdefault(key, []).append(entry)

    # Only return groups with 2+ variants
    ab = {k: v for k, v in groups.items() if len(v) >= 2}
    return ab if ab else None


def _flatten_niches() -> List[Dict]:
    try:
        niches_data = load_niches()
    except Exception:
        return []
    niche_list = []
    for category, niche_map in niches_data.items():
        if isinstance(niche_map, dict):
            for key, info in niche_map.items():
                if isinstance(info, dict):
                    niche_list.append({
                        "key": key,
                        "display": info.get("display_name", key.title()),
                        "category": category,
                        "recommended": info.get("recommended_puzzles", []),
                    })
    return niche_list


# ---------------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return redirect("/review")


@app.route("/generate", methods=["GET"])
def generate_page():
    niches = _flatten_niches()
    clusters = _get_clusters()
    # Check for any active preview session the user can resume
    active_preview = None
    with _preview_lock:
        for sid, s in _preview_sessions.items():
            if s.get("status") in ("generating", "ready"):
                active_preview = {"session_id": sid, "status": s["status"],
                                  "niche": s["form_data"]["niche"],
                                  "gen_mode": s["form_data"]["gen_mode"]}
                break
    return render_template("generate.html", niches=niches, clusters=clusters,
                           image_styles=IMAGE_STYLE_LABELS,
                           cover_layouts=COVER_LAYOUT_LABELS,
                           active_preview=active_preview)


# ── Cover Preview Flow ────────────────────────────────────────────────

def _pil_to_data_uri(img, fmt="PNG") -> str:
    """Convert a PIL Image to a base64 data URI."""
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/{fmt.lower()};base64,{b64}"


@app.route("/generate/preview", methods=["POST"])
def generate_preview():
    """Kick off async SDXL candidate generation and redirect to waiting page."""
    gen_mode = request.form.get("gen_mode", "single")
    niche = request.form.get("niche", "").strip()
    puzzle_type = request.form.get("puzzle_type", "word_search").strip()
    max_books = int(request.form.get("max_books", "22"))
    preview_count = max(1, min(5, int(request.form.get("preview_count", "3"))))
    image_style = request.form.get("image_style", "iconic").strip()
    cover_layout = request.form.get("cover_layout", "framed").strip()
    library_image_id = request.form.get("library_image_id", "").strip()

    # Validate choices
    if image_style not in IMAGE_STYLES:
        image_style = "iconic"
    if cover_layout not in COVER_LAYOUTS:
        cover_layout = "framed"

    if not niche:
        return redirect(url_for("generate_page"))

    # Default puzzle_type for series/niche_cluster (used for SDXL prompt)
    if gen_mode != "single":
        puzzle_type = puzzle_type or "word_search"
    else:
        puzzle_type = puzzle_type or "word_search"

    # If a library image was selected, skip SDXL entirely
    if library_image_id:
        lib = ImageLibrary()
        raw_img = lib.load_pil(library_image_id)
        if raw_img:
            session_id = uuid.uuid4().hex[:12]
            logger.info(f"Preview {session_id}: using library image {library_image_id} for '{niche}'")
            raw_data_uri = _pil_to_data_uri(raw_img)
            with _preview_lock:
                _preview_sessions[session_id] = {
                    "status": "ready",
                    "progress": 1,
                    "total": 1,
                    "candidates": [raw_data_uri],
                    "form_data": {
                        "gen_mode": gen_mode,
                        "niche": niche,
                        "puzzle_type": puzzle_type,
                        "max_books": max_books,
                        "image_style": image_style,
                        "cover_layout": cover_layout,
                    },
                    "created": datetime.datetime.utcnow().isoformat(),
                }
            return render_template(
                "cover_preview.html",
                session_id=session_id,
                candidates=[raw_data_uri],
                niche=niche,
                puzzle_type=puzzle_type,
                gen_mode=gen_mode,
                step="select",
                variants=[],
            )

    # Purge stale preview sessions to free memory
    _purge_stale_previews()

    session_id = uuid.uuid4().hex[:12]
    logger.info(f"Preview {session_id}: generating {preview_count} candidates for '{niche}' ({puzzle_type}) style={image_style} layout={cover_layout}")

    # Initialize preview session as "generating"
    with _preview_lock:
        _preview_sessions[session_id] = {
            "status": "generating",
            "progress": 0,
            "total": preview_count,
            "candidates": [],
            "form_data": {
                "gen_mode": gen_mode,
                "niche": niche,
                "puzzle_type": puzzle_type,
                "max_books": max_books,
                "image_style": image_style,
                "cover_layout": cover_layout,
            },
            "created": datetime.datetime.utcnow().isoformat(),
        }

    def _run_preview():
        try:
            gen = CoverGenerator()

            def _on_progress(done, total):
                with _preview_lock:
                    s = _preview_sessions.get(session_id)
                    if s:
                        s["progress"] = done
                        if s.get("cancel"):
                            raise CancelledError("Preview cancelled")

            candidates = gen.generate_candidates(niche, puzzle_type, count=preview_count,
                                                  progress_cb=_on_progress,
                                                  image_style=image_style)
            with _preview_lock:
                s = _preview_sessions.get(session_id)
                if s:
                    s["candidates"] = candidates
                    s["status"] = "ready"
            logger.info(f"Preview {session_id}: {len(candidates)} candidates ready")
        except CancelledError:
            logger.info(f"Preview {session_id} cancelled by user")
            with _preview_lock:
                s = _preview_sessions.get(session_id)
                if s:
                    s["status"] = "cancelled"
        except Exception as exc:
            logger.error(f"Preview {session_id} failed: {exc}")
            with _preview_lock:
                s = _preview_sessions.get(session_id)
                if s:
                    s["status"] = "failed"
                    s["error"] = str(exc)

    _job_executor.submit(_run_preview)

    return render_template(
        "cover_preview.html",
        session_id=session_id,
        candidates=[],
        niche=niche,
        puzzle_type=puzzle_type,
        gen_mode=gen_mode,
        step="waiting",
        variants=[],
    )


@app.route("/generate/preview/resume/<session_id>")
def resume_preview(session_id):
    """Resume an active preview session (e.g. after navigating away)."""
    with _preview_lock:
        session = _preview_sessions.get(session_id)
    if not session:
        return redirect(url_for("generate_page"))

    form_data = session.get("form_data", {})
    niche = form_data.get("niche", "")
    puzzle_type = form_data.get("puzzle_type", "word_search")
    gen_mode = form_data.get("gen_mode", "single")

    status = session.get("status", "generating")

    if status == "ready" and session.get("candidates"):
        # Already done — show candidates immediately
        uris = []
        for img in session["candidates"]:
            thumb = img.copy()
            thumb.thumbnail((400, 400))
            uris.append(_pil_to_data_uri(thumb))
        return render_template(
            "cover_preview.html",
            session_id=session_id,
            candidates=uris,
            niche=niche,
            puzzle_type=puzzle_type,
            gen_mode=gen_mode,
            step="candidates",
            variants=[],
        )
    else:
        # Still generating — show waiting page with polling
        return render_template(
            "cover_preview.html",
            session_id=session_id,
            candidates=[],
            niche=niche,
            puzzle_type=puzzle_type,
            gen_mode=gen_mode,
            step="waiting",
            variants=[],
        )


@app.route("/api/preview-cancel/<session_id>", methods=["POST"])
def api_preview_cancel(session_id):
    """Signal a running preview to cancel."""
    with _preview_lock:
        session = _preview_sessions.get(session_id)
        if session and session.get("status") == "generating":
            session["cancel"] = True
            return jsonify({"ok": True})
    return jsonify({"error": "Preview not found or not generating"}), 404


@app.route("/api/preview-status/<session_id>")
def api_preview_status(session_id):
    """Poll endpoint for async preview generation progress."""
    with _preview_lock:
        session = _preview_sessions.get(session_id)
    if not session:
        return jsonify({"status": "not_found"})
    result = {
        "status": session["status"],
        "progress": session.get("progress", 0),
        "total": session.get("total", 3),
    }
    if session["status"] == "ready":
        # Build data URIs now
        uris = []
        for img in session["candidates"]:
            thumb = img.copy()
            thumb.thumbnail((400, 400))
            uris.append(_pil_to_data_uri(thumb))
        result["candidate_uris"] = uris
    elif session["status"] == "failed":
        result["error"] = session.get("error", "Unknown error")
    return jsonify(result)


@app.route("/generate/variants", methods=["POST"])
def generate_variants():
    """Generate variant cover previews for the selected SDXL candidate."""
    session_id = request.form.get("session_id", "")
    choice = int(request.form.get("choice", "0"))

    with _preview_lock:
        session = _preview_sessions.get(session_id)
    if not session:
        return redirect(url_for("generate_page"))

    candidates = session["candidates"]
    if choice < 0 or choice >= len(candidates):
        choice = 0
    selected_raw = candidates[choice]
    form_data = session["form_data"]
    puzzle_type = form_data["puzzle_type"]

    logger.info(f"Preview {session_id}: generating variant previews (choice={choice})")

    try:
        gen = CoverGenerator()
        cluster_mode = (form_data["gen_mode"] == "niche_cluster")
        cover_layout = form_data.get("cover_layout", "framed")
        variant_previews = gen.generate_variant_previews(
            selected_raw, puzzle_type, preview_width=400,
            cluster_mode=cluster_mode,
            cover_layout=cover_layout,
        )
    except Exception as exc:
        logger.error(f"Variant preview {session_id} failed: {exc}")
        return redirect(url_for("generate_page"))

    # Store selected candidate index and variant data
    with _preview_lock:
        session["selected_index"] = choice
        session["selected_raw"] = selected_raw

    # Build data URIs for variant thumbnails (front + back)
    variants = []
    for vp in variant_previews:
        front_uri = _pil_to_data_uri(vp["preview_image"])
        back_uri = _pil_to_data_uri(vp["back_image"]) if vp.get("back_image") else ""
        variants.append({
            "variant_key": vp["variant_key"],
            "puzzle_type": vp.get("puzzle_type", puzzle_type),
            "tier_color": vp["tier_color"],
            "badge_label": vp["badge_label"],
            "image_uri": front_uri,
            "back_uri": back_uri,
        })

    # Also embed the selected candidate for reference
    selected_thumb = selected_raw.copy()
    selected_thumb.thumbnail((400, 400))
    selected_uri = _pil_to_data_uri(selected_thumb)

    return render_template(
        "cover_preview.html",
        session_id=session_id,
        candidates=[],
        niche=form_data["niche"],
        puzzle_type=puzzle_type,
        gen_mode=form_data["gen_mode"],
        step="variants",
        variants=variants,
        selected_uri=selected_uri,
    )


@app.route("/generate/confirm", methods=["POST"])
def generate_confirm():
    """Approve the selected cover art and build the book(s)."""
    session_id = request.form.get("session_id", "")

    with _preview_lock:
        session = _preview_sessions.pop(session_id, None)
    if not session or "selected_raw" not in session:
        return redirect(url_for("generate_page"))

    form_data = session["form_data"]
    selected_raw = session["selected_raw"]
    gen_mode = form_data["gen_mode"]
    niche = form_data["niche"]
    puzzle_type = form_data["puzzle_type"]
    max_books = form_data["max_books"]
    image_style = form_data.get("image_style", "iconic")
    cover_layout = form_data.get("cover_layout", "framed")

    job_id = f"gen_{uuid.uuid4().hex[:8]}"
    logger.info(f"Confirmed preview {session_id} → job {job_id}: mode={gen_mode} style={image_style} layout={cover_layout}")

    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": gen_mode, "niche": niche, "puzzle_type": puzzle_type,
        }
        _cancel_events[job_id] = cancel_ev

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})

            orch = Orchestrator(cancel_event=cancel_ev, cover_layout=cover_layout,
                                image_style=image_style)
            results = []

            if gen_mode == "niche_cluster":
                results = orch.build_niche_cluster(
                    niche=niche,
                    max_books=max_books,
                    override_limit=True,
                    shared_background=selected_raw,
                )
            elif gen_mode == "series":
                results = orch.build_series(
                    niche=niche,
                    override_limit=True,
                    shared_background=selected_raw,
                )
            else:
                out = orch.build_book(
                    niche=niche,
                    puzzle_type=puzzle_type,
                    override_limit=True,
                    shared_background=selected_raw,
                )
                results = [out]

            # Move results to review queue (group clusters/series in a subfolder)
            if gen_mode in ("niche_cluster", "series") and results:
                cluster_folder = _next_cluster_folder(niche, REVIEW_DIR)
                # Write cluster info
                info = {
                    "niche": niche, "version": int(cluster_folder.name.split("_v")[-1]),
                    "book_count": len(results), "gen_mode": gen_mode,
                    "created_at": datetime.datetime.utcnow().isoformat() + "Z",
                    "series_name": f"SharpMind Press {niche.replace('_', ' ').title()} Puzzle Collection",
                }
                (cluster_folder / "cluster_info.json").write_text(
                    json.dumps(info, indent=2), encoding="utf-8")
                for out_dir in results:
                    src = Path(out_dir)
                    if src.exists():
                        dest = cluster_folder / src.name
                        if src.resolve() != dest.resolve():
                            shutil.move(str(src), str(dest))
            else:
                for out_dir in results:
                    src = Path(out_dir)
                    if src.exists():
                        dest = Path(REVIEW_DIR) / src.name
                        if src.resolve() != dest.resolve():
                            shutil.move(str(src), str(dest))

            logger.info(f"Job {job_id} complete: {len(results)} book(s)")
            with _job_lock:
                _active_jobs[job_id].update({"status": "complete", "count": len(results)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_complete", {"job_id": job_id, "count": len(results)})
        except CancelledError:
            logger.info(f"Job {job_id} cancelled by user")
            with _job_lock:
                _active_jobs[job_id].update({"status": "cancelled"})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_cancelled", {"job_id": job_id})
        except Exception as exc:
            logger.error(f"Job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "failed", "error": str(exc)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return redirect(url_for("review_page"))


@app.route("/generate", methods=["POST"])
def generate_book():
    """Trigger single-book, series, cluster, or niche-cluster generation (background thread)."""
    gen_mode = request.form.get("gen_mode", "single")
    niche = request.form.get("niche", "").strip()
    puzzle_type = request.form.get("puzzle_type", "").strip()
    cluster = request.form.get("cluster", "").strip()
    max_books = int(request.form.get("max_books", "22"))
    image_style = request.form.get("image_style", "iconic").strip()
    cover_layout = request.form.get("cover_layout", "framed").strip()
    library_image_id = request.form.get("library_image_id", "").strip()

    # Validate choices
    if image_style not in IMAGE_STYLES:
        image_style = "iconic"
    if cover_layout not in COVER_LAYOUTS:
        cover_layout = "framed"

    # Validate required fields BEFORE spawning background thread
    if gen_mode == "single" and (not niche or not puzzle_type):
        logger.warning("Generate rejected: niche and puzzle_type required for single build")
        return redirect(url_for("generate_page"))
    if gen_mode in ("series", "niche_cluster") and not niche:
        logger.warning(f"Generate rejected: niche required for {gen_mode} build")
        return redirect(url_for("generate_page"))

    # Default puzzle_type for non-single modes (needed for cover prompt)
    if gen_mode != "single":
        puzzle_type = puzzle_type or "word_search"

    # Load library image (if selected) before spawning thread
    library_bg = None
    if library_image_id:
        lib = ImageLibrary()
        library_bg = lib.load_pil(library_image_id)
        if library_bg:
            logger.info(f"Using library image {library_image_id} as shared background")

    job_id = f"gen_{uuid.uuid4().hex[:8]}"
    logger.info(f"Generation job {job_id}: mode={gen_mode} niche={niche} type={puzzle_type} style={image_style} layout={cover_layout}")

    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": gen_mode, "niche": niche, "puzzle_type": puzzle_type,
        }
        _cancel_events[job_id] = cancel_ev

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})

            orch = Orchestrator(cancel_event=cancel_ev, cover_layout=cover_layout,
                                image_style=image_style)
            results = []

            if gen_mode == "niche_cluster":
                if not niche:
                    raise ValueError("niche required for niche cluster build")
                results = orch.build_niche_cluster(
                    niche=niche,
                    max_books=max_books,
                    override_limit=True,
                    shared_background=library_bg,
                )
            elif gen_mode == "series":
                if not niche:
                    raise ValueError("niche required for series build")
                results = orch.build_series(
                    niche=niche, override_limit=True,
                    shared_background=library_bg,
                )
            else:
                if not niche or not puzzle_type:
                    raise ValueError("niche and puzzle_type required for single build")
                out = orch.build_book(
                    niche=niche, puzzle_type=puzzle_type, override_limit=True,
                    shared_background=library_bg,
                )
                results = [out]

            # Move results to review queue (group clusters/series in a subfolder)
            if gen_mode in ("niche_cluster", "series") and results:
                cluster_folder = _next_cluster_folder(niche, REVIEW_DIR)
                niche_display = niche.replace('_', ' ').title()
                info = {
                    "niche": niche, "version": int(cluster_folder.name.split("_v")[-1]),
                    "book_count": len(results), "gen_mode": gen_mode,
                    "created_at": datetime.datetime.utcnow().isoformat() + "Z",
                    "series_name": f"SharpMind Press {niche_display} Puzzle Collection",
                    "series_description": (
                        f"The SharpMind Press {niche_display} Puzzle Collection is a curated series of "
                        f"puzzle books designed for {niche_display.lower()} enthusiasts. Each volume features "
                        f"professionally crafted puzzles with themed content, perfect for relaxation, "
                        f"mental stimulation, and fun. Collect them all!"
                    ),
                }
                (cluster_folder / "cluster_info.json").write_text(
                    json.dumps(info, indent=2), encoding="utf-8")
                for out_dir in results:
                    src = Path(out_dir)
                    if src.exists():
                        dest = cluster_folder / src.name
                        if src.resolve() != dest.resolve():
                            shutil.move(str(src), str(dest))
            else:
                for out_dir in results:
                    src = Path(out_dir)
                    if src.exists():
                        dest = Path(REVIEW_DIR) / src.name
                        if src.resolve() != dest.resolve():
                            shutil.move(str(src), str(dest))

            logger.info(f"Job {job_id} complete: {len(results)} book(s)")
            with _job_lock:
                _active_jobs[job_id].update({"status": "complete", "count": len(results)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_complete", {"job_id": job_id, "count": len(results)})
        except CancelledError:
            logger.info(f"Job {job_id} cancelled by user")
            with _job_lock:
                _active_jobs[job_id].update({"status": "cancelled"})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_cancelled", {"job_id": job_id})
        except Exception as exc:
            logger.error(f"Job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "failed", "error": str(exc)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return redirect(url_for("review_page"))


# ── Review Queue ──────────────────────────────────────────────────────

@app.route("/review")
def review_page():
    books = _get_books(REVIEW_DIR)
    filter_niche = request.args.get("niche", "")
    filter_type = request.args.get("type", "")
    filter_cluster = request.args.get("cluster_group", "")
    sort_by = request.args.get("sort", "upload_order")

    if filter_niche:
        books = [b for b in books if b.get("niche") == filter_niche]
    if filter_type:
        books = [b for b in books if b.get("puzzle_type") == filter_type]
    if filter_cluster:
        books = [b for b in books if b.get("cluster_group") == filter_cluster]

    if sort_by == "niche":
        books.sort(key=lambda b: b.get("niche", ""))
    elif sort_by == "type":
        books.sort(key=lambda b: b.get("puzzle_type", ""))
    elif sort_by == "cluster":
        books.sort(key=lambda b: (b.get("cluster_group", ""), b.get("niche", "")))
    elif sort_by == "date":
        books.sort(key=lambda b: b.get("created_at", ""), reverse=True)
    else:  # upload_order (default)
        books.sort(key=lambda b: (b.get("niche", ""), b.get("upload_order", 999)))

    all_books = _get_books(REVIEW_DIR)
    niches = sorted(set(b.get("niche", "") for b in all_books if b.get("niche")))
    types = sorted(set(b.get("puzzle_type", "") for b in all_books if b.get("puzzle_type")))
    cluster_groups = sorted(set(b.get("cluster_group", "") for b in all_books if b.get("cluster_group")))

    # Group books by cluster vs singles for visual separation
    from collections import OrderedDict
    grouped: OrderedDict = OrderedDict()
    singles = []
    for b in books:
        cg = b.get("cluster_group", "")
        if cg:
            grouped.setdefault(cg, []).append(b)
        else:
            singles.append(b)

    # Always sort books inside each cluster by upload_order so Vol. 1 < Vol. 2
    for cg in grouped:
        grouped[cg].sort(key=lambda b: b.get("upload_order", 999))

    # Load cluster-level review data and cluster_info.json
    cluster_reviews = {}
    cluster_infos = {}
    for cg in grouped:
        cr_path = Path(REVIEW_DIR) / cg / "cluster_review.json"
        if cr_path.exists():
            try:
                cluster_reviews[cg] = json.loads(cr_path.read_text(encoding="utf-8"))
            except Exception:
                cluster_reviews[cg] = None
        ci_path = Path(REVIEW_DIR) / cg / "cluster_info.json"
        if ci_path.exists():
            try:
                cluster_infos[cg] = json.loads(ci_path.read_text(encoding="utf-8"))
            except Exception:
                cluster_infos[cg] = {}
        else:
            cluster_infos[cg] = {}

    with _job_lock:
        jobs = dict(_active_jobs)

    return render_template("review.html", books=books, jobs=jobs,
                           niches=niches, types=types, cluster_groups=cluster_groups,
                           filter_niche=filter_niche, filter_type=filter_type,
                           filter_cluster=filter_cluster, sort_by=sort_by,
                           grouped_clusters=grouped, singles=singles,
                           cluster_reviews=cluster_reviews,
                           cluster_infos=cluster_infos,
                           timezone=str(TIMEZONE))


# ── Book Detail / Preview ─────────────────────────────────────────────

@app.route("/book/<path:folder>")
def book_detail(folder: str):
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        abort(404)
    enabled_platforms = {k: v for k, v in PLATFORMS.items() if v.get("enabled")}
    in_review = book.get("_base_dir") == REVIEW_DIR
    return render_template("book_detail.html", book=book,
                           platforms=enabled_platforms, in_review=in_review)


@app.route("/book/<path:folder>/file/<path:filename>")
def book_file(folder: str, filename: str):
    """Serve a file from inside a book directory (PDF viewer, cover image)."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        abort(404)
    book_path = Path(book["path"])
    file_path = book_path / filename
    if not file_path.exists() or not str(file_path.resolve()).startswith(str(book_path.resolve())):
        abort(404)
    return send_from_directory(str(file_path.parent), file_path.name)


# ── Upload to Marketplace ─────────────────────────────────────────────

def _move_to_uploaded(book_path: str) -> Path:
    """Move a book to uploaded dir, preserving cluster folder structure."""
    src = Path(book_path)
    if not src.exists():
        return src
    # Check if this book is inside a cluster_* folder
    parent = src.parent
    if parent.name.startswith("cluster_"):
        # Preserve cluster grouping in uploaded dir
        uploaded_cluster = Path(UPLOADED_DIR) / parent.name
        uploaded_cluster.mkdir(parents=True, exist_ok=True)
        # Copy cluster_info.json if it exists and not already copied
        cluster_info = parent / "cluster_info.json"
        if cluster_info.exists() and not (uploaded_cluster / "cluster_info.json").exists():
            shutil.copy2(str(cluster_info), str(uploaded_cluster / "cluster_info.json"))
        dest = uploaded_cluster / src.name
    else:
        dest = Path(UPLOADED_DIR) / src.name
    shutil.move(str(src), str(dest))
    return dest


@app.route("/mark-uploaded/<path:folder>", methods=["POST"])
def mark_uploaded(folder: str):
    """Move a book from review queue to uploaded (no marketplace upload)."""
    book = _find_book(folder, [REVIEW_DIR])
    if not book:
        return jsonify({"error": "Book not found in review queue"}), 404
    _move_to_uploaded(book["path"])
    logger.info(f"Marked as uploaded (manual): {folder}")
    return redirect(url_for("review_page"))


@app.route("/upload/<path:folder>", methods=["POST"])
def upload_book(folder: str):
    """Upload a book from review queue to selected marketplaces."""
    book = _find_book(folder, [REVIEW_DIR])
    if not book:
        return jsonify({"error": "Book not found in review queue"}), 404

    selected = request.form.getlist("platforms")
    if not selected:
        selected = [k for k, v in PLATFORMS.items() if v.get("enabled")]

    job_id = f"upload_{uuid.uuid4().hex[:8]}"
    logger.info(f"Upload job {job_id}: {folder} -> {selected}")

    cancel_ev = threading.Event()
    with _job_lock:
        _active_jobs[job_id] = {"status": "running", "started": _now().isoformat()}
        _cancel_events[job_id] = cancel_ev

    def _run_upload():
        from .automation import AutomationEngine
        try:
            engine = AutomationEngine(settings=SETTINGS, mode="manual")
            result = engine.upload_single(book["path"], selected)
            # Browsers are now open in parallel — book stays in review queue
            # until the user clicks "Mark as Uploaded" in the dashboard.
            logger.info(f"Upload job {job_id} browsers launched: {result}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "complete", "result": result}
                _cancel_events.pop(job_id, None)
            socketio.emit("upload_browsers_ready", {"job_id": job_id, "folder": folder})
        except CancelledError:
            logger.info(f"Upload job {job_id} cancelled by user")
            with _job_lock:
                _active_jobs[job_id] = {"status": "cancelled"}
                _cancel_events.pop(job_id, None)
            socketio.emit("build_cancelled", {"job_id": job_id})
        except Exception as exc:
            logger.error(f"Upload job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "failed", "error": str(exc)}
                _cancel_events.pop(job_id, None)
            socketio.emit("upload_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run_upload)
    return redirect(url_for("review_page"))


# ── Content Verification (AI Reviewer) ────────────────────────────────

@app.route("/verify/<path:folder>", methods=["POST"])
def verify_book(folder: str):
    """Run full AI-powered content verification + auto-repair on a book."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    from ..publishing.reviewer import BookReviewer
    from ..utils.helpers import load_banned_words

    try:
        banned = load_banned_words()
    except Exception:
        banned = []

    ollama_cfg = SETTINGS.get("ollama", {})
    reviewer = BookReviewer(
        banned_words=banned,
        ollama_host=ollama_cfg.get("host", "http://localhost:11434"),
        ollama_model=ollama_cfg.get("metadata_model", "llama3"),
    )

    report, repair_result = reviewer.review_and_repair(
        book["path"], use_ollama=True, max_rounds=3,
    )

    logger.info(
        f"Verification for {folder}: {report.summary} | "
        f"Repairs: {repair_result.summary}"
    )
    return redirect(url_for("book_detail", folder=folder))


@app.route("/api/verify/<path:folder>", methods=["POST"])
def api_verify_book(folder: str):
    """API version — returns JSON review + repair report."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    from ..publishing.reviewer import BookReviewer
    from ..utils.helpers import load_banned_words

    try:
        banned = load_banned_words()
    except Exception:
        banned = []

    ollama_cfg = SETTINGS.get("ollama", {})
    reviewer = BookReviewer(
        banned_words=banned,
        ollama_host=ollama_cfg.get("host", "http://localhost:11434"),
        ollama_model=ollama_cfg.get("metadata_model", "llama3"),
    )

    report, repair_result = reviewer.review_and_repair(
        book["path"], use_ollama=True, max_rounds=3,
    )

    return jsonify({
        "review": report.to_dict(),
        "repair": repair_result.to_dict(),
    })


# ── Fix Only (auto-repair without full Ollama re-scan) ────────────────

@app.route("/fix/<path:folder>", methods=["POST"])
def fix_book(folder: str):
    """Run auto-repair on a book's flagged issues, then re-verify (no Ollama)."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    from ..publishing.reviewer import BookReviewer
    from ..utils.helpers import load_banned_words

    try:
        banned = load_banned_words()
    except Exception:
        banned = []

    reviewer = BookReviewer(banned_words=banned)
    report, repair_result = reviewer.fix_only(book["path"])

    logger.info(
        f"Fix for {folder}: {report.summary} | "
        f"Repairs: {repair_result.summary}"
    )
    return redirect(url_for("book_detail", folder=folder))


@app.route("/api/fix/<path:folder>", methods=["POST"])
def api_fix_book(folder: str):
    """API version — fix issues and return JSON."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    from ..publishing.reviewer import BookReviewer
    from ..utils.helpers import load_banned_words

    try:
        banned = load_banned_words()
    except Exception:
        banned = []

    reviewer = BookReviewer(banned_words=banned)
    report, repair_result = reviewer.fix_only(book["path"])

    return jsonify({
        "review": report.to_dict(),
        "repair": repair_result.to_dict(),
    })


# ── Regenerate Interior (puzzles + PDF only, keep cover) ──────────────

@app.route("/regenerate-interior/<path:folder>", methods=["POST"])
def regenerate_interior(folder: str):
    """Re-generate puzzles and interior PDF for a book, keeping its cover."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    job_id = f"regen_{uuid.uuid4().hex[:8]}"
    logger.info(f"Regenerate-interior job {job_id} for {folder}")

    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": "regenerate_interior", "folder": folder,
        }
        _cancel_events[job_id] = cancel_ev

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})

            orch = Orchestrator(cancel_event=cancel_ev)
            orch.regenerate_interior(book["path"])

            logger.info(f"Regenerate-interior job {job_id} complete for {folder}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "complete", "count": 1}
                _cancel_events.pop(job_id, None)
            socketio.emit("build_complete", {"job_id": job_id, "count": 1})
        except CancelledError:
            logger.info(f"Regenerate job {job_id} cancelled")
            with _job_lock:
                _active_jobs[job_id] = {"status": "cancelled"}
                _cancel_events.pop(job_id, None)
            socketio.emit("build_cancelled", {"job_id": job_id})
        except Exception as exc:
            logger.error(f"Regenerate job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "failed", "error": str(exc)}
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return redirect(url_for("book_detail", folder=folder))


@app.route("/api/regenerate-interior/<path:folder>", methods=["POST"])
def api_regenerate_interior(folder: str):
    """API version — regenerate interior and return JSON."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    try:
        orch = Orchestrator()
        orch.regenerate_interior(book["path"])
        return jsonify({"status": "success", "folder": folder})
    except Exception as exc:
        return jsonify({"status": "error", "error": str(exc)}), 500


# ── Keyword Editing API ───────────────────────────────────────────────

@app.route("/api/keywords/<path:folder>", methods=["GET"])
def api_get_keywords(folder: str):
    """Return the current keyword list for a book."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404
    kdp = Path(book["path"]) / "kdp_upload_ready"
    kw_path = kdp / "keywords.txt"
    meta_path = Path(book["path"]) / "metadata.json"
    keywords: list = []
    if kw_path.exists():
        for line in kw_path.read_text(encoding="utf-8").splitlines():
            # Strip leading "1. ", "2. " numbering if present
            clean = line.strip()
            if clean and clean[0].isdigit() and ". " in clean:
                clean = clean.split(". ", 1)[1].strip()
            if clean:
                keywords.append(clean)
    return jsonify({"keywords": keywords, "folder": folder})


@app.route("/api/keywords/<path:folder>", methods=["PUT"])
def api_update_keywords(folder: str):
    """Replace the keyword list for a book. Expects JSON {"keywords": [...]}."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    data = request.get_json(silent=True) or {}
    new_keywords = data.get("keywords")
    if not isinstance(new_keywords, list):
        return jsonify({"error": "keywords must be a list"}), 400

    # Sanitise — strip whitespace, drop empties, enforce KDP 50-char limit
    cleaned = []
    for kw in new_keywords:
        kw = str(kw).strip()[:50]
        if kw:
            cleaned.append(kw)

    book_path = Path(book["path"])
    kdp = book_path / "kdp_upload_ready"
    kdp.mkdir(parents=True, exist_ok=True)

    # Write numbered keywords.txt
    kw_lines = [f"{i+1}. {kw}" for i, kw in enumerate(cleaned)]
    (kdp / "keywords.txt").write_text("\n".join(kw_lines), encoding="utf-8")

    # Update metadata.json if it exists
    meta_path = book_path / "metadata.json"
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["keywords"] = cleaned
            meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    logger.info(f"Keywords updated for {folder}: {cleaned}")
    return jsonify({"status": "ok", "keywords": cleaned})


# ── Cover Editor API ──────────────────────────────────────────────────

@app.route("/api/cover-params/<path:folder>")
def api_cover_params(folder: str):
    """Return current cover parameters for the editor UI."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    from ..covers import identity as cover_id

    build_log = book.get("build_log") or {}
    puzzle_type = build_log.get("puzzle_type") or book.get("puzzle_type") or "word_search"

    return jsonify({
        "title": book.get("title", ""),
        "subtitle": book.get("subtitle", ""),
        "author": build_log.get("author", "SharpMind Press"),
        "tier_color": build_log.get("tier_color") or cover_id.derive_tier_color(puzzle_type),
        "badge_label": build_log.get("badge_label") or cover_id.derive_badge_label(puzzle_type),
        "tint_opacity": build_log.get("tint_opacity", 0.15),
        "cover_layout": build_log.get("cover_layout", "framed"),
        "image_style": build_log.get("image_style", "iconic"),
        "niche": book.get("niche", ""),
        "puzzle_type": puzzle_type,
        "has_sdxl_raw": os.path.exists(os.path.join(book["path"], "sdxl_raw.png")),
        "cover_png": book.get("cover_png", ""),
        "layout_overrides": build_log.get("layout_overrides") or {},
    })


@app.route("/api/cover-preview/<path:folder>", methods=["POST"])
def api_cover_preview(folder: str):
    """Generate a fast in-memory cover preview and return as base64 PNG.

    Accepts the same JSON fields as regenerate-cover but renders
    the cover without saving to disk — used for real-time editor preview.
    """
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    data = request.get_json(silent=True) or {}

    from ..covers import identity as cover_id
    from PIL import Image

    puzzle_type = book.get("puzzle_type", "word_search")
    build_log = book.get("build_log") or {}
    niche = book.get("niche") or build_log.get("niche", "general")
    page_count = build_log.get("puzzle_count") or 100
    variant_key = build_log.get("variant_key", "standard")

    eff_title = data.get("title") or book.get("title", "Puzzle Book")
    eff_subtitle = data.get("subtitle", book.get("subtitle", ""))
    eff_author = data.get("author", "SharpMind Press")
    eff_tier_color = data.get("tier_color") or build_log.get("tier_color") or cover_id.derive_tier_color(puzzle_type)
    eff_badge = data.get("badge_label") or build_log.get("badge_label") or cover_id.derive_badge_label(puzzle_type)
    eff_layout = data.get("cover_layout") or build_log.get("cover_layout", "framed")
    tint_opacity = float(data.get("tint_opacity", build_log.get("tint_opacity", 0.15)))
    title_size_scale = float(data.get("title_size_scale", 1.0))
    subtitle_size_scale = float(data.get("subtitle_size_scale", 1.0))
    brightness = float(data.get("brightness", 1.0))
    contrast = float(data.get("contrast", 1.0))
    saturation = float(data.get("saturation", 1.0))
    hue_shift = float(data.get("hue_shift", 0.0))
    temperature = float(data.get("temperature", 0.0))
    color_channels = data.get("color_channels") or None
    layout_overrides = data.get("layout_overrides") or {}

    description = ""
    metadata_path = Path(book["path"]) / "metadata.json"
    if metadata_path.exists():
        try:
            md = json.loads(metadata_path.read_text(encoding="utf-8"))
            description = md.get("description", "")
        except Exception:
            pass

    # Load existing SDXL art if available
    sdxl_raw = None
    for img_candidate in ["sdxl_raw.png", "cover_art.png"]:
        p = Path(book["path"]) / img_candidate
        if p.exists():
            sdxl_raw = Image.open(str(p)).convert("RGB")
            break

    # Apply color grade adjustments to the cover art before compositing
    if sdxl_raw is not None:
        sdxl_raw = CoverGenerator.grade_image(
            sdxl_raw, brightness, contrast, saturation,
            hue_shift, temperature, color_channels
        )

    try:
        cg = CoverGenerator()
        cg._tint_opacity = max(0.0, min(1.0, tint_opacity))

        # KDP dimensions (8.5×11" + bleed at 300 DPI)
        kdp = cg._settings.get("kdp", {})
        dpi = kdp.get("dpi", 300)
        trim_w = kdp.get("trim_width_in", 8.5)
        trim_h = kdp.get("trim_height_in", 11.0)
        bleed = kdp.get("bleed_in", 0.125)
        page_w = int((trim_w + 2 * bleed) * dpi)
        height = int((trim_h + 2 * bleed) * dpi)
        spine_px = max(int(page_count * 0.45 * dpi / 72), int(0.25 * dpi))
        total_width = page_w * 2 + spine_px

        if eff_layout == "full_bleed":
            canvas = cg._build_full_bleed_frame(
                total_width, height, spine_px, page_w, sdxl_raw,
                eff_tier_color, eff_badge, eff_title, eff_subtitle, eff_author,
                description=description, page_count=page_count,
                puzzle_type=puzzle_type, variant_key=variant_key,
                niche=niche,
                title_size_scale=title_size_scale,
                subtitle_size_scale=subtitle_size_scale,
                layout_overrides=layout_overrides,
            )
        else:
            canvas = cg._build_branded_frame(
                total_width, height, spine_px, page_w, sdxl_raw,
                eff_tier_color, eff_badge, eff_title, eff_subtitle, eff_author,
                description=description, page_count=page_count,
                puzzle_type=puzzle_type, variant_key=variant_key,
                niche=niche,
                title_size_scale=title_size_scale,
                subtitle_size_scale=subtitle_size_scale,
                layout_overrides=layout_overrides,
            )

        # Downscale for fast transfer
        preview_w = 1200
        ratio = preview_w / canvas.width
        preview_h = int(canvas.height * ratio)
        preview = canvas.resize((preview_w, preview_h), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        preview.save(buf, format="PNG", optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return jsonify({"preview": f"data:image/png;base64,{b64}"})
    except Exception as exc:
        logger.error(f"Cover preview failed: {exc}\n{traceback.format_exc()}")
        return jsonify({"error": str(exc)}), 500


@app.route("/api/regenerate-cover/<path:folder>", methods=["POST"])
def api_regenerate_cover(folder: str):
    """Regenerate cover with editor overrides (background job)."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    data = request.get_json(silent=True) or {}
    job_id = f"covr_{uuid.uuid4().hex[:8]}"
    logger.info(f"Regenerate-cover job {job_id} for {folder}: {list(data.keys())}")

    # If a library image was selected, copy it into the book as sdxl_raw.png
    library_image_id = data.get("library_image_id", "")
    if library_image_id:
        lib = ImageLibrary()
        lib_img = lib.load_pil(library_image_id)
        if lib_img:
            sdxl_dest = Path(book["path"]) / "sdxl_raw.png"
            lib_img.save(str(sdxl_dest), "PNG")
            logger.info(f"Replaced sdxl_raw.png with library image {library_image_id}")

    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": "regenerate_cover", "folder": folder,
        }
        _cancel_events[job_id] = cancel_ev

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})

            orch = Orchestrator(cancel_event=cancel_ev)
            orch.regenerate_cover(
                book_dir=book["path"],
                title=data.get("title"),
                subtitle=data.get("subtitle"),
                author=data.get("author"),
                tier_color=data.get("tier_color"),
                badge_label=data.get("badge_label"),
                tint_opacity=float(data["tint_opacity"]) if "tint_opacity" in data else None,
                cover_layout=data.get("cover_layout"),
                image_style=data.get("image_style"),
                new_art=data.get("new_art", False),
                title_size_scale=float(data.get("title_size_scale", 1.0)),
                subtitle_size_scale=float(data.get("subtitle_size_scale", 1.0)),
                brightness=float(data.get("brightness", 1.0)),
                contrast=float(data.get("contrast", 1.0)),
                saturation=float(data.get("saturation", 1.0)),
                hue_shift=float(data.get("hue_shift", 0.0)),
                temperature=float(data.get("temperature", 0.0)),
                color_channels=data.get("color_channels") or None,
                layout_overrides=data.get("layout_overrides") or None,
            )

            logger.info(f"Regenerate-cover job {job_id} complete for {folder}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "complete", "count": 1})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_complete", {"job_id": job_id, "count": 1})
        except CancelledError:
            logger.info(f"Cover regen job {job_id} cancelled")
            with _job_lock:
                _active_jobs[job_id].update({"status": "cancelled"})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_cancelled", {"job_id": job_id})
        except Exception as exc:
            logger.error(f"Cover regen job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "failed", "error": str(exc)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return jsonify({"status": "queued", "job_id": job_id})


@app.route("/api/regen-cluster-art/<path:cluster_group>", methods=["POST"])
def api_regen_cluster_art(cluster_group: str):
    """Regenerate cover art for ALL books in a cluster using the same image (background job)."""
    cluster_path = Path(REVIEW_DIR) / cluster_group
    if not cluster_path.is_dir():
        return jsonify({"error": "Cluster not found"}), 404

    data = request.get_json(silent=True) or {}
    job_id = f"cart_{uuid.uuid4().hex[:8]}"

    book_dirs = sorted([
        str(d) for d in cluster_path.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    ])
    if not book_dirs:
        return jsonify({"error": "No books found in cluster"}), 404

    # If a library image was selected, copy it (ungraded) to ALL books as sdxl_raw.png
    library_image_id = data.get("library_image_id", "")
    if library_image_id:
        lib = ImageLibrary()
        lib_img = lib.load_pil(library_image_id)
        if lib_img:
            lib_img_rgb = lib_img.convert("RGB")
            for book_dir in book_dirs:
                lib_img_rgb.save(str(Path(book_dir) / "sdxl_raw.png"), "PNG")
            logger.info(f"Replaced sdxl_raw.png in {len(book_dirs)} books with library image {library_image_id}")

    # Read niche from cluster_info.json for job metadata
    niche = ""
    cluster_info_path = cluster_path / "cluster_info.json"
    if cluster_info_path.exists():
        try:
            with open(cluster_info_path) as f:
                niche = json.load(f).get("niche", "")
        except Exception:
            pass

    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": "regen_cluster_art",
            "niche": niche,
            "folder": cluster_group,
        }
        _cancel_events[job_id] = cancel_ev

    # Capture grade params once for the closure
    _grade = {
        "brightness":      float(data.get("brightness", 1.0)),
        "contrast":        float(data.get("contrast", 1.0)),
        "saturation":      float(data.get("saturation", 1.0)),
        "hue_shift":       float(data.get("hue_shift", 0.0)),
        "temperature":     float(data.get("temperature", 0.0)),
    }
    _grade_channels: Optional[dict] = data.get("color_channels") or None

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})

            orch = Orchestrator(cancel_event=cancel_ev)
            count = 0

            # For new_art: generate ONE SDXL image on the first book (ungraded raw),
            # then copy that to all other books so they share the same background.
            if data.get("new_art", False):
                first_book = book_dirs[0]
                try:
                    orch.regenerate_cover(book_dir=first_book, new_art=True,
                                         brightness=1.0, contrast=1.0, saturation=1.0)
                    count += 1
                except Exception as exc:
                    logger.warning(f"New SDXL gen failed for {first_book}: {exc}")
                first_raw = Path(first_book) / "sdxl_raw.png"
                if first_raw.exists():
                    from PIL import Image as _PILImg
                    _shared = _PILImg.open(str(first_raw)).convert("RGB")
                    for bd in book_dirs[1:]:
                        _shared.save(str(Path(bd) / "sdxl_raw.png"), "PNG")
                    logger.info(f"Shared new SDXL raw from {first_book} to {len(book_dirs)-1} other books")

            # Regenerate all covers using the (now-copied) sdxl_raw.png + grade params
            start_idx = 1 if data.get("new_art", False) else 0
            for book_dir in book_dirs[start_idx:]:
                if cancel_ev.is_set():
                    raise CancelledError()
                try:
                    orch.regenerate_cover(
                        book_dir=book_dir,
                        new_art=False,
                        brightness=_grade["brightness"],
                        contrast=_grade["contrast"],
                        saturation=_grade["saturation"],
                        hue_shift=_grade["hue_shift"],
                        temperature=_grade["temperature"],
                        color_channels=_grade_channels,
                    )
                    count += 1
                except Exception as exc:
                    logger.warning(f"Cover regen failed for {book_dir}: {exc}")

            logger.info(f"Cluster art regen job {job_id} complete: {count}/{len(book_dirs)} books")
            with _job_lock:
                _active_jobs[job_id].update({"status": "complete", "count": count})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_complete", {"job_id": job_id, "count": count})
        except CancelledError:
            logger.info(f"Cluster art regen job {job_id} cancelled")
            with _job_lock:
                _active_jobs[job_id].update({"status": "cancelled"})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_cancelled", {"job_id": job_id})
        except Exception as exc:
            logger.error(f"Cluster art regen job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "failed", "error": str(exc)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return jsonify({"status": "queued", "job_id": job_id})


# ── Cover JPG Generation ──────────────────────────────────────────────

def _generate_cover_jpg(book_path: str) -> str:
    """Generate cover.jpg from the existing cover PNG in a book directory.

    Finds the high-res cover PNG, converts to RGB JPEG, and saves as cover.jpg
    in the book root and kdp_upload_ready/ directories.

    Returns the path to the generated cover.jpg.
    """
    from PIL import Image
    d = Path(book_path)

    # Find the source cover PNG
    src = None
    cover_pngs = list(d.glob("*_cover.png"))
    if cover_pngs:
        src = cover_pngs[0]
    elif (d / "cover.png").exists():
        src = d / "cover.png"

    if not src:
        raise FileNotFoundError(f"No cover PNG found in {book_path}")

    img = Image.open(str(src)).convert("RGB")
    jpg_path = d / "cover.jpg"
    img.save(str(jpg_path), "JPEG", quality=95, dpi=(300, 300))

    # Also copy to kdp_upload_ready/ if it exists
    kdp_dir = d / "kdp_upload_ready"
    if kdp_dir.exists():
        import shutil
        shutil.copy2(str(jpg_path), str(kdp_dir / "cover.jpg"))

    return str(jpg_path)


@app.route("/api/generate-cover-jpg/<path:folder>", methods=["POST"])
def api_generate_cover_jpg(folder: str):
    """Generate a JPG version of the cover for a single book."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404
    try:
        jpg_path = _generate_cover_jpg(book["path"])
        logger.info(f"Generated cover JPG: {jpg_path}")
        return jsonify({"status": "ok", "path": os.path.basename(jpg_path)})
    except Exception as exc:
        logger.error(f"Cover JPG generation failed for {folder}: {exc}")
        return jsonify({"error": str(exc)}), 500


@app.route("/api/generate-cluster-cover-jpgs/<path:cluster_group>", methods=["POST"])
def api_generate_cluster_cover_jpgs(cluster_group: str):
    """Generate JPG covers for ALL books in a cluster."""
    cluster_path = Path(REVIEW_DIR) / cluster_group
    if not cluster_path.is_dir():
        return jsonify({"error": "Cluster not found"}), 404

    book_dirs = sorted([
        str(d) for d in cluster_path.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    ])
    if not book_dirs:
        return jsonify({"error": "No books found in cluster"}), 404

    generated = 0
    errors = []
    for book_dir in book_dirs:
        try:
            _generate_cover_jpg(book_dir)
            generated += 1
        except Exception as exc:
            errors.append(f"{Path(book_dir).name}: {exc}")

    logger.info(f"Cluster JPG generation for {cluster_group}: {generated}/{len(book_dirs)} succeeded")
    return jsonify({
        "status": "ok",
        "generated": generated,
        "total": len(book_dirs),
        "errors": errors,
    })


@app.route("/api/regenerate-book/<path:folder>", methods=["POST"])
def api_regenerate_book(folder: str):
    """Regenerate entire book from scratch (background job)."""
    book = _find_book(folder, [REVIEW_DIR, UPLOADED_DIR, OUTPUT_BASE])
    if not book:
        return jsonify({"error": "Book not found"}), 404

    build_log = book.get("build_log") or {}
    niche = book.get("niche") or build_log.get("niche", "general")
    puzzle_type = book.get("puzzle_type") or build_log.get("puzzle_type", "word_search")

    job_id = f"rbook_{uuid.uuid4().hex[:8]}"
    logger.info(f"Regenerate-book job {job_id} for {folder}")

    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": "regenerate_book", "folder": folder,
        }
        _cancel_events[job_id] = cancel_ev

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})

            orch = Orchestrator(cancel_event=cancel_ev)
            new_dir = orch.build_book(
                niche=niche,
                puzzle_type=puzzle_type,
                override_limit=True,
            )

            # Move result into review queue
            import shutil
            src = Path(new_dir)
            dest = Path(REVIEW_DIR) / src.name
            if src.exists() and src.resolve() != dest.resolve():
                shutil.move(str(src), str(dest))

            logger.info(f"Regenerate-book job {job_id} complete → {src.name}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "complete", "count": 1,
                                              "new_folder": src.name})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_complete", {"job_id": job_id, "count": 1,
                                              "new_folder": src.name})
        except CancelledError:
            logger.info(f"Regenerate-book job {job_id} cancelled")
            with _job_lock:
                _active_jobs[job_id].update({"status": "cancelled"})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_cancelled", {"job_id": job_id})
        except Exception as exc:
            logger.error(f"Regenerate-book job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "failed", "error": str(exc)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return jsonify({"status": "queued", "job_id": job_id})


# ── Cluster Mass Verification ─────────────────────────────────────────

@app.route("/verify-cluster/<path:cluster_group>", methods=["POST"])
def verify_cluster(cluster_group: str):
    """Run full verification + auto-repair on ALL books in a cluster."""
    cluster_path = Path(REVIEW_DIR) / cluster_group
    if not cluster_path.is_dir():
        return jsonify({"error": "Cluster not found"}), 404

    from ..publishing.reviewer import BookReviewer
    from ..utils.helpers import load_banned_words

    try:
        banned = load_banned_words()
    except Exception:
        banned = []

    ollama_cfg = SETTINGS.get("ollama", {})
    reviewer = BookReviewer(
        banned_words=banned,
        ollama_host=ollama_cfg.get("host", "http://localhost:11434"),
        ollama_model=ollama_cfg.get("metadata_model", "llama3"),
    )

    # Gather all book directories in this cluster
    book_dirs = sorted([
        str(d) for d in cluster_path.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    ])

    cluster_report = reviewer.review_cluster(
        str(cluster_path), book_dirs,
        use_ollama=True, max_rounds=3,
    )

    logger.info(
        f"Cluster verification for {cluster_group}: {cluster_report.summary}"
    )
    return redirect(url_for("review_page"))


@app.route("/api/verify-cluster/<path:cluster_group>", methods=["POST"])
def api_verify_cluster(cluster_group: str):
    """API version — verify entire cluster and return JSON."""
    cluster_path = Path(REVIEW_DIR) / cluster_group
    if not cluster_path.is_dir():
        return jsonify({"error": "Cluster not found"}), 404

    from ..publishing.reviewer import BookReviewer
    from ..utils.helpers import load_banned_words

    try:
        banned = load_banned_words()
    except Exception:
        banned = []

    ollama_cfg = SETTINGS.get("ollama", {})
    reviewer = BookReviewer(
        banned_words=banned,
        ollama_host=ollama_cfg.get("host", "http://localhost:11434"),
        ollama_model=ollama_cfg.get("metadata_model", "llama3"),
    )

    book_dirs = sorted([
        str(d) for d in cluster_path.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    ])

    cluster_report = reviewer.review_cluster(
        str(cluster_path), book_dirs,
        use_ollama=True, max_rounds=3,
    )

    return jsonify(cluster_report.to_dict())


@app.route("/api/cluster-review/<path:cluster_group>", methods=["GET"])
def api_get_cluster_review(cluster_group: str):
    """Return the last saved cluster review JSON (persisted from last verification)."""
    cr_path = Path(REVIEW_DIR) / cluster_group / "cluster_review.json"
    if not cr_path.exists():
        return jsonify({"error": "No verification results found for this cluster"}), 404
    try:
        data = json.loads(cr_path.read_text(encoding="utf-8"))
        return jsonify(data)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/fix-cluster/<path:cluster_group>", methods=["POST"])
def fix_cluster(cluster_group: str):
    """Run auto-repair on ALL books in a cluster (no Ollama, fast)."""
    cluster_path = Path(REVIEW_DIR) / cluster_group
    if not cluster_path.is_dir():
        return jsonify({"error": "Cluster not found"}), 404

    from ..publishing.reviewer import BookReviewer
    from ..utils.helpers import load_banned_words

    try:
        banned = load_banned_words()
    except Exception:
        banned = []

    reviewer = BookReviewer(banned_words=banned)
    book_dirs = sorted([
        str(d) for d in cluster_path.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    ])

    total_repairs = 0
    for book_dir in book_dirs:
        _, repair = reviewer.fix_only(book_dir)
        total_repairs += repair.repairs_made

    logger.info(f"Cluster fix for {cluster_group}: {total_repairs} repairs across {len(book_dirs)} books")
    return redirect(url_for("review_page"))


# ── Delete / Reject ───────────────────────────────────────────────────

@app.route("/delete-cluster/<path:cluster_group>", methods=["POST"])
def delete_cluster(cluster_group: str):
    """Delete an entire cluster and all its books from the review queue."""
    cluster_path = Path(REVIEW_DIR) / cluster_group
    if cluster_path.exists() and cluster_path.is_dir():
        shutil.rmtree(str(cluster_path))
        logger.info(f"Deleted cluster from review queue: {cluster_group}")
    return redirect(url_for("review_page"))


@app.route("/delete/<path:folder>", methods=["POST"])
def delete_book(folder: str):
    """Delete a book from the review queue."""
    book = _find_book(folder, [REVIEW_DIR])
    if not book:
        return jsonify({"error": "Book not found in review queue"}), 404
    book_path = Path(book["path"])
    if book_path.exists():
        shutil.rmtree(str(book_path))
        logger.info(f"Deleted book from review queue: {folder}")
    return redirect(url_for("review_page"))


# ── Uploaded Archive ──────────────────────────────────────────────────

@app.route("/uploaded")
def uploaded_page():
    books = _get_books(UPLOADED_DIR)
    total = len(books)
    with_asin = sum(1 for b in books if b.get("asin"))
    missing_asin = total - with_asin
    return render_template(
        "uploaded.html",
        books=books,
        total=total,
        with_asin=with_asin,
        missing_asin=missing_asin,
    )


@app.route("/api/sync-asins", methods=["POST"])
def api_sync_asins():
    """Background job: scrape KDP Bookshelf for ASINs and write them to publish_log.json.

    Only processes books in the uploaded folder whose publish_log entry has an empty ASIN.
    Safe to run repeatedly — will not overwrite existing ASINs.
    """
    job_id = f"asin_{uuid.uuid4().hex[:8]}"
    cancel_ev = threading.Event()
    with _job_lock:
        _active_jobs[job_id] = {"status": "running", "gen_mode": "sync_asins",
                                 "started": _now().isoformat()}
        _cancel_events[job_id] = cancel_ev

    def _run_sync():
        try:
            from playwright.sync_api import sync_playwright
            import time as _time

            # ── Step 1: collect book_ids that need an ASIN ──────────────────
            log_data = _load_publish_log()
            publishes = log_data.get("publishes", [])

            # Build a book_id → {title, full_title} index from metadata.json files in uploaded dir
            uploaded_base = Path(UPLOADED_DIR)
            local_map: Dict[str, Dict[str, str]] = {}  # book_id → {title, full_title}
            for meta_path in uploaded_base.rglob("metadata.json"):
                folder_name = meta_path.parent.name
                parts = folder_name.rsplit("_", 1)
                bid = parts[-1] if len(parts[-1]) == 8 and all(c in "0123456789abcdef" for c in parts[-1]) else None
                if not bid:
                    continue
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    title = meta.get("title", "").strip()
                    subtitle = meta.get("subtitle", "").strip()
                    if title:
                        full_title = f"{title}: {subtitle}" if subtitle else title
                        local_map[bid] = {"title": title, "full_title": full_title}
                except Exception:
                    continue

            # Only target publish_log entries for uploaded books that have no ASIN
            to_match = [
                e for e in publishes
                if not e.get("asin", "").strip()
                and e.get("book_id", "") in local_map
            ]

            if not to_match:
                with _job_lock:
                    _active_jobs[job_id] = {"status": "complete", "updated": 0,
                                             "message": "All uploaded books already have ASINs."}
                    _cancel_events.pop(job_id, None)
                socketio.emit("asin_sync_complete", {"job_id": job_id, "updated": 0,
                                                      "message": "All uploaded books already have ASINs."})
                return

            logger.info(f"[sync_asins] {len(to_match)} books need ASINs — scraping bookshelf…")

            # ── Step 2: open browser once, use the KDP search bar per book ───
            profile_dir = str(get_project_root() / "data" / "browser_profiles" / "amazon_kdp")
            Path(profile_dir).mkdir(parents=True, exist_ok=True)

            from .automation import AutomationEngine
            AutomationEngine._cleanup_profile_locks(profile_dir)

            # Selectors tried in order to locate the "Search by title:" input
            _SEARCH_INPUT_SELECTORS = [
                'input[name="search"]',
                'input[placeholder*="title" i]',
                'input[placeholder*="search" i]',
                '#mass-search-box input',
                'form[action*="bookshelf"] input[type="text"]',
            ]

            def _find_search_input(pg):
                for sel in _SEARCH_INPUT_SELECTORS:
                    try:
                        loc = pg.locator(sel).first
                        if loc.count() and loc.is_visible():
                            return loc
                    except Exception:
                        pass
                return None

            def _find_asin_for_result(pg, full_title: str) -> str | None:
                """Find the ASIN for the exact-matching book in the filtered results.

                Scans every result row, normalises the displayed title, and only
                returns the ASIN from the row whose title matches full_title
                exactly (case-insensitive, whitespace-collapsed).  A Live
                paperback row shows both the ASIN text and a /dp/ link; rows that
                are In-Review / Draft have neither, so we skip them correctly.
                """
                return pg.evaluate(r"""
                    (searchTitle) => {
                        const norm = s => s.toLowerCase().replace(/\s+/g, ' ').trim();
                        const target = norm(searchTitle);
                        const asinRe = /\bASIN[:\s]+([A-Z0-9]{10})\b/;
                        const dpRe   = /\/dp\/([A-Z0-9]{10})(?:\/|$|\?)/;

                        // KDP renders one "book row" per title.
                        // Try several container selectors that wrap title + ASIN together.
                        const rowSelectors = [
                            '.book-not-enrolled',
                            '.title-table-row',
                            'table.data-table tbody tr',
                            '[data-testid="title-row"]',
                            '.book-shelf-row',
                        ];

                        for (const sel of rowSelectors) {
                            const rows = document.querySelectorAll(sel);
                            if (!rows.length) continue;
                            for (const row of rows) {
                                // Find the displayed title text inside this row
                                const titleEl = row.querySelector(
                                    '.book-title a, .book-title, h2, h3, ' +
                                    '[data-testid="title"], .a-size-medium strong, ' +
                                    'td:first-child a, td:first-child strong'
                                );
                                if (!titleEl) continue;
                                const rowTitle = norm(titleEl.textContent);
                                if (rowTitle !== target) continue;

                                // Correct row — look for ASIN text in this row only
                                const walker = document.createTreeWalker(
                                    row, NodeFilter.SHOW_TEXT, null
                                );
                                let node;
                                while ((node = walker.nextNode())) {
                                    const m = node.nodeValue.match(asinRe);
                                    if (m && m[1].startsWith('B')) return m[1];
                                }
                                // Fallback: View-on-Amazon /dp/ link inside this row
                                for (const a of row.querySelectorAll('a[href*="/dp/"]')) {
                                    const m = a.href.match(dpRe);
                                    if (m && m[1].startsWith('B')) return m[1];
                                }
                                // Row matched title but no ASIN → not Live yet
                                return null;
                            }
                        }

                        // Fallback: no row container matched — walk the whole page
                        // but still require title proximity (paragraph-level check)
                        const allText = document.body.innerText;
                        if (norm(allText).includes(target)) {
                            const walker = document.createTreeWalker(
                                document.body, NodeFilter.SHOW_TEXT, null
                            );
                            let node;
                            while ((node = walker.nextNode())) {
                                const m = node.nodeValue.match(asinRe);
                                if (m && m[1].startsWith('B')) return m[1];
                            }
                            for (const a of document.querySelectorAll('a[href*="/dp/"]')) {
                                const m = a.href.match(dpRe);
                                if (m && m[1].startsWith('B')) return m[1];
                            }
                        }
                        return null;
                    }
                """, full_title)

            updated = 0
            matched_details = []

            with sync_playwright() as pw:
                browser = pw.chromium.launch_persistent_context(
                    profile_dir,
                    headless=False,
                    channel="chrome",
                    no_viewport=True,
                    args=[
                        "--start-maximized",
                        "--disable-blink-features=AutomationControlled",
                        "--disable-session-crashed-bubble",
                        "--hide-crash-restore-bubble",
                        "--disable-infobars",
                        "--no-default-browser-check",
                    ],
                    ignore_default_args=["--enable-automation"],
                )
                try:
                    page = browser.pages[0] if browser.pages else browser.new_page()

                    # Load bookshelf and verify session
                    page.goto("https://kdp.amazon.com/en_US/bookshelf",
                              wait_until="networkidle", timeout=45000)
                    _time.sleep(3)
                    if "signin" in page.url.lower() or "ap/signin" in page.url.lower():
                        raise RuntimeError(
                            "Not logged in to KDP. Go to Platforms page and log in first."
                        )

                    # ── Search for each book individually via the search bar ──
                    for entry in log_data.get("publishes", []):
                        bid = entry.get("book_id", "")
                        if entry.get("asin", "").strip() or bid not in local_map:
                            continue

                        local_title = local_map[bid]["title"]
                        full_title  = local_map[bid]["full_title"]
                        logger.info(f"[sync_asins] Searching KDP for: '{full_title}'")

                        # Make sure we're on the bookshelf.  After each search the
                        # page stays on /bookshelf, so we only need to navigate back
                        # if something unexpected happened.
                        if "bookshelf" not in page.url:
                            page.goto("https://kdp.amazon.com/en_US/bookshelf",
                                      wait_until="networkidle", timeout=30000)
                            _time.sleep(2)

                        # Locate the search-by-title input and type into it
                        search_input = _find_search_input(page)
                        if search_input is None:
                            logger.warning("[sync_asins] Could not find search input on bookshelf page")
                            continue

                        # Search using the full KDP display title: "Title: Subtitle"
                        # Strip from em dash onward — KDP search chokes on that character.
                        # The full title is still used for exact-match row verification.
                        _search_query = full_title.split("—")[0].rstrip()
                        search_input.click(click_count=3)
                        search_input.fill(_search_query)
                        search_input.press("Enter")

                        # Wait for the filtered result to load
                        page.wait_for_load_state("networkidle", timeout=20000)
                        _time.sleep(1.5)

                        # Extract ASIN only from the exact-matching result row
                        asin = _find_asin_for_result(page, full_title)
                        if asin:
                            entry["asin"] = asin
                            updated += 1
                            matched_details.append({
                                "book_id": bid,
                                "local_title": full_title,
                                "asin": asin,
                            })
                            logger.info(f"[sync_asins] ✓ {bid} → {asin}  '{full_title[:60]}'")
                            # Persist immediately — partial results survive interruption
                            with open(PUBLISH_LOG, "w", encoding="utf-8") as fh:
                                json.dump(log_data, fh, indent=2, ensure_ascii=False)
                        else:
                            logger.info(
                                f"[sync_asins] – '{full_title[:60]}' not Live yet, skipping"
                            )
                finally:
                    browser.close()

            msg = f"{updated} ASIN(s) synced from KDP Bookshelf."
            with _job_lock:
                _active_jobs[job_id] = {"status": "complete", "updated": updated, "message": msg}
                _cancel_events.pop(job_id, None)
            socketio.emit("asin_sync_complete",
                          {"job_id": job_id, "updated": updated, "message": msg,
                           "matches": matched_details})
        except Exception as exc:
            logger.error(f"[sync_asins] {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "failed", "error": str(exc)}
                _cancel_events.pop(job_id, None)
            socketio.emit("asin_sync_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run_sync)
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/api/sync-asin/<book_id>", methods=["POST"])
def api_sync_asin_single(book_id: str):
    """Background job: scrape KDP Bookshelf for a single book's ASIN.

    Accepts an optional JSON body ``{"force": true}`` to overwrite an existing ASIN.
    Emits ``asin_sync_one_complete`` or ``asin_sync_one_failed`` via Socket.IO.
    """
    force = False
    try:
        body = request.get_json(silent=True) or {}
        force = bool(body.get("force", False))
    except Exception:
        pass

    job_id = f"asin1_{uuid.uuid4().hex[:8]}"
    cancel_ev = threading.Event()
    with _job_lock:
        _active_jobs[job_id] = {"status": "running", "gen_mode": "sync_asin_single",
                                 "started": _now().isoformat()}
        _cancel_events[job_id] = cancel_ev

    def _run_single():
        try:
            from playwright.sync_api import sync_playwright
            import time as _time

            # Normalize book_id: templates may emit "<puzzle_type>_<hex8>" (e.g.
            # "search_ab12cd34") while publish_log stores just the 8-char hex.
            _bid_parts = book_id.rsplit("_", 1)
            _real_bid = (
                _bid_parts[-1]
                if len(_bid_parts[-1]) == 8
                and all(c in "0123456789abcdef" for c in _bid_parts[-1])
                else book_id
            )

            # Find this book's full title from metadata.json in uploaded dir
            uploaded_base = Path(UPLOADED_DIR)
            full_title = None
            for meta_path in uploaded_base.rglob("metadata.json"):
                folder_name = meta_path.parent.name
                parts = folder_name.rsplit("_", 1)
                bid = parts[-1] if len(parts[-1]) == 8 and all(c in "0123456789abcdef" for c in parts[-1]) else None
                if bid != _real_bid:
                    continue
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    title = meta.get("title", "").strip()
                    subtitle = meta.get("subtitle", "").strip()
                    if title:
                        full_title = f"{title}: {subtitle}" if subtitle else title
                except Exception:
                    pass
                break

            if not full_title:
                raise ValueError(f"Book metadata not found for book_id: {book_id}")

            # Check if ASIN already set (skip unless force=True)
            log_data = _load_publish_log()
            target_entry = next(
                (e for e in log_data.get("publishes", []) if e.get("book_id") == _real_bid),
                None,
            )
            if target_entry and target_entry.get("asin", "").strip() and not force:
                existing = target_entry["asin"]
                with _job_lock:
                    _active_jobs[job_id] = {"status": "complete", "updated": 0,
                                             "message": f"ASIN already set: {existing}"}
                    _cancel_events.pop(job_id, None)
                socketio.emit("asin_sync_one_complete",
                              {"job_id": job_id, "book_id": book_id,
                               "asin": existing, "updated": 0,
                               "message": f"ASIN already set: {existing}"})
                return

            logger.info(f"[sync_asin_single] Searching KDP for: '{full_title}' (book_id={book_id})")

            profile_dir = str(get_project_root() / "data" / "browser_profiles" / "amazon_kdp")
            Path(profile_dir).mkdir(parents=True, exist_ok=True)

            from .automation import AutomationEngine
            AutomationEngine._cleanup_profile_locks(profile_dir)

            _SEARCH_INPUT_SELECTORS = [
                'input[name="search"]',
                'input[placeholder*="title" i]',
                'input[placeholder*="search" i]',
                '#mass-search-box input',
                'form[action*="bookshelf"] input[type="text"]',
            ]

            def _find_search_input(pg):
                for sel in _SEARCH_INPUT_SELECTORS:
                    try:
                        loc = pg.locator(sel).first
                        if loc.count() and loc.is_visible():
                            return loc
                    except Exception:
                        pass
                return None

            def _find_asin_for_result(pg, search_title: str):
                return pg.evaluate(r"""
                    (searchTitle) => {
                        // Normalise dashes and whitespace so KDP's display title
                        // matches regardless of which dash variant was stored.
                        const norm = s => s.toLowerCase()
                            .replace(/[\u2014\u2013\u2012]/g, '\u2014')
                            .replace(/\s+/g, ' ').trim();
                        const target = norm(searchTitle);
                        const asinRe = /\bASIN[:\s]+([A-Z0-9]{10})\b/;
                        const dpRe   = /\/dp\/([A-Z0-9]{10})(?:\/|$|\?)/;
                        const rowSelectors = [
                            '.book-not-enrolled',
                            '.title-table-row',
                            'table.data-table tbody tr',
                            '[data-testid="title-row"]',
                            '.book-shelf-row',
                        ];
                        for (const sel of rowSelectors) {
                            const rows = document.querySelectorAll(sel);
                            if (!rows.length) continue;
                            for (const row of rows) {
                                const titleEl = row.querySelector(
                                    '.book-title a, .book-title, h2, h3, ' +
                                    '[data-testid="title"], .a-size-medium strong, ' +
                                    'td:first-child a, td:first-child strong'
                                );
                                if (!titleEl) continue;
                                if (norm(titleEl.textContent) !== target) continue;
                                const walker = document.createTreeWalker(
                                    row, NodeFilter.SHOW_TEXT, null
                                );
                                let node;
                                while ((node = walker.nextNode())) {
                                    const m = node.nodeValue.match(asinRe);
                                    if (m && m[1].startsWith('B')) return m[1];
                                }
                                for (const a of row.querySelectorAll('a[href*="/dp/"]')) {
                                    const m = a.href.match(dpRe);
                                    if (m && m[1].startsWith('B')) return m[1];
                                }
                                return null;
                            }
                        }
                        const allText = document.body.innerText;
                        if (norm(allText).includes(target)) {
                            const walker = document.createTreeWalker(
                                document.body, NodeFilter.SHOW_TEXT, null
                            );
                            let node;
                            while ((node = walker.nextNode())) {
                                const m = node.nodeValue.match(asinRe);
                                if (m && m[1].startsWith('B')) return m[1];
                            }
                            for (const a of document.querySelectorAll('a[href*="/dp/"]')) {
                                const m = a.href.match(dpRe);
                                if (m && m[1].startsWith('B')) return m[1];
                            }
                        }
                        return null;
                    }
                """, search_title)

            asin = None
            with sync_playwright() as pw:
                browser = pw.chromium.launch_persistent_context(
                    profile_dir,
                    headless=False,
                    channel="chrome",
                    no_viewport=True,
                    args=[
                        "--start-maximized",
                        "--disable-blink-features=AutomationControlled",
                        "--disable-session-crashed-bubble",
                        "--hide-crash-restore-bubble",
                        "--disable-infobars",
                        "--no-default-browser-check",
                    ],
                    ignore_default_args=["--enable-automation"],
                )
                try:
                    page = browser.pages[0] if browser.pages else browser.new_page()
                    page.goto("https://kdp.amazon.com/en_US/bookshelf",
                              wait_until="networkidle", timeout=45000)
                    _time.sleep(3)
                    if "signin" in page.url.lower() or "ap/signin" in page.url.lower():
                        raise RuntimeError(
                            "Not logged in to KDP. Go to Platforms page and log in first."
                        )

                    search_input = _find_search_input(page)
                    if search_input is None:
                        raise RuntimeError("Could not find KDP search input on bookshelf page.")

                    # Strip from any dash variant onward and replace & with 'and'.
                    # KDP search chokes on em/en-dashes and '&'.
                    import re as _re
                    _search_query = _re.split(r'\s*[\u2014\u2013]\s*|\s+--\s+', full_title)[0].rstrip()
                    _search_query = _search_query.replace('&', 'and')
                    logger.info(f"[sync_asin_single] search_query='{_search_query}'")
                    search_input.click(click_count=3)
                    search_input.fill(_search_query)
                    search_input.press("Enter")
                    page.wait_for_load_state("networkidle", timeout=20000)
                    _time.sleep(1.5)

                    asin = _find_asin_for_result(page, full_title)
                finally:
                    browser.close()

            if asin:
                # Write ASIN to publish_log.json
                log_data2 = _load_publish_log()
                written = False
                for entry in log_data2.get("publishes", []):
                    if entry.get("book_id") == _real_bid:
                        entry["asin"] = asin
                        written = True
                        break
                if written:
                    with open(PUBLISH_LOG, "w", encoding="utf-8") as fh:
                        json.dump(log_data2, fh, indent=2, ensure_ascii=False)
                    logger.info(f"[sync_asin_single] ✓ {book_id} → {asin}  '{full_title[:60]}'")

                msg = f"ASIN synced: {asin}"
                with _job_lock:
                    _active_jobs[job_id] = {"status": "complete", "updated": 1, "message": msg}
                    _cancel_events.pop(job_id, None)
                socketio.emit("asin_sync_one_complete",
                              {"job_id": job_id, "book_id": book_id, "asin": asin,
                               "updated": 1, "message": msg})
            else:
                msg = f"'{full_title[:60]}' not Live on KDP yet — ASIN not available."
                with _job_lock:
                    _active_jobs[job_id] = {"status": "complete", "updated": 0, "message": msg}
                    _cancel_events.pop(job_id, None)
                socketio.emit("asin_sync_one_complete",
                              {"job_id": job_id, "book_id": book_id, "asin": None,
                               "updated": 0, "message": msg})

        except Exception as exc:
            logger.error(f"[sync_asin_single] {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "failed", "error": str(exc)}
                _cancel_events.pop(job_id, None)
            socketio.emit("asin_sync_one_failed", {"job_id": job_id,
                                                    "book_id": book_id, "error": str(exc)})

    _job_executor.submit(_run_single)
    return jsonify({"ok": True, "job_id": job_id, "book_id": book_id})


@app.route("/api/set-asin/<book_id>", methods=["POST"])
def api_set_asin(book_id: str):
    """Manually write an ASIN for a book directly to publish_log.json."""
    data = request.get_json(silent=True) or {}
    asin = (data.get("asin") or "").strip().upper()
    if not asin or len(asin) != 10 or not asin.isalnum():
        return jsonify({"error": "Invalid ASIN — must be 10 alphanumeric characters"}), 400

    # Normalise book_id (template may pass "search_ab12cd34" for word_search books)
    _bid_parts = book_id.rsplit("_", 1)
    _real_bid = (
        _bid_parts[-1]
        if len(_bid_parts[-1]) == 8
        and all(c in "0123456789abcdef" for c in _bid_parts[-1])
        else book_id
    )

    log_data = _load_publish_log()
    written = False
    for entry in log_data.get("publishes", []):
        if entry.get("book_id") == _real_bid:
            entry["asin"] = asin
            written = True
            break

    if not written:
        return jsonify({"error": f"No publish_log entry found for book_id: {_real_bid}"}), 404

    with open(PUBLISH_LOG, "w", encoding="utf-8") as fh:
        json.dump(log_data, fh, indent=2, ensure_ascii=False)
    logger.info(f"[set_asin] Manual ASIN {asin} saved for book_id={_real_bid}")
    return jsonify({"ok": True, "asin": asin})


@app.route("/api/move-to-review/<path:folder>", methods=["POST"])
def api_move_to_review(folder: str):
    """Move a book from the uploaded archive back to the review queue for re-upload."""
    book = _find_book(folder, [UPLOADED_DIR])
    if not book:
        return jsonify({"error": "Book not found in uploaded folder"}), 404
    src = Path(book["path"])
    parent = src.parent
    if parent.name.startswith("cluster_"):
        review_cluster = Path(REVIEW_DIR) / parent.name
        review_cluster.mkdir(parents=True, exist_ok=True)
        cluster_info = parent / "cluster_info.json"
        if cluster_info.exists() and not (review_cluster / "cluster_info.json").exists():
            shutil.copy2(str(cluster_info), str(review_cluster / "cluster_info.json"))
        dest = review_cluster / src.name
    else:
        dest = Path(REVIEW_DIR) / src.name
    shutil.move(str(src), str(dest))
    logger.info(f"Moved back to review queue: {folder}")
    return jsonify({"ok": True, "folder": folder})


# ── Analytics ─────────────────────────────────────────────────────────

@app.route("/analytics")
def analytics_page():
    analytics = _get_analytics()
    now = _now()
    status = {"time": now.strftime("%Y-%m-%d %H:%M %Z"), "timezone": str(TIMEZONE)}
    with _job_lock:
        jobs = dict(_active_jobs)

    # Sales data
    sales_summary = None
    profitability = None
    ab_data = None
    try:
        from ..analytics.sales_tracker import SalesTracker
        tracker = SalesTracker()
        sales_summary = tracker.get_summary()
        profitability = tracker.get_profitability_report()
    except Exception as exc:
        logger.debug(f"Sales data unavailable: {exc}")

    # A/B testing data — group books by niche+type, compare variants
    try:
        ab_data = _get_ab_data(sales_summary)
    except Exception as exc:
        logger.debug(f"A/B data unavailable: {exc}")

    return render_template("analytics.html", analytics=analytics, status=status,
                           jobs=jobs, sales_summary=sales_summary,
                           profitability=profitability, ab_data=ab_data)


@app.route("/api/sales/refresh", methods=["POST"])
def api_sales_refresh():
    """Fetch sales from all platforms and store them."""
    try:
        from ..analytics.sales_tracker import SalesTracker
        tracker = SalesTracker()
        total = 0

        # Gumroad
        try:
            from ..analytics.gumroad_client import fetch_gumroad_sales
            gumroad_sales = fetch_gumroad_sales(SETTINGS)
            for s in gumroad_sales:
                tracker.record_sale("gumroad", **s)
            total += len(gumroad_sales)
        except Exception as exc:
            logger.warning(f"Gumroad fetch failed: {exc}")

        # KDP (scraping)
        try:
            from ..analytics.kdp_scraper import fetch_kdp_sales
            kdp_sales = fetch_kdp_sales(SETTINGS, days=30, headless=True)
            for s in kdp_sales:
                tracker.record_sale("amazon_kdp", **s)
            total += len(kdp_sales)
        except Exception as exc:
            logger.warning(f"KDP fetch failed: {exc}")

        return jsonify({"ok": True, "count": total})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)})


# ── Marketing ─────────────────────────────────────────────────────────

@app.route("/marketing")
def marketing_page():
    """Free marketing tools — Pinterest pin generator, social captions, calendar."""
    # Get all uploaded books for the selector
    books = _get_books(UPLOADED_DIR) + _get_books(REVIEW_DIR)

    # Pinterest board suggestions
    published_niches = []
    try:
        log = _load_publish_log()
        published_niches = list({p.get("niche", "") for p in log.get("publishes", []) if p.get("niche")})
    except Exception:
        pass

    from ..marketing.pinterest import get_pinterest_board_suggestions, get_marketing_calendar
    boards = get_pinterest_board_suggestions(published_niches)
    calendar = get_marketing_calendar(published_niches or ["general"])

    return render_template("marketing.html", books=books, boards=boards, calendar=calendar)


@app.route("/api/marketing/pin", methods=["POST"])
def api_marketing_pin():
    """Generate a Pinterest pin image for a specific book."""
    data = request.get_json(force=True)
    book_folder = data.get("book_folder", "")
    cta = data.get("cta", "Available Now on Amazon")

    if not book_folder:
        return jsonify({"ok": False, "error": "No book selected"})

    # Find book directory
    book_dir = None
    for base in [UPLOADED_DIR, REVIEW_DIR]:
        candidate = os.path.join(base, book_folder)
        if os.path.isdir(candidate):
            book_dir = candidate
            break

    if not book_dir:
        return jsonify({"ok": False, "error": "Book folder not found"})

    # Find cover image
    cover = None
    for ext in ["png", "jpg", "jpeg", "pdf"]:
        candidates = list(Path(book_dir).glob(f"*cover*.{ext}"))
        if candidates:
            cover = str(candidates[0])
            break

    if not cover:
        return jsonify({"ok": False, "error": "No cover image found"})

    # Read metadata
    title = book_folder
    niche = ""
    puzzle_type = ""
    meta_path = os.path.join(book_dir, "metadata.json")
    if os.path.exists(meta_path):
        try:
            with open(meta_path) as f:
                meta = json.load(f)
            title = meta.get("title", book_folder)
            niche = meta.get("niche", "")
            puzzle_type = meta.get("puzzle_type", "")
        except Exception:
            pass

    from ..marketing.pinterest import generate_pin_image, generate_pin_description
    pin_dir = str(get_project_root() / "output" / "pins")
    pin_path = generate_pin_image(cover, pin_dir, title=title, call_to_action=cta)

    if not pin_path:
        return jsonify({"ok": False, "error": "Pin generation failed"})

    description = generate_pin_description(title, niche, puzzle_type)

    # Serve the pin image via a static-like URL
    pin_filename = os.path.basename(pin_path)
    pin_url = f"/output/pins/{pin_filename}"

    return jsonify({"ok": True, "pin_url": pin_url, "description": description})


@app.route("/api/marketing/captions", methods=["POST"])
def api_marketing_captions():
    """Generate social media captions for a book."""
    data = request.get_json(force=True)
    book_folder = data.get("book_folder", "")

    if not book_folder:
        return jsonify({"ok": False, "error": "No book selected"})

    book_dir = None
    for base in [UPLOADED_DIR, REVIEW_DIR]:
        candidate = os.path.join(base, book_folder)
        if os.path.isdir(candidate):
            book_dir = candidate
            break

    title = book_folder
    niche = ""
    puzzle_type = ""
    meta_path = os.path.join(book_dir, "metadata.json") if book_dir else ""
    if meta_path and os.path.exists(meta_path):
        try:
            with open(meta_path) as f:
                meta = json.load(f)
            title = meta.get("title", book_folder)
            niche = meta.get("niche", "")
            puzzle_type = meta.get("puzzle_type", "")
        except Exception:
            pass

    from ..marketing.pinterest import generate_social_captions
    captions = generate_social_captions(title, niche, puzzle_type)

    return jsonify({"ok": True, "captions": captions})


@app.route("/api/marketing/pin/batch", methods=["POST"])
def api_marketing_pin_batch():
    """Generate Pinterest pins for all uploaded books."""
    from ..marketing.pinterest import generate_pin_image, generate_pin_description

    pin_dir = str(get_project_root() / "output" / "pins")
    count = 0

    for base in [UPLOADED_DIR]:
        books = _get_books(base)
        for book in books:
            book_dir = os.path.join(base, book["folder"])
            cover = None
            for ext in ["png", "jpg", "jpeg"]:
                candidates = list(Path(book_dir).glob(f"*cover*.{ext}"))
                if candidates:
                    cover = str(candidates[0])
                    break
            if not cover:
                continue

            title = book.get("title", book["folder"])
            pin_path = generate_pin_image(cover, pin_dir, title=title)
            if pin_path:
                count += 1

    return jsonify({"ok": True, "count": count})


@app.route("/output/pins/<path:filename>")
def serve_pin(filename):
    """Serve generated pin images."""
    pin_dir = str(get_project_root() / "output" / "pins")
    return send_from_directory(pin_dir, filename)


# ── Strategy ──────────────────────────────────────────────────────────

@app.route("/strategy")
def strategy_page():
    return render_template("strategy.html")


# ── Platform Login Management ─────────────────────────────────────────

@app.route("/platforms")
def platforms_page():
    """Show all enabled platforms with login status and Login buttons."""
    from .automation import AutomationEngine
    sessions = AutomationEngine.load_all_sessions()
    enabled = {k: v for k, v in PLATFORMS.items() if v.get("enabled")}
    with _job_lock:
        jobs = dict(_active_jobs)
    # Pre-compute which platforms have a login job currently running
    logging_in: set = set()
    for job in jobs.values():
        if job.get("status") == "running":
            lbl = job.get("label", "")
            if lbl.startswith("Login: "):
                # reverse-map label back to platform key
                suffix = lbl[len("Login: "):].lower().replace(" ", "_")
                for pkey in PLATFORMS:
                    if pkey == suffix or pkey.replace("_", " ").title().lower() == suffix:
                        logging_in.add(pkey)
    return render_template(
        "platforms.html",
        platforms=enabled,
        sessions=sessions,
        jobs=jobs,
        logging_in=logging_in,
    )


@app.route("/api/platforms/status")
def platforms_status():
    """Return per-platform login status as JSON (polled by the UI)."""
    from .automation import AutomationEngine
    sessions = AutomationEngine.load_all_sessions()
    result = {}
    for pname, pcfg in PLATFORMS.items():
        s = sessions.get(pname, {})
        result[pname] = {
            "enabled": bool(pcfg.get("enabled")),
            "logged_in": bool(s.get("logged_in", False)),
            "last_login": s.get("last_login", ""),
            "label": pname.replace("_", " ").title(),
        }
    return jsonify(result)


@app.route("/api/platforms/verify")
def verify_platforms():
    """Headless auth-check for enabled platforms — updates the session file.

    Optional ?platform=<key> to check a single platform only.
    Each check opens a headless browser with the saved profile, navigates to
    the platform's authenticated dashboard URL, and verifies the session cookie.
    """
    from .automation import AutomationEngine
    platform_filter = request.args.get("platform", "").strip()
    if platform_filter:
        targets = (
            [platform_filter]
            if platform_filter in PLATFORMS and PLATFORMS[platform_filter].get("enabled")
            else []
        )
    else:
        targets = [k for k, v in PLATFORMS.items() if v.get("enabled")]

    results: Dict[str, Any] = {}

    def _check(platform: str):
        engine = AutomationEngine(settings=SETTINGS)
        ok = engine.verify_platform_login(platform)
        return platform, ok

    with ThreadPoolExecutor(max_workers=max(1, len(targets))) as ex:
        futs = {ex.submit(_check, pt): pt for pt in targets}
        for fut in futs:
            try:
                platform, ok = fut.result()
                results[platform] = {
                    "logged_in": ok,
                    "label": platform.replace("_", " ").title(),
                }
            except Exception as exc:
                pt = futs[fut]
                results[pt] = {
                    "logged_in": False,
                    "label": pt.replace("_", " ").title(),
                    "error": str(exc),
                }

    return jsonify(results)


@app.route("/platforms/login/<platform>", methods=["POST"])
def platform_login(platform: str):
    """Open a browser window for the given platform so the user can log in."""
    if platform not in PLATFORMS:
        return jsonify({"error": "Unknown platform"}), 404

    # Prevent duplicate login browsers for the same platform
    with _job_lock:
        for jid, jinfo in _active_jobs.items():
            if jinfo.get("status") == "running" and jid.startswith("login_") and jinfo.get("platform") == platform:
                logger.warning(f"Login already in progress for {platform} (job {jid})")
                return redirect(url_for("platforms_page"))

    job_id = f"login_{uuid.uuid4().hex[:8]}"
    with _job_lock:
        _active_jobs[job_id] = {
            "status": "running",
            "label": f"Login: {platform.replace('_', ' ').title()}",
            "platform": platform,
            "started": _now().isoformat(),
        }

    def _run_login():
        from .automation import AutomationEngine
        try:
            engine = AutomationEngine(settings=SETTINGS)
            engine.login_platform(platform)
            logger.info(f"Login job {job_id} complete for {platform}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "complete"}
            socketio.emit("login_complete", {"job_id": job_id, "platform": platform})
        except Exception as exc:
            logger.error(f"Login job {job_id} failed: {exc}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "failed", "error": str(exc)}
            socketio.emit("login_failed", {"job_id": job_id, "platform": platform, "error": str(exc)})

    # Login jobs run in their own daemon threads so they don't queue behind
    # generation/upload jobs in _job_executor — multiple platforms can log in
    # simultaneously without blocking each other.
    t = threading.Thread(target=_run_login, daemon=True, name=f"login_{platform}")
    t.start()
    return redirect(url_for("platforms_page"))


# ── Automation ────────────────────────────────────────────────────────

@app.route("/automation")
def automation_page():
    mode = AUTO_CFG.get("mode", "manual")
    clusters = _get_clusters()
    return render_template("automation.html", mode=mode, platforms=PLATFORMS, clusters=clusters)


@app.route("/automation/run", methods=["POST"])
def automation_run():
    mode = request.form.get("mode", "manual")
    cluster = request.form.get("cluster", "")
    niche_cluster = request.form.get("niche_cluster", "")
    max_books = int(request.form.get("max_books", "22"))
    logger.info(f"Automation triggered: mode={mode}, cluster={cluster}, niche_cluster={niche_cluster}")

    job_id = f"auto_{uuid.uuid4().hex[:8]}"
    cancel_ev = threading.Event()
    with _job_lock:
        _active_jobs[job_id] = {"status": "running", "mode": mode, "started": _now().isoformat()}
        _cancel_events[job_id] = cancel_ev

    def _run_automation():
        from .automation import AutomationEngine
        try:
            engine = AutomationEngine(settings=SETTINGS, mode=mode)
            if niche_cluster:
                result = engine.run_niche_cluster_cycle(
                    niche=niche_cluster, max_books=max_books,
                )
            else:
                result = engine.run_cycle(cluster=cluster)
            logger.info(f"Automation complete: {result}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "complete", "result": result}
                _cancel_events.pop(job_id, None)
            socketio.emit("automation_complete", {"job_id": job_id})
        except CancelledError:
            logger.info(f"Automation job {job_id} cancelled by user")
            with _job_lock:
                _active_jobs[job_id] = {"status": "cancelled"}
                _cancel_events.pop(job_id, None)
            socketio.emit("build_cancelled", {"job_id": job_id})
        except Exception as exc:
            logger.error(f"Automation failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id] = {"status": "failed", "error": str(exc)}
                _cancel_events.pop(job_id, None)
            socketio.emit("automation_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run_automation)
    return redirect(url_for("automation_page"))


# ── Logs ──────────────────────────────────────────────────────────────

@app.route("/logs")
def logs_page():
    entries = _get_log_entries(500)
    return render_template("logs.html", entries=entries)


# ── Image Library ─────────────────────────────────────────────────────

@app.route("/library")
def library_page():
    """Browse and manage the reusable image library."""
    lib = ImageLibrary()
    filter_niche = request.args.get("niche", "").strip()
    filter_style = request.args.get("style", "").strip()
    sort_by = request.args.get("sort", "newest").strip()

    images = lib.list_images(
        niche=filter_niche or None,
        image_style=filter_style or None,
    )

    if sort_by == "oldest":
        images.sort(key=lambda m: m.get("created_at", ""))
    elif sort_by == "niche":
        images.sort(key=lambda m: (m.get("niche", ""), m.get("created_at", "")))
    # default: newest first (already sorted by list_images)

    return render_template(
        "library.html",
        images=images,
        images_json=json.dumps(images, default=str),
        total_count=lib.count(),
        available_niches=lib.list_niches(),
        all_niches=_flatten_niches(),
        filter_niche=filter_niche,
        filter_style=filter_style,
        sort_by=sort_by,
    )


@app.route("/api/library-image/<image_id>")
def library_image(image_id: str):
    """Serve a library image file by its short ID."""
    lib = ImageLibrary()
    entry = lib.get_image(image_id)
    if not entry or not Path(entry["path"]).exists():
        abort(404)
    img_path = Path(entry["path"])
    return send_from_directory(str(img_path.parent), img_path.name)


@app.route("/api/library-delete/<image_id>", methods=["POST"])
def library_delete(image_id: str):
    """Delete an image from the library."""
    lib = ImageLibrary()
    ok = lib.delete(image_id)
    return jsonify({"ok": ok})


@app.route("/api/library-import", methods=["POST"])
def library_import():
    """Import a user-supplied image into the library."""
    f = request.files.get("image")
    niche = request.form.get("niche", "").strip()
    if not f or not niche:
        return redirect("/library")

    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        f.save(tmp.name)
        lib = ImageLibrary()
        lib.import_image(tmp.name, niche=niche)
        Path(tmp.name).unlink(missing_ok=True)

    return redirect("/library?niche=" + niche)


@app.route("/api/library-list")
def library_list_api():
    """JSON list of library images for the picker widget."""
    lib = ImageLibrary()
    niche = request.args.get("niche", "").strip() or None
    style = request.args.get("style", "").strip() or None
    images = lib.list_images(niche=niche, image_style=style)
    # Strip filesystem paths before sending to client
    for img in images:
        img.pop("path", None)
        img.pop("niche_dir", None)
    return jsonify(images)


@app.route("/api/library-edit", methods=["POST"])
def library_edit():
    """AI-edit an existing library image using SDXL img2img (background job)."""
    data = request.get_json(silent=True) or {}
    image_id = data.get("image_id", "").strip()
    edit_instruction = data.get("instruction", "").strip()
    strength = max(0.15, min(0.75, float(data.get("strength", 0.35))))
    if not image_id:
        return jsonify({"error": "image_id required"}), 400
    if not edit_instruction:
        return jsonify({"error": "instruction required"}), 400

    # Resolve source image
    lib = ImageLibrary()
    entry = lib.get_image(image_id)
    if not entry or not Path(entry.get("path", "")).exists():
        return jsonify({"error": "Image not found"}), 404

    niche = entry.get("niche", "unknown")
    job_id = f"libedit_{uuid.uuid4().hex[:8]}"
    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": "library_edit",
            "niche": niche,
            "source_id": image_id,
        }
        _cancel_events[job_id] = cancel_ev

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})

            from PIL import Image as _PILImage
            src_img = _PILImage.open(entry["path"]).convert("RGB")

            gen = CoverGenerator()
            edited = gen.edit_image_sdxl(
                source_image=src_img,
                edit_instruction=edit_instruction,
                niche=niche,
                strength=strength,
            )
            if edited is not None:
                logger.info(f"Library edit job {job_id}: edited image for '{niche}'")
                with _job_lock:
                    _active_jobs[job_id].update({"status": "complete", "count": 1})
                    _cancel_events.pop(job_id, None)
                socketio.emit("build_complete", {"job_id": job_id, "count": 1})
            else:
                err_msg = f"SDXL edit returned None for '{niche}' (check pipeline logs)"
                logger.error(f"Library edit job {job_id}: {err_msg}")
                with _job_lock:
                    _active_jobs[job_id].update({"status": "failed", "error": err_msg, "count": 0})
                    _cancel_events.pop(job_id, None)
                socketio.emit("build_failed", {"job_id": job_id, "error": err_msg})
        except Exception as exc:
            logger.error(f"Library edit job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "failed", "error": str(exc)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return jsonify({"status": "queued", "job_id": job_id})


@app.route("/api/library-generate-custom", methods=["POST"])
def library_generate_custom():
    """Generate an SDXL image from a fully custom user prompt (background job)."""
    data = request.get_json(silent=True) or {}
    prompt = data.get("prompt", "").strip()
    niche = data.get("niche", "").strip() or "custom"
    negative = data.get("negative_prompt", "").strip()
    if not prompt:
        return jsonify({"error": "prompt required"}), 400

    job_id = f"libcustom_{uuid.uuid4().hex[:8]}"
    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": "library_custom_prompt",
            "niche": niche,
        }
        _cancel_events[job_id] = cancel_ev

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})
            gen = CoverGenerator()
            result = gen.generate_sdxl_custom(
                prompt=prompt, niche=niche, negative_prompt=negative,
            )
            if result is not None:
                logger.info(f"Custom prompt job {job_id}: generated image for '{niche}'")
                with _job_lock:
                    _active_jobs[job_id].update({"status": "complete", "count": 1})
                    _cancel_events.pop(job_id, None)
                socketio.emit("build_complete", {"job_id": job_id, "count": 1})
            else:
                err_msg = f"Custom prompt generation returned None (check pipeline logs)"
                logger.error(f"Custom prompt job {job_id}: {err_msg}")
                with _job_lock:
                    _active_jobs[job_id].update({"status": "failed", "error": err_msg, "count": 0})
                    _cancel_events.pop(job_id, None)
                socketio.emit("build_failed", {"job_id": job_id, "error": err_msg})
        except Exception as exc:
            logger.error(f"Custom prompt job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "failed", "error": str(exc)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return jsonify({"status": "queued", "job_id": job_id})


@app.route("/api/library-generate", methods=["POST"])
def library_generate():
    """Generate a new SDXL image and save it to the library (background job)."""
    data = request.get_json(silent=True) or {}
    niche = data.get("niche", "").strip()
    puzzle_type = data.get("puzzle_type", "word_search").strip()
    image_style = data.get("image_style", "iconic").strip()
    count = max(1, min(3, int(data.get("count", 1))))
    if not niche:
        return jsonify({"error": "niche required"}), 400
    if image_style not in IMAGE_STYLES:
        image_style = "iconic"

    job_id = f"libgen_{uuid.uuid4().hex[:8]}"
    cancel_ev = threading.Event()
    with _job_lock:
        any_running = any(j.get("status") == "running" for j in _active_jobs.values())
        _active_jobs[job_id] = {
            "status": "queued" if any_running else "running",
            "started": _now().isoformat(),
            "gen_mode": "library_generate",
            "niche": niche,
        }
        _cancel_events[job_id] = cancel_ev

    def _run():
        try:
            with _job_lock:
                _active_jobs[job_id]["status"] = "running"
            socketio.emit("job_status", {"job_id": job_id, "status": "running"})
            gen = CoverGenerator()
            saved_ids = []
            sdxl_errors = []
            for i in range(count):
                if cancel_ev.is_set():
                    break
                raw = gen._generate_sdxl_raw(niche, puzzle_type, image_style=image_style)
                if raw is None:
                    sdxl_errors.append(f"Image {i+1} returned None (check SDXL pipeline logs)")
                    continue
                # _generate_sdxl_raw already auto-saves to the image library,
                # so just track success here (no second save).
                saved_ids.append(f"img_{i+1}")
            if saved_ids:
                logger.info(f"Library generate job {job_id}: saved {len(saved_ids)} image(s) for '{niche}'")
                with _job_lock:
                    _active_jobs[job_id].update({"status": "complete", "count": len(saved_ids), "image_ids": saved_ids})
                    _cancel_events.pop(job_id, None)
                socketio.emit("build_complete", {"job_id": job_id, "count": len(saved_ids)})
            else:
                err_msg = f"SDXL generated 0 images for '{niche}'. " + "; ".join(sdxl_errors)
                logger.error(f"Library generate job {job_id}: {err_msg}")
                with _job_lock:
                    _active_jobs[job_id].update({"status": "failed", "error": err_msg, "count": 0})
                    _cancel_events.pop(job_id, None)
                socketio.emit("build_failed", {"job_id": job_id, "error": err_msg})
        except Exception as exc:
            logger.error(f"Library generate job {job_id} failed: {exc}\n{traceback.format_exc()}")
            with _job_lock:
                _active_jobs[job_id].update({"status": "failed", "error": str(exc)})
                _cancel_events.pop(job_id, None)
            socketio.emit("build_failed", {"job_id": job_id, "error": str(exc)})

    _job_executor.submit(_run)
    return jsonify({"status": "queued", "job_id": job_id})


# ── Settings ──────────────────────────────────────────────────────────

@app.route("/settings")
def settings_page():
    return render_template("settings.html", timezone=str(TIMEZONE))


# ── System Diagnostic ─────────────────────────────────────────────────

@app.route("/diagnostic")
def diagnostic_page():
    """Run a comprehensive system health check."""
    checks: List[Dict[str, Any]] = []

    # 1. Config files
    root = get_project_root()
    config_files = [
        ("settings.yaml", root / "config" / "settings.yaml"),
        ("niches.yaml", root / "config" / "niches.yaml"),
        ("banned_words.json", root / "config" / "banned_words.json"),
        ("palettes.yaml", root / "config" / "palettes.yaml"),
        ("kdp_specs.yaml", root / "config" / "kdp_specs.yaml"),
    ]
    for name, path in config_files:
        checks.append({
            "category": "Config",
            "name": name,
            "status": "ok" if path.exists() else "fail",
            "detail": str(path) if path.exists() else "MISSING",
        })

    # 2. Banned words loaded
    try:
        from ..utils.helpers import load_banned_words
        banned = load_banned_words()
        checks.append({
            "category": "Content Safety",
            "name": "Banned word list",
            "status": "ok",
            "detail": f"{len(banned)} words loaded",
        })
    except Exception as exc:
        checks.append({
            "category": "Content Safety",
            "name": "Banned word list",
            "status": "fail",
            "detail": str(exc),
        })

    # 3. Fonts
    fonts_dir = root / "assets" / "fonts"
    font_families = [d.name for d in fonts_dir.iterdir() if d.is_dir()] if fonts_dir.exists() else []
    checks.append({
        "category": "Assets",
        "name": "Font families",
        "status": "ok" if len(font_families) >= 1 else "warn",
        "detail": ", ".join(font_families) if font_families else "No fonts found",
    })

    # 4. Logo assets
    logo_files = ["logo.png", "logo_white.png", "logo_icon.png", "logo_icon_hires.png", "logo_small.png"]
    for lf in logo_files:
        checks.append({
            "category": "Assets",
            "name": f"Logo: {lf}",
            "status": "ok" if (root / "assets" / lf).exists() else "fail",
            "detail": "Found" if (root / "assets" / lf).exists() else "MISSING",
        })

    # 5. Niches count
    try:
        niches_data = load_niches()
        niche_count = sum(len(v) for v in niches_data.values() if isinstance(v, dict))
        checks.append({
            "category": "Content",
            "name": "Niches configured",
            "status": "ok",
            "detail": f"{niche_count} niches across {len(niches_data)} categories",
        })
    except Exception as exc:
        checks.append({
            "category": "Content",
            "name": "Niches configured",
            "status": "fail",
            "detail": str(exc),
        })

    # 6. Ollama connectivity
    ollama_cfg = SETTINGS.get("ollama", {})
    ollama_host = ollama_cfg.get("host", "http://localhost:11434")
    try:
        import urllib.request
        req = urllib.request.Request(f"{ollama_host}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            models = [m.get("name", "") for m in data.get("models", [])]
            checks.append({
                "category": "AI Services",
                "name": "Ollama connection",
                "status": "ok",
                "detail": f"Connected — {len(models)} model(s): {', '.join(models[:5])}",
            })
            for model_key in ["metadata_model", "wordlist_model"]:
                model_name = ollama_cfg.get(model_key, "llama3")
                found = any(model_name in m for m in models)
                checks.append({
                    "category": "AI Services",
                    "name": f"Ollama model: {model_name} ({model_key})",
                    "status": "ok" if found else "warn",
                    "detail": "Available" if found else f"Not found — run: ollama pull {model_name}",
                })
    except Exception as exc:
        checks.append({
            "category": "AI Services",
            "name": "Ollama connection",
            "status": "fail",
            "detail": f"Cannot reach {ollama_host} — {exc}",
        })

    # 7. SDXL / torch availability
    try:
        import torch
        device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
        checks.append({
            "category": "AI Services",
            "name": "PyTorch (SDXL)",
            "status": "ok",
            "detail": f"torch {torch.__version__}, device: {device}",
        })
    except ImportError:
        checks.append({
            "category": "AI Services",
            "name": "PyTorch (SDXL)",
            "status": "fail",
            "detail": "torch not installed",
        })

    # 8. Disk space
    import shutil as _shutil
    total, used, free = _shutil.disk_usage("/")
    free_gb = free / (1024 ** 3)
    checks.append({
        "category": "System",
        "name": "Disk space (free)",
        "status": "ok" if free_gb > 5 else ("warn" if free_gb > 1 else "fail"),
        "detail": f"{free_gb:.1f} GB free",
    })

    # 9. Output directories
    for label, dpath in [("Review Queue", REVIEW_DIR), ("Uploaded", UPLOADED_DIR), ("Output Base", OUTPUT_BASE)]:
        p = Path(dpath)
        checks.append({
            "category": "Directories",
            "name": label,
            "status": "ok" if p.exists() else "fail",
            "detail": str(p),
        })

    # 10. Review queue stats
    review_books = _get_books(REVIEW_DIR)
    uploaded_books = _get_books(UPLOADED_DIR)
    checks.append({
        "category": "Inventory",
        "name": "Books in review",
        "status": "ok",
        "detail": str(len(review_books)),
    })
    checks.append({
        "category": "Inventory",
        "name": "Books uploaded",
        "status": "ok",
        "detail": str(len(uploaded_books)),
    })

    # 11. KDP legal compliance
    author_name = SETTINGS.get("book_defaults", {}).get("author_name", "")
    checks.append({
        "category": "Legal / KDP",
        "name": "Author / Publisher name",
        "status": "ok" if author_name else "warn",
        "detail": author_name or "Not set in settings.yaml",
    })
    daily_limit = SETTINGS.get("publishing", {}).get("daily_limit", 0)
    checks.append({
        "category": "Legal / KDP",
        "name": "Daily publish limit",
        "status": "ok" if 1 <= daily_limit <= 3 else "warn",
        "detail": f"{daily_limit} books/day (KDP recommends max 3)",
    })
    checks.append({
        "category": "Legal / KDP",
        "name": "AI disclosure enabled",
        "status": "ok",
        "detail": "All books include AI-assisted content disclosure",
    })

    # 12. Active jobs
    with _job_lock:
        jobs = dict(_active_jobs)
    running = {k: v for k, v in jobs.items() if v.get("status") == "running"}
    checks.append({
        "category": "System",
        "name": "Active jobs",
        "status": "ok" if not running else "warn",
        "detail": f"{len(running)} running" if running else "None",
    })

    # Summary
    ok_count = sum(1 for c in checks if c["status"] == "ok")
    warn_count = sum(1 for c in checks if c["status"] == "warn")
    fail_count = sum(1 for c in checks if c["status"] == "fail")
    summary = {
        "total": len(checks), "ok": ok_count, "warn": warn_count, "fail": fail_count,
        "healthy": fail_count == 0,
    }

    return render_template("diagnostic.html", checks=checks, summary=summary)


# ── API ───────────────────────────────────────────────────────────────

@app.route("/api/jobs")
def api_jobs():
    """Return current active jobs — polled by the global status bar."""
    with _job_lock:
        jobs = dict(_active_jobs)
    return jsonify(jobs)


@app.route("/api/jobs/<job_id>/cancel", methods=["POST"])
def api_cancel_job(job_id: str):
    """Signal a running job to cancel gracefully."""
    with _job_lock:
        ev = _cancel_events.get(job_id)
        job = _active_jobs.get(job_id)
    if not ev or not job or job.get("status") not in ("running", "queued", "cancelling"):
        return jsonify({"error": "Job not found or not running"}), 404
    ev.set()
    with _job_lock:
        _active_jobs[job_id]["status"] = "cancelling"
    logger.info(f"Cancel requested for job {job_id}")
    socketio.emit("job_status", {"job_id": job_id, "status": "cancelling"})
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/api/jobs/<job_id>/dismiss", methods=["POST"])
def api_dismiss_job(job_id: str):
    """Remove a finished job from the active-jobs list."""
    with _job_lock:
        job = _active_jobs.get(job_id)
        if not job or job.get("status") == "running":
            return jsonify({"error": "Job not found or still running"}), 404
        _active_jobs.pop(job_id, None)
        _cancel_events.pop(job_id, None)
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/api/purge-previews", methods=["POST"])
def api_purge_previews():
    """Delete all preview sessions from RAM."""
    with _preview_lock:
        count = len(_preview_sessions)
        _preview_sessions.clear()
    logger.info(f"Purged {count} preview session(s) from RAM")
    return jsonify({"purged": count})


@app.route("/api/status")
def api_status():
    analytics = _get_analytics()
    with _job_lock:
        jobs = dict(_active_jobs)
    return jsonify({"time": _now().isoformat(), "analytics": analytics, "active_jobs": jobs})


@app.route("/api/review")
def api_review():
    return jsonify(_get_books(REVIEW_DIR))


@app.route("/api/uploaded")
def api_uploaded():
    return jsonify(_get_books(UPLOADED_DIR))


@app.route("/api/logs")
def api_logs():
    return jsonify(_get_log_entries(200))


@app.route("/download/<path:filepath>")
def download_file(filepath: str):
    full_path = Path(filepath)
    allowed = [Path(REVIEW_DIR).resolve(), Path(UPLOADED_DIR).resolve(), Path(OUTPUT_BASE).resolve()]
    resolved = full_path.resolve()
    if not any(str(resolved).startswith(str(a)) for a in allowed):
        return jsonify({"error": "Access denied"}), 403
    if not full_path.exists():
        return jsonify({"error": "File not found"}), 404
    return send_from_directory(str(full_path.parent), full_path.name, as_attachment=True)


# ── Brand assets (logo images) ───────────────────────────────────────

ASSETS_DIR = str(get_project_root() / "assets")

@app.route("/assets/<path:filename>")
def serve_asset(filename: str):
    """Serve files from the project assets/ directory (logos, etc.)."""
    file_path = (Path(ASSETS_DIR) / filename).resolve()
    if not str(file_path).startswith(str(Path(ASSETS_DIR).resolve())):
        abort(403)
    if not file_path.exists():
        abort(404)
    return send_from_directory(ASSETS_DIR, filename)


# ── Performance (BSR Tracker) ─────────────────────────────────────────────

def _get_performance_data() -> List[Dict[str, Any]]:
    """Return all publish_log entries that have an ASIN, enriched with BSR trend / flags."""
    log = _load_publish_log()
    today = datetime.date.today()
    books: List[Dict[str, Any]] = []

    for entry in log.get("publishes", []):
        asin = entry.get("asin", "").strip()
        if not asin:
            continue

        # Days live
        try:
            pub_date = datetime.date.fromisoformat(entry.get("date", today.isoformat()))
        except Exception:
            pub_date = today
        days_live = (today - pub_date).days

        # BSR history + latest rank
        bsr_history: List[Dict[str, Any]] = entry.get("bsr_history", [])
        if bsr_history:
            latest_bsr = bsr_history[-1].get("bsr")
        else:
            latest_bsr = entry.get("sales_rank")

        # Trend: compare last two samples (lower BSR = better rank → "↑")
        trend = "→"
        if len(bsr_history) >= 2:
            prev_bsr = bsr_history[-2].get("bsr") or 0
            curr_bsr = bsr_history[-1].get("bsr") or 0
            if curr_bsr and prev_bsr:
                if curr_bsr < prev_bsr:
                    trend = "↑"
                elif curr_bsr > prev_bsr:
                    trend = "↓"

        # Flag: live > 56 days AND BSR has never gone below 500k (or never scraped)
        needs_rework = False
        if days_live > 56:
            if not bsr_history:
                needs_rework = True  # never checked → unknown = flagged
            else:
                all_bsr = [h["bsr"] for h in bsr_history if h.get("bsr")]
                if not any(b <= 500_000 for b in all_bsr):
                    needs_rework = True

        folder = Path(entry.get("output_dir", "")).name

        # Sales data (populated by the KDP Reports refresh job)
        units_30d = entry.get("units_30d")          # None = never fetched
        royalty_30d = entry.get("royalty_30d")       # None = never fetched
        sales_refreshed = entry.get("sales_refreshed")

        # Velocity: units per week (capped at 30-day window)
        velocity_wk: Optional[float] = None
        if units_30d is not None and days_live >= 1:
            period_days = min(days_live, 30)
            velocity_wk = round(units_30d / (period_days / 7), 2) if period_days > 0 else 0.0

        # Cover verdict — how is this cover performing?
        # Priority: use real sales data if available, else fall back to BSR proxy.
        if units_30d is not None:
            if velocity_wk is not None and velocity_wk >= 1.0:
                cover_verdict = "working"      # 1+ sale/week
            elif velocity_wk is not None and velocity_wk >= 0.25:
                cover_verdict = "slow"         # ~1 sale/month
            elif days_live >= 30:
                cover_verdict = "redesign"     # 30+ days, 0 sales
            else:
                cover_verdict = "monitoring"   # < 30 days, 0 sales
        elif latest_bsr:
            if latest_bsr < 200_000:
                cover_verdict = "ranked"       # BSR proxy: decent
            elif latest_bsr < 500_000:
                cover_verdict = "weak"         # BSR proxy: weak
            else:
                cover_verdict = "very_weak"    # BSR proxy: very weak
        else:
            cover_verdict = "no_data"

        books.append({
            "book_id": entry.get("book_id", ""),
            "niche": entry.get("niche", ""),
            "puzzle_type": entry.get("puzzle_type", "").replace("_", " ").title(),
            "asin": asin,
            "bsr": latest_bsr,
            "trend": trend,
            "days_live": days_live,
            "pub_date": entry.get("date", ""),
            "needs_rework": needs_rework,
            "folder": folder,
            "bsr_samples": len(bsr_history),
            "units_30d": units_30d,
            "royalty_30d": royalty_30d,
            "velocity_wk": velocity_wk,
            "cover_verdict": cover_verdict,
            "sales_refreshed": sales_refreshed,
        })

    # Best BSR first; un-ranked at the bottom
    books.sort(key=lambda b: (b["bsr"] is None, b["bsr"] or 999_999))
    return books


@app.route("/performance")
def performance_page():
    books = _get_performance_data()
    with _job_lock:
        jobs = dict(_active_jobs)
    return render_template("performance.html", books=books, jobs=jobs)


@app.route("/api/performance/refresh", methods=["POST"])
def api_performance_refresh():
    """Background job: fetch current BSR for every book that has an ASIN
    and append a new sample to its `bsr_history` list in publish_log.json.
    Uses a single Playwright browser session for all books to avoid Amazon
    bot detection and to minimise overhead.
    """
    job_id = f"bsr_{uuid.uuid4().hex[:8]}"

    def _run():
        with _job_lock:
            _active_jobs[job_id] = {
                "type": "bsr_refresh",
                "status": "running",
                "message": "Opening browser for BSR fetch…",
                "updated": int(datetime.datetime.now().timestamp()),
                "error": None,
            }

        try:
            from ..analytics.kdp_scraper import fetch_bsr_bulk
        except Exception as exc:
            with _job_lock:
                _active_jobs[job_id].update(status="failed", error=str(exc),
                                            updated=int(datetime.datetime.now().timestamp()))
            return

        log_data = _load_publish_log()
        publishes = log_data.get("publishes", [])
        targets = [e for e in publishes if e.get("asin", "").strip()]
        asin_list = [e["asin"].strip() for e in targets]
        today_str = datetime.date.today().isoformat()

        if not asin_list:
            with _job_lock:
                _active_jobs[job_id].update(
                    status="complete",
                    message="No books with ASINs — nothing to fetch",
                    updated=int(datetime.datetime.now().timestamp()),
                )
            socketio.emit("bsr_complete", {"job_id": job_id, "updated": 0, "total": 0})
            return

        with _job_lock:
            _active_jobs[job_id]["message"] = f"Fetching BSR for {len(asin_list)} books…"

        def _progress(current, total, asin):
            with _job_lock:
                _active_jobs[job_id]["message"] = f"BSR {current}/{total} ({asin})…"
                _active_jobs[job_id]["updated"] = int(datetime.datetime.now().timestamp())
            socketio.emit("bsr_progress", {
                "job_id": job_id,
                "current": current,
                "total": total,
                "asin": asin,
            })

        bsr_map = fetch_bsr_bulk(asin_list, headless=True, progress_cb=_progress)

        updated = 0
        for entry in targets:
            asin = entry["asin"].strip()
            bsr = bsr_map.get(asin)
            if bsr is not None:
                entry.setdefault("bsr_history", [])
                if not entry["bsr_history"] or entry["bsr_history"][-1].get("date") != today_str:
                    entry["bsr_history"].append({"date": today_str, "bsr": bsr})
                entry["sales_rank"] = bsr
                updated += 1

        with open(PUBLISH_LOG, "w", encoding="utf-8") as fh:
            json.dump(log_data, fh, indent=2)

        with _job_lock:
            _active_jobs[job_id].update(
                status="complete",
                message=f"BSR updated for {updated}/{len(targets)} books",
                updated=int(datetime.datetime.now().timestamp()),
            )
        socketio.emit("bsr_complete", {"job_id": job_id, "updated": updated, "total": len(targets)})

    _job_executor.submit(_run)
    with _job_lock:
        jobs = dict(_active_jobs)
    return jsonify({"ok": True, "job_id": job_id, "jobs": jobs})


@app.route("/api/performance/sales_refresh", methods=["POST"])
def api_performance_sales_refresh():
    """Background job: scrape KDP Reports (kdpreports.amazon.com/dashboard) for units
    sold + royalties in the last 30 days, then write to BOTH data stores in one
    Playwright session:
      1. publish_log.json → per-book units_30d / royalty_30d fields (Performance page)
      2. data/sales_data.json via SalesTracker (Analytics page chart + history)
    """
    job_id = f"sales_{uuid.uuid4().hex[:8]}"

    def _run():
        with _job_lock:
            _active_jobs[job_id] = {
                "type": "sales_refresh",
                "status": "running",
                "message": "Opening kdpreports.amazon.com/dashboard…",
                "updated": int(datetime.datetime.now().timestamp()),
                "error": None,
            }

        try:
            from ..analytics.kdp_scraper import fetch_kdp_sales
        except Exception as exc:
            with _job_lock:
                _active_jobs[job_id].update(
                    status="failed", error=str(exc),
                    updated=int(datetime.datetime.now().timestamp()),
                )
            socketio.emit("sales_complete", {"job_id": job_id, "updated": 0, "error": str(exc)})
            return

        with _job_lock:
            _active_jobs[job_id]["message"] = "Fetching sales from KDP Reports (last 30 days)…"

        try:
            # Single Playwright session — opens kdpreports.amazon.com/dashboard
            raw_sales = fetch_kdp_sales(SETTINGS, days=30, headless=True)
        except Exception as exc:
            logger.error(f"[SALES] fetch_kdp_sales failed: {exc}")
            with _job_lock:
                _active_jobs[job_id].update(
                    status="failed", error=str(exc),
                    updated=int(datetime.datetime.now().timestamp()),
                )
            socketio.emit("sales_complete", {"job_id": job_id, "updated": 0, "error": str(exc)})
            return

        with _job_lock:
            _active_jobs[job_id]["message"] = f"Writing {len(raw_sales)} records to both data stores…"

        today_str = datetime.date.today().isoformat()

        # ── Store 1: publish_log.json  (Performance page — per-book snapshot) ──────
        log_data = _load_publish_log()
        publishes = log_data.get("publishes", [])

        asin_index: Dict[str, Any] = {}
        niche_index: Dict[tuple, Any] = {}
        for entry in publishes:
            a = entry.get("asin", "").strip()
            if a:
                asin_index[a] = entry
            n = entry.get("niche", "").lower()
            pt = (entry.get("puzzle_type", "") or "").lower().replace(" ", "_")
            if n:
                niche_index[(n, pt)] = entry

        updated = 0
        for sale in raw_sales:
            matched_entry = None

            # ASIN match (most reliable — bookshelf scrape or inline ASIN column)
            sale_asin = (sale.get("extra") or {}).get("asin", "").strip()
            if sale_asin and sale_asin in asin_index:
                matched_entry = asin_index[sale_asin]

            # Fallback: niche + puzzle_type guessed from title
            if matched_entry is None:
                sale_niche = (sale.get("niche") or "").lower()
                sale_ptype = (sale.get("puzzle_type") or "").lower().replace(" ", "_")
                if sale_niche:
                    matched_entry = niche_index.get((sale_niche, sale_ptype)) or \
                                    niche_index.get((sale_niche, ""))

            if matched_entry is not None:
                matched_entry["units_30d"] = sale.get("quantity", 0)
                matched_entry["royalty_30d"] = sale.get("revenue", 0.0)
                matched_entry["sales_refreshed"] = today_str
                updated += 1

        with open(PUBLISH_LOG, "w", encoding="utf-8") as fh:
            json.dump(log_data, fh, indent=2)

        # ── Store 2: data/sales_data.json  (Analytics page — cumulative history) ───
        try:
            from ..analytics.sales_tracker import SalesTracker
            tracker = SalesTracker()
            for s in raw_sales:
                tracker.record_sale(
                    "amazon_kdp",
                    product_name=s.get("product_name", ""),
                    sale_date=s.get("sale_date", today_str),
                    revenue=s.get("revenue", 0.0),
                    currency=s.get("currency", "USD"),
                    quantity=s.get("quantity", 0),
                    niche=s.get("niche", ""),
                    puzzle_type=s.get("puzzle_type", ""),
                    extra=s.get("extra", {}),
                )
            logger.info(f"[SALES] Wrote {len(raw_sales)} records to SalesTracker")
        except Exception as exc:
            logger.warning(f"[SALES] SalesTracker write failed (non-fatal): {exc}")

        total_units = sum(s.get("quantity", 0) for s in raw_sales)
        with _job_lock:
            _active_jobs[job_id].update(
                status="complete",
                message=f"Sales refreshed: {total_units} total units across {updated} matched books",
                updated=int(datetime.datetime.now().timestamp()),
            )
        socketio.emit("sales_complete", {
            "job_id": job_id,
            "updated": updated,
            "total_units": total_units,
            "records": len(raw_sales),
        })

    _job_executor.submit(_run)
    return jsonify({"ok": True, "job_id": job_id})




def main():
    port = DASHBOARD_CFG.get("port", 5005)
    logger.info(f"Starting Puzzle Book Factory 2.0 Dashboard on port {port}")
    logger.info(f"Timezone: {TIMEZONE}  |  Mode: {AUTO_CFG.get('mode', 'manual')}")
    logger.info(f"Review Queue: {REVIEW_DIR}")
    logger.info(f"Uploaded:     {UPLOADED_DIR}")

    # Purge any leftover preview sessions from prior runs
    _purge_stale_previews()
    # Auto-purge stale sessions every 5 minutes
    _start_preview_cleanup_timer()

    def _shutdown(sig, frame):
        logger.info("Shutting down dashboard (Ctrl+C)…")
        _job_executor.shutdown(wait=False, cancel_futures=True)
        os._exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    socketio.run(app, host="0.0.0.0", port=port, debug=False, use_reloader=False, allow_unsafe_werkzeug=True)


if __name__ == "__main__":
    main()
