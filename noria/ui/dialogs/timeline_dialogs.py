"""Diálogos da cronologia: acontecimento, era e linha temporal."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from ...core.project import Project
from ...core.timeline import MONTH_NAMES, TIMELINE_COLORS, format_date
from .. import icons
from ..widgets import ColorSwatches, FlowLayout, clear_layout

YEAR_MIN, YEAR_MAX = -2_000_000_000, 2_000_000_000


def _bb(dlg: QDialog, ok: str) -> QDialogButtonBox:
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.button(QDialogButtonBox.StandardButton.Ok).setText(ok)
    bb.button(QDialogButtonBox.StandardButton.Ok).setProperty("kind", "primary")
    bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    return bb


class ChipsPicker(QWidget):
    """Lista de registros escolhidos (chips) + botão para escolher."""

    def __init__(self, p: Project, types: set[str], title: str, selected: list[tuple]) -> None:
        super().__init__()
        self.p = p
        self.types = types
        self.title = title
        self.selected = list(selected)
        self.flow = FlowLayout(self, spacing=6)
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.flow)
        for t, i in self.selected:
            info = self.p.item_info(t, i)
            if not info:
                continue
            b = QToolButton()
            b.setProperty("kind", "chip")
            b.setText(info["title"] + "  ✕")
            b.setIcon(icons.icon(info["icon"], fixed=info.get("color") or None))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setToolTip("Clique para remover")
            b.clicked.connect(lambda _=False, key=(t, i): self._remove(key))
            self.flow.addWidget(b)
        add = QToolButton()
        add.setProperty("kind", "chip")
        add.setText("Escolher…")
        add.setIcon(icons.icon("plus"))
        add.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        add.clicked.connect(self._choose)
        self.flow.addWidget(add)
        self.updateGeometry()

    def _remove(self, key) -> None:
        self.selected = [s for s in self.selected if s != key]
        self.refresh()

    def _choose(self) -> None:
        from .pickers import MultiPickDialog
        res = MultiPickDialog.pick(self, self.p, self.title, self.types, set(self.selected))
        if res is not None:
            self.selected = res
            self.refresh()

    def ids(self) -> list[int]:
        return [i for _t, i in self.selected]


class EventDialog(QDialog):
    def __init__(self, parent, p: Project, event_id: int | None = None, timeline_id: int | None = None,
                 year: int | None = None, book_id: int | None = None) -> None:
        super().__init__(parent)
        self.p = p
        self.event_id = event_id
        ev = p.timeline.get(event_id) if event_id else None
        self.setWindowTitle("Editar acontecimento" if ev else "Novo acontecimento")
        self.resize(600, 660)
        lay = QVBoxLayout(self)
        h = QLabel(self.windowTitle())
        h.setProperty("role", "h2")
        lay.addWidget(h)
        form = QFormLayout()
        form.setVerticalSpacing(9)
        self.title = QLineEdit(ev["title"] if ev else "")
        self.title.setPlaceholderText("Ex.: A queda de Valdor")
        form.addRow("Título", self.title)
        self.timeline = QComboBox()
        for t in p.timeline.timelines():
            book = p.manuscript.get(t["book_id"]) if t.get("book_id") else None
            self.timeline.addItem(icons.icon("calendar-range", fixed=t["color"] or None),
                                  t["name"] + (f"  (livro: {book['title']})" if book else ""), t["id"])
        tid = ev["timeline_id"] if ev else (timeline_id or (self.timeline.itemData(0) if self.timeline.count() else None))
        self.timeline.setCurrentIndex(max(0, self.timeline.findData(tid)))
        form.addRow("Linha temporal", self.timeline)
        date_row = QHBoxLayout()
        self.year = QSpinBox()
        self.year.setRange(YEAR_MIN, YEAR_MAX)
        self.year.setValue(ev["year"] if ev else (year or 0))
        self.year.setToolTip("Ano no calendário do seu universo (pode ser negativo)")
        self.year.setMinimumWidth(110)
        self.month = QComboBox()
        self.month.addItem("Mês —", 0)
        for i, mname in enumerate(MONTH_NAMES, start=1):
            self.month.addItem(mname.capitalize(), i)
        self.month.setCurrentIndex(ev["month"] or 0 if ev else 0)
        self.day = QSpinBox()
        self.day.setRange(0, 31)
        self.day.setSpecialValueText("Dia —")
        self.day.setValue(ev["day"] or 0 if ev else 0)
        date_row.addWidget(QLabel("Ano"))
        date_row.addWidget(self.year)
        date_row.addWidget(self.month)
        date_row.addWidget(self.day)
        date_row.addStretch(1)
        form.addRow("Data", date_row)
        self.label = QLineEdit(ev["date_label"] if ev else "")
        self.label.setPlaceholderText("Opcional: como a data aparece (ex.: “Inverno do ano 342 da Roda”)")
        form.addRow("Data por extenso", self.label)
        self.category = QComboBox()
        self.category.setEditable(True)
        self.category.addItem("")
        self.category.addItems(p.timeline.categories())
        self.category.setCurrentText(ev["category"] if ev else "")
        self.category.lineEdit().setPlaceholderText("Ex.: Batalha, Nascimento, Fundação…")
        form.addRow("Categoria", self.category)
        self.color = ColorSwatches(TIMELINE_COLORS, allow_none=True, custom=True, size=16)
        self.color.set_current(ev["color"] if ev else "")
        form.addRow("Cor", self.color)
        lay.addLayout(form)
        lay.addWidget(QLabel("Descrição"))
        self.desc = QPlainTextEdit(ev["description"] if ev else "")
        self.desc.setPlaceholderText("O que aconteceu, consequências…")
        self.desc.setFixedHeight(90)
        lay.addWidget(self.desc)
        chars = p.encyclopedia.category_by_key("characters")
        places = p.encyclopedia.category_by_key("places")
        people_types = {"entry"}
        place_types = {f"cat:{places['id']}"} if places else {"entry"}
        lay.addWidget(QLabel("Personagens e participantes"))
        self.people = ChipsPicker(p, people_types, "Quem participa deste acontecimento?",
                                  [("entry", i) for i in (p.timeline.participants(event_id) if ev else [])])
        lay.addWidget(self.people)
        lay.addWidget(QLabel("Locais"))
        self.places = ChipsPicker(p, place_types, "Onde acontece?",
                                  [("entry", i) for i in (p.timeline.places(event_id) if ev else [])])
        lay.addWidget(self.places)
        lay.addWidget(QLabel("Livros relacionados"))
        books_sel = [("node", b) for b in p.timeline.books(event_id)] if ev else \
            ([("node", book_id)] if book_id else [])
        self.books = ChipsPicker(p, {"book"}, "Este acontecimento faz parte de quais livros?", books_sel)
        lay.addWidget(self.books)
        lay.addStretch(1)
        lay.addWidget(_bb(self, "Salvar"))
        self.title.setFocus()

    def accept(self) -> None:
        title = self.title.text().strip()
        if not title:
            self.title.setFocus()
            return
        if self.timeline.currentData() is None:
            tid = self.p.timeline.ensure_default()
        else:
            tid = self.timeline.currentData()
        values = dict(timeline_id=tid, title=title, year=self.year.value(), month=self.month.currentData() or None,
                      day=self.day.value() or None, date_label=self.label.text().strip(),
                      category=self.category.currentText().strip(), color=self.color.current,
                      description=self.desc.toPlainText().strip())
        if self.event_id:
            self.p.timeline.update(self.event_id, **values)
        else:
            self.event_id = self.p.timeline.create(**values)
        self.p.timeline.set_participants(self.event_id, self.people.ids())
        self.p.timeline.set_places(self.event_id, self.places.ids())
        self.p.timeline.set_books(self.event_id, self.books.ids())
        super().accept()


class EraDialog(QDialog):
    def __init__(self, parent, p: Project, era_id: int | None = None) -> None:
        super().__init__(parent)
        self.p = p
        self.era_id = era_id
        era = p.timeline.get_era(era_id) if era_id else None
        self.setWindowTitle("Editar era" if era else "Nova era")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        h = QLabel(self.windowTitle())
        h.setProperty("role", "h2")
        lay.addWidget(h)
        hint = QLabel("Eras agrupam acontecimentos por período (ex.: “Era das Esferas”, anos 0 a 1200).")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        form = QFormLayout()
        self.name = QLineEdit(era["name"] if era else "")
        form.addRow("Nome", self.name)
        self.start = QSpinBox()
        self.start.setRange(YEAR_MIN, YEAR_MAX)
        self.start.setValue(era["start_year"] if era else 0)
        form.addRow("Ano inicial", self.start)
        end_row = QHBoxLayout()
        self.end = QSpinBox()
        self.end.setRange(YEAR_MIN, YEAR_MAX)
        self.end.setValue(era["end_year"] if era and era["end_year"] is not None else (era["start_year"] if era else 100))
        self.open_end = QCheckBox("ainda em curso")
        self.open_end.setChecked(bool(era) and era["end_year"] is None)
        self.open_end.toggled.connect(lambda v: self.end.setEnabled(not v))
        self.end.setEnabled(not self.open_end.isChecked())
        end_row.addWidget(self.end)
        end_row.addWidget(self.open_end)
        form.addRow("Ano final", end_row)
        self.scope = QComboBox()
        self.scope.addItem("Todas as linhas temporais", None)
        for t in p.timeline.timelines():
            self.scope.addItem(t["name"], t["id"])
        self.scope.setCurrentIndex(max(0, self.scope.findData(era["timeline_id"] if era else None)))
        form.addRow("Vale para", self.scope)
        self.color = ColorSwatches(TIMELINE_COLORS, allow_none=False, custom=True, size=16)
        self.color.set_current(era["color"] if era else TIMELINE_COLORS[3])
        form.addRow("Cor", self.color)
        self.desc = QPlainTextEdit(era["description"] if era else "")
        self.desc.setFixedHeight(70)
        form.addRow("Descrição", self.desc)
        lay.addLayout(form)
        lay.addWidget(_bb(self, "Salvar"))

    def accept(self) -> None:
        name = self.name.text().strip()
        if not name:
            self.name.setFocus()
            return
        values = dict(name=name, start_year=self.start.value(),
                      end_year=None if self.open_end.isChecked() else self.end.value(),
                      color=self.color.current, timeline_id=self.scope.currentData(),
                      description=self.desc.toPlainText().strip())
        if self.era_id:
            self.p.timeline.update_era(self.era_id, **values)
        else:
            self.era_id = self.p.timeline.create_era(values.pop("name"), values.pop("start_year"),
                                                     values.pop("end_year"), values.pop("color"),
                                                     values.pop("timeline_id"), values.pop("description"))
        super().accept()


class TimelineDialog(QDialog):
    def __init__(self, parent, p: Project, tid: int | None = None) -> None:
        super().__init__(parent)
        self.p = p
        self.tid = tid
        t = p.timeline.get_timeline(tid) if tid else None
        self.setWindowTitle("Editar linha temporal" if t else "Nova linha temporal")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        h = QLabel(self.windowTitle())
        h.setProperty("role", "h2")
        lay.addWidget(h)
        form = QFormLayout()
        self.name = QLineEdit(t["name"] if t else "")
        self.name.setPlaceholderText("Ex.: História do Império, Linha do Livro 1…")
        form.addRow("Nome", self.name)
        self.book = QComboBox()
        self.book.addItem(icons.icon("globe"), "Universo (geral)", None)
        for b in p.manuscript.books():
            self.book.addItem(icons.icon("book"), f"Livro: {b['title']}", b["id"])
        self.book.setCurrentIndex(max(0, self.book.findData(t["book_id"] if t else None)))
        form.addRow("Pertence a", self.book)
        self.color = ColorSwatches(TIMELINE_COLORS, allow_none=False, custom=True, size=16)
        self.color.set_current(t["color"] if t else TIMELINE_COLORS[len(p.timeline.timelines()) % len(TIMELINE_COLORS)])
        form.addRow("Cor", self.color)
        self.desc = QPlainTextEdit(t["description"] if t else "")
        self.desc.setFixedHeight(70)
        form.addRow("Descrição", self.desc)
        lay.addLayout(form)
        lay.addWidget(_bb(self, "Salvar"))

    def accept(self) -> None:
        name = self.name.text().strip()
        if not name:
            self.name.setFocus()
            return
        if self.tid:
            self.p.timeline.update_timeline(self.tid, name=name, color=self.color.current,
                                            description=self.desc.toPlainText().strip(),
                                            book_id=self.book.currentData())
        else:
            self.tid = self.p.timeline.create_timeline(name, self.color.current, self.desc.toPlainText().strip(),
                                                       self.book.currentData())
        super().accept()
