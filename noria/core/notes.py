"""Notas, ideias, pesquisas, referências, inspirações e listas de tarefas."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .text import count_words, fold, html_to_plain, now_iso

if TYPE_CHECKING:
    from .project import Project

NOTE_TYPES = [
    ("anotacao", "Anotação", "sticky-note"),
    ("ideia", "Ideia", "lightbulb"),
    ("pesquisa", "Pesquisa", "flask-conical"),
    ("referencia", "Referência", "bookmark"),
    ("inspiracao", "Inspiração", "sparkles"),
    ("rascunho", "Rascunho", "pen-line"),
    ("tarefas", "Lista de tarefas", "list-todo"),
]
NOTE_TYPE_LABELS = {k: v for k, v, _ in NOTE_TYPES}
NOTE_TYPE_ICONS = {k: i for k, _, i in NOTE_TYPES}
NOTE_LINK_LABEL = "nota sobre"

TODO_TEMPLATE = ('<ul style="-qt-list-indent: 1;"><li class="unchecked" style="margin:0;">'
                 '<span></span></li></ul>')


@dataclass
class NoteInfo:
    id: int
    parent_id: int | None
    kind: str
    note_type: str
    title: str
    pinned: bool
    updated_at: str
    position: float
    children: list["NoteInfo"] = field(default_factory=list)


class Notes:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    def tree(self) -> list[NoteInfo]:
        rows = self.db.query("SELECT id, parent_id, kind, note_type, title, pinned, updated_at, position, trashed_at "
                             "FROM notes ORDER BY position, id")
        infos: dict[int, NoteInfo] = {}
        for r in rows:
            if r["trashed_at"]:
                continue
            infos[r["id"]] = NoteInfo(r["id"], r["parent_id"], r["kind"], r["note_type"], r["title"],
                                      bool(r["pinned"]), r["updated_at"], r["position"])
        roots = []
        for info in infos.values():
            if info.parent_id is None:
                roots.append(info)
            elif info.parent_id in infos:
                infos[info.parent_id].children.append(info)
        return roots

    def all_active(self) -> list[dict[str, Any]]:
        out = []

        def walk(items):
            for it in items:
                if it.kind == "note":
                    out.append({"id": it.id, "title": it.title, "note_type": it.note_type, "pinned": it.pinned,
                                "updated_at": it.updated_at})
                walk(it.children)

        walk(self.tree())
        return out

    def get(self, note_id: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM notes WHERE id = ?", (note_id,))
        return dict(row) if row else None

    def is_active(self, note_id: int) -> bool:
        cur, seen = note_id, set()
        while cur is not None and cur not in seen:
            seen.add(cur)
            row = self.db.one("SELECT parent_id, trashed_at FROM notes WHERE id = ?", (cur,))
            if not row or row["trashed_at"]:
                return False
            cur = row["parent_id"]
        return True

    def children(self, parent_id: int | None) -> list[dict[str, Any]]:
        if parent_id is None:
            rows = self.db.query("SELECT * FROM notes WHERE parent_id IS NULL AND trashed_at IS NULL "
                                 "ORDER BY position, id")
        else:
            rows = self.db.query("SELECT * FROM notes WHERE parent_id = ? AND trashed_at IS NULL ORDER BY position, id",
                                 (parent_id,))
        return [dict(r) for r in rows]

    def descendant_ids(self, note_id: int) -> list[int]:
        rows = self.db.query(
            "WITH RECURSIVE sub(id) AS (SELECT id FROM notes WHERE parent_id = ? "
            "UNION ALL SELECT n.id FROM notes n JOIN sub ON n.parent_id = sub.id) SELECT id FROM sub", (note_id,))
        return [r[0] for r in rows]

    def create(self, kind: str = "note", parent_id: int | None = None, note_type: str = "anotacao",
               title: str = "", content: str = "") -> int:
        if parent_id is not None:
            parent = self.get(parent_id)
            if not parent or parent["kind"] != "folder":
                parent_id = None
        if kind == "folder":
            title = title.strip() or "Nova pasta"
        else:
            title = title.strip() or (NOTE_TYPE_LABELS.get(note_type, "Nota") + " sem título")
        if kind == "note" and note_type == "tarefas" and not content:
            content = TODO_TEMPLATE
        sibs = self.children(parent_id)
        pos = (sibs[-1]["position"] + 1) if sibs else 1.0
        now = now_iso()
        plain = html_to_plain(content)
        with self.db.transaction():
            nid = self.db.insert("notes", {"parent_id": parent_id, "kind": kind, "note_type": note_type,
                                           "title": title, "content": content, "plain": plain, "position": pos,
                                           "created_at": now, "updated_at": now})
            self.reindex(nid)
        self.p.touch()
        self.p.notify("notes")
        return nid

    def update(self, note_id: int, **values: Any) -> None:
        clean = {k: v for k, v in values.items() if k in ("title", "note_type", "pinned", "color")}
        if "title" in clean:
            clean["title"] = (clean["title"] or "").strip() or "Sem título"
        if "pinned" in clean:
            clean["pinned"] = 1 if clean["pinned"] else 0
        if not clean:
            return
        clean["updated_at"] = now_iso()
        with self.db.transaction():
            self.db.update("notes", note_id, clean)
            self.reindex(note_id)
        self.p.touch()
        self.p.notify("note", id=note_id, fields=set(clean))
        self.p.notify("notes")

    def save_content(self, note_id: int, html: str, plain: str) -> None:
        row = self.db.one("SELECT content, title FROM notes WHERE id = ?", (note_id,))
        if not row or row["content"] == html:
            return
        with self.db.transaction():
            words = count_words(plain)
            old_words = count_words(html_to_plain(row["content"]))
            if old_words and old_words - words > max(150, int(old_words * 0.3)):
                self.p.revisions.snapshot("note", note_id, row["title"], row["content"], old_words,
                                          "antes de grande remoção", force=True)
            self.db.execute("UPDATE notes SET content = ?, plain = ?, updated_at = ? WHERE id = ?",
                            (html, plain, now_iso(), note_id))
            self.p.revisions.snapshot("note", note_id, row["title"], html, words, "auto")
            self.reindex(note_id)
        self.p.touch()
        self.p.notify("note", id=note_id, fields={"content"})

    def reindex(self, note_id: int) -> None:
        n = self.get(note_id)
        if not n or n["kind"] != "note" or not self.is_active(note_id):
            self.p.search.remove("note", note_id)
            return
        self.p.search.index("note", note_id, n["title"], n["plain"])

    def move(self, note_id: int, new_parent_id: int | None, index: int) -> None:
        if new_parent_id is not None:
            parent = self.get(new_parent_id)
            if not parent or parent["kind"] != "folder":
                raise ValueError("só pastas podem conter notas")
            if new_parent_id == note_id or new_parent_id in self.descendant_ids(note_id):
                raise ValueError("uma pasta não pode entrar em si mesma")
        sibs = [s for s in self.children(new_parent_id) if s["id"] != note_id]
        index = max(0, min(index, len(sibs)))
        order = [s["id"] for s in sibs]
        order.insert(index, note_id)
        with self.db.transaction():
            self.db.execute("UPDATE notes SET parent_id = ? WHERE id = ?", (new_parent_id, note_id))
            for pos, nid in enumerate(order, start=1):
                self.db.execute("UPDATE notes SET position = ? WHERE id = ?", (float(pos), nid))
        self.p.notify("notes")

    def trash(self, note_id: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE notes SET trashed_at = ? WHERE id = ?", (now_iso(), note_id))
            for nid in [note_id] + self.descendant_ids(note_id):
                self.p.search.remove("note", nid)
        self.p.notify("notes")
        self.p.notify("trash")

    def restore(self, note_id: int) -> None:
        n = self.get(note_id)
        if not n:
            return
        with self.db.transaction():
            if n["parent_id"] is not None and not self.is_active(n["parent_id"]):
                self.db.execute("UPDATE notes SET parent_id = NULL WHERE id = ?", (note_id,))
            self.db.execute("UPDATE notes SET trashed_at = NULL WHERE id = ?", (note_id,))
            for nid in [note_id] + self.descendant_ids(note_id):
                self.reindex(nid)
        self.p.notify("notes")
        self.p.notify("trash")

    def delete_permanently(self, note_id: int) -> None:
        with self.db.transaction():
            for nid in [note_id] + self.descendant_ids(note_id):
                self.p.forget_item("note", nid)
            self.db.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        self.p.notify("notes")
        self.p.notify("trash")

    def trashed(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.query(
            "SELECT id, kind, note_type, title, trashed_at FROM notes WHERE trashed_at IS NOT NULL "
            "ORDER BY trashed_at DESC")]

    # ---- vínculos com outros registros --------------------------------------
    def linked_to(self, item_type: str, item_id: int) -> list[dict[str, Any]]:
        out = []
        for r in self.p.relations.raw_for(item_type, item_id):
            if r["src_type"] == "note" and not (item_type == "note" and r["src_id"] == item_id):
                nid = r["src_id"]
            elif r["dst_type"] == "note" and not (item_type == "note" and r["dst_id"] == item_id):
                nid = r["dst_id"]
            else:
                continue
            n = self.get(nid)
            if n and n["kind"] == "note" and self.is_active(nid):
                out.append(dict(n, relation_id=r["id"]))
        out.sort(key=lambda n: (not n["pinned"], fold(n["title"])))
        return out

    def link(self, note_id: int, item_type: str, item_id: int) -> None:
        self.p.relations.add("note", note_id, NOTE_LINK_LABEL, item_type, item_id)
