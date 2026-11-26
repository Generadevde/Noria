"""Configurações do projeto: dados, aparência do editor (com prévia) e metas."""
from __future__ import annotations

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from ...core.project import GENRES, PROJECT_DEFAULTS
from ..editor.rich_edit import RichEdit, make_document
from ..editor.textformat import SEPARATOR_CHOICES, EditorStyle
from ..fonts import all_families
from ..theme import theme
from ..widgets import RoundedImage, button, info, pick_color

SAMPLE = ("<h2>Capítulo 1 — A biblioteca</h2>"
          "<p>O vento uivava sobre as colinas de Valdor quando Tomé encontrou o livro. Ninguém sabia de onde ele "
          "viera, nem quem o deixara ali, entre as prateleiras esquecidas da ala norte.</p>"
          "<p>— Quem está aí? — perguntou, com a voz trêmula. A resposta veio num sussurro que parecia sair das "
          "próprias páginas.</p><p align=\"center\">* * *</p>"
          "<p>Do outro lado do império, o conselho se reunia em silêncio. <i>Ninguém</i> ousava dizer o nome da "
          "<b>Corrupção</b> em voz alta.</p>")

EDITOR_PRESETS = {
    "Clássico (padrão)": dict(PROJECT_DEFAULTS["editor"]),
    "Livro antigo (sépia)": dict(PROJECT_DEFAULTS["editor"], font="EB Garamond", size=15, line_height=150,
                                 bg_color="#f4ecd8", text_color="#3b2f22", width=680, align="justify"),
    "Máquina de escrever": dict(PROJECT_DEFAULTS["editor"], font="Courier Prime", size=12, line_height=180,
                                indent=2.5, width=700, align="left"),
    "Folha de papel": dict(PROJECT_DEFAULTS["editor"], page_mode=True, bg_color="#fdfcf8", text_color="#222222",
                           width=740, margin_top=48),
    "Noite (alto contraste)": dict(PROJECT_DEFAULTS["editor"], bg_color="#0d0f12", text_color="#f2efe8",
                                   size=14, line_height=170),
    "Moderno (sem serifa)": dict(PROJECT_DEFAULTS["editor"], font="Inter", size=12, line_height=170, indent=0,
                                 paragraph_spacing=12),
}


class ColorField(QWidget):
    """Botão de cor com opção “cor do tema”."""

    def __init__(self, value: str, on_change) -> None:
        super().__init__()
        self.value = value or ""
        self.on_change = on_change
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.btn = QPushButton()
        self.btn.setFixedWidth(120)
        self.btn.clicked.connect(self._pick)
        self.reset = button("Usar a do tema", "link", slot=self._reset)
        lay.addWidget(self.btn)
        lay.addWidget(self.reset)
        lay.addStretch(1)
        self._paint()

    def _paint(self) -> None:
        if self.value:
            c = QColor(self.value)
            fg = "#000000" if c.lightness() > 140 else "#ffffff"
            self.btn.setText(self.value)
            self.btn.setStyleSheet(f"QPushButton {{ background: {self.value}; color: {fg}; }}")
        else:
            self.btn.setText("Cor do tema")
            self.btn.setStyleSheet("")
        self.reset.setVisible(bool(self.value))

    def _pick(self) -> None:
        c = pick_color(self, self.value or "#888888")
        if c:
            self.value = c
            self._paint()
            self.on_change()

    def _reset(self) -> None:
        self.value = ""
        self._paint()
        self.on_change()

    def set_value(self, v: str) -> None:
        self.value = v or ""
        self._paint()


