"""Painel de notas: anotações, ideias, pesquisas, referências, inspirações e listas de tarefas."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QMenu, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ...core.notes import NOTE_TYPE_ICONS, NOTE_TYPE_LABELS, NOTE_TYPES
from ...core.text import fold, human_datetime
from .. import icons
from ..theme import theme
from ..widgets import PanelHeader, SearchField

ROLE = Qt.ItemDataRole.UserRole
Drop = QAbstractItemView.DropIndicatorPosition


class NotesTree(QTreeWidget):
    def __init__(self, panel: "NotesPanel") -> None:
        super().__init__(panel)
        self.panel = panel
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setIconSize(QSize(16, 16))
        self.setUniformRowHeights(True)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def _target(self, ev):
        dragged = self.currentItem()
        if dragged is None or dragged.data(0, ROLE) is None or dragged.data(0, ROLE)[0] != "tree":
            return None
        item = self.itemAt(ev.position().toPoint())
        ind = self.dropIndicatorPosition()
        if item is None:
            return None, 10 ** 6
        data = item.data(0, ROLE)
        if item is dragged or data is None or data[0] != "tree":
            return None
        kind = data[2]
        if ind == Drop.OnItem:
            if kind == "folder":
                return data[1], 10 ** 6
            ind = Drop.BelowItem
        par = item.parent()
        pid = par.data(0, ROLE)[1] if par is not None and par.data(0, ROLE) and par.data(0, ROLE)[0] == "tree" else None
        sibs = [par.child(i) for i in range(par.childCount())] if par is not None else \
            [self.topLevelItem(i) for i in range(self.topLevelItemCount())]
        sibs = [s for s in sibs if s is not dragged and s.data(0, ROLE) and s.data(0, ROLE)[0] == "tree"]
        idx = sibs.index(item) if item in sibs else len(sibs)
        if ind == Drop.BelowItem:
            idx += 1
        return pid, idx

    def dragMoveEvent(self, ev) -> None:  # noqa: N802
        super().dragMoveEvent(ev)
        if self._target(ev) is None:
            ev.ignore()
        else:
            ev.acceptProposedAction()

    def dropEvent(self, ev) -> None:  # noqa: N802
        t = self._target(ev)
        dragged = self.currentItem()
        ev.setDropAction(Qt.DropAction.IgnoreAction)
        ev.accept()
        if t is None or dragged is None:
            return
        nid = dragged.data(0, ROLE)[1]
        QTimer.singleShot(0, self, lambda: self.panel.move(nid, t[0], t[1]))

    def keyPressEvent(self, e) -> None:  # noqa: N802
        it = self.currentItem()
        data = it.data(0, ROLE) if it else None
        if data and e.key() == Qt.Key.Key_Delete:
            self.panel.trash(data[1])
            return
        super().keyPressEvent(e)


class NotesPanel(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "side")
        self._syncing = False
        self.items: dict[int, list[QTreeWidgetItem]] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = PanelHeader("Notas")
        add = QToolButton()
        add.setIcon(icons.icon("plus"))
        add.setToolTip("Criar nota")
        add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(add)
        for key, label, icon_name in NOTE_TYPES:
            menu.addAction(icons.icon(icon_name), f"Nova: {label.lower()}", lambda _=False, k=key: self.new_note(k))
        menu.addSeparator()
        menu.addAction(icons.icon("folder-plus"), "Nova pasta", self.new_folder)
        add.setMenu(menu)
        head.add_widget(add)
        lay.addWidget(head)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(10, 0, 10, 6)
        bl.setSpacing(6)
        self.filter = SearchField("Filtrar notas…")
        self.filter.textChanged.connect(lambda _t: self._timer.start())
        bl.addWidget(self.filter)
        self.type_filter = QComboBox()
        self.type_filter.addItem(icons.icon("sticky-note"), "Todos os tipos", "")
        for key, label, icon_name in NOTE_TYPES:
            self.type_filter.addItem(icons.icon(icon_name), label, key)
        self.type_filter.activated.connect(lambda _i: self.refresh())
        bl.addWidget(self.type_filter)
        lay.addWidget(box)
        self.tree = NotesTree(self)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.currentItemChanged.connect(lambda cur, _p: self._clicked(cur, 0) if cur and not self._syncing
                                             else None)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemDoubleClicked.connect(self._double)
        lay.addWidget(self.tree, 1)
        self._timer = QTimer(self, singleShot=True, interval=80)
        self._timer.timeout.connect(self.refresh)
        theme.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        cur = self.tree.currentItem()
        cur_data = cur.data(0, ROLE) if cur else None
        self._syncing = True
        self.tree.clear()
        self.items.clear()
        q = fold(self.filter.text().strip())
        tfilter = self.type_filter.currentData()
        tree = self.p.notes.tree()
        filtering = bool(q or tfilter)

        def matches(n) -> bool:
            if n.kind != "note":
                return False
            if tfilter and n.note_type != tfilter:
                return False
            return not q or q in fold(n.title)

        pinned = []

        def collect(nodes):
            for n in nodes:
                if n.kind == "note" and n.pinned:
                    pinned.append(n)
                collect(n.children)

        collect(tree)
        if pinned and not filtering:
            head = self._header("FIXADAS")
            for n in pinned:
                head.addChild(self._note_item(n, "pin"))
            head.setExpanded(True)
            self.tree.addTopLevelItem(head)

        def add(parent, nodes) -> int:
            count = 0
            for n in nodes:
                if n.kind == "folder":
                    it = QTreeWidgetItem([n.title])
                    it.setIcon(0, icons.icon("folder"))
                    it.setData(0, ROLE, ("tree", n.id, "folder"))
                    it.setFlags(it.flags() | Qt.ItemFlag.ItemIsDropEnabled | Qt.ItemFlag.ItemIsDragEnabled)
                    c = add(it, n.children)
                    if filtering and c == 0:
                        continue
                    self._attach(parent, it)
                    self.items.setdefault(n.id, []).append(it)
                    it.setExpanded(True)
                    count += c
                elif not filtering or matches(n):
                    it = self._note_item(n, "tree")
                    self._attach(parent, it)
                    count += 1
            return count

        if pinned and not filtering:
            head = self._header("TODAS")
            add(head, tree)
            self.tree.addTopLevelItem(head)
            head.setExpanded(True)
        else:
            add(None, tree)
        if not self.tree.topLevelItemCount():
            empty = QTreeWidgetItem(["Nenhuma nota" if not filtering else "Nada encontrado"])
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            empty.setForeground(0, theme.color("faint"))
            self.tree.addTopLevelItem(empty)
        if cur_data:
            its = self.items.get(cur_data[1])
            if its:
                self.tree.setCurrentItem(its[0])
        self._syncing = False

    def _header(self, text: str) -> QTreeWidgetItem:
        h = QTreeWidgetItem([text])
        h.setFlags(Qt.ItemFlag.ItemIsEnabled)
        f = h.font(0)
        f.setPointSizeF(max(7.5, f.pointSizeF() - 2))
        f.setWeight(QFont.Weight.DemiBold)
        h.setFont(0, f)
        h.setForeground(0, theme.color("muted"))
        return h

    def _attach(self, parent, it) -> None:
        if parent is None:
            self.tree.addTopLevelItem(it)
        else:
            parent.addChild(it)

    def _note_item(self, n, role: str) -> QTreeWidgetItem:
        it = QTreeWidgetItem([n.title])
        it.setIcon(0, icons.icon(NOTE_TYPE_ICONS.get(n.note_type, "sticky-note"),
                                 "accent" if n.pinned else None))
        it.setData(0, ROLE, (role, n.id, "note"))
        it.setToolTip(0, f"{NOTE_TYPE_LABELS.get(n.note_type, 'Nota')} · {human_datetime(n.updated_at)}")
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if role == "tree":
            flags |= Qt.ItemFlag.ItemIsDragEnabled
        it.setFlags(flags)
        self.items.setdefault(n.id, []).append(it)
        return it

    def select_ref(self, ref, **_kw) -> None:
        self._syncing = True
        its = self.items.get(ref[1]) if ref and ref[0] == "note" else None
        if its:
            self.tree.setCurrentItem(its[0])
            self.tree.scrollToItem(its[0])
        else:
            self.tree.setCurrentItem(None)
            self.tree.clearSelection()
        self._syncing = False

    def _clicked(self, item, _col) -> None:
        if item is None:
            return
        data = item.data(0, ROLE)
        if data and data[2] == "note" and self.ws.current != ("note", data[1]):
            self.ws.open(("note", data[1]))

    def _double(self, item, _col) -> None:
        data = item.data(0, ROLE)
        if data and data[2] == "folder":
            from ..widgets import ask_text
            n = self.p.notes.get(data[1])
            name = ask_text(self, "Renomear pasta", "Nome da pasta:", n["title"] if n else "")
            if name:
                self.p.notes.update(data[1], title=name)

    def _current_folder(self) -> int | None:
        it = self.tree.currentItem()
        data = it.data(0, ROLE) if it else None
        if not data or data[0] != "tree":
            return None
        if data[2] == "folder":
            return data[1]
        n = self.p.notes.get(data[1])
        return n["parent_id"] if n else None

    def new_note(self, note_type: str = "anotacao") -> None:
        nid = self.p.notes.create("note", self._current_folder(), note_type)
        self.refresh()
        self.ws.open(("note", nid), new=True)

    def new_folder(self) -> None:
        from ..widgets import ask_text
        name = ask_text(self, "Nova pasta", "Nome da pasta:", "Pesquisas")
        if name:
            self.p.notes.create("folder", self._current_folder(), title=name)

    def move(self, nid: int, parent_id: int | None, index: int) -> None:
        try:
            self.p.notes.move(nid, parent_id, index)
        except ValueError as exc:
            self.ws.bottom.show_message(str(exc).capitalize())

    def trash(self, nid: int) -> None:
        n = self.p.notes.get(nid)
        if not n:
            return
        if n["kind"] == "folder":
            from ..widgets import confirm
            if not confirm(self, "Mover pasta para a lixeira", f"A pasta “{n['title']}” e tudo o que está dentro "
                                                                "irão para a lixeira.", "Mover para a lixeira"):
                return
        self.ws.trash_ref(("note", nid))

    def _menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        m = QMenu(self)
        data = item.data(0, ROLE) if item else None
        if data:
            nid = data[1]
            n = self.p.notes.get(nid)
            if data[2] == "note":
                m.addAction(icons.icon("external-link"), "Abrir", lambda: self.ws.open(("note", nid)))
                m.addAction(icons.icon("pin"), "Desafixar" if n["pinned"] else "Fixar no topo",
                            lambda: self.p.notes.update(nid, pinned=not n["pinned"]))
                tm = m.addMenu(icons.icon("tag"), "Tipo")
                for key, label, icon_name in NOTE_TYPES:
                    a = tm.addAction(icons.icon(icon_name), label,
                                     lambda _=False, k=key: self.p.notes.update(nid, note_type=k))
                    a.setCheckable(True)
                    a.setChecked(n["note_type"] == key)
            else:
                m.addAction(icons.icon("pencil"), "Renomear pasta…", lambda: self._double(item, 0))
                m.addAction(icons.icon("plus"), "Nova nota aqui",
                            lambda: (self.tree.setCurrentItem(item), self.new_note()))
            mv = m.addMenu(icons.icon("folder"), "Mover para")
            mv.addAction("Raiz (fora das pastas)", lambda: self.move(nid, None, 10 ** 6))

            def folders(nodes):
                for f in nodes:
                    if f.kind == "folder":
                        if f.id != nid:
                            mv.addAction(icons.icon("folder"), f.title, lambda _=False, fid=f.id: self.move(nid, fid,
                                                                                                         10 ** 6))
                        folders(f.children)

            folders(self.p.notes.tree())
            m.addSeparator()
            m.addAction(icons.icon("trash-2"), "Mover para a lixeira", lambda: self.trash(nid))
        else:
            for key, label, icon_name in NOTE_TYPES[:3]:
                m.addAction(icons.icon(icon_name), f"Nova: {label.lower()}", lambda _=False, k=key: self.new_note(k))
            m.addAction(icons.icon("folder-plus"), "Nova pasta", self.new_folder)
        m.exec(self.tree.viewport().mapToGlobal(pos))
        m.deleteLater()

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("notes", "trash"):
            self._timer.start()
        elif topic == "note" and data.get("fields", set()) & {"title", "note_type", "pinned"}:
            self._timer.start()
