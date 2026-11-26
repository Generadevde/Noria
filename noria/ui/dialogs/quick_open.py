"""Ir para… (Ctrl+K): abre qualquer item digitando parte do nome."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QDialog, QLabel, QListWidget, QListWidgetItem, QVBoxLayout

from ...core.text import fold
from .. import icons
from ..widgets import SearchField
from .pickers import all_items

ROLE = Qt.ItemDataRole.UserRole


class QuickOpen(QDialog):
    def __init__(self, parent, ws) -> None:
        super().__init__(parent)
        self.ws = ws
        self.setWindowTitle("Ir para…")
        self.resize(560, 440)
        lay = QVBoxLayout(self)
        self.field = SearchField("Digite o nome de um capítulo, personagem, local, nota, evento…")
        self.field.textChanged.connect(self._filter)
        self.field.returnPressed.connect(self._open_current)
        lay.addWidget(self.field)
        self.list = QListWidget()
        self.list.setIconSize(QSize(16, 16))
        self.list.itemActivated.connect(lambda _i: self._open_current())
        self.list.itemClicked.connect(lambda _i: self._open_current())
        lay.addWidget(self.list, 1)
        hint = QLabel("↑ ↓ para escolher · Enter para abrir · Esc para fechar")
        hint.setProperty("role", "hint")
        lay.addWidget(hint)
        self.items = all_items(ws.project)
        for c in ws.project.encyclopedia.categories():
            self.items.append({"type": "category", "id": c["id"], "title": c["name"], "subtitle": "Categoria",
                               "icon": c["icon"], "color": c["color"] or None, "search": fold(c["name"])})
        self._filter("")
        self.field.setFocus()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            row = self.list.currentRow() + (1 if e.key() == Qt.Key.Key_Down else -1)
            row = max(0, min(self.list.count() - 1, row))
            self.list.setCurrentRow(row)
            return
        super().keyPressEvent(e)

    def _filter(self, text: str) -> None:
        q = fold(text.strip())
        self.list.clear()
        scored = []
        for it in self.items:
            s = it["search"]
            if not q:
                scored.append((1, it))
            elif s.startswith(q):
                scored.append((0, it))
            elif q in s:
                scored.append((1, it))
            elif all(part in s for part in q.split()):
                scored.append((2, it))
        scored.sort(key=lambda x: (x[0], len(x[1]["title"])))
        for _score, it in scored[:80]:
            li = QListWidgetItem(icons.icon(it["icon"], fixed=it["color"]), f"{it['title']}   —   {it['subtitle']}")
            li.setData(ROLE, (it["type"], it["id"]))
            self.list.addItem(li)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _open_current(self) -> None:
        it = self.list.currentItem()
        if it is None:
            return
        ref = it.data(ROLE)
        self.accept()
        if ref[0] == "event":
            self.ws.show_panel("timeline")
        elif ref[0] in ("entry", "category"):
            self.ws.show_panel("encyclopedia")
        elif ref[0] == "note":
            self.ws.show_panel("notes")
        elif ref[0] == "node":
            self.ws.show_panel("manuscript")
        self.ws.open(tuple(ref))
