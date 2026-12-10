"""
civil_suite/security.py
Session owner isolation, thread-safe sliding-window rate limiting, and upload/report TTL cleanup.
"""
import logging
import os
import threading
import time
import uuid

logger = logging.getLogger(__name__)


def get_owner_key(session_obj) -> str:
    """Return 'user:<id>' for signed-in users or stable 'guest:<uuid>' per browser session."""
    if session_obj.get('user_id'):
        return f"user:{session_obj['user_id']}"
    if not session_obj.get('guest_id'):
        session_obj['guest_id'] = uuid.uuid4().hex[:16]
    return f"guest:{session_obj['guest_id']}"


class SlidingWindowRateLimiter:
    """Lightweight per-IP sliding-window rate limiter (zero external Redis dependency)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._hits = {}

    def allow(self, key: str, max_calls: int, window_sec: int) -> bool:
        now = time.time()
        cutoff = now - window_sec
        with self._lock:
            entries = [t for t in self._hits.get(key, []) if t > cutoff]
            if len(entries) >= max_calls:
                self._hits[key] = entries
                return False
            entries.append(now)
            self._hits[key] = entries
            return True


rate_limiter = SlidingWindowRateLimiter()


def cleanup_old_files(directory: str, max_age_hours: int = 24, keep_latest: int = 40) -> int:
    """Remove stale generated uploads/reports while preserving recent files and .gitkeep."""
    if not directory or not os.path.isdir(directory):
        return 0
    cutoff = time.time() - max_age_hours * 3600
    files = []
    for name in os.listdir(directory):
        if name.startswith('.'):
            continue
        fp = os.path.join(directory, name)
        if os.path.isfile(fp):
            files.append((os.path.getmtime(fp), fp))
    files.sort(reverse=True)  # newest first
    removed = 0
    for mtime, fp in files[keep_latest:]:
        if mtime < cutoff:
            try:
                os.remove(fp)
                removed += 1
            except OSError as exc:
                logger.warning("Cleanup skip %s: %s", fp, exc)
    return removed
