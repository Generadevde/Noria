"""Painel direito: propriedades, informações, notas e referências do item aberto."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from ...core.manuscript import KIND_LABELS, STATUSES
from ...core.notes import NOTE_TYPES
from ...core.text import format_int, human_datetime, plural
from ...core.timeline import format_date
from .. import icons
from ..theme import LABEL_COLORS, theme
from ..widgets import (AutoTextEdit, Collapsible, ColorSwatches, ElidedLabel, IconButton, RoundedImage, button,
                       clear_layout)
from .boxes import (HistoryBox, InfoGrid, ItemRow, LinkedNotesBox, MentionsBox, RelationsBox, WikiLinksBox, _empty)


class Inspector(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.ref: tuple = ("overview",)
        self.setProperty("panel", "side")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 10, 8, 4)
        self.head_icon = QLabel()
        hl.addWidget(self.head_icon)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.head_title = ElidedLabel("")
        self.head_title.setProperty("role", "panel-title")
        self.head_sub = ElidedLabel("")
        self.head_sub.setProperty("role", "hint")
        col.addWidget(self.head_title)
        col.addWidget(self.head_sub)
        hl.addLayout(col, 1)
        close = IconButton("panel-right", "Ocultar painel (F10)")
        close.clicked.connect(ws.toggle_right)
        hl.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        outer.addWidget(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll, 1)
        self.body = QWidget()
        self.body.setProperty("panel", "side")
        self.body.setMinimumWidth(10)
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(0, 0, 0, 12)
        self.lay.setSpacing(0)
        self.scroll.setWidget(self.body)
        self.boxes: dict[str, QWidget] = {}
        self.fields: list[AutoTextEdit] = []
        self._expanded: dict[str, bool] = dict(ws.config.get("inspector_sections", {}) or {})
        self._refresh_timer = QTimer(self, singleShot=True, interval=80)
        self._refresh_timer.timeout.connect(self._refresh_boxes)
        self._pending: set[str] = set()
        self._theme_timer = QTimer(self, singleShot=True, interval=0)
        self._theme_timer.timeout.connect(self.refresh)
        theme.changed.connect(self._theme_timer.start)

    # ---- montagem --------------------------------------------------------------------
    def _section(self, key: str, title: str, content: QWidget | None = None, default: bool = True) -> Collapsible:
        sec = Collapsible(title, content, self._expanded.get(key, default))
        sec.toggled.connect(lambda v, k=key: self._remember(k, v))
        self.lay.addWidget(sec)
        return sec

    def _remember(self, key: str, value: bool) -> None:
        self._expanded[key] = value
        self.ws.config.set("inspector_sections", self._expanded)

    @staticmethod
    def _form(widget: QWidget) -> QFormLayout:
        form = QFormLayout(widget)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(8)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return form

    @staticmethod
    def _shrink(*widgets: QWidget) -> None:
        for w in widgets:
            w.setMinimumWidth(60)

    def _set_head(self, icon_name: str, title: str, sub: str, color: str | None = None) -> None:
        self.head_icon.setPixmap(icons.render(icon_name, 18, color or theme["accent"], None,
                                              self.devicePixelRatioF()))
        self.head_title.setText(title)
        self.head_sub.setText(sub)

    def commit(self) -> None:
        for f in self.fields:
            try:
                f.flush()
            except RuntimeError:
                pass

    def refresh(self) -> None:
        self.show_for(self.ref)

    def show_for(self, ref: tuple) -> None:
        self.commit()
        scroll = self.scroll.verticalScrollBar().value() if ref == self.ref else 0
        self.ref = tuple(ref)
        self.fields = []
        self.boxes = {}
        clear_layout(self.lay)
        kind = ref[0]
        try:
            if kind == "node":
                self._node(ref[1])
            elif kind == "entry":
                self._entry(ref[1])
            elif kind == "note":
                self._note(ref[1])
            elif kind == "event":
                self._event(ref[1])
            elif kind == "media":
                self._media(ref[1])
            elif kind == "category":
                self._category(ref[1])
            elif kind == "timeline":
                self._timeline()
            else:
                self._project()
        except Exception:
            import traceback
            traceback.print_exc()
        self.lay.addStretch(1)
        QTimer.singleShot(0, self, lambda: self.scroll.verticalScrollBar().setValue(scroll))

    # ---- itens do manuscrito ---------------------------------------------------------
    def _node(self, nid: int) -> None:
        p = self.p
        node = p.manuscript.get(nid)
        if not node:
            return
        from ...core.manuscript import KIND_ICONS
        self._set_head(KIND_ICONS.get(node["kind"], "file"), node["title"], KIND_LABELS.get(node["kind"], ""),
                       node["label_color"] or None)
        syn = AutoTextEdit("Resumo do que acontece aqui…", min_lines=3)
        syn.set_value(node["synopsis"])
        syn.committed.connect(lambda t: p.manuscript.update(nid, synopsis=t))
        self.fields.append(syn)
        self._section("synopsis", "Sinopse", syn)

        props = QWidget()
        form = self._form(props)
        status = QComboBox()
        for key, label in STATUSES:
            status.addItem(label, key)
        status.setCurrentIndex(max(0, status.findData(node["status"])))
        status.activated.connect(lambda i: p.manuscript.update(nid, status=status.itemData(i)))
        form.addRow("Estado", status)
        sw = ColorSwatches(LABEL_COLORS, allow_none=True, size=14)
        sw.set_current(node["label_color"])
        sw.colorChosen.connect(lambda c: p.manuscript.update(nid, label_color=c))
        form.addRow("Etiqueta", sw)
        goal = QSpinBox()
        goal.setRange(0, 2_000_000)
        goal.setSingleStep(500)
        goal.setSpecialValueText("Sem meta")
        goal.setSuffix(" palavras")
        goal.setValue(int(node["word_goal"] or 0))
        self._shrink(status, goal)
        goal.editingFinished.connect(lambda: p.manuscript.update(nid, word_goal=goal.value()))
        form.addRow("Meta", goal)
        words = p.manuscript.subtree_words(nid)
        if node["word_goal"]:
            bar = QProgressBar()
            bar.setMaximum(int(node["word_goal"]))
            bar.setValue(min(words, int(node["word_goal"])))
            bar.setTextVisible(False)
            pct = QLabel(f"{format_int(words)} de {format_int(node['word_goal'])} "
                         f"({min(100, round(words * 100 / node['word_goal']))}%)")
            pct.setProperty("role", "hint")
            box = QVBoxLayout()
            box.addWidget(bar)
            box.addWidget(pct)
            form.addRow("", box)
        exp = QCheckBox("Incluir na exportação")
        exp.setChecked(bool(node["include_export"]))
        exp.toggled.connect(lambda v: p.manuscript.update(nid, include_export=v))
        form.addRow("", exp)
        self._section("props", "Propriedades", props)

        if node["kind"] in ("book",):
            books_info = QWidget()
            bl = QVBoxLayout(books_info)
            bl.setContentsMargins(0, 0, 0, 0)
            ents = p.encyclopedia.entries(book_id=nid)
            evs = p.timeline.events(book_id=nid)
            b1 = button(f"{plural(len(ents), 'registro')} da enciclopédia", "link")
            b1.setToolTip("Mostrar na enciclopédia só os registros que aparecem neste livro")
            b1.clicked.connect(lambda: self.ws.show_panel("encyclopedia").set_book_filter(nid))
            b2 = button(f"{plural(len(evs), 'acontecimento')} na cronologia", "link")
            b2.setToolTip("Abrir a cronologia deste livro")
            b2.clicked.connect(lambda: (self.ws.show_panel("timeline"), self.ws.open(("timeline",), book_id=nid)))
            bl.addWidget(b1)
            bl.addWidget(b2)
            self._section("book_universe", "Neste livro", books_info)

        quick = AutoTextEdit("Anotações rápidas sobre este texto…", min_lines=3)
        quick.set_value(node["notes"])
        quick.committed.connect(lambda t: p.manuscript.update(nid, notes=t))
        self.fields.append(quick)
        self._section("quick_notes", "Anotações", quick)

        ref = ("node", nid)
        self._linked_sections(ref, node["title"])
        if node["kind"] not in ("book", "part", "folder"):
            wl = WikiLinksBox(self.ws, ref)
            self.boxes["wiki"] = wl
            self._section("wiki", "Citados no texto", wl, default=True)
            hist = HistoryBox(self.ws, ref)
            self.boxes["history"] = hist
            sec = self._section("history", "Histórico de versões", hist, default=False)
            sec.add_action("save", "Guardar uma versão agora (Ctrl+S)", self._save_version)
        info = InfoGrid([
            ("Tipo", KIND_LABELS.get(node["kind"], "")),
            ("Palavras", format_int(words)),
            ("Caracteres", format_int(node["char_count"])) if node["kind"] not in ("book", "part", "folder") else
            ("Itens", format_int(len(p.manuscript.descendant_ids(nid)))),
            ("Criado", human_datetime(node["created_at"])),
            ("Modificado", human_datetime(node["updated_at"])),
        ])
        self.boxes["info"] = info
        self._section("info", "Informações", info, default=False)

    def _save_version(self) -> None:
        v = self.ws.current_view()
        if hasattr(v, "save_version"):
            v.save_version()

    def _linked_sections(self, ref: tuple, title: str) -> None:
        rel = RelationsBox(self.ws, ref, title)
        self.boxes["relations"] = rel
        sec = self._section("relations", "Relações e referências", rel)
        sec.add_action("plus", "Nova relação", rel.add)
        notes = LinkedNotesBox(self.ws, ref)
        self.boxes["notes"] = notes
        sec = self._section("linked_notes", "Notas vinculadas", notes)
        sec.add_action("link", "Vincular nota existente", notes.link_existing)
        sec.add_action("plus", "Nova nota vinculada", notes.new_note)

    # ---- enciclopédia ------------------------------------------------------------
    def _entry(self, eid: int) -> None:
        p = self.p
        e = p.encyclopedia.get(eid)
        if not e:
            return
        cat = p.encyclopedia.category(e["category_id"]) or {"name": "", "icon": "user", "color": ""}
        self._set_head(cat["icon"], e["name"], cat["name"], cat["color"] or None)
        notes = LinkedNotesBox(self.ws, ("entry", eid))
        self.boxes["notes"] = notes
        sec = self._section("linked_notes", "Notas vinculadas", notes)
        sec.add_action("link", "Vincular nota existente", notes.link_existing)
        sec.add_action("plus", "Nova nota vinculada", notes.new_note)
        men = MentionsBox(self.ws, eid)
        self.boxes["mentions"] = men
        self._section("mentions", "Mencionado em", men)
        info = InfoGrid([("Categoria", cat["name"]), ("Criado", human_datetime(e["created_at"])),
                         ("Modificado", human_datetime(e["updated_at"]))])
        self._section("info", "Informações", info, default=False)

    def _category(self, cid: int) -> None:
        cat = self.p.encyclopedia.category(cid)
        if not cat:
            self._project()
            return
        self._set_head(cat["icon"], cat["name"], "Categoria da enciclopédia", cat["color"] or None)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(_empty(f"{plural(len(self.p.encyclopedia.entries(cid)), 'registro')}. Campos da ficha: "
                             + ", ".join(f["label"] for f in cat["fields"])))
        b = button("Editar categoria e campos…", "ghost", "pencil")
        b.clicked.connect(lambda: self.ws.panel("encyclopedia").edit_category(cid))
        lay.addWidget(b)
        self._section("category", "Categoria", w)

    # ---- notas --------------------------------------------------------------------------
    def _note(self, nid: int) -> None:
        p = self.p
        n = p.notes.get(nid)
        if not n:
            return
        from ...core.notes import NOTE_TYPE_ICONS, NOTE_TYPE_LABELS
        self._set_head(NOTE_TYPE_ICONS.get(n["note_type"], "sticky-note"), n["title"],
                       NOTE_TYPE_LABELS.get(n["note_type"], "Nota"))
        props = QWidget()
        form = self._form(props)
        typ = QComboBox()
        for key, label, icon_name in NOTE_TYPES:
            typ.addItem(icons.icon(icon_name), label, key)
        typ.setCurrentIndex(max(0, typ.findData(n["note_type"])))
        typ.activated.connect(lambda i: p.notes.update(nid, note_type=typ.itemData(i)))
        form.addRow("Tipo", typ)
        pin = QCheckBox("Fixar no topo da lista")
        pin.setChecked(bool(n["pinned"]))
        pin.toggled.connect(lambda v: p.notes.update(nid, pinned=v))
        form.addRow("", pin)
        self._section("note_props", "Propriedades", props)
        rel = RelationsBox(self.ws, ("note", nid), n["title"])
        self.boxes["relations"] = rel
        sec = self._section("note_links", "Vinculada a", rel)
        sec.add_action("plus", "Vincular a um capítulo, personagem, local…", rel.add)
        wl = WikiLinksBox(self.ws, ("note", nid))
        self.boxes["wiki"] = wl
        self._section("wiki", "Citados no texto", wl, default=False)
        hist = HistoryBox(self.ws, ("note", nid))
        self.boxes["history"] = hist
        self._section("history", "Histórico de versões", hist, default=False)
        self._section("info", "Informações", InfoGrid([("Criada", human_datetime(n["created_at"])),
                                                       ("Modificada", human_datetime(n["updated_at"]))]), default=False)

    # ---- cronologia ----------------------------------------------------------------------
    def _event(self, evid: int) -> None:
        p = self.p
        ev = p.timeline.get(evid)
        if not ev:
            self._timeline()
            return
        tl = p.timeline.get_timeline(ev["timeline_id"]) or {"name": "", "color": ""}
        self._set_head("milestone", ev["title"], format_date(ev["year"], ev["month"], ev["day"], ev["date_label"]),
                       ev["color"] or tl["color"] or None)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        era = p.timeline.era_for(ev["year"], ev["timeline_id"])
        rows = [("Linha", tl["name"]), ("Data", format_date(ev["year"], ev["month"], ev["day"], ev["date_label"]))]
        if era:
            rows.append(("Era", era["name"]))
        if ev["category"]:
            rows.append(("Categoria", ev["category"]))
        books = [p.manuscript.get(b)["title"] for b in p.timeline.books(evid) if p.manuscript.get(b)]
        if books:
            rows.append(("Livros", ", ".join(books)))
        lay.addWidget(InfoGrid(rows))
        if ev["description"]:
            d = QLabel(ev["description"])
            d.setWordWrap(True)
            lay.addWidget(d)
        b = button("Editar acontecimento…", "ghost", "pencil")
        b.clicked.connect(lambda: self.ws.view("timeline").edit_event(evid))
        lay.addWidget(b)
        self._section("event", "Acontecimento", w)
        people = QWidget()
        pl = QVBoxLayout(people)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(1)
        for eid in p.timeline.participants(evid) + p.timeline.places(evid):
            info = p.item_info("entry", eid)
            if info and info["active"]:
                row = ItemRow(info["icon"], info["title"], info["subtitle"], color=info.get("color") or None)
                row.clicked.connect(lambda i=eid: self.ws.open(("entry", i)))
                pl.addWidget(row)
        if not pl.count():
            pl.addWidget(_empty("Nenhum personagem ou local ligado. Use “Editar acontecimento”."))
        self._section("event_people", "Personagens e locais", people)
        self._linked_sections(("event", evid), ev["title"])

    def _timeline(self) -> None:
        self._set_head("calendar-range", "Cronologia", "Linhas temporais do universo e dos livros")
        tls = self.p.timeline.timelines()
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(_empty("Clique num acontecimento para ver os detalhes aqui. Duplo clique edita. "
                             "Linhas temporais podem ser do universo inteiro ou de um livro específico."))
        for t in tls:
            book = self.p.manuscript.get(t["book_id"]) if t.get("book_id") else None
            lay.addWidget(ItemRow("calendar-range", t["name"],
                                  f"{plural(t['count'], 'acontecimento')} · "
                                  + (f"livro “{book['title']}”" if book else "universo"), color=t["color"]))
        self._section("timelines", "Linhas temporais", w)

    # ---- mídia ----------------------------------------------------------------------
    def _media(self, mid: int) -> None:
        p = self.p
        m = p.media.get(mid)
        if not m:
            self._project()
            return
        self._set_head("image" if m["kind"] == "image" else "file", m["title"] or m["filename"],
                       "Imagem" if m["kind"] == "image" else "Arquivo")
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        if m["kind"] == "image":
            img = RoundedImage(230, 170, 8)
            img.set_path(p.media.thumb_path(m) or p.media.abs_path(m))
            img.clicked.connect(lambda: self.ws.view("gallery").view_image(mid))
            lay.addWidget(img, 0, Qt.AlignmentFlag.AlignHCenter)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        title = QLineEdit(m["title"])
        title.editingFinished.connect(lambda: p.media.update(mid, title=title.text().strip() or m["filename"]))
        form.addRow("Título", title)
        cat = QComboBox()
        cat.setEditable(True)
        cat.addItem("")
        cat.addItems(p.media.categories())
        cat.setCurrentText(m["category"])
        cat.lineEdit().editingFinished.connect(lambda: p.media.update(mid, category=cat.currentText().strip()))
        cat.activated.connect(lambda _i: p.media.update(mid, category=cat.currentText().strip()))
        form.addRow("Categoria", cat)
        lay.addLayout(form)
        desc = AutoTextEdit("Descrição ou fonte da imagem…", min_lines=2)
        desc.set_value(m["description"])
        desc.committed.connect(lambda t: p.media.update(mid, description=t))
        self.fields.append(desc)
        lay.addWidget(desc)
        row = QHBoxLayout()
        b1 = button("Abrir", "ghost", "external-link")
        b1.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p.media.abs_path(m)))))
        b2 = button("Salvar cópia…", "ghost", "download")
        b2.clicked.connect(lambda: self._save_copy(m))
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        lay.addLayout(row)
        if m["kind"] == "image":
            b3 = button("Usar como capa do projeto", "ghost", "image")
            b3.clicked.connect(lambda: (p.update_info(cover_id=mid),
                                        self.ws.bottom.show_message("Capa do projeto atualizada.")))
            lay.addWidget(b3)
        self._section("media", "Arquivo", w)
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(1)
        for t, i in p.media.links_of(mid):
            info = p.item_info(t, i)
            if info and info["active"]:
                row = ItemRow(info["icon"], info["title"], info["subtitle"], removable=True,
                              color=info.get("color") or None)
                row.clicked.connect(lambda tt=t, ii=i: self.ws.open((tt, ii)))
                row.removed.connect(lambda tt=t, ii=i: p.media.unlink(mid, tt, ii))
                ll.addWidget(row)
        if not ll.count():
            ll.addWidget(_empty("Ainda não associada a nenhum registro."))
        sec = self._section("media_links", "Associada a", links)
        sec.add_action("plus", "Associar a um personagem, local, capítulo…", lambda: self._link_media(mid))
        size_kb = (m["size"] or 0) / 1024
        rows = [("Arquivo", m["filename"]), ("Tamanho", f"{size_kb / 1024:.1f} MB" if size_kb > 1024 else
                                            f"{size_kb:.0f} KB")]
        if m["width"]:
            rows.append(("Dimensões", f"{m['width']} × {m['height']} px"))
        rows.append(("Importada", human_datetime(m["created_at"])))
        self._section("info", "Informações", InfoGrid(rows), default=False)

    def _link_media(self, mid: int) -> None:
        from ..dialogs.pickers import PickDialog
        r = PickDialog.pick(self, self.p, "Associar a…")
        if r:
            self.p.media.link(mid, r[0], r[1])

    def _save_copy(self, m: dict) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "Salvar cópia", m["filename"])
        if dest:
            import shutil
            shutil.copyfile(self.p.media.abs_path(m), dest)
            self.ws.bottom.show_message("Cópia salva.")

    # ---- projeto -------------------------------------------------------------------
    def _project(self) -> None:
        p = self.p
        info = p.info()
        self._set_head("feather", info["name"], info["genre"] or "Projeto")
        goals = QWidget()
        form = self._form(goals)
        daily = QSpinBox()
        daily.setRange(0, 100000)
        daily.setSingleStep(250)
        daily.setSpecialValueText("Sem meta")
        daily.setSuffix(" palavras")
        daily.setValue(int(p.setting("daily_goal") or 0))
        daily.editingFinished.connect(lambda: p.set_setting("daily_goal", daily.value()))
        form.addRow("Meta diária", daily)
        total = QSpinBox()
        total.setRange(0, 10_000_000)
        total.setSingleStep(5000)
        total.setSpecialValueText("Sem meta")
        total.setSuffix(" palavras")
        total.setValue(int(p.setting("project_goal") or 0))
        self._shrink(daily, total)
        total.editingFinished.connect(lambda: p.set_setting("project_goal", total.value()))
        form.addRow("Meta do projeto", total)
        self._section("goals", "Metas de escrita", goals)
        from ...core.backup import list_backups
        bks = list_backups(p.folder)
        bw = QWidget()
        bl = QVBoxLayout(bw)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(_empty(f"Último backup automático: {human_datetime(bks[0].created.isoformat(sep=' '))}"
                            if bks else "Nenhum backup ainda."))
        row = QHBoxLayout()
        b = button("Fazer backup agora", "ghost", "shield-check")
        b.clicked.connect(self.ws.main.backup_now)
        row.addWidget(b)
        row.addStretch(1)
        bl.addLayout(row)
        b2 = button("Backups e restauração…", "link")
        b2.clicked.connect(self.ws.main.backups_dialog)
        bl.addWidget(b2)
        self._section("backup", "Segurança", bw)
        self._section("info", "Informações", InfoGrid([
            ("Pasta", str(p.folder)), ("Criado", human_datetime(info["created_at"])),
            ("Modificado", human_datetime(info["modified_at"]))]), default=False)

    # ---- atualização --------------------------------------------------------------------
    def _refresh_boxes(self) -> None:
        pending, self._pending = self._pending, set()
        for key in pending:
            box = self.boxes.get(key)
            if box is not None and hasattr(box, "refresh"):
                try:
                    box.refresh()
                except RuntimeError:
                    pass

    def _editing(self) -> bool:
        from PySide6.QtWidgets import QApplication
        w = QApplication.focusWidget()
        while w is not None:
            if w is self.body:
                return True
            w = w.parentWidget()
        return False

    def _full_refresh(self) -> None:
        if not self._editing():
            QTimer.singleShot(0, self, self.refresh)

    def _queue(self, *keys: str) -> None:
        self._pending.update(keys)
        self._refresh_timer.start()

    def on_project_event(self, topic: str, data: dict) -> None:
        ref = self.ref
        if topic == "relations":
            items = data.get("items", set())
            if tuple(ref[:2]) in items or not items:
                self._queue("relations", "notes")
                if ref[0] == "event":
                    self._full_refresh()
        elif topic == "content" and ref[0] == "node" and data.get("id") == ref[1]:
            self._queue("history", "wiki")
        elif topic == "note" and ref[0] == "note" and data.get("id") == ref[1]:
            if "content" in data.get("fields", ()):
                self._queue("history", "wiki")
            if {"title", "note_type"} & set(data.get("fields", ())):
                n = self.p.notes.get(ref[1])
                if n:
                    self.head_title.setText(n["title"])
        elif topic == "notes":
            self._queue("notes")
        elif topic == "node" and ref[0] == "node" and data.get("id") == ref[1]:
            fields = data.get("fields", set())
            if fields & {"title", "label_color"}:
                node = self.p.manuscript.get(ref[1])
                if node:
                    self.head_title.setText(node["title"])
            if fields & {"word_goal"}:
                self._full_refresh()
        elif topic == "entry" and ref[0] == "entry" and data.get("id") == ref[1]:
            e = self.p.encyclopedia.get(ref[1])
            if e:
                self.head_title.setText(e["name"])
            if {"name", "aliases"} & set(data.get("fields", ())):
                self._queue("mentions")
        elif topic in ("timeline", "event") and ref[0] in ("event", "timeline"):
            self._full_refresh()
        elif topic in ("media", "media_links") and ref[0] == "media":
            self._full_refresh()
        elif topic in ("entries", "categories") and ref[0] in ("node", "note"):
            self._queue("wiki")
        elif topic == "project" and ref[0] == "overview":
            self._full_refresh()
