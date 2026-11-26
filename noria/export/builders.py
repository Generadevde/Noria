"""Monta o documento de exportação a partir do projeto (livros, capítulos, fichas, cronologia)."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextBlockFormat, QTextDocument, QTextListFormat

from ..core.manuscript import KIND_LABELS
from ..core.project import Project
from ..core.text import format_int
from ..core.timeline import format_date
from ..ui.editor.textformat import block_kind, clean_html
from .model import Block, Document, ExportOptions, Run

LINK_RE = re.compile(r"\[\[([^\[\]\n|]+?)(?:\|([^\[\]\n]+?))?\]\]")
ORDERED_STYLES = {QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListLowerAlpha,
                  QTextListFormat.Style.ListUpperAlpha, QTextListFormat.Style.ListLowerRoman,
                  QTextListFormat.Style.ListUpperRoman}


def _strip_links(text: str) -> str:
    """[[Nome]] vira Nome; [[Nome|texto]] vira texto."""
    return LINK_RE.sub(lambda m: (m.group(2) or m.group(1)), text)


def html_to_blocks(html: str, separator: str = "* * *", heading_shift: int = 0) -> list[Block]:
    """Converte o HTML do editor em blocos semânticos."""
    if not html or not html.strip():
        return []
    doc = QTextDocument()
    if "<" in html:
        doc.setHtml(clean_html(html))
    else:
        doc.setPlainText(html)
    out: list[Block] = []
    counters: dict[int, int] = {}
    block = doc.begin()
    prev_kind = "h"
    while block.isValid():
        kind = block_kind(block, separator)
        fmt = block.blockFormat()
        runs: list[Run] = []
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                cf = frag.charFormat()
                txt = frag.text().replace(" ", "\n").replace("￼", "")
                if txt:
                    runs.append(Run(txt, b=cf.fontWeight() >= 600 and not kind.startswith("h"),
                                    i=cf.fontItalic(), u=cf.fontUnderline() and not cf.isAnchor(),
                                    s=cf.fontStrikeOut()))
            it += 1
        # links [[ ]] viram texto normal
        for r in runs:
            if "[[" in r.text or "]]" in r.text:
                r.text = _strip_links(r.text).replace("[[", "").replace("]]", "")
        a = fmt.alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        align = ("center" if a == Qt.AlignmentFlag.AlignHCenter else "right" if a == Qt.AlignmentFlag.AlignRight
                 else "")
        text = "".join(r.text for r in runs)
        if kind == "separator":
            out.append(Block("break", [Run(separator)]))
        elif kind.startswith("h"):
            if text.strip():
                out.append(Block("h", runs, level=min(4, int(kind[1]) + heading_shift), align=align))
        elif kind == "list":
            tl = block.textList()
            lf = tl.format()
            depth = max(1, lf.indent())
            ordered = lf.style() in ORDERED_STYLES
            key = id(tl)
            counters[key] = counters.get(key, 0) + 1
            marker = fmt.marker()
            checked = None
            if marker == QTextBlockFormat.MarkerType.Checked:
                checked = True
            elif marker == QTextBlockFormat.MarkerType.Unchecked:
                checked = False
            out.append(Block("li", runs, level=depth, ordered=ordered, number=counters[key], checked=checked))
        elif kind == "quote":
            if text.strip():
                out.append(Block("quote", runs, align=align))
        else:
            if text.strip():
                out.append(Block("p", runs, align=align, first=prev_kind in ("h", "break")))
            else:
                prev_kind = prev_kind  # parágrafos vazios não contam
                block = block.next()
                continue
        prev_kind = "h" if kind.startswith("h") else ("break" if kind == "separator" else kind)
        block = block.next()
    return out


def _heading(text: str, level: int, toc: bool = True, new_page: bool = False, part: bool = False,
             align: str = "") -> Block:
    return Block("h", [Run(text)], level=level, toc=toc, new_page=new_page, part=part, align=align)


def _para(text: str, italic: bool = False, align: str = "", first: bool = False) -> Block:
    return Block("p", [Run(text, i=italic)], align=align, first=first)


class Builder:
    def __init__(self, project: Project, opts: ExportOptions) -> None:
        self.p = project
        self.o = opts
        self.chapter_no = 0

    # ---- manuscrito -------------------------------------------------------------------
    def _children(self, nid: int) -> list[dict]:
        return [c for c in self.p.manuscript.children(nid) if c["include_export"]]

    def _book_meta(self, book: dict) -> tuple[str, str]:
        props = book.get("props") or {}
        return props.get("subtitle", ""), props.get("author", "") or self.p.setting("author", "")

    def node(self, nid: int) -> Document:
        node = self.p.manuscript.get(nid)
        if node is None:
            raise ValueError("item inexistente")
        kind = node["kind"]
        if kind == "book":
            sub, author = self._book_meta(node)
            doc = Document(node["title"], sub, author, node["synopsis"])
            self._book_body(doc, node, base=1)
        else:
            book = self._book_of(nid)
            author = self._book_meta(book)[1] if book else self.p.setting("author", "")
            doc = Document(node["title"], "", author, node["synopsis"])
            if kind == "part":
                self._part(doc, node, 1)
            elif kind == "chapter":
                self._chapter(doc, node, 1, numbered_index=self._chapter_index(nid))
            else:
                doc.blocks.append(_heading(node["title"], 1))
                doc.blocks += html_to_blocks(node["content"], self.o.separator, heading_shift=1)
            doc.kind = "book"
        self._mark_first(doc)
        return doc

    def _book_of(self, nid: int) -> dict | None:
        for a in self.p.manuscript.ancestors(nid):
            if a["kind"] == "book":
                return self.p.manuscript.get(a["id"])
        return None

    def _chapter_index(self, nid: int) -> int:
        book = self._book_of(nid)
        if not book:
            return 0
        n = 0
        for info in self.p.manuscript.flat("manuscript"):
            if info.kind == "chapter" and self.p.manuscript.is_active(info.id):
                anc = [a["id"] for a in self.p.manuscript.ancestors(info.id)]
                if book["id"] in anc:
                    n += 1
                    if info.id == nid:
                        return n
        return 0

    def _book_body(self, doc: Document, book: dict, base: int) -> None:
        self.chapter_no = 0
        if self.o.include_synopsis and book["synopsis"]:
            doc.blocks.append(_para(book["synopsis"], italic=True))
        for child in self._children(book["id"]):
            full = self.p.manuscript.get(child["id"])
            if child["kind"] == "part":
                self._part(doc, full, base)
            elif child["kind"] == "chapter":
                self._chapter(doc, full, base)

    def _part(self, doc: Document, part: dict, level: int) -> None:
        doc.blocks.append(_heading(part["title"], level, True, True, part=True, align="center"))
        if part["content"]:
            doc.blocks += html_to_blocks(part["content"], self.o.separator, heading_shift=level + 1)
        if self.o.include_synopsis and part["synopsis"]:
            doc.blocks.append(_para(part["synopsis"], italic=True, align="center"))
        for ch in self._children(part["id"]):
            if ch["kind"] == "chapter":
                self._chapter(doc, self.p.manuscript.get(ch["id"]), level + 1)

    def _chapter(self, doc: Document, ch: dict, level: int, numbered_index: int = 0) -> None:
        self.chapter_no += 1
        n = numbered_index or self.chapter_no
        title = ch["title"]
        if self.o.numbered_chapters and not re.match(r"(?i)^cap[ií]tulo\b", title):
            title = f"Capítulo {n}: {title}"
        doc.blocks.append(_heading(title, level, True, self.o.chapter_new_page))
        if self.o.include_synopsis and ch["synopsis"]:
            doc.blocks.append(_para(ch["synopsis"], italic=True))
        body = html_to_blocks(ch["content"], self.o.separator, heading_shift=level)
        doc.blocks += body
        scenes = [self.p.manuscript.get(s["id"]) for s in self._children(ch["id"]) if s["kind"] == "scene"]
        has_text = bool(body)
        for i, sc in enumerate(scenes):
            if self.o.scene_titles:
                doc.blocks.append(_heading(sc["title"], min(4, level + 1), toc=False))
            elif has_text or i > 0:
                doc.blocks.append(Block("break", [Run(self.o.separator)]))
            sb = html_to_blocks(sc["content"], self.o.separator, heading_shift=level + 1)
            doc.blocks += sb
            has_text = has_text or bool(sb)

    def project(self) -> Document:
        info = self.p.info()
        doc = Document(info["name"], info["genre"], self.p.setting("author", ""), info["description"])
        books = [b for b in self.p.manuscript.books() if b["include_export"]]
        for b in books:
            full = self.p.manuscript.get(b["id"])
            sub, _a = self._book_meta(full)
            doc.blocks.append(_heading(full["title"], 1, True, True, part=True, align="center"))
            if sub:
                doc.blocks.append(_para(sub, italic=True, align="center"))
            self._book_body(doc, full, base=2)
        if self.o.appendix_encyclopedia:
            doc.blocks.append(_heading("Enciclopédia do universo", 1, True, True, part=True, align="center"))
            doc.blocks += self.encyclopedia(base=2).blocks
        if self.o.appendix_timeline:
            doc.blocks.append(_heading("Cronologia", 1, True, True, part=True, align="center"))
            doc.blocks += self.timeline(base=2).blocks
        cover = self.p.media.get(info["cover_id"]) if info["cover_id"] else None
        if cover and cover["kind"] == "image":
            doc.cover = str(self.p.media.abs_path(cover))
        self._mark_first(doc)
        return doc

    # ---- enciclopédia --------------------------------------------------------------------
    def entry_blocks(self, eid: int, level: int) -> list[Block]:
        p = self.p
        e = p.encyclopedia.get(eid)
        if not e:
            return []
        cat = p.encyclopedia.category(e["category_id"]) or {"fields": [], "name": ""}
        out = [_heading(e["name"], level, toc=True)]
        img = p.media.get(e["image_id"]) if e["image_id"] else None
        if img and img["kind"] == "image" and not img["trashed_at"]:
            out.append(Block("image", image=str(p.media.abs_path(img)), label=img["title"]))
        meta = [cat["name"]]
        if e["aliases"]:
            meta.append("também: " + e["aliases"])
        out.append(Block("p", [Run(" · ".join(meta), i=True)], first=True))
        if e["summary"]:
            out.append(_para(e["summary"]))
        values = e["fields"] or {}
        for f in cat["fields"]:
            v = (values.get(f["key"]) or "").strip()
            if v:
                out.append(Block("field", [Run(v)], label=f["label"]))
        books = [p.manuscript.get(b)["title"] for b in p.encyclopedia.books_of(eid) if p.manuscript.get(b)]
        if books:
            out.append(Block("field", [Run(", ".join(books))], label="Aparece em"))
        rels = [r for r in p.relations.for_item("entry", eid) if r.label != "aparece no livro"]
        if rels:
            out.append(Block("field", [Run("")], label="Relações"))
            for r in rels:
                txt = f"{r.label} {r.other_title}" if r.outgoing else f"{r.other_title} {r.label}"
                if r.note:
                    txt += f" ({r.note})"
                out.append(Block("li", [Run(txt)], level=1))
        notes = html_to_blocks(e["content"], self.o.separator, heading_shift=level)
        if notes:
            out.append(Block("field", [Run("")], label="Anotações"))
            out += notes
        return out

    def entries(self, entry_ids: list[int], title: str) -> Document:
        doc = Document(title, "", self.p.setting("author", ""), kind="sheet")
        for eid in entry_ids:
            doc.blocks += self.entry_blocks(eid, 1)
        self._mark_first(doc)
        return doc

    def category(self, cid: int) -> Document:
        cat = self.p.encyclopedia.category(cid)
        ids = [e["id"] for e in self.p.encyclopedia.entries(cid)]
        return self.entries(ids, cat["name"] if cat else "Fichas")

    def encyclopedia(self, base: int = 1) -> Document:
        doc = Document(f"{self.p.name} — Enciclopédia", "", self.p.setting("author", ""), kind="sheet")
        for c in self.p.encyclopedia.categories():
            entries = self.p.encyclopedia.entries(c["id"])
            if not entries:
                continue
            doc.blocks.append(_heading(c["name"], base, True, base == 1))
            for e in entries:
                doc.blocks += self.entry_blocks(e["id"], base + 1)
        self._mark_first(doc)
        return doc

    # ---- cronologia ------------------------------------------------------------------------
    def timeline(self, book_id: int | None = None, base: int = 1) -> Document:
        p = self.p
        book = p.manuscript.get(book_id) if book_id else None
        title = f"Cronologia — {book['title']}" if book else f"{p.name} — Cronologia"
        doc = Document(title, "", p.setting("author", ""), kind="sheet")
        for t in p.timeline.timelines():
            events = p.timeline.events([t["id"]], book_id=book_id)
            if not events:
                continue
            doc.blocks.append(_heading(t["name"], base, True, False))
            if t["description"]:
                doc.blocks.append(_para(t["description"], italic=True, first=True))
            current_era = None
            for ev in events:
                era = p.timeline.era_for(ev["year"], t["id"])
                if era and (current_era is None or era["id"] != current_era["id"]):
                    end = "…" if era["end_year"] is None else format_int(era["end_year"])
                    doc.blocks.append(_heading(f"{era['name']} (anos {format_int(era['start_year'])} a {end})",
                                               min(4, base + 1), toc=False))
                current_era = era
                date = format_date(ev["year"], ev["month"], ev["day"], ev["date_label"])
                doc.blocks.append(Block("h", [Run(f"{date} — {ev['title']}")], level=min(4, base + 2)))
                if ev["category"]:
                    doc.blocks.append(Block("p", [Run(ev["category"], i=True)], first=True))
                if ev["description"]:
                    for para in ev["description"].split("\n"):
                        if para.strip():
                            doc.blocks.append(_para(para.strip()))
                names = [p.encyclopedia.get(i)["name"] for i in p.timeline.participants(ev["id"])
                         if p.encyclopedia.get(i)]
                places = [p.encyclopedia.get(i)["name"] for i in p.timeline.places(ev["id"]) if p.encyclopedia.get(i)]
                if names:
                    doc.blocks.append(Block("field", [Run(", ".join(names))], label="Envolvidos"))
                if places:
                    doc.blocks.append(Block("field", [Run(", ".join(places))], label="Locais"))
        self._mark_first(doc)
        return doc

    @staticmethod
    def _mark_first(doc: Document) -> None:
        prev = "h"
        for b in doc.blocks:
            if b.kind == "p" and prev in ("h", "break", "image", "field"):
                b.first = True
            prev = b.kind if b.kind != "spacer" else prev


def build(project: Project, target: tuple, opts: ExportOptions) -> Document:
    """target: ("node", id) | ("project",) | ("entry", id) | ("entries", [ids], título) | ("category", id)
    | ("encyclopedia",) | ("timeline", book_id|None)"""
    b = Builder(project, opts)
    kind = target[0]
    if kind == "node":
        return b.node(target[1])
    if kind == "project":
        return b.project()
    if kind == "entry":
        e = project.encyclopedia.get(target[1])
        return b.entries([target[1]], e["name"] if e else "Ficha")
    if kind == "entries":
        return b.entries(list(target[1]), target[2] if len(target) > 2 else "Fichas")
    if kind == "category":
        return b.category(target[1])
    if kind == "encyclopedia":
        return b.encyclopedia()
    if kind == "timeline":
        return b.timeline(target[1] if len(target) > 1 else None)
    raise ValueError(f"alvo desconhecido: {target}")


def describe(project: Project, target: tuple) -> str:
    kind = target[0]
    if kind == "node":
        n = project.manuscript.get(target[1])
        return f"{KIND_LABELS.get(n['kind'], '')}: {n['title']}" if n else "?"
    return {"project": "Projeto inteiro (todos os livros)", "encyclopedia": "Enciclopédia completa",
            "entry": "Ficha", "category": "Categoria", "timeline": "Cronologia", "entries": "Fichas"}.get(kind, kind)
