"""Automation engine — generates books and uploads to marketplaces via Playwright.

Supports two modes:
- manual:  Generate books → Review Queue → manual upload approval
- auto:    Generate books AND upload automatically without review

Supported marketplaces:
- Amazon KDP, Gumroad, Payhip
"""

import datetime
import json
import logging
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..orchestrator import Orchestrator
from ..utils.helpers import get_project_root, load_niches, load_settings

logger = logging.getLogger("dashboard")

# ---------------------------------------------------------------------------
# Per-platform auth-check helpers  (URL patterns that mean "not logged in")
# ---------------------------------------------------------------------------
_LOGIN_URL_FRAGMENTS: Dict[str, List[str]] = {
    "amazon_kdp":    ["signin", "ap/signin", "ap/register", "sign-in"],
    "gumroad":       ["/login", "sign_in", "/sessions/new"],
    "payhip":        ["/auth/", "/login", "/users/sign_in"],
    "etsy":          ["/signin", "/join", "/login"],
    "kobo":          ["/login", "/signin"],
    "apple_books":   ["/login", "/signin", "/auth"],
}

_PLATFORM_LABELS: Dict[str, str] = {
    "amazon_kdp":   "Amazon KDP",
    "gumroad":      "Gumroad",
    "payhip":       "Payhip",
    "etsy":         "Etsy",
    "kobo":         "Kobo Writing Life",
    "apple_books":  "Apple Books",
}


def _is_login_page(url: str, platform: str) -> bool:
    """Return True if the URL looks like a login/auth wall for this platform."""
    frags = _LOGIN_URL_FRAGMENTS.get(platform, ["login", "signin"])
    url_lower = url.lower()
    return any(f in url_lower for f in frags)


