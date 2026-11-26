"""Lixeira: tudo o que foi excluído pode ser restaurado."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QVBoxLayout,
                               QWidget)

from ...core.text import human_datetime, plural
from .. import icons
from ..theme import theme
from ..widgets import EmptyState, button, confirm
from .entry_view import _header

ROLE = Qt.ItemDataRole.UserRole


class TrashView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        header, crumbs, hl = _header(ws, self)
        crumbs.setText("Lixeira")
        self.restore_btn = button("Restaurar", None, "archive-restore", self.restore_selected)
        self.delete_btn = button("Excluir definitivamente", "danger", "trash-2", self.delete_selected)
        self.empty_btn = button("Esvaziar lixeira", "danger", None, self.empty_trash)
        hl.addWidget(self.restore_btn)
        hl.addWidget(self.delete_btn)
        hl.addWidget(self.empty_btn)
        lay.addWidget(header)
        body = QWidget()
        body.setProperty("panel", "center")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(28, 20, 28, 20)
        title = QLabel("Lixeira")
        title.setProperty("role", "h1")
        bl.addWidget(title)
        self.info = QLabel("")
        self.info.setProperty("role", "muted")
        self.info.setWordWrap(True)
        bl.addWidget(self.info)
        self.list = QListWidget()
        self.list.setIconSize(QSize(18, 18))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.itemDoubleClicked.connect(lambda _i: self.restore_selected())
        self.list.itemSelectionChanged.connect(self._sync)
        bl.addWidget(self.list, 1)
        self.empty = EmptyState("trash-2", "A lixeira está vazia", "Itens excluídos ficam aqui até você esvaziar a "
                                                                   "lixeira, e podem ser restaurados a qualquer momento.")
        bl.addWidget(self.empty, 1)
        lay.addWidget(body, 1)
        self._timer = QTimer(self, singleShot=True, interval=60)
        self._timer.timeout.connect(self.refresh)

    def load(self, ref, **_kw) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        items = self.p.trash_items()
        for t in items:
            it = QListWidgetItem(icons.icon(t["icon"]), f"{t['title']}    —    {t['label']} · excluído "
                                                         f"{human_datetime(t['trashed_at'])}")
            it.setData(ROLE, (t["type"], t["id"]))
            self.list.addItem(it)
        self.info.setText(f"{plural(len(items), 'item', 'itens')} na lixeira. Duplo clique restaura. Ao restaurar um "
                          "capítulo ou pasta, tudo o que estava dentro volta junto.")
        self.list.setVisible(bool(items))
        self.empty.setVisible(not items)
        self.empty_btn.setEnabled(bool(items))
        self._sync()

    def _sync(self) -> None:
        has = bool(self.list.selectedItems())
        self.restore_btn.setEnabled(has)
        self.delete_btn.setEnabled(has)

    def _selected(self) -> list[tuple]:
        return [it.data(ROLE) for it in self.list.selectedItems()]

    def restore_selected(self) -> None:
        sel = self._selected()
        for t, i in sel:
            try:
                self.p.restore_item(t, i)
            except Exception as exc:
                self.ws.bottom.show_message(f"Não foi possível restaurar: {exc}")
        if sel:
            self.ws.bottom.show_message(f"{plural(len(sel), 'item restaurado', 'itens restaurados')}.")
        self.refresh()

    def delete_selected(self) -> None:
        sel = self._selected()
        if not sel:
            return
        if not confirm(self, "Excluir definitivamente", f"{plural(len(sel), 'item será apagado', 'itens serão apagados')}"
                       " para sempre (os backups antigos ainda os contêm).", "Excluir para sempre", danger=True):
            return
        for t, i in sel:
            self.p.delete_item(t, i)
        self.refresh()

    def empty_trash(self) -> None:
        n = len(self.p.trash_items())
        if n and confirm(self, "Esvaziar lixeira", f"{plural(n, 'item será apagado', 'itens serão apagados')} para "
                                                   "sempre. Os backups anteriores continuam disponíveis.",
                         "Esvaziar", danger=True):
            self.p.empty_trash()
            self.refresh()

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic == "trash" and self.ws.current_view() is self:
            self._timer.start()
