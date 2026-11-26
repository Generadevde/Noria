"""Ficha de um registro da enciclopédia e página de categoria."""
from __future__ import annotations

from PySide6.QtCore import QModelIndex, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListView, QListWidget, QListWidgetItem, QMenu, QScrollArea, QStyle,
                               QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from ...core.text import fold, human_datetime, plural
from .. import icons
from ..editor.rich_edit import RichEdit, document_html, document_plain, make_document
from ..editor.textformat import EditorStyle
from ..theme import theme
from ..widgets import (AutoTextEdit, ElidedLabel, FlowLayout, IconButton, RoundedImage, SearchField, button, chip,
                       clear_layout, section_label)
from ..widgets.common import exec_dialog


def _header(ws, parent) -> tuple[QWidget, ElidedLabel, QHBoxLayout]:
    header = QWidget()
    header.setObjectName("Header")
    header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    hl = QHBoxLayout(header)
    hl.setContentsMargins(12, 5, 8, 5)
    b = IconButton("arrow-left", "Voltar (Alt+←)")
    b.clicked.connect(ws.back)
    hl.addWidget(b)
    b = IconButton("arrow-right", "Avançar (Alt+→)")
    b.clicked.connect(ws.forward)
    hl.addWidget(b)
    crumbs = ElidedLabel()
    crumbs.setProperty("role", "muted")
    hl.addWidget(crumbs, 1)
    return header, crumbs, hl


class MediaStrip(QWidget):
    """Miniaturas das imagens associadas a um registro."""

    def __init__(self, ws, ref: tuple | None = None) -> None:
        super().__init__()
        self.ws = ws
        self.ref = ref
        self.flow = FlowLayout(self, spacing=8)

    def set_ref(self, ref: tuple) -> None:
        self.ref = ref
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.flow)
        if not self.ref:
            return
        p = self.ws.project
        entry = p.encyclopedia.get(self.ref[1]) if self.ref[0] == "entry" else None
        for m in p.media.for_target(*self.ref[:2]):
            img = RoundedImage(118, 92, 8)
            img.set_path(p.media.thumb_path(m) or p.media.abs_path(m))
            tip = m["title"] or m["filename"]
            if entry and entry["image_id"] == m["id"]:
                tip += " (imagem principal)"
            img.setToolTip(tip)
            img.clicked.connect(lambda mid=m["id"]: self.ws.view("gallery").view_image(mid))
            img.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            img.customContextMenuRequested.connect(lambda pos, mid=m["id"], w=img: self._menu(mid, w, pos))
            self.flow.addWidget(img)
        add = QToolButton()
        add.setFixedSize(118, 92)
        add.setIcon(icons.icon("plus"))
        add.setIconSize(QSize(22, 22))
        add.setToolTip("Adicionar imagens")
        add.setStyleSheet(f"QToolButton {{ border: 1px dashed {theme['faint']}; border-radius: 8px; }}"
                          f"QToolButton:hover {{ border-color: {theme['accent']}; }}")
        add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(add)
        menu.addAction(icons.icon("upload"), "Importar do computador…", self._import)
        menu.addAction(icons.icon("images"), "Escolher da galeria…", self._from_gallery)
        add.setMenu(menu)
        self.flow.addWidget(add)

    def _import(self) -> None:
        from ..dialogs.media_picker import import_images
        p = self.ws.project
        cat = ""
        if self.ref[0] == "entry":
            e = p.encyclopedia.get(self.ref[1])
            c = p.encyclopedia.category(e["category_id"]) if e else None
            cat = c["name"] if c else ""
        for mid in import_images(self, p, cat):
            self._link(mid)
        self.refresh()

    def _from_gallery(self) -> None:
        from ..dialogs.media_picker import MediaPickDialog
        d = MediaPickDialog(self, self.ws.project)
        if exec_dialog(d):
            for mid in d.selected_ids():
                self._link(mid)
            self.refresh()

    def _link(self, mid: int) -> None:
        p = self.ws.project
        p.media.link(mid, *self.ref[:2])
        if self.ref[0] == "entry":
            e = p.encyclopedia.get(self.ref[1])
            if e and not e["image_id"]:
                p.encyclopedia.update(self.ref[1], image_id=mid)

    def _menu(self, mid: int, w, pos) -> None:
        p = self.ws.project
        m = QMenu(self)
        m.addAction(icons.icon("eye"), "Ver", lambda: self.ws.view("gallery").view_image(mid))
        if self.ref[0] == "entry":
            m.addAction(icons.icon("star"), "Usar como imagem principal",
                        lambda: p.encyclopedia.update(self.ref[1], image_id=mid))
        m.addAction(icons.icon("images"), "Mostrar na galeria", lambda: self.ws.open(("media", mid)))
        m.addSeparator()
        m.addAction(icons.icon("unlink"), "Desassociar (a imagem continua na galeria)",
                    lambda: (p.media.unlink(mid, *self.ref[:2]), self.refresh()))
        m.exec(w.mapToGlobal(pos))
        m.deleteLater()


