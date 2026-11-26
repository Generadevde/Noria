"""Painel da cronologia: escopo (universo ou livro), linhas temporais visíveis, eras e filtro."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QLabel, QListWidget, QListWidgetItem, QMenu, QToolButton, QVBoxLayout,
                               QWidget)

from ...core.text import format_int, plural
from .. import icons
from ..theme import theme
from ..widgets import PanelHeader, confirm, section_label
from ..widgets.common import exec_dialog

ROLE = Qt.ItemDataRole.UserRole


def _era_years(era: dict) -> str:
    end = "…" if era["end_year"] is None else format_int(era["end_year"])
    return f"{format_int(era['start_year'])} – {end}"


class TimelinePanel(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "side")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = PanelHeader("Cronologia")
        add = QToolButton()
        add.setIcon(icons.icon("plus"))
        add.setToolTip("Criar")
        add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(add)
        menu.addAction(icons.icon("milestone"), "Novo acontecimento", lambda: self._view().new_event())
        menu.addAction(icons.icon("calendar-range"), "Nova linha temporal", self.new_timeline)
        menu.addAction(icons.icon("hourglass"), "Nova era", self.new_era)
        add.setMenu(menu)
        head.add_widget(add)
        lay.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(10, 0, 10, 10)
        bl.setSpacing(6)
        bl.addWidget(section_label("Mostrar"))
        self.scope = QComboBox()
        self.scope.setToolTip("Cronologia geral do universo ou só de um livro")
        self.scope.activated.connect(self._changed)
        bl.addWidget(self.scope)
        self.category = QComboBox()
        self.category.setToolTip("Filtrar por categoria de acontecimento")
        self.category.activated.connect(self._changed)
        bl.addWidget(self.category)
        bl.addSpacing(6)
        bl.addWidget(section_label("Linhas temporais"))
        self.timelines = QListWidget()
        self.timelines.setIconSize(QSize(14, 14))
        self.timelines.itemChanged.connect(self._visibility)
        self.timelines.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.timelines.customContextMenuRequested.connect(self._tl_menu)
        self.timelines.itemDoubleClicked.connect(lambda it: self.edit_timeline(it.data(ROLE)))
        bl.addWidget(self.timelines, 2)
        bl.addSpacing(6)
        bl.addWidget(section_label("Eras"))
        self.eras = QListWidget()
        self.eras.setIconSize(QSize(14, 14))
        self.eras.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.eras.customContextMenuRequested.connect(self._era_menu)
        self.eras.itemDoubleClicked.connect(lambda it: self.edit_era(it.data(ROLE)))
        bl.addWidget(self.eras, 1)
        hint = QLabel("Dica: duplo clique para editar; botão direito para mais opções.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        bl.addWidget(hint)
        lay.addWidget(body, 1)
        self._timer = QTimer(self, singleShot=True, interval=60)
        self._timer.timeout.connect(self.refresh)
        self.refresh()

    def _view(self):
        self.ws.open(("timeline",)) if self.ws.current[0] not in ("timeline", "event") else None
        return self.ws.view("timeline")

    def refresh(self) -> None:
        cur_scope = self.scope.currentData() if self.scope.count() else None
        self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem(icons.icon("globe"), "Universo (todas as linhas)", None)
        for b in self.p.manuscript.books():
            self.scope.addItem(icons.icon("book"), f"Livro: {b['title']}", b["id"])
        self.scope.setCurrentIndex(max(0, self.scope.findData(cur_scope)))
        self.scope.blockSignals(False)
        cur_cat = self.category.currentData() if self.category.count() else ""
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem("Todas as categorias", "")
        used = sorted({e["category"] for e in self.p.timeline.events() if e["category"]})
        for c in used:
            self.category.addItem(c, c)
        self.category.setCurrentIndex(max(0, self.category.findData(cur_cat)))
        self.category.blockSignals(False)
        self.timelines.blockSignals(True)
        self.timelines.clear()
        for t in self.p.timeline.timelines():
            book = self.p.manuscript.get(t["book_id"]) if t.get("book_id") else None
            it = QListWidgetItem(icons.icon("calendar-range", fixed=t["color"] or None),
                                 f"{t['name']}  ·  {t['count']}")
            it.setData(ROLE, t["id"])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if t["visible"] else Qt.CheckState.Unchecked)
            it.setToolTip((f"Linha do livro “{book['title']}”" if book else "Linha do universo") +
                          f" · {plural(t['count'], 'acontecimento')}")
            self.timelines.addItem(it)
        self.timelines.blockSignals(False)
        self.eras.clear()
        for era in self.p.timeline.eras():
            it = QListWidgetItem(icons.icon("hourglass", fixed=era["color"] or None),
                                 f"{era['name']}  ({_era_years(era)})")
            it.setData(ROLE, era["id"])
            self.eras.addItem(it)
        if not self.eras.count():
            it = QListWidgetItem("Nenhuma era. Use + › Nova era.")
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            it.setForeground(theme.color("faint"))
            self.eras.addItem(it)

    def filters(self) -> dict:
        return {"book_id": self.scope.currentData() if self.scope.count() else None,
                "category": self.category.currentData() if self.category.count() else ""}

    def set_book(self, book_id: int | None) -> None:
        self.refresh()
        self.scope.setCurrentIndex(max(0, self.scope.findData(book_id)))

    def _changed(self, *_a) -> None:
        if self.ws.current[0] in ("timeline", "event"):
            self.ws.view("timeline").refresh()

    def _visibility(self, item: QListWidgetItem) -> None:
        self.p.timeline.update_timeline(item.data(ROLE), visible=item.checkState() == Qt.CheckState.Checked)

    def new_timeline(self) -> None:
        from ..dialogs.timeline_dialogs import TimelineDialog
        exec_dialog(TimelineDialog(self, self.p))

    def edit_timeline(self, tid: int) -> None:
        from ..dialogs.timeline_dialogs import TimelineDialog
        exec_dialog(TimelineDialog(self, self.p, tid))

    def new_era(self) -> None:
        from ..dialogs.timeline_dialogs import EraDialog
        exec_dialog(EraDialog(self, self.p))

    def edit_era(self, era_id) -> None:
        if era_id is None:
            return
        from ..dialogs.timeline_dialogs import EraDialog
        exec_dialog(EraDialog(self, self.p, era_id))

    def _tl_menu(self, pos) -> None:
        it = self.timelines.itemAt(pos)
        m = QMenu(self)
        if it is not None:
            tid = it.data(ROLE)
            m.addAction(icons.icon("pencil"), "Editar linha temporal…", lambda: self.edit_timeline(tid))
            m.addAction(icons.icon("milestone"), "Novo acontecimento nesta linha",
                        lambda: self._view().new_event(timeline_id=tid))
            m.addSeparator()
            m.addAction(icons.icon("trash-2"), "Mover para a lixeira", lambda: self._trash_timeline(tid))
        m.addAction(icons.icon("plus"), "Nova linha temporal", self.new_timeline)
        m.exec(self.timelines.viewport().mapToGlobal(pos))
        m.deleteLater()

    def _trash_timeline(self, tid: int) -> None:
        t = self.p.timeline.get_timeline(tid)
        if t and confirm(self, "Mover linha temporal para a lixeira",
                         f"“{t['name']}” e seus acontecimentos irão para a lixeira.", "Mover para a lixeira"):
            self.p.timeline.trash_timeline(tid)

    def _era_menu(self, pos) -> None:
        it = self.eras.itemAt(pos)
        m = QMenu(self)
        if it is not None and it.data(ROLE):
            eid = it.data(ROLE)
            m.addAction(icons.icon("pencil"), "Editar era…", lambda: self.edit_era(eid))
            m.addAction(icons.icon("trash-2"), "Excluir era (os acontecimentos continuam)",
                        lambda: self.p.timeline.delete_era(eid))
            m.addSeparator()
        m.addAction(icons.icon("plus"), "Nova era", self.new_era)
        m.exec(self.eras.viewport().mapToGlobal(pos))
        m.deleteLater()

    def select_ref(self, ref, **_kw) -> None:
        pass

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("timeline", "tree", "trash", "event"):
            self._timer.start()
