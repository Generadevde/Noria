"""Relacionamentos manuais entre registros (personagens, locais, capítulos, eventos, notas)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .text import fold, now_iso

if TYPE_CHECKING:
    from .project import Project

# sugestões de rótulos; o escritor pode digitar qualquer outro
LABEL_PRESETS = [
    "pertence a", "mora em", "nasceu em", "trabalha para", "lidera", "controla", "possui", "criou",
    "é parente de", "é pai/mãe de", "é filho(a) de", "é irmão(ã) de", "é casado(a) com", "ama",
    "é amigo(a) de", "é aliado(a) de", "é rival de", "é inimigo(a) de", "é mentor(a) de", "serve a",
    "protege", "persegue", "procura", "envolve", "acontece em", "aparece em", "é mencionado em",
    "faz parte de", "fica em", "governa", "adora", "usa", "foi destruído por", "relacionado a",
]
EVENT_PEOPLE_LABEL = "envolve"
EVENT_PLACE_LABEL = "acontece em"
EVENT_BOOK_LABEL = "faz parte do livro"
ENTRY_BOOK_LABEL = "aparece no livro"


@dataclass
class RelationView:
    id: int
    src: tuple[str, int]
    dst: tuple[str, int]
    label: str
    note: str
    outgoing: bool          # True: este item é a origem
    other: tuple[str, int]  # o outro lado
    other_title: str
    other_icon: str
    other_subtitle: str


class Relations:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    def add(self, src_type: str, src_id: int, label: str, dst_type: str, dst_id: int, note: str = "") -> int | None:
        if (src_type, src_id) == (dst_type, dst_id):
            raise ValueError("um item não pode se relacionar consigo mesmo")
        label = (label or "").strip() or "relacionado a"
        dup = self.db.scalar("SELECT id FROM relations WHERE src_type=? AND src_id=? AND dst_type=? AND dst_id=? "
                             "AND label=?", (src_type, src_id, dst_type, dst_id, label))
        if dup:
            return int(dup)
        rid = self.db.insert("relations", {"src_type": src_type, "src_id": src_id, "label": label,
                                           "dst_type": dst_type, "dst_id": dst_id, "note": note or "",
                                           "created_at": now_iso()})
        self.p.touch()
        self.p.notify("relations", items={(src_type, src_id), (dst_type, dst_id)})
        return rid

    def update(self, rel_id: int, label: str | None = None, note: str | None = None) -> None:
        row = self.db.one("SELECT * FROM relations WHERE id = ?", (rel_id,))
        if not row:
            return
        values = {}
        if label is not None:
            values["label"] = label.strip() or "relacionado a"
        if note is not None:
            values["note"] = note
        self.db.update("relations", rel_id, values)
        self.p.notify("relations", items={(row["src_type"], row["src_id"]), (row["dst_type"], row["dst_id"])})

    def remove(self, rel_id: int) -> None:
        row = self.db.one("SELECT * FROM relations WHERE id = ?", (rel_id,))
        if not row:
            return
        self.db.execute("DELETE FROM relations WHERE id = ?", (rel_id,))
        self.p.touch()
        self.p.notify("relations", items={(row["src_type"], row["src_id"]), (row["dst_type"], row["dst_id"])})

    def raw_for(self, item_type: str, item_id: int) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM relations WHERE (src_type = ? AND src_id = ?) OR (dst_type = ? AND dst_id = ?) "
            "ORDER BY id", (item_type, item_id, item_type, item_id))]

    def for_item(self, item_type: str, item_id: int, types: set[str] | None = None) -> list[RelationView]:
        out: list[RelationView] = []
        for r in self.raw_for(item_type, item_id):
            outgoing = r["src_type"] == item_type and r["src_id"] == item_id
            other = (r["dst_type"], r["dst_id"]) if outgoing else (r["src_type"], r["src_id"])
            if types and other[0] not in types:
                continue
            info = self.p.item_info(*other)
            if not info or not info["active"]:
                continue
            out.append(RelationView(r["id"], (r["src_type"], r["src_id"]), (r["dst_type"], r["dst_id"]),
                                    r["label"], r["note"], outgoing, other, info["title"], info["icon"],
                                    info["subtitle"]))
        out.sort(key=lambda v: (not v.outgoing, fold(v.label), fold(v.other_title)))
        return out

    def targets(self, src_type: str, src_id: int, label: str, dst_type: str | None = None) -> list[int]:
        sql = "SELECT dst_type, dst_id FROM relations WHERE src_type = ? AND src_id = ? AND label = ?"
        rows = self.db.query(sql, (src_type, src_id, label))
        return [r["dst_id"] for r in rows if dst_type is None or r["dst_type"] == dst_type]

    def set_targets(self, src_type: str, src_id: int, label: str, dst_type: str, dst_ids: list[int]) -> None:
        """Sincroniza um conjunto (ex.: personagens envolvidos num evento)."""
        current = set(self.targets(src_type, src_id, label, dst_type))
        wanted = set(dst_ids)
        with self.db.transaction():
            for d in current - wanted:
                self.db.execute("DELETE FROM relations WHERE src_type=? AND src_id=? AND label=? AND dst_type=? "
                                "AND dst_id=?", (src_type, src_id, label, dst_type, d))
            for d in wanted - current:
                self.db.insert("relations", {"src_type": src_type, "src_id": src_id, "label": label,
                                             "dst_type": dst_type, "dst_id": d, "note": "", "created_at": now_iso()})
        if current != wanted:
            items = {(src_type, src_id)} | {(dst_type, d) for d in current ^ wanted}
            self.p.notify("relations", items=items)

    def delete_for(self, item_type: str, item_id: int) -> None:
        self.db.execute("DELETE FROM relations WHERE (src_type = ? AND src_id = ?) OR (dst_type = ? AND dst_id = ?)",
                        (item_type, item_id, item_type, item_id))

    def used_labels(self) -> list[str]:
        used = [r[0] for r in self.db.query("SELECT DISTINCT label FROM relations ORDER BY label")]
        seen = set()
        out = []
        for lab in LABEL_PRESETS + used:
            if lab not in seen:
                seen.add(lab)
                out.append(lab)
        return out

    def dangling(self) -> list[dict[str, Any]]:
        """Relações que apontam para itens que não existem mais."""
        bad = []
        for r in self.db.query("SELECT * FROM relations"):
            for t, i in ((r["src_type"], r["src_id"]), (r["dst_type"], r["dst_id"])):
                if not self.p.item_exists(t, i):
                    bad.append(dict(r))
                    break
        return bad