class EntryView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.entry_id: int | None = None
        self.field_widgets: dict[str, QWidget] = {}
        self._dirty = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header, self.crumbs, hl = _header(ws, self)
        b = button("Exportar ficha…", "ghost", "file-down")
        b.clicked.connect(lambda: ws.main.export_dialog(("entry", self.entry_id)))
        hl.addWidget(b)
        dup = IconButton("copy", "Duplicar registro")
        dup.clicked.connect(self._duplicate)
        hl.addWidget(dup)
        tr = IconButton("trash-2", "Mover para a lixeira")
        tr.clicked.connect(lambda: ws.trash_ref(("entry", self.entry_id)))
        hl.addWidget(tr)
        outer.addWidget(header)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll, 1)
        host = QWidget()
        host.setProperty("panel", "center")
        self.scroll.setWidget(host)
        hostl = QHBoxLayout(host)
        hostl.setContentsMargins(0, 0, 0, 0)
        hostl.addStretch(1)
        body = QWidget()
        body.setMaximumWidth(860)
        hostl.addWidget(body, 30)
        hostl.addStretch(1)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(32, 24, 32, 32)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(20)
        self.image = RoundedImage(150, 190, 12, "user")
        self.image.setToolTip("Imagem principal — clique para trocar")
        self.image.clicked.connect(self._image_menu)
        top.addWidget(self.image, 0, Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(6)
        chips = QHBoxLayout()
        self.cat_chip = chip("")
        chips.addWidget(self.cat_chip)
        self.imp_chip = chip("")
        chips.addWidget(self.imp_chip)
        chips.addStretch(1)
        info.addLayout(chips)
        self.name = QLineEdit()
        self.name.setProperty("kind", "title")
        self.name.setPlaceholderText("Nome")
        self.name.editingFinished.connect(self._save_name)
        info.addWidget(self.name)
        self.aliases = QLineEdit()
        self.aliases.setProperty("kind", "flat")
        self.aliases.setPlaceholderText("Outros nomes e apelidos, separados por vírgula")
        self.aliases.editingFinished.connect(lambda: self._save("aliases", self.aliases.text().strip()))
        info.addWidget(self.aliases)
        self.summary = AutoTextEdit("Descrição curta (aparece nas listas e na pesquisa)", min_lines=2, kind="flat")
        self.summary.committed.connect(lambda t: self._save("summary", t.strip()))
        info.addWidget(self.summary)
        books_row = QHBoxLayout()
        books_row.setSpacing(6)
        lab = QLabel("Aparece em:")
        lab.setProperty("role", "muted")
        books_row.addWidget(lab)
        self.books_host = QWidget()
        self.books_flow = QHBoxLayout(self.books_host)
        self.books_flow.setContentsMargins(0, 0, 0, 0)
        self.books_flow.setSpacing(6)
        books_row.addWidget(self.books_host, 1)
        info.addLayout(books_row)
        info.addStretch(1)
        top.addLayout(info, 1)
        lay.addLayout(top)

        self.fields_title = section_label("Ficha")
        lay.addSpacing(8)
        frow = QHBoxLayout()
        frow.addWidget(self.fields_title)
        frow.addStretch(1)
        edit_fields = button("Editar campos da categoria", "link")
        edit_fields.clicked.connect(self._edit_category)
        frow.addWidget(edit_fields)
        lay.addLayout(frow)
        self.short_grid = QGridLayout()
        self.short_grid.setHorizontalSpacing(14)
        self.short_grid.setVerticalSpacing(8)
        lay.addLayout(self.short_grid)
        self.long_box = QVBoxLayout()
        self.long_box.setSpacing(6)
        lay.addLayout(self.long_box)

        lay.addSpacing(8)
        rel_row = QHBoxLayout()
        rel_row.addWidget(section_label("Relações"))
        rel_row.addStretch(1)
        add_rel = button("Nova relação", "link")
        add_rel.clicked.connect(lambda: self.relations.add() if self.relations else None)
        rel_row.addWidget(add_rel)
        lay.addLayout(rel_row)
        self.rel_host = QVBoxLayout()
        lay.addLayout(self.rel_host)
        self.relations = None
        lay.addSpacing(8)
        lay.addWidget(section_label("Imagens"))
        self.media = MediaStrip(ws)
        lay.addWidget(self.media)

        lay.addSpacing(8)
        notes_row = QHBoxLayout()
        notes_row.addWidget(section_label("Anotações livres"))
        notes_row.addStretch(1)
        hint = QLabel("Use [[Nome]] para citar outros registros")
        hint.setProperty("role", "hint")
        notes_row.addWidget(hint)
        lay.addLayout(notes_row)
        self.editor = RichEdit(self, "auto")
        self.editor.setPlaceholderText("Escreva livremente: história detalhada, curiosidades, falas marcantes…")
        self.editor.contentEdited.connect(self._edited)
        self.editor.linkActivated.connect(ws.open_link)
        self.editor.names_provider = ws.link_names
        lay.addWidget(self.editor)
        self.meta = QLabel("")
        self.meta.setProperty("role", "hint")
        lay.addWidget(self.meta)
        lay.addStretch(1)
        self.autosave = QTimer(self, singleShot=True, interval=int(ws.config.get("autosave_ms", 1000)))
        self.autosave.timeout.connect(self.save_content)
        self._new = False

    # ---- carregar --------------------------------------------------------------
    def load(self, ref, new: bool = False, **_kw) -> None:
        e = self.p.encyclopedia.get(ref[1])
        if not e:
            return
        self.entry_id = e["id"]
        self._new = new
        cat = self.p.encyclopedia.category(e["category_id"]) or {"name": "", "fields": [], "icon": "user",
                                                                 "color": "", "builtin": None}
        self.crumbs.setText(f"Enciclopédia  ›  {cat['name']}")
        self.cat_chip.setText(cat["name"].upper())
        color = cat["color"] or theme["accent"]
        c = QColor(color)
        self.cat_chip.setStyleSheet(f"QLabel {{ background: rgba({c.red()},{c.green()},{c.blue()},0.16); "
                                    f"color: {color}; }}")
        imp = (e["fields"] or {}).get("importance", "")
        self.imp_chip.setText(imp.upper())
        self.imp_chip.setVisible(bool(imp))
        self.image.placeholder_icon = cat["icon"]
        self.name.setText(e["name"])
        self.aliases.setText(e["aliases"])
        self.summary.set_value(e["summary"])
        self._load_image(e)
        self._build_fields(cat, e)
        self._load_books()
        self.media.set_ref(("entry", self.entry_id))
        self._load_relations(e)
        st = EditorStyle.from_settings({**self.p.setting("editor"), "indent": 0, "line_height": 150,
                                        "paragraph_spacing": 6, "align": "left"}, self.p.setting("separator"))
        st.size = max(10.5, st.size - 1.5)
        doc = make_document(e["content"], st, self, self.ws.link_exists)
        previous = self.editor.document()
        ours = previous is not None and previous is not doc and previous.parent() is self
        self.editor.set_style(st)
        self.editor.set_doc(doc)
        if ours:
            previous.deleteLater()
        self._dirty = False
        self.meta.setText(f"Criado {human_datetime(e['created_at'])} · modificado {human_datetime(e['updated_at'])}")
        self.scroll.verticalScrollBar().setValue(0)
        if new:
            QTimer.singleShot(0, self, lambda: (self.name.setFocus(), self.name.selectAll()))

    def reload(self) -> None:
        if self.entry_id:
            self.commit()
            self.load(("entry", self.entry_id))

    def _load_image(self, e: dict) -> None:
        m = self.p.media.get(e["image_id"]) if e["image_id"] else None
        if m and not m["trashed_at"]:
            self.image.set_path(self.p.media.thumb_path(m) or self.p.media.abs_path(m))
        else:
            self.image.set_path(None)

    def _build_fields(self, cat: dict, e: dict) -> None:
        clear_layout(self.short_grid)
        clear_layout(self.long_box)
        self.field_widgets = {}
        values = e["fields"] or {}
        shorts = [f for f in cat["fields"] if not f["type"].startswith("long")]
        longs = [f for f in cat["fields"] if f["type"].startswith("long")]
        for i, f in enumerate(shorts):
            lab = QLabel(f["label"])
            lab.setProperty("role", "muted")
            if f["type"].startswith("choice"):
                w = QComboBox()
                w.setEditable(True)
                opts = [o for o in f["type"].partition(":")[2].split("|") if o]
                w.addItems([""] + opts)
                w.setCurrentText(values.get(f["key"], ""))
                w.lineEdit().setPlaceholderText("—")
                w.activated.connect(lambda _i, k=f["key"], ww=w: self._save_field(k, ww.currentText()))
                w.lineEdit().editingFinished.connect(lambda k=f["key"], ww=w: self._save_field(k, ww.currentText()))
            else:
                w = QLineEdit(values.get(f["key"], ""))
                w.setPlaceholderText("—")
                w.editingFinished.connect(lambda k=f["key"], ww=w: self._save_field(k, ww.text()))
            self.field_widgets[f["key"]] = w
            row, col = divmod(i, 2)
            self.short_grid.addWidget(lab, row * 2, col)
            self.short_grid.addWidget(w, row * 2 + 1, col)
        self.short_grid.setColumnStretch(0, 1)
        self.short_grid.setColumnStretch(1, 1)
        for f in longs:
            lab = QLabel(f["label"])
            lab.setProperty("role", "h3")
            w = AutoTextEdit(f"{f['label']}…", min_lines=2)
            w.set_value(values.get(f["key"], ""))
            w.committed.connect(lambda t, k=f["key"]: self._save_field(k, t))
            self.field_widgets[f["key"]] = w
            self.long_box.addSpacing(4)
            self.long_box.addWidget(lab)
            self.long_box.addWidget(w)
        # valores de campos removidos da categoria continuam visíveis
        known = {f["key"] for f in cat["fields"]}
        orphans = {k: v for k, v in values.items() if k not in known and v}
        for k, v in orphans.items():
            lab = QLabel(f"{k} (campo removido da categoria)")
            lab.setProperty("role", "faint")
            w = AutoTextEdit("", min_lines=1)
            w.set_value(v)
            w.committed.connect(lambda t, kk=k: self._save_field(kk, t))
            self.field_widgets[k] = w
            self.long_box.addWidget(lab)
            self.long_box.addWidget(w)
        self.fields_title.setVisible(bool(cat["fields"]) or bool(orphans))

    def _load_relations(self, e: dict | None = None) -> None:
        from ..inspector.boxes import RelationsBox
        e = e or self.p.encyclopedia.get(self.entry_id)
        clear_layout(self.rel_host)
        if not e:
            return
        self.relations = RelationsBox(self.ws, ("entry", self.entry_id), e["name"])
        self.rel_host.addWidget(self.relations)

    def _load_books(self) -> None:
        clear_layout(self.books_flow)
        if self.entry_id is None:
            return
        for bid in self.p.encyclopedia.books_of(self.entry_id):
            node = self.p.manuscript.get(bid)
            if node:
                b = QToolButton()
                b.setProperty("kind", "chip")
                b.setText(node["title"])
                b.setIcon(icons.icon("book"))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, i=bid: self.ws.open(("node", i)))
                self.books_flow.addWidget(b)
        books = self.p.manuscript.books()
        edit = QToolButton()
        edit.setProperty("kind", "chip")
        edit.setText("Escolher livros…" if books else "Nenhum livro no projeto")
        edit.setEnabled(bool(books))
        edit.setIcon(icons.icon("pencil"))
        edit.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        edit.setCursor(Qt.CursorShape.PointingHandCursor)
        edit.clicked.connect(self._choose_books)
        self.books_flow.addWidget(edit)
        self.books_flow.addStretch(1)

    def _choose_books(self) -> None:
        from ..dialogs.pickers import MultiPickDialog
        current = {("node", b) for b in self.p.encyclopedia.books_of(self.entry_id)}
        books = self.p.manuscript.books()
        res = MultiPickDialog.pick(self, self.p, "Em quais livros este registro aparece?", {"book"}, current,
                                   "Personagens, locais e objetos podem aparecer em vários livros do universo.")
        if res is None:
            return
        book_ids = {b["id"] for b in books}
        self.p.encyclopedia.set_books(self.entry_id, [i for t, i in res if t == "node" and i in book_ids])
        self._load_books()

    # ---- gravação ---------------------------------------------------------------
    def _save(self, key: str, value: str) -> None:
        if self.entry_id is None:
            return
        e = self.p.encyclopedia.get(self.entry_id)
        if e and e.get(key) != value:
            self.p.encyclopedia.update(self.entry_id, **{key: value})

    def _save_name(self) -> None:
        name = self.name.text().strip()
        if name:
            self._save("name", name)

    def _save_field(self, key: str, value: str) -> None:
        if self.entry_id is None:
            return
        self.p.encyclopedia.set_field(self.entry_id, key, value)
        if key == "importance":
            self.imp_chip.setText(value.upper())
            self.imp_chip.setVisible(bool(value))

    def _edited(self) -> None:
        self._dirty = True
        self.ws.bottom.set_saved("dirty")
        self.autosave.start()

    def save_content(self) -> None:
        if self.entry_id is None or not self._dirty:
            return
        doc = self.editor.document()
        self.p.encyclopedia.save_content(self.entry_id, document_html(doc), document_plain(doc))
        self._dirty = False
        from datetime import datetime
        self.ws.bottom.set_saved("saved", datetime.now().strftime("%H:%M"))

    def commit(self) -> None:
        if self.entry_id is None:
            return
        self.autosave.stop()
        if self.name.hasFocus():
            self._save_name()
        if self.aliases.hasFocus():
            self._save("aliases", self.aliases.text().strip())
        self.summary.flush()
        for key, w in self.field_widgets.items():
            if isinstance(w, AutoTextEdit):
                w.flush()
            elif isinstance(w, QLineEdit) and w.hasFocus():
                self._save_field(key, w.text())
            elif isinstance(w, QComboBox) and w.lineEdit() and w.lineEdit().hasFocus():
                self._save_field(key, w.currentText())
        self.save_content()

    # ---- imagem principal --------------------------------------------------------
    def _image_menu(self) -> None:
        m = QMenu(self)
        m.addAction(icons.icon("upload"), "Importar do computador…", self._import_main)
        m.addAction(icons.icon("images"), "Escolher da galeria…", self._pick_main)
        e = self.p.encyclopedia.get(self.entry_id)
        if e and e["image_id"]:
            m.addAction(icons.icon("eye"), "Ver em tamanho grande",
                        lambda: self.ws.view("gallery").view_image(e["image_id"]))
            m.addSeparator()
            m.addAction(icons.icon("x"), "Remover imagem principal",
                        lambda: self.p.encyclopedia.update(self.entry_id, image_id=None))
        m.exec(self.image.mapToGlobal(self.image.rect().bottomLeft()))
        m.deleteLater()

    def _import_main(self) -> None:
        from ..dialogs.media_picker import import_images
        e = self.p.encyclopedia.get(self.entry_id)
        cat = self.p.encyclopedia.category(e["category_id"]) if e else None
        ids = import_images(self, self.p, cat["name"] if cat else "", multiple=False)
        if ids:
            self.p.media.link(ids[0], "entry", self.entry_id)
            self.p.encyclopedia.update(self.entry_id, image_id=ids[0])

    def _pick_main(self) -> None:
        from ..dialogs.media_picker import MediaPickDialog
        d = MediaPickDialog(self, self.p, multi=False)
        if exec_dialog(d) and d.selected_ids():
            mid = d.selected_ids()[0]
            self.p.media.link(mid, "entry", self.entry_id)
            self.p.encyclopedia.update(self.entry_id, image_id=mid)

    def _edit_category(self) -> None:
        e = self.p.encyclopedia.get(self.entry_id)
        if e:
            self.commit()
            self.ws.panel("encyclopedia").edit_category(e["category_id"])

    def _duplicate(self) -> None:
        self.commit()
        nid = self.p.encyclopedia.duplicate(self.entry_id)
        self.ws.open(("entry", nid))

    def on_project_event(self, topic: str, data: dict) -> None:
        if self.entry_id is None or self.ws.current_view() is not self:
            return
        if topic == "entry" and data.get("id") == self.entry_id:
            fields = data.get("fields", set())
            if "image_id" in fields:
                e = self.p.encyclopedia.get(self.entry_id)
                if e:
                    self._load_image(e)
                self.media.refresh()
            if "books" in fields:
                self._load_books()
        elif topic in ("media", "media_links"):
            self.media.refresh()
            e = self.p.encyclopedia.get(self.entry_id)
            if e:
                self._load_image(e)
        elif topic == "tree":
            self._load_books()
        elif topic == "categories":
            QTimer.singleShot(0, self, self.reload)
        elif topic == "relations":
            self._load_books()
            if self.relations is not None:
                QTimer.singleShot(0, self, self.relations.refresh)


