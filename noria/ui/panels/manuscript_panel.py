"""Painel do manuscrito: árvore de livros, partes, capítulos, cenas e rascunhos (arrastar e soltar)."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMenu, QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ...core.manuscript import (ALLOWED_CHILDREN, CONVERSIONS, KIND_ICONS, KIND_LABELS, NEW_LABELS,
                                STATUS_LABELS, STATUSES)
from ...core.text import fold, format_int
from .. import icons
from ..theme import LABEL_COLORS, theme
from ..widgets import PanelHeader, SearchField

ROLE_ID = Qt.ItemDataRole.UserRole
ROLE_KIND = Qt.ItemDataRole.UserRole + 1
ROLE_SECTION = Qt.ItemDataRole.UserRole + 2
Drop = QAbstractItemView.DropIndicatorPosition


class ManuscriptTree(QTreeWidget):
    def __init__(self, panel: "ManuscriptPanel") -> None:
        super().__init__(panel)
        self.panel = panel
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.setIndentation(16)
        self.setIconSize(QSize(16, 16))
        self.setUniformRowHeights(True)
        self.setAnimated(True)
        self.setExpandsOnDoubleClick(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def _target(self, ev) -> tuple[int | None, str, int] | None:
        dragged = self.currentItem()
        if dragged is None or dragged.data(0, ROLE_ID) is None:
            return None
        dkind = dragged.data(0, ROLE_KIND)
        item = self.itemAt(ev.position().toPoint())
        ind = self.dropIndicatorPosition()
        m = self.panel.p.manuscript

        def siblings_index(parent_item: QTreeWidgetItem | None, before_item: QTreeWidgetItem | None) -> int:
            if parent_item is None:
                return 0
            idx = 0
            for i in range(parent_item.childCount()):
                ch = parent_item.child(i)
                if ch is before_item:
                    return idx
                if ch is not dragged:
                    idx += 1
            return idx

        def parent_info(it: QTreeWidgetItem):
            par = it.parent()
            if par is None:
                return None, None, None
            return par, par.data(0, ROLE_ID), par.data(0, ROLE_SECTION)

        if item is None:
            section = dragged.data(0, ROLE_SECTION)
            header = self.panel.section_items.get(section)
            return (None, section, header.childCount() if header else 0) \
                if m.can_contain(None, dkind, section) else None
        if item is dragged:
            return None
        iid = item.data(0, ROLE_ID)
        isection = item.data(0, ROLE_SECTION)
        if iid is None:  # cabeçalho de seção
            if not m.can_contain(None, dkind, isection):
                return None
            return None, isection, (0 if ind == Drop.BelowItem else item.childCount())
        candidates = []
        if ind == Drop.OnItem:
            candidates.append(("on", item))
        candidates += [("below", item)] if ind in (Drop.OnItem, Drop.BelowItem) else [("above", item)]
        for how, it in candidates:
            if how == "on":
                ikind = it.data(0, ROLE_KIND)
                if dkind in ALLOWED_CHILDREN.get(ikind, set()):
                    return it.data(0, ROLE_ID), isection, siblings_index(it, None)
                continue
            par, pid, psection = parent_info(it)
            pkind = par.data(0, ROLE_KIND) if par is not None and pid is not None else None
            if not m.can_contain(pkind, dkind, isection):
                continue
            idx = siblings_index(par, it)
            if how == "below":
                idx += 1
            return pid, isection, idx
        return None

    def dragMoveEvent(self, ev) -> None:  # noqa: N802
        super().dragMoveEvent(ev)
        if self._target(ev) is None:
            ev.ignore()
        else:
            ev.acceptProposedAction()

    def dropEvent(self, ev: QDropEvent) -> None:  # noqa: N802
        target = self._target(ev)
        dragged = self.currentItem()
        ev.setDropAction(Qt.DropAction.IgnoreAction)
        ev.accept()
        if target is None or dragged is None:
            return
        nid = dragged.data(0, ROLE_ID)
        parent_id, section, index = target
        QTimer.singleShot(0, self, lambda: self.panel.move_node(nid, parent_id, section, index))

    def keyPressEvent(self, e) -> None:  # noqa: N802
        it = self.currentItem()
        nid = it.data(0, ROLE_ID) if it else None
        if nid is not None:
            if e.key() == Qt.Key.Key_Delete:
                self.panel.ws.trash_ref(("node", nid))
                return
            if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.state() != QAbstractItemView.State.EditingState:
                self.panel.ws.open(("node", nid))
                return
            if e.modifiers() & Qt.KeyboardModifier.ControlModifier and e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.panel.nudge(nid, -1 if e.key() == Qt.Key.Key_Up else 1)
                return
        super().keyPressEvent(e)


class ManuscriptPanel(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "side")
        self._syncing = False
        self.items: dict[int, QTreeWidgetItem] = {}
        self.section_items: dict[str, QTreeWidgetItem] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = PanelHeader("Caixa de entrada" if getattr(ws, "inbox", False) else "Manuscrito")
        add = QToolButton()
        add.setIcon(icons.icon("plus"))
        add.setToolTip("Criar")
        add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(add)
        for kind in ("book", "part", "chapter", "scene"):
            menu.addAction(icons.icon(KIND_ICONS[kind]), NEW_LABELS[kind], lambda _=False, k=kind: ws.create_kind(k))
        menu.addSeparator()
        for kind in ("draft", "text", "folder"):
            menu.addAction(icons.icon(KIND_ICONS[kind]), NEW_LABELS[kind], lambda _=False, k=kind: ws.create_kind(k))
        add.setMenu(menu)
        head.add_widget(add)
        head.add_button("chevron-up", "Recolher tudo", lambda: self.tree.collapseAll() or self._expand_sections())
        lay.addWidget(head)
        flt = QWidget()
        fl = QHBoxLayout(flt)
        fl.setContentsMargins(10, 0, 10, 6)
        self.filter = SearchField("Filtrar por título…")
        self.filter.textChanged.connect(self._apply_filter)
        fl.addWidget(self.filter)
        lay.addWidget(flt)
        self.tree = ManuscriptTree(self)
        self.tree.currentItemChanged.connect(self._current_changed)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemDoubleClicked.connect(self._double_clicked)
        self.tree.itemChanged.connect(self._renamed)
        self.tree.itemExpanded.connect(lambda it: self._remember(it, True))
        self.tree.itemCollapsed.connect(lambda it: self._remember(it, False))
        self.tree.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.tree, 1)
        self.footer = QLabel("")
        self.footer.setProperty("role", "muted")
        self.footer.setContentsMargins(14, 6, 10, 8)
        lay.addWidget(self.footer)
        self._refresh_timer = QTimer(self, singleShot=True, interval=60)
        self._refresh_timer.timeout.connect(self.refresh)
        self._count_timer = QTimer(self, singleShot=True, interval=400)
        self._count_timer.timeout.connect(self.update_counts)
        self._expanded = dict(self.p.setting("expanded") or {})
        self._save_expanded = QTimer(self, singleShot=True, interval=1500)
        self._save_expanded.timeout.connect(lambda: self.p.set_setting("expanded", self._expanded))
        theme.changed.connect(self.refresh)
        self.refresh()

    # ---- construção ---------------------------------------------------------------
    def refresh(self) -> None:
        current = self.tree.currentItem()
        cur_id = current.data(0, ROLE_ID) if current else None
        scroll = self.tree.verticalScrollBar().value()
        self._syncing = True
        self.tree.blockSignals(True)
        self.tree.clear()
        self.items.clear()
        self.section_items.clear()
        muted = theme.color("muted")
        sections = (("manuscript", "LIVROS"), ("drafts", "RASCUNHOS E TEXTOS"))
        if getattr(self.ws, "inbox", False):
            sections = (("drafts", "TEXTOS LIVRES"),)
        for section, label in sections:
            head = QTreeWidgetItem([label, ""])
            head.setData(0, ROLE_ID, None)
            head.setData(0, ROLE_SECTION, section)
            head.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsDropEnabled)
            f = head.font(0)
            f.setPointSizeF(max(7.5, f.pointSizeF() - 2))
            f.setWeight(f.Weight.DemiBold)
            f.setLetterSpacing(f.SpacingType.AbsoluteSpacing, 0.8)
            head.setFont(0, f)
            head.setForeground(0, muted)
            self.tree.addTopLevelItem(head)
            self.section_items[section] = head
            for node in self.p.manuscript.tree(section):
                self._add(head, node, section)
            head.setExpanded(True)
            if section == "manuscript" and head.childCount() == 0:
                hint = QTreeWidgetItem(["Nenhum livro ainda", ""])
                hint.setFlags(Qt.ItemFlag.NoItemFlags)
                hint.setForeground(0, theme.color("faint"))
                head.addChild(hint)
        self.tree.blockSignals(False)
        self._apply_filter(self.filter.text())
        if cur_id is not None and cur_id in self.items:
            self.tree.setCurrentItem(self.items[cur_id])
        self.tree.verticalScrollBar().setValue(scroll)
        self._syncing = False
        self._update_footer()

    def _add(self, parent: QTreeWidgetItem, node, section: str) -> None:
        it = QTreeWidgetItem([node.title, ""])
        it.setData(0, ROLE_ID, node.id)
        it.setData(0, ROLE_KIND, node.kind)
        it.setData(0, ROLE_SECTION, section)
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled | \
            Qt.ItemFlag.ItemIsEditable
        if ALLOWED_CHILDREN.get(node.kind):
            flags |= Qt.ItemFlag.ItemIsDropEnabled
        it.setFlags(flags)
        it.setIcon(0, icons.icon(KIND_ICONS.get(node.kind, "file"), fixed=node.label_color or None))
        it.setText(1, self._fmt_words(node.total_words))
        it.setForeground(1, theme.color("faint"))
        it.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        tip = f"{KIND_LABELS.get(node.kind, '')} · {format_int(node.total_words)} palavras"
        if node.status:
            tip += f" · {STATUS_LABELS.get(node.status, node.status)}"
        if node.synopsis:
            tip += f"\n\n{node.synopsis[:300]}"
        it.setToolTip(0, tip)
        if node.kind == "book":
            f = it.font(0)
            f.setWeight(f.Weight.DemiBold)
            it.setFont(0, f)
        parent.addChild(it)
        self.items[node.id] = it
        for c in node.children:
            self._add(it, c, section)
        it.setExpanded(self._expanded.get(str(node.id), node.kind in ("book", "part")))

    @staticmethod
    def _fmt_words(n: int) -> str:
        if n >= 10000:
            return f"{n / 1000:.0f} mil"
        if n >= 1000:
            return f"{n / 1000:.1f} mil".replace(".", ",")
        return str(n) if n else ""

    def _expand_sections(self) -> None:
        for it in self.section_items.values():
            it.setExpanded(True)

    def _remember(self, it: QTreeWidgetItem, expanded: bool) -> None:
        nid = it.data(0, ROLE_ID)
        if nid is None or self._syncing:
            return
        self._expanded[str(nid)] = expanded
        self._save_expanded.start()

    def update_counts(self) -> None:
        totals = {}

        def walk(nodes):
            for n in nodes:
                totals[n.id] = n.total_words
                walk(n.children)

        walk(self.p.manuscript.tree())
        for nid, it in self.items.items():
            if nid in totals:
                it.setText(1, self._fmt_words(totals[nid]))
        self._update_footer()

    def _update_footer(self) -> None:
        words = self.p.manuscript.total_words("manuscript")
        drafts = self.p.manuscript.total_words("drafts")
        txt = f"Livros: {format_int(words)} palavras"
        if drafts:
            txt += f" · rascunhos: {format_int(drafts)}"
        self.footer.setText(txt)

    def _apply_filter(self, text: str) -> None:
        q = fold(text.strip())

        def visit(it: QTreeWidgetItem) -> bool:
            any_child = False
            for i in range(it.childCount()):
                if visit(it.child(i)):
                    any_child = True
            nid = it.data(0, ROLE_ID)
            if nid is None and it.parent() is None:
                it.setHidden(False)
                return True
            match = not q or q in fold(it.text(0))
            show = match or any_child
            it.setHidden(not show)
            if q and any_child:
                it.setExpanded(True)
            return show

        for i in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(i))

    # ---- seleção e navegação ----------------------------------------------------
    def select_ref(self, ref, edit: bool = False) -> None:
        if not ref or ref[0] != "node":
            if ref and ref[0] != "node":
                self._syncing = True
                self.tree.setCurrentItem(None)
                self.tree.clearSelection()
                self._syncing = False
            return
        it = self.items.get(ref[1])
        if it is None:
            self.refresh()
            it = self.items.get(ref[1])
        if it is None:
            return
        self._syncing = True
        par = it.parent()
        while par is not None:
            par.setExpanded(True)
            par = par.parent()
        self.tree.setCurrentItem(it)
        self.tree.scrollToItem(it)
        self._syncing = False
        if edit:
            self.tree.editItem(it, 0)

    def _current_changed(self, cur: QTreeWidgetItem | None, _prev) -> None:
        if self._syncing or cur is None:
            return
        nid = cur.data(0, ROLE_ID)
        if nid is not None and self.ws.current != ("node", nid):
            self.ws.open(("node", nid))

    def _clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        nid = item.data(0, ROLE_ID)
        if nid is not None and self.ws.current != ("node", nid):
            self.ws.open(("node", nid))

    def _double_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        if item.childCount():
            item.setExpanded(not item.isExpanded())

    def _renamed(self, item: QTreeWidgetItem, col: int) -> None:
        nid = item.data(0, ROLE_ID)
        if nid is None or col != 0 or self._syncing:
            return
        title = item.text(0).strip()
        node = self.p.manuscript.get(nid)
        if node and title and title != node["title"]:
            self.p.manuscript.update(nid, title=title)
        elif node and not title:
            self.tree.blockSignals(True)
            item.setText(0, node["title"])
            self.tree.blockSignals(False)

    # ---- operações --------------------------------------------------------------
    def move_node(self, nid: int, parent_id: int | None, section: str, index: int) -> None:
        self.ws.commit()
        try:
            self.p.manuscript.move(nid, parent_id, index, section)
        except ValueError as exc:
            self.ws.bottom.show_message(str(exc).capitalize())
            return
        if parent_id is not None:
            self._expanded[str(parent_id)] = True
        self.refresh()
        self.select_ref(("node", nid))

    def nudge(self, nid: int, delta: int) -> None:
        node = self.p.manuscript.get(nid)
        if not node:
            return
        sibs = [s["id"] for s in self.p.manuscript.children(node["parent_id"], node["section"])]
        i = sibs.index(nid)
        j = max(0, min(len(sibs) - 1, i + delta))
        if i != j:
            self.p.manuscript.move(nid, node["parent_id"], j, node["section"])
            self.refresh()
            self.select_ref(("node", nid))

    def rename(self, nid: int) -> None:
        it = self.items.get(nid)
        if it is not None:
            self.tree.setCurrentItem(it)
            self.tree.editItem(it, 0)

    def _menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        ws = self.ws
        m = QMenu(self)
        if item is None or item.data(0, ROLE_ID) is None:
            section = item.data(0, ROLE_SECTION) if item is not None else "manuscript"
            kinds = ["book"] if section == "manuscript" else ["draft", "text", "folder"]
            for k in kinds:
                m.addAction(icons.icon(KIND_ICONS[k]), NEW_LABELS[k],
                            lambda _=False, kk=k: ws.new_node(kk, None))
            m.exec(self.tree.viewport().mapToGlobal(pos))
            m.deleteLater()
            return
        nid = item.data(0, ROLE_ID)
        kind = item.data(0, ROLE_KIND)
        node = self.p.manuscript.get(nid)
        m.addAction(icons.icon("external-link"), "Abrir", lambda: ws.open(("node", nid)))
        m.addAction(icons.icon("book-open"), "Ler como livro\tF5", lambda: ws.open(("reader", nid)))
        if kind not in ("book", "folder"):
            m.addAction(icons.icon("move"), "Organizar (dar destino)…", lambda: ws.main.organize(nid))
        if ws.feature_ready("publications") and kind in ("part", "chapter", "scene", "draft", "text", "book"):
            m.addAction(icons.icon("file-up"), "Preparar publicação…", lambda: ws.prepare_publication(nid))
        children = ALLOWED_CHILDREN.get(kind, set())
        order = ["part", "chapter", "scene", "folder", "draft", "text"]
        new_items = [k for k in order if k in children]
        if new_items:
            m.addSeparator()
            for k in new_items:
                m.addAction(icons.icon(KIND_ICONS[k]), f"{NEW_LABELS[k]} aqui dentro",
                            lambda _=False, kk=k: ws.new_node(kk, nid))
        if kind in ("chapter", "scene", "part", "draft", "text"):
            m.addAction(icons.icon(KIND_ICONS[kind]), f"{NEW_LABELS[kind]} logo abaixo",
                        lambda: ws.new_node(kind, node["parent_id"], after_id=nid))
        m.addSeparator()
        m.addAction(icons.icon("pencil"), "Renomear\tF2", lambda: self.rename(nid))
        m.addAction(icons.icon("copy"), "Duplicar", lambda: self._duplicate(nid))
        status_menu = m.addMenu(icons.icon("flag"), "Estado")
        for key, label in STATUSES:
            act = status_menu.addAction(label, lambda _=False, k=key: self.p.manuscript.update(nid, status=k))
            act.setCheckable(True)
            act.setChecked(node["status"] == key)
        label_menu = m.addMenu(icons.icon("tag"), "Etiqueta de cor")
        label_menu.addAction("Sem etiqueta", lambda: self.p.manuscript.update(nid, label_color=""))
        for c in LABEL_COLORS:
            label_menu.addAction(icons.icon("circle", fixed=c), c,
                                 lambda _=False, cc=c: self.p.manuscript.update(nid, label_color=cc))
        conv = CONVERSIONS.get(kind, [])
        if conv and not self.p.manuscript.children(nid):
            cm = m.addMenu(icons.icon("refresh-cw"), "Converter em")
            for k in conv:
                cm.addAction(icons.icon(KIND_ICONS[k]), KIND_LABELS[k], lambda _=False, kk=k: self._convert(nid, kk))
        if kind in ("book", "part", "chapter", "scene", "draft", "text"):
            m.addAction(icons.icon("file-down"), "Exportar…", lambda: ws.main.export_dialog(("node", nid)))
        m.addSeparator()
        m.addAction(icons.icon("trash-2"), "Mover para a lixeira\tDel", lambda: ws.trash_ref(("node", nid)))
        m.exec(self.tree.viewport().mapToGlobal(pos))
        m.deleteLater()

    def _duplicate(self, nid: int) -> None:
        self.ws.commit()
        new_id = self.p.manuscript.duplicate(nid)
        self.refresh()
        self.select_ref(("node", new_id))

    def _convert(self, nid: int, kind: str) -> None:
        self.ws.commit()
        try:
            self.p.manuscript.convert(nid, kind)
        except ValueError as exc:
            self.ws.bottom.show_message(str(exc).capitalize())
            return
        self.refresh()
        self.ws.open(("node", nid))
        self.ws.bottom.show_message(f"Convertido em {KIND_LABELS[kind].lower()}.")

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("tree", "trash"):
            self._refresh_timer.start()
        elif topic == "node":
            fields = data.get("fields", set())
            if fields & {"title", "label_color", "status", "synopsis", "kind"}:
                self._refresh_timer.start()
        elif topic == "content":
            self._count_timer.start()
