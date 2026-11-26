"""Barra de formatação e barra de localizar/substituir."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QActionGroup, QColor, QTextCursor, QTextDocument, QTextListFormat
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QMenu, QSizePolicy, QTextEdit, QToolBar,
                               QToolButton, QWidget, QWidgetAction)

from .. import icons
from ..fonts import all_families
from ..theme import theme
from ..widgets import ColorSwatches, IconButton
from .rich_edit import RichEdit

TEXT_COLORS = ["#c0392b", "#d35400", "#b7950b", "#27ae60", "#16a085", "#2980b9", "#8e44ad", "#7f8c8d"]
HIGHLIGHTS = ["#f1c40f", "#e67e22", "#2ecc71", "#3498db", "#e84393", "#95a5a6"]
BLOCK_TYPES = [("p", "Parágrafo"), ("h1", "Título 1"), ("h2", "Título 2"), ("h3", "Título 3"), ("quote", "Citação")]
SIZES = ["Padrão", "9", "10", "11", "12", "13", "14", "15", "16", "18", "20", "22", "24", "28", "32", "36"]


class FormatBar(QToolBar):
    findRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FormatBar")
        self.setIconSize(QSize(16, 16))
        self.setMovable(False)
        self.setFloatable(False)
        self.setStyleSheet("QToolBar#FormatBar { border: none; padding: 3px 10px; spacing: 1px; }"
                           "QToolBar#FormatBar::separator { width: 1px; margin: 5px 5px; }")
        self.editor: RichEdit | None = None
        self._updating = False

        self.block_combo = QComboBox()
        self.block_combo.setProperty("kind", "flat")
        for key, label in BLOCK_TYPES:
            self.block_combo.addItem(label, key)
        self.block_combo.setToolTip("Estilo do parágrafo")
        self.block_combo.setFixedWidth(112)
        self.block_combo.activated.connect(lambda i: self._call("set_block_type", self.block_combo.itemData(i)))
        self.addWidget(self.block_combo)
        self.addSeparator()

        self.b_bold = self._btn("bold", "Negrito (Ctrl+B)", "toggle_bold", True)
        self.b_italic = self._btn("italic", "Itálico (Ctrl+I)", "toggle_italic", True)
        self.b_under = self._btn("underline", "Sublinhado (Ctrl+U)", "toggle_underline", True)
        self.b_strike = self._btn("strikethrough", "Tachado", "toggle_strike", True)
        self.addSeparator()
        self.align_group = QActionGroup(self)
        self.align_btns = {}
        for name, tip, flag in (("align-left", "Alinhar à esquerda (Ctrl+L)", Qt.AlignmentFlag.AlignLeft),
                                ("align-center", "Centralizar (Ctrl+E)", Qt.AlignmentFlag.AlignHCenter),
                                ("align-right", "Alinhar à direita (Ctrl+R)", Qt.AlignmentFlag.AlignRight),
                                ("align-justify", "Justificar (Ctrl+J)", Qt.AlignmentFlag.AlignJustify)):
            act = self.addAction(icons.icon(name), tip)
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, f=flag: self._call("set_alignment", f))
            self.align_group.addAction(act)
            self.align_btns[flag] = act
        self.addSeparator()
        self.b_ul = self._btn("list", "Lista com marcadores", None, True,
                              lambda: self._call("toggle_list", QTextListFormat.Style.ListDisc))
        self.b_ol = self._btn("list-ordered", "Lista numerada", None, True,
                              lambda: self._call("toggle_list", QTextListFormat.Style.ListDecimal))
        self.b_check = self._btn("list-checks", "Lista de tarefas", None, True,
                                 lambda: self._call("toggle_list", QTextListFormat.Style.ListDisc, True))
        self._btn("indent-decrease", "Diminuir recuo (Shift+Tab em listas)", None, False,
                  lambda: self._call("change_indent", -1))
        self._btn("indent-increase", "Aumentar recuo (Tab em listas)", None, False,
                  lambda: self._call("change_indent", +1))
        self._btn("separator-horizontal", "Separador de cena (Ctrl+Shift+Enter)", "insert_separator")
        self.addSeparator()

        self.font_combo = QComboBox()
        self.font_combo.setProperty("kind", "flat")
        self.font_combo.setToolTip("Fonte do trecho selecionado")
        self.font_combo.addItem("Fonte padrão", "")
        for fam in all_families()[:120]:
            self.font_combo.addItem(fam, fam)
        self.font_combo.setFixedWidth(138)
        self.font_combo.activated.connect(lambda i: self._call("set_font_family", self.font_combo.itemData(i) or None))
        self.addWidget(self.font_combo)
        self.size_combo = QComboBox()
        self.size_combo.setProperty("kind", "flat")
        self.size_combo.setEditable(True)
        self.size_combo.addItems(SIZES)
        self.size_combo.setFixedWidth(78)
        self.size_combo.setToolTip("Tamanho do trecho selecionado")
        self.size_combo.lineEdit().returnPressed.connect(self._size_entered)
        self.size_combo.activated.connect(lambda _i: self._size_entered())
        self.addWidget(self.size_combo)

        self.color_btn = self._color_button("baseline", "Cor do texto", TEXT_COLORS, "set_text_color")
        self.hl_btn = self._color_button("square-pen", "Realce (marca-texto)", HIGHLIGHTS, "set_highlight")
        self._btn("type-outline", "Limpar formatação", "clear_formatting")
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.addWidget(spacer)
        self._btn("search", "Localizar e substituir (Ctrl+F)", None, False, self.findRequested.emit)

    def _btn(self, icon_name: str, tip: str, method: str | None, checkable: bool = False, slot=None):
        act = self.addAction(icons.icon(icon_name), tip)
        act.setCheckable(checkable)
        if slot is not None:
            act.triggered.connect(lambda _=False: slot())
        elif method:
            act.triggered.connect(lambda _=False, m=method: self._call(m))
        return act

    def _color_button(self, icon_name: str, tip: str, colors: list[str], method: str):
        btn = QToolButton()
        btn.setIcon(icons.icon(icon_name))
        btn.setToolTip(tip)
        btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(btn)
        sw = ColorSwatches(colors, allow_none=True, custom=True)
        wa = QWidgetAction(menu)
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(8, 6, 8, 6)
        hl.addWidget(sw)
        wa.setDefaultWidget(holder)
        menu.addAction(wa)

        def chosen(c: str) -> None:
            menu.close()
            self._call(method, c or None)

        sw.colorChosen.connect(chosen)
        btn.setMenu(menu)
        self.addWidget(btn)
        return btn

    def _size_entered(self) -> None:
        txt = self.size_combo.currentText().strip().replace(",", ".")
        if not txt or txt.lower().startswith("padr"):
            self._call("set_font_size", None)
            return
        try:
            v = float(txt)
        except ValueError:
            return
        if 4 <= v <= 120:
            self._call("set_font_size", v)

    def set_editor(self, editor: RichEdit | None) -> None:
        if self.editor is not None:
            try:
                self.editor.formatChanged.disconnect(self.refresh)
            except (RuntimeError, TypeError):
                pass
        self.editor = editor
        if editor is not None:
            editor.formatChanged.connect(self.refresh)
        self.refresh()

    def _call(self, method: str, *args) -> None:
        if self._updating or self.editor is None:
            return
        getattr(self.editor, method)(*args)
        self.editor.setFocus()
        self.refresh()

    def refresh(self) -> None:
        if self.editor is None:
            return
        s = self.editor.format_state()
        self._updating = True
        try:
            self.b_bold.setChecked(s["bold"])
            self.b_italic.setChecked(s["italic"])
            self.b_under.setChecked(s["underline"])
            self.b_strike.setChecked(s["strike"])
            kind = s["kind"] if s["kind"] in ("p", "h1", "h2", "h3", "quote") else "p"
            self.block_combo.setCurrentIndex(max(0, self.block_combo.findData(kind)))
            align = s["align"]
            for flag, act in self.align_btns.items():
                act.setChecked(bool(align == flag or (flag == Qt.AlignmentFlag.AlignLeft and not align)))
            lst = s["list"]
            self.b_check.setChecked(lst is not None and s["checklist"])
            self.b_ul.setChecked(lst is not None and not s["checklist"] and lst in (
                QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListCircle, QTextListFormat.Style.ListSquare))
            self.b_ol.setChecked(lst is not None and not s["checklist"] and not self.b_ul.isChecked())
            fam = s["family"]
            idx = self.font_combo.findData(fam) if fam else 0
            self.font_combo.setCurrentIndex(max(0, idx))
            size = s["size"]
            self.size_combo.setEditText(f"{size:g}" if size else "Padrão")
        finally:
            self._updating = False


class FindBar(QWidget):
    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FindBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.editor: RichEdit | None = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 8, 6)
        lay.setSpacing(4)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Localizar no texto")
        self.find.setClearButtonEnabled(True)
        self.find.setMinimumWidth(140)
        self.find.textChanged.connect(self._schedule)
        self.find.returnPressed.connect(self.next)
        lay.addWidget(self.find, 2)
        self.count = QLabel("")
        self.count.setProperty("role", "muted")
        self.count.setMinimumWidth(58)
        lay.addWidget(self.count)
        b = IconButton("chevron-up", "Anterior (Shift+Enter)")
        b.clicked.connect(self.prev)
        lay.addWidget(b)
        b = IconButton("chevron-down", "Próximo (Enter)")
        b.clicked.connect(self.next)
        lay.addWidget(b)
        self.case = IconButton("case-sensitive", "Diferenciar maiúsculas", checkable=True)
        self.case.toggled.connect(self._schedule)
        lay.addWidget(self.case)
        self.whole = IconButton("whole-word", "Palavra inteira", checkable=True)
        self.whole.toggled.connect(self._schedule)
        lay.addWidget(self.whole)
        self.replace = QLineEdit()
        self.replace.setPlaceholderText("Substituir por")
        self.replace.setMinimumWidth(120)
        self.replace.returnPressed.connect(self.replace_one)
        lay.addWidget(self.replace, 2)
        b1 = IconButton("replace", "Substituir")
        b1.clicked.connect(self.replace_one)
        lay.addWidget(b1)
        b2 = IconButton("text", "Substituir tudo", kind="text", text="Tudo")
        b2.clicked.connect(self.replace_all)
        lay.addWidget(b2)
        close = IconButton("x", "Fechar (Esc)")
        close.clicked.connect(self.close_bar)
        lay.addWidget(close)
        self._timer = QTimer(self, singleShot=True, interval=180)
        self._timer.timeout.connect(self.highlight_all)
        self._matches: list[QTextCursor] = []

    def set_editor(self, editor: RichEdit | None) -> None:
        self.editor = editor
        self._matches = []
        if self.isVisible():
            self._schedule()

    def open(self, text: str = "", replace: bool = False) -> None:
        self.show()
        if text:
            self.find.setText(text)
        self.find.setFocus()
        self.find.selectAll()
        if replace:
            self.replace.setFocus()
        self.highlight_all()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() == Qt.Key.Key_Escape:
            self.close_bar()
            return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.prev()
            return
        super().keyPressEvent(e)

    def close_bar(self) -> None:
        self.hide()
        if self.editor is not None:
            self.editor.setExtraSelections([])
            self.editor.setFocus()
        self.closed.emit()

    def _flags(self) -> QTextDocument.FindFlag:
        f = QTextDocument.FindFlag(0)
        if self.case.isChecked():
            f |= QTextDocument.FindFlag.FindCaseSensitively
        if self.whole.isChecked():
            f |= QTextDocument.FindFlag.FindWholeWords
        return f

    def _schedule(self, *_a) -> None:
        self._timer.start()

    def highlight_all(self) -> None:
        ed = self.editor
        if ed is None:
            return
        text = self.find.text()
        self._matches = []
        sels = []
        if text:
            doc = ed.document()
            c = QTextCursor(doc)
            fmt_col = theme.color("accent")
            fmt_col.setAlpha(70)
            while len(self._matches) < 5000:
                c = doc.find(text, c, self._flags())
                if c.isNull():
                    break
                self._matches.append(QTextCursor(c))
                sel = QTextEdit.ExtraSelection()
                sel.cursor = QTextCursor(c)
                sel.format.setBackground(fmt_col)
                sels.append(sel)
        ed.setExtraSelections(sels)
        self._update_count()

    def _update_count(self) -> None:
        if not self.find.text():
            self.count.setText("")
            return
        n = len(self._matches)
        if not n:
            self.count.setText("nenhum")
            self.count.setProperty("role", "danger")
        else:
            cur = self.editor.textCursor() if self.editor else None
            idx = 0
            if cur is not None:
                for i, m in enumerate(self._matches):
                    if m.selectionStart() == cur.selectionStart() and m.selectionEnd() == cur.selectionEnd():
                        idx = i + 1
                        break
            self.count.setText(f"{idx} de {n}" if idx else f"{n} encontrados" if n > 1 else "1 encontrado")
            self.count.setProperty("role", "muted")
        self.count.style().unpolish(self.count)
        self.count.style().polish(self.count)

    def next(self) -> None:
        self._go(False)

    def prev(self) -> None:
        self._go(True)

    def _go(self, backward: bool) -> None:
        ed = self.editor
        text = self.find.text()
        if ed is None or not text:
            return
        flags = self._flags()
        if backward:
            flags |= QTextDocument.FindFlag.FindBackward
        c = ed.document().find(text, ed.textCursor(), flags)
        if c.isNull():
            start = QTextCursor(ed.document())
            if backward:
                start.movePosition(QTextCursor.MoveOperation.End)
            c = ed.document().find(text, start, flags)
        if not c.isNull():
            ed.setTextCursor(c)
            ed.ensureCursorVisible()
        self._update_count()

    def replace_one(self) -> None:
        ed = self.editor
        text = self.find.text()
        if ed is None or not text:
            return
        c = ed.textCursor()
        sel = c.selectedText()
        same = sel == text if self.case.isChecked() else sel.lower() == text.lower()
        if c.hasSelection() and same:
            c.insertText(self.replace.text())
        self.next()
        self.highlight_all()

    def replace_all(self) -> None:
        ed = self.editor
        text = self.find.text()
        if ed is None or not text:
            return
        doc = ed.document()
        c = QTextCursor(doc)
        main = QTextCursor(doc)
        main.beginEditBlock()
        n = 0
        while True:
            c = doc.find(text, c, self._flags())
            if c.isNull():
                break
            c.insertText(self.replace.text())
            n += 1
        main.endEditBlock()
        self.highlight_all()
        self.count.setText(f"{n} substituídos")
