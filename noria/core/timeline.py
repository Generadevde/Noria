"""Cronologia: linhas temporais, eras e acontecimentos (ferramenta de organização, sem simulação)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .relations import EVENT_BOOK_LABEL, EVENT_PEOPLE_LABEL, EVENT_PLACE_LABEL
from .text import fold, now_iso

if TYPE_CHECKING:
    from .project import Project

TIMELINE_COLORS = ["#d9a35b", "#5fb3a6", "#c9806b", "#6f9fd8", "#a98bd6", "#8fb36a", "#d98bb0", "#e0c060"]
EVENT_CATEGORIES = ["Batalha", "Nascimento", "Morte", "Fundação", "Descoberta", "Viagem", "Encontro", "Tratado",
                    "Catástrofe", "Profecia", "Coroação", "Traição", "Romance", "Mistério"]
MONTH_NAMES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
               "outubro", "novembro", "dezembro"]


def format_date(year: int, month: int | None, day: int | None, label: str = "") -> str:
    if label:
        return label
    if month and day:
        return f"{day} de {MONTH_NAMES[month - 1] if 1 <= month <= 12 else month}, ano {year}"
    if month:
        return f"{MONTH_NAMES[month - 1].capitalize() if 1 <= month <= 12 else month} do ano {year}"
    return f"Ano {year}"


def sort_key(ev: dict[str, Any]) -> tuple:
    return (ev["year"], ev.get("month") or 0, ev.get("day") or 0, ev.get("position") or 0, ev["id"])


class Timeline:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    # ---- linhas temporais ---------------------------------------------------
    def timelines(self, include_trashed: bool = False) -> list[dict[str, Any]]:
        sql = ("SELECT t.*, (SELECT COUNT(*) FROM events e WHERE e.timeline_id = t.id AND e.trashed_at IS NULL) "
               "AS count FROM timelines t")
        if not include_trashed:
            sql += " WHERE t.trashed_at IS NULL"
        return [dict(r) for r in self.db.query(sql + " ORDER BY t.position, t.id")]

    def get_timeline(self, tid: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM timelines WHERE id = ?", (tid,))
        return dict(row) if row else None

    def ensure_default(self) -> int:
        row = self.db.one("SELECT id FROM timelines WHERE trashed_at IS NULL ORDER BY position, id LIMIT 1")
        if row:
            return int(row["id"])
        return self.create_timeline("Linha principal")

    def create_timeline(self, name: str, color: str = "", description: str = "", book_id: int | None = None) -> int:
        n = int(self.db.scalar("SELECT COUNT(*) FROM timelines", default=0))
        pos = float(self.db.scalar("SELECT MAX(position) FROM timelines", default=0)) + 1
        tid = self.db.insert("timelines", {"name": name.strip() or "Nova linha temporal",
                                           "color": color or TIMELINE_COLORS[n % len(TIMELINE_COLORS)],
                                           "description": description, "position": pos, "book_id": book_id,
                                           "created_at": now_iso()})
        self.p.notify("timeline")
        return tid

    def update_timeline(self, tid: int, **values: Any) -> None:
        clean = {k: v for k, v in values.items()
                 if k in ("name", "color", "description", "visible", "position", "book_id")}
        if "visible" in clean:
            clean["visible"] = 1 if clean["visible"] else 0
        self.db.update("timelines", tid, clean)
        self.p.touch()
        self.p.notify("timeline")

    def trash_timeline(self, tid: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE timelines SET trashed_at = ? WHERE id = ?", (now_iso(), tid))
            for e in self.db.query("SELECT id FROM events WHERE timeline_id = ?", (tid,)):
                self.p.search.remove("event", e["id"])
        self.p.notify("timeline")
        self.p.notify("trash")

    def restore_timeline(self, tid: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE timelines SET trashed_at = NULL WHERE id = ?", (tid,))
            for e in self.db.query("SELECT id FROM events WHERE timeline_id = ? AND trashed_at IS NULL", (tid,)):
                self.reindex(e["id"])
        self.p.notify("timeline")
        self.p.notify("trash")

    def delete_timeline_permanently(self, tid: int) -> None:
        with self.db.transaction():
            for e in self.db.query("SELECT id FROM events WHERE timeline_id = ?", (tid,)):
                self.p.forget_item("event", e["id"])
            self.db.execute("DELETE FROM timelines WHERE id = ?", (tid,))
        self.p.notify("timeline")
        self.p.notify("trash")

    # ---- eras ---------------------------------------------------------------
    def eras(self, timeline_id: int | None = None) -> list[dict[str, Any]]:
        if timeline_id is None:
            rows = self.db.query("SELECT * FROM eras ORDER BY start_year, id")
        else:
            rows = self.db.query("SELECT * FROM eras WHERE timeline_id IS NULL OR timeline_id = ? "
                                 "ORDER BY start_year, id", (timeline_id,))
        return [dict(r) for r in rows]

    def get_era(self, era_id: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM eras WHERE id = ?", (era_id,))
        return dict(row) if row else None

    def create_era(self, name: str, start_year: int, end_year: int | None = None, color: str = "",
                   timeline_id: int | None = None, description: str = "") -> int:
        if end_year is not None and end_year < start_year:
            start_year, end_year = end_year, start_year
        eid = self.db.insert("eras", {"name": name.strip() or "Nova era", "start_year": start_year,
                                      "end_year": end_year, "color": color or "#6f9fd8",
                                      "timeline_id": timeline_id, "description": description,
                                      "created_at": now_iso()})
        self.p.touch()
        self.p.notify("timeline")
        return eid

    def update_era(self, era_id: int, **values: Any) -> None:
        clean = {k: v for k, v in values.items()
                 if k in ("name", "start_year", "end_year", "color", "timeline_id", "description")}
        s, e = clean.get("start_year"), clean.get("end_year")
        if s is not None and e is not None and e < s:
            clean["start_year"], clean["end_year"] = e, s
        self.db.update("eras", era_id, clean)
        self.p.touch()
        self.p.notify("timeline")

    def delete_era(self, era_id: int) -> None:
        self.db.execute("DELETE FROM eras WHERE id = ?", (era_id,))
        self.p.notify("timeline")

    def era_for(self, year: int, timeline_id: int | None = None) -> dict[str, Any] | None:
        best = None
        for era in self.eras(timeline_id):
            end = era["end_year"] if era["end_year"] is not None else 10 ** 12
            if era["start_year"] <= year <= end:
                if best is None or era["start_year"] >= best["start_year"]:
                    best = era
        return best

    # ---- eventos ------------------------------------------------------------
    def events(self, timeline_ids: list[int] | None = None, category: str | None = None,
               book_id: int | None = None) -> list[dict[str, Any]]:
        """Eventos ativos. Com book_id: só os da cronologia daquele livro (linha do livro ou evento ligado a ele)."""
        sql = ("SELECT e.* FROM events e JOIN timelines t ON t.id = e.timeline_id "
               "WHERE e.trashed_at IS NULL AND t.trashed_at IS NULL")
        params: list = []
        if book_id is not None:
            sql += (" AND (t.book_id = ? OR EXISTS (SELECT 1 FROM relations r WHERE r.src_type = 'event' "
                    "AND r.src_id = e.id AND r.label = ? AND r.dst_type = 'node' AND r.dst_id = ?))")
            params += [book_id, EVENT_BOOK_LABEL, book_id]
        if timeline_ids is not None:
            if not timeline_ids:
                return []
            sql += " AND e.timeline_id IN (%s)" % ",".join("?" * len(timeline_ids))
            params += timeline_ids
        if category:
            sql += " AND e.category = ?"
            params.append(category)
        rows = [dict(r) for r in self.db.query(sql, params)]
        rows.sort(key=sort_key)
        return rows

    def get(self, event_id: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM events WHERE id = ?", (event_id,))
        return dict(row) if row else None

    def is_active(self, event_id: int) -> bool:
        return bool(self.db.scalar("SELECT 1 FROM events e JOIN timelines t ON t.id = e.timeline_id WHERE e.id = ? "
                                   "AND e.trashed_at IS NULL AND t.trashed_at IS NULL", (event_id,)))

    def create(self, timeline_id: int, title: str, year: int = 0, month: int | None = None,
               day: int | None = None, **extra: Any) -> int:
        now = now_iso()
        values = {"timeline_id": timeline_id, "title": title.strip() or "Novo acontecimento", "year": int(year),
                  "month": month or None, "day": day or None, "created_at": now, "updated_at": now}
        for k in ("date_label", "category", "color", "description"):
            if k in extra and extra[k] is not None:
                values[k] = extra[k]
        with self.db.transaction():
            eid = self.db.insert("events", values)
            self.reindex(eid)
        self.p.touch()
        self.p.notify("timeline")
        return eid

    def update(self, event_id: int, **values: Any) -> None:
        clean = {k: v for k, v in values.items() if k in ("timeline_id", "title", "year", "month", "day",
                                                          "date_label", "category", "color", "description",
                                                          "position")}
        if "title" in clean:
            clean["title"] = (clean["title"] or "").strip() or "Sem título"
        for k in ("month", "day"):
            if k in clean and not clean[k]:
                clean[k] = None
        if not clean:
            return
        clean["updated_at"] = now_iso()
        with self.db.transaction():
            self.db.update("events", event_id, clean)
            self.reindex(event_id)
        self.p.touch()
        self.p.notify("timeline")
        self.p.notify("event", id=event_id)

    def participants(self, event_id: int) -> list[int]:
        return self.p.relations.targets("event", event_id, EVENT_PEOPLE_LABEL, "entry")

    def places(self, event_id: int) -> list[int]:
        return self.p.relations.targets("event", event_id, EVENT_PLACE_LABEL, "entry")

    def books(self, event_id: int) -> list[int]:
        return [i for i in self.p.relations.targets("event", event_id, EVENT_BOOK_LABEL, "node")
                if self.p.manuscript.is_active(i)]

    def set_books(self, event_id: int, book_ids: list[int]) -> None:
        self.p.relations.set_targets("event", event_id, EVENT_BOOK_LABEL, "node", book_ids)
        self.p.notify("timeline")

    def set_participants(self, event_id: int, entry_ids: list[int]) -> None:
        self.p.relations.set_targets("event", event_id, EVENT_PEOPLE_LABEL, "entry", entry_ids)
        self.reindex(event_id)

    def set_places(self, event_id: int, entry_ids: list[int]) -> None:
        self.p.relations.set_targets("event", event_id, EVENT_PLACE_LABEL, "entry", entry_ids)
        self.reindex(event_id)

    def reindex(self, event_id: int) -> None:
        ev = self.get(event_id)
        if not ev or not self.is_active(event_id):
            self.p.search.remove("event", event_id)
            return
        names = []
        for eid in self.participants(event_id) + self.places(event_id):
            e = self.p.encyclopedia.get(eid)
            if e:
                names.append(e["name"])
        body = "\n".join(x for x in (format_date(ev["year"], ev["month"], ev["day"], ev["date_label"]),
                                     ev["category"], ev["description"], ", ".join(names)) if x)
        self.p.search.index("event", event_id, ev["title"], body)

    def trash(self, event_id: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE events SET trashed_at = ? WHERE id = ?", (now_iso(), event_id))
            self.p.search.remove("event", event_id)
        self.p.notify("timeline")
        self.p.notify("trash")

    def restore(self, event_id: int) -> None:
        ev = self.get(event_id)
        if not ev:
            return
        with self.db.transaction():
            self.db.execute("UPDATE events SET trashed_at = NULL WHERE id = ?", (event_id,))
            tl = self.get_timeline(ev["timeline_id"])
            if tl and tl["trashed_at"]:
                self.db.execute("UPDATE timelines SET trashed_at = NULL WHERE id = ?", (tl["id"],))
            self.reindex(event_id)
        self.p.notify("timeline")
        self.p.notify("trash")

    def delete_permanently(self, event_id: int) -> None:
        with self.db.transaction():
            self.p.forget_item("event", event_id)
            self.db.execute("DELETE FROM events WHERE id = ?", (event_id,))
        self.p.notify("timeline")
        self.p.notify("trash")

    def trashed(self) -> list[dict[str, Any]]:
        out = [dict(r, type="event") for r in self.db.query(
            "SELECT id, title, trashed_at FROM events WHERE trashed_at IS NOT NULL")]
        out += [dict(r, type="timeline") for r in self.db.query(
            "SELECT id, name AS title, trashed_at FROM timelines WHERE trashed_at IS NOT NULL")]
        return out

    def categories(self) -> list[str]:
        used = [r[0] for r in self.db.query("SELECT DISTINCT category FROM events WHERE category != ''")]
        seen, out = set(), []
        for c in used + EVENT_CATEGORIES:
            if fold(c) not in seen:
                seen.add(fold(c))
                out.append(c)
        return out

    def year_range(self) -> tuple[int, int] | None:
        row = self.db.one("SELECT MIN(year), MAX(year) FROM events WHERE trashed_at IS NULL")
        if not row or row[0] is None:
            return None
        return int(row[0]), int(row[1])
