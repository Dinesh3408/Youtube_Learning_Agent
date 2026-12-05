"""Persistent memory: cached learning packs, quiz scores and roadmap progress.

A small JSON file keeps the project dependency-free; the interface is narrow enough to
swap for SQLite or Redis later.
"""

import json
import os
import tempfile
import threading
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from config.settings import get_settings
from utils.helpers import topic_key
from utils.logger import get_logger

logger = get_logger("memory")


def _empty() -> dict[str, Any]:
    return {"topics": {}, "progress": {}, "quiz_scores": {}}


class MemoryStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()

    # ---- low level -------------------------------------------------------------------
    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return _empty()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Memory file unreadable (%s); starting fresh", exc)
            return _empty()
        for key, default in _empty().items():
            data.setdefault(key, default)
        return data

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
            os.replace(tmp_name, self.path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise

    # ---- learning packs --------------------------------------------------------------
    def save_topic(self, topic: str, payload: dict[str, Any]) -> None:
        with self._lock:
            data = self._read()
            data["topics"][topic_key(topic)] = {
                "topic": topic,
                "saved_at": datetime.now(UTC).isoformat(),
                "payload": payload,
            }
            self._write(data)
        logger.info("Memory: saved topic '%s'", topic)

    def get_topic(self, topic: str, ttl_days: int) -> dict[str, Any] | None:
        """Return a cached payload, or None when absent/expired. ``ttl_days <= 0`` disables."""
        if ttl_days <= 0:
            return None
        with self._lock:
            entry = self._read()["topics"].get(topic_key(topic))
        if not entry:
            return None
        try:
            saved_at = datetime.fromisoformat(entry["saved_at"])
        except (KeyError, ValueError):
            return None
        if datetime.now(UTC) - saved_at > timedelta(days=ttl_days):
            logger.info("Memory: cache for '%s' expired", topic)
            return None
        logger.info("Memory: cache hit for '%s'", topic)
        return entry["payload"]

    def list_topics(self) -> list[dict[str, str]]:
        """Saved topics, newest first."""
        with self._lock:
            entries = list(self._read()["topics"].values())
        entries.sort(key=lambda e: e.get("saved_at", ""), reverse=True)
        return [{"topic": e["topic"], "saved_at": e.get("saved_at", "")} for e in entries]

    def recent_topics(self, limit: int = 5) -> list[str]:
        return [item["topic"] for item in self.list_topics()[:limit]]

    def delete_topic(self, topic: str) -> bool:
        with self._lock:
            data = self._read()
            removed = data["topics"].pop(topic_key(topic), None) is not None
            if removed:
                self._write(data)
        return removed

    # ---- progress tracker ------------------------------------------------------------
    def set_progress(self, topic: str, item_id: str, done: bool) -> None:
        with self._lock:
            data = self._read()
            data["progress"].setdefault(topic_key(topic), {})[item_id] = bool(done)
            self._write(data)

    def get_progress(self, topic: str) -> dict[str, bool]:
        with self._lock:
            return dict(self._read()["progress"].get(topic_key(topic), {}))

    # ---- quiz scores -----------------------------------------------------------------
    def record_quiz_score(self, topic: str, score: int, total: int) -> None:
        with self._lock:
            data = self._read()
            data["quiz_scores"].setdefault(topic_key(topic), []).append(
                {"score": score, "total": total, "at": datetime.now(UTC).isoformat()}
            )
            self._write(data)

    def get_quiz_scores(self, topic: str) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._read()["quiz_scores"].get(topic_key(topic), []))


@lru_cache
def get_memory_store() -> MemoryStore:
    return MemoryStore(get_settings().memory_path)
