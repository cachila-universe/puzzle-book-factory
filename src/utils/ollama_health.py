"""Ollama health check and auto-restart utility."""

import logging
import subprocess
import time
from typing import Tuple

import requests

_logger = logging.getLogger(__name__)


def check_ollama(host: str = "http://localhost:11434") -> bool:
    """Ping Ollama ``/api/tags`` endpoint.  Returns True if reachable."""
    try:
        resp = requests.get(f"{host.rstrip('/')}/api/tags", timeout=5)
        return resp.status_code == 200
    except Exception:
        return False


def ensure_ollama(
    host: str = "http://localhost:11434",
    max_retries: int = 3,
    retry_delay: float = 5.0,
) -> Tuple[bool, bool]:
    """Ensure Ollama is running, attempting a restart if it is down.

    Returns:
        ``(available, was_restarted)`` — whether Ollama is now reachable
        and whether a restart was attempted.
    """
    if check_ollama(host):
        return True, False

    _logger.warning("Ollama is not reachable at %s — attempting to start it…", host)
    was_restarted = False

    try:
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        was_restarted = True
        _logger.info("Started 'ollama serve' — waiting for it to become ready…")
    except FileNotFoundError:
        _logger.error("'ollama' command not found on PATH. Cannot auto-restart.")
        return False, False
    except Exception as exc:
        _logger.error("Failed to start Ollama: %s", exc)
        return False, False

    for attempt in range(1, max_retries + 1):
        time.sleep(retry_delay)
        if check_ollama(host):
            _logger.info("Ollama is ready after restart (attempt %d)", attempt)
            return True, True
        _logger.info("Retry %d/%d — Ollama not ready yet", attempt, max_retries)

    _logger.error("Ollama did not become reachable after %d retries", max_retries)
    return False, True
