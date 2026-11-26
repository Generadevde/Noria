"""Seletores: escolher registros, criar relações, escolher várias fichas."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QVBoxLayout, QWidget, QAbstractItemView)

from ...core.manuscript import KIND_ICONS, KIND_LABELS
from ...core.notes import NOTE_TYPE_ICONS
from ...core.project import Project
from ...core.text import fold
from ...core.timeline import format_date
from .. import icons
from ..widgets import SearchField
from ..widgets.common import exec_dialog

TYPE_LABELS = {"entry": "Enciclopédia", "node": "Manuscrito", "event": "Cronologia", "note": "Notas"}


def all_items(p: Project, types: set[str] | None = None) -> list[dict]:
    """Lista de tudo que pode ser relacionado: (tipo, id, título, subtítulo, ícone, cor)."""
    out = []
    types = types or {"entry", "node", "event", "note"}
    cat_filter = {int(t.split(":", 1)[1]) for t in types if t.startswith("cat:")}
    if "entry" in types or cat_filter:
        cats = {c["id"]: c for c in p.encyclopedia.categories()}
        for e in p.encyclopedia.entries():
            if cat_filter and "entry" not in types and e["category_id"] not in cat_filter:
                continue
            c = cats.get(e["category_id"], {})
            out.append({"type": "entry", "id": e["id"], "title": e["name"], "subtitle": c.get("name", ""),
                        "icon": c.get("icon", "user"), "color": c.get("color") or None,
                        "search": fold(e["name"] + " " + (e["aliases"] or ""))})
    if "node" in types:
        for n in p.manuscript.flat():
            out.append({"type": "node", "id": n.id, "title": n.title, "subtitle": KIND_LABELS.get(n.kind, ""),
                        "icon": KIND_ICONS.get(n.kind, "file"), "color": None, "search": fold(n.title)})
    if "book" in types and "node" not in types:
        for b in p.manuscript.books():
            out.append({"type": "node", "id": b["id"], "title": b["title"], "subtitle": "Livro", "icon": "book",
                        "color": None, "search": fold(b["title"])})
    if "event" in types:
        for ev in p.timeline.events():
            out.append({"type": "event", "id": ev["id"], "title": ev["title"],
                        "subtitle": "Evento · " + format_date(ev["year"], ev["month"], ev["day"], ev["date_label"]),
                        "icon": "milestone", "color": None, "search": fold(ev["title"])})
    if "note" in types:
        for n in p.notes.all_active():
            out.append({"type": "note", "id": n["id"], "title": n["title"], "subtitle": "Nota",
                        "icon": NOTE_TYPE_ICONS.get(n["note_type"], "sticky-note"), "color": None,
                        "search": fold(n["title"])})
    return out


class ItemList(QWidget):
    """Campo de busca + lista filtrável de itens do projeto."""

    def __init__(self, p: Project, types: set[str] | None = None, exclude: set[tuple] | None = None,
                 multi: bool = False, checked: set[tuple] | None = None, parent=None) -> None:
        super().__init__(parent)
        self.items = [i for i in all_items(p, types) if (i["type"], i["id"]) not in (exclude or set())]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.search = SearchField("Buscar pelo nome…")
        self.search.textChanged.connect(self._filter)
        lay.addWidget(self.search)
        self.list = QListWidget()
        self.list.setIconSize(QSize(16, 16))
        self.list.setAlternatingRowColors(False)
        self.multi = multi
        if multi:
            self.list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        lay.addWidget(self.list, 1)
        checked = checked or set()
        for i in self.items:
            text = i["title"] + (f"   —   {i['subtitle']}" if i["subtitle"] else "")
            it = QListWidgetItem(icons.icon(i["icon"], fixed=i["color"]), text)
            it.setData(Qt.ItemDataRole.UserRole, (i["type"], i["id"]))
            if multi:
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Checked if (i["type"], i["id"]) in checked else Qt.CheckState.Unchecked)
            self.list.addItem(it)
        if multi:
            self.list.itemClicked.connect(self._toggle)
        self._filter("")

    def _toggle(self, it: QListWidgetItem) -> None:
        pass

    def _filter(self, text: str) -> None:
        q = fold(text.strip())
        first = None
        for row, i in enumerate(self.items):
            item = self.list.item(row)
            hide = bool(q) and q not in i["search"]
            item.setHidden(hide)
            if not hide and first is None:
                first = item
        if first is not None and not self.multi:
            self.list.setCurrentItem(first)

    def selected(self) -> tuple | None:
        it = self.list.currentItem()
        if it is None or it.isHidden():
            return None
        return it.data(Qt.ItemDataRole.UserRole)

    def checked(self) -> list[tuple]:
        out = []
        for row in range(self.list.count()):
            it = self.list.item(row)
            if it.checkState() == Qt.CheckState.Checked:
                out.append(it.data(Qt.ItemDataRole.UserRole))
        return out


class PickDialog(QDialog):
    def __init__(self, parent, p: Project, title: str, types: set[str] | None = None,
                 exclude: set[tuple] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(460, 520)
        lay = QVBoxLayout(self)
        lab = QLabel(title)
        lab.setProperty("role", "h3")
        lay.addWidget(lab)
        self.view = ItemList(p, types, exclude)
        self.view.list.itemDoubleClicked.connect(lambda _i: self.accept())
        lay.addWidget(self.view, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Escolher")
        bb.button(QDialogButtonBox.StandardButton.Ok).setProperty("kind", "primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.view.search.setFocus()

    @staticmethod
    def pick(parent, p: Project, title: str, types: set[str] | None = None,
             exclude: set[tuple] | None = None) -> tuple | None:
        d = PickDialog(parent, p, title, types, exclude)
        if exec_dialog(d) == QDialog.DialogCode.Accepted:
            return d.view.selected()
        return None


class MultiPickDialog(QDialog):
    def __init__(self, parent, p: Project, title: str, types: set[str], checked: set[tuple],
                 hint: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(440, 520)
        lay = QVBoxLayout(self)
        lab = QLabel(title)
        lab.setProperty("role", "h3")
        lay.addWidget(lab)
        if hint:
            h = QLabel(hint)
            h.setProperty("role", "hint")
            h.setWordWrap(True)
            lay.addWidget(h)
        self.view = ItemList(p, types, multi=True, checked=checked)
        lay.addWidget(self.view, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Salvar")
        bb.button(QDialogButtonBox.StandardButton.Ok).setProperty("kind", "primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    @staticmethod
    def pick(parent, p: Project, title: str, types: set[str], checked: set[tuple], hint: str = "") -> list[tuple] | None:
        d = MultiPickDialog(parent, p, title, types, checked, hint)
        if exec_dialog(d) == QDialog.DialogCode.Accepted:
            return d.view.checked()
        return None


class RelationDialog(QDialog):
    """Cria uma relação: [este item] [rótulo] [outro item]."""

    def __init__(self, parent, p: Project, src: tuple, src_title: str) -> None:
        super().__init__(parent)
        self.p = p
        self.src = src
        self.setWindowTitle("Nova relação")
        self.resize(500, 600)
        lay = QVBoxLayout(self)
        lab = QLabel("Nova relação")
        lab.setProperty("role", "h3")
        lay.addWidget(lab)
        hint = QLabel(f"Descreva como <b>{src_title}</b> se relaciona com outro registro. "
                      "Ex.: “mora em”, “pertence a”, “é inimigo de”. Você pode escrever qualquer relação.")
        hint.setWordWrap(True)
        hint.setProperty("role", "hint")
        lay.addWidget(hint)
        form = QFormLayout()
        self.direction = QComboBox()
        self.direction.addItem(f"{src_title} → outro", "out")
        self.direction.addItem(f"outro → {src_title}", "in")
        form.addRow("Sentido", self.direction)
        self.label = QComboBox()
        self.label.setEditable(True)
        self.label.addItems(p.relations.used_labels())
        self.label.setCurrentText("")
        self.label.lineEdit().setPlaceholderText("Escolha ou escreva a relação")
        form.addRow("Relação", self.label)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Detalhe opcional (ex.: “desde a infância”)")
        form.addRow("Observação", self.note)
        lay.addLayout(form)
        self.view = ItemList(p, exclude={src})
        self.view.list.itemDoubleClicked.connect(lambda _i: self.accept())
        lay.addWidget(self.view, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Relacionar")
        bb.button(QDialogButtonBox.StandardButton.Ok).setProperty("kind", "primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.label.setFocus()

    def result_relation(self) -> tuple | None:
        target = self.view.selected()
        if not target:
            return None
        label = self.label.currentText().strip() or "relacionado a"
        if self.direction.currentData() == "out":
            return self.src, label, target, self.note.text().strip()
        return target, label, self.src, self.note.text().strip()

    @staticmethod
    def create(parent, p: Project, src: tuple, src_title: str) -> int | None:
        d = RelationDialog(parent, p, src, src_title)
        if exec_dialog(d) != QDialog.DialogCode.Accepted:
            return None
        r = d.result_relation()
        if not r:
            return None
        (st, si), label, (dt, di), note = r
        return p.relations.add(st, si, label, dt, di, note)
