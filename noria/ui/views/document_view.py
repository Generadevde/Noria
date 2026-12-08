"""Vista de escrita: capítulos, cenas, rascunhos e textos independentes."""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QTextDocument
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ...core.manuscript import KIND_LABELS
from ...core.text import count_chars, count_words, format_int, plural
from ..editor.bars import FindBar, FormatBar
from ..editor.rich_edit import RichEdit, document_html, document_plain, make_document
from ..theme import theme
from ..widgets import ElidedLabel, IconButton
from ..widgets.cardboard import CardBoard

CACHE_SIZE = 12


class DocumentView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.node_id: int | None = None
        self.node_kind = ""
        self.docs: OrderedDict[int, QTextDocument] = OrderedDict()
        self.cursor_pos: dict[int, int] = {}
        self._dirty = False
        self._focus = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # cabeçalho
        self.header = QWidget()
        self.header.setObjectName("Header")
        self.header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(12, 5, 8, 5)
        hl.setSpacing(4)
        b = IconButton("arrow-left", "Voltar (Alt+←)")
        b.clicked.connect(ws.back)
        hl.addWidget(b)
        b = IconButton("arrow-right", "Avançar (Alt+→)")
        b.clicked.connect(ws.forward)
        hl.addWidget(b)
        self.prev_btn = IconButton("chevron-left", "Capítulo ou texto anterior (Ctrl+PgUp)")
        self.prev_btn.clicked.connect(lambda: self.step(-1))
        self.next_btn = IconButton("chevron-right", "Próximo capítulo ou texto (Ctrl+PgDown)")
        self.next_btn.clicked.connect(lambda: self.step(1))
        hl.addSpacing(6)
        hl.addWidget(self.prev_btn)
        hl.addWidget(self.next_btn)
        self.crumbs = ElidedLabel()
        self.crumbs.setProperty("role", "muted")
        hl.addWidget(self.crumbs, 1)
        self.mode_text = QToolButton()
        self.mode_text.setText("Texto")
        self.mode_board = QToolButton()
        self.mode_board.setText("Cenas")
        self.mode_board.setToolTip("Quadro de cenas: as cenas deste capítulo como cartões (arraste para reordenar)")
        for btn in (self.mode_text, self.mode_board):
            btn.setCheckable(True)
            btn.setProperty("kind", "text")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            hl.addWidget(btn)
        self.mode_text.clicked.connect(lambda: self.set_mode("text"))
        self.mode_board.clicked.connect(lambda: self.set_mode("board"))
        self.words = QLabel("")
        self.words.setProperty("role", "muted")
        hl.addSpacing(8)
        hl.addWidget(self.words)
        self.saved = QLabel("")
        self.saved.setProperty("role", "small")
        self.saved.setToolTip("Salvamento automático: tudo é gravado sozinho a cada pausa na digitação")
        hl.addSpacing(6)
        hl.addWidget(self.saved)
        ws.bottom.savedChanged.connect(self._saved_state)
        hl.addSpacing(4)
        # barra curta de ações: Salvar · Organizar · Ler (· Preparar publicação, quando houver)
        b = IconButton("save", "Salvar agora e guardar uma versão no histórico (Ctrl+S)")
        b.clicked.connect(self.save_version)
        hl.addWidget(b)
        self.organize_btn = IconButton("move", "Organizar: transformar em capítulo, cena, dividir, juntar ou levar "
                                               "para outro projeto", text="Organizar")
        self.organize_btn.clicked.connect(lambda: ws.main.organize(self.node_id))
        hl.addWidget(self.organize_btn)
        self.read_btn = IconButton("book-open", "Ler como livro (F5)", text="Ler")
        self.read_btn.clicked.connect(lambda: ws.open(("reader", self.node_id)) if self.node_id else None)
        hl.addWidget(self.read_btn)
        self.universe_btn = IconButton("users", "Personagens, lugares e fatos ligados a este texto (painel direito)",
                                       checkable=True)
        self.universe_btn.clicked.connect(lambda: (ws.toggle_right(), self.universe_btn.setChecked(
            ws.inspector.isVisible())))
        hl.addWidget(self.universe_btn)
        hl.addSpacing(4)
        from ..kit import pbutton
        self.publish_btn = pbutton("Publicar", "primary", "file-up",
                                   lambda: ws.prepare_publication(self.node_id) if self.node_id else None,
                                   "Publicar este texto: conferir a prévia e confirmar (nada sai sem você)")
        self.publish_btn.setVisible(False)
        hl.addWidget(self.publish_btn)
        hl.addSpacing(4)
        self.fmt_toggle = IconButton("type", "Mostrar/ocultar a barra de formatação", checkable=True)
        self.fmt_toggle.setChecked(bool(ws.config.get("show_format_bar", True)))
        self.fmt_toggle.toggled.connect(self._toggle_format_bar)
        hl.addWidget(self.fmt_toggle)
        b = IconButton("maximize", "Modo foco, sem distrações (F11)")
        b.clicked.connect(ws.enter_focus)
        hl.addWidget(b)
        lay.addWidget(self.header)

        self.format_bar = FormatBar()
        self.format_bar.findRequested.connect(lambda: self.open_find())
        self.format_bar.setVisible(self.fmt_toggle.isChecked())
        lay.addWidget(self.format_bar)

        # título alinhado à coluna do texto
        self.title_row = QWidget()
        self.title_row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        tl = QHBoxLayout(self.title_row)
        tl.setContentsMargins(40, 18, 40, 0)
        self.title = QLineEdit()
        self.title.setProperty("kind", "title")
        self.title.setPlaceholderText("Título")
        self.title.textEdited.connect(lambda _t: self._title_timer.start())
        self.title.editingFinished.connect(self._save_title)
        self.title.returnPressed.connect(lambda: self.editor.setFocus())
        tl.addWidget(self.title)
        lay.addWidget(self.title_row)

        self.stack = QStackedWidget()
        self.editor = RichEdit(self, "manuscript")
        self.editor.setPlaceholderText("Comece a escrever…")
        self.editor.contentEdited.connect(self._edited)
        self.editor.linkActivated.connect(ws.open_link)
        self.editor.zoomRequested.connect(lambda d: ws.set_zoom(ws.zoom() + d))
        self.editor.names_provider = ws.link_names
        self.editor.cursorPositionChanged.connect(self._sel_counts)
        self.editor.selectionChanged.connect(self._sel_counts)
        self.editor.installEventFilter(self)
        self.stack.addWidget(self.editor)
        self.board = CardBoard()
        self.board.openRequested.connect(lambda nid: ws.open(("node", nid)))
        self.board.addRequested.connect(self._add_scene)
        self.board.reordered.connect(lambda ids: self.p.manuscript.reorder(self.node_id, ids))
        self.board.trashRequested.connect(lambda nid: ws.trash_ref(("node", nid)))
        self.board.selected.connect(lambda nid: ws.inspector.show_for(("node", nid)))
        board_wrap = QWidget()
        board_wrap.setProperty("panel", "center")
        bw = QVBoxLayout(board_wrap)
        bw.setContentsMargins(24, 12, 24, 12)
        bw.addWidget(self.board)
        self.stack.addWidget(board_wrap)
        self.board_wrap = board_wrap
        lay.addWidget(self.stack, 1)

        self.find_bar = FindBar()
        self.find_bar.hide()
        self.find_bar.set_editor(self.editor)
        lay.addWidget(self.find_bar)
        self.format_bar.set_editor(self.editor)

        # rodapé do modo foco
        self.focus_info = QLabel("", self)
        self.focus_info.setObjectName("FocusInfo")
        self.focus_info.hide()

        self.autosave = QTimer(self, singleShot=True, interval=int(ws.config.get("autosave_ms", 1000)))
        self.autosave.timeout.connect(self._autosave)
        self._title_timer = QTimer(self, singleShot=True, interval=700)
        self._title_timer.timeout.connect(self._save_title)
        self._count_timer = QTimer(self, singleShot=True, interval=350)
        self._count_timer.timeout.connect(self.update_counts)
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._esc.activated.connect(self._escape)
        for seq, d in (("Ctrl+PgUp", -1), ("Ctrl+PgDown", 1)):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(lambda d=d: self.step(d))
        theme.changed.connect(self._style_title_row)
        self._style_title_row()

    # ---- carregar ------------------------------------------------------------
    def load(self, ref, focus_text: str | None = None, **_kw) -> None:
        nid = ref[1]
        node = self.p.manuscript.get(nid)
        if node is None:
            return
        if self.node_id is not None and self.node_id != nid:
            self.cursor_pos[self.node_id] = self.editor.textCursor().position()
            self._remember_position()
        self.node_id = nid
        self.node_kind = node["kind"]
        st = self.ws.editor_style()
        doc = self.docs.get(nid)
        if doc is None:
            doc = make_document(node["content"], st, self, self.ws.link_exists)
            self.docs[nid] = doc
            while len(self.docs) > CACHE_SIZE:
                old_id, old_doc = self.docs.popitem(last=False)
                old_doc.deleteLater()
        else:
            self.docs.move_to_end(nid)
        self.editor.set_style(st)
        self.editor.typewriter = bool(self.ws.config.get("typewriter", False)) and self._focus
        self.editor.smart_dashes = bool(self.p.setting("editor").get("smart_dashes", True))
        self.editor.smart_quotes = bool(self.p.setting("editor").get("smart_quotes", True))
        self.editor.set_doc(doc)
        self._dirty = False
        self.title.setText(node["title"])
        self._update_crumbs()
        has_board = node["kind"] == "chapter"
        self.mode_text.setVisible(has_board)
        self.mode_board.setVisible(has_board)
        self.set_mode("text")
        self.publish_btn.setVisible(self.ws.feature_ready("publications") and node["kind"] in
                                    ("chapter", "scene", "draft", "text", "part"))
        seq = self._sequence()
        idx = seq.index(nid) if nid in seq else -1
        self.prev_btn.setEnabled(idx > 0)
        self.next_btn.setEnabled(0 <= idx < len(seq) - 1)
        self._has_seq = bool(seq)
        self._responsive()
        self.universe_btn.setChecked(self.ws.inspector.isVisible())
        pos = self.cursor_pos.get(nid)
        saved = None
        if pos is None:
            from ...services import desk
            saved = desk.saved_position(self.p, nid)
        last = max(0, doc.characterCount() - 1)
        c = self.editor.textCursor()
        if saved:
            c.setPosition(min(int(saved.get("anchor", 0)), last))
            c.setPosition(min(int(saved.get("pos", 0)), last), c.MoveMode.KeepAnchor)
            scroll = int(saved.get("scroll", 0))
            QTimer.singleShot(0, self, lambda: self.editor.verticalScrollBar().setValue(scroll))
        else:
            c.setPosition(min(pos or 0, last))
        self.editor.setTextCursor(c)
        self.find_bar.set_editor(self.editor)
        self.update_counts()
        self._style_title_row()
        QTimer.singleShot(0, self, self._sync_title_margins)
        if focus_text:
            self.open_find(focus_text)
            self.find_bar.next()
        elif not node["title"].strip() or node["title"].startswith(KIND_LABELS.get(node["kind"], "§")) and \
                not node["content"]:
            QTimer.singleShot(0, self, self.editor.setFocus)
        else:
            QTimer.singleShot(0, self, self.editor.setFocus)
        self.ws.bottom.set_saved("saved")

    def _update_crumbs(self) -> None:
        if self.node_id is None:
            return
        node = self.p.manuscript.get(self.node_id)
        if not node:
            return
        parts = [a["title"] for a in self.p.manuscript.ancestors(self.node_id)]
        section = "Rascunhos e textos" if node["section"] == "drafts" else "Manuscrito"
        self.crumbs.setText("  ›  ".join([section] + parts + [KIND_LABELS.get(node["kind"], "")]))

    def _sequence(self) -> list[int]:
        """Ordem de leitura dos textos do mesmo livro (ou da mesma seção), para anterior/próximo."""
        from ...services.publication import book_of
        book = book_of(self.p, self.node_id) if self.node_id else None
        kinds = ("chapter", "scene", "text", "draft", "part")
        if book:
            ids = [book["id"]] + self.p.manuscript.descendant_ids(book["id"])
            order = {nid: i for i, nid in enumerate(n.id for n in self.p.manuscript.flat())}
            out = []
            for i in sorted(ids, key=lambda x: order.get(x, 1e9)):
                n = self.p.db.one("SELECT kind, trashed_at FROM nodes WHERE id = ?", (i,))
                if n and n["kind"] in kinds and not n["trashed_at"] and i in order:
                    out.append(i)
            return out
        return []

    def step(self, delta: int) -> None:
        seq = self._sequence()
        if self.node_id in seq:
            i = seq.index(self.node_id) + delta
            if 0 <= i < len(seq):
                self.ws.open(("node", seq[i]))

    def _saved_state(self, state: str, text: str) -> None:
        if self.isVisible():
            self.saved.setText({"saved": "● Salvo", "dirty": "○ Editando…", "saving": "○ Salvando…",
                                "error": "⚠ Erro ao salvar"}.get(state, text))
            self.saved.setStyleSheet(f"color: {theme['danger']};" if state == "error" else "")

    def set_mode(self, mode: str) -> None:
        board = mode == "board" and self.node_kind == "chapter"
        self.mode_text.setChecked(not board)
        self.mode_board.setChecked(board)
        if board:
            self.commit()
            self._fill_board()
            self.stack.setCurrentWidget(self.board_wrap)
            self.format_bar.setEnabled(False)
        else:
            self.stack.setCurrentWidget(self.editor)
            self.format_bar.setEnabled(True)

    def _fill_board(self) -> None:
        if self.node_id is None:
            return
        infos = []
        for c in self.p.manuscript.children(self.node_id):
            infos.append({"id": c["id"], "title": c["title"], "kind": c["kind"], "synopsis": c["synopsis"],
                          "words": c["word_count"], "status": c["status"], "label_color": c["label_color"]})
        self.board.set_items(infos, "Nova cena")
        self.mode_board.setText(f"Cenas ({len(infos)})" if infos else "Cenas")

    def _add_scene(self) -> None:
        if self.node_id is not None:
            nid = self.p.manuscript.create("scene", self.node_id)
            self._fill_board()
            self.ws.inspector.show_for(("node", nid))

    # ---- edição e salvamento -----------------------------------------------------
    def _edited(self) -> None:
        if self.node_id is None:
            return
        self._dirty = True
        self.ws.bottom.set_saved("dirty")
        self.autosave.start()
        self._count_timer.start()

    def _autosave(self) -> None:
        try:
            self.save()
        except Exception as exc:  # pragma: no cover
            self.ws.bottom.set_saved("error")
            self.ws.bottom.show_message(f"Falha ao salvar: {exc}. Tentando de novo…", 8000)
            self.autosave.start(4000)

    def save(self) -> None:
        if self.node_id is None or not self._dirty:
            return
        doc = self.editor.document()
        self.ws.bottom.set_saved("saving")
        self.p.manuscript.save_content(self.node_id, document_html(doc), document_plain(doc))
        self._dirty = False
        doc.setModified(False)
        from ...services import desk
        if desk.maybe_name_from_start(self.p, self.node_id):
            self.title.setText(self.p.manuscript.get(self.node_id)["title"])
        self.ws.bottom.set_saved("saved", datetime.now().strftime("%H:%M"))

    def _save_title(self) -> None:
        self._title_timer.stop()
        if self.node_id is None:
            return
        node = self.p.manuscript.get(self.node_id)
        t = self.title.text().strip()
        if node and t and t != node["title"]:
            self.p.manuscript.update(self.node_id, title=t)

    def commit(self) -> None:
        self.autosave.stop()
        if self._title_timer.isActive():
            self._save_title()
        self.save()
        self._remember_position()

    def _remember_position(self) -> None:
        """Guarda cursor, seleção e rolagem para “Continuar escrevendo” (também entre sessões)."""
        if self.node_id is None or self.p.closed or not self.p.manuscript.get(self.node_id):
            return
        c = self.editor.textCursor()
        state = (self.node_id, c.position(), c.anchor(), self.editor.verticalScrollBar().value())
        if state == getattr(self, "_last_remembered", None):
            return
        self._last_remembered = state
        from ...services import desk
        desk.remember_position(self.p, self.node_id, c.position(), c.anchor(), state[3])

    def save_version(self) -> None:
        self.commit()
        if self.node_id is not None:
            rid = self.p.revisions.snapshot_current("node", self.node_id, "manual")
            self.ws.bottom.show_message("Versão guardada no histórico." if rid else
                                        "Nada mudou desde a última versão guardada.")
            self.ws.inspector.refresh()

    def reload_from_db(self) -> None:
        """Descarta o documento em memória (ex.: versão restaurada) e recarrega."""
        if self.node_id is None:
            return
        self._dirty = False
        doc = self.docs.pop(self.node_id, None)
        if doc is not None:
            if self.editor.document() is doc:
                self.editor.set_doc(QTextDocument(self))
            doc.deleteLater()
        self.load(("node", self.node_id))

    def apply_editor_style(self) -> None:
        self.commit()
        current = self.node_id
        for doc in self.docs.values():
            doc.deleteLater()
        self.docs.clear()
        self.editor.set_doc(QTextDocument(self))
        if current is not None and self.ws.current == ("node", current):
            self.load(("node", current))

    # ---- contagens ---------------------------------------------------------------
    def update_counts(self) -> None:
        if self.node_id is None:
            return
        plain = self.editor.plain()
        words = count_words(plain)
        chars = count_chars(plain)
        node = self.p.manuscript.get(self.node_id) or {}
        goal = int(node.get("word_goal") or 0)
        text = plural(words, "palavra")
        if goal:
            text = f"{format_int(words)} / {format_int(goal)} palavras ({min(100, round(words * 100 / goal))}%)"
        self.words.setText(text)
        self.ws.bottom.set_counts(f"{plural(words, 'palavra')} · {plural(chars, 'caractere')} "
                                  f"({format_int(count_chars(plain, False))} sem espaços)")
        self.focus_info.setText(f"{format_int(words)} palavras" + (f"  ·  meta {format_int(goal)}" if goal else "")
                                + "     Esc para sair")
        self.focus_info.adjustSize()
        self._place_focus_info()

    def _sel_counts(self) -> None:
        c = self.editor.textCursor()
        if c.hasSelection():
            t = c.selectedText().replace(" ", "\n")
            self.ws.bottom.set_counts(f"Seleção: {plural(count_words(t), 'palavra')} · "
                                      f"{plural(count_chars(t), 'caractere')}")
        elif not self._count_timer.isActive():
            self._count_timer.start()

    # ---- aparência --------------------------------------------------------------
    def _toggle_format_bar(self, on: bool) -> None:
        self.format_bar.setVisible(on and not self._focus)
        self.ws.config.set("show_format_bar", on)

    def _style_title_row(self) -> None:
        st = self.ws.editor_style() if self.ws.project and not self.ws.project.closed else None
        bg = (st.bg_color if st and st.bg_color else theme["editor_bg"])
        fg = (st.text_color if st and st.text_color else theme["text"])
        if st and st.page_mode:
            from PySide6.QtGui import QColor
            c = QColor(bg)
            bg = (c.darker(118) if c.lightness() > 128 else c.darker(135)).name()
        self.title_row.setStyleSheet(f"QWidget {{ background: {bg}; }} QLineEdit {{ color: {fg}; "
                                     f"font-family: '{st.font if st else 'Literata'}'; }}")
        self.focus_info.setStyleSheet(f"color: {theme['editor_muted']}; background: transparent; font-size: {9 * theme.scale():.1f}pt;")

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        if obj is self.editor and ev.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self, self._sync_title_margins)
        return super().eventFilter(obj, ev)

    def _sync_title_margins(self) -> None:
        m = self.editor.viewportMargins()
        pad = 24 if self.editor.st.page_mode else 0
        self.title_row.layout().setContentsMargins(m.left() + pad, 22 if not self._focus else 40,
                                                   m.right() + pad, 0)
        self._place_focus_info()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._place_focus_info()
        self._responsive()

    def _responsive(self) -> None:
        """Em espaço apertado (tela pequena, janela pela metade, dois painéis abertos) o cabeçalho perde primeiro o
        que tem outro caminho (contagem na barra de baixo, Organizar e Ler nos menus); “Publicar” nunca é espremido."""
        w = self.width() / theme.scale()
        style = (Qt.ToolButtonStyle.ToolButtonIconOnly if w < 900 else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for b in (self.organize_btn, self.read_btn):
            if b.toolButtonStyle() != style:
                b.setToolButtonStyle(style)
        self.words.setVisible(w >= 760)
        self.saved.setVisible(w >= 680)
        self.organize_btn.setVisible(w >= 560)
        self.read_btn.setVisible(w >= 560)
        seq = getattr(self, "_has_seq", False)
        self.prev_btn.setVisible(seq and w >= 500)
        self.next_btn.setVisible(seq and w >= 500)
        text = "Publicar" if w >= 600 else ""
        if self.publish_btn.text() != text:
            self.publish_btn.setText(text)
        self.publish_btn.setMinimumWidth(self.publish_btn.sizeHint().width())

    def _place_focus_info(self) -> None:
        if self.focus_info.isVisible():
            self.focus_info.adjustSize()
            self.focus_info.move((self.width() - self.focus_info.width()) // 2, self.height() - 30)
            self.focus_info.raise_()

    # ---- localizar ------------------------------------------------------------
    def open_find(self, text: str = "", replace: bool = False) -> None:
        if self.stack.currentWidget() is not self.editor:
            self.set_mode("text")
        if not text:
            c = self.editor.textCursor()
            if c.hasSelection() and " " not in c.selectedText():
                text = c.selectedText()
        self.find_bar.open(text, replace)

    def _escape(self) -> None:
        if self._focus:
            self.ws.exit_focus()
        elif self.find_bar.isVisible():
            self.find_bar.close_bar()

    # ---- modo foco ----------------------------------------------------------
    def set_focus_mode(self, on: bool) -> None:
        self._focus = on
        self.header.setVisible(not on)
        self.format_bar.setVisible(not on and self.fmt_toggle.isChecked())
        if on:
            self.find_bar.hide()
            self.set_mode("text")
        self.focus_info.setVisible(on)
        self.editor.typewriter = on and bool(self.ws.config.get("typewriter", False))
        self.editor._update_margins()
        self.update_counts()
        QTimer.singleShot(50, self, self._sync_title_margins)
        self.editor.setFocus()
        if self.editor.typewriter:
            QTimer.singleShot(80, self, self.editor.center_cursor)

    # ---- eventos do projeto ---------------------------------------------------
    def on_project_event(self, topic: str, data: dict) -> None:
        if self.node_id is None:
            return
        if topic == "node" and data.get("id") == self.node_id:
            node = self.p.manuscript.get(self.node_id)
            if node and not self.title.hasFocus():
                self.title.setText(node["title"])
            if "word_goal" in data.get("fields", ()):
                self.update_counts()
            self._update_crumbs()
        elif topic == "tree":
            self._update_crumbs()
            if self.stack.currentWidget() is self.board_wrap:
                self._fill_board()
            elif self.node_kind == "chapter":
                n = len(self.p.manuscript.children(self.node_id))
                self.mode_board.setText(f"Cenas ({n})" if n else "Cenas")
        elif topic == "settings" and data.get("key") in ("editor", "separator"):
            self.apply_editor_style()
            self._style_title_row()
        elif topic in ("entries", "entry", "categories"):
            QTimer.singleShot(0, self, self.editor.rehighlight)
