"""Pesquisa global: índice próprio, insensível a acentos e maiúsculas."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .text import fold, snippet

if TYPE_CHECKING:
    from .project import Project

KIND_ORDER = ["node", "entry", "note", "event", "media"]
KIND_GROUP_LABELS = {
    "node": "Manuscrito",
    "entry": "Enciclopédia",
    "note": "Notas",
    "event": "Cronologia",
    "media": "Imagens e arquivos",
}


@dataclass
class SearchResult:
    kind: str
    ref_id: int
    title: str
    snippet: str
    highlights: list[tuple[int, int]] = field(default_factory=list)
    title_highlights: list[tuple[int, int]] = field(default_factory=list)
    score: float = 0.0
    matches: int = 0


def parse_query(query: str) -> list[str]:
    terms = []
    for m in re.finditer(r'"([^"]+)"|(\S+)', query or ""):
        t = (m.group(1) or m.group(2) or "").strip()
        if t:
            terms.append(fold(t))
    return terms


def _like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class SearchIndex:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    def index(self, kind: str, ref_id: int, title: str, body: str) -> None:
        title = title or ""
        body = body or ""
        self.db.execute(
            "INSERT INTO search_index (kind, ref_id, title, title_f, body, body_f) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(kind, ref_id) DO UPDATE SET title = excluded.title, title_f = excluded.title_f, "
            "body = excluded.body, body_f = excluded.body_f",
            (kind, ref_id, title, fold(title), body, fold(body)))

    def remove(self, kind: str, ref_id: int) -> None:
        self.db.execute("DELETE FROM search_index WHERE kind = ? AND ref_id = ?", (kind, ref_id))

    def count(self) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM search_index", default=0))

    def search(self, query: str, kinds: set[str] | None = None, limit: int = 300) -> list[SearchResult]:
        terms = parse_query(query)
        if not terms:
            return []
        where = []
        params: list = []
        for t in terms:
            where.append("(title_f LIKE ? ESCAPE '\\' OR body_f LIKE ? ESCAPE '\\')")
            params += [_like(t), _like(t)]
        if kinds:
            where.append("kind IN (%s)" % ",".join("?" * len(kinds)))
            params += sorted(kinds)
        rows = self.db.query(f"SELECT kind, ref_id, title, title_f, body, body_f FROM search_index WHERE "
                             f"{' AND '.join(where)} LIMIT 2000", params)
        results: list[SearchResult] = []
        main = max(terms, key=len)
        for r in rows:
            title_f = r["title_f"]
            body_f = r["body_f"]
            matches = sum(body_f.count(t) for t in terms)
            title_hits = sum(1 for t in terms if t in title_f)
            score = title_hits * 50 + (100 if title_f == " ".join(terms) else 0) + min(matches, 40)
            needle = main if main in body_f else next((t for t in terms if t in body_f), main)
            snip, hl = snippet(r["body"], body_f, needle)
            thl = []
            for t in terms:
                i = title_f.find(t)
                if i >= 0:
                    thl.append((i, i + len(t)))
            results.append(SearchResult(r["kind"], r["ref_id"], r["title"], snip, hl, thl, score, matches))
        results.sort(key=lambda x: (KIND_ORDER.index(x.kind) if x.kind in KIND_ORDER else 9, -x.score,
                                    fold(x.title)))
        return results[:limit]

    def titles(self, query: str, limit: int = 40) -> list[SearchResult]:
        """Busca rápida só por títulos (para o 'Ir para…')."""
        terms = parse_query(query)
        if not terms:
            return []
        where = " AND ".join("title_f LIKE ? ESCAPE '\\'" for _ in terms)
        rows = self.db.query(f"SELECT kind, ref_id, title, title_f FROM search_index WHERE {where} LIMIT 400",
                             [_like(t) for t in terms])
        out = []
        for r in rows:
            tf = r["title_f"]
            score = (100 if tf.startswith(terms[0]) else 0) + (50 if tf == " ".join(terms) else 0) - len(tf) * 0.1
            out.append(SearchResult(r["kind"], r["ref_id"], r["title"], "", [], [], score))
        out.sort(key=lambda x: -x.score)
        return out[:limit]

    def mentions(self, names: list[str], exclude: tuple[str, int] | None = None) -> list[tuple[str, int, str]]:
        """Itens cujo texto contém [[nome]] (referências cruzadas manuais)."""
        found: dict[tuple[str, int], str] = {}
        for name in names:
            name = (name or "").strip()
            if not name:
                continue
            pattern = _like("[[" + fold(name))
            for r in self.db.query("SELECT kind, ref_id, title, body_f FROM search_index WHERE body_f LIKE ? ESCAPE '\\'",
                                   (pattern,)):
                key = (r["kind"], r["ref_id"])
                if exclude and key == exclude:
                    continue
                # confirma o fechamento do link: [[nome]] ou [[nome|texto]]
                bf = r["body_f"]
                needle = "[[" + fold(name)
                i = bf.find(needle)
                ok = False
                while i >= 0:
                    nxt = bf[i + len(needle): i + len(needle) + 2]
                    if nxt.startswith("]]") or nxt.startswith("|"):
                        ok = True
                        break
                    i = bf.find(needle, i + 1)
                if ok:
                    found[key] = r["title"]
        return [(k[0], k[1], t) for k, t in found.items()]

    def rebuild(self) -> int:
        p = self.p
        with self.db.transaction():
            self.db.execute("DELETE FROM search_index")
            for info in p.manuscript.flat():
                p.manuscript.reindex(info.id)
            for e in p.encyclopedia.entries():
                p.encyclopedia.reindex(e["id"])
            for n in p.notes.all_active():
                p.notes.reindex(n["id"])
            for ev in p.timeline.events():
                p.timeline.reindex(ev["id"])
            for m in p.media.list():
                p.media.reindex(m["id"])
        return self.count()
