"""Editor de texto rico do NÓRIA."""
from __future__ import annotations

import re
from typing import Callable

from PySide6.QtCore import QMimeData, QPoint, QRect, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QKeyEvent, QPainter, QPen, QSyntaxHighlighter, QTextBlockFormat,
                           QTextCharFormat, QTextCursor, QTextDocument, QTextFormat, QTextListFormat)
from PySide6.QtWidgets import QCompleter, QFrame, QTextEdit, QWidget

from ..theme import theme
from .textformat import (QUOTE_MARGIN, EditorStyle, apply_style, block_kind, clean_html, heading_char_format,
                         is_quote, restyle_blocks, sanitize_document)

LINK_RE = re.compile(r"\[\[([^\[\]\n|]+?)(?:\|([^\[\]\n]+?))?\]\]")
OPEN_LINK_RE = re.compile(r"\[\[([^\[\]\n|]*)$")
Marker = QTextBlockFormat.MarkerType


class LinkHighlighter(QSyntaxHighlighter):
    """Destaca [[referências]] a registros da enciclopédia."""

    def __init__(self, doc: QTextDocument, resolver: Callable[[str], bool] | None = None) -> None:
        super().__init__(doc)
        self.resolver = resolver

    def highlightBlock(self, text: str) -> None:  # noqa: N802
        from ...services import spell
        chk = spell.active()
        if chk is not None and text.strip():
            bad = QTextCharFormat()
            bad.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
            bad.setUnderlineColor(theme.color("danger"))
            for a, b, _w in chk.misspelled(text):
                if "[[" in text and any(m.start() <= a < m.end() for m in LINK_RE.finditer(text)):
                    continue
                self.setFormat(a, b - a, bad)
        if "[[" not in text:
            return
        ok = QTextCharFormat()
        ok.setForeground(theme.color("link"))
        ok.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DotLine)
        ok.setUnderlineColor(theme.color("link"))
        missing = QTextCharFormat()
        missing.setForeground(theme.color("muted"))
        missing.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DashUnderline)
        missing.setUnderlineColor(theme.color("danger"))
        bracket = QTextCharFormat()
        bracket.setForeground(theme.color("faint"))
        for m in LINK_RE.finditer(text):
            exists = self.resolver(m.group(1)) if self.resolver else True
            self.setFormat(m.start(), m.end() - m.start(), ok if exists else missing)
            self.setFormat(m.start(), 2, bracket)
            self.setFormat(m.end() - 2, 2, bracket)


def make_document(html: str, style: EditorStyle, parent=None,
                  resolver: Callable[[str], bool] | None = None) -> QTextDocument:
    doc = QTextDocument(parent)
    doc.setUndoRedoEnabled(False)
    doc.setDefaultFont(style.font_obj())
    if html and "<" in html:
        doc.setHtml(clean_html(html))
    elif html:
        doc.setPlainText(html)
    apply_style(doc, style)
    doc.setUndoRedoEnabled(True)
    doc.setModified(False)
    doc._noria_highlighter = LinkHighlighter(doc, resolver)  # type: ignore[attr-defined]
    return doc


def document_html(doc: QTextDocument) -> str:
    return clean_html(doc.toHtml())


def document_plain(doc: QTextDocument) -> str:
    return doc.toPlainText().replace(" ", "\n").replace(" ", "\n").replace("￼", "")