class ProjectSettingsDialog(QDialog):
    def __init__(self, parent, ws) -> None:
        super().__init__(parent)
        self.ws = ws
        self.p = ws.project
        self.setWindowTitle("Configurações do projeto")
        self.resize(900, 640)
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self.tabs.addTab(self._project_tab(), "Projeto")
        self.tabs.addTab(self._editor_tab(), "Editor")
        self.tabs.addTab(self._goals_tab(), "Metas")
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Cancelar", "ghost", slot=self.reject))
        row.addWidget(button("Salvar", "primary", "check", self._save))
        lay.addLayout(row)
        self._preview_timer = QTimer(self, singleShot=True, interval=120)
        self._preview_timer.timeout.connect(self._update_preview)
        self._update_preview()

    # ---- projeto -------------------------------------------------------------------
    def _project_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(20)
        info_ = self.p.info()
        col = QVBoxLayout()
        self.cover = RoundedImage(140, 196, 10, "book")
        self.cover_id = info_["cover_id"]
        cover = self.p.media.get(self.cover_id) if self.cover_id else None
        self.cover.set_path(self.p.media.thumb_path(cover) if cover else None)
        self.cover.clicked.connect(self._choose_cover)
        col.addWidget(self.cover)
        col.addWidget(button("Escolher capa…", "ghost", "image", self._choose_cover))
        col.addWidget(button("Remover capa", "link", slot=self._remove_cover))
        col.addSpacing(14)
        lab = QLabel("Imagem de identificação")
        lab.setProperty("role", "section")
        col.addWidget(lab)
        self.ident = RoundedImage(72, 72, 36, "feather", circle=True)
        self.ident_id = info_["image_id"]
        ident = self.p.media.get(self.ident_id) if self.ident_id else None
        self.ident.set_path(self.p.media.thumb_path(ident) if ident else None)
        self.ident.setToolTip("Ícone do projeto (aparece na tela inicial e na visão geral)")
        self.ident.clicked.connect(self._choose_ident)
        col.addWidget(self.ident)
        col.addWidget(button("Remover", "link", slot=self._remove_ident))
        col.addStretch(1)
        lay.addLayout(col)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.name = QLineEdit(info_["name"])
        form.addRow("Nome", self.name)
        self.genre = QComboBox()
        self.genre.setEditable(True)
        self.genre.addItems([""] + GENRES)
        self.genre.setCurrentText(info_["genre"])
        form.addRow("Gênero", self.genre)
        self.author = QLineEdit(self.p.setting("author", ""))
        self.author.setPlaceholderText("Usado na folha de rosto das exportações")
        form.addRow("Autor", self.author)
        self.desc = QPlainTextEdit(info_["description"])
        self.desc.setFixedHeight(120)
        form.addRow("Descrição", self.desc)
        folder = QLabel(str(self.p.folder))
        folder.setProperty("role", "hint")
        folder.setWordWrap(True)
        folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow("Pasta", folder)
        lay.addLayout(form, 1)
        return w

    def _choose_cover(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Escolher capa", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        mid, _new = self.p.media.import_file(path, category="Capas", title="Capa do projeto")
        self.cover_id = mid
        self.cover.set_path(self.p.media.thumb_path(mid))

    def _remove_cover(self) -> None:
        self.cover_id = None
        self.cover.set_path(None)

    def _choose_ident(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Imagem de identificação", "",
                                              "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        mid, _new = self.p.media.import_file(path, category="Capas", title="Imagem do projeto")
        self.ident_id = mid
        self.ident.set_path(self.p.media.thumb_path(mid))

    def _remove_ident(self) -> None:
        self.ident_id = None
        self.ident.set_path(None)

    # ---- editor --------------------------------------------------------------------
    def _editor_tab(self) -> QWidget:
        ed = dict(PROJECT_DEFAULTS["editor"])
        ed.update(self.p.setting("editor") or {})
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(16)
        left = QVBoxLayout()
        form = QFormLayout()
        form.setVerticalSpacing(7)
        self.preset = QComboBox()
        self.preset.addItem("— aplicar um modelo —", "")
        for k in EDITOR_PRESETS:
            self.preset.addItem(k, k)
        self.preset.activated.connect(self._apply_preset)
        form.addRow("Modelo", self.preset)
        self.font = QComboBox()
        self.font.setEditable(True)
        self.font.addItems(all_families())
        self.font.setCurrentText(ed["font"])
        form.addRow("Fonte", self.font)
        self.size = self._dspin(8, 36, 0.5, " pt", ed["size"])
        form.addRow("Tamanho", self.size)
        self.line_height = self._ispin(100, 300, 5, " %", ed["line_height"])
        form.addRow("Entrelinha", self.line_height)
        self.indent = self._dspin(0, 6, 0.1, " em", ed["indent"])
        form.addRow("Recuo da 1ª linha", self.indent)
        self.para = self._ispin(0, 60, 1, " px", ed["paragraph_spacing"])
        form.addRow("Espaço entre parágrafos", self.para)
        self.width = self._ispin(380, 1600, 10, " px", ed["width"])
        form.addRow("Largura da página", self.width)
        self.margin_top = self._ispin(0, 240, 4, " px", ed["margin_top"])
        form.addRow("Margem superior", self.margin_top)
        self.margin_side = self._ispin(0, 240, 4, " px", ed["margin_side"])
        form.addRow("Margem lateral mínima", self.margin_side)
        self.align = QComboBox()
        self.align.addItem("À esquerda", "left")
        self.align.addItem("Justificado", "justify")
        self.align.setCurrentIndex(max(0, self.align.findData(ed["align"])))
        self.align.currentIndexChanged.connect(self._changed)
        form.addRow("Alinhamento", self.align)
        self.text_color = ColorField(ed.get("text_color", ""), self._changed)
        form.addRow("Cor do texto", self.text_color)
        self.bg_color = ColorField(ed.get("bg_color", ""), self._changed)
        form.addRow("Cor do fundo", self.bg_color)
        self.page_mode = QCheckBox("Mostrar o texto como uma folha sobre a mesa")
        self.page_mode.setChecked(bool(ed.get("page_mode")))
        self.page_mode.toggled.connect(self._changed)
        form.addRow("Folha", self.page_mode)
        self.separator = QComboBox()
        self.separator.setEditable(True)
        self.separator.addItems(SEPARATOR_CHOICES)
        self.separator.setCurrentText(self.p.setting("separator") or "* * *")
        self.separator.currentTextChanged.connect(self._changed)
        form.addRow("Separador de cena", self.separator)
        self.dashes = QCheckBox("Trocar -- por travessão (—)")
        self.dashes.setChecked(bool(ed.get("smart_dashes", True)))
        form.addRow("", self.dashes)
        self.quotes = QCheckBox("Aspas tipográficas (“ ” e ’)")
        self.quotes.setChecked(bool(ed.get("smart_quotes", True)))
        form.addRow("", self.quotes)
        for wd in (self.font,):
            wd.currentTextChanged.connect(self._changed)
        left.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(button("Usar como padrão em projetos novos", "link", slot=self._make_default))
        row.addStretch(1)
        left.addLayout(row)
        left.addStretch(1)
        lay.addLayout(left, 0)
        right = QVBoxLayout()
        lab = QLabel("Prévia")
        lab.setProperty("role", "section")
        right.addWidget(lab)
        self.preview = RichEdit(self, "manuscript")
        self.preview.setReadOnly(True)
        right.addWidget(self.preview, 1)
        hint = QLabel("A aparência do editor vale só para a tela. A exportação tem suas próprias opções de "
                      "página e tipografia.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        right.addWidget(hint)
        lay.addLayout(right, 1)
        return w

    def _dspin(self, lo, hi, step, suffix, value) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(1)
        s.setSuffix(suffix)
        s.setValue(float(value))
        s.valueChanged.connect(self._changed)
        return s

    def _ispin(self, lo, hi, step, suffix, value) -> QSpinBox:
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setSuffix(suffix)
        s.setValue(int(value))
        s.valueChanged.connect(self._changed)
        return s

    def _editor_values(self) -> dict:
        return {
            "font": self.font.currentText().strip() or "Literata", "size": self.size.value(),
            "line_height": self.line_height.value(), "indent": self.indent.value(),
            "paragraph_spacing": self.para.value(), "width": self.width.value(),
            "margin_top": self.margin_top.value(), "margin_side": self.margin_side.value(),
            "align": self.align.currentData(), "text_color": self.text_color.value,
            "bg_color": self.bg_color.value, "page_mode": self.page_mode.isChecked(),
            "smart_dashes": self.dashes.isChecked(), "smart_quotes": self.quotes.isChecked(),
        }

    def _apply_preset(self, i: int) -> None:
        key = self.preset.itemData(i)
        if not key:
            return
        v = EDITOR_PRESETS[key]
        self.font.setCurrentText(v["font"])
        self.size.setValue(float(v["size"]))
        self.line_height.setValue(int(v["line_height"]))
        self.indent.setValue(float(v["indent"]))
        self.para.setValue(int(v["paragraph_spacing"]))
        self.width.setValue(int(v["width"]))
        self.margin_top.setValue(int(v["margin_top"]))
        self.margin_side.setValue(int(v["margin_side"]))
        self.align.setCurrentIndex(max(0, self.align.findData(v["align"])))
        self.text_color.set_value(v.get("text_color", ""))
        self.bg_color.set_value(v.get("bg_color", ""))
        self.page_mode.setChecked(bool(v.get("page_mode")))
        self._changed()

    def _changed(self, *_a) -> None:
        self._preview_timer.start()

    def _update_preview(self) -> None:
        st = EditorStyle.from_settings(self._editor_values(), self.separator.currentText(), 100)
        st.width = min(st.width, 600)
        doc = make_document(SAMPLE.replace("* * *", self.separator.currentText() or "* * *"), st, self)
        old = self.preview.document()
        ours = old is not None and old.parent() is self
        self.preview.set_style(st)
        self.preview.set_doc(doc)
        if ours and old is not doc:
            old.deleteLater()

    def _make_default(self) -> None:
        self.ws.config.set("editor_defaults", self._editor_values())
        info(self, "Padrão salvo", "Projetos novos vão começar com esta aparência do editor.")

    # ---- metas ----------------------------------------------------------------------
    def _goals_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        form.setContentsMargins(16, 16, 16, 16)
        form.setVerticalSpacing(12)
        self.daily = QSpinBox()
        self.daily.setRange(0, 100000)
        self.daily.setSingleStep(250)
        self.daily.setSpecialValueText("Sem meta")
        self.daily.setSuffix(" palavras")
        self.daily.setValue(int(self.p.setting("daily_goal") or 0))
        form.addRow("Meta diária", self.daily)
        self.total = QSpinBox()
        self.total.setRange(0, 10_000_000)
        self.total.setSingleStep(5000)
        self.total.setSpecialValueText("Sem meta")
        self.total.setSuffix(" palavras")
        self.total.setValue(int(self.p.setting("project_goal") or 0))
        form.addRow("Meta do projeto (livros)", self.total)
        self.deadline_on = QCheckBox("Tenho um prazo")
        self.deadline = QDateEdit()
        self.deadline.setCalendarPopup(True)
        self.deadline.setDisplayFormat("dd/MM/yyyy")
        dl = self.p.setting("deadline") or ""
        if dl:
            self.deadline_on.setChecked(True)
            self.deadline.setDate(QDate.fromString(dl, "yyyy-MM-dd"))
        else:
            self.deadline.setDate(QDate.currentDate().addMonths(3))
        self.deadline.setEnabled(self.deadline_on.isChecked())
        self.deadline_on.toggled.connect(self.deadline.setEnabled)
        row = QHBoxLayout()
        row.addWidget(self.deadline_on)
        row.addWidget(self.deadline)
        row.addStretch(1)
        form.addRow("Prazo", row)
        hint = QLabel("Metas por capítulo, parte ou livro ficam no painel à direita de cada item. "
                      "Com prazo e meta do projeto, a visão geral mostra quantas palavras por dia faltam.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        form.addRow("", hint)
        return w

    # ---- salvar ---------------------------------------------------------------------
    def _save(self) -> None:
        p = self.p
        name = self.name.text().strip() or p.name
        p.update_info(name=name, genre=self.genre.currentText().strip(), description=self.desc.toPlainText().strip(),
                      cover_id=self.cover_id or "", image_id=self.ident_id or "")
        p.set_setting("author", self.author.text().strip())
        p.set_setting("daily_goal", self.daily.value())
        p.set_setting("project_goal", self.total.value())
        p.set_setting("deadline", self.deadline.date().toString("yyyy-MM-dd") if self.deadline_on.isChecked() else "")
        new_editor = self._editor_values()
        old_editor = p.setting("editor") or {}
        sep = self.separator.currentText().strip() or "* * *"
        if sep != p.setting("separator"):
            p.set_setting("separator", sep)
        if new_editor != {k: old_editor.get(k) for k in new_editor}:
            merged = dict(old_editor)
            merged.update(new_editor)
            p.set_setting("editor", merged)
        self.accept()
