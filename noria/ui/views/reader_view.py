"""Modo leitura: o texto com aparência de livro, sumário, navegação e posição de leitura guardada.

``ReaderWidget`` só mostra seções [(chave, título, nível, html)]; quem decide o conteúdo é a vista.
A ``ReaderView`` lê o manuscrito privado; a leitura de edições publicadas reaproveita o mesmo widget.
"""
from __future__ import annotations

import re

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextDocumentFragment
from PySide6.QtWidgets import (QHBoxLayout, QListWidget, QListWidgetItem, QSplitter, QTextBrowser, QVBoxLayout,
                               QWidget)

from ...core.manuscript import DOCUMENT_KINDS
from ..editor.textformat import EditorStyle, apply_style, clean_html
from ..theme import theme
from ..widgets import ElidedLabel, IconButton

LINK_RE = re.compile(r"\[\[([^\[\]\n|]+?)(?:\|([^\[\]\n]+?))?\]\]")


def strip_links(html: str) -> str:
    return LINK_RE.sub(lambda m: (m.group(2) or m.group(1)), html or "")


class ReaderWidget(QWidget):
    """Leitura contínua com sumário lateral. Emite ``positionChanged`` (fração 0–1) ao rolar."""
    positionChanged = Signal(float)
    sectionActivated = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setHandleWidth(1)
        lay.addWidget(self.split)
        self.toc = QListWidget()
        self.toc.setProperty("panel", "side")
        self.toc.setMinimumWidth(160)
        self.toc.itemClicked.connect(self._toc_clicked)
        self.split.addWidget(self.toc)
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.browser.verticalScrollBar().valueChanged.connect(self._scrolled)
        self.split.addWidget(self.browser)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([210, 900])
        self.style_ = EditorStyle()
        self.sections: list[tuple[object, int]] = []  # (chave, posição no documento)
        self._pos_timer = QTimer(self, singleShot=True, interval=600)
        self._pos_timer.timeout.connect(lambda: self.positionChanged.emit(self.fraction()))
        theme.changed.connect(self._paint)

    def set_style(self, st: EditorStyle) -> None:
        self.style_ = st
        self._paint()

    def _paint(self) -> None:
        st = self.style_
        bg = st.bg_color or theme["editor_bg"]
        fg = st.text_color or theme["editor_text"]
        self.browser.setStyleSheet(f"QTextBrowser {{ background: {bg}; color: {fg}; border: none; border-radius: 0; }}")
        self._margins()

    def _margins(self) -> None:
        col = int(self.style_.width * self.style_.zoom / 100)
        side = max(24, (self.browser.width() - col) // 2)
        self.browser.setViewportMargins(side, 0, side, 0)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._margins()

    def set_sections(self, sections: list[tuple[object, str, int, str]]) -> None:
        """sections: [(chave, título, nível 1–3, html)]."""
        doc = QTextDocument(self.browser)
        doc.setDefaultFont(self.style_.font_obj())
        c = QTextCursor(doc)
        self.sections = []
        self.toc.clear()
        first = True
        for key, title, level, html in sections:
            if not first:
                c.insertBlock(QTextBlockFormat(), QTextCharFormat())
            first = False
            start = c.position()
            if title:
                bf = QTextBlockFormat()
                bf.setHeadingLevel(max(1, min(3, level)))
                bf.setAlignment(Qt.AlignmentFlag.AlignHCenter if level == 1 else Qt.AlignmentFlag.AlignLeft)
                c.setBlockFormat(bf)
                cf = QTextCharFormat()
                f = self.style_.font_obj()
                f.setPointSizeF(f.pointSizeF() * {1: 1.8, 2: 1.45, 3: 1.2}.get(level, 1.2))
                cf.setFont(f)
                c.insertText(title, cf)
                c.insertBlock(QTextBlockFormat(), QTextCharFormat())
            body = strip_links(clean_html(html or ""))
            if body.strip():
                c.insertFragment(QTextDocumentFragment.fromHtml(body))
            self.sections.append((key, start))
            if title:
                it = QListWidgetItem(("    " * (level - 1)) + title)
                it.setData(Qt.ItemDataRole.UserRole, len(self.sections) - 1)
                self.toc.addItem(it)
        apply_style(doc, self.style_)
        ff = doc.rootFrame().frameFormat()
        ff.setTopMargin(40)
        ff.setBottomMargin(120)
        doc.rootFrame().setFrameFormat(ff)
        self.browser.setDocument(doc)  # o QTextEdit descarta sozinho o documento anterior (filho dele)
        self.toc.setVisible(self.toc.count() > 1)
        self._margins()

    def _toc_clicked(self, it: QListWidgetItem) -> None:
        i = it.data(Qt.ItemDataRole.UserRole)
        if i is None or i >= len(self.sections):
            return
        self.go_to_position(self.sections[i][1])

    def go_to_position(self, pos: int) -> None:
        c = QTextCursor(self.browser.document())
        c.setPosition(min(pos, self.browser.document().characterCount() - 1))
        self.browser.setTextCursor(c)
        rect = self.browser.cursorRect()
        sb = self.browser.verticalScrollBar()
        sb.setValue(sb.value() + rect.top() - 24)

    def fraction(self) -> float:
        sb = self.browser.verticalScrollBar()
        return sb.value() / sb.maximum() if sb.maximum() > 0 else 0.0

    def set_fraction(self, f: float) -> None:
        sb = self.browser.verticalScrollBar()
        sb.setValue(int(max(0.0, min(1.0, f)) * sb.maximum()))

    def visible_section(self) -> object | None:
        pos = self.browser.cursorForPosition(QPoint(10, 30)).position()
        key = None
        for k, start in self.sections:
            if start <= pos:
                key = k
        return key

    def _scrolled(self, _v: int) -> None:
        self._pos_timer.start()


class ReaderView(QWidget):
    """Leitura do manuscrito privado (livro, parte, capítulo, cena ou rascunho)."""

    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.node_id: int | None = None
        self.zoom = 100
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QWidget()
        head.setObjectName("Header")
        head.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(12, 5, 8, 5)
        b = IconButton("arrow-left", "Voltar (Alt+←)")
        b.clicked.connect(ws.back)
        hl.addWidget(b)
        self.crumbs = ElidedLabel()
        self.crumbs.setProperty("role", "muted")
        hl.addWidget(self.crumbs, 1)
        for icon_name, tip, delta in (("zoom-out", "Letra menor", -10), ("zoom-in", "Letra maior", 10)):
            z = IconButton(icon_name, tip)
            z.clicked.connect(lambda _=False, d=delta: self._zoom(d))
            hl.addWidget(z)
        from PySide6.QtWidgets import QMenu, QToolButton
        aa = QToolButton()
        aa.setText("Aa")
        aa.setToolTip("Tema da página: papel, sépia, noturno ou claro")
        aa.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(aa)
        from ..theme import READING_THEMES
        for key, rt in READING_THEMES.items():
            menu.addAction(rt["label"], lambda k=key: self._reading_theme(k))
        aa.setMenu(menu)
        hl.addWidget(aa)
        self.toc_btn = IconButton("list-tree", "Mostrar/ocultar sumário", checkable=True)
        self.toc_btn.setChecked(True)
        self.toc_btn.toggled.connect(lambda on: self.reader.toc.setVisible(on and self.reader.toc.count() > 1))
        hl.addWidget(self.toc_btn)
        self.edit_btn = IconButton("pen-line", "Escrever neste ponto", text="Escrever")
        self.edit_btn.clicked.connect(self._edit_here)
        hl.addWidget(self.edit_btn)
        lay.addWidget(head)
        self.reader = ReaderWidget(self)
        self.reader.positionChanged.connect(self._save_pos)
        lay.addWidget(self.reader, 1)
        theme.changed.connect(self._retheme_reading)

    def _reading_theme(self, key: str) -> None:
        ap = dict(theme.appearance)
        ap["leitura"] = key
        self.ws.config.set("aparencia", ap)
        theme.configure(ap)

    def load(self, ref, **_kw) -> None:
        self.node_id = int(ref[1])
        node = self.p.manuscript.get(self.node_id)
        if not node:
            return
        st = self.reading_style()
        self.reader.set_style(st)
        self.reader.set_sections(self.sections_for(self.node_id))
        self.crumbs.setText(f"Modo leitura  ›  {node['title']}  ·  texto privado (rascunho atual)")
        pos = (self.p.setting("reading_pos") or {}).get(str(self.node_id))
        QTimer.singleShot(0, self, lambda: self.reader.set_fraction(float(pos or 0)))
        self.reader.browser.setFocus()

    def reading_style(self):
        """Página de livro: tema de leitura (papel, sépia, noturno, claro), fonte e coluna da aparência."""
        st = self.ws.editor_style()
        st.zoom = self.zoom
        rt = theme.reading()
        ap = theme.appearance
        st.font = ap.get("fonte_leitura") or st.font
        st.size = float(ap.get("tamanho_leitura", st.size))
        st.width = int(ap.get("largura_leitura", st.width))
        st.bg_color, st.text_color = rt["page"], rt["text"]
        st.line_height = min(st.line_height, 150)
        st.align = "justify"
        st.page_mode = False
        return st

    def _retheme_reading(self) -> None:
        if self.isVisible() and getattr(self, "node_id", None):
            self.load(("reader", self.node_id))

    def sections_for(self, node_id: int) -> list[tuple[object, str, int, str]]:
        m = self.p.manuscript
        node = m.get(node_id)
        out: list[tuple[object, str, int, str]] = []
        if not node:
            return out
        base_depth = len(m.ancestors(node_id))

        def walk(n: dict) -> None:
            depth = len(m.ancestors(n["id"])) - base_depth
            level = 1 if n["kind"] in ("book", "folder") else min(3, 2 + max(0, depth - 1))
            html = n["content"] if n["kind"] in DOCUMENT_KINDS else ""
            out.append((n["id"], n["title"], level, html))
            for ch in m.children(n["id"]):
                full = m.get(ch["id"])
                if full:
                    walk(full)

        walk(node)
        return out

    def _zoom(self, d: int) -> None:
        self.zoom = max(70, min(200, self.zoom + d))
        if self.node_id is not None:
            f = self.reader.fraction()
            self.load(("reader", self.node_id))
            QTimer.singleShot(0, self, lambda: self.reader.set_fraction(f))

    def _save_pos(self, f: float) -> None:
        if self.node_id is None:
            return
        data = dict(self.p.setting("reading_pos") or {})
        data[str(self.node_id)] = round(f, 4)
        self.p.set_setting("reading_pos", data)

    def _edit_here(self) -> None:
        key = self.reader.visible_section()
        nid = key if isinstance(key, int) else self.node_id
        node = self.p.manuscript.get(nid) if nid else None
        if node and node["kind"] not in DOCUMENT_KINDS:
            kids = [c for c in self.p.manuscript.children(nid) if c["kind"] in DOCUMENT_KINDS]
            nid = kids[0]["id"] if kids else nid
        if nid:
            self.ws.open(("node", nid))
