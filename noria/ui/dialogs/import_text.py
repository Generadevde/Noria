"""Importar textos existentes (.txt, .md, .docx, .odt, .html) como rascunhos, capítulos ou cenas."""
from __future__ import annotations

import html as htmlmod
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtGui import QTextCursor, QTextDocument, QTextDocumentFragment
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QRadioButton, QVBoxLayout)

from ...core.text import html_to_plain
from ..editor.textformat import clean_html, sanitize_document
from ..widgets import button, error, info
from ..widgets.common import exec_dialog

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ODT_TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
ODT_STYLE = "urn:oasis:names:tc:opendocument:xmlns:style:1.0"
ODT_FO = "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"


def _esc(s: str) -> str:
    return htmlmod.escape(s, quote=False)


def txt_to_html(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", text)
    hard_wrapped = len(blocks) > 1 and sum(1 for b in blocks if "\n" in b.strip()) > len(blocks) * 0.5
    paras = []
    if hard_wrapped:
        paras = [" ".join(line.strip() for line in b.split("\n")) for b in blocks]
    else:
        paras = [line for line in text.split("\n")]
    return "".join(f"<p>{_esc(p.strip())}</p>" for p in paras if p.strip())


def docx_to_html(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
        styles = {}
        try:
            sroot = ET.fromstring(z.read("word/styles.xml"))
            for st in sroot.iter(f"{W}style"):
                sid = st.get(f"{W}styleId")
                name = st.find(f"{W}name")
                styles[sid] = (name.get(f"{W}val") if name is not None else sid or "").lower()
        except KeyError:
            pass
    out = []
    body = root.find(f"{W}body")
    for p in body.iter(f"{W}p"):
        ppr = p.find(f"{W}pPr")
        style = ""
        if ppr is not None and ppr.find(f"{W}pStyle") is not None:
            sid = ppr.find(f"{W}pStyle").get(f"{W}val")
            style = styles.get(sid, sid or "").lower()
        runs = []
        for r in p.iter(f"{W}r"):
            rpr = r.find(f"{W}rPr")
            text = "".join((t.text or "") if t.tag == f"{W}t" else ("\t" if t.tag == f"{W}tab" else "\n")
                           for t in r if t.tag in (f"{W}t", f"{W}tab", f"{W}br"))
            if not text:
                continue
            s = _esc(text).replace("\n", "<br/>")

            def on(tag: str) -> bool:
                el = rpr.find(f"{W}{tag}") if rpr is not None else None
                return el is not None and el.get(f"{W}val", "true") not in ("0", "false", "none")

            if on("b"):
                s = f"<b>{s}</b>"
            if on("i"):
                s = f"<i>{s}</i>"
            if on("u"):
                s = f"<u>{s}</u>"
            if on("strike"):
                s = f"<s>{s}</s>"
            runs.append(s)
        content = "".join(runs)
        m = re.search(r"(heading|título|titulo)\s*(\d)", style)
        if m and content.strip():
            lvl = min(3, int(m.group(2)))
            out.append(f"<h{lvl}>{content}</h{lvl}>")
        elif style in ("title", "título"):
            out.append(f"<h1>{content}</h1>")
        elif "quote" in style or "citação" in style:
            out.append(f"<blockquote>{content}</blockquote>")
        elif ppr is not None and ppr.find(f"{W}numPr") is not None:
            out.append(f"<ul><li>{content}</li></ul>")
        else:
            jc = ppr.find(f"{W}jc").get(f"{W}val") if ppr is not None and ppr.find(f"{W}jc") is not None else ""
            align = ' align="center"' if jc == "center" else (' align="right"' if jc == "right" else "")
            out.append(f"<p{align}>{content}</p>")
    return "".join(out)


def odt_to_html(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("content.xml"))
    t = f"{{{ODT_TEXT}}}"
    st = f"{{{ODT_STYLE}}}"
    fo = f"{{{ODT_FO}}}"
    bold, italic, under = set(), set(), set()
    for s in root.iter(f"{st}style"):
        name = s.get(f"{st}name")
        props = s.find(f"{st}text-properties")
        if props is None:
            continue
        if props.get(f"{fo}font-weight") == "bold":
            bold.add(name)
        if props.get(f"{fo}font-style") == "italic":
            italic.add(name)
        if props.get(f"{st}text-underline-style") not in (None, "none"):
            under.add(name)

    def inline(el) -> str:
        parts = [_esc(el.text or "")]
        for ch in el:
            tag = ch.tag
            if tag == f"{t}span":
                s = inline(ch)
                sname = ch.get(f"{t}style-name")
                if sname in bold:
                    s = f"<b>{s}</b>"
                if sname in italic:
                    s = f"<i>{s}</i>"
                if sname in under:
                    s = f"<u>{s}</u>"
                parts.append(s)
            elif tag == f"{t}s":
                parts.append(" " * int(ch.get(f"{t}c", "1")))
            elif tag == f"{t}tab":
                parts.append("\t")
            elif tag == f"{t}line-break":
                parts.append("<br/>")
            else:
                parts.append(inline(ch))
            parts.append(_esc(ch.tail or ""))
        return "".join(parts)

    out = []
    body = root.find("{urn:oasis:names:tc:opendocument:xmlns:office:1.0}body")
    for el in body.iter():
        if el.tag == f"{t}h":
            lvl = min(3, int(el.get(f"{t}outline-level", "1")))
            out.append(f"<h{lvl}>{inline(el)}</h{lvl}>")
        elif el.tag == f"{t}p":
            out.append(f"<p>{inline(el)}</p>")
    return "".join(out)


def file_to_document(path: Path) -> QTextDocument:
    ext = path.suffix.lower()
    doc = QTextDocument()
    if ext in (".md", ".markdown"):
        doc.setMarkdown(path.read_text(encoding="utf-8", errors="replace"))
    elif ext in (".html", ".htm"):
        doc.setHtml(path.read_text(encoding="utf-8", errors="replace"))
    elif ext == ".docx":
        doc.setHtml(docx_to_html(path))
    elif ext == ".odt":
        doc.setHtml(odt_to_html(path))
    else:
        raw = path.read_bytes()
        for enc in ("utf-8", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        doc.setHtml(txt_to_html(text))
    return sanitize_document(doc)


def split_document(doc: QTextDocument, fallback_title: str) -> list[tuple[str, str]]:
    """Divide pelo nível de título mais alto presente. Devolve [(título, html)]."""
    levels = []
    b = doc.begin()
    while b.isValid():
        lv = b.blockFormat().headingLevel()
        if lv:
            levels.append(lv)
        b = b.next()
    if not levels:
        return [(fallback_title, clean_html(doc.toHtml()))]
    top = min(levels)
    segments: list[tuple[str, int, int]] = []
    b = doc.begin()
    current_title, start = None, 0
    while b.isValid():
        if b.blockFormat().headingLevel() == top and b.text().strip():
            if current_title is not None or b.position() > 0:
                segments.append((current_title or fallback_title, start, b.position()))
            current_title = b.text().strip()
            start = b.position() + b.length()
        b = b.next()
    segments.append((current_title or fallback_title, start, doc.characterCount() - 1))
    out = []
    for title, s, e in segments:
        if e <= s:
            out.append((title, ""))
            continue
        c = QTextCursor(doc)
        c.setPosition(s)
        c.setPosition(max(s, e - 1) if e > s else s, QTextCursor.MoveMode.KeepAnchor)
        frag = QTextDocumentFragment(c)
        sub = QTextDocument()
        QTextCursor(sub).insertFragment(frag)
        html = clean_html(sub.toHtml()) if sub.toPlainText().strip() else ""
        out.append((title, html))
    return [(t, h) for t, h in out if h or t != fallback_title]


class ImportDialog(QDialog):
    def __init__(self, parent, ws, files: list[str]) -> None:
        super().__init__(parent)
        self.ws = ws
        self.files = files
        self.setWindowTitle("Importar texto")
        self.setMinimumWidth(500)
        lay = QVBoxLayout(self)
        h = QLabel(f"Importar {len(files)} arquivo(s)")
        h.setProperty("role", "h2")
        lay.addWidget(h)
        names = QLabel(", ".join(Path(f).name for f in files[:6]) + ("…" if len(files) > 6 else ""))
        names.setProperty("role", "muted")
        names.setWordWrap(True)
        lay.addWidget(names)
        self.group = QButtonGroup(self)
        self.r_draft = QRadioButton("Como rascunhos (em “Rascunhos e textos”)")
        self.r_chapter = QRadioButton("Como capítulos do livro:")
        self.r_scene = QRadioButton("Como cenas do capítulo:")
        for r in (self.r_draft, self.r_chapter, self.r_scene):
            self.group.addButton(r)
        self.r_draft.setChecked(True)
        lay.addWidget(self.r_draft)
        lay.addWidget(self.r_chapter)
        self.book = QComboBox()
        for b in ws.project.manuscript.books():
            self.book.addItem(b["title"], b["id"])
        lay.addWidget(self.book)
        lay.addWidget(self.r_scene)
        self.chapter = QComboBox()
        for info_ in ws.project.manuscript.flat("manuscript"):
            if info_.kind == "chapter":
                self.chapter.addItem(info_.title, info_.id)
        lay.addWidget(self.chapter)
        self.r_chapter.setEnabled(self.book.count() > 0)
        self.r_scene.setEnabled(self.chapter.count() > 0)
        self.split = QCheckBox("Dividir pelos títulos (cada título principal do arquivo vira um item)")
        self.split.setChecked(True)
        lay.addWidget(self.split)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Cancelar", "ghost", slot=self.reject))
        row.addWidget(button("Importar", "primary", "file-up", self.accept))
        lay.addLayout(row)

    def target(self) -> tuple[str, int | None]:
        if self.r_chapter.isChecked():
            return "chapter", self.book.currentData()
        if self.r_scene.isChecked():
            return "scene", self.chapter.currentData()
        return "draft", None


def import_text_files(parent, ws) -> None:
    files, _ = QFileDialog.getOpenFileNames(parent, "Importar texto", str(Path.home()),
                                            "Textos (*.txt *.md *.markdown *.docx *.odt *.html *.htm);;"
                                            "Todos os arquivos (*)")
    if not files:
        return
    dlg = ImportDialog(parent, ws, files)
    if not exec_dialog(dlg):
        return
    kind, parent_id = dlg.target()
    m = ws.project.manuscript
    created = []
    for f in files:
        path = Path(f)
        try:
            doc = file_to_document(path)
        except Exception as exc:
            error(parent, "Falha ao importar", f"{path.name}: {exc}")
            continue
        parts = split_document(doc, path.stem) if dlg.split.isChecked() else \
            [(path.stem, clean_html(doc.toHtml()))]
        for title, html in parts:
            nid = m.create(kind, parent_id, title, content=html, plain=html_to_plain(html))
            created.append(nid)
    if created:
        ws.open(("node", created[0]))
        info(parent, "Importação concluída", f"{len(created)} texto(s) importado(s).")
