"""Manuscrito: livros, partes, capítulos, cenas, rascunhos e textos independentes."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .text import count_chars, count_words, html_to_plain, now_iso

if TYPE_CHECKING:
    from .project import Project

KIND_LABELS = {
    "book": "Livro",
    "part": "Parte",
    "chapter": "Capítulo",
    "scene": "Cena",
    "draft": "Rascunho",
    "text": "Texto independente",
    "folder": "Pasta",
}
NEW_LABELS = {
    "book": "Novo livro",
    "part": "Nova parte",
    "chapter": "Novo capítulo",
    "scene": "Nova cena",
    "draft": "Novo rascunho",
    "text": "Novo texto independente",
    "folder": "Nova pasta",
}
KIND_ICONS = {
    "book": "book",
    "part": "layers",
    "chapter": "file-text",
    "scene": "text",
    "draft": "pen-line",
    "text": "file",
    "folder": "folder",
}
SECTIONS = {"manuscript": "Livros", "drafts": "Rascunhos e textos"}
SECTION_ROOT_KINDS = {"manuscript": {"book"}, "drafts": {"folder", "draft", "text"}}
ALLOWED_CHILDREN: dict[str, set[str]] = {
    "book": {"part", "chapter"},
    "part": {"chapter"},
    "chapter": {"scene"},
    "scene": set(),
    "folder": {"folder", "draft", "text"},
    "draft": set(),
    "text": set(),
}
KIND_SECTION = {"book": "manuscript", "part": "manuscript", "chapter": "manuscript", "scene": "manuscript",
                "draft": "drafts", "text": "drafts", "folder": "drafts"}
# tipos que têm texto próprio editável
DOCUMENT_KINDS = {"part", "chapter", "scene", "draft", "text"}
CONTAINER_KINDS = {"book", "part", "chapter", "folder"}
# conversões permitidas (mantém o conteúdo)
CONVERSIONS = {
    "scene": ["chapter", "draft", "text"],
    "chapter": ["scene", "draft", "text"],
    "draft": ["text", "scene", "chapter"],
    "text": ["draft", "scene", "chapter"],
    "part": [],
    "book": [],
    "folder": [],
}
STATUSES = [
    ("", "Sem estado"),
    ("ideia", "Ideia"),
    ("rascunho", "Rascunho"),
    ("escrita", "Em escrita"),
    ("revisao", "Em revisão"),
    ("revisado", "Revisado"),
    ("final", "Final"),
]
STATUS_LABELS = dict(STATUSES)

REVISION_INTERVAL_S = 10 * 60
REVISIONS_KEEP = 60


@dataclass
class NodeInfo:
    id: int
    parent_id: int | None
    section: str
    kind: str
    title: str
    position: float
    word_count: int
    status: str
    label_color: str
    synopsis: str
    word_goal: int
    include_export: bool
    children: list["NodeInfo"] = field(default_factory=list)

    @property
    def total_words(self) -> int:
        return self.word_count + sum(c.total_words for c in self.children)


class Manuscript:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    # ---- leitura ------------------------------------------------------------
    def get(self, node_id: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM nodes WHERE id = ?", (node_id,))
        if not row:
            return None
        d = dict(row)
        try:
            d["props"] = json.loads(d.get("props") or "{}")
        except ValueError:
            d["props"] = {}
        return d

    def tree(self, section: str | None = None) -> list[NodeInfo]:
        """Árvore ativa (sem itens na lixeira nem descendentes deles)."""
        sql = ("SELECT id, parent_id, section, kind, title, position, word_count, status, label_color, "
               "synopsis, word_goal, include_export, trashed_at FROM nodes")
        params: tuple = ()
        if section:
            sql += " WHERE section = ?"
            params = (section,)
        sql += " ORDER BY position, id"
        rows = self.db.query(sql, params)
        infos: dict[int, NodeInfo] = {}
        trashed: set[int] = set()
        for r in rows:
            if r["trashed_at"]:
                trashed.add(r["id"])
                continue
            infos[r["id"]] = NodeInfo(r["id"], r["parent_id"], r["section"], r["kind"], r["title"], r["position"],
                                      r["word_count"], r["status"], r["label_color"], r["synopsis"],
                                      r["word_goal"], bool(r["include_export"]))
        roots: list[NodeInfo] = []
        for info in infos.values():
            if info.parent_id is None:
                roots.append(info)
            elif info.parent_id in infos:
                infos[info.parent_id].children.append(info)
            # pais na lixeira: o filho fica oculto junto
        return roots

    def flat(self, section: str | None = None) -> list[NodeInfo]:
        out: list[NodeInfo] = []

        def walk(items: list[NodeInfo]) -> None:
            for it in items:
                out.append(it)
                walk(it.children)

        walk(self.tree(section))
        return out

    def is_active(self, node_id: int) -> bool:
        seen = set()
        cur = node_id
        while cur is not None and cur not in seen:
            seen.add(cur)
            row = self.db.one("SELECT parent_id, trashed_at FROM nodes WHERE id = ?", (cur,))
            if not row or row["trashed_at"]:
                return False
            cur = row["parent_id"]
        return True

    def ancestors(self, node_id: int) -> list[dict[str, Any]]:
        out = []
        seen = set()
        row = self.db.one("SELECT id, parent_id, kind, title FROM nodes WHERE id = ?", (node_id,))
        while row and row["parent_id"] is not None and row["parent_id"] not in seen:
            seen.add(row["parent_id"])
            row = self.db.one("SELECT id, parent_id, kind, title FROM nodes WHERE id = ?", (row["parent_id"],))
            if row:
                out.insert(0, dict(row))
        return out

    def children(self, node_id: int | None, section: str | None = None) -> list[dict[str, Any]]:
        if node_id is None:
            rows = self.db.query("SELECT * FROM nodes WHERE parent_id IS NULL AND section = ? AND trashed_at IS NULL "
                                 "ORDER BY position, id", (section or "manuscript",))
        else:
            rows = self.db.query("SELECT * FROM nodes WHERE parent_id = ? AND trashed_at IS NULL ORDER BY position, id",
                                 (node_id,))
        return [dict(r) for r in rows]

    def descendant_ids(self, node_id: int) -> list[int]:
        rows = self.db.query(
            "WITH RECURSIVE sub(id) AS (SELECT id FROM nodes WHERE parent_id = ? "
            "UNION ALL SELECT n.id FROM nodes n JOIN sub ON n.parent_id = sub.id) SELECT id FROM sub", (node_id,))
        return [r[0] for r in rows]

    def subtree_words(self, node_id: int) -> int:
        ids = [node_id] + self.descendant_ids(node_id)
        marks = ",".join("?" * len(ids))
        return int(self.db.scalar(f"SELECT SUM(word_count) FROM nodes WHERE id IN ({marks}) AND trashed_at IS NULL",
                                  ids, 0))

    def total_words(self, section: str = "manuscript") -> int:
        return sum(n.total_words for n in self.tree(section))

    def books(self) -> list[dict[str, Any]]:
        return self.children(None, "manuscript")

    # ---- criação ------------------------------------------------------------
    def can_contain(self, parent_kind: str | None, child_kind: str, section: str) -> bool:
        if parent_kind is None:
            return child_kind in SECTION_ROOT_KINDS.get(section, set())
        return child_kind in ALLOWED_CHILDREN.get(parent_kind, set())

    def default_title(self, kind: str, parent_id: int | None, section: str) -> str:
        siblings = self.children(parent_id, section)
        n = sum(1 for s in siblings if s["kind"] == kind) + 1
        base = KIND_LABELS[kind] if kind != "text" else "Texto"
        return f"{base} {n}"

    def create(self, kind: str, parent_id: int | None = None, title: str | None = None,
               section: str | None = None, after_id: int | None = None, content: str = "",
               plain: str | None = None) -> int:
        if kind not in KIND_LABELS:
            raise ValueError(f"tipo desconhecido: {kind}")
        parent = self.get(parent_id) if parent_id else None
        if parent_id and not parent:
            raise ValueError("pai inexistente")
        section = parent["section"] if parent else (section or KIND_SECTION[kind])
        if not self.can_contain(parent["kind"] if parent else None, kind, section):
            raise ValueError(f"um {KIND_LABELS[kind].lower()} não pode ficar aqui")
        title = (title or "").strip() or self.default_title(kind, parent_id, section)
        now = now_iso()
        plain_text = plain if plain is not None else html_to_plain(content)
        with self.db.transaction():
            position = self._position_for_new(parent_id, section, after_id)
            node_id = self.db.insert("nodes", {
                "parent_id": parent_id, "section": section, "kind": kind, "title": title, "position": position,
                "content": content, "plain": plain_text, "word_count": count_words(plain_text),
                "char_count": count_chars(plain_text), "created_at": now, "updated_at": now,
            })
            self.p.search.index("node", node_id, title, self._search_body(title, plain_text, "", ""))
        self.p.touch()
        self.p.notify("tree", section=section)
        return node_id

    def _position_for_new(self, parent_id: int | None, section: str, after_id: int | None) -> float:
        sibs = self.children(parent_id, section)
        if after_id is not None:
            ids = [s["id"] for s in sibs]
            if after_id in ids:
                i = ids.index(after_id)
                cur = sibs[i]["position"]
                nxt = sibs[i + 1]["position"] if i + 1 < len(sibs) else cur + 2
                return (cur + nxt) / 2
        return (sibs[-1]["position"] + 1) if sibs else 1.0

    # ---- edição -------------------------------------------------------------
    META_FIELDS = {"title", "synopsis", "notes", "status", "label_color", "word_goal", "include_export", "props"}

    def update(self, node_id: int, **values: Any) -> None:
        clean = {k: v for k, v in values.items() if k in self.META_FIELDS}
        if "props" in clean and not isinstance(clean["props"], str):
            clean["props"] = json.dumps(clean["props"], ensure_ascii=False)
        if "title" in clean:
            clean["title"] = (clean["title"] or "").strip() or "Sem título"
        if "include_export" in clean:
            clean["include_export"] = 1 if clean["include_export"] else 0
        if not clean:
            return
        clean["updated_at"] = now_iso()
        with self.db.transaction():
            self.db.update("nodes", node_id, clean)
            self.reindex(node_id)
        self.p.touch()
        self.p.notify("node", id=node_id, fields=set(clean))

    def set_prop(self, node_id: int, key: str, value: Any) -> None:
        node = self.get(node_id)
        if not node:
            return
        props = node["props"]
        props[key] = value
        self.update(node_id, props=props)

    def save_content(self, node_id: int, html: str, plain: str, count_progress: bool = True) -> dict[str, int]:
        """Grava o texto. Cria versões automáticas e protege contra apagões acidentais."""
        row = self.db.one("SELECT content, word_count, title FROM nodes WHERE id = ?", (node_id,))
        if not row:
            raise ValueError("documento inexistente")
        if row["content"] == html:
            return {"words": row["word_count"], "delta": 0}
        words = count_words(plain)
        chars = count_chars(plain)
        old_words = row["word_count"]
        now = now_iso()
        with self.db.transaction():
            # proteção: grande remoção de texto → guarda o estado anterior antes
            lost = old_words - words
            if old_words and lost > max(150, int(old_words * 0.3)):
                self.p.revisions.snapshot("node", node_id, row["title"], row["content"], old_words,
                                          "antes de grande remoção", force=True)
            self.db.execute("UPDATE nodes SET content = ?, plain = ?, word_count = ?, char_count = ?, updated_at = ? "
                            "WHERE id = ?", (html, plain, words, chars, now, node_id))
            self.p.revisions.snapshot("node", node_id, row["title"], html, words, "auto")
            if count_progress and words != old_words:
                self.p.stats.add_words(words - old_words)
            self.reindex(node_id)
        self.p.touch()
        self.p.notify("content", id=node_id, words=words)
        return {"words": words, "delta": words - old_words}

    def reindex(self, node_id: int) -> None:
        r = self.db.one("SELECT title, plain, synopsis, notes, trashed_at FROM nodes WHERE id = ?", (node_id,))
        if not r:
            self.p.search.remove("node", node_id)
            return
        self.p.search.index("node", node_id, r["title"], self._search_body(r["title"], r["plain"], r["synopsis"], r["notes"]))

    @staticmethod
    def _search_body(title: str, plain: str, synopsis: str, notes: str) -> str:
        parts = [plain or ""]
        if synopsis:
            parts.append(synopsis)
        if notes:
            parts.append(notes)
        return "\n".join(parts)

    # ---- organização --------------------------------------------------------
    def move(self, node_id: int, new_parent_id: int | None, index: int, section: str | None = None) -> None:
        node = self.get(node_id)
        if not node:
            raise ValueError("item inexistente")
        parent = self.get(new_parent_id) if new_parent_id else None
        target_section = parent["section"] if parent else (section or node["section"])
        if not self.can_contain(parent["kind"] if parent else None, node["kind"], target_section):
            raise ValueError("movimento não permitido")
        if new_parent_id is not None and (new_parent_id == node_id or new_parent_id in self.descendant_ids(node_id)):
            raise ValueError("um item não pode entrar dentro de si mesmo")
        sibs = [s for s in self.children(new_parent_id, target_section) if s["id"] != node_id]
        index = max(0, min(index, len(sibs)))
        order = [s["id"] for s in sibs]
        order.insert(index, node_id)
        with self.db.transaction():
            sub_ids = [node_id] + self.descendant_ids(node_id)
            if target_section != node["section"]:
                marks = ",".join("?" * len(sub_ids))
                self.db.execute(f"UPDATE nodes SET section = ? WHERE id IN ({marks})", (target_section, *sub_ids))
            self.db.execute("UPDATE nodes SET parent_id = ? WHERE id = ?", (new_parent_id, node_id))
            for pos, nid in enumerate(order, start=1):
                self.db.execute("UPDATE nodes SET position = ? WHERE id = ?", (float(pos), nid))
        self.p.touch()
        self.p.notify("tree", section=target_section)
        if target_section != node["section"]:
            self.p.notify("tree", section=node["section"])

    def reorder(self, parent_id: int | None, ordered_ids: list[int]) -> None:
        """Nova ordem dos filhos de um item (usado pelo quadro de cartões)."""
        section = None
        with self.db.transaction():
            for pos, nid in enumerate(ordered_ids, start=1):
                row = self.db.one("SELECT parent_id, section FROM nodes WHERE id = ?", (nid,))
                if not row or row["parent_id"] != parent_id:
                    continue
                section = row["section"]
                self.db.execute("UPDATE nodes SET position = ? WHERE id = ?", (float(pos), nid))
        if section:
            self.p.notify("tree", section=section)

    def convert(self, node_id: int, new_kind: str) -> None:
        node = self.get(node_id)
        if not node or new_kind not in CONVERSIONS.get(node["kind"], []):
            raise ValueError("conversão não permitida")
        if self.children(node_id):
            raise ValueError("esvazie o item antes de convertê-lo")
        with self.db.transaction():
            target_section = KIND_SECTION[new_kind]
            # fica no mesmo lugar se o pai aceitar; senão vai para a raiz/primeiro livro adequado
            parent = self.get(node["parent_id"]) if node["parent_id"] else None
            parent_kind = parent["kind"] if parent else None
            if parent and parent["section"] == target_section and self.can_contain(parent_kind, new_kind, target_section):
                new_parent = node["parent_id"]
            elif parent is None and node["section"] == target_section and self.can_contain(None, new_kind, target_section):
                new_parent = None
            else:
                new_parent = self._default_parent_for(new_kind)
            self.db.execute("UPDATE nodes SET kind = ?, section = ?, updated_at = ? WHERE id = ?",
                            (new_kind, target_section, now_iso(), node_id))
            if new_parent != node["parent_id"] or target_section != node["section"]:
                self.db.execute("UPDATE nodes SET parent_id = ?, position = ? WHERE id = ?",
                                (new_parent, self._position_for_new(new_parent, target_section, None), node_id))
        self.p.notify("tree", section=node["section"])
        self.p.notify("tree", section=KIND_SECTION[new_kind])
        self.p.notify("node", id=node_id, fields={"kind"})

    def _default_parent_for(self, kind: str) -> int | None:
        section = KIND_SECTION[kind]
        if self.can_contain(None, kind, section):
            return None
        wanted = {"chapter": ("book", "part"), "scene": ("chapter",), "part": ("book",)}.get(kind, ())
        for info in self.flat("manuscript"):
            if info.kind in wanted:
                return info.id
        if kind in ("chapter", "part"):
            return self.create("book", None, "Livro sem título")
        if kind == "scene":
            book = self._default_parent_for("chapter")
            return self.create("chapter", book)
        return None

    def duplicate(self, node_id: int) -> int:
        src = self.get(node_id)
        if not src:
            raise ValueError("item inexistente")
        with self.db.transaction():
            new_id = self._copy(src, src["parent_id"], src["title"] + " (cópia)", after_id=node_id)
        self.p.notify("tree", section=src["section"])
        return new_id

    def _copy(self, src: dict[str, Any], parent_id: int | None, title: str, after_id: int | None = None) -> int:
        now = now_iso()
        values = {k: src[k] for k in ("section", "kind", "content", "plain", "synopsis", "notes", "status",
                                      "label_color", "word_count", "char_count", "word_goal", "include_export")}
        values.update(parent_id=parent_id, title=title, created_at=now, updated_at=now,
                      props=json.dumps(src.get("props") or {}, ensure_ascii=False),
                      position=self._position_for_new(parent_id, src["section"], after_id))
        new_id = self.db.insert("nodes", values)
        self.reindex(new_id)
        for child in self.children(src["id"]):
            full = self.get(child["id"])
            if full:
                self._copy(full, new_id, full["title"])
        return new_id

    # ---- lixeira ------------------------------------------------------------
    def trash(self, node_id: int) -> None:
        node = self.get(node_id)
        if not node:
            return
        with self.db.transaction():
            self.db.execute("UPDATE nodes SET trashed_at = ? WHERE id = ?", (now_iso(), node_id))
            for nid in [node_id] + self.descendant_ids(node_id):
                self.p.search.remove("node", nid)
        self.p.notify("tree", section=node["section"])
        self.p.notify("trash")

    def restore(self, node_id: int) -> None:
        node = self.get(node_id)
        if not node:
            return
        with self.db.transaction():
            parent_ok = node["parent_id"] is None or self.is_active(node["parent_id"])
            if not parent_ok:
                new_parent = self._default_parent_for(node["kind"]) if node["section"] == "manuscript" else None
                if new_parent is None and not self.can_contain(None, node["kind"], node["section"]):
                    new_parent = self._default_parent_for(node["kind"])
                self.db.execute("UPDATE nodes SET parent_id = ?, position = ? WHERE id = ?",
                                (new_parent, self._position_for_new(new_parent, node["section"], None), node_id))
            self.db.execute("UPDATE nodes SET trashed_at = NULL WHERE id = ?", (node_id,))
            for nid in [node_id] + self.descendant_ids(node_id):
                if self.is_active(nid):
                    self.reindex(nid)
        self.p.notify("tree", section=node["section"])
        self.p.notify("trash")

    def delete_permanently(self, node_id: int) -> None:
        ids = [node_id] + self.descendant_ids(node_id)
        node = self.get(node_id)
        with self.db.transaction():
            for nid in ids:
                self.p.forget_item("node", nid)
            self.db.execute("DELETE FROM nodes WHERE id = ?", (node_id,))
        if node:
            self.p.notify("tree", section=node["section"])
        self.p.notify("trash")

    def trashed(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.query(
            "SELECT id, kind, title, trashed_at, word_count, section FROM nodes WHERE trashed_at IS NOT NULL "
            "ORDER BY trashed_at DESC")]
