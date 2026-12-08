"""Ultra-lightweight playtime & session analytics tracker for LowCore Launcher.

Stores compact session summaries in ~/.lowcorelauncher/playtime_stats.json so
RAM usage stays negligible (a few kilobytes) and never retains full game logs.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional


class StatsTracker:
    """Thread-safe, compact JSON tracker for per-instance & global playtime metrics."""

    MAX_SESSIONS = 365  # Bounded ring buffer so the JSON never bloats RAM or disk

    def __init__(self, config_dir: Optional[str] = None):
        base = config_dir or os.path.join(os.path.expanduser("~"), ".lowcorelauncher")
        os.makedirs(base, exist_ok=True)
        self.path = os.path.join(base, "playtime_stats.json")
        self._lock = threading.Lock()
        self._sessions: List[dict] = self._load()

    def _load(self) -> List[dict]:
        if not os.path.isfile(self.path):
            return []
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict) and isinstance(raw.get("sessions"), list):
                return raw["sessions"][-self.MAX_SESSIONS :]
        except Exception:
            pass
        return []

    def _save(self) -> None:
        tmp = f"{self.path}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"version": 1, "sessions": self._sessions[-self.MAX_SESSIONS :]}, fh)
            os.replace(tmp, self.path)
        except OSError:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass

    def record_session(
        self,
        instance_name: str,
        duration_seconds: int,
        servers_joined: int = 0,
        started_at: Optional[float] = None,
    ) -> None:
        ts = float(started_at if started_at is not None else time.time())
        dur = max(0, int(duration_seconds))
        entry = {
            "inst": str(instance_name or "Default"),
            "ts": int(ts),
            "dur": dur,
            "srv": max(0, int(servers_joined)),
        }
        with self._lock:
            self._sessions.append(entry)
            if len(self._sessions) > self.MAX_SESSIONS:
                self._sessions = self._sessions[-self.MAX_SESSIONS :]
            self._save()

    def summarize(self, instance_name: Optional[str] = None) -> Dict[str, object]:
        with self._lock:
            rows = (
                [r for r in self._sessions if r.get("inst") == instance_name]
                if instance_name
                else list(self._sessions)
            )

        total_sec = sum(int(r.get("dur", 0)) for r in rows)
        count = len(rows)
        avg_sec = (total_sec // count) if count else 0
        servers = sum(int(r.get("srv", 0)) for r in rows)

        active_dates = set()
        by_day = [0] * 7  # Mon=0 .. Sun=6 (minutes)
        by_hour = [0] * 24  # 0..23 (minutes)
        by_iso_day: Dict[str, int] = {}

        for r in rows:
            dt = datetime.fromtimestamp(int(r.get("ts", 0)))
            mins = max(1, int(r.get("dur", 0)) // 60) if r.get("dur", 0) > 0 else 0
            day_key = dt.strftime("%Y-%m-%d")
            active_dates.add(day_key)
            by_day[dt.weekday()] += mins
            by_hour[dt.hour] += mins
            by_iso_day[day_key] = by_iso_day.get(day_key, 0) + mins

        return {
            "total_seconds": total_sec,
            "sessions": count,
            "avg_seconds": avg_sec,
            "active_days": len(active_dates),
            "servers_joined": servers,
            "by_day": by_day,
            "by_hour": by_hour,
            "by_iso_day": by_iso_day,
        }

    def daily_series(self, instance_name: Optional[str] = None, days: int = 14) -> List[tuple]:
        summary = self.summarize(instance_name)
        by_iso = summary["by_iso_day"]
        today = datetime.now().date()
        out = []
        for offset in range(days - 1, -1, -1):
            d = today - timedelta(days=offset)
            key = d.strftime("%Y-%m-%d")
            out.append((d.strftime("%b %d"), int(by_iso.get(key, 0))))
        return out

    @staticmethod
    def format_duration(seconds: int) -> str:
        s = max(0, int(seconds))
        hours = s // 3600
        mins = (s % 3600) // 60
        if hours > 0:
            return f"{hours}h {mins}m"
        return f"{mins}m"