# ---- página da categoria ----------------------------------------------------------
class EntryCardDelegate(QStyledItemDelegate):
    W, H = 200, 236

    def __init__(self, view: "CategoryView") -> None:
        super().__init__(view)
        self.view = view

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(self.W + 12, self.H + 12)

    def paint(self, p: QPainter, option, index: QModelIndex) -> None:
        info = index.data(Qt.ItemDataRole.UserRole + 1) or {}
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(option.rect).adjusted(6, 6, -6, -6)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        sel = bool(option.state & QStyle.StateFlag.State_Selected)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.fillPath(path, theme.color("bg3"))
        p.setPen(theme.color("accent" if sel else ("faint" if hover else "border")))
        p.drawPath(path)
        img_r = QRectF(r.left(), r.top(), r.width(), 140)
        clip = QPainterPath()
        clip.setFillRule(Qt.FillRule.WindingFill)
        clip.addRoundedRect(img_r, 10, 10)
        clip.addRect(QRectF(img_r.left(), img_r.top() + 20, img_r.width(), img_r.height() - 20))
        pm = self.view.thumb(info)
        p.save()
        p.setClipPath(clip)
        if pm is not None:
            dpr = p.device().devicePixelRatioF()
            scaled = pm.scaled((img_r.size() * dpr).toSize(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                               Qt.TransformationMode.SmoothTransformation)
            sx = (scaled.width() / dpr - img_r.width()) / 2
            sy = (scaled.height() / dpr - img_r.height()) / 2
            scaled.setDevicePixelRatio(dpr)
            p.drawPixmap(int(img_r.left() - sx), int(img_r.top() - sy), scaled)
        else:
            p.fillRect(img_r, theme.color("bg4"))
            ic = icons.render(info.get("icon", "user"), 36, info.get("color") or theme["faint"], 1.5,
                              p.device().devicePixelRatioF())
            p.drawPixmap(int(img_r.center().x() - 18), int(img_r.center().y() - 18), ic)
        p.restore()
        x = r.left() + 12
        y = img_r.bottom() + 10
        f = QFont("Literata")
        f.setPointSizeF(option.font.pointSizeF() + 1.5)
        p.setFont(f)
        p.setPen(theme.color("text"))
        fm = QFontMetrics(f)
        p.drawText(QRectF(x, y, r.width() - 24, fm.height()), Qt.AlignmentFlag.AlignLeft,
                   fm.elidedText(info.get("name", ""), Qt.TextElideMode.ElideRight, int(r.width() - 24)))
        y += fm.height() + 2
        small = QFont(option.font)
        small.setPointSizeF(option.font.pointSizeF() - 1)
        p.setFont(small)
        fms = QFontMetrics(small)
        if info.get("importance"):
            p.setPen(QColor(info.get("color") or theme["accent"]))
            p.drawText(QRectF(x, y, r.width() - 24, fms.height()), Qt.AlignmentFlag.AlignLeft,
                       info["importance"].upper())
            y += fms.height() + 1
        p.setPen(theme.color("text2"))
        text = info.get("summary") or ""
        rect = QRectF(x, y, r.width() - 24, r.bottom() - y - 8)
        if text:
            from ..widgets.cardboard import CardDelegate
            CardDelegate._draw_wrapped(p, text, rect, small)
        p.restore()


class CategoryView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.cat_id: int | None = None
        self._thumbs: dict[int, QPixmap] = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header, self.crumbs, hl = _header(ws, self)
        b = button("Editar categoria…", "ghost", "pencil")
        b.clicked.connect(lambda: ws.panel("encyclopedia").edit_category(self.cat_id))
        hl.addWidget(b)
        b = button("Exportar…", "ghost", "file-down")
        b.clicked.connect(lambda: ws.main.export_dialog(("category", self.cat_id)))
        hl.addWidget(b)
        outer.addWidget(header)
        body = QWidget()
        body.setProperty("panel", "center")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(32, 22, 32, 16)
        lay.setSpacing(10)
        top = QHBoxLayout()
        self.icon = QLabel()
        top.addWidget(self.icon)
        self.title = QLabel("")
        self.title.setProperty("role", "h1")
        top.addWidget(self.title)
        top.addStretch(1)
        self.new_btn = button("Novo registro", "primary", "plus")
        self.new_btn.clicked.connect(lambda: ws.panel("encyclopedia").new_entry(self.cat_id))
        top.addWidget(self.new_btn)
        lay.addLayout(top)
        row = QHBoxLayout()
        self.count = QLabel("")
        self.count.setProperty("role", "muted")
        row.addWidget(self.count)
        row.addStretch(1)
        self.filter = SearchField("Filtrar…")
        self.filter.setFixedWidth(240)
        self.filter.textChanged.connect(lambda _t: self.refresh())
        row.addWidget(self.filter)
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.setProperty("kind", "cards")
        self.list.setViewMode(QListView.ViewMode.ListMode)
        self.list.setFlow(QListView.Flow.LeftToRight)
        self.list.setWrapping(True)
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setUniformItemSizes(True)
        self.list.setMouseTracking(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setItemDelegate(EntryCardDelegate(self))
        self.list.itemDoubleClicked.connect(lambda it: ws.open(("entry", it.data(Qt.ItemDataRole.UserRole))))
        self.list.itemClicked.connect(lambda it: ws.open(("entry", it.data(Qt.ItemDataRole.UserRole))))
        lay.addWidget(self.list, 1)
        outer.addWidget(body, 1)
        self._timer = QTimer(self, singleShot=True, interval=80)
        self._timer.timeout.connect(self.refresh)

    def thumb(self, info: dict) -> QPixmap | None:
        mid = info.get("image_id")
        if not mid:
            return None
        if mid not in self._thumbs:
            path = self.p.media.thumb_path(mid)
            self._thumbs[mid] = QPixmap(str(path)) if path else QPixmap()
        pm = self._thumbs[mid]
        return None if pm.isNull() else pm

    def load(self, ref, **_kw) -> None:
        self.cat_id = ref[1]
        self.filter.blockSignals(True)
        self.filter.clear()
        self.filter.blockSignals(False)
        self.refresh()

    def reload(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        cat = self.p.encyclopedia.category(self.cat_id) if self.cat_id else None
        if not cat:
            return
        self.crumbs.setText(f"Enciclopédia  ›  {cat['name']}")
        self.title.setText(cat["name"])
        self.icon.setPixmap(icons.render(cat["icon"], 28, cat["color"] or theme["accent"], None,
                                         self.devicePixelRatioF()))
        entries = self.p.encyclopedia.entries(self.cat_id)
        q = fold(self.filter.text().strip())
        if q:
            entries = [e for e in entries if q in fold(e["name"] + " " + e["summary"] + " " + e["aliases"])]
        imp_order = {"Principal": 0, "Secundário": 1, "Figurante": 2}
        entries.sort(key=lambda e: (imp_order.get((e["fields"] or {}).get("importance", ""), 1), fold(e["name"])))
        self.count.setText(plural(len(entries), "registro"))
        self.list.clear()
        for e in entries:
            it = QListWidgetItem()
            it.setData(Qt.ItemDataRole.UserRole, e["id"])
            it.setData(Qt.ItemDataRole.UserRole + 1, {
                "name": e["name"], "summary": e["summary"], "image_id": e["image_id"], "icon": cat["icon"],
                "color": cat["color"], "importance": (e["fields"] or {}).get("importance", "")})
            it.setToolTip(e["name"])
            self.list.addItem(it)

    def on_project_event(self, topic: str, data: dict) -> None:
        if self.ws.current_view() is not self:
            return
        if topic in ("entries", "entry", "categories", "media", "media_links"):
            if topic in ("media", "media_links"):
                self._thumbs.clear()
            self._timer.start()
