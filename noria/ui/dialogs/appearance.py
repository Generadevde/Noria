"""Aparência e temas: um tema para a escrita, outro para a comunidade, outro para a página de leitura; cores
personalizadas, fontes, tamanho e densidade. Tudo é aplicado na hora e salvo nas preferências."""
from __future__ import annotations

import copy

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QGridLayout,
                               QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from .. import fonts
from ..kit import label
from ..theme import DEFAULT_APPEARANCE, DENSITY, READING_THEMES, THEME_ORDER, Theme, theme
from ..widgets import button


class Swatch(QWidget):
    """Miniatura de um tema: barra, superfícies, texto e destaque."""
    clicked = Signal(str)

    def __init__(self, key: str, pal: dict, selected: bool) -> None:
        super().__init__()
        self.key = key
        self.pal = pal
        self.selected = selected
        self.setFixedSize(150, 104)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(pal.get("description", ""))

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self.clicked.emit(self.key)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = Theme.to_qcolor
        pal = self.pal
        r = QRectF(3, 3, self.width() - 6, 72)
        p.setPen(QPen(c(theme["accent"]) if self.selected else c(pal["border"]), 2.4 if self.selected else 1))
        p.setBrush(c(pal["bg1"]))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c(pal["bg0"]))
        p.drawRoundedRect(QRectF(r.x() + 6, r.y() + 6, 22, r.height() - 12), 5, 5)
        p.setBrush(c(pal["bg3"]))
        p.drawRoundedRect(QRectF(r.x() + 34, r.y() + 8, r.width() - 42, 26), 6, 6)
        p.drawRoundedRect(QRectF(r.x() + 34, r.y() + 40, r.width() - 42, 24), 6, 6)
        p.setBrush(c(pal["text"]))
        p.drawRoundedRect(QRectF(r.x() + 42, r.y() + 15, 60, 4), 2, 2)
        p.setBrush(c(pal["muted"]))
        p.drawRoundedRect(QRectF(r.x() + 42, r.y() + 23, 40, 3), 1.5, 1.5)
        p.setBrush(c(pal["accent"]))
        p.drawRoundedRect(QRectF(r.right() - 38, r.y() + 47, 26, 10), 5, 5)
        p.drawEllipse(QRectF(r.x() + 11, r.y() + 12, 12, 12))
        p.setPen(c(theme["text"]))
        f = p.font()
        f.setBold(self.selected)
        p.setFont(f)
        p.drawText(QRectF(0, 78, self.width(), 22), Qt.AlignmentFlag.AlignCenter, pal.get("label", self.key))
        p.end()


class ColorButton(QPushButton):
    def __init__(self, value: str, on_change) -> None:
        super().__init__()
        self.value = value
        self.on_change = on_change
        self.setFixedSize(QSize(64, 28))
        self.clicked.connect(self._pick)
        self._paint()

    def _paint(self) -> None:
        self.setStyleSheet(f"background: {self.value}; border: 1px solid {theme['border']}; border-radius: 6px;")

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(self.value), self, "Escolher cor")
        if c.isValid():
            self.value = c.name()
            self._paint()
            self.on_change()


