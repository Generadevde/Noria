"""Histórico de versões de textos (manuscrito e notas)."""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from .text import now_iso, parse_iso

if TYPE_CHECKING:
    from .project import Project

INTERVAL_S = 10 * 60
KEEP = 60
TABLE_FOR = {"node": "nodes", "note": "notes"}


class Revisions:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    def last(self, target_type: str, target_id: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM revisions WHERE target_type = ? AND target_id = ? "
                          "ORDER BY created_at DESC, id DESC LIMIT 1", (target_type, target_id))
        return dict(row) if row else None

    def snapshot(self, target_type: str, target_id: int, title: str, content: str, words: int,
                 reason: str = "auto", force: bool = False) -> int | None:
        last = self.last(target_type, target_id)
        if last and last["content"] == content:
            return None
        if not force:
            if words == 0:
                return None
            if last:
                dt = parse_iso(last["created_at"])
                if dt and (datetime.now() - dt).total_seconds() < INTERVAL_S:
                    return None
        rid = self.db.insert("revisions", {
            "target_type": target_type, "target_id": target_id, "created_at": now_iso(), "title": title or "",
            "content": content or "", "word_count": words, "reason": reason,
        })
        self._prune(target_type, target_id)
        return rid

    def _prune(self, target_type: str, target_id: int) -> None:
        ids = [r[0] for r in self.db.query(
            "SELECT id FROM revisions WHERE target_type = ? AND target_id = ? ORDER BY created_at DESC, id DESC",
            (target_type, target_id))]
        for old in ids[KEEP:]:
            self.db.execute("DELETE FROM revisions WHERE id = ?", (old,))

    def list(self, target_type: str, target_id: int) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.query(
            "SELECT id, created_at, word_count, reason, title FROM revisions WHERE target_type = ? AND target_id = ? "
            "ORDER BY created_at DESC, id DESC", (target_type, target_id))]

    def get(self, rev_id: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM revisions WHERE id = ?", (rev_id,))
        return dict(row) if row else None

    def snapshot_current(self, target_type: str, target_id: int, reason: str = "manual") -> int | None:
        table = TABLE_FOR[target_type]
        row = self.db.one(f"SELECT title, content, plain FROM {table} WHERE id = ?", (target_id,))
        if not row:
            return None
        from .text import count_words
        with self.db.transaction():
            return self.snapshot(target_type, target_id, row["title"], row["content"], count_words(row["plain"]),
                                 reason, force=True)

    def restore(self, rev_id: int) -> tuple[str, int] | None:
        """Volta um texto para uma versão antiga, guardando antes o estado atual."""
        from .text import html_to_plain
        rev = self.get(rev_id)
        if not rev:
            return None
        t, i = rev["target_type"], rev["target_id"]
        self.snapshot_current(t, i, "antes de restaurar")
        plain = html_to_plain(rev["content"])
        if t == "node":
            self.p.manuscript.save_content(i, rev["content"], plain, count_progress=False)
        elif t == "note":
            self.p.notes.save_content(i, rev["content"], plain)
        return t, i

    def snapshot_pending(self) -> int:
        """Ao fechar o projeto: guarda o estado final de tudo que mudou desde a última versão."""
        n = 0
        for target_type, table in TABLE_FOR.items():
            rows = self.db.query(
                f"SELECT t.id, t.title, t.content, t.plain, t.updated_at, "
                f"(SELECT MAX(created_at) FROM revisions r WHERE r.target_type = ? AND r.target_id = t.id) AS last_rev "
                f"FROM {table} t WHERE t.trashed_at IS NULL AND t.content != ''", (target_type,))
            from .text import count_words
            with self.db.transaction():
                for r in rows:
                    if r["last_rev"] is None or r["updated_at"] > r["last_rev"]:
                        if self.snapshot(target_type, r["id"], r["title"], r["content"], count_words(r["plain"]),
                                         "ao fechar", force=True):
                            n += 1
        return n

    def delete_for(self, target_type: str, target_id: int) -> None:
        self.db.execute("DELETE FROM revisions WHERE target_type = ? AND target_id = ?", (target_type, target_id))
