"""Criar e editar categorias da enciclopédia (nome, ícone, cor e campos da ficha)."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QToolButton, QVBoxLayout, QWidget, QButtonGroup)

from ...core.encyclopedia import CATEGORY_COLORS, CATEGORY_ICONS, field_slug
from ...core.project import Project
from .. import icons
from ..widgets import ColorSwatches, IconButton, button, clear_layout

FIELD_TYPES = [("short", "Texto curto"), ("long", "Texto longo"), ("choice", "Lista de opções")]


class FieldRow(QWidget):
    def __init__(self, field: dict, on_remove, on_move) -> None:
        super().__init__()
        self.key = field.get("key", "")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.label = QLineEdit(field.get("label", ""))
        self.label.setPlaceholderText("Nome do campo")
        lay.addWidget(self.label, 2)
        t = field.get("type", "long")
        base, _, opts = t.partition(":")
        self.type = QComboBox()
        for k, v in FIELD_TYPES:
            self.type.addItem(v, k)
        self.type.setCurrentIndex(max(0, self.type.findData(base)))
        lay.addWidget(self.type, 1)
        self.options = QLineEdit(opts.replace("|", ", "))
        self.options.setPlaceholderText("Opções separadas por vírgula")
        lay.addWidget(self.options, 2)
        self.type.currentIndexChanged.connect(self._sync)
        up = IconButton("chevron-up", "Subir")
        up.clicked.connect(lambda: on_move(self, -1))
        down = IconButton("chevron-down", "Descer")
        down.clicked.connect(lambda: on_move(self, 1))
        rm = IconButton("x", "Remover campo (os valores já preenchidos continuam guardados)")
        rm.clicked.connect(lambda: on_remove(self))
        lay.addWidget(up)
        lay.addWidget(down)
        lay.addWidget(rm)
        self._sync()

    def _sync(self) -> None:
        self.options.setVisible(self.type.currentData() == "choice")

    def value(self) -> dict | None:
        label = self.label.text().strip()
        if not label:
            return None
        t = self.type.currentData()
        if t == "choice":
            opts = [o.strip() for o in self.options.text().replace(";", ",").split(",") if o.strip()]
            t = "choice:" + "|".join(opts)
        return {"key": self.key, "label": label, "type": t}


class CategoryDialog(QDialog):
    def __init__(self, parent, p: Project, cat_id: int | None = None) -> None:
        super().__init__(parent)
        self.p = p
        self.cat_id = cat_id
        cat = p.encyclopedia.category(cat_id) if cat_id else None
        self.setWindowTitle("Editar categoria" if cat else "Nova categoria")
        self.resize(640, 640)
        lay = QVBoxLayout(self)
        h = QLabel(self.windowTitle())
        h.setProperty("role", "h2")
        lay.addWidget(h)
        self.name = QLineEdit(cat["name"] if cat else "")
        self.name.setPlaceholderText("Ex.: Navios, Deuses, Idiomas, Criaturas…")
        lay.addWidget(QLabel("Nome"))
        lay.addWidget(self.name)
        lay.addWidget(QLabel("Cor"))
        self.color = ColorSwatches(CATEGORY_COLORS, allow_none=False, custom=True, size=18)
        self.color.set_current(cat["color"] if cat else CATEGORY_COLORS[len(p.encyclopedia.categories()) %
                                                                         len(CATEGORY_COLORS)])
        self.color.colorChosen.connect(lambda _c: self._paint_icons())
        lay.addWidget(self.color)
        lay.addWidget(QLabel("Ícone"))
        grid_host = QWidget()
        self.icon_grid = QGridLayout(grid_host)
        self.icon_grid.setSpacing(2)
        self.icon_group = QButtonGroup(self)
        self.icon_btns: dict[str, QToolButton] = {}
        current_icon = cat["icon"] if cat else "folder"
        for i, name in enumerate(CATEGORY_ICONS):
            b = QToolButton()
            b.setCheckable(True)
            b.setIconSize(QSize(18, 18))
            b.setToolTip(name)
            b.setProperty("icon_name", name)
            self.icon_group.addButton(b)
            self.icon_btns[name] = b
            self.icon_grid.addWidget(b, i // 14, i % 14)
            if name == current_icon:
                b.setChecked(True)
        self._paint_icons()
        lay.addWidget(grid_host)
        row = QHBoxLayout()
        lab = QLabel("Campos da ficha")
        lab.setProperty("role", "h3")
        row.addWidget(lab)
        row.addStretch(1)
        row.addWidget(button("Adicionar campo", "ghost", "plus", self._add_field))
        lay.addLayout(row)
        hint = QLabel("Cada registro desta categoria terá esses campos. Remover um campo não apaga o que já foi "
                      "escrito nele.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.fields_host = QWidget()
        self.fields_lay = QVBoxLayout(self.fields_host)
        self.fields_lay.setContentsMargins(0, 0, 0, 0)
        self.fields_lay.setSpacing(6)
        from PySide6.QtWidgets import QScrollArea
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(self.fields_host)
        lay.addWidget(sc, 1)
        self.rows: list[FieldRow] = []
        for f in (cat["fields"] if cat else [{"key": "description", "label": "Descrição", "type": "long"}]):
            self._add_field(f)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Salvar")
        bb.button(QDialogButtonBox.StandardButton.Ok).setProperty("kind", "primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.name.setFocus()

    def _paint_icons(self) -> None:
        color = self.color.current or "#d9a35b"
        for name, b in self.icon_btns.items():
            b.setIcon(icons.icon(name, fixed=color))

    def _add_field(self, field: dict | None = None) -> None:
        row = FieldRow(field or {"key": "", "label": "", "type": "long"}, self._remove, self._move)
        self.rows.append(row)
        self.fields_lay.addWidget(row)
        if not field:
            row.label.setFocus()

    def _remove(self, row: FieldRow) -> None:
        self.rows.remove(row)
        row.setParent(None)
        row.deleteLater()

    def _move(self, row: FieldRow, delta: int) -> None:
        i = self.rows.index(row)
        j = max(0, min(len(self.rows) - 1, i + delta))
        if i == j:
            return
        self.rows.insert(j, self.rows.pop(i))
        for r in self.rows:
            self.fields_lay.removeWidget(r)
        for r in self.rows:
            self.fields_lay.addWidget(r)

    def _save(self) -> None:
        name = self.name.text().strip()
        if not name:
            self.name.setFocus()
            return
        fields = []
        used: set[str] = set()
        for r in self.rows:
            v = r.value()
            if not v:
                continue
            if not v["key"] or v["key"] in used:
                v["key"] = field_slug(v["label"], used)
            used.add(v["key"])
            fields.append(v)
        checked = self.icon_group.checkedButton()
        icon_name = checked.property("icon_name") if checked else "folder"
        if self.cat_id:
            self.p.encyclopedia.update_category(self.cat_id, name=name, icon=icon_name, color=self.color.current,
                                                fields=fields)
        else:
            self.cat_id = self.p.encyclopedia.create_category(name, icon_name, self.color.current, fields)
        self.accept()
