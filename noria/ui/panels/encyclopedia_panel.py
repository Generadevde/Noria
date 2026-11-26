"""Painel da enciclopédia: categorias e registros, com filtro por livro."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QMenu, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ...core.text import fold
from .. import icons
from ..theme import theme
from ..widgets import PanelHeader, SearchField
from ..widgets.common import exec_dialog

ROLE = Qt.ItemDataRole.UserRole


class EncyclopediaPanel(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "side")
        self._syncing = False
        self.cat_items: dict[int, QTreeWidgetItem] = {}
        self.entry_items: dict[int, QTreeWidgetItem] = {}
        self.book_filter: int | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = PanelHeader("Enciclopédia")
        self.add_btn = QToolButton()
        self.add_btn.setIcon(icons.icon("plus"))
        self.add_btn.setToolTip("Criar")
        self.add_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_menu = QMenu(self.add_btn)
        self.add_menu.aboutToShow.connect(self._fill_add_menu)
        self.add_btn.setMenu(self.add_menu)
        head.add_widget(self.add_btn)
        lay.addWidget(head)
        flt = QWidget()
        fl = QVBoxLayout(flt)
        fl.setContentsMargins(10, 0, 10, 6)
        fl.setSpacing(6)
        self.filter = SearchField("Filtrar registros…")
        self.filter.textChanged.connect(lambda _t: self.refresh())
        fl.addWidget(self.filter)
        self.book_combo = QComboBox()
        self.book_combo.setToolTip("Mostrar só os registros que aparecem num livro")
        self.book_combo.activated.connect(self._book_changed)
        fl.addWidget(self.book_combo)
        lay.addWidget(flt)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.currentItemChanged.connect(lambda cur, _p: self._clicked(cur, 0) if cur and not self._syncing
                                             else None)
        self.tree.itemExpanded.connect(lambda it: self._remember(it, True))
        self.tree.itemCollapsed.connect(lambda it: self._remember(it, False))
        lay.addWidget(self.tree, 1)
        self._expanded = dict(ws.config.get("enc_expanded", {}) or {})
        self._timer = QTimer(self, singleShot=True, interval=60)
        self._timer.timeout.connect(self.refresh)
        theme.changed.connect(self.refresh)
        self._fill_books()
        self.refresh()

    def _fill_books(self) -> None:
        self.book_combo.blockSignals(True)
        self.book_combo.clear()
        self.book_combo.addItem(icons.icon("globe"), "Todo o universo", None)
        for b in self.p.manuscript.books():
            self.book_combo.addItem(icons.icon("book"), b["title"], b["id"])
        idx = self.book_combo.findData(self.book_filter)
        self.book_combo.setCurrentIndex(max(0, idx))
        self.book_combo.setVisible(self.book_combo.count() > 2 or self.book_filter is not None)
        self.book_combo.blockSignals(False)

    def _book_changed(self, i: int) -> None:
        self.book_filter = self.book_combo.itemData(i)
        self.refresh()

    def set_book_filter(self, book_id: int | None) -> None:
        self.book_filter = book_id
        self._fill_books()
        self.book_combo.setVisible(True)
        self.refresh()

    def _remember(self, it: QTreeWidgetItem, value: bool) -> None:
        data = it.data(0, ROLE)
        if self._syncing or not data or data[0] != "category":
            return
        self._expanded[str(data[1])] = value
        self.ws.config.set("enc_expanded", self._expanded)

    def refresh(self) -> None:
        cur = self.tree.currentItem()
        cur_data = cur.data(0, ROLE) if cur else None
        self._syncing = True
        self.tree.clear()
        self.cat_items.clear()
        self.entry_items.clear()
        q = fold(self.filter.text().strip())
        for c in self.p.encyclopedia.categories():
            entries = self.p.encyclopedia.entries(c["id"], book_id=self.book_filter)
            if q:
                entries = [e for e in entries if q in fold(e["name"] + " " + (e["aliases"] or "") + " " +
                                                           (e["summary"] or ""))]
            cit = QTreeWidgetItem([f"{c['name']}"])
            cit.setIcon(0, icons.icon(c["icon"], fixed=c["color"] or None))
            cit.setData(0, ROLE, ("category", c["id"]))
            f = cit.font(0)
            f.setWeight(QFont.Weight.DemiBold)
            cit.setFont(0, f)
            cit.setToolTip(0, f"{len(entries)} registro(s)")
            cit.setText(0, f"{c['name']}  ·  {len(entries)}")
            self.tree.addTopLevelItem(cit)
            self.cat_items[c["id"]] = cit
            imp_order = {"Principal": 0, "Secundário": 1, "Figurante": 2}
            if c.get("builtin") == "characters":
                entries.sort(key=lambda e: (imp_order.get((e["fields"] or {}).get("importance", ""), 1), fold(e["name"])))
            for e in entries:
                it = QTreeWidgetItem([e["name"]])
                it.setData(0, ROLE, ("entry", e["id"]))
                importance = (e["fields"] or {}).get("importance", "")
                if importance == "Principal":
                    it.setIcon(0, icons.icon("star", fixed=c["color"] or theme["accent"]))
                    fe = it.font(0)
                    fe.setWeight(QFont.Weight.DemiBold)
                    it.setFont(0, fe)
                elif importance == "Figurante":
                    it.setIcon(0, icons.icon(c["icon"], "faint"))
                    it.setForeground(0, theme.color("muted"))
                else:
                    it.setIcon(0, icons.icon(c["icon"], "muted"))
                tip = e["name"]
                if importance:
                    tip += f" · {importance}"
                if e["summary"]:
                    tip += f"\n{e['summary']}"
                it.setToolTip(0, tip)
                cit.addChild(it)
                self.entry_items[e["id"]] = it
            cit.setExpanded(bool(q) or self._expanded.get(str(c["id"]), True))
        if cur_data:
            target = self.cat_items.get(cur_data[1]) if cur_data[0] == "category" else self.entry_items.get(cur_data[1])
            if target is not None:
                self.tree.setCurrentItem(target)
        self._syncing = False

    def select_ref(self, ref, **_kw) -> None:
        item = None
        if ref and ref[0] == "entry":
            item = self.entry_items.get(ref[1])
        elif ref and ref[0] == "category":
            item = self.cat_items.get(ref[1])
        self._syncing = True
        if item is not None:
            if item.parent():
                item.parent().setExpanded(True)
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
        else:
            self.tree.setCurrentItem(None)
            self.tree.clearSelection()
        self._syncing = False

    def _clicked(self, item: QTreeWidgetItem | None, _col: int) -> None:
        if item is None:
            return
        data = item.data(0, ROLE)
        if data and tuple(data) != self.ws.current:
            self.ws.open(tuple(data))

    def selected_category(self) -> int | None:
        it = self.tree.currentItem()
        if not it:
            return None
        data = it.data(0, ROLE)
        if data[0] == "category":
            return data[1]
        e = self.p.encyclopedia.get(data[1])
        return e["category_id"] if e else None

    def _fill_add_menu(self) -> None:
        m = self.add_menu
        m.clear()
        for c in self.p.encyclopedia.categories():
            m.addAction(icons.icon(c["icon"], fixed=c["color"] or None), f"Novo em {c['name']}",
                        lambda _=False, cid=c["id"]: self.new_entry(cid))
        m.addSeparator()
        m.addAction(icons.icon("folder-plus"), "Nova categoria personalizada…", self.new_category)

    def new_entry(self, category_id: int | None = None) -> None:
        cid = category_id or (self.ws.current[1] if self.ws.current[0] == "category" else None) or \
            self.selected_category()
        if cid is None:
            from ..dialogs.simple import choose_category
            cid = choose_category(self, self.p, "Em qual categoria criar o novo registro?")
            if cid is None:
                return
        eid = self.p.encyclopedia.create(cid, "")
        if self.book_filter:
            self.p.encyclopedia.set_books(eid, [self.book_filter])
        self.refresh()
        self.ws.open(("entry", eid), new=True)

    def new_category(self) -> None:
        from ..dialogs.category_dialog import CategoryDialog
        d = CategoryDialog(self, self.p)
        if exec_dialog(d) and d.cat_id:
            self.refresh()
            self.ws.open(("category", d.cat_id))

    def edit_category(self, cid: int) -> None:
        from ..dialogs.category_dialog import CategoryDialog
        if exec_dialog(CategoryDialog(self, self.p, cid)):
            self.refresh()
            v = self.ws.current_view()
            if hasattr(v, "reload"):
                v.reload()

    def _menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        m = QMenu(self)
        if item is None:
            m.addAction(icons.icon("folder-plus"), "Nova categoria…", self.new_category)
            m.exec(self.tree.viewport().mapToGlobal(pos))
            m.deleteLater()
            return
        kind, rid = item.data(0, ROLE)
        if kind == "category":
            m.addAction(icons.icon("plus"), "Novo registro", lambda: self.new_entry(rid))
            m.addAction(icons.icon("pencil"), "Editar categoria e campos…", lambda: self.edit_category(rid))
            m.addAction(icons.icon("chevron-up"), "Mover para cima", lambda: self._move_cat(rid, -1))
            m.addAction(icons.icon("chevron-down"), "Mover para baixo", lambda: self._move_cat(rid, 1))
            m.addAction(icons.icon("file-down"), "Exportar categoria…",
                        lambda: self.ws.main.export_dialog(("category", rid)))
            m.addSeparator()
            m.addAction(icons.icon("trash-2"), "Mover categoria para a lixeira",
                        lambda: self.ws.trash_ref(("category", rid)))
        else:
            m.addAction(icons.icon("external-link"), "Abrir", lambda: self.ws.open(("entry", rid)))
            m.addAction(icons.icon("copy"), "Duplicar", lambda: self._duplicate(rid))
            mv = m.addMenu(icons.icon("folder"), "Mover para a categoria")
            e = self.p.encyclopedia.get(rid)
            for c in self.p.encyclopedia.categories():
                if e and c["id"] != e["category_id"]:
                    mv.addAction(icons.icon(c["icon"], fixed=c["color"] or None), c["name"],
                                 lambda _=False, cid=c["id"]: self._move_entry(rid, cid))
            m.addAction(icons.icon("file-down"), "Exportar ficha…", lambda: self.ws.main.export_dialog(("entry", rid)))
            m.addSeparator()
            m.addAction(icons.icon("trash-2"), "Mover para a lixeira", lambda: self.ws.trash_ref(("entry", rid)))
        m.exec(self.tree.viewport().mapToGlobal(pos))
        m.deleteLater()

    def _move_cat(self, cid: int, delta: int) -> None:
        cats = [c["id"] for c in self.p.encyclopedia.categories()]
        i = cats.index(cid)
        self.p.encyclopedia.move_category(cid, max(0, min(len(cats) - 1, i + delta)))

    def _move_entry(self, eid: int, cid: int) -> None:
        self.ws.commit()
        self.p.encyclopedia.update(eid, category_id=cid)
        self.p.notify("entries", category_id=cid)
        if self.ws.current == ("entry", eid):
            self.ws.open(("entry", eid), push=False)

    def _duplicate(self, eid: int) -> None:
        self.ws.commit()
        new_id = self.p.encyclopedia.duplicate(eid)
        self.ws.open(("entry", new_id))

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("categories", "entries", "trash"):
            self._timer.start()
        elif topic == "entry" and data.get("fields", set()) & {"name", "summary", "fields", "category_id", "books",
                                                               "aliases"}:
            self._timer.start()
        elif topic in ("tree",):
            self._fill_books()
        elif topic == "relations" and self.book_filter:
            self._timer.start()
