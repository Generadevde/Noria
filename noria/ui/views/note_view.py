"""Editor de notas."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ...core.notes import NOTE_TYPE_LABELS
from ...core.text import count_words, plural
from ..editor.bars import FindBar, FormatBar
from ..editor.rich_edit import RichEdit, document_html, document_plain, make_document
from ..editor.textformat import EditorStyle
from ..theme import theme
from ..widgets import IconButton, chip
from .entry_view import _header


class NoteView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.note_id: int | None = None
        self._dirty = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        header, self.crumbs, hl = _header(ws, self)
        self.type_chip = chip("")
        hl.addWidget(self.type_chip)
        self.words = QLabel("")
        self.words.setProperty("role", "muted")
        hl.addSpacing(8)
        hl.addWidget(self.words)
        tr = IconButton("trash-2", "Mover para a lixeira")
        tr.clicked.connect(lambda: ws.trash_ref(("note", self.note_id)))
        hl.addWidget(tr)
        lay.addWidget(header)
        self.format_bar = FormatBar()
        self.format_bar.findRequested.connect(lambda: self.open_find())
        lay.addWidget(self.format_bar)
        self.title_row = QWidget()
        self.title_row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        tl = QHBoxLayout(self.title_row)
        tl.setContentsMargins(40, 18, 40, 0)
        self.title = QLineEdit()
        self.title.setProperty("kind", "title")
        self.title.setPlaceholderText("Título da nota")
        self.title.editingFinished.connect(self._save_title)
        self.title.returnPressed.connect(lambda: self.editor.setFocus())
        tl.addWidget(self.title)
        lay.addWidget(self.title_row)
        self.editor = RichEdit(self, "manuscript")
        self.editor.setPlaceholderText("Escreva sua nota… Use [[Nome]] para citar registros da enciclopédia.")
        self.editor.contentEdited.connect(self._edited)
        self.editor.linkActivated.connect(ws.open_link)
        self.editor.names_provider = ws.link_names
        lay.addWidget(self.editor, 1)
        self.find_bar = FindBar()
        self.find_bar.hide()
        self.find_bar.set_editor(self.editor)
        lay.addWidget(self.find_bar)
        self.format_bar.set_editor(self.editor)
        self.autosave = QTimer(self, singleShot=True, interval=int(ws.config.get("autosave_ms", 1000)))
        self.autosave.timeout.connect(self._autosave)
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._esc.activated.connect(lambda: self.find_bar.close_bar() if self.find_bar.isVisible() else None)
        theme.changed.connect(self._style)

    def _style_obj(self) -> EditorStyle:
        st = EditorStyle.from_settings({**self.p.setting("editor"), "indent": 0, "line_height": 150,
                                        "paragraph_spacing": 8, "align": "left", "page_mode": False},
                                       self.p.setting("separator"), self.ws.zoom())
        st.size = max(10.5, st.size - 1)
        return st

    def _style(self) -> None:
        st = self._style_obj()
        bg = st.bg_color or theme["editor_bg"]
        self.title_row.setStyleSheet(f"QWidget {{ background: {bg}; }} QLineEdit {{ font-size: {18 * theme.scale():.1f}pt; "
                                     f"color: {st.text_color or theme['text']}; }}")

    def load(self, ref, new: bool = False, **_kw) -> None:
        n = self.p.notes.get(ref[1])
        if not n:
            return
        self.note_id = n["id"]
        st = self._style_obj()
        doc = make_document(n["content"], st, self, self.ws.link_exists)
        previous = self.editor.document()
        ours = previous is not None and previous is not doc and previous.parent() is self
        self.editor.set_style(st)
        self.editor.set_doc(doc)
        if ours:
            previous.deleteLater()
        self._dirty = False
        self.title.setText(n["title"])
        self.type_chip.setText(NOTE_TYPE_LABELS.get(n["note_type"], "Nota").upper())
        parent = self.p.notes.get(n["parent_id"]) if n["parent_id"] else None
        self.crumbs.setText("Notas" + (f"  ›  {parent['title']}" if parent else ""))
        self._style()
        self._count()
        QTimer.singleShot(0, self, self._sync_margins)
        if new:
            QTimer.singleShot(0, self, lambda: (self.title.setFocus(), self.title.selectAll()))
        else:
            QTimer.singleShot(0, self, self.editor.setFocus)

    def apply_editor_style(self) -> None:
        if self.note_id:
            self.commit()
            self.load(("note", self.note_id))

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        QTimer.singleShot(0, self, self._sync_margins)

    def _sync_margins(self) -> None:
        m = self.editor.viewportMargins()
        self.title_row.layout().setContentsMargins(m.left(), 18, m.right(), 0)

    def _edited(self) -> None:
        self._dirty = True
        self.ws.bottom.set_saved("dirty")
        self.autosave.start()

    def _autosave(self) -> None:
        try:
            self.save()
        except Exception as exc:  # pragma: no cover
            self.ws.bottom.set_saved("error")
            self.ws.bottom.show_message(f"Falha ao salvar: {exc}")
            self.autosave.start(4000)

    def save(self) -> None:
        if self.note_id is None or not self._dirty:
            return
        doc = self.editor.document()
        self.p.notes.save_content(self.note_id, document_html(doc), document_plain(doc))
        self._dirty = False
        self.ws.bottom.set_saved("saved", datetime.now().strftime("%H:%M"))
        self._count()

    def _count(self) -> None:
        self.words.setText(plural(count_words(self.editor.plain()), "palavra"))

    def _save_title(self) -> None:
        if self.note_id is None:
            return
        t = self.title.text().strip()
        n = self.p.notes.get(self.note_id)
        if n and t and t != n["title"]:
            self.p.notes.update(self.note_id, title=t)

    def commit(self) -> None:
        self.autosave.stop()
        if self.title.hasFocus():
            self._save_title()
        self.save()

    def save_version(self) -> None:
        self.commit()
        if self.note_id:
            rid = self.p.revisions.snapshot_current("note", self.note_id, "manual")
            self.ws.bottom.show_message("Versão guardada no histórico." if rid else
                                        "Nada mudou desde a última versão guardada.")
            self.ws.inspector.refresh()

    def reload_from_db(self) -> None:
        if self.note_id:
            self._dirty = False
            self.load(("note", self.note_id))

    def open_find(self, text: str = "", replace: bool = False) -> None:
        self.find_bar.open(text, replace)

    def on_project_event(self, topic: str, data: dict) -> None:
        if self.note_id is None:
            return
        if topic == "note" and data.get("id") == self.note_id:
            n = self.p.notes.get(self.note_id)
            if n:
                if not self.title.hasFocus():
                    self.title.setText(n["title"])
                self.type_chip.setText(NOTE_TYPE_LABELS.get(n["note_type"], "Nota").upper())
        elif topic == "settings" and data.get("key") in ("editor", "separator"):
            self.apply_editor_style()