class AppearanceDialog(QDialog):
    def __init__(self, parent, config) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Aparência e temas")
        self.setMinimumSize(720, 560)
        self.original = copy.deepcopy(theme.appearance)
        self.ap = copy.deepcopy(theme.appearance)
        lay = QVBoxLayout(self)
        h = label("Aparência e temas", "h2")
        lay.addWidget(h)
        lay.addWidget(label("Dois ambientes, duas atmosferas: escolha um tema para escrever, outro para a comunidade "
                            "e outro para a página de leitura. As mudanças aparecem na hora.", "hint", wrap=True))
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._grids: dict[str, QGridLayout] = {}
        for env, title in (("escrita", "Escrita"), ("comunidade", "Comunidade")):
            self.tabs.addTab(self._theme_tab(env), title)
        self.tabs.addTab(self._reading_tab(), "Leitura")
        self.tabs.addTab(self._custom_tab(), "Personalizado")
        self.tabs.addTab(self._text_tab(), "Fontes e densidade")
        row = QHBoxLayout()
        row.addWidget(button("Restaurar padrões", "ghost", "rotate-ccw", self._defaults))
        row.addStretch(1)
        row.addWidget(button("Cancelar", None, slot=self.reject))
        row.addWidget(button("Salvar", "primary", "check", self._save))
        lay.addLayout(row)

    # ---- abas --------------------------------------------------------------------------------
    def _theme_tab(self, env: str) -> QWidget:
        host = QWidget()
        v = QVBoxLayout(host)
        v.addWidget(label("Para escrever, organizar universos, personagens e notas." if env == "escrita" else
                          "Para a comunidade simulada: feed, fórum, perfis e leitura social.", "muted", wrap=True))
        grid = QGridLayout()
        grid.setSpacing(10)
        self._grids[env] = grid
        v.addLayout(grid)
        v.addStretch(1)
        self._fill_grid(env)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(host)
        return sc

    def _fill_grid(self, env: str) -> None:
        grid = self._grids[env]
        while grid.count():
            it = grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        cur = self.ap.get(env)
        for i, key in enumerate(THEME_ORDER):
            pal = theme.palette_of(key) if key != "personalizado" else self._custom_pal()
            sw = Swatch(key, pal, key == cur)
            sw.clicked.connect(lambda k, e=env: self._choose(e, k))
            grid.addWidget(sw, i // 4, i % 4)

    def _custom_pal(self) -> dict:
        from ..theme import custom_palette
        return custom_palette(self.ap.get("personalizado") or {})

    def _choose(self, env: str, key: str) -> None:
        self.ap[env] = key
        self._preview()
        self._fill_grid(env)

    def _reading_tab(self) -> QWidget:
        host = QWidget()
        v = QVBoxLayout(host)
        v.addWidget(label("A página do livro no modo leitura e na leitura social da comunidade.", "muted", wrap=True))
        self.read_buttons: dict[str, QPushButton] = {}
        row = QHBoxLayout()
        for key, rt in READING_THEMES.items():
            b = QPushButton(rt["label"])
            b.setCheckable(True)
            b.setMinimumSize(120, 70)
            b.setStyleSheet(f"QPushButton {{ background: {rt['page']}; color: {rt['text']}; border-radius: 10px; "
                            f"border: 2px solid {rt['rule']}; font-family: Literata; font-size: 12pt; }} "
                            f"QPushButton:checked {{ border: 2px solid {rt['accent']}; }}")
            b.setChecked(self.ap.get("leitura") == key)
            b.clicked.connect(lambda _=False, k=key: self._choose_reading(k))
            self.read_buttons[key] = b
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        form = QFormLayout()
        self.read_font = QComboBox()
        for fam in fonts.available_editor_families():
            self.read_font.addItem(fam, fam)
        self.read_font.setCurrentIndex(max(0, self.read_font.findData(self.ap.get("fonte_leitura", "Literata"))))
        self.read_font.currentIndexChanged.connect(self._preview)
        self.read_size = QDoubleSpinBox()
        self.read_size.setRange(10, 24)
        self.read_size.setSingleStep(0.5)
        self.read_size.setValue(float(self.ap.get("tamanho_leitura", 13.5)))
        self.read_size.valueChanged.connect(self._preview)
        self.read_width = QSpinBox()
        self.read_width.setRange(420, 1000)
        self.read_width.setSingleStep(20)
        self.read_width.setSuffix(" px")
        self.read_width.setValue(int(self.ap.get("largura_leitura", 680)))
        self.read_width.valueChanged.connect(self._preview)
        form.addRow("Fonte do livro:", self.read_font)
        form.addRow("Tamanho:", self.read_size)
        form.addRow("Largura da coluna:", self.read_width)
        v.addLayout(form)
        v.addStretch(1)
        return host

    def _choose_reading(self, key: str) -> None:
        self.ap["leitura"] = key
        for k, b in self.read_buttons.items():
            b.setChecked(k == key)
        self._preview()

    def _custom_tab(self) -> QWidget:
        host = QWidget()
        v = QVBoxLayout(host)
        v.addWidget(label("Monte o seu tema a partir de um existente. Ele aparece como “Personalizado” nas abas de "
                          "escrita e comunidade.", "muted", wrap=True))
        spec = dict(self.ap.get("personalizado") or DEFAULT_APPEARANCE["personalizado"])
        self.ap["personalizado"] = spec
        form = QFormLayout()
        self.base = QComboBox()
        for key in THEME_ORDER[:-1]:
            self.base.addItem(theme.palette_of(key)["label"], key)
        self.base.setCurrentIndex(max(0, self.base.findData(spec.get("base", "literario"))))
        self.base.currentIndexChanged.connect(self._base_changed)
        form.addRow("Partir de:", self.base)
        self.colors: dict[str, ColorButton] = {}
        for key, text in (("fundo", "Fundo"), ("superficie", "Superfícies"), ("destaque", "Destaque"),
                          ("texto", "Texto")):
            cb = ColorButton(spec.get(key, "#888888"), self._custom_changed)
            self.colors[key] = cb
            form.addRow(text + ":", cb)
        v.addLayout(form)
        v.addWidget(button("Usar o personalizado na escrita", None, "palette",
                           lambda: self._choose("escrita", "personalizado")), 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(button("Usar o personalizado na comunidade", None, "palette",
                           lambda: self._choose("comunidade", "personalizado")), 0, Qt.AlignmentFlag.AlignLeft)
        v.addStretch(1)
        return host

    def _base_changed(self) -> None:
        base = theme.palette_of(self.base.currentData())
        for key, pk in (("fundo", "bg1"), ("superficie", "bg3"), ("destaque", "accent"), ("texto", "text")):
            self.colors[key].value = str(base[pk])
            self.colors[key]._paint()
        self._custom_changed()

    def _custom_changed(self) -> None:
        self.ap["personalizado"] = {"base": self.base.currentData(), **{k: b.value for k, b in self.colors.items()}}
        self._preview()
        for env in self._grids:
            self._fill_grid(env)

    def _text_tab(self) -> QWidget:
        host = QWidget()
        form = QFormLayout(host)
        self.ui_font = QComboBox()
        for fam in ["Inter"] + [f for f in fonts.all_families() if f != "Inter"][:80]:
            self.ui_font.addItem(fam, fam)
        self.ui_font.setCurrentIndex(max(0, self.ui_font.findData(self.ap.get("fonte_interface", "Inter"))))
        self.ui_font.currentIndexChanged.connect(self._preview)
        form.addRow("Fonte da interface:", self.ui_font)
        self.title_font = QComboBox()
        self.title_font.addItem("Do tema", "")
        for fam in fonts.available_editor_families():
            self.title_font.addItem(fam, fam)
        self.title_font.setCurrentIndex(max(0, self.title_font.findData(self.ap.get("fonte_titulos", ""))))
        self.title_font.currentIndexChanged.connect(self._preview)
        form.addRow("Títulos (escrita):", self.title_font)
        self.scale = QSlider(Qt.Orientation.Horizontal)
        self.scale.setRange(85, 140)
        self.scale.setSingleStep(5)
        self.scale.setPageStep(5)
        self.scale.setValue(int(self.ap.get("escala", 100)))
        self.scale_lab = QLabel(f"{self.scale.value()}%")
        self.scale.valueChanged.connect(lambda v: (self.scale_lab.setText(f"{v}%")))
        self.scale.sliderReleased.connect(self._preview)
        srow = QHBoxLayout()
        srow.addWidget(self.scale, 1)
        srow.addWidget(self.scale_lab)
        form.addRow("Tamanho das letras:", srow)
        self.density = QComboBox()
        for key, text in (("compacta", "Compacta"), ("confortavel", "Confortável"), ("espacosa", "Espaçosa")):
            self.density.addItem(text, key)
        self.density.setCurrentIndex(max(0, self.density.findData(self.ap.get("densidade", "confortavel"))))
        self.density.currentIndexChanged.connect(self._preview)
        form.addRow("Densidade:", self.density)
        form.addRow("", label("Em telas pequenas (1366×768), “Compacta” mostra mais conteúdo; “Espaçosa” deixa tudo "
                              "mais arejado.", "hint", wrap=True))
        assert set(DENSITY) >= {"compacta", "confortavel", "espacosa"}
        return host

    # ---- aplicar --------------------------------------------------------------------------------
    def _collect(self) -> None:
        self.ap["fonte_leitura"] = self.read_font.currentData()
        self.ap["tamanho_leitura"] = float(self.read_size.value())
        self.ap["largura_leitura"] = int(self.read_width.value())
        self.ap["fonte_interface"] = self.ui_font.currentData()
        self.ap["fonte_titulos"] = self.title_font.currentData()
        self.ap["escala"] = int(self.scale.value())
        self.ap["densidade"] = self.density.currentData()

    def _preview(self) -> None:
        if not hasattr(self, "density"):
            return
        self._collect()
        theme.configure(self.ap)

    def _defaults(self) -> None:
        self.ap = copy.deepcopy(DEFAULT_APPEARANCE)
        theme.configure(self.ap)
        self.accept()
        self.config.set("aparencia", self.ap)

    def _save(self) -> None:
        self._collect()
        theme.configure(self.ap)
        self.config.set("aparencia", copy.deepcopy(self.ap))
        self.config.set("theme", "dark" if theme.dark else "light")
        self.accept()

    def reject(self) -> None:
        theme.configure(self.original)
        super().reject()