class RichEdit(QTextEdit):
    contentEdited = Signal()
    formatChanged = Signal()
    linkActivated = Signal(str)
    zoomRequested = Signal(int)

    def __init__(self, parent: QWidget | None = None, mode: str = "manuscript") -> None:
        super().__init__(parent)
        self.mode = mode  # manuscript | notes | auto
        self.setObjectName("Editor" if mode == "manuscript" else "")
        if mode != "manuscript":
            self.setProperty("kind", "notes")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAcceptRichText(True)
        self.setTabChangesFocus(False)
        self.setCursorWidth(2)
        self.st = EditorStyle()
        self.typewriter = False
        self.smart_dashes = True
        self.smart_quotes = True
        self._loading = False
        self._plain_paste = False
        self.link_resolver: Callable[[str], bool] | None = None
        self.textChanged.connect(self._on_text_changed)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self.currentCharFormatChanged.connect(lambda _f: self.formatChanged.emit())
        self.setMouseTracking(True)
        self._completer = QCompleter(self)
        self._completer.setWidget(self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._completer.activated.connect(self._insert_completion)
        self._names_model = QStringListModel(self)
        self._completer.setModel(self._names_model)
        self.names_provider: Callable[[], list[str]] | None = None
        self._placeholder = ""
        theme.changed.connect(self._theme_changed)
        if mode == "auto":
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.document().documentLayout().documentSizeChanged.connect(self._fit_height)
        self._apply_colors()

    # ---- documento ----------------------------------------------------------
    def set_style(self, st: EditorStyle) -> None:
        self.st = st
        self._apply_colors()
        self._update_margins()

    def set_doc(self, doc: QTextDocument) -> None:
        self._loading = True
        self.setDocument(doc)
        self._loading = False
        if self.mode == "auto":
            doc.documentLayout().documentSizeChanged.connect(self._fit_height)
            self._fit_height()
        self._update_margins()
        self.formatChanged.emit()

    def html(self) -> str:
        return document_html(self.document())

    def plain(self) -> str:
        return document_plain(self.document())

    def _on_text_changed(self) -> None:
        # só conta como edição o que altera o documento de verdade (o realce de [[links]] não conta)
        if not self._loading and self.document().isModified():
            self.contentEdited.emit()

    def _theme_changed(self) -> None:
        self._apply_colors()
        self.rehighlight()
        self.viewport().update()

    def rehighlight(self) -> None:
        """Redesenha os [[links]] sem marcar o texto como alterado."""
        hl = getattr(self.document(), "_noria_highlighter", None)
        if hl is None:
            return
        doc = self.document()
        was, modified = self._loading, doc.isModified()
        self._loading = True
        try:
            hl.rehighlight()
        finally:
            doc.setModified(modified)
            self._loading = was

    def _apply_colors(self) -> None:
        if self.mode != "manuscript":
            return
        bg = self.st.bg_color or theme["editor_bg"]
        fg = self.st.text_color or theme["editor_text"]
        if self.st.page_mode:
            outer = QColor(bg).darker(118) if QColor(bg).lightness() > 128 else QColor(bg).darker(135)
            self.setStyleSheet(f"QTextEdit#Editor {{ background: {outer.name()}; color: {fg}; }}")
            self.viewport().setStyleSheet(f"background: {bg};")
        else:
            self.setStyleSheet(f"QTextEdit#Editor {{ background: {bg}; color: {fg}; }}")
            self.viewport().setStyleSheet(f"background: {bg};")

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._update_margins()

    def _update_margins(self) -> None:
        if self.mode == "manuscript":
            sb = self.verticalScrollBar().sizeHint().width() if self.verticalScrollBar().isVisible() else 0
            avail = self.width() - sb
            col = int(self.st.width * self.st.zoom / 100)
            side = max(self.st.margin_side, (avail - col) // 2)
            if self.st.page_mode:
                side = max(16, side)
            top = self.st.margin_top
            vm = self.viewportMargins()
            if vm.left() != side or vm.right() != side or vm.top() != (12 if self.st.page_mode else 0):
                self.setViewportMargins(side, 12 if self.st.page_mode else 0, side, 0)
            doc = self.document()
            pad = 24 if self.st.page_mode else 0
            bottom = max(top, int(self.viewport().height() * 0.5)) if self.typewriter else max(top, 80)
            ff = doc.rootFrame().frameFormat()
            if (ff.topMargin(), ff.bottomMargin(), ff.leftMargin(), ff.rightMargin()) != (top, bottom, pad, pad):
                ff.setTopMargin(top)
                ff.setBottomMargin(bottom)
                ff.setLeftMargin(pad)
                ff.setRightMargin(pad)
                was = self._loading
                self._loading = True
                modified = doc.isModified()
                undo = doc.isUndoRedoEnabled()
                doc.setUndoRedoEnabled(False)
                doc.rootFrame().setFrameFormat(ff)
                doc.setUndoRedoEnabled(undo)
                doc.setModified(modified)
                self._loading = was
        elif self.document().documentMargin() != 8:
            doc = self.document()
            was, modified = self._loading, doc.isModified()
            self._loading = True
            doc.setDocumentMargin(8)
            doc.setModified(modified)
            self._loading = was

    def _fit_height(self, *_a) -> None:
        if self.mode != "auto":
            return
        h = int(self.document().size().height()) + 14
        self.setFixedHeight(max(110, h))

    # ---- cursor, máquina de escrever -----------------------------------------
    def _on_cursor_moved(self) -> None:
        self.formatChanged.emit()
        if self.typewriter and self.mode == "manuscript":
            QTimer.singleShot(0, self, self.center_cursor)

    def center_cursor(self) -> None:
        r = self.cursorRect()
        sb = self.verticalScrollBar()
        delta = r.center().y() - self.viewport().height() // 2
        if abs(delta) > 2:
            sb.setValue(sb.value() + delta)

    # ---- teclado ------------------------------------------------------------
    def keyPressEvent(self, e: QKeyEvent) -> None:  # noqa: N802
        if self._completer.popup().isVisible() and e.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Tab,
                                                               Qt.Key.Key_Escape, Qt.Key.Key_Up, Qt.Key.Key_Down):
            e.ignore()
            return
        key = e.key()
        mods = e.modifiers()
        if key == Qt.Key.Key_V and mods == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            self.paste_plain()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (mods & Qt.KeyboardModifier.ShiftModifier):
            if self._handle_enter():
                return
        if key == Qt.Key.Key_Tab and self.textCursor().currentList() is not None:
            self.change_indent(+1)
            return
        if key == Qt.Key.Key_Backtab and self.textCursor().currentList() is not None:
            self.change_indent(-1)
            return
        if key == Qt.Key.Key_Backspace and not self.textCursor().hasSelection():
            c = self.textCursor()
            if c.atBlockStart() and c.currentList() is not None:
                self._remove_from_list(c)
                return
        text = e.text()
        if text and not (mods & Qt.KeyboardModifier.ControlModifier):
            if self._smart_text(text):
                return
        super().keyPressEvent(e)
        if text in ("[",) or (self._completer.popup().isVisible() and text):
            self._maybe_complete()
        elif key == Qt.Key.Key_Backspace and self._completer.popup().isVisible():
            self._maybe_complete()

    def _smart_text(self, text: str) -> bool:
        c = self.textCursor()
        if c.hasSelection():
            return False
        before = c.block().text()[: c.positionInBlock()]
        if self.smart_dashes and text == "-" and before.endswith("-"):
            c.beginEditBlock()
            c.deletePreviousChar()
            c.insertText("—")
            c.endEditBlock()
            self.setTextCursor(c)
            return True
        if self.smart_quotes and text in ('"', "'"):
            prev = before[-1:] if before else ""
            opening = (not prev) or prev.isspace() or prev in "([{—–-“‘«"
            if text == '"':
                ch = "“" if opening else "”"
            else:
                ch = "‘" if opening else "’"
            c.insertText(ch)
            self.setTextCursor(c)
            return True
        return False

    def _handle_enter(self) -> bool:
        c = self.textCursor()
        block = c.block()
        kind = block_kind(block, self.st.separator)
        if kind == "list" and not block.text().strip():
            self._remove_from_list(c)
            return True
        if kind in ("h1", "h2", "h3", "separator", "quote") and c.atBlockEnd() and not c.hasSelection():
            c.beginEditBlock()
            bf = QTextBlockFormat()
            cf = QTextCharFormat()
            c.insertBlock(bf, cf)
            if kind == "quote":
                f = c.blockFormat()
                f.setLeftMargin(QUOTE_MARGIN)
                f.setRightMargin(QUOTE_MARGIN)
                c.setBlockFormat(f)
            restyle_blocks(self.document(), self.st, c.position(), c.position(), QTextCursor(self.document()))
            c.endEditBlock()
            self.setTextCursor(c)
            self.setCurrentCharFormat(QTextCharFormat())
            return True
        if kind == "list" and block.blockFormat().marker() == Marker.Checked:
            super().keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier,
                                            "\r"))
            c = self.textCursor()
            f = c.blockFormat()
            f.setMarker(Marker.Unchecked)
            c.setBlockFormat(f)
            return True
        return False

    def _remove_from_list(self, c: QTextCursor) -> None:
        lst = c.currentList()
        if lst is None:
            return
        c.beginEditBlock()
        lst.remove(c.block())
        f = c.blockFormat()
        f.setIndent(0)
        f.setMarker(Marker.NoMarker)
        c.setBlockFormat(f)
        restyle_blocks(self.document(), self.st, c.position(), c.position(), QTextCursor(self.document()))
        c.endEditBlock()

    # ---- colar --------------------------------------------------------------
    def paste_plain(self) -> None:
        self._plain_paste = True
        try:
            self.paste()
        finally:
            self._plain_paste = False

    def canInsertFromMimeData(self, source: QMimeData) -> bool:  # noqa: N802
        return source.hasText() or source.hasHtml()

    def insertFromMimeData(self, source: QMimeData) -> None:  # noqa: N802
        c = self.textCursor()
        c.beginEditBlock()
        start = c.selectionStart()
        if self._plain_paste or not source.hasHtml():
            text = source.text().replace("\r\n", "\n").replace("\r", "\n")
            c.insertText(text)
        else:
            tmp = QTextDocument()
            tmp.setHtml(source.html())
            clean = sanitize_document(tmp, self.st.separator)
            from PySide6.QtGui import QTextDocumentFragment
            c.insertFragment(QTextDocumentFragment(clean))
        end = c.position()
        restyle_blocks(self.document(), self.st, start, end, QTextCursor(self.document()))
        c.endEditBlock()
        self.setTextCursor(c)
        self.ensureCursorVisible()

    def createMimeDataFromSelection(self) -> QMimeData:  # noqa: N802
        md = super().createMimeDataFromSelection()
        # ao copiar, entrega HTML limpo (sem fontes da tela) para outros programas
        if md.hasHtml():
            md.setHtml(clean_html(md.html()))
        return md

    # ---- mouse: listas de tarefas e links -------------------------------------
    def _link_at(self, pos: QPoint) -> str | None:
        c = self.cursorForPosition(pos)
        block = c.block()
        col = c.positionInBlock()
        for m in LINK_RE.finditer(block.text()):
            if m.start() <= col <= m.end():
                return m.group(1).strip()
        return None

    def word_at(self, pos) -> tuple[str, int, int, object]:
        """Palavra sob o ponto (texto, início e fim no bloco, bloco)."""
        from ...services.spell import WORD_RE
        cur = self.cursorForPosition(pos)
        block = cur.block()
        col = cur.positionInBlock()
        for m in WORD_RE.finditer(block.text()):
            if m.start() <= col <= m.end():
                return m.group(0), m.start(), m.end(), block
        return "", -1, -1, block

    def contextMenuEvent(self, e) -> None:  # noqa: N802
        """Menu do botão direito com sugestões de ortografia no topo (quando a palavra não está no dicionário)."""
        from PySide6.QtGui import QAction, QTextCursor
        from ...services import spell
        menu = self.createStandardContextMenu(e.pos())
        chk = spell.active()
        word, a, b, block = self.word_at(e.pos())
        if chk is not None and word and not chk.check(word):
            first = menu.actions()[0] if menu.actions() else None
            sugs = chk.suggest(word)

            def replace(new: str, a=a, b=b, block=block) -> None:
                c = QTextCursor(block)
                c.setPosition(block.position() + a)
                c.setPosition(block.position() + b, QTextCursor.MoveMode.KeepAnchor)
                c.insertText(new)

            def rehl() -> None:
                hl = getattr(self.document(), "_noria_highlighter", None)
                if hl is not None:
                    hl.rehighlight()
            acts = []
            for sg in sugs[:7]:
                act = QAction(sg, menu)
                f = act.font()
                f.setBold(True)
                act.setFont(f)
                act.triggered.connect(lambda _=False, sg=sg: replace(sg))
                acts.append(act)
            if not acts:
                none = QAction("Sem sugestões", menu)
                none.setEnabled(False)
                acts.append(none)
            add = QAction(f"Adicionar “{word}” ao dicionário", menu)
            add.triggered.connect(lambda: (chk.add_personal(word), rehl()))
            ign = QAction("Ignorar nesta sessão", menu)
            ign.triggered.connect(lambda: (chk.ignore(word), rehl()))
            acts += [add, ign]
            for act in acts:
                menu.insertAction(first, act)
            menu.insertSeparator(first)
        menu.exec(e.globalPos())
        menu.deleteLater()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        pos = e.position().toPoint()
        if e.button() == Qt.MouseButton.LeftButton:
            if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                name = self._link_at(pos)
                if name:
                    self.linkActivated.emit(name)
                    return
            if self._toggle_checkbox_at(pos):
                return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        super().mouseMoveEvent(e)
        pos = e.position().toPoint()
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier and self._link_at(pos):
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        elif self._checkbox_hit(pos) is not None:
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)

    def _checkbox_hit(self, pos: QPoint):
        c = self.cursorForPosition(pos)
        block = c.block()
        marker = block.blockFormat().marker()
        if marker == Marker.NoMarker or block.textList() is None:
            return None
        start = QTextCursor(block)
        r = self.cursorRect(start)
        if r.left() - 26 <= pos.x() <= r.left() + 2 and r.top() - 3 <= pos.y() <= r.bottom() + 3:
            return block
        return None

    def _toggle_checkbox_at(self, pos: QPoint) -> bool:
        block = self._checkbox_hit(pos)
        if block is None:
            return False
        c = QTextCursor(block)
        f = block.blockFormat()
        f.setMarker(Marker.Unchecked if f.marker() == Marker.Checked else Marker.Checked)
        c.setBlockFormat(f)
        return True

    # ---- completar [[links]] ---------------------------------------------------
    def _maybe_complete(self) -> None:
        if not self.names_provider:
            return
        c = self.textCursor()
        before = c.block().text()[: c.positionInBlock()]
        m = OPEN_LINK_RE.search(before)
        if not m:
            self._completer.popup().hide()
            return
        prefix = m.group(1)
        names = self.names_provider()
        if not names:
            return
        if self._names_model.stringList() != names:
            self._names_model.setStringList(names)
        self._completer.setCompletionPrefix(prefix)
        if self._completer.completionCount() == 0:
            self._completer.popup().hide()
            return
        rect = self.cursorRect()
        rect.setWidth(260)
        self._completer.complete(rect)

    def _insert_completion(self, name: str) -> None:
        c = self.textCursor()
        before = c.block().text()[: c.positionInBlock()]
        m = OPEN_LINK_RE.search(before)
        if not m:
            return
        c.beginEditBlock()
        c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(m.group(1)))
        after = c.block().text()[c.positionInBlock() + len(m.group(1)):]
        c.insertText(name + ("" if after.startswith("]]") else "]]"))
        c.endEditBlock()
        self.setTextCursor(c)

    # ---- pintura: texto de apoio e barra das citações ------------------------------
    def setPlaceholderText(self, text: str) -> None:  # noqa: N802
        # desenhado por nós, alinhado ao início real do texto (com recuo e margens)
        self._placeholder = text
        self.viewport().update()

    def placeholderText(self) -> str:  # noqa: N802
        return self._placeholder

    def paintEvent(self, e) -> None:  # noqa: N802
        super().paintEvent(e)
        doc = self.document()
        if self._placeholder and doc.isEmpty() and not self.isReadOnly():
            p0 = QPainter(self.viewport())
            col = QColor(self.st.text_color or theme["editor_text"]) if self.mode == "manuscript" else \
                theme.color("text")
            col.setAlphaF(0.38)
            p0.setPen(col)
            f = QFont(doc.defaultFont())
            f.setItalic(True)
            p0.setFont(f)
            r = self.cursorRect(QTextCursor(doc))
            p0.drawText(QRect(r.left() + 3, r.top(), self.viewport().width() - r.left() - 8, r.height() + 40),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                        self._placeholder)
            p0.end()
        layout = doc.documentLayout()
        p = None
        top_block = self.cursorForPosition(QPoint(0, 0)).block()
        off_y = self.verticalScrollBar().value()
        off_x = self.horizontalScrollBar().value()
        h = self.viewport().height()
        block = top_block
        n = 0
        while block.isValid() and n < 400:
            n += 1
            r = layout.blockBoundingRect(block)
            if r.top() - off_y > h:
                break
            fmt = block.blockFormat()
            if is_quote(fmt) and block.textList() is None:
                if p is None:
                    p = QPainter(self.viewport())
                    p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    col = theme.color("accent")
                    col.setAlphaF(0.55)
                    p.setPen(QPen(col, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                x = r.left() + fmt.leftMargin() - 14 - off_x
                y1 = r.top() - off_y + fmt.topMargin() + 2
                y2 = r.bottom() - off_y - fmt.bottomMargin() - 2
                p.drawLine(QPoint(int(x), int(y1)), QPoint(int(x), int(y2)))
            block = block.next()
        if p is not None:
            p.end()

    # ---- comandos de formatação ---------------------------------------------
    def _selected_blocks(self, c: QTextCursor | None = None):
        c = c or self.textCursor()
        doc = self.document()
        start = doc.findBlock(c.selectionStart())
        end = doc.findBlock(c.selectionEnd())
        b = start
        while b.isValid():
            yield b
            if b == end:
                break
            b = b.next()

    def toggle_bold(self) -> None:
        cf = QTextCharFormat()
        cf.setFontWeight(QFont.Weight.Normal if self.currentCharFormat().fontWeight() >= 600 else QFont.Weight.Bold)
        self.mergeCurrentCharFormat(cf)

    def toggle_italic(self) -> None:
        cf = QTextCharFormat()
        cf.setFontItalic(not self.currentCharFormat().fontItalic())
        self.mergeCurrentCharFormat(cf)

    def toggle_underline(self) -> None:
        cf = QTextCharFormat()
        cf.setFontUnderline(not self.currentCharFormat().fontUnderline())
        self.mergeCurrentCharFormat(cf)

    def toggle_strike(self) -> None:
        cf = QTextCharFormat()
        cf.setFontStrikeOut(not self.currentCharFormat().fontStrikeOut())
        self.mergeCurrentCharFormat(cf)

    def set_block_type(self, kind: str) -> None:
        """kind: p | h1 | h2 | h3 | quote"""
        c = self.textCursor()
        c.beginEditBlock()
        blocks = list(self._selected_blocks(c))
        for block in blocks:
            old = block_kind(block, self.st.separator)
            bc = QTextCursor(block)
            lst = block.textList()
            if lst is not None and kind != "p":
                lst.remove(block)
            f = QTextBlockFormat(block.blockFormat())
            if lst is not None and kind != "p":
                f.setIndent(0)
            level = int(kind[1]) if kind.startswith("h") else 0
            f.setHeadingLevel(level)
            if kind == "quote":
                f.setLeftMargin(QUOTE_MARGIN)
                f.setRightMargin(QUOTE_MARGIN)
            else:
                f.setLeftMargin(0)
                f.setRightMargin(0)
            bc.setBlockFormat(f)
            # formatação de caracteres do bloco inteiro
            self._strip_char_props(block, [QTextFormat.Property.FontSizeAdjustment] +
                                   ([QTextFormat.Property.FontWeight] if old.startswith("h") else []))
            if level:
                bc.movePosition(QTextCursor.MoveOperation.StartOfBlock)
                bc.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                bc.mergeCharFormat(heading_char_format(level))
        if blocks:
            restyle_blocks(self.document(), self.st, blocks[0].position(), blocks[-1].position(),
                           QTextCursor(self.document()))
        c.endEditBlock()
        cf = QTextCharFormat()
        if kind.startswith("h"):
            cf = heading_char_format(int(kind[1]))
            self.mergeCurrentCharFormat(cf)
        self.formatChanged.emit()

    def _strip_char_props(self, block, props) -> None:
        it = block.begin()
        ranges = []
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                cf = frag.charFormat()
                changed = False
                for prop in props:
                    if cf.hasProperty(prop):
                        cf.clearProperty(prop)
                        changed = True
                if changed:
                    ranges.append((frag.position(), frag.length(), cf))
            it += 1
        for pos, length, cf in ranges:
            c = QTextCursor(self.document())
            c.setPosition(pos)
            c.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
            c.setCharFormat(cf)

    def set_alignment(self, align: Qt.AlignmentFlag) -> None:
        c = self.textCursor()
        c.beginEditBlock()
        for block in list(self._selected_blocks(c)):
            bc = QTextCursor(block)
            f = block.blockFormat()
            f.setAlignment(align)
            if align & (Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignRight):
                f.setTextIndent(0)
            bc.setBlockFormat(f)
            if not (align & (Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignRight)):
                restyle_blocks(self.document(), self.st, block.position(), block.position(),
                               QTextCursor(self.document()))
                f2 = block.blockFormat()
                f2.setAlignment(align)
                bc.setBlockFormat(f2)
        c.endEditBlock()
        self.formatChanged.emit()

    def toggle_list(self, style: QTextListFormat.Style, checklist: bool = False) -> None:
        c = self.textCursor()
        c.beginEditBlock()
        lst = c.currentList()
        blocks = list(self._selected_blocks(c))
        is_check = bool(blocks) and blocks[0].blockFormat().marker() != Marker.NoMarker
        same = lst is not None and lst.format().style() == style and is_check == checklist
        if same:
            for block in blocks:
                bl = block.textList()
                if bl is not None:
                    bl.remove(block)
                bc = QTextCursor(block)
                f = block.blockFormat()
                f.setIndent(0)
                f.setMarker(Marker.NoMarker)
                bc.setBlockFormat(f)
        else:
            for block in blocks:
                if block.blockFormat().headingLevel():
                    bc = QTextCursor(block)
                    f = block.blockFormat()
                    f.setHeadingLevel(0)
                    bc.setBlockFormat(f)
            lf = QTextListFormat()
            lf.setStyle(style)
            lf.setIndent(1)
            if lst is not None:
                lst.setFormat(lf)
                for block in blocks:
                    if block.textList() is None:
                        lst.add(block)
            else:
                c.createList(lf)
            for block in blocks:
                bc = QTextCursor(block)
                f = block.blockFormat()
                if checklist:
                    if f.marker() == Marker.NoMarker:
                        f.setMarker(Marker.Unchecked)
                else:
                    f.setMarker(Marker.NoMarker)
                bc.setBlockFormat(f)
        if blocks:
            restyle_blocks(self.document(), self.st, blocks[0].position(), blocks[-1].position(),
                           QTextCursor(self.document()))
        c.endEditBlock()
        self.formatChanged.emit()

    def change_indent(self, delta: int) -> None:
        c = self.textCursor()
        c.beginEditBlock()
        lst = c.currentList()
        if lst is not None:
            lf = lst.format()
            new = max(1, lf.indent() + delta)
            if delta < 0 and lf.indent() <= 1:
                for block in list(self._selected_blocks(c)):
                    if block.textList() is not None:
                        self._remove_from_list(QTextCursor(block))
            else:
                # recua só os itens selecionados: eles formam uma sub-lista
                nlf = QTextListFormat(lf)
                nlf.setIndent(new)
                styles = [QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListCircle,
                          QTextListFormat.Style.ListSquare]
                if lf.style() in styles:
                    nlf.setStyle(styles[(new - 1) % 3])
                blocks = [b for b in self._selected_blocks(c) if b.textList() is not None]
                markers = [b.blockFormat().marker() for b in blocks]
                for block in blocks:
                    block.textList().remove(block)
                if blocks:
                    nc = QTextCursor(blocks[0])
                    if len(blocks) > 1:
                        nc.setPosition(blocks[-1].position(), QTextCursor.MoveMode.KeepAnchor)
                    nc.createList(nlf)
                    for b, m in zip(blocks, markers):
                        if m != Marker.NoMarker:
                            bc = QTextCursor(b)
                            f = b.blockFormat()
                            f.setMarker(m)
                            bc.setBlockFormat(f)
        else:
            for block in list(self._selected_blocks(c)):
                bc = QTextCursor(block)
                f = block.blockFormat()
                f.setIndent(max(0, f.indent() + delta))
                bc.setBlockFormat(f)
        c.endEditBlock()
        self.formatChanged.emit()

    def insert_separator(self) -> None:
        c = self.textCursor()
        c.beginEditBlock()
        if c.hasSelection():
            c.clearSelection()
        if c.block().text().strip():
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            c.insertBlock(QTextBlockFormat(), QTextCharFormat())
        if c.currentList() is not None:
            c.currentList().remove(c.block())
        f = QTextBlockFormat()
        f.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        c.setBlockFormat(f)
        c.setCharFormat(QTextCharFormat())
        c.insertText(self.st.separator or "* * *", QTextCharFormat())
        sep_pos = c.position()
        nxt = c.block().next()
        if nxt.isValid() and not nxt.text().strip() and nxt.textList() is None:
            c.setPosition(nxt.position())
        else:
            c.insertBlock(QTextBlockFormat(), QTextCharFormat())
        restyle_blocks(self.document(), self.st, sep_pos, c.position(), QTextCursor(self.document()))
        c.endEditBlock()
        self.setTextCursor(c)
        self.setCurrentCharFormat(QTextCharFormat())

    def clear_formatting(self) -> None:
        c = self.textCursor()
        c.beginEditBlock()
        if c.hasSelection():
            c.setCharFormat(QTextCharFormat())
        for block in list(self._selected_blocks(c)):
            bc = QTextCursor(block)
            lst = block.textList()
            if lst is not None:
                lst.remove(block)
            f = QTextBlockFormat()
            bc.setBlockFormat(f)
            if not c.hasSelection():
                bc.movePosition(QTextCursor.MoveOperation.StartOfBlock)
                bc.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                bc.setCharFormat(QTextCharFormat())
        blocks = list(self._selected_blocks(c))
        if blocks:
            restyle_blocks(self.document(), self.st, blocks[0].position(), blocks[-1].position(),
                           QTextCursor(self.document()))
        c.endEditBlock()
        self.setCurrentCharFormat(QTextCharFormat())
        self.formatChanged.emit()

    def set_font_family(self, family: str | None) -> None:
        if family:
            cf = QTextCharFormat()
            cf.setFontFamilies([family])
            self.mergeCurrentCharFormat(cf)
        else:
            self._clear_selection_prop([QTextFormat.Property.FontFamilies, QTextFormat.Property.FontFamily])
        self.setFocus()

    def set_font_size(self, size: float | None) -> None:
        if size:
            cf = QTextCharFormat()
            cf.setFontPointSize(float(size))
            self.mergeCurrentCharFormat(cf)
        else:
            self._clear_selection_prop([QTextFormat.Property.FontPointSize])
        self.setFocus()

    def set_text_color(self, color: str | None) -> None:
        if color:
            cf = QTextCharFormat()
            cf.setForeground(QColor(color))
            self.mergeCurrentCharFormat(cf)
        else:
            self._clear_selection_prop([QTextFormat.Property.ForegroundBrush])
        self.setFocus()

    def set_highlight(self, color: str | None) -> None:
        if color:
            cf = QTextCharFormat()
            c = QColor(color)
            c.setAlpha(110)
            cf.setBackground(c)
            self.mergeCurrentCharFormat(cf)
        else:
            self._clear_selection_prop([QTextFormat.Property.BackgroundBrush])
        self.setFocus()

    def _clear_selection_prop(self, props) -> None:
        c = self.textCursor()
        if not c.hasSelection():
            cf = self.currentCharFormat()
            for prop in props:
                cf.clearProperty(prop)
            self.setCurrentCharFormat(cf)
            return
        start, end = c.selectionStart(), c.selectionEnd()
        c.beginEditBlock()
        block = self.document().findBlock(start)
        while block.isValid() and block.position() <= end:
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                fs, fe = frag.position(), frag.position() + frag.length()
                s, t = max(fs, start), min(fe, end)
                if s < t:
                    cf = frag.charFormat()
                    for prop in props:
                        cf.clearProperty(prop)
                    cc = QTextCursor(self.document())
                    cc.setPosition(s)
                    cc.setPosition(t, QTextCursor.MoveMode.KeepAnchor)
                    cc.setCharFormat(cf)
                it += 1
            block = block.next()
        c.endEditBlock()

    def format_state(self) -> dict:
        cf = self.currentCharFormat()
        c = self.textCursor()
        block = c.block()
        lst = c.currentList()
        align = block.blockFormat().alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        fams = cf.fontFamilies() if cf.hasProperty(QTextFormat.Property.FontFamilies) else None
        return {
            "bold": cf.fontWeight() >= 600 and not block.blockFormat().headingLevel(),
            "italic": cf.fontItalic(),
            "underline": cf.fontUnderline() and not cf.isAnchor(),
            "strike": cf.fontStrikeOut(),
            "kind": block_kind(block, self.st.separator),
            "align": align,
            "list": lst.format().style() if lst is not None else None,
            "checklist": block.blockFormat().marker() != Marker.NoMarker,
            "family": (fams[0] if fams else "") if isinstance(fams, list) else "",
            "size": cf.fontPointSize() if cf.hasProperty(QTextFormat.Property.FontPointSize) else 0,
        }

    # ---- zoom com Ctrl+roda -------------------------------------------------------
    def wheelEvent(self, e) -> None:  # noqa: N802
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier and self.mode == "manuscript":
            step = 10 if e.angleDelta().y() > 0 else -10
            self.zoomRequested.emit(step)
            return
        super().wheelEvent(e)