class AutomationEngine:
    """Handles automated book generation and multi-marketplace upload cycles."""

    def __init__(self, settings: Optional[Dict] = None, mode: str = "manual") -> None:
        self._settings = settings or load_settings()
        self._mode = mode  # "manual" or "auto"

        auto_cfg = self._settings.get("automation", {})
        self._platforms = auto_cfg.get("platforms", {})
        self._clustering = auto_cfg.get("clustering", {})

        pub_cfg = self._settings.get("publishing", {})
        self._daily_limit = pub_cfg.get("hard_limit", 3)

        dash_cfg = self._settings.get("dashboard", {})
        self._review_dir = str(
            get_project_root() / dash_cfg.get("review_queue_dir", "output/review_queue")
        )
        self._uploaded_dir = str(
            get_project_root() / dash_cfg.get("uploaded_dir", "output/uploaded")
        )
        os.makedirs(self._review_dir, exist_ok=True)
        os.makedirs(self._uploaded_dir, exist_ok=True)

        self._output_base = str(
            get_project_root() / self._settings.get("output", {}).get("base_dir", "output")
        )

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    @property
    def _sessions_path(self) -> Path:
        return get_project_root() / "data" / "platform_sessions.json"

    @staticmethod
    def load_all_sessions() -> Dict[str, Any]:
        """Return the saved platform session dict (safe from any context)."""
        path = get_project_root() / "data" / "platform_sessions.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_login(self, platform: str, logged_in: bool) -> None:
        """Persist the login status for a platform."""
        sessions = self.load_all_sessions()
        entry: Dict[str, Any] = {"logged_in": logged_in}
        if logged_in:
            entry["last_login"] = datetime.datetime.utcnow().isoformat() + "Z"
        sessions[platform] = entry
        self._sessions_path.parent.mkdir(parents=True, exist_ok=True)
        self._sessions_path.write_text(json.dumps(sessions, indent=2), encoding="utf-8")

    def login_platform(self, platform: str) -> None:
        """Open a browser for manual login and save the session when done.

        The browser opens to the platform's login page. The user signs in
        manually (including 2FA). A gold confirmation button labelled with
        the platform name appears in the bottom-right corner — clicking it
        signals Python, saves the session, and closes the browser.

        If the user closes the browser without clicking the button the
        session is saved as logged-out so uploads fail-fast rather than
        hanging.
        """
        label = _PLATFORM_LABELS.get(platform, platform.replace("_", " ").title())
        logger.info(f"[Login] Opening {label} for manual login…")

        cfg = self._platforms.get(platform, {})
        home_url = cfg.get("url", "")

        login_entry_urls: Dict[str, str] = {
            "amazon_kdp":   "https://kdp.amazon.com",
            "gumroad":      "https://gumroad.com/login",
            "payhip":       "https://payhip.com/auth/login",
            "etsy":         "https://www.etsy.com/signin",
            "kobo":         "https://www.kobo.com/writinglife",
            "apple_books":  "https://authors.apple.com",
        }

        entry_url: str = login_entry_urls.get(platform) or home_url or ""

        # Gold confirmation button injected into every page.
        # Includes platform label so the user knows which window to click in.
        # Sets a JS flag (window.__pbf_done) instead of calling expose_function,
        # because expose_function callbacks deadlock the Playwright sync event loop.
        safe_label = label.replace("\\", "\\\\").replace("'", "\\'")
        _DONE_BTN_JS = f"""
(function() {{
    if (document.getElementById('__pbf_done_btn')) return;
    var btn = document.createElement('div');
    btn.id = '__pbf_done_btn';
    btn.style.cssText = 'position:fixed;bottom:24px;right:24px;z-index:2147483647;' +
        'background:#1A2332;border:3px solid #F0B429;border-radius:10px;' +
        'padding:12px 22px;font-family:sans-serif;cursor:pointer;' +
        'box-shadow:0 6px 24px rgba(0,0,0,.65);user-select:none;text-align:center;min-width:230px;';
    btn.innerHTML =
        '<div style="font-size:11px;color:#9ea7b8;margin-bottom:6px;">&#128218; Puzzle Book Factory \\u2014 {safe_label}</div>' +
        '<div id="__pbf_done_txt" style="font-size:15px;font-weight:bold;color:#F0B429;">' +
        '&#10003; I am logged in</div>';
    btn.onclick = function() {{
        var txt = document.getElementById('__pbf_done_txt');
        txt.textContent = 'Saving session\\u2026';
        btn.style.opacity = '0.65';
        btn.style.cursor = 'default';
        btn.onclick = null;
        window.__pbf_done = true;
    }};
    if (document.body) {{
        document.body.appendChild(btn);
    }} else {{
        document.addEventListener('DOMContentLoaded', function() {{
            document.body.appendChild(btn);
        }});
    }}
}})();
"""

        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            # Stealth context: removes AutomationControlled flag + navigator.webdriver
            # so OAuth callbacks are not blocked by bot detection.
            context = self._launch_context(p, platform)

            # Reuse the page the browser already opened (no blank second tab).
            page = context.pages[0] if context.pages else context.new_page()

            # Context-level init script: injects the Done button on ALL tabs
            # (survives 2FA redirects & new-tab email-verification flows).
            context.add_init_script(_DONE_BTN_JS)

            # wait_until="commit" returns as soon as the first response byte
            # arrives — some OAuth callbacks run a slow JS auth-code exchange
            # that stalls domcontentloaded in Playwright's steered Chromium.
            try:
                page.goto(entry_url, timeout=8000, wait_until="commit")
            except Exception:
                pass  # timeout fine — browser is open, user can continue

            # Direct inject for the first page (add_init_script only fires on
            # future navigations; the initial goto already loaded the document).
            try:
                page.evaluate(_DONE_BTN_JS)
            except Exception:
                pass

            logger.info(
                f"[Login] {label}: browser open — sign in fully (2FA, email links, etc.) "
                f"then click the gold '✓ I am logged in' button labelled '{label}' "
                "in the bottom-right corner of the browser."
            )

            # Poll for the JS flag or browser close. Using time.sleep() keeps
            # the Playwright event loop responsive (unlike threading.Event.wait
            # which deadlocks it so expose_function callbacks can never fire).
            done_by_button = False
            elapsed = 0
            max_wait = 1800  # 30-minute safety cap
            while elapsed < max_wait:
                time.sleep(1)
                elapsed += 1
                try:
                    pages = context.pages
                    if not pages:
                        # All tabs closed
                        break
                    for pg in pages:
                        try:
                            if pg.evaluate("!!window.__pbf_done"):
                                done_by_button = True
                                break
                        except Exception:
                            continue
                    if done_by_button:
                        break
                except Exception:
                    # Context itself is closed
                    break

            if not done_by_button:
                logger.warning(
                    f"[Login] {label}: browser closed without clicking Done "
                    "— session NOT saved as logged in. Use the Login button again to retry."
                )
                self._save_login(platform, False)
                self._close_browser_context(context)
                return

            final_url = ""
            try:
                final_url = page.url
            except Exception:
                pass

            if final_url and not _is_login_page(final_url, platform):
                logger.info(f"[Login] {label}: authenticated ✓ (URL: {final_url!r})")
                self._save_login(platform, True)
            else:
                logger.warning(
                    f"[Login] {label}: Done clicked but URL still looks like a login page "
                    f"({final_url!r}) — saved as not logged in."
                )
                self._save_login(platform, False)

            self._close_browser_context(context)

    def run_cycle(self, cluster: str = "") -> Dict[str, Any]:
        """Run one automation cycle: generate + optionally upload.

        Args:
            cluster: Category name to focus on (e.g. "hobbies"). Empty = all niches.

        Returns a summary dict of actions taken.
        """
        logger.info(f"Automation cycle starting — mode={self._mode}, cluster={cluster}")
        result: Dict[str, Any] = {
            "mode": self._mode,
            "cluster": cluster,
            "started_at": datetime.datetime.utcnow().isoformat() + "Z",
            "books_generated": [],
            "books_uploaded": [],
            "errors": [],
        }

        remaining = self._get_remaining_slots()
        if remaining <= 0:
            logger.info("Daily limit already reached. Nothing to generate.")
            result["message"] = "Daily limit reached"
            return result

        orch = Orchestrator(settings=self._settings)

        # Cluster mode: build niche cluster for each niche in the category
        if cluster:
            try:
                niches_data = load_niches()
                niche_keys = []
                for cat, niche_map in niches_data.items():
                    if cat == cluster and isinstance(niche_map, dict):
                        niche_keys = list(niche_map.keys())
                        break
                if not niche_keys:
                    niche_keys = [cluster]  # Treat as a single niche key

                for nk in niche_keys[:remaining]:
                    output_dirs = orch.build_niche_cluster(
                        niche=nk,
                        max_books=min(self._clustering.get("books_per_niche", 5), remaining),
                        override_limit=True,
                    )
                    for od in output_dirs:
                        result["books_generated"].append({"output_dir": od, "niche": nk})
            except Exception as exc:
                error_msg = f"Cluster build failed ({cluster}): {exc}"
                logger.error(error_msg)
                result["errors"].append(error_msg)
        else:
            # Default: round-robin niche selection
            niches_to_build = self._select_niches(remaining)
            logger.info(f"Will generate {len(niches_to_build)} books: {niches_to_build}")
            for niche, puzzle_type in niches_to_build:
                try:
                    logger.info(f"Generating: {niche} / {puzzle_type}")
                    output_dir = orch.build_book(
                        niche=niche, puzzle_type=puzzle_type, override_limit=True
                    )
                    result["books_generated"].append({
                        "niche": niche,
                        "puzzle_type": puzzle_type,
                        "output_dir": output_dir,
                    })
                    logger.info(f"Generated: {output_dir}")
                except Exception as exc:
                    error_msg = f"Failed to build {niche}/{puzzle_type}: {exc}"
                    logger.error(error_msg)
                    result["errors"].append(error_msg)

        # Post-generation: move to review-queue or auto-upload
        enabled_platforms = [k for k, v in self._platforms.items() if v.get("enabled")]

        for book_info in result["books_generated"]:
            output_dir = book_info.get("output_dir", "")
            if not output_dir or not Path(output_dir).exists():
                continue

            if self._mode == "auto" and enabled_platforms:
                # Auto mode: upload immediately to all enabled platforms
                try:
                    upload_result = self.upload_single(output_dir, enabled_platforms)
                    result["books_uploaded"].append(upload_result)
                except Exception as exc:
                    error_msg = f"Auto-upload failed for {output_dir}: {exc}"
                    logger.error(error_msg)
                    result["errors"].append(error_msg)
            else:
                # Manual mode: move to review queue
                src = Path(output_dir)
                dest = Path(self._review_dir) / src.name
                if src.resolve() != dest.resolve():
                    shutil.move(str(src), str(dest))
                    logger.info(f"Moved to review queue: {dest}")

        result["completed_at"] = datetime.datetime.utcnow().isoformat() + "Z"
        result["total_generated"] = len(result["books_generated"])
        result["total_uploaded"] = len(result["books_uploaded"])
        logger.info(
            f"Automation cycle complete: {result['total_generated']} generated, "
            f"{result['total_uploaded']} uploaded"
        )
        return result

    def run_niche_cluster_cycle(
        self, niche: str, max_books: int = 22
    ) -> Dict[str, Any]:
        """Run a niche cluster cycle: generate 15-22 variant books for one niche.

        In auto mode, uploads daily_limit books per day.
        In manual mode, moves all books to review queue in a cluster subfolder.
        """
        logger.info(f"Niche cluster cycle — niche={niche}, max_books={max_books}, mode={self._mode}")
        result: Dict[str, Any] = {
            "mode": self._mode,
            "niche": niche,
            "started_at": datetime.datetime.utcnow().isoformat() + "Z",
            "books_generated": [],
            "books_uploaded": [],
            "errors": [],
        }

        orch = Orchestrator(settings=self._settings)
        try:
            output_dirs = orch.build_niche_cluster(
                niche=niche, max_books=max_books, override_limit=True,
            )
            for od in output_dirs:
                result["books_generated"].append({"output_dir": od, "niche": niche})
        except Exception as exc:
            error_msg = f"Niche cluster build failed ({niche}): {exc}"
            logger.error(error_msg)
            result["errors"].append(error_msg)

        enabled_platforms = [k for k, v in self._platforms.items() if v.get("enabled")]

        if self._mode == "auto" and enabled_platforms:
            # Auto mode: upload up to daily_limit, queue the rest
            uploaded_count = 0
            for book_info in result["books_generated"]:
                output_dir = book_info.get("output_dir", "")
                if not output_dir or not Path(output_dir).exists():
                    continue
                if uploaded_count < self._daily_limit:
                    try:
                        upload_result = self.upload_single(output_dir, enabled_platforms)
                        result["books_uploaded"].append(upload_result)
                        uploaded_count += 1
                    except Exception as exc:
                        result["errors"].append(f"Auto-upload failed: {exc}")
                        # Fall through to move to review queue
                        src = Path(output_dir)
                        dest = Path(self._review_dir) / src.name
                        if src.exists() and src.resolve() != dest.resolve():
                            shutil.move(str(src), str(dest))
                else:
                    # Remaining books go to review queue for next day
                    src = Path(output_dir)
                    dest = Path(self._review_dir) / src.name
                    if src.exists() and src.resolve() != dest.resolve():
                        shutil.move(str(src), str(dest))
                        logger.info(f"Queued for later upload: {dest}")
        else:
            # Manual mode: move all to review queue in a cluster subfolder
            timestamp = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            cluster_folder = Path(self._review_dir) / f"cluster_{niche}_{timestamp}"
            cluster_folder.mkdir(parents=True, exist_ok=True)
            for book_info in result["books_generated"]:
                output_dir = book_info.get("output_dir", "")
                if not output_dir or not Path(output_dir).exists():
                    continue
                src = Path(output_dir)
                dest = cluster_folder / src.name
                if src.resolve() != dest.resolve():
                    shutil.move(str(src), str(dest))
                    logger.info(f"Moved to cluster review: {dest}")

        result["completed_at"] = datetime.datetime.utcnow().isoformat() + "Z"
        result["total_generated"] = len(result["books_generated"])
        result["total_uploaded"] = len(result["books_uploaded"])
        logger.info(
            f"Niche cluster cycle complete: {result['total_generated']} generated, "
            f"{result['total_uploaded']} uploaded"
        )
        return result

    def upload_single(
        self, output_dir: str, platforms: List[str]
    ) -> Dict[str, Any]:
        """Open marketplace browsers one-by-one and pre-fill their forms.

        Platforms are processed sequentially — each browser opens, the user
        reviews and submits, then closes the window before the next platform
        launches.  This avoids Playwright conflicts from concurrent browsers.
        Moving the book to uploaded/ is done manually via the dashboard's
        "Mark as Uploaded" button — no automatic move happens here.

        Args:
            output_dir: Path to the book's output directory.
            platforms: List of platform keys (e.g. ["amazon_kdp", "payhip"]).
        """
        import threading as _threading
        from playwright.sync_api import sync_playwright

        folder_name = Path(output_dir).name
        logger.info(f"[Upload] Opening browsers sequentially for {folder_name} → {platforms}")

        result: Dict[str, Any] = {
            "folder": folder_name,
            "platforms": {},
            "errors": [],
        }
        result_lock = _threading.Lock()

        fillers = {
            "amazon_kdp":   self._fill_kdp,
            "gumroad":      self._fill_gumroad,
            "payhip":       self._fill_payhip,
            "etsy":         self._fill_etsy,
        }

        active = [p for p in platforms if p in fillers]
        for p in platforms:
            if p not in fillers:
                msg = f"No uploader implemented for: {p}"
                logger.warning(msg)
                result["platforms"][p] = {"status": "skipped", "reason": msg}

        if not active:
            return result

        meta = self._read_metadata(output_dir)
        author = self._settings.get("book_defaults", {}).get(
            "author_name", "SharpMind Press"
        )

        def _run_platform(platform: str) -> None:
            """Thread worker: open one browser, fill the form, keep it open."""
            label = _PLATFORM_LABELS.get(platform, platform)
            logger.info(f"[Upload] Launching {label}…")
            try:
                with sync_playwright() as pw:
                    context = self._launch_context(pw, platform)
                    page = context.pages[0] if context.pages else context.new_page()
                    try:
                        fillers[platform](page, context, meta, author)
                        with result_lock:
                            result["platforms"][platform] = {"status": "filled"}
                        logger.info(f"[Upload] {label} filled ✓ — browser open for user")
                    except Exception as fill_exc:
                        error_msg = f"[{platform}] Fill error: {fill_exc}"
                        logger.error(error_msg)
                        with result_lock:
                            result["platforms"][platform] = {
                                "status": "partial", "error": str(fill_exc)
                            }
                            result["errors"].append(error_msg)
                        try:
                            self._inject_status_banner(page, label, "1", "1")
                        except Exception:
                            pass
                        # Keep browser open even on error so user can fix manually
                        self._wait_for_user_close(context, label)
            except Exception as exc:
                error_msg = f"[{platform}] Browser error: {exc}"
                logger.error(error_msg)
                with result_lock:
                    result["platforms"][platform] = {
                        "status": "failed", "error": str(exc)
                    }
                    result["errors"].append(error_msg)

        # Launch all platform browsers simultaneously — each platform gets
        # its own sync_playwright() + persistent context with a separate
        # user_data_dir, so they are fully isolated and won't interfere.
        def _parallel_run() -> None:
            threads: list[_threading.Thread] = []
            for i, platform in enumerate(active, 1):
                label = _PLATFORM_LABELS.get(platform, platform)
                logger.info(f"[Upload] Launching {label} ({i}/{len(active)})…")
                t = _threading.Thread(
                    target=_run_platform,
                    args=(platform,),
                    name=f"fill-{platform}",
                    daemon=True,
                )
                t.start()
                threads.append(t)
            # Wait for all browsers to finish (user closes each independently)
            for t in threads:
                t.join()
            logger.info(
                f"[Upload] All {len(active)} platform(s) done — "
                "click Mark as Uploaded when ready."
            )

        # Run the parallel launcher in a background thread so the HTTP
        # request returns immediately to the dashboard.
        t = _threading.Thread(
            target=_parallel_run,
            name="fill-parallel",
            daemon=True,
        )
        t.start()

        logger.info(
            f"[Upload] Sequential upload started for {len(active)} platform(s) — "
            "user submits each platform and clicks Mark as Uploaded when done."
        )
        return result

    # ------------------------------------------------------------------
    # _wait_for_user_close — shared polling loop
    # ------------------------------------------------------------------

    def _wait_for_user_close(self, context, label: str) -> None:
        """Block until the user closes all browser tabs / the window."""
        logger.info(
            f"[{label}] ✅ All fields filled — review the form, click the "
            "highlighted button if satisfied, then close this browser window "
            "to continue to the next platform."
        )
        while True:
            time.sleep(1)
            try:
                if not context.pages:
                    break
            except Exception:
                break
        self._close_browser_context(context)

    # ------------------------------------------------------------------
    # Highlight helper
    # ------------------------------------------------------------------

    @staticmethod
    def _highlight_submit(page, selectors: str, label: str) -> None:
        """Scroll to and gold-highlight the final submit/publish button.

        ``selectors`` is a comma-separated list of CSS selectors. Entries that
        use Playwright-only pseudo-classes (e.g. ``:has-text()``) are handled
        via a text-matching fallback in JavaScript.
        """
        page.evaluate("""
            (function() {
                var sels = %s;
                var btn = null;
                for (var i = 0; i < sels.length; i++) {
                    var s = sels[i].trim();
                    // Handle Playwright-only :has-text("…") by text search
                    var m = s.match(/:has-text\\("([^"]+)"\\)/);
                    if (m) {
                        var tag = s.split(':')[0] || '*';
                        var txt = m[1].toLowerCase();
                        var all = document.querySelectorAll(tag || '*');
                        for (var j = 0; j < all.length; j++) {
                            if (all[j].textContent.toLowerCase().includes(txt)) {
                                btn = all[j]; break;
                            }
                        }
                    } else {
                        try { btn = document.querySelector(s); } catch(e) {}
                    }
                    if (btn) break;
                }
                if (btn) {
                    btn.scrollIntoView({behavior: 'smooth', block: 'center'});
                    btn.style.outline = '4px solid #FFD700';
                    btn.style.outlineOffset = '4px';
                    btn.style.boxShadow = '0 0 20px 6px #FFD700';
                }
            })();
        """ % repr([s.strip() for s in selectors.split(",")]))

    # ------------------------------------------------------------------
    # Status banner injected into every platform page
    # ------------------------------------------------------------------

    @staticmethod
    def _inject_status_banner(page, label: str, step: str, total: str) -> None:
        """Inject a top banner telling the user what to do."""
        page.evaluate("""
            (function() {
                if (document.getElementById('__pbf_bar')) return;
                var bar = document.createElement('div');
                bar.id = '__pbf_bar';
                bar.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:2147483647;' +
                    'background:#1A2332;border-bottom:3px solid #F0B429;' +
                    'padding:10px 18px;font-family:sans-serif;text-align:center;' +
                    'box-shadow:0 4px 16px rgba(0,0,0,.5);';
                bar.innerHTML =
                    '<span style="color:#F0B429;font-weight:bold;">📚 Puzzle Book Factory</span>' +
                    '<span style="color:#9ea7b8;margin-left:12px;">Platform """ + step + "/" + total + """ — """ + label + """</span>' +
                    '<span style="color:#ccc;margin-left:12px;">Review the form, click the ' +
                    'highlighted button, then <strong style="color:#F0B429;">close this window</strong> to continue.</span>';
                document.body.prepend(bar);
            })();
        """)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _get_remaining_slots(self) -> int:
        """Check how many publishing slots remain for today."""
        publish_log_path = str(
            get_project_root()
            / self._settings.get("output", {}).get("publish_log", "data/publish_log.json")
        )
        today = datetime.date.today().isoformat()
        try:
            with open(publish_log_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            today_count = sum(1 for p in data.get("publishes", []) if p.get("date") == today)
        except (FileNotFoundError, json.JSONDecodeError):
            today_count = 0

        remaining = self._daily_limit - today_count
        logger.info(f"Today's publishes: {today_count}, remaining slots: {remaining}")
        return max(0, remaining)

    def _select_niches(self, count: int) -> List[tuple]:
        """Select niche/type combinations to fill the requested count."""
        try:
            niches_data = load_niches()
        except Exception:
            niches_data = {}

        candidates = []
        for _category, niche_map in niches_data.items():
            if isinstance(niche_map, dict):
                for key, info in niche_map.items():
                    if isinstance(info, dict):
                        for pt in info.get("recommended_puzzles", ["word_search"]):
                            candidates.append((key, pt))

        if not candidates:
            candidates = [("gardening", "word_search")]

        selected = []
        idx = 0
        while len(selected) < count and candidates:
            selected.append(candidates[idx % len(candidates)])
            idx += 1

        return selected[:count]

    # ------------------------------------------------------------------
    # Marketplace uploaders (Playwright)
    # ------------------------------------------------------------------

    def _read_metadata(self, output_dir: str) -> Dict[str, Any]:
        """Read all metadata from a book's output directory."""
        kdp_dir = Path(output_dir) / "kdp_upload_ready"
        title = self._read_file_safe(kdp_dir / "title.txt")
        subtitle = self._read_file_safe(kdp_dir / "subtitle.txt")
        description = self._read_file_safe(kdp_dir / "description.txt")
        keywords_raw = self._read_file_safe(kdp_dir / "keywords.txt")
        price = self._read_file_safe(kdp_dir / "price.txt") or "8.99"  # 6x9 default
        disclosure_raw = self._read_file_safe(kdp_dir / "ai_disclosure.txt")
        # Extract only the DISCLOSURE paragraph (handles both old full-format
        # files with headers/legal notes and new clean-format files).
        disclosure = ""
        for _line in disclosure_raw.split("\n"):
            if _line.strip().startswith("DISCLOSURE:"):
                disclosure = _line.strip()
                break
        if not disclosure:
            disclosure = disclosure_raw.strip()
        categories_raw = self._read_file_safe(kdp_dir / "categories.txt")

        keywords = []
        for line in keywords_raw.split("\n"):
            line = line.strip()
            if line:
                parts = line.split(". ", 1)
                keywords.append(parts[-1].strip() if len(parts) > 1 else line)

        # Pull series_name, puzzle_type, upload_order from build_log.json
        series_name = ""
        puzzle_type = ""
        upload_order = 0
        build_log_path = kdp_dir / "build_log.json"
        if build_log_path.exists():
            try:
                build_log = json.loads(build_log_path.read_text(encoding="utf-8"))
                series_name = build_log.get("series_name", "")
                puzzle_type = build_log.get("puzzle_type", "")
                upload_order = build_log.get("upload_order", 0)
            except Exception:
                pass
        if not series_name:
            dir_parts = Path(output_dir).name.split("_")
            if dir_parts:
                niche_raw = dir_parts[0]
                series_name = f"SharpMind Press {niche_raw.replace('_', ' ').title()} Puzzle Collection"

        # Digital platforms get a lower price than print-on-demand
        digital_price = self._settings.get("book_defaults", {}).get(
            "digital_price", ""
        )
        if not digital_price:
            # Default: digital ≈ 40-50% of print price
            try:
                digital_price = f"{float(price) * 0.42:.2f}"
            except ValueError:
                digital_price = "4.99"

        # Read trim size from metadata
        trim_size_raw = self._read_file_safe(kdp_dir / "trim_size.txt")
        trim_size = None
        if trim_size_raw:
            try:
                parts = trim_size_raw.strip().split("x")
                trim_size = (float(parts[0]), float(parts[1]))
            except (ValueError, IndexError):
                pass
        if not trim_size:
            # Fallback: read from build_log.json
            if build_log_path.exists():
                try:
                    _bl = json.loads(build_log_path.read_text(encoding="utf-8"))
                    _ts = _bl.get("trim_size")
                    if _ts and len(_ts) == 2:
                        trim_size = (float(_ts[0]), float(_ts[1]))
                except Exception:
                    pass
        if not trim_size:
            trim_size = (8.5, 11.0)  # default fallback

        return {
            "title": title,
            "subtitle": subtitle,
            "description": description,
            "keywords": keywords,
            "price": price,
            "digital_price": digital_price,
            "disclosure": disclosure,
            "categories": categories_raw,
            "series_name": series_name,
            "puzzle_type": puzzle_type,
            "upload_order": upload_order,
            "trim_size": trim_size,
            "interior_pdf": str(Path(output_dir) / "interior.pdf"),
            "cover_pdf": str(Path(output_dir) / "cover.pdf"),
        }

    def _get_profile_dir(self, platform: str) -> str:
        """Return a persistent browser profile directory for the given platform.

        Profiles are stored at data/browser_profiles/<platform>/. Login sessions
        are saved here so the user only needs to log in once per platform.
        """
        profile_root = get_project_root() / "data" / "browser_profiles" / platform
        profile_root.mkdir(parents=True, exist_ok=True)
        return str(profile_root)

    @staticmethod
    def _cleanup_profile_locks(profile_dir: str) -> None:
        """Remove Chrome lock/crash artefacts from a profile directory.

        Chrome leaves SingletonLock, SingletonSocket, SingletonCookie files
        and sets exit_type to Crashed when the browser doesn't shut down
        cleanly (e.g. Playwright force-kills it).  These cause:
          - "Something went wrong when opening your profile" banner
          - "Chrome didn't shut down correctly" restore bubble
        Both block automation interaction with the page.
        """
        pd = Path(profile_dir)

        # Remove top-level lock files
        for name in ["SingletonLock", "SingletonSocket", "SingletonCookie"]:
            p = pd / name
            if p.exists() or p.is_symlink():
                try:
                    p.unlink()
                except OSError:
                    pass

        # Also remove the lock file inside Default/ (sometimes created by
        # Chrome's profile directory locking mechanism on macOS)
        for lock in pd.glob("**/lockfile"):
            try:
                lock.unlink()
            except OSError:
                pass

        # Clear "exit_type":"Crashed" in both Default/Preferences and
        # Local State — Chrome checks both and either can trigger the
        # profile-error banner.
        for rel in ["Default/Preferences", "Local State"]:
            fp = pd / rel
            if fp.exists():
                try:
                    text = fp.read_text(encoding="utf-8")
                    changed = False
                    if '"exit_type":"Crashed"' in text:
                        text = text.replace('"exit_type":"Crashed"', '"exit_type":"Normal"')
                        changed = True
                    if '"exited_cleanly":false' in text:
                        text = text.replace('"exited_cleanly":false', '"exited_cleanly":true')
                        changed = True
                    if changed:
                        fp.write_text(text, encoding="utf-8")
                except OSError:
                    pass

    def _launch_context(self, playwright, platform: str, headless: bool = False):
        """Launch a persistent Chromium context with stealth settings.

        Uses the system Chrome (channel='chrome') for headed mode so sessions
        persist better and the separate "Chrome for Testing" app isn't needed.
        Falls back to bundled Chromium for headless checks.
        """
        profile_dir = self._get_profile_dir(platform)

        # Clean up stale Chrome lock/crash files before launching.
        self._cleanup_profile_locks(profile_dir)

        launch_kwargs = dict(
            user_data_dir=profile_dir,
            headless=headless,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                # Suppress profile-error / restore banners that block interaction
                "--disable-session-crashed-bubble",
                "--hide-crash-restore-bubble",
                "--disable-infobars",
                "--no-default-browser-check",
            ],
            ignore_default_args=["--enable-automation"],
            no_viewport=True,
        )
        # Use system Chrome for headed sessions (better session persistence,
        # no leftover "Chrome for Testing" icon in dock).
        if not headless:
            launch_kwargs["channel"] = "chrome"

        # Attempt launch with a retry — if Chrome is still releasing profile
        # locks from a previous session, wait briefly and try again.
        ctx = None
        last_err: Optional[Exception] = None
        for attempt in range(1, 3):
            try:
                ctx = playwright.chromium.launch_persistent_context(**launch_kwargs)
                break
            except Exception as err:
                last_err = err
                if attempt == 1:
                    # First failure — clean up again, wait for old Chrome to
                    # fully exit, then retry.
                    logger.warning(
                        f"[Browser] Launch attempt {attempt} failed ({err}), "
                        "cleaning profile and retrying…"
                    )
                    time.sleep(3)
                    self._cleanup_profile_locks(profile_dir)

        if ctx is None and "channel" in launch_kwargs:
            # System Chrome failed both times — try bundled Chromium.
            logger.warning(
                f"[Browser] System Chrome failed ({last_err}), "
                "falling back to bundled Chromium"
            )
            launch_kwargs.pop("channel")
            self._cleanup_profile_locks(profile_dir)
            time.sleep(1)
            ctx = playwright.chromium.launch_persistent_context(**launch_kwargs)

        if ctx is None:
            raise RuntimeError(
                f"Could not launch browser for profile {profile_dir}: {last_err}"
            )

        # Tag context so _close_browser_context can clean up the right profile
        ctx._pbf_profile_dir = profile_dir  # type: ignore[attr-defined]
        ctx.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
            "try{if(!window.chrome)window.chrome={runtime:{}};}catch(e){}"
        )
        return ctx

    def _close_browser_context(self, context) -> None:
        """Close a Playwright browser context and clean up profile locks.

        After context.close(), Chrome may take 1-2 seconds to fully release
        the profile directory.  We sleep briefly and then scrub any leftover
        lock/crash files so the *next* launch starts cleanly.
        """
        profile_dir = getattr(context, "_pbf_profile_dir", None)
        try:
            context.close()
        except Exception:
            pass
        # Give Chrome a moment to finish writing profile data & release locks
        time.sleep(2)
        if profile_dir:
            self._cleanup_profile_locks(profile_dir)

    def verify_platform_login(self, platform: str) -> bool:
        """Headless quick-check — returns True if the saved session is still active.

        Opens a headless browser with the platform's saved profile, navigates to
        the authenticated dashboard URL, and checks whether we land on a login wall.
        Updates the session file in-place after the check.
        """
        _auth_check_urls: Dict[str, str] = {
            "amazon_kdp":   "https://kdp.amazon.com/en_US/bookshelf",
            "gumroad":      "https://gumroad.com/products",
            "payhip":       "https://payhip.com/products",
            "etsy":         "https://www.etsy.com/your/shops/me",
            "kobo":         "https://www.kobo.com/writinglife",
            "apple_books":  "https://authors.apple.com",
        }
        url = _auth_check_urls.get(platform, "")
        if not url:
            return False
        label = _PLATFORM_LABELS.get(platform, platform)
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                context = self._launch_context(p, platform, headless=True)
                page = context.pages[0] if context.pages else context.new_page()
                try:
                    page.goto(url, timeout=12000, wait_until="commit")
                except Exception:
                    pass
                time.sleep(2)
                final_url = ""
                try:
                    final_url = page.url
                except Exception:
                    pass
                self._close_browser_context(context)
            logged_in = bool(final_url) and not _is_login_page(final_url, platform)
            self._save_login(platform, logged_in)
            logger.info(
                f"[Verify] {label}: {'✓ active' if logged_in else '✗ session expired'} "
                f"({final_url!r})"
            )
            return logged_in
        except Exception as exc:
            logger.warning(f"[Verify] {label}: check failed — {exc}")
            return False

    # ------------------------------------------------------------------
    # Per-platform form fillers
    # ------------------------------------------------------------------

    def _fill_kdp(self, page, context, meta: Dict, author: str) -> None:
        """Fill the KDP new-paperback form across all 3 steps.

        Step 1 — Book Details: language, title, subtitle, series, author,
                 description (with AI disclosure appended), 7 keywords.
        Step 2 — Book Content: upload interior PDF, select "Upload a cover",
                 upload cover PDF.
        Step 3 — Pricing: set US list price.

        The Publish button is highlighted in gold; user clicks it manually.
        Browser stays open until user closes it.
        """
        label = "Amazon KDP"
        # KDP has its own dedicated AI-generated content declaration section
        # on the Book Content page — don't pollute the description with it.
        full_description = meta["description"]

        # KDP splits author into first/last; put full pen name in last name
        author_first = ""
        author_last = author

        logger.info("[KDP] Navigating to new paperback form…")
        # Auto-dismiss any Chrome dialogs (e.g. "restore pages" after crash)
        page.on("dialog", lambda d: d.dismiss())
        page.goto(
            "https://kdp.amazon.com/en_US/title-setup/paperback/new/details",
            timeout=60000,
        )
        page.wait_for_load_state("domcontentloaded", timeout=30000)
        time.sleep(1)

        # Dismiss any Chrome "didn't shut down correctly" infobar via JS
        page.evaluate("""() => {
            // Remove Chrome's crash restore infobar if present
            const infobar = document.querySelector('div[id="infobar-container"]')
                || document.querySelector('.infobar');
            if (infobar) infobar.remove();
        }""")

        if _is_login_page(page.url, "amazon_kdp"):
            self._save_login("amazon_kdp", False)
            raise RuntimeError(
                "Amazon KDP session expired — log in on the Platforms page first."
            )
        logger.info("[KDP] Authenticated — filling Book Details…")

        # Wait for React to render the form fields before attempting to fill.
        try:
            page.wait_for_selector("#data-print-book-title", timeout=20000)
        except Exception:
            pass

        # ── Step 1: Book Details ──────────────────────────────────────
        self._safe_select(page, "#data-print-book-language", "en")
        self._safe_fill(page, "#data-print-book-title", meta["title"])
        self._safe_fill(page, "#data-print-book-subtitle", meta["subtitle"])

        self._safe_fill(page, "#data-print-book-primary-author-first-name", author_first)
        self._safe_fill(page, "#data-print-book-primary-author-last-name", author_last)

        # Description — use CKEditor's JS API to properly set content.
        # CKEDITOR.instances['editor1'].setData(html) syncs both the
        # visible editor AND the hidden form input.
        try:
            desc_html = "".join(
                f"<p>{line}</p>" if line.strip() else "<p>&nbsp;</p>"
                for line in full_description.split("\n")
            )
            page.evaluate("""(html) => {
                if (typeof CKEDITOR !== 'undefined' && CKEDITOR.instances['editor1']) {
                    CKEDITOR.instances['editor1'].setData(html);
                    CKEDITOR.instances['editor1'].updateElement();
                }
            }""", desc_html)
            logger.info("[KDP] Description filled via CKEditor API")
        except Exception as _de:
            logger.warning(f"[KDP] Description fill failed: {_de}")

        # Publishing rights — click "I own the copyright" radio.
        # The radio has id="non-public-domain", name="data-print-book-is-public-domain".
        try:
            page.evaluate("""() => {
                const r = document.getElementById('non-public-domain');
                if (r) { r.click(); r.checked = true;
                    r.dispatchEvent(new Event('change', {bubbles: true})); }
            }""")
            logger.info("[KDP] Publishing rights set")
        except Exception:
            pass

        # Adult content — select "No" BEFORE keywords/categories.
        # The categories React widget requires this to be answered first.
        # Radio name has brackets: data[print_book][is_adult_content]-radio
        # which breaks CSS selectors, so use JS click directly.
        try:
            page.evaluate("""() => {
                for (const r of document.querySelectorAll('input[type="radio"]')) {
                    if (r.name && r.name.includes('adult') && r.value === 'false') {
                        r.click(); r.checked = true;
                        r.dispatchEvent(new Event('change', {bubbles: true}));
                        return;
                    }
                }
            }""")
            time.sleep(0.5)
            logger.info("[KDP] Adult content answered: No")
        except Exception:
            pass

        # Keywords (up to 7)
        for i, kw in enumerate(meta["keywords"][:7]):
            self._safe_fill(page, f"#data-print-book-keywords-{i}", kw)

        # Wait for React categories widget to enable after adult content answer
        time.sleep(1)

        # Categories — navigate KDP's tree picker
        self._fill_kdp_categories(page, meta.get("puzzle_type", ""))

        # Series — placed after other fields so the page is fully rendered and
        # the section is loaded. Must use interactive modal (hidden inputs have
        # form-submit-blacklist class and are ignored on form submit).
        if meta["series_name"]:
            import re as _re
            vol_num = ""
            vol_match = _re.search(r'[Vv]ol(?:ume)?\.?\s*(\d+)', meta["title"])
            if vol_match:
                vol_num = vol_match.group(1)
            elif meta.get("upload_order"):
                vol_num = str(meta["upload_order"])
            try:
                self._fill_kdp_series(page, meta["series_name"], vol_num)
            except Exception as _se:
                logger.warning(f"[KDP] Series fill failed: {_se} — set manually")

        # ── Book-type checkboxes (Large-print) ──────────────────────
        # None of our puzzle books are low-content — they all contain
        # substantial puzzle content and require an ISBN.
        # Do NOT check the low-content checkbox for any book size.

        # Check "Large-print book" if the title indicates it
        if "large print" in meta["title"].lower():
            try:
                page.evaluate("""() => {
                    for (const cb of document.querySelectorAll('input[type="checkbox"]')) {
                        const lbl = document.querySelector('label[for="' + cb.id + '"]');
                        const txt = (lbl ? lbl.textContent : '').toLowerCase();
                        if (txt.includes('large-print') || txt.includes('large print')) {
                            if (!cb.checked) {
                                cb.click();
                                cb.dispatchEvent(new Event('change', {bubbles: true}));
                            }
                        }
                    }
                }""")
                logger.info("[KDP] Large-print book checkbox checked")
            except Exception:
                pass
        time.sleep(0.5)

        logger.info("[KDP] Book Details filled — clicking Save and Continue…")
        # Clear any stale modals that might block the button click
        page.keyboard.press("Escape")
        time.sleep(0.5)
        page.keyboard.press("Escape")
        time.sleep(0.3)
        self._dismiss_kdp_modals(page)
        time.sleep(0.5)
        # Extra cleanup: nuke ALL popover containers and overlays from orbit
        # AND remove any lingering series popovers entirely from the DOM
        page.evaluate("""() => {
            document.querySelectorAll(
                '.a-popover-wrapper, .a-popover-modal, .a-popover-bg, '
                + '#a-popover-lgtbox, .a-modal-scroller'
            ).forEach(el => el.remove());
        }""")
        time.sleep(0.3)
        self._click_save_continue(page)

        # Verify we actually navigated to Step 2 (Content page).
        # If the URL still contains '/details', the click didn't work
        # — possibly due to validation errors or a stuck modal.
        time.sleep(2)
        for _nav_attempt in range(3):
            try:
                current_url = page.url
            except Exception:
                # Context destroyed = page is navigating — wait and re-check
                time.sleep(3)
                try:
                    current_url = page.url
                except Exception:
                    break
            if '/content' in current_url:
                break
            # Check for ACTUAL validation error banners (not general form labels)
            try:
                _val_errors = page.evaluate("""() => {
                    const errors = [];
                    for (const el of document.querySelectorAll(
                        '.a-alert-error .a-alert-content, '
                        + '.a-form-error, '
                        + '.a-box-inner .a-alert-content'
                    )) {
                        if (el.getBoundingClientRect().width > 0) {
                            const t = el.textContent.trim();
                            if (t.length > 2 && t.length < 300) errors.push(t);
                        }
                    }
                    return errors;
                }""")
                if _val_errors:
                    logger.warning(f"[KDP] Validation errors on details page: {_val_errors}")
            except Exception:
                # Context destroyed during eval — page is navigating
                time.sleep(3)
                break

            logger.warning(f"[KDP] Still on details page (attempt {_nav_attempt + 1}/3) — retrying Save and Continue…")
            try:
                # Aggressively remove ALL overlays and popovers from DOM
                self._dismiss_kdp_modals(page)
                page.evaluate("""() => {
                    document.querySelectorAll(
                        '.a-popover-wrapper, .a-popover-modal, .a-popover-bg, '
                        + '#a-popover-lgtbox, .a-modal-scroller'
                    ).forEach(el => el.remove());
                }""")
                time.sleep(0.5)
                self._click_save_continue(page)
                time.sleep(3)
            except Exception:
                # Context destroyed = navigating — that's fine
                time.sleep(3)
                break

        try:
            if '/content' not in page.url:
                logger.error("[KDP] Failed to navigate to Content page after 3 attempts — still on: " + page.url)
        except Exception:
            pass

        # Wait for Step 2 file input
        try:
            page.wait_for_selector("input[type='file']", timeout=15000)
        except Exception:
            time.sleep(3)

        # ── Step 2: Book Content ──────────────────────────────────────
        logger.info("[KDP] Filling Book Content…")

        # ── Step 2.0: DOM Diagnostic ─────────────────────────────────
        # Scroll to bottom then top to trigger lazy-loading of all sections.
        page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        time.sleep(3)
        page.evaluate("() => window.scrollTo(0, 0)")
        time.sleep(2)

        # Dump ALL radios (including hidden ones) and selects for diagnostics.
        _dom_dump = page.evaluate("""() => {
            const d = {radios: [], selects: [], fileInputs: 0};
            for (const r of document.querySelectorAll('input[type="radio"]')) {
                const rect = r.getBoundingClientRect();
                const lbl = document.querySelector('label[for="' + r.id + '"]');
                d.radios.push({
                    id: r.id, name: r.name, value: r.value,
                    checked: r.checked, disabled: r.disabled,
                    visible: rect.width > 0,
                    label: (lbl?.textContent || '').trim().slice(0, 80),
                    y: Math.round(rect.top),
                });
            }
            for (const s of document.querySelectorAll('select')) {
                const rect = s.getBoundingClientRect();
                d.selects.push({
                    id: s.id, name: s.name,
                    visible: rect.width > 0,
                    options: Array.from(s.options).map(o => o.value + '|' + o.text.trim().slice(0, 40)),
                    y: Math.round(rect.top),
                });
            }
            d.fileInputs = document.querySelectorAll('input[type="file"]').length;
            return d;
        }""")
        logger.info(f"[KDP] DOM dump: {len(_dom_dump['radios'])} radios, "
                     f"{len(_dom_dump['selects'])} selects, "
                     f"{_dom_dump['fileInputs']} file inputs")
        for r in _dom_dump['radios']:
            logger.info(f"[KDP]   radio: id={r['id']} name={r['name']} "
                         f"val={r['value']} label='{r['label']}' "
                         f"vis={r['visible']} chk={r['checked']} y={r['y']}")
        for s in _dom_dump['selects']:
            logger.info(f"[KDP]   select: id={s['id']} name={s['name']} "
                         f"vis={s['visible']} opts={s['options'][:4]} y={s['y']}")

        # ── Step 2.1: Trim Size ──────────────────────────────────────
        # Dynamic trim size selection based on metadata.
        # Known KDP button IDs (from live DOM probe):
        #   8.5x11: BUTTON#trim-size-standard-option-1-3-announce
        #   6x9:    BUTTON#trim-size-standard-option-0-1-announce  (or text match)
        # Fallback: text-match any button containing the target dimensions.
        _target_trim = meta.get("trim_size", (8.5, 11.0))
        _target_w, _target_h = _target_trim
        logger.info(f"[KDP] === Starting Trim Size selection (target: {_target_w} x {_target_h}) ===")
        _trim_done = False

        # Build regex patterns for matching the target size in display text
        # e.g. 8.5 x 11 or 6 x 9
        _w_str = str(_target_w).rstrip('0').rstrip('.')  # "8.5" or "6"
        _h_str = str(_target_h).rstrip('0').rstrip('.')  # "11" or "9"

        try:
            # Check if target size is already selected — if so, skip entirely
            _current_size = page.evaluate(
                """() => (document.getElementById('trim-size-primary-display')?.textContent || '').trim()"""
            )
            logger.info(f"[KDP] Current trim size display: {_current_size!r}")
            if _w_str in _current_size and _h_str in _current_size:
                logger.info(f"[KDP] Trim size already {_w_str} x {_h_str} — skipping picker")
                _trim_done = True
            else:
                # Step 1: Scroll to trim size section and click the open button
                page.evaluate(
                    """() => {
                        const el = document.getElementById('trim-size-btn-announce')
                                || document.getElementById('trim-size-btn');
                        if (el) el.scrollIntoView({block: 'center', behavior: 'smooth'});
                    }"""
                )
                time.sleep(1)

                # Click using stable ID — most reliable method
                _size_clicked = False
                try:
                    _open_btn = page.locator('#trim-size-btn-announce').first
                    if _open_btn.is_visible(timeout=3000):
                        _open_btn.click(timeout=5000)
                        _size_clicked = True
                        logger.info("[KDP] Clicked trim-size-btn-announce (ID)")
                except Exception:
                    pass

                if not _size_clicked:
                    # Fallback: find by text content
                    _r = page.evaluate("""() => {
                        for (const el of document.querySelectorAll('button, span, a, [role="button"]')) {
                            const t = (el.textContent || '').trim().toLowerCase();
                            if (t === 'select a different size') {
                                el.scrollIntoView({block: 'center'});
                                el.click();
                                return el.id || el.tagName;
                            }
                        }
                        return false;
                    }""")
                    if _r:
                        _size_clicked = True
                        logger.info(f"[KDP] Clicked size open button (JS fallback): {_r}")

                if not _size_clicked:
                    logger.warning("[KDP] Could not click 'Select a different size'")
                else:
                    # Step 2: Wait for picker to open
                    time.sleep(3)

                    # Step 3: Click the target trim size option
                    # Known IDs: 8.5x11 = trim-size-standard-option-1-3-announce
                    #             6x9   = trim-size-standard-option-0-1-announce
                    _TRIM_ID_MAP = {
                        (8.5, 11.0): "trim-size-standard-option-1-3-announce",
                        (6.0, 9.0): "trim-size-standard-option-0-1-announce",
                    }
                    _trim_picked = False
                    _target_id = _TRIM_ID_MAP.get((_target_w, _target_h))

                    # Primary: stable ID
                    if _target_id:
                        try:
                            _opt = page.locator(f'#{_target_id}').first
                            if _opt.is_visible(timeout=2000):
                                _opt.click(timeout=5000)
                                _trim_picked = f'ID: {_target_id}'
                                logger.info(f"[KDP] Picked trim size via {_trim_picked}")
                        except Exception:
                            pass

                    # Fallback A: any button with text matching target dimensions
                    if not _trim_picked:
                        _text_pattern = f"{_w_str} x {_h_str}"
                        try:
                            _opt = page.locator(f'button:has-text("{_text_pattern}")').first
                            if _opt.is_visible(timeout=2000):
                                _opt.click(timeout=5000)
                                _trim_picked = f'button:has-text({_text_pattern})'
                                logger.info(f"[KDP] Picked trim size via {_trim_picked}")
                        except Exception:
                            pass

                    # Fallback B: JS — find any button whose text matches target w and h
                    if not _trim_picked:
                        _trim_picked = page.evaluate("""(tw, th) => {
                            const reW = new RegExp(tw.replace('.', '[.,]'));
                            const reH = new RegExp('\\\\b' + th + '\\\\b');
                            for (const el of document.querySelectorAll('button, span, div, li')) {
                                const t = (el.textContent || '').trim();
                                if (t.length === 0 || t.length > 100) continue;
                                if (reW.test(t) && reH.test(t)) {
                                    if (el.id === 'trim-size-primary-display') continue;
                                    if (el.id === 'trim-size-selected-option-announce') continue;
                                    el.scrollIntoView({block: 'center'});
                                    el.click();
                                    return 'JS: id=' + el.id + ' tag=' + el.tagName + ' text=' + t.slice(0,50);
                                }
                            }
                            const btns = [];
                            for (const b of document.querySelectorAll('button')) {
                                const t = (b.textContent||'').trim().slice(0,40);
                                if (t) btns.push(b.id + ':' + t);
                            }
                            return 'NOT FOUND. Buttons: ' + btns.slice(0,15).join(' | ');
                        }""", _w_str, _h_str)
                        if _trim_picked and not _trim_picked.startswith('NOT FOUND'):
                            logger.info(f"[KDP] Trim picked (JS): {_trim_picked}")
                        else:
                            logger.warning(f"[KDP] {_w_str}x{_h_str} not found. Diagnostic: {_trim_picked}")
                            _trim_picked = None

                    _trim_done = bool(_trim_picked)
        except Exception as _te:
            logger.warning(f"[KDP] Trim size selection error: {_te}")

        # BARRIER: Wait for page to fully settle after trim size change.
        if _trim_done:
            logger.info("[KDP] Waiting for trim size change to settle…")
            time.sleep(5)
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                time.sleep(3)
        else:
            time.sleep(3)
        logger.info("[KDP] === Trim Size complete ===")

        # ── Step 2.2: ISBN ───────────────────────────────────────────
        # Select "Get a free KDP ISBN" radio, then click "Assign ISBN" button.
        logger.info("[KDP] === Starting ISBN ===")
        try:
            page.evaluate("""() => {
                for (const lbl of document.querySelectorAll('label')) {
                    const t = lbl.textContent.toLowerCase();
                    if (t.includes('free') && t.includes('isbn') && !t.includes('own')) {
                        lbl.click();
                        const r = document.getElementById(lbl.getAttribute('for') || '');
                        if (r) { r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }
                        return;
                    }
                }
            }""")
            logger.info("[KDP] Free ISBN radio selected")
        except Exception:
            pass
        time.sleep(1)

        # Poll for the "Assign ISBN" button — include .a-button-text spans
        _isbn_done = False
        for _attempt in range(12):
            try:
                _isbn_done = page.evaluate("""() => {
                    for (const el of document.querySelectorAll(
                        'button, input[type="submit"], input[type="button"], ' +
                        '.a-button-text, .a-button-inner, [role="button"]'
                    )) {
                        if (el.getBoundingClientRect().width === 0) continue;
                        const t = (el.textContent || el.value || '').trim().toLowerCase();
                        if (t.includes('assign') && t.includes('isbn')) {
                            el.click(); return true;
                        }
                    }
                    return false;
                }""")
            except Exception:
                pass
            if _isbn_done:
                logger.info("[KDP] Assign ISBN button clicked (first)")
                break
            time.sleep(0.5)

        if _isbn_done:
            # A confirmation popup appears with a SECOND "Assign ISBN" button.
            time.sleep(2)
            _isbn_confirmed = False
            for _ca in range(20):  # up to 10 s
                try:
                    _isbn_confirmed = page.evaluate("""() => {
                        // Check popovers / modals first
                        const containers = [
                            ...document.querySelectorAll('[id^="a-popover-content-"]'),
                            ...document.querySelectorAll('.a-popover-modal, .a-modal-scroller, [role="dialog"]'),
                        ];
                        for (const c of containers) {
                            if (c.getBoundingClientRect().width === 0) continue;
                            for (const el of c.querySelectorAll(
                                'button, .a-button-text, input[type="submit"], '
                                + 'input[type="button"], a[role="button"], [role="button"]'
                            )) {
                                if (el.getBoundingClientRect().width === 0) continue;
                                const t = (el.textContent || el.value || '').trim().toLowerCase();
                                if ((t.includes('assign') && t.includes('isbn'))
                                    || t === 'ok' || t === 'confirm' || t === 'yes'
                                    || t === 'continue' || t === 'got it' || t === 'done') {
                                    el.click();
                                    return 'popup: ' + t.slice(0, 40);
                                }
                            }
                        }
                        return false;
                    }""")
                except Exception:
                    pass
                if _isbn_confirmed:
                    logger.info(f"[KDP] ISBN popup confirmed: {_isbn_confirmed}")
                    time.sleep(3)
                    break
                time.sleep(0.5)
            if not _isbn_confirmed:
                logger.warning("[KDP] ISBN popup confirmation not found — may need manual confirm")
                time.sleep(2)
        else:
            logger.warning("[KDP] Assign ISBN button not found — assign manually")

        # ── Capture ASIN from URL ─────────────────────────────────────
        # The ASIN appears in the page URL once KDP creates the book record
        # (after Step 1's Save and Continue). We read it here — after the
        # ISBN assignment step — to guarantee enough settle time before
        # attempting to retrieve it.  Retry up to 3 times with a short
        # delay in case the page is still transitioning.
        import re as _re_mod
        _captured_asin = None
        for _asin_try in range(3):
            time.sleep(2)
            try:
                _url_m = _re_mod.search(r'/paperback/([A-Z0-9]{10})/', page.url)
                if _url_m:
                    _candidate = _url_m.group(1)
                    if _candidate.startswith('B'):
                        _captured_asin = _candidate
                        break
            except Exception:
                pass
        if _captured_asin:
            logger.info(f"[KDP] ASIN captured from URL: {_captured_asin}")
            try:
                _out_dir = str(Path(meta["interior_pdf"]).parent)
                _folder_name = Path(_out_dir).name
                _fparts = _folder_name.rsplit("_", 1)
                _bid = (
                    _fparts[-1]
                    if len(_fparts[-1]) == 8
                    and all(c in "0123456789abcdef" for c in _fparts[-1])
                    else None
                )
                if _bid:
                    _log_path = str(
                        get_project_root()
                        / self._settings.get("output", {}).get("publish_log", "data/publish_log.json")
                    )
                    with open(_log_path, "r", encoding="utf-8") as _lf:
                        _log_data = json.load(_lf)
                    for _e in _log_data.get("publishes", []):
                        if _e.get("book_id") == _bid and not _e.get("asin", "").strip():
                            _e["asin"] = _captured_asin
                            break
                    with open(_log_path, "w", encoding="utf-8") as _lf:
                        json.dump(_log_data, _lf, indent=2, ensure_ascii=False)
                    logger.info(f"[KDP] ASIN {_captured_asin} recorded for book_id {_bid}")
                else:
                    logger.warning(f"[KDP] ASIN captured but book_id not found in folder: {_folder_name}")
            except Exception as _ae:
                logger.warning(f"[KDP] ASIN captured but failed to write to publish_log: {_ae}")
        else:
            logger.info("[KDP] ASIN not yet readable from URL — use Sync ASINs once book goes Live")

        # ── Interior PDF ──────────────────────────────────────────────
        interior_pdf = Path(meta["interior_pdf"])
        if interior_pdf.exists():
            file_inputs = page.locator("input[type='file']")
            if file_inputs.count():
                file_inputs.first.set_input_files(str(interior_pdf))
                logger.info(f"[KDP] Interior uploaded: {interior_pdf.name}")
                time.sleep(10)
        else:
            logger.warning(f"[KDP] Interior PDF not found: {interior_pdf}")

        # Ink and Paper Type — Black & white interior with white paper
        # NOTE: Options may only appear after interior PDF finishes processing.
        # Options: "Black & white interior with cream paper",
        #          "Black & white interior with white paper",
        #          "Standard color interior with white paper",
        #          "Premium color interior with white paper"
        try:
            _ink_result = page.evaluate("""() => {
                // Try label elements first
                for (const lbl of document.querySelectorAll('label')) {
                    const t = lbl.textContent.toLowerCase();
                    if (t.includes('black') && t.includes('white') && t.includes('white paper')) {
                        lbl.click();
                        const r = document.getElementById(lbl.getAttribute('for') || '');
                        if (r) { r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }
                        return 'label: ' + lbl.textContent.trim().slice(0, 80);
                    }
                }
                // Fallback: search all clickable elements (tiles, buttons, divs)
                for (const el of document.querySelectorAll(
                    '.a-button-text, [role="radio"], [role="option"], ' +
                    'span, div, td'
                )) {
                    if (el.getBoundingClientRect().width === 0) continue;
                    const t = (el.textContent || '').toLowerCase();
                    // Only match on elements with short text to avoid matching the page body
                    if (t.length > 200) continue;
                    if (t.includes('black') && t.includes('white') && t.includes('white paper')) {
                        el.click();
                        // Also check if there's a radio inside or nearby
                        const radio = el.querySelector('input[type="radio"]')
                            || el.parentElement?.querySelector('input[type="radio"]');
                        if (radio) {
                            radio.click(); radio.checked = true;
                            radio.dispatchEvent(new Event('change', {bubbles: true}));
                        }
                        return 'tile: ' + t.trim().slice(0, 80);
                    }
                }
                // Fallback: try radio inputs by value containing 'bw' or 'black'
                for (const r of document.querySelectorAll('input[type="radio"]')) {
                    if (r.getBoundingClientRect().width === 0) continue;
                    const v = (r.value || '').toLowerCase();
                    const lbl = document.querySelector('label[for="' + r.id + '"]');
                    const lt = (lbl?.textContent || '').toLowerCase();
                    if ((v.includes('bw') || v.includes('black'))
                        && (lt.includes('white paper') || v.includes('white'))) {
                        r.click(); r.checked = true;
                        r.dispatchEvent(new Event('change', {bubbles: true}));
                        if (lbl) lbl.click();
                        return 'radio-val: ' + v + ' | ' + lt.slice(0, 60);
                    }
                }
                // Debug output
                const dbg = [];
                for (const lbl of document.querySelectorAll('label')) {
                    const t = lbl.textContent.trim();
                    if (t.toLowerCase().match(/interior|paper|color|ink|cream|white|black|premium|standard/)) {
                        dbg.push('L:' + t.slice(0, 60));
                    }
                }
                for (const r of document.querySelectorAll('input[type="radio"]')) {
                    if (r.getBoundingClientRect().width === 0) continue;
                    const lbl = document.querySelector('label[for="' + r.id + '"]');
                    const lt = (lbl?.textContent || '').trim().slice(0, 50);
                    if (lt.toLowerCase().match(/interior|paper|color|ink|cream|white|black|premium|standard/)) {
                        dbg.push('R:' + r.name + '=' + r.value + '|' + lt);
                    }
                }
                return 'NOT_FOUND|debug:' + dbg.join('; ');
            }""")
            logger.info(f"[KDP] Ink/paper type: {_ink_result}")
        except Exception as _pe:
            logger.warning(f"[KDP] Ink/paper selection error: {_pe}")

        # Bleed — No Bleed
        try:
            page.evaluate("""() => {
                for (const lbl of document.querySelectorAll('label')) {
                    const t = lbl.textContent.toLowerCase();
                    if (t.includes('no bleed') || t.includes('no-bleed')) {
                        lbl.click();
                        const r = document.getElementById(lbl.getAttribute('for') || '');
                        if (r) { r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }
                        return;
                    }
                }
            }""")
        except Exception:
            pass

        # ── Cover Upload ──────────────────────────────────────────────
        # User says: choose to upload your own cover instead of cover creation.
        # The label text on KDP is something like:
        #   "Upload a cover you already have (PDF, JPEG, or TIFF)"
        # We match broadly: any label with 'upload' + 'cover' that isn't
        # the Cover Creator option.
        try:
            _cover_radio = page.evaluate("""() => {
                // Strategy 1: scan labels for 'upload' + 'cover'/'already'
                for (const lbl of document.querySelectorAll('label')) {
                    const t = lbl.textContent.trim().toLowerCase();
                    if ((t.includes('upload') && (t.includes('cover') || t.includes('already')))
                        && !t.includes('creator')) {
                        lbl.click();
                        const r = document.getElementById(lbl.getAttribute('for') || '');
                        if (r) { r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }
                        return 'label: ' + t.slice(0, 60);
                    }
                }
                // Strategy 2: radio with value containing UPLOAD (not CREATOR)
                for (const r of document.querySelectorAll('input[type="radio"]')) {
                    if (r.getBoundingClientRect().width === 0) continue;
                    const v = (r.value || '').toUpperCase();
                    if (v.includes('UPLOAD') && !v.includes('CREAT')) {
                        const lbl = document.querySelector('label[for="' + r.id + '"]');
                        if (lbl) lbl.click();
                        r.click(); r.checked = true;
                        r.dispatchEvent(new Event('change', {bubbles: true}));
                        return 'radio-val: ' + v;
                    }
                }
                // Strategy 3: .a-button-text or link with 'upload' text
                for (const el of document.querySelectorAll(
                    'a, button, [role="button"], .a-button-text'
                )) {
                    if (el.getBoundingClientRect().width === 0) continue;
                    const t = (el.textContent || '').toLowerCase();
                    if (t.includes('upload') && t.includes('cover') && !t.includes('creator')) {
                        el.click();
                        return 'button: ' + t.slice(0, 60);
                    }
                }
                // Strategy 4: dump all visible radios for debugging
                const debug = [];
                for (const r of document.querySelectorAll('input[type="radio"]')) {
                    if (r.getBoundingClientRect().width === 0) continue;
                    const lbl = document.querySelector('label[for="' + r.id + '"]');
                    debug.push(r.name + '=' + r.value + ' lbl=' + (lbl?.textContent||'').trim().slice(0,40));
                }
                return 'NOT_FOUND|radios:' + debug.join('; ');
            }""")
            if _cover_radio and not str(_cover_radio).startswith('NOT_FOUND'):
                logger.info(f"[KDP] Cover option: {_cover_radio}")
                time.sleep(1.5)
            else:
                logger.warning(f"[KDP] Cover radio not found — {_cover_radio}")
        except Exception as _ce:
            logger.warning(f"[KDP] Cover selection error: {_ce}")

        # Upload cover PDF
        cover_pdf = Path(meta["cover_pdf"])
        if cover_pdf.exists():
            try:
                page.wait_for_selector("input[type='file']", timeout=8000)
            except Exception:
                pass
            file_inputs = page.locator("input[type='file']")
            count = file_inputs.count()
            target = file_inputs.nth(count - 1) if count > 1 else file_inputs.first
            target.set_input_files(str(cover_pdf))
            logger.info(f"[KDP] Cover uploaded: {cover_pdf.name}")
            time.sleep(8)
        else:
            logger.warning(f"[KDP] Cover PDF not found: {cover_pdf}")

        # ── Step 2.3: AI-Generated Content Declaration ────────────────
        # Placed AFTER manuscript + cover uploads so the page is fully settled.
        # CONFIRMED BY LIVE DOM PROBE:
        #   - Yes/No are <a> LINKS (NOT radio buttons). All radio-based code fails.
        #   - AI question anchor: id="generative-ai-questionnaire-question"
        #   - Select IDs: generative-ai-questionnaire-{text,images,translations}
        #   - Text select value:   ENTIRE_AND_MINIMAL
        #   - Images select value: MANY_AND_MINIMAL
        #   - Translations:        NONE (no AI translations)
        #   - Tool text inputs appear inside the accordion after Yes is clicked
        logger.info("[KDP] === Starting AI Content Declaration ===")
        try:
            # ── Scroll to AI section using its STABLE DOM ID ──────────
            page.evaluate("""() => {
                const el = document.getElementById('generative-ai-questionnaire-question');
                if (el) el.scrollIntoView({block: 'center', behavior: 'smooth'});
                else window.scrollTo(0, document.documentElement.scrollHeight * 0.85);
            }""")
            time.sleep(2)

            # ── Click "Yes" ─────────────────────────────────────────────
            # CONFIRMED: Yes/No are <a> LINKS, not radio buttons.
            # The question span has id="generative-ai-questionnaire-question".
            # Walk up from it to find the containing section, then click the Yes <a>.
            _ai_clicked = page.evaluate("""() => {
                const log = [];

                // Primary anchor: stable ID on the question span
                const qSpan = document.getElementById('generative-ai-questionnaire-question');
                if (!qSpan) {
                    log.push('ERROR: generative-ai-questionnaire-question not found');
                    return {found: false, log};
                }
                log.push('Found question span: ' + qSpan.textContent.trim().slice(0, 60));

                // Walk up to find the section container that holds Yes/No <a> links
                let container = qSpan;
                for (let i = 0; i < 12; i++) {
                    container = container.parentElement;
                    if (!container || container === document.body) break;
                    for (const a of container.querySelectorAll('a')) {
                        const t = (a.textContent || '').trim();
                        if (t === 'Yes') {
                            log.push('Found Yes <a> at level ' + i
                                     + ' href=' + (a.href||'').slice(0,60));
                            a.scrollIntoView({block: 'center'});
                            a.click();
                            return {found: true, method: 'a_link_from_question_id', log};
                        }
                    }
                }

                // Fallback: find Yes <a> by proximity to the question span
                log.push('Container walk failed — trying proximity fallback');
                const qRect = qSpan.getBoundingClientRect();
                for (const a of document.querySelectorAll('a')) {
                    if ((a.textContent || '').trim() !== 'Yes') continue;
                    const ar = a.getBoundingClientRect();
                    if (Math.abs(ar.top - qRect.top) < 300 && ar.width > 0) {
                        log.push('Proximity Yes found: top=' + ar.top + ' qTop=' + qRect.top);
                        a.click();
                        return {found: true, method: 'proximity', log};
                    }
                }

                log.push('Yes link not found anywhere near the AI question');
                return {found: false, log};
            }""")

            if _ai_clicked.get("found"):
                logger.info(f"[KDP] AI Yes clicked via {_ai_clicked.get('method')}: "
                             f"{_ai_clicked.get('log')}")
            else:
                logger.warning(f"[KDP] AI Yes NOT clicked: {_ai_clicked.get('log')}")

            # Wait for the accordion to expand after clicking Yes
            time.sleep(3)

            # ── Fill the selects using their CONFIRMED STABLE IDs ────────────
            # Values confirmed by live DOM probe:
            #   generative-ai-questionnaire-text   -> ENTIRE_AND_MINIMAL
            #   generative-ai-questionnaire-images -> MANY_AND_MINIMAL
            #   generative-ai-questionnaire-translations -> NONE (no AI translations)
            _ai_subs = page.evaluate("""() => {
                const log = [];
                const selectSetter = Object.getOwnPropertyDescriptor(
                    HTMLSelectElement.prototype, 'value').set;
                const inputSetter  = Object.getOwnPropertyDescriptor(
                    HTMLInputElement.prototype,  'value').set;
                function fire(el) {
                    el.dispatchEvent(new Event('input',  {bubbles: true}));
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                }

                const selections = [
                    {id: 'generative-ai-questionnaire-text',   value: 'ENTIRE_AND_MINIMAL', tool: 'Ollama'},
                    {id: 'generative-ai-questionnaire-images', value: 'MANY_AND_MINIMAL',   tool: 'SDXL'},
                ];

                for (const {id, value, tool} of selections) {
                    const sel = document.getElementById(id);
                    if (!sel) {
                        log.push('ERROR: #' + id + ' not found');
                        continue;
                    }
                    // Verify the option exists
                    const optExists = Array.from(sel.options).some(o => o.value === value);
                    if (!optExists) {
                        log.push('WARN: #' + id + ' has no option "' + value + '" — opts: '
                            + Array.from(sel.options).map(o => o.value).join(','));
                    }
                    selectSetter.call(sel, value);
                    fire(sel);
                    log.push('#' + id + ' -> ' + value);

                    // Fill the tool name text input near this select
                    // Walk up from the select to find a sibling/nearby text input
                    let node = sel.parentElement;
                    let toolFilled = false;
                    for (let j = 0; j < 10 && node && !toolFilled; j++) {
                        for (const inp of node.querySelectorAll('input, textarea')) {
                            const tp = (inp.type || '').toLowerCase();
                            if (tp === 'radio' || tp === 'checkbox' || tp === 'file'
                                || tp === 'hidden' || tp === 'submit' || tp === 'button') continue;
                            if (inp === sel) continue;
                            inputSetter.call(inp, tool);
                            fire(inp);
                            log.push('#' + id + ' tool => "' + tool + '" (inp.id=' + inp.id + ')');
                            toolFilled = true;
                            break;
                        }
                        node = node.parentElement;
                    }
                    if (!toolFilled) log.push('#' + id + ': no tool input found near select');
                }

                // Translations: select "None" — try exact value first, then text match
                const transSel = document.getElementById('generative-ai-questionnaire-translations');
                if (transSel) {
                    const noneOpt = Array.from(transSel.options).find(
                        o => o.value === 'NONE'
                            || o.text.trim().toLowerCase() === 'none'
                            || o.value.toLowerCase() === 'none'
                    );
                    if (noneOpt) {
                        selectSetter.call(transSel, noneOpt.value);
                        fire(transSel);
                        log.push('translations -> ' + noneOpt.value);
                    } else {
                        log.push('translations: no None option — opts: '
                            + Array.from(transSel.options).map(o => o.value + '(' + o.text.trim() + ')').join(','));
                    }
                } else {
                    log.push('translations select: NOT FOUND');
                }

                return log;
            }""")
            logger.info(f"[KDP] AI sub-questions: {_ai_subs}")
        except Exception as _ai:
            logger.warning(f"[KDP] AI content declaration error: {_ai}")
        logger.info("[KDP] === AI Content Declaration complete ===")
        time.sleep(2)

        # ── Book Preview ──────────────────────────────────────────────
        # KDP requires previewing + approving before Save & Continue.
        # The previewer may open in-page or in a new tab. If it crashes
        # the context, we catch the error and continue — user approves manually.
        try:
            logger.info("[KDP] Waiting for Launch Previewer button…")
            _prev_found = False
            for _pi in range(40):  # max 120s
                _prev_found = page.evaluate("""() => {
                    for (const el of document.querySelectorAll(
                        'button, a, [role="button"], .a-button-text, .a-button-inner'
                    )) {
                        if (el.getBoundingClientRect().width === 0) continue;
                        const t = (el.textContent || el.value || '').trim().toLowerCase();
                        if ((t.includes('launch') && t.includes('preview'))
                            || (t.includes('preview') && t.includes('book'))) {
                            return true;
                        }
                    }
                    return false;
                }""")
                if _prev_found:
                    break
                time.sleep(3)

            if _prev_found:
                logger.info("[KDP] Clicking Launch Previewer…")
                # Click via JS to avoid Amazon button-wrapper issues
                page.evaluate("""() => {
                    for (const el of document.querySelectorAll(
                        'button, a, [role="button"], .a-button-text, .a-button-inner'
                    )) {
                        if (el.getBoundingClientRect().width === 0) continue;
                        const t = (el.textContent || el.value || '').toLowerCase();
                        if ((t.includes('launch') && t.includes('preview'))
                            || (t.includes('preview') && t.includes('book'))) {
                            el.click(); return;
                        }
                    }
                }""")
                time.sleep(5)

                # Check for new tab vs inline
                pages = context.pages
                if len(pages) > 1:
                    _preview_pg = pages[-1]
                    try:
                        _preview_pg.wait_for_load_state("domcontentloaded", timeout=30000)
                        time.sleep(5)
                        _approved = _preview_pg.evaluate("""() => {
                            for (const el of document.querySelectorAll(
                                'button, a, input[type="submit"], .a-button-text'
                            )) {
                                const t = (el.textContent||el.value||'').trim().toLowerCase();
                                if (t === 'approve' || t.startsWith('approve')) {
                                    el.click(); return true;
                                }
                            }
                            return false;
                        }""")
                        if _approved:
                            logger.info("[KDP] Book preview approved (new tab)")
                        else:
                            logger.warning("[KDP] Approve not found — approve preview manually")
                    except Exception as _ptab:
                        logger.warning(f"[KDP] Preview tab error: {_ptab}")
                    try:
                        _preview_pg.close()
                    except Exception:
                        pass
                    time.sleep(2)
                else:
                    # Inline previewer — wait then look for Approve on same page
                    logger.info("[KDP] Preview may be inline…")
                    time.sleep(10)
                    _approved = page.evaluate("""() => {
                        for (const el of document.querySelectorAll(
                            'button, a, .a-button-text, [role="button"]'
                        )) {
                            if (el.getBoundingClientRect().width === 0) continue;
                            const t = (el.textContent||el.value||'').trim().toLowerCase();
                            if (t === 'approve' || t.startsWith('approve')) {
                                el.click(); return true;
                            }
                        }
                        return false;
                    }""")
                    if _approved:
                        logger.info("[KDP] Preview approved (inline)")
                    else:
                        logger.warning("[KDP] Could not auto-approve — do it manually")
                    time.sleep(3)
            else:
                logger.warning("[KDP] Launch Previewer not found — preview manually")
        except Exception as _pe:
            logger.warning(f"[KDP] Preview error: {_pe}")
            time.sleep(2)

        logger.info("[KDP] Content filled — clicking Save and Continue…")
        self._click_save_continue(page)
        # Wait for Step 3 pricing input to appear
        try:
            page.wait_for_selector("#data-print-book-pricing-us, input[id*='pricing']", timeout=15000)
        except Exception:
            time.sleep(3)

        # ── Step 3: Pricing ───────────────────────────────────────────
        logger.info("[KDP] Filling Pricing…")

        # Select primary marketplace (US)
        self._safe_fill(page, "#data-print-book-pricing-us", meta["price"])
        # Also try the generic pricing input
        self._safe_fill(page, "input[name*='price'][id*='us']", meta["price"])

        # Expanded distribution — check if available (puzzle books usually yes)
        expanded = page.locator("input[name*='expanded'], label:has-text('Expanded Distribution') input")
        if expanded.count():
            try:
                expanded.first.check()
            except Exception:
                pass

        logger.info(f"[KDP] Price set: ${meta['price']}")

        # Highlight Publish button
        self._highlight_submit(
            page,
            'input[id*="publish"], button[id*="publish"], '
            'input[value*="Publish"], button:has-text("Publish")',
            "KDP",
        )

        self._inject_status_banner(page, label, "1", "1")
        self._wait_for_user_close(context, label)

    def _fill_kdp_series(self, page, series_name: str, vol_num: str) -> None:
        """Set KDP series via the interactive 'Add to series' popover.

        Strategy:
        1. Click 'Add to series' button to open the popover.
        2. Try to select an existing series that matches series_name.
        3. If the series doesn't exist, dismiss and move on — user can set it manually.
        """
        add_btn = page.locator('[data-test-id="add-series-details-button"]')
        if not add_btn.count():
            add_btn = page.locator("#add_series_button button")
        if not add_btn.count():
            logger.info("[KDP] 'Add to series' button not found — skipping")
            return

        add_btn.first.scroll_into_view_if_needed()
        time.sleep(0.5)

        # Try Playwright click first, fall back to JS click if popover doesn't open.
        popover_text = ""
        for attempt in range(2):
            if attempt == 0:
                try:
                    add_btn.first.click(timeout=5000)
                except Exception:
                    pass
            else:
                page.evaluate("""() => {
                    const btn = document.querySelector('[data-test-id="add-series-details-button"]')
                        || document.querySelector('#add_series_button button');
                    if (btn) btn.click();
                }""")
            time.sleep(2)
            popover_text = page.evaluate("""() => {
                for (const el of document.querySelectorAll('[id^="a-popover-content-"]')) {
                    if (el.getBoundingClientRect().width > 0) return el.textContent;
                }
                return '';
            }""")
            if popover_text:
                break

        if not popover_text:
            logger.info("[KDP] Series popover didn't open — skipping series")
            self._dismiss_kdp_modals(page)
            return

        # ── Try selecting an existing series ──
        existing_found = self._try_select_existing_series(page, series_name, vol_num)
        if existing_found:
            logger.info(f"[KDP] Existing series selected: {series_name}")
        else:
            logger.info(f"[KDP] Series '{series_name}' not found — skipping, set manually if needed")

        # Always clean up: dismiss any popover and remove overlays
        time.sleep(1)
        page.keyboard.press("Escape")
        time.sleep(0.5)
        page.keyboard.press("Escape")
        time.sleep(0.3)
        self._dismiss_kdp_modals(page)
        page.evaluate("""() => {
            document.querySelectorAll(
                '.a-popover-wrapper, .a-popover-modal, .a-popover-bg, '
                + '#a-popover-lgtbox, .a-modal-scroller'
            ).forEach(el => el.remove());
        }""")
        time.sleep(0.5)

    def _try_select_existing_series(self, page, series_name: str, vol_num: str) -> bool:
        """Click 'Existing series' tab, then 'Select series', then pick the series."""
        # Step 1: Click the "Existing series" option/tab to activate that section
        page.evaluate("""() => {
            for (const pop of document.querySelectorAll('[id^="a-popover-content-"]')) {
                if (pop.getBoundingClientRect().width === 0) continue;
                for (const el of pop.querySelectorAll(
                    'label, input[type="radio"], .a-radio, span, div, a, button'
                )) {
                    if (el.getBoundingClientRect().width === 0) continue;
                    const t = (el.textContent || '').trim().toLowerCase();
                    if (t === 'existing series' || t.includes('existing series')
                        || t.includes('existing') && t.includes('series')) {
                        el.click();
                        const r = el.querySelector?.('input[type="radio"]')
                            || (el.tagName === 'LABEL' &&
                                document.getElementById(el.getAttribute('for') || ''));
                        if (r) { r.click(); r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }
                        return;
                    }
                }
            }
        }""")
        time.sleep(1)

        # Step 2: Click "Select series" button
        clicked = page.evaluate("""() => {
            for (const pop of document.querySelectorAll('[id^="a-popover-content-"]')) {
                if (pop.getBoundingClientRect().width === 0) continue;
                for (const el of pop.querySelectorAll(
                    'button, a, .a-button-text, span, label'
                )) {
                    if (el.getBoundingClientRect().width === 0) continue;
                    const t = el.textContent.trim().toLowerCase();
                    if (t === 'select series' ||
                        (t.includes('select') && t.includes('series'))) {
                        el.click(); return true;
                    }
                }
            }
            return false;
        }""")
        if not clicked:
            return False
        time.sleep(1.5)

        # Type series name into search box (if present) to filter the list
        page.evaluate("""(name) => {
            for (const inp of document.querySelectorAll(
                '[id^="a-popover-content-"] input[type="text"], '
                + '[id^="a-popover-content-"] input[type="search"], '
                + '.a-popover-modal input[type="text"]'
            )) {
                if (inp.getBoundingClientRect().width > 0) {
                    inp.value = name;
                    inp.dispatchEvent(new Event('input', {bubbles: true}));
                    inp.dispatchEvent(new Event('change', {bubbles: true}));
                    return;
                }
            }
        }""", series_name)
        time.sleep(1)

        # Find and click the matching series entry from results
        found = page.evaluate("""(name) => {
            const lower = name.toLowerCase();
            for (const sel of [
                '[id^="a-popover-content-"] li',
                '[id^="a-popover-content-"] label',
                '[id^="a-popover-content-"] a',
                '.a-popover-modal li',
                '.a-popover-modal label',
                '.a-popover-modal a',
            ]) {
                for (const el of document.querySelectorAll(sel)) {
                    if (el.getBoundingClientRect().width === 0) continue;
                    if (el.textContent.trim().toLowerCase().includes(lower)) {
                        el.click(); return true;
                    }
                }
            }
            return false;
        }""", series_name)

        if not found:
            return False

        time.sleep(1)
        # Complete entry: Main content → series title → volume → submit
        self._complete_series_entry(page, series_name, vol_num)
        return True

    def _complete_series_entry(self, page, series_name: str, vol_num: str) -> None:
        """Handle Main content selection, fill series title + volume, then submit.

        Called after both 'Select series' (existing found) and 'Create series'.
        KDP shows: Main content | Related content → title input → volume input → Add.
        """
        time.sleep(1)

        # Step A: Click 'Main content' content-type option.
        # Amazon may render this as a radio, card/tile, button, link, or label.
        # We match any visible element whose text contains 'main content'
        # (partial match, not exact), clicking the first match.
        clicked_main = page.evaluate("""() => {
            const containers = [
                ...document.querySelectorAll('[id^="a-popover-content-"]'),
                ...document.querySelectorAll('.a-popover-modal'),
                ...document.querySelectorAll('[class*="series"]'),
            ];
            // First attempt: look inside known popover containers
            for (const c of containers) {
                if (c.getBoundingClientRect().width === 0) continue;
                for (const el of c.querySelectorAll(
                    'button, a, label, input[type="radio"], div[role="button"], ' +
                    '.a-button-text, span[role="radio"], [data-action]'
                )) {
                    if (el.getBoundingClientRect().width === 0) continue;
                    const t = el.textContent.trim().toLowerCase();
                    if (t.includes('main content') || t === 'main') {
                        // If it's a radio, check it
                        if (el.tagName === 'INPUT') {
                            el.checked = true;
                            el.dispatchEvent(new Event('change', {bubbles: true}));
                        }
                        el.click();
                        return 'clicked: ' + t.slice(0, 40);
                    }
                }
            }
            // Second attempt: broader DOM search for anything with 'main content'
            for (const el of document.querySelectorAll(
                'button, a, label, li, div[role="button"], ' +
                'input[type="radio"], span, .a-button-text'
            )) {
                if (el.getBoundingClientRect().width === 0) continue;
                const t = el.textContent.trim().toLowerCase();
                if (t.includes('main content') && t.length < 100) {
                    el.click();
                    return 'broad: ' + t.slice(0, 40);
                }
            }
            // Debug: dump visible text snippets in popover
            const dbg = [];
            for (const c of containers) {
                for (const el of c.querySelectorAll('*')) {
                    if (el.children.length === 0 && el.getBoundingClientRect().width > 0) {
                        const t = el.textContent.trim();
                        if (t.length > 1 && t.length < 80) dbg.push(t);
                    }
                }
            }
            return 'NOT_FOUND|popover_texts:' + dbg.join(' | ').slice(0, 400);
        }""")
        if clicked_main and not str(clicked_main).startswith('NOT_FOUND'):
            logger.info(f"[KDP] Series: Main content — {clicked_main}")
            time.sleep(1)
        else:
            logger.warning(f"[KDP] Series: Main content not found — {clicked_main}")

        # Step B: Fill series title using nativeInputValueSetter (React-compatible)
        filled = page.evaluate("""(name) => {
            for (const inp of document.querySelectorAll(
                '[id^="a-popover-content-"] input[type="text"], '
                + '.a-popover-modal input[type="text"]'
            )) {
                if (inp.getBoundingClientRect().width > 0) {
                    const setter = Object.getOwnPropertyDescriptor(
                        HTMLInputElement.prototype, 'value').set;
                    setter.call(inp, name);
                    inp.dispatchEvent(new Event('input', {bubbles: true}));
                    inp.dispatchEvent(new Event('change', {bubbles: true}));
                    inp.dispatchEvent(new Event('blur', {bubbles: true}));
                    return true;
                }
            }
            return false;
        }""", series_name)
        if filled:
            logger.info(f"[KDP] Series title filled: {series_name}")
        time.sleep(0.5)

        # Step C: Fill volume / book number
        if vol_num:
            page.evaluate("""(num) => {
                for (const inp of document.querySelectorAll(
                    '[id^="a-popover-content-"] input[type="number"], '
                    + '[id^="a-popover-content-"] input[id*="volume"], '
                    + '[id^="a-popover-content-"] input[id*="number"], '
                    + '[id^="a-popover-content-"] input[id*="book"], '
                    + '.a-popover-modal input[type="number"]'
                )) {
                    if (inp.getBoundingClientRect().width > 0) {
                        const setter = Object.getOwnPropertyDescriptor(
                            HTMLInputElement.prototype, 'value').set;
                        setter.call(inp, num);
                        inp.dispatchEvent(new Event('input', {bubbles: true}));
                        inp.dispatchEvent(new Event('change', {bubbles: true}));
                        return;
                    }
                }
            }""", vol_num)
            logger.info(f"[KDP] Series volume: {vol_num}")
            time.sleep(0.5)

        # Step D: Click submit — 'Add to Series', 'Done', 'Save', 'Confirm'
        _submit = page.evaluate("""() => {
            for (const c of [
                ...document.querySelectorAll('[id^="a-popover-content-"]'),
                ...document.querySelectorAll('.a-popover-modal'),
            ]) {
                if (c.getBoundingClientRect().width === 0) continue;
                // First: try primary buttons (add/done/save) — most specific
                for (const btn of c.querySelectorAll(
                    '.a-button-primary .a-button-text, .a-button-primary button, '
                    + '.a-button-primary .a-button-inner, .a-button-primary'
                )) {
                    if (btn.getBoundingClientRect().width === 0) continue;
                    btn.click();
                    return 'primary: ' + (btn.textContent || '').trim().slice(0, 40);
                }
                // Second: any button with add/done/save/confirm text
                for (const btn of c.querySelectorAll(
                    'button, input[type="submit"], .a-button-text, a[role="button"]'
                )) {
                    if (btn.getBoundingClientRect().width === 0) continue;
                    const t = (btn.textContent || btn.value || '').trim().toLowerCase();
                    if (t.includes('add') || t.includes('done') ||
                        t.includes('save') || t.includes('confirm') ||
                        t.includes('submit') || t.includes('create')) {
                        btn.click();
                        return 'clicked: ' + t.slice(0, 40);
                    }
                }
            }
            // Debug: dump all visible buttons in popovers
            const dbg = [];
            for (const c of document.querySelectorAll('[id^="a-popover-content-"], .a-popover-modal')) {
                for (const btn of c.querySelectorAll('button, a, .a-button-text, input[type="submit"]')) {
                    if (btn.getBoundingClientRect().width > 0) {
                        dbg.push(btn.tagName + ':' + (btn.textContent||btn.value||'').trim().slice(0,50));
                    }
                }
            }
            return 'NOT_FOUND|buttons:' + dbg.join(', ').slice(0, 300);
        }""")
        time.sleep(1.5)
        logger.info(f"[KDP] Series entry submitted — {_submit}")

        # If submit failed, clean up the series popover to avoid blocking Save & Continue
        if 'NOT_FOUND' in str(_submit):
            logger.warning("[KDP] Series submit failed — cleaning up popover to unblock page")
            page.keyboard.press("Escape")
            time.sleep(0.5)
            page.keyboard.press("Escape")
            time.sleep(0.5)
            # Remove series popovers from DOM entirely
            page.evaluate("""() => {
                document.querySelectorAll(
                    '.a-popover-wrapper, .a-popover-modal, .a-popover-bg, '
                    + '#a-popover-lgtbox, .a-modal-scroller'
                ).forEach(el => el.remove());
            }""")
            time.sleep(0.5)

    def _create_new_series(self, page, series_name: str, vol_num: str) -> None:
        """Click 'Create series' in the popover then complete the entry form."""
        page.evaluate("""() => {
            for (const pop of document.querySelectorAll('[id^="a-popover-content-"]')) {
                if (pop.getBoundingClientRect().width === 0) continue;
                for (const el of pop.querySelectorAll(
                    'button, a, .a-button-text, .a-button-primary .a-button-text'
                )) {
                    if (el.getBoundingClientRect().width === 0) continue;
                    const t = el.textContent.trim().toLowerCase();
                    if (t.includes('create')) { el.click(); return; }
                }
            }
        }""")
        logger.info("[KDP] 'Create series' clicked")
        time.sleep(2)
        self._complete_series_entry(page, series_name, vol_num)

    def _fill_kdp_categories(self, page, puzzle_type: str = "") -> None:
        """Set KDP categories by walking dropdowns then clicking checkboxes.

        KDP category modal has two parts:
        - LEFT: cascading <select> dropdowns narrow the tree
        - RIGHT: checkboxes appear for leaf categories once the tree is
          narrowed enough — you must CHECK a box to add a "placement"

        Known KDP tree (verified via live probe):
          L0: Humor & Entertainment
          L1:   Puzzles & Games
          (checkboxes appear: Word Search, Sudoku, Puzzles, General, …)
          L2:   Crosswords  (optional deeper dropdown)
          (checkboxes appear: Crostic, Cryptic, Dictionaries, General)
        """
        # Map puzzle_type → (dropdown_path, checkbox_label)
        # dropdown_path: list of labels to select in the cascading <select> elements
        # checkbox_label: the leaf checkbox to tick after the dropdowns are set
        _TYPE_MAP: Dict[str, tuple] = {
            "word_search":    (["Humor & Entertainment", "Puzzles & Games"], "Word Search"),
            "sudoku":         (["Humor & Entertainment", "Puzzles & Games"], "Sudoku"),
            "window_sudoku":  (["Humor & Entertainment", "Puzzles & Games"], "Sudoku"),
            "crossword":      (["Humor & Entertainment", "Puzzles & Games", "Crosswords"], "General"),
            "maze":           (["Humor & Entertainment", "Puzzles & Games"], "Puzzles"),
            "combo":          (["Humor & Entertainment", "Puzzles & Games"], "Puzzles"),
        }
        dropdown_path, checkbox_label = _TYPE_MAP.get(
            puzzle_type,
            (["Humor & Entertainment", "Puzzles & Games"], "Puzzles"),
        )

        try:
            cat_btn = page.locator("#categories-modal-button")
            if not cat_btn.count():
                logger.info("[KDP] Categories button not found — set manually")
                return

            # Wait for the button to become enabled (React enables it after
            # adult-content is answered). Then click, with JS fallback.
            try:
                cat_btn.wait_for(state="attached", timeout=10000)
                # Poll until enabled (up to 10 s)
                for _ in range(20):
                    disabled = page.evaluate(
                        """() => document.querySelector('#categories-modal-button')?.disabled""")
                    if not disabled:
                        break
                    time.sleep(0.5)
                cat_btn.click(timeout=8000)
            except Exception:
                # Fallback: JS click bypasses Playwright's actionability checks
                logger.info("[KDP] Categories button click via JS fallback")
                page.evaluate("""() => {
                    const btn = document.querySelector('#categories-modal-button');
                    if (btn) btn.click();
                }""")
            time.sleep(1.5)

            # Verify modal opened
            modal_open = page.evaluate("""() => {
                for (const m of document.querySelectorAll('.a-popover-modal[role="dialog"]')) {
                    if (m.offsetWidth > 0 && window.getComputedStyle(m).display !== 'none')
                        return true;
                }
                return false;
            }""")
            if not modal_open:
                logger.info("[KDP] Categories modal didn't open — set manually")
                self._dismiss_kdp_modals(page)
                return

            # --- Step 1: walk the cascading dropdowns ---
            for level, segment in enumerate(dropdown_path):
                selected = page.evaluate("""([segment, level]) => {
                    const modal = document.querySelector('.a-popover-modal[role="dialog"]');
                    if (!modal) return {found: false, error: 'no modal'};
                    const selects = Array.from(modal.querySelectorAll('select'))
                        .filter(s => s.getBoundingClientRect().width > 0);
                    const sel = selects[level];
                    if (!sel) return {found: false, error: 'no select at level ' + level,
                        visibleCount: selects.length};
                    for (const opt of sel.options) {
                        if (opt.text.trim() === segment) {
                            const setter = Object.getOwnPropertyDescriptor(
                                HTMLSelectElement.prototype, 'value').set;
                            setter.call(sel, opt.value);
                            sel.dispatchEvent(new Event('input', {bubbles: true}));
                            sel.dispatchEvent(new Event('change', {bubbles: true}));
                            return {found: true, text: opt.text.trim()};
                        }
                    }
                    return {found: false, error: 'option not found',
                        available: Array.from(sel.options).map(o => o.text.trim())};
                }""", [segment, level])

                if not selected.get("found"):
                    logger.info(
                        f"[KDP] Category dropdown level {level} '{segment}' "
                        f"not found ({selected.get('error', '')}) — skipping categories"
                    )
                    self._dismiss_kdp_modals(page)
                    return
                logger.info(f"[KDP] Category L{level}: {selected['text']}")
                time.sleep(1)

            # --- Step 2: click the leaf checkbox ---
            checked = page.evaluate("""(label) => {
                const modal = document.querySelector('.a-popover-modal[role="dialog"]');
                if (!modal) return {ok: false, error: 'no modal'};
                // Find all checkbox labels in the modal
                for (const lbl of modal.querySelectorAll('.a-checkbox label, label')) {
                    const span = lbl.querySelector('.a-checkbox-label, .a-label');
                    const text = (span || lbl).textContent.trim();
                    if (text === label) {
                        // Click the label (this toggles the checkbox)
                        lbl.click();
                        const cb = lbl.querySelector('input[type="checkbox"]');
                        return {ok: true, text: text, checked: cb ? cb.checked : 'unknown'};
                    }
                }
                // Gather available checkboxes for debugging
                const available = [];
                for (const lbl of modal.querySelectorAll('.a-checkbox label')) {
                    const span = lbl.querySelector('.a-checkbox-label, .a-label');
                    available.push((span || lbl).textContent.trim());
                }
                return {ok: false, error: 'checkbox not found', available: available};
            }""", checkbox_label)

            if not checked.get("ok"):
                logger.info(
                    f"[KDP] Checkbox '{checkbox_label}' not found "
                    f"(available: {checked.get('available', [])}) — set manually"
                )
                self._dismiss_kdp_modals(page)
                return
            logger.info(f"[KDP] Checked: {checked['text']} (checked={checked.get('checked')})")
            time.sleep(0.5)

            # Verify a placement was added (counter should show "1 out of 3")
            counter = page.evaluate("""() => {
                const modal = document.querySelector('.a-popover-modal[role="dialog"]');
                if (!modal) return '';
                for (const el of modal.querySelectorAll('.a-text-bold, span')) {
                    const t = el.textContent.trim();
                    if (t.includes('out of 3')) return t;
                }
                return '';
            }""")
            logger.info(f"[KDP] Category placements: {counter}")

            # --- Step 3: click 'Save categories' ---
            page.evaluate("""() => {
                const modal = document.querySelector('.a-popover-modal[role="dialog"]');
                if (!modal) return;
                for (const btn of modal.querySelectorAll('.a-button-primary button, .a-button-primary .a-button-text')) {
                    if (btn.textContent.trim().toLowerCase().includes('save')) {
                        btn.click();
                        return;
                    }
                }
            }""")
            time.sleep(1)
            self._dismiss_kdp_modals(page)
            logger.info(f"[KDP] Categories saved: {' > '.join(dropdown_path)} > [{checkbox_label}]")

        except Exception as _ce:
            logger.warning(f"[KDP] Category setup failed: {_ce} — set manually")
            self._dismiss_kdp_modals(page)

    @staticmethod
    def _dismiss_kdp_modals(page) -> None:
        """Close any open KDP popovers/modals that might block form interaction."""
        try:
            page.evaluate("""() => {
                // Remove the lightbox overlay that intercepts all pointer events
                const lgtbox = document.getElementById('a-popover-lgtbox');
                if (lgtbox) {
                    lgtbox.style.display = 'none';
                    lgtbox.style.pointerEvents = 'none';
                }
                // Remove modal scrollers that intercept pointer events
                document.querySelectorAll('.a-modal-scroller').forEach(el => {
                    el.style.display = 'none';
                    el.style.pointerEvents = 'none';
                });
                // Hide any open popovers
                document.querySelectorAll('.a-popover-modal').forEach(el => {
                    el.style.display = 'none';
                });
                // Remove any backdrop overlays
                document.querySelectorAll('.a-popover-bg').forEach(el => {
                    el.style.display = 'none';
                });
            }""")
        except Exception:
            pass

    def _fill_gumroad(self, page, context, meta: Dict, author: str) -> None:
        """Create a Gumroad digital product and fill all fields.

        Phase 1: /products/new → name, "Digital product" radio, price, "Next".
        Phase 2: /products/<id>/edit → description (TipTap), cover (file
                 chooser), thumbnail (file input), call-to-action select,
                 summary, additional details.
        Phase 3: /products/<id>/edit/content → upload interior PDF + cover PDF.
        """
        label = "Gumroad"
        mod = "Meta" if os.uname().sysname == "Darwin" else "Control"

        product_name = meta["title"]
        if meta["series_name"]:
            product_name = f"{meta['title']} — {meta['series_name']}"

        book_dir = Path(meta["cover_pdf"]).parent
        interior_pdf = Path(meta["interior_pdf"])

        # Resolve cover image: prefer .jpg, fall back to .png, generate .jpg if needed
        cover_img = None
        for candidate in [
            book_dir / "cover.jpg",
            book_dir / "cover.png",
            *sorted(book_dir.glob("*_cover.png")),
        ]:
            if candidate.exists():
                cover_img = candidate
                break

        # Generate JPG from PNG if only PNG exists (Gumroad prefers JPG)
        if cover_img and cover_img.suffix == ".png":
            try:
                from PIL import Image as _PILImage
                _pil = _PILImage.open(str(cover_img)).convert("RGB")
                jpg_path = book_dir / "cover.jpg"
                _pil.save(str(jpg_path), "JPEG", quality=95, dpi=(300, 300))
                cover_img = jpg_path
                logger.info(f"[Gumroad] Generated cover.jpg from {cover_img.name}")
            except Exception as _conv:
                logger.warning(f"[Gumroad] JPG conversion failed, using PNG: {_conv}")

        # ── Phase 1: Create the product ───────────────────────────────
        logger.info("[Gumroad] Navigating to new product page…")
        page.goto(
            "https://gumroad.com/products/new",
            timeout=30000,
            wait_until="domcontentloaded",
        )
        time.sleep(3)

        if _is_login_page(page.url, "gumroad"):
            self._save_login("gumroad", False)
            logger.warning("[Gumroad] Session expired — prompting user")
            try:
                page.evaluate("""
                    (function(){
                        var b=document.createElement('div');
                        b.style.cssText='position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#c0392b;color:#fff;padding:12px 18px;text-align:center;font-family:sans-serif;font-size:13px;font-weight:bold;';
                        b.textContent='⚠️ Gumroad session expired — please log in, then close this window to continue.';
                        document.body.prepend(b);
                    })();
                """)
            except Exception:
                pass
            self._wait_for_user_close(context, label)
            return

        # Step 1: Select "Digital product" type FIRST — Gumroad's /products/new
        # shows a type-selection screen before the name/price form becomes active.
        # Selecting a type first ensures the form is in a valid state for submission.
        try:
            digital_btn = page.locator("button[role='radio']:has-text('Digital product')").first
            if digital_btn.count():
                digital_btn.click()
                time.sleep(2)  # Let the form update after type selection
                logger.info("[Gumroad] Selected 'Digital product' type")
        except Exception:
            pass

        # Step 2: Fill product name (now visible after type selection)
        try:
            name_inp = page.locator("input[placeholder='Name of product']").first
            name_inp.wait_for(state="visible", timeout=10000)
            name_inp.fill(product_name)
            logger.info("[Gumroad] Product name filled")
        except Exception as _ne:
            logger.warning(f"[Gumroad] Name fill failed: {_ne}")

        # Step 3: Fill price
        try:
            price_inp = page.locator("input[placeholder='Price your product']").first
            if price_inp.count():
                price_inp.fill(meta["digital_price"])
                logger.info(f"[Gumroad] Price filled: ${meta['digital_price']}")
        except Exception:
            pass

        # Step 4: Submit the form using form.requestSubmit() — Playwright's
        # synthetic button.click() does NOT trigger the form's submit event in
        # Gumroad's React/Inertia app. requestSubmit() fires the native submit
        # event which Inertia intercepts and POSTs to /links correctly.
        try:
            page.evaluate("document.querySelector('form').requestSubmit()")
            logger.info("[Gumroad] Form submitted via requestSubmit() — waiting for edit page…")
        except Exception as _ce:
            logger.warning(f"[Gumroad] requestSubmit failed: {_ce}")

        # Wait for Inertia's client-side navigation to the edit page
        try:
            page.wait_for_url("**/products/**/edit", timeout=20000)
        except Exception:
            pass
        time.sleep(3)

        # Capture the edit URL — abort Phase 2 if navigation failed
        edit_url = page.url
        if "/products/new" in edit_url or "/products/new" == edit_url.rstrip("/"):
            logger.error("[Gumroad] Navigation to edit page failed — still at /products/new")
            page.evaluate("""
                (function(){
                    var b=document.createElement('div');
                    b.style.cssText='position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#c0392b;color:#fff;padding:14px 18px;text-align:center;font-family:sans-serif;font-size:14px;font-weight:bold;';
                    b.textContent='⚠️ Automation could not create the Gumroad product automatically. Please create it manually, then the next run will fill the edit page.';
                    document.body.prepend(b);
                })();
            """)
            self._wait_for_user_close(context, label)
            return
        logger.info(f"[Gumroad] On edit page: {edit_url}")

        # ── Phase 2: Fill the edit page ───────────────────────────────

        # Description — TipTap/ProseMirror editor.
        # Use system clipboard paste — the only 100% reliable method for
        # ProseMirror because it fires a real 'paste' event that TipTap handles.
        try:
            desc_editor = page.locator(
                "div[aria-label='Description'][contenteditable='true'], "
                "div.tiptap.ProseMirror[contenteditable='true']"
            ).first
            desc_editor.wait_for(state="visible", timeout=8000)
            self._paste_into_rich_editor(page, desc_editor, meta["description"].strip())
            logger.info("[Gumroad] Description filled")
        except Exception as _de:
            logger.warning(f"[Gumroad] Description fill failed: {_de}")

        # Cover image — try hidden file input first, then file chooser dialog
        if cover_img and cover_img.exists():
            try:
                cover_uploaded = False
                cover_section = page.locator("section:has(h2:text('Cover'))")

                # Strategy 1: Look for any file input in Cover section (any accept attr)
                cover_file = cover_section.locator("input[type='file']").first
                if cover_file.count():
                    cover_file.set_input_files(str(cover_img))
                    time.sleep(5)
                    cover_uploaded = True
                    logger.info(f"[Gumroad] Cover image uploaded via file input: {cover_img.name}")

                # Strategy 2: Click the upload button and use file chooser
                if not cover_uploaded:
                    cover_btn = cover_section.locator("button").first
                    if cover_btn.count():
                        try:
                            with page.expect_file_chooser(timeout=5000) as fc_info:
                                cover_btn.click()
                            fc_info.value.set_files(str(cover_img))
                            time.sleep(5)
                            cover_uploaded = True
                            logger.info(f"[Gumroad] Cover image uploaded via file chooser: {cover_img.name}")
                        except Exception:
                            # File chooser didn't appear — click may have revealed a hidden input
                            time.sleep(2)
                            cover_file = cover_section.locator("input[type='file']").first
                            if cover_file.count():
                                cover_file.set_input_files(str(cover_img))
                                time.sleep(5)
                                cover_uploaded = True
                                logger.info(f"[Gumroad] Cover uploaded via revealed input: {cover_img.name}")

                # Strategy 3: Try any file input on the page that accepts images
                if not cover_uploaded:
                    all_img_inputs = page.locator(
                        "input[type='file'][accept*='image'], input[type='file'][accept*='jpeg'], input[type='file'][accept*='png']"
                    )
                    if all_img_inputs.count():
                        all_img_inputs.first.set_input_files(str(cover_img))
                        time.sleep(5)
                        cover_uploaded = True
                        logger.info(f"[Gumroad] Cover uploaded via generic image input: {cover_img.name}")

                if not cover_uploaded:
                    logger.warning("[Gumroad] Could not find any file input for cover upload")
            except Exception as _ce:
                logger.warning(f"[Gumroad] Cover upload failed: {_ce}")

        # Thumbnail — use square thumbnail.jpg if available, else fall back to cover
        thumb_file = book_dir / "thumbnail.jpg"
        if not thumb_file.exists():
            # Generate thumbnail on the fly
            try:
                from src.covers.generator import generate_gumroad_thumbnail
                _tpath = generate_gumroad_thumbnail(str(book_dir))
                if _tpath:
                    thumb_file = Path(_tpath)
            except Exception:
                pass
        if not thumb_file.exists() and cover_img and cover_img.exists():
            thumb_file = cover_img  # fall back to full cover
        if thumb_file.exists():
            try:
                thumb_section = page.locator("section:has(h2:text('Thumbnail'))")
                if thumb_section.count():
                    thumb_inp = thumb_section.locator("input[type='file']").first
                    if thumb_inp.count():
                        thumb_inp.set_input_files(str(thumb_file))
                        time.sleep(3)
                        logger.info(f"[Gumroad] Thumbnail uploaded: {thumb_file.name}")
                    else:
                        # Try file chooser via button click
                        thumb_btn = thumb_section.locator("button").first
                        if thumb_btn.count():
                            try:
                                with page.expect_file_chooser(timeout=5000) as fc_info:
                                    thumb_btn.click()
                                fc_info.value.set_files(str(thumb_file))
                                time.sleep(3)
                                logger.info(f"[Gumroad] Thumbnail uploaded via file chooser: {thumb_file.name}")
                            except Exception:
                                logger.warning("[Gumroad] Thumbnail file chooser not triggered")
            except Exception as _te:
                logger.warning(f"[Gumroad] Thumbnail upload failed: {_te}")

        # Call to action — select dropdown, change to "Buy this"
        try:
            cta_select = page.locator("fieldset:has(label:text('Call to action')) select").first
            if cta_select.count():
                cta_select.select_option("buy_this_prompt")
                logger.info("[Gumroad] Call to action set to 'Buy this'")
        except Exception as _cta:
            logger.warning(f"[Gumroad] Call to action failed: {_cta}")

        # Summary — input with placeholder "You'll get..."
        try:
            summary_inp = page.locator("input[placeholder=\"You'll get...\"]").first
            if summary_inp.count():
                # Build a concise summary from subtitle or description
                summary_text = meta["subtitle"] or meta["title"]
                if meta["keywords"]:
                    kw_preview = ", ".join(meta["keywords"][:3])
                    summary_text = f"{summary_text} — includes {kw_preview}"
                summary_inp.fill(summary_text[:250])
                logger.info("[Gumroad] Summary filled")
        except Exception as _se:
            logger.warning(f"[Gumroad] Summary fill failed: {_se}")

        # Additional details — click "Add detail" and fill feature rows
        try:
            add_btn = page.locator(
                "fieldset:has(legend:text('Additional details')) button:has-text('Add detail')"
            ).first
            if add_btn.count():
                # Build detail pairs from book metadata
                details = []
                if meta["subtitle"]:
                    details.append(("Format", "Printable PDF eBook"))
                details.append(("Author", author))
                if meta["keywords"]:
                    details.append(("Topics", ", ".join(meta["keywords"][:5])))
                details.append(("AI Disclosure", meta.get("disclosure", "AI-assisted content")))

                for detail_name, detail_val in details[:4]:
                    try:
                        add_btn.click()
                        time.sleep(1)
                        # After clicking, new inputs appear — fill the last pair
                        name_inputs = page.locator(
                            "fieldset:has(legend:text('Additional details')) input"
                        )
                        count = name_inputs.count()
                        if count >= 2:
                            # Last two inputs are the new name/value pair
                            name_inputs.nth(count - 2).fill(detail_name)
                            name_inputs.nth(count - 1).fill(detail_val[:250])
                    except Exception:
                        break
                logger.info(f"[Gumroad] Added {len(details)} additional details")
        except Exception as _ad:
            logger.warning(f"[Gumroad] Additional details failed: {_ad}")

        # Explicitly save Phase 2 changes before navigating away.
        # Gumroad auto-saves but we also click the Save button to guarantee
        # the description and other fields are persisted before goto(content).
        try:
            save_btn = page.locator(
                "button:has-text('Save'), button[type='submit']:has-text('Save')"
            ).first
            if save_btn.count() and save_btn.is_visible():
                save_btn.click()
                logger.info("[Gumroad] Clicked Save button")
                time.sleep(3)
        except Exception:
            pass
        logger.info("[Gumroad] Waiting for auto-save before Content tab…")
        time.sleep(5)

        # ── Phase 3: Content tab — upload product files ───────────────
        content_url = edit_url.rstrip("/") + "/content"
        logger.info(f"[Gumroad] Navigating to Content tab: {content_url}")
        page.goto(content_url, timeout=30000, wait_until="domcontentloaded")
        time.sleep(5)

        files_to_upload = []
        if interior_pdf.exists():
            files_to_upload.append(str(interior_pdf))
        if cover_img and cover_img.exists():
            files_to_upload.append(str(cover_img))
        cover_pdf = Path(meta["cover_pdf"])
        if cover_pdf.exists():
            files_to_upload.append(str(cover_pdf))

        if files_to_upload:
            logger.info(f"[Gumroad] Attempting to upload {len(files_to_upload)} files to Content tab")
            for f in files_to_upload:
                logger.info(f"  → {Path(f).name}")

            # Upload files one at a time — Gumroad's file input may not
            # support 'multiple', and uploading sequentially lets each
            # file finish before starting the next.
            for file_idx, file_path in enumerate(files_to_upload):
                fname = Path(file_path).name
                file_uploaded = False
                logger.info(f"[Gumroad] Uploading file {file_idx + 1}/{len(files_to_upload)}: {fname}")

                # Strategy 1: Find any file input on the page
                try:
                    file_inp = page.locator("input[type='file']").first
                    if file_inp.count():
                        file_inp.set_input_files(file_path)
                        file_uploaded = True
                        logger.info(f"[Gumroad] Set file via input: {fname}")
                except Exception as _e1:
                    logger.warning(f"[Gumroad] File input set failed for {fname}: {_e1}")

                # Strategy 2: Click upload button to trigger file chooser
                if not file_uploaded:
                    try:
                        upload_btn = page.locator(
                            "button:has-text('Upload'), "
                            "button:has-text('Add content'), "
                            "button:has-text('Upload files'), "
                            "button:has-text('Upload your files'), "
                            "a:has-text('Upload')"
                        ).first
                        if upload_btn.count():
                            try:
                                with page.expect_file_chooser(timeout=8000) as fc_info:
                                    upload_btn.click()
                                fc_info.value.set_files(file_path)
                                file_uploaded = True
                                logger.info(f"[Gumroad] Set file via chooser: {fname}")
                            except Exception:
                                # Button click may have revealed a file input
                                time.sleep(2)
                                file_inp = page.locator("input[type='file']").first
                                if file_inp.count():
                                    file_inp.set_input_files(file_path)
                                    file_uploaded = True
                                    logger.info(f"[Gumroad] Set file via revealed input: {fname}")
                    except Exception as _e2:
                        logger.warning(f"[Gumroad] File chooser failed for {fname}: {_e2}")

                # Strategy 3: Dropzone file input
                if not file_uploaded:
                    try:
                        dropzone = page.locator(
                            "[class*='dropzone'], [class*='drop-zone'], "
                            "[class*='upload-area'], [class*='file-upload']"
                        ).first
                        if dropzone.count():
                            dz_input = dropzone.locator("input[type='file']").first
                            if dz_input.count():
                                dz_input.set_input_files(file_path)
                                file_uploaded = True
                                logger.info(f"[Gumroad] Set file via dropzone: {fname}")
                    except Exception as _e3:
                        logger.warning(f"[Gumroad] Dropzone failed for {fname}: {_e3}")

                if not file_uploaded:
                    logger.warning(f"[Gumroad] Could not upload {fname} — no method worked")
                    continue

                # Wait for this file's upload to finish before proceeding.
                # Poll for progress indicators to disappear or file to appear
                # in the content list, with a generous timeout for large PDFs.
                logger.info(f"[Gumroad] Waiting for upload of {fname} to complete…")
                max_wait = 120  # seconds — large PDFs can take a while
                poll_interval = 3
                waited = 0
                while waited < max_wait:
                    time.sleep(poll_interval)
                    waited += poll_interval
                    # Check for active upload indicators (progress bars, spinners)
                    still_uploading = page.evaluate("""() => {
                        // Check for progress bars/spinners
                        const progress = document.querySelector(
                            'progress, [role="progressbar"], '
                            + '[class*="progress"], [class*="uploading"], '
                            + '[class*="spinner"], [class*="loading"]'
                        );
                        if (progress) {
                            const style = window.getComputedStyle(progress);
                            if (style.display !== 'none' && style.visibility !== 'hidden'
                                && progress.offsetWidth > 0) {
                                return true;
                            }
                        }
                        // Check for any animated upload text
                        const uploading = document.querySelector(
                            ':is(span, div, p)[class*="upload"]:not(:empty)'
                        );
                        if (uploading && /uploading|in progress/i.test(uploading.textContent)) {
                            return true;
                        }
                        return false;
                    }""")
                    if not still_uploading:
                        # Give a small extra buffer after indicator disappears
                        time.sleep(2)
                        logger.info(f"[Gumroad] Upload of {fname} appears complete (waited {waited}s)")
                        break
                    if waited % 15 == 0:
                        logger.info(f"[Gumroad] Still uploading {fname}… ({waited}s)")
                else:
                    # Timed out but don't abort — file may have uploaded
                    logger.warning(f"[Gumroad] Upload wait timed out for {fname} after {max_wait}s")

                # Brief pause between files so the UI can settle
                time.sleep(3)

            logger.info("[Gumroad] All content file uploads attempted")

        # Explicitly save Content tab — Gumroad does NOT auto-save uploads.
        # Clicking Save/Publish persists the uploaded files before we leave.
        logger.info("[Gumroad] Saving Content tab…")
        content_saved = False
        try:
            # Try multiple save button selectors (Gumroad's UI varies)
            save_selectors = [
                "button:has-text('Save')",
                "button[type='submit']:has-text('Save')",
                "button:has-text('Publish')",
                "button:has-text('Update')",
                "button:has-text('Save changes')",
                "button[type='submit']",
            ]
            for sel in save_selectors:
                save_btn = page.locator(sel).first
                if save_btn.count() and save_btn.is_visible():
                    save_btn.click()
                    content_saved = True
                    logger.info(f"[Gumroad] Clicked save on Content tab: {sel}")
                    time.sleep(5)
                    break
            if not content_saved:
                # Try form submit as last resort
                page.evaluate("""() => {
                    const form = document.querySelector('form');
                    if (form) { form.requestSubmit(); return true; }
                    return false;
                }""")
                logger.info("[Gumroad] Attempted form.requestSubmit() on Content tab")
                time.sleep(5)
        except Exception as _save_err:
            logger.warning(f"[Gumroad] Content tab save failed: {_save_err}")

        # Wait for save to complete (watch for any network activity / spinners)
        time.sleep(5)

        # Stay on the Content tab for user review — do NOT navigate away.
        # Navigating back to the edit page before the save round-trips
        # can cause Gumroad to discard the uploaded files.
        logger.info("[Gumroad] Keeping browser on Content tab for review")

        # Highlight save/publish on the CURRENT page (Content tab)
        self._highlight_submit(
            page,
            'button[type="submit"], button:has-text("Save"), '
            'button:has-text("Publish"), button:has-text("Update product")',
            "Gumroad",
        )

        self._inject_status_banner(page, label, "1", "1")
        self._wait_for_user_close(context, label)

    def _fill_payhip(self, page, context, meta: Dict, author: str) -> None:
        """Create a Payhip digital download product and fill all fields.

        Navigates directly to /product/add/digital which has the full
        creation form (title, price, description, file upload, submit).
        """
        label = "Payhip"
        mod = "Meta" if os.uname().sysname == "Darwin" else "Control"

        payhip_title = meta["title"]
        if meta["series_name"]:
            payhip_title = f"{meta['title']} — {meta['series_name']}"

        # Navigate directly to the digital product creation form
        logger.info("[Payhip] Navigating to digital product form…")
        page.goto(
            "https://payhip.com/product/add/digital",
            timeout=30000,
            wait_until="domcontentloaded",
        )
        time.sleep(3)

        if _is_login_page(page.url, "payhip"):
            self._save_login("payhip", False)
            logger.warning("[Payhip] Session expired — prompting user")
            try:
                page.evaluate("""
                    (function(){
                        var b=document.createElement('div');
                        b.style.cssText='position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#c0392b;color:#fff;padding:12px 18px;text-align:center;font-family:sans-serif;font-size:13px;font-weight:bold;';
                        b.textContent='⚠️ Payhip session expired — please log in, then close this window to continue.';
                        document.body.prepend(b);
                    })();
                """)
            except Exception:
                pass
            self._wait_for_user_close(context, label)
            return
        logger.info("[Payhip] Authenticated — filling product form…")

        # Title — exact ID from DOM probe
        try:
            page.locator("#p_name").wait_for(state="visible", timeout=10000)
            page.fill("#p_name", payhip_title)
            logger.info("[Payhip] Title filled")
        except Exception as _te:
            logger.warning(f"[Payhip] Title fill failed: {_te}")

        # Price — exact ID from DOM probe (digital price)
        try:
            page.fill("#p_price", meta["digital_price"])
            logger.info(f"[Payhip] Price filled: ${meta['digital_price']}")
        except Exception as _pe:
            logger.warning(f"[Payhip] Price fill failed: {_pe}")

        # Description — Payhip uses Quill editor (div.ql-editor, contenteditable)
        # Use system clipboard paste for reliable Quill input.
        try:
            desc_editor = page.locator("div.ql-editor").first
            desc_editor.wait_for(state="visible", timeout=6000)
            full_desc = meta["description"]
            if meta.get("disclosure"):
                full_desc += "\n\n" + meta["disclosure"]
            self._paste_into_rich_editor(page, desc_editor, full_desc)
            logger.info("[Payhip] Description filled (with AI disclosure)")
        except Exception as _de:
            logger.warning(f"[Payhip] Description fill failed: {_de}")

        # Upload interior PDF as the product file (first file input on page)
        interior_pdf = Path(meta["interior_pdf"])
        if interior_pdf.exists():
            try:
                file_inputs = page.locator("input[type='file']")
                if file_inputs.count():
                    file_inputs.first.set_input_files(str(interior_pdf))
                    logger.info(f"[Payhip] Interior PDF uploaded: {interior_pdf.name}")
                    time.sleep(5)
            except Exception as _ue:
                logger.warning(f"[Payhip] Upload failed: {_ue}")

        # Upload cover image (second file input, if available)
        # Prefer cover.jpg; fall back to cover.png or *_cover.png
        book_dir = Path(meta["cover_pdf"]).parent
        cover_img = None
        for candidate in [
            book_dir / "cover.jpg",
            book_dir / "cover.png",
            *sorted(book_dir.glob("*_cover.png")),
        ]:
            if candidate.exists():
                cover_img = candidate
                break

        # Generate JPG on the fly from PNG if only PNG exists
        if cover_img and cover_img.suffix == ".png":
            try:
                from PIL import Image as _PILImage
                _pil = _PILImage.open(str(cover_img)).convert("RGB")
                jpg_path = book_dir / "cover.jpg"
                _pil.save(str(jpg_path), "JPEG", quality=95, dpi=(300, 300))
                cover_img = jpg_path
                logger.info(f"[Payhip] Generated cover.jpg from {cover_img.name}")
            except Exception as _conv:
                logger.warning(f"[Payhip] JPG conversion failed, using PNG: {_conv}")

        if cover_img and cover_img.exists():
            try:
                file_inputs = page.locator("input[type='file']")
                if file_inputs.count() > 1:
                    file_inputs.nth(1).set_input_files(str(cover_img))
                    logger.info(f"[Payhip] Cover image uploaded: {cover_img.name}")
                    time.sleep(3)
                else:
                    logger.warning("[Payhip] No second file input found for cover image")
            except Exception as _te:
                logger.warning(f"[Payhip] Cover upload failed: {_te}")
        else:
            logger.warning(f"[Payhip] No cover image found in {book_dir}")

        # Highlight the submit button (exact ID from DOM probe)
        self._highlight_submit(
            page,
            '#addsubmit, input[type="submit"], '
            'button[type="submit"], button:has-text("Add Product")',
            "Payhip",
        )

        self._inject_status_banner(page, label, "1", "1")
        self._wait_for_user_close(context, label)

    def _fill_etsy(self, page, context, meta: Dict, author: str) -> None:
        """Create an Etsy digital download listing.

        Keywords become Etsy tags (max 13 tags, each up to 20 chars).
        Series appended to title (no series field on Etsy).
        """
        label = "Etsy"

        etsy_title = meta["title"]
        if meta["series_name"]:
            etsy_title = f"{meta['title']} — {meta['series_name']}"
        etsy_title = etsy_title[:140]  # Etsy title limit

        logger.info("[Etsy] Navigating to new listing editor…")
        page.goto(
            "https://www.etsy.com/your/shops/me/listing-editor/new",
            timeout=60000,
        )
        page.wait_for_load_state("domcontentloaded", timeout=30000)
        time.sleep(2)

        if _is_login_page(page.url, "etsy"):
            self._save_login("etsy", False)
            logger.warning("[Etsy] Session expired — prompting user")
            try:
                page.evaluate("""
                    (function(){
                        var b=document.createElement('div');
                        b.style.cssText='position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#c0392b;color:#fff;padding:12px 18px;text-align:center;font-family:sans-serif;font-size:13px;font-weight:bold;';
                        b.textContent='⚠️ Etsy session expired — please log in, then close this window to continue.';
                        document.body.prepend(b);
                    })();
                """)
            except Exception:
                pass
            self._wait_for_user_close(context, label)
            return
        logger.info("[Etsy] Authenticated — filling listing…")

        # Title
        title_inp = page.locator(
            "input[id*='title'], input[name='title'], textarea[id*='title']"
        ).first
        if title_inp.count():
            title_inp.fill(etsy_title)

        # Description
        desc_inp = page.locator(
            "textarea[id*='description'], div[contenteditable][id*='description'], "
            "textarea[name='description']"
        ).first
        if desc_inp.count():
            try:
                desc_inp.fill(meta["description"])
            except Exception:
                desc_inp.click()
                page.keyboard.press("Meta+a" if os.uname().sysname == "Darwin" else "Control+a")
                page.keyboard.type(meta["description"])

        # Price (digital download)
        price_inp = page.locator("input[id*='price'], input[name='price']").first
        if price_inp.count():
            price_inp.fill(meta["digital_price"])

        # Tags (keywords → tags, max 13 × 20 chars)
        etsy_tags = [kw[:20] for kw in meta["keywords"][:13]]
        tag_inp = page.locator("input[id*='tags'], input[placeholder*='tag' i]").first
        if tag_inp.count():
            for tag in etsy_tags:
                tag_inp.fill(tag)
                page.keyboard.press("Return")
                time.sleep(0.5)

        # Upload interior as digital file
        interior_pdf = Path(meta["interior_pdf"])
        if interior_pdf.exists():
            digital_upload = page.locator(
                "input[type='file'][accept*='pdf'], input[type='file'][id*='digital']"
            ).first
            if not digital_upload.count():
                digital_upload = page.locator("input[type='file']").first
            if digital_upload.count():
                digital_upload.set_input_files(str(interior_pdf))
                logger.info(f"[Etsy] Digital file uploaded: {interior_pdf.name}")
                time.sleep(5)

        # Highlight Publish
        self._highlight_submit(
            page,
            'button[data-publish-action], button:has-text("Publish"), '
            'button[type="submit"]:has-text("Publish")',
            "Etsy",
        )

        self._inject_status_banner(page, label, "1", "1")
        self._wait_for_user_close(context, label)

    # ------------------------------------------------------------------
    # Fill helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_fill(page, selector: str, value: str, timeout: int = 5000) -> None:
        """Fill a form field. Skips immediately if element is not in the DOM."""
        if not value:
            return
        try:
            loc = page.locator(selector)
            if not loc.count():  # element absent — skip without waiting
                return
            loc.first.wait_for(state="visible", timeout=timeout)
            loc.first.fill(value)
        except Exception:
            pass

    @staticmethod
    def _paste_into_rich_editor(page, locator, text: str) -> None:
        """Fill a rich-text editor (TipTap, ProseMirror, Quill, CKEditor, etc.).

        Uses evaluate() to set the editor content directly via innerHTML and
        dispatches input/change events so the platform's React/Vue state picks
        up the change.  Falls back to clipboard paste (Cmd/Ctrl+V) if the
        direct approach fails.

        After filling, we Tab out to trigger blur → Gumroad / Payhip fire
        their onBlur handlers which flush the save immediately.  Then we
        wait 4 seconds for the AJAX request to complete before any navigation.
        """
        try:
            locator.scroll_into_view_if_needed(timeout=3000)
            mod = "Meta" if os.uname().sysname == "Darwin" else "Control"

            # Convert plain text to simple HTML paragraphs for rich editors
            import html as _html_mod
            paragraphs = text[:3000].split("\n")
            html_content = "".join(
                f"<p>{_html_mod.escape(p)}</p>" if p.strip() else "<p><br></p>"
                for p in paragraphs
            )

            # Direct innerHTML injection (instant, works with Quill/TipTap).
            # Sets innerHTML and syncs Quill's internal Delta so the editor
            # state matches the DOM — no residual whitespace from prior clicks.
            pasted = page.evaluate("""(html) => {
                const el = document.querySelector('div.ql-editor, [contenteditable="true"]');
                if (!el) return false;
                el.innerHTML = html;
                el.dispatchEvent(new Event('input', {bubbles: true}));
                el.dispatchEvent(new Event('change', {bubbles: true}));
                // Quill-specific: sync internal Delta from the new DOM
                try {
                    const quill = el.__quill
                        || el.closest('.quill')?.__quill
                        || window.Quill?.find(el);
                    if (quill) {
                        const delta = quill.clipboard.convert(html);
                        quill.setContents(delta, 'api');
                    }
                } catch(e) {}
                return true;
            }""", html_content)

            if not pasted:
                # Fallback: click, clear, clipboard paste
                locator.click()
                time.sleep(0.3)
                page.keyboard.press(f"{mod}+a")
                time.sleep(0.1)
                page.keyboard.press("Backspace")
                time.sleep(0.2)
                page.evaluate("(t) => navigator.clipboard.writeText(t)", text[:3000])
                time.sleep(0.2)
                page.keyboard.press(f"{mod}+v")

            time.sleep(0.5)
            # Tab out to trigger blur/onBlur → forces immediate auto-save flush
            page.keyboard.press("Tab")
            time.sleep(4)  # Wait for the platform's AJAX auto-save to complete
        except Exception:
            pass

    @staticmethod
    def _safe_select(page, selector: str, value: str, timeout: int = 5000) -> None:
        """Select an option. Skips immediately if element is not in the DOM."""
        try:
            loc = page.locator(selector)
            if not loc.count():
                return
            loc.first.wait_for(state="visible", timeout=timeout)
            loc.first.select_option(value=value)
        except Exception:
            pass

    @staticmethod
    def _click_save_continue(page) -> None:
        """Click KDP's Save and Continue button and wait for navigation to complete.

        Uses force=True to bypass actionability checks (overlay detection),
        then falls back to a direct JS click if Playwright click still fails.
        This handles the common case where a series popover overlay lingers
        in the DOM and intercepts pointer events.
        """
        btn = page.locator(
            "#save-and-continue-announce, "
            "input[value='Save and Continue'], button:has-text('Save and Continue'), "
            "input[value='Save & Continue'], button:has-text('Save & Continue')"
        )
        if btn.count():
            try:
                btn.first.scroll_into_view_if_needed()
                time.sleep(0.3)
                btn.first.click(force=True, timeout=10000)
            except Exception:
                # Fall back to direct JS click if Playwright click still fails
                page.evaluate("""() => {
                    const sels = [
                        '#save-and-continue-announce',
                        'input[value="Save and Continue"]',
                        'input[value="Save & Continue"]',
                    ];
                    for (const s of sels) {
                        const el = document.querySelector(s);
                        if (el) { el.click(); return; }
                    }
                    // Last resort: find by text content
                    for (const el of document.querySelectorAll('button, input[type="submit"], span.a-button-text')) {
                        const t = (el.textContent || el.value || '').trim();
                        if (t.includes('Save and Continue') || t.includes('Save & Continue')) {
                            el.click(); return;
                        }
                    }
                }""")
            try:
                page.wait_for_load_state("networkidle", timeout=30000)
            except Exception:
                time.sleep(5)

    @staticmethod
    def _read_file_safe(path: Path) -> str:
        """Read a text file, returning empty string if not found."""
        try:
            return path.read_text(encoding="utf-8").strip()
        except Exception:
            return ""
