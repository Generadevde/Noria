"""Enciclopédia do universo: categorias (padrão e personalizadas) e registros."""
from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

from .relations import ENTRY_BOOK_LABEL
from .text import fold, html_to_plain, now_iso

if TYPE_CHECKING:
    from .project import Project

# campos: (chave, rótulo, tipo) — tipo: short | long | choice:op1|op2
BUILTIN_CATEGORIES: list[tuple[str, str, str, str, list[tuple[str, str, str]]]] = [
    ("characters", "Personagens", "users", "#d9a35b", [
        ("importance", "Importância", "choice:Principal|Secundário|Figurante"),
        ("role", "Papel na história", "choice:Protagonista|Antagonista|Mentor|Aliado|Rival|Interesse amoroso|Outro"),
        ("age", "Idade", "short"),
        ("appearance", "Aparência", "long"),
        ("personality", "Personalidade", "long"),
        ("history", "História", "long"),
        ("goals", "Objetivos", "long"),
        ("observations", "Observações", "long"),
    ]),
    ("places", "Locais", "map-pin", "#5fb3a6", [
        ("type", "Tipo", "choice:Cidade|Vila|Reino|Região|Construção|Planeta|Dimensão|Natureza"),
        ("description", "Descrição", "long"),
        ("geography", "Geografia", "long"),
        ("history", "História", "long"),
        ("inhabitants", "Habitantes", "long"),
    ]),
    ("species", "Raças e espécies", "paw-print", "#8fb36a", [
        ("traits", "Características", "long"),
        ("culture", "Cultura", "long"),
        ("biology", "Biologia", "long"),
        ("history", "História", "long"),
    ]),
    ("organizations", "Organizações", "landmark", "#c9806b", [
        ("description", "Descrição", "long"),
        ("members", "Integrantes", "long"),
        ("goals", "Objetivos", "long"),
        ("history", "História", "long"),
    ]),
    ("artifacts", "Objetos e artefatos", "gem", "#a98bd6", [
        ("description", "Descrição", "long"),
        ("origin", "Origem", "long"),
        ("properties", "Propriedades", "long"),
    ]),
    ("systems", "Sistemas e conceitos", "sparkles", "#6f9fd8", [
        ("type", "Tipo", "choice:Magia|Tecnologia|Religião|Política|Economia|Cultura|Outro"),
        ("description", "Descrição", "long"),
        ("rules", "Funcionamento e regras", "long"),
        ("limits", "Limites e custos", "long"),
        ("history", "História", "long"),
    ]),
]

CATEGORY_ICONS = [
    "folder", "users", "user", "map-pin", "map", "globe", "castle", "landmark", "building", "paw-print", "dna",
    "gem", "sword", "swords", "shield", "crown", "skull", "ghost", "sparkles", "wand-sparkles", "flame", "droplet",
    "leaf", "tree-pine", "mountain", "moon-star", "sun", "cpu", "church", "scale", "coins", "scroll", "book",
    "music", "drama", "ship", "anchor", "compass", "tent", "key", "lock", "hammer", "pickaxe", "axe", "bird", "fish",
    "bug", "rabbit", "heart", "star", "flag", "lightbulb", "flask-conical", "shapes", "palette", "eye",
]
CATEGORY_COLORS = ["#d9a35b", "#5fb3a6", "#8fb36a", "#c9806b", "#a98bd6", "#6f9fd8", "#d98bb0", "#b8b8a8",
                   "#e0c060", "#7fa7a0"]


