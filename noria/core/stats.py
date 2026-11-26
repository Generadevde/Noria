"""Metas e registro diário de escrita."""
from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from .text import today_iso

if TYPE_CHECKING:
    from .project import Project


class Stats:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    def add_words(self, delta: int) -> None:
        if not delta:
            return
        self.db.execute("INSERT INTO writing_log (day, words) VALUES (?, ?) "
                        "ON CONFLICT(day) DO UPDATE SET words = words + excluded.words", (today_iso(), delta))

    def today(self) -> int:
        return max(0, int(self.db.scalar("SELECT words FROM writing_log WHERE day = ?", (today_iso(),), 0)))

    def last_days(self, n: int = 14) -> list[tuple[str, int]]:
        start = date.today() - timedelta(days=n - 1)
        rows = {r["day"]: r["words"] for r in self.db.query("SELECT day, words FROM writing_log WHERE day >= ?",
                                                             (start.isoformat(),))}
        return [((start + timedelta(days=i)).isoformat(), max(0, rows.get((start + timedelta(days=i)).isoformat(), 0)))
                for i in range(n)]

    def streak(self) -> int:
        """Dias seguidos (até hoje ou ontem) com palavras escritas."""
        rows = {r["day"]: r["words"] for r in self.db.query("SELECT day, words FROM writing_log WHERE words > 0")}
        d = date.today()
        if rows.get(d.isoformat(), 0) <= 0:
            d -= timedelta(days=1)
        n = 0
        while rows.get(d.isoformat(), 0) > 0:
            n += 1
            d -= timedelta(days=1)
        return n