def field_slug(label: str, existing: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", fold(label)).strip("_") or "campo"
    slug, n = base, 2
    while slug in existing:
        slug = f"{base}_{n}"
        n += 1
    return slug


class Encyclopedia:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    # ---- categorias ---------------------------------------------------------
    def ensure_builtin(self) -> None:
        if self.db.scalar("SELECT COUNT(*) FROM categories", default=0):
            return
        now = now_iso()
        with self.db.transaction():
            for pos, (key, name, icon, color, fields) in enumerate(BUILTIN_CATEGORIES, start=1):
                self.db.insert("categories", {
                    "name": name, "icon": icon, "color": color, "position": float(pos), "builtin": key,
                    "fields": json.dumps([{"key": k, "label": lab, "type": t} for k, lab, t in fields],
                                         ensure_ascii=False),
                    "created_at": now,
                })

    @staticmethod
    def _cat(row) -> dict[str, Any]:
        d = dict(row)
        try:
            d["fields"] = json.loads(d.get("fields") or "[]")
        except ValueError:
            d["fields"] = []
        return d

    def categories(self, include_trashed: bool = False) -> list[dict[str, Any]]:
        sql = ("SELECT c.*, (SELECT COUNT(*) FROM entries e WHERE e.category_id = c.id AND e.trashed_at IS NULL) "
               "AS count FROM categories c")
        if not include_trashed:
            sql += " WHERE c.trashed_at IS NULL"
        sql += " ORDER BY c.position, c.id"
        return [self._cat(r) for r in self.db.query(sql)]

    def category(self, cat_id: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM categories WHERE id = ?", (cat_id,))
        return self._cat(row) if row else None

    def category_by_key(self, key: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM categories WHERE builtin = ? AND trashed_at IS NULL", (key,))
        return self._cat(row) if row else None

    def create_category(self, name: str, icon: str = "folder", color: str = "",
                        fields: list[dict[str, str]] | None = None) -> int:
        pos = float(self.db.scalar("SELECT MAX(position) FROM categories", default=0)) + 1
        cid = self.db.insert("categories", {
            "name": name.strip() or "Nova categoria", "icon": icon, "color": color, "position": pos,
            "fields": json.dumps(fields or [{"key": "description", "label": "Descrição", "type": "long"}],
                                 ensure_ascii=False),
            "created_at": now_iso(),
        })
        self.p.notify("categories")
        return cid

    def update_category(self, cat_id: int, **values: Any) -> None:
        clean = {k: v for k, v in values.items() if k in ("name", "icon", "color", "fields", "position")}
        if "fields" in clean and not isinstance(clean["fields"], str):
            clean["fields"] = json.dumps(clean["fields"], ensure_ascii=False)
        with self.db.transaction():
            self.db.update("categories", cat_id, clean)
            if "fields" in clean or "name" in clean:
                for e in self.entries(cat_id):
                    self.reindex(e["id"])
        self.p.notify("categories")

    def move_category(self, cat_id: int, index: int) -> None:
        cats = [c for c in self.categories() if c["id"] != cat_id]
        index = max(0, min(index, len(cats)))
        order = [c["id"] for c in cats]
        order.insert(index, cat_id)
        with self.db.transaction():
            for pos, cid in enumerate(order, start=1):
                self.db.execute("UPDATE categories SET position = ? WHERE id = ?", (float(pos), cid))
        self.p.notify("categories")

    def trash_category(self, cat_id: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE categories SET trashed_at = ? WHERE id = ?", (now_iso(), cat_id))
            for e in self.db.query("SELECT id FROM entries WHERE category_id = ?", (cat_id,)):
                self.p.search.remove("entry", e["id"])
        self.p.notify("categories")
        self.p.notify("trash")

    def restore_category(self, cat_id: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE categories SET trashed_at = NULL WHERE id = ?", (cat_id,))
            for e in self.db.query("SELECT id FROM entries WHERE category_id = ? AND trashed_at IS NULL", (cat_id,)):
                self.reindex(e["id"])
        self.p.notify("categories")
        self.p.notify("trash")

    def delete_category_permanently(self, cat_id: int) -> None:
        with self.db.transaction():
            for e in self.db.query("SELECT id FROM entries WHERE category_id = ?", (cat_id,)):
                self.p.forget_item("entry", e["id"])
            self.db.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
        self.p.notify("categories")
        self.p.notify("trash")

    # ---- registros ----------------------------------------------------------
    @staticmethod
    def _entry(row) -> dict[str, Any]:
        d = dict(row)
        try:
            d["fields"] = json.loads(d.get("fields") or "{}")
        except ValueError:
            d["fields"] = {}
        return d

    def entries(self, category_id: int | None = None, active_only: bool = True,
                book_id: int | None = None) -> list[dict[str, Any]]:
        sql = ("SELECT e.id, e.category_id, e.name, e.aliases, e.summary, e.image_id, e.updated_at, e.tags, "
               "e.fields FROM entries e JOIN categories c ON c.id = e.category_id")
        where, params = [], []
        if active_only:
            where.append("e.trashed_at IS NULL AND c.trashed_at IS NULL")
        if category_id is not None:
            where.append("e.category_id = ?")
            params.append(category_id)
        if book_id is not None:
            where.append("EXISTS (SELECT 1 FROM relations r WHERE r.src_type = 'entry' AND r.src_id = e.id "
                         "AND r.label = ? AND r.dst_type = 'node' AND r.dst_id = ?)")
            params += [ENTRY_BOOK_LABEL, book_id]
        if where:
            sql += " WHERE " + " AND ".join(where)
        rows = self.db.query(sql, params)
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["fields"] = json.loads(d.get("fields") or "{}")
            except ValueError:
                d["fields"] = {}
            out.append(d)
        out.sort(key=lambda e: fold(e["name"]))
        return out

    # ---- livros em que o registro aparece (universo com vários livros) ------
    def books_of(self, entry_id: int) -> list[int]:
        ids = self.p.relations.targets("entry", entry_id, ENTRY_BOOK_LABEL, "node")
        return [i for i in ids if self.p.manuscript.is_active(i)]

    def set_books(self, entry_id: int, book_ids: list[int]) -> None:
        self.p.relations.set_targets("entry", entry_id, ENTRY_BOOK_LABEL, "node", book_ids)
        self.p.notify("entry", id=entry_id, fields={"books"})

    def get(self, entry_id: int) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM entries WHERE id = ?", (entry_id,))
        return self._entry(row) if row else None

    def is_active(self, entry_id: int) -> bool:
        return bool(self.db.scalar("SELECT 1 FROM entries e JOIN categories c ON c.id = e.category_id WHERE e.id = ? "
                                   "AND e.trashed_at IS NULL AND c.trashed_at IS NULL", (entry_id,)))

    def create(self, category_id: int, name: str = "") -> int:
        now = now_iso()
        cat = self.category(category_id)
        if not cat:
            raise ValueError("categoria inexistente")
        name = name.strip() or self._unique_name("Novo registro")
        with self.db.transaction():
            eid = self.db.insert("entries", {"category_id": category_id, "name": name, "created_at": now,
                                             "updated_at": now})
            self.reindex(eid)
        self.p.touch()
        self.p.notify("entries", category_id=category_id)
        return eid

    def _unique_name(self, base: str) -> str:
        names = {fold(e["name"]) for e in self.entries()}
        if fold(base) not in names:
            return base
        n = 2
        while fold(f"{base} {n}") in names:
            n += 1
        return f"{base} {n}"

    def update(self, entry_id: int, **values: Any) -> None:
        clean = {k: v for k, v in values.items()
                 if k in ("name", "aliases", "summary", "fields", "image_id", "tags", "category_id")}
        if "fields" in clean and not isinstance(clean["fields"], str):
            clean["fields"] = json.dumps(clean["fields"], ensure_ascii=False)
        if "name" in clean:
            clean["name"] = (clean["name"] or "").strip() or "Sem nome"
        if not clean:
            return
        clean["updated_at"] = now_iso()
        with self.db.transaction():
            self.db.update("entries", entry_id, clean)
            self.reindex(entry_id)
        self.p.touch()
        self.p.notify("entry", id=entry_id, fields=set(clean))

    def set_field(self, entry_id: int, key: str, value: str) -> None:
        e = self.get(entry_id)
        if not e:
            return
        fields = e["fields"]
        if fields.get(key, "") == value:
            return
        fields[key] = value
        self.update(entry_id, fields=fields)

    def save_content(self, entry_id: int, html: str, plain: str) -> None:
        row = self.db.one("SELECT content FROM entries WHERE id = ?", (entry_id,))
        if not row or row["content"] == html:
            return
        with self.db.transaction():
            self.db.execute("UPDATE entries SET content = ?, plain = ?, updated_at = ? WHERE id = ?",
                            (html, plain, now_iso(), entry_id))
            self.reindex(entry_id)
        self.p.touch()
        self.p.notify("entry", id=entry_id, fields={"content"})

    def reindex(self, entry_id: int) -> None:
        e = self.get(entry_id)
        if not e or not self.is_active(entry_id):
            self.p.search.remove("entry", entry_id)
            return
        cat = self.category(e["category_id"]) or {"fields": []}
        labels = {f["key"]: f["label"] for f in cat["fields"]}
        parts = []
        if e["aliases"]:
            parts.append(e["aliases"])
        if e["summary"]:
            parts.append(e["summary"])
        for k, v in e["fields"].items():
            if v:
                parts.append(f"{labels.get(k, k)}: {v}")
        if e["plain"]:
            parts.append(e["plain"])
        if e["tags"]:
            parts.append(e["tags"])
        self.p.search.index("entry", entry_id, e["name"], "\n".join(parts))

    def trash(self, entry_id: int) -> None:
        e = self.get(entry_id)
        with self.db.transaction():
            self.db.execute("UPDATE entries SET trashed_at = ? WHERE id = ?", (now_iso(), entry_id))
            self.p.search.remove("entry", entry_id)
        self.p.notify("entries", category_id=e["category_id"] if e else None)
        self.p.notify("trash")

    def restore(self, entry_id: int) -> None:
        e = self.get(entry_id)
        if not e:
            return
        with self.db.transaction():
            self.db.execute("UPDATE entries SET trashed_at = NULL WHERE id = ?", (entry_id,))
            cat = self.category(e["category_id"])
            if cat and cat["trashed_at"]:
                self.db.execute("UPDATE categories SET trashed_at = NULL WHERE id = ?", (cat["id"],))
                self.p.notify("categories")
            self.reindex(entry_id)
        self.p.notify("entries", category_id=e["category_id"])
        self.p.notify("trash")

    def delete_permanently(self, entry_id: int) -> None:
        e = self.get(entry_id)
        with self.db.transaction():
            self.p.forget_item("entry", entry_id)
            self.db.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
        self.p.notify("entries", category_id=e["category_id"] if e else None)
        self.p.notify("trash")

    def trashed(self) -> list[dict[str, Any]]:
        out = [dict(r, type="entry") for r in self.db.query(
            "SELECT e.id, e.name AS title, e.trashed_at, c.name AS category FROM entries e "
            "JOIN categories c ON c.id = e.category_id WHERE e.trashed_at IS NOT NULL")]
        out += [dict(r, type="category") for r in self.db.query(
            "SELECT id, name AS title, trashed_at, '' AS category FROM categories WHERE trashed_at IS NOT NULL")]
        return out

    # ---- nomes e links ------------------------------------------------------
    def find_by_name(self, name: str) -> dict[str, Any] | None:
        target = fold(name.strip())
        if not target:
            return None
        for e in self.entries():
            if fold(e["name"]) == target:
                return e
        for e in self.entries():
            aliases = [fold(a.strip()) for a in (e["aliases"] or "").split(",") if a.strip()]
            if target in aliases:
                return e
        return None

    def names(self) -> list[tuple[str, int]]:
        out = []
        for e in self.entries():
            out.append((e["name"], e["id"]))
            for a in (e["aliases"] or "").split(","):
                if a.strip():
                    out.append((a.strip(), e["id"]))
        return out

    def duplicate(self, entry_id: int) -> int:
        e = self.get(entry_id)
        if not e:
            raise ValueError("registro inexistente")
        now = now_iso()
        with self.db.transaction():
            new_id = self.db.insert("entries", {
                "category_id": e["category_id"], "name": e["name"] + " (cópia)", "aliases": "",
                "summary": e["summary"], "fields": json.dumps(e["fields"], ensure_ascii=False),
                "content": e["content"], "plain": e["plain"] or html_to_plain(e["content"]),
                "image_id": e["image_id"], "tags": e["tags"], "created_at": now, "updated_at": now})
            self.reindex(new_id)
        self.p.notify("entries", category_id=e["category_id"])
        return new_id
