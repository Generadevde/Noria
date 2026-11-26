"""Diálogo de exportação: o que exportar, formato, página, tipografia e estrutura."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QScrollArea, QToolButton, QVBoxLayout, QWidget)

from ...core.manuscript import KIND_LABELS
from ...core.text import safe_filename
from ...export import FORMATS, ExportOptions, write
from ...export.builders import build
from ...export.model import PAGE_SIZES_MM
from ..editor.textformat import SEPARATOR_CHOICES
from ..fonts import available_editor_families
from ..widgets import button, error
from ..widgets.common import exec_dialog

PRESETS = {
    "book": ("Livro impresso (14×21 cm)", dict(page_size="14x21 cm", margin_top=18, margin_bottom=20, margin_inner=20,
                                               margin_outer=15, mirror=True, font="Literata", font_size=11,
                                               line_height=1.2, indent_mm=6, paragraph_spacing=0, justify=True,
                                               title_page=True, toc=True, chapter_new_page=True, page_numbers=True)),
    "manuscript": ("Manuscrito para editora (A4)", dict(page_size="A4", margin_top=25, margin_bottom=25,
                                                        margin_inner=30, margin_outer=25, mirror=False,
                                                        font="Courier Prime", font_size=12, line_height=1.75,
                                                        indent_mm=12.5, paragraph_spacing=0, justify=False,
                                                        title_page=True, toc=False, chapter_new_page=True,
                                                        page_numbers=True)),
    "screen": ("Leitura em tela (A5)", dict(page_size="A5", margin_top=15, margin_bottom=15, margin_inner=14,
                                            margin_outer=14, mirror=False, font="Literata", font_size=11.5,
                                            line_height=1.3, indent_mm=5, paragraph_spacing=0, justify=True,
                                            title_page=True, toc=True, chapter_new_page=True, page_numbers=True)),
    "classic": ("Clássico (EB Garamond, 16×23 cm)", dict(page_size="16x23 cm", margin_top=20, margin_bottom=22,
                                                         margin_inner=22, margin_outer=17, mirror=True,
                                                         font="EB Garamond", font_size=12, line_height=1.18,
                                                         indent_mm=6, paragraph_spacing=0, justify=True,
                                                         title_page=True, toc=True, chapter_new_page=True,
                                                         page_numbers=True)),
}


class ExportDialog(QDialog):
    def __init__(self, parent, ws, ref: tuple | None = None) -> None:
        super().__init__(parent)
        self.ws = ws
        self.p = ws.project
        self.setWindowTitle("Exportar")
        self.resize(940, 680)
        saved = self.p.setting("export") or {}
        self.opts = ExportOptions.from_dict(saved)
        if not saved:
            self.opts.separator = self.p.setting("separator") or "* * *"
        outer = QVBoxLayout(self)
        title = QLabel("Exportar")
        title.setProperty("role", "h2")
        outer.addWidget(title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        cols = QHBoxLayout(body)
        cols.setSpacing(16)
        left = QVBoxLayout()
        right = QVBoxLayout()
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)

        # o quê
        box = QGroupBox("O que exportar")
        bl = QVBoxLayout(box)
        self.target = QComboBox()
        self._fill_targets(ref)
        self.target.currentIndexChanged.connect(self._target_changed)
        bl.addWidget(self.target)
        left.addWidget(box)

        # formato
        box = QGroupBox("Formato")
        fl = QHBoxLayout(box)
        fl.setSpacing(4)
        self.fmt_group = QButtonGroup(self)
        self.fmt_buttons = {}
        for key, (label, _ext) in FORMATS.items():
            b = QToolButton()
            b.setText(label.split(" (")[0] if key != "epub" else "EPUB")
            b.setToolTip(label)
            b.setCheckable(True)
            b.setProperty("kind", "chip")
            b.clicked.connect(lambda _=False, k=key: self._set_fmt(k))
            self.fmt_group.addButton(b)
            self.fmt_buttons[key] = b
            fl.addWidget(b)
        fl.addStretch(1)
        left.addWidget(box)

        # estrutura
        box = QGroupBox("Estrutura")
        sl = QVBoxLayout(box)
        self.title_page = QCheckBox("Folha de rosto (título, subtítulo e autor)")
        self.toc = QCheckBox("Sumário")
        self.chapter_new_page = QCheckBox("Cada capítulo começa em página nova")
        self.numbered = QCheckBox("Numerar capítulos (“Capítulo 1: …”)")
        self.scene_titles = QCheckBox("Mostrar títulos das cenas (em vez de separadores)")
        self.synopsis = QCheckBox("Incluir sinopses")
        self.page_numbers = QCheckBox("Números de página")
        self.embed_font = QCheckBox("Incorporar a fonte no EPUB")
        self.app_enc = QCheckBox("Anexar a enciclopédia (apêndice)")
        self.app_tl = QCheckBox("Anexar a cronologia (apêndice)")
        for w in (self.title_page, self.toc, self.chapter_new_page, self.numbered, self.scene_titles, self.synopsis,
                  self.page_numbers, self.embed_font, self.app_enc, self.app_tl):
            sl.addWidget(w)
        sep_row = QHBoxLayout()
        sep_row.addWidget(QLabel("Separador de cenas"))
        self.separator = QComboBox()
        self.separator.setEditable(True)
        self.separator.addItems(SEPARATOR_CHOICES)
        sep_row.addWidget(self.separator, 1)
        sl.addLayout(sep_row)
        left.addWidget(box)
        left.addStretch(1)

        # predefinições
        box = QGroupBox("Modelo rápido")
        pl = QVBoxLayout(box)
        self.preset = QComboBox()
        self.preset.addItem("— escolher um modelo —", "")
        for key, (label, _v) in PRESETS.items():
            self.preset.addItem(label, key)
        self.preset.activated.connect(self._apply_preset)
        pl.addWidget(self.preset)
        right.addWidget(box)

        # página
        self.page_box = QGroupBox("Página")
        pg = QGridLayout(self.page_box)
        self.page_size = QComboBox()
        self.page_size.addItems(list(PAGE_SIZES_MM))
        pg.addWidget(QLabel("Tamanho"), 0, 0)
        pg.addWidget(self.page_size, 0, 1, 1, 3)
        self.m_top, self.m_bottom, self.m_inner, self.m_outer = (self._mm() for _ in range(4))
        pg.addWidget(QLabel("Superior"), 1, 0)
        pg.addWidget(self.m_top, 1, 1)
        pg.addWidget(QLabel("Inferior"), 1, 2)
        pg.addWidget(self.m_bottom, 1, 3)
        pg.addWidget(QLabel("Interna"), 2, 0)
        pg.addWidget(self.m_inner, 2, 1)
        pg.addWidget(QLabel("Externa"), 2, 2)
        pg.addWidget(self.m_outer, 2, 3)
        self.mirror = QCheckBox("Margens espelhadas (frente e verso)")
        pg.addWidget(self.mirror, 3, 0, 1, 4)
        right.addWidget(self.page_box)

        # tipografia
        self.type_box = QGroupBox("Texto")
        tf = QFormLayout(self.type_box)
        self.font = QComboBox()
        self.font.addItems(available_editor_families())
        self.font.setEditable(True)
        tf.addRow("Fonte", self.font)
        self.font_size = self._spin(7, 24, 0.5, " pt")
        tf.addRow("Tamanho", self.font_size)
        self.line_height = self._spin(1.0, 3.0, 0.05, " ×")
        tf.addRow("Entrelinha", self.line_height)
        self.indent = self._spin(0, 30, 0.5, " mm")
        tf.addRow("Recuo da 1ª linha", self.indent)
        self.para_spacing = self._spin(0, 24, 1, " pt")
        tf.addRow("Espaço entre parágrafos", self.para_spacing)
        self.justify = QCheckBox("Justificar o texto")
        tf.addRow("", self.justify)
        right.addWidget(self.type_box)
        right.addStretch(1)

        # destino
        dest = QHBoxLayout()
        dest.addWidget(QLabel("Salvar em"))
        self.path = QLineEdit()
        dest.addWidget(self.path, 1)
        dest.addWidget(button("Escolher…", "ghost", slot=self._choose_path))
        outer.addLayout(dest)
        row = QHBoxLayout()
        self.status = QLabel("")
        self.status.setProperty("role", "muted")
        row.addWidget(self.status, 1)
        cancel = button("Fechar", "ghost", slot=self.reject)
        self.go = button("Exportar", "primary", "file-down", self._export)
        row.addWidget(cancel)
        row.addWidget(self.go)
        outer.addLayout(row)

        for combo in self.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
        for spin in self.findChildren(QDoubleSpinBox):
            spin.setMinimumWidth(80)
        self._load_opts()
        self._set_fmt(self.opts.fmt if self.opts.fmt in FORMATS else "pdf")
        self._target_changed()

    # ---- montagem ------------------------------------------------------------------
    @staticmethod
    def _mm() -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(0, 80)
        s.setSingleStep(1)
        s.setDecimals(1)
        s.setSuffix(" mm")
        return s

    @staticmethod
    def _spin(lo: float, hi: float, step: float, suffix: str) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(2 if step < 0.1 else 1)
        s.setSuffix(suffix)
        return s

    def _fill_targets(self, ref: tuple | None) -> None:
        p = self.p
        items: list[tuple[str, tuple]] = []
        if ref and ref[0] == "node" and ref[1]:
            node = p.manuscript.get(ref[1])
            if node:
                items.append((f"{KIND_LABELS.get(node['kind'], '')}: {node['title']}", ("node", node["id"])))
                for a in p.manuscript.ancestors(node["id"]):
                    if a["kind"] in ("book", "part"):
                        items.append((f"{KIND_LABELS[a['kind']]}: {a['title']}", ("node", a["id"])))
        if ref and ref[0] == "entry":
            e = p.encyclopedia.get(ref[1])
            if e:
                items.append((f"Ficha: {e['name']}", ("entry", e["id"])))
                cat = p.encyclopedia.category(e["category_id"])
                if cat:
                    items.append((f"Todas as fichas de {cat['name']}", ("category", cat["id"])))
        if ref and ref[0] == "category":
            cat = p.encyclopedia.category(ref[1])
            if cat:
                items.append((f"Todas as fichas de {cat['name']}", ("category", cat["id"])))
        if ref and ref[0] == "timeline":
            book = self.ws.panel("timeline").filters().get("book_id")
            if book:
                b = p.manuscript.get(book)
                items.append((f"Cronologia do livro {b['title']}", ("timeline", book)))
        for b in p.manuscript.books():
            t = ("node", b["id"])
            if t not in [i[1] for i in items]:
                items.append((f"Livro: {b['title']}", t))
        items.append(("Projeto inteiro (todos os livros)", ("project",)))
        items.append(("Enciclopédia completa", ("encyclopedia",)))
        for c in p.encyclopedia.categories():
            t = ("category", c["id"])
            if t not in [i[1] for i in items] and c["count"]:
                items.append((f"Fichas: {c['name']}", t))
        items.append(("Cronologia do universo", ("timeline", None)))
        for b in p.manuscript.books():
            t = ("timeline", b["id"])
            if t not in [i[1] for i in items]:
                items.append((f"Cronologia do livro {b['title']}", t))
        for label, t in items:
            self.target.addItem(label, t)

    def _load_opts(self) -> None:
        o = self.opts
        self.title_page.setChecked(o.title_page)
        self.toc.setChecked(o.toc)
        self.chapter_new_page.setChecked(o.chapter_new_page)
        self.numbered.setChecked(o.numbered_chapters)
        self.scene_titles.setChecked(o.scene_titles)
        self.synopsis.setChecked(o.include_synopsis)
        self.page_numbers.setChecked(o.page_numbers)
        self.embed_font.setChecked(o.embed_font)
        self.app_enc.setChecked(o.appendix_encyclopedia)
        self.app_tl.setChecked(o.appendix_timeline)
        self.separator.setCurrentText(o.separator)
        self.page_size.setCurrentText(o.page_size)
        self.m_top.setValue(o.margin_top)
        self.m_bottom.setValue(o.margin_bottom)
        self.m_inner.setValue(o.margin_inner)
        self.m_outer.setValue(o.margin_outer)
        self.mirror.setChecked(o.mirror)
        self.font.setCurrentText(o.font)
        self.font_size.setValue(o.font_size)
        self.line_height.setValue(o.line_height)
        self.indent.setValue(o.indent_mm)
        self.para_spacing.setValue(o.paragraph_spacing)
        self.justify.setChecked(o.justify)

    def _collect(self) -> ExportOptions:
        o = self.opts
        o.title_page = self.title_page.isChecked()
        o.toc = self.toc.isChecked()
        o.chapter_new_page = self.chapter_new_page.isChecked()
        o.numbered_chapters = self.numbered.isChecked()
        o.scene_titles = self.scene_titles.isChecked()
        o.include_synopsis = self.synopsis.isChecked()
        o.page_numbers = self.page_numbers.isChecked()
        o.embed_font = self.embed_font.isChecked()
        o.appendix_encyclopedia = self.app_enc.isChecked()
        o.appendix_timeline = self.app_tl.isChecked()
        o.separator = self.separator.currentText().strip() or "* * *"
        o.page_size = self.page_size.currentText()
        o.margin_top = self.m_top.value()
        o.margin_bottom = self.m_bottom.value()
        o.margin_inner = self.m_inner.value()
        o.margin_outer = self.m_outer.value()
        o.mirror = self.mirror.isChecked()
        o.font = self.font.currentText().strip() or "Literata"
        o.font_size = self.font_size.value()
        o.line_height = self.line_height.value()
        o.indent_mm = self.indent.value()
        o.paragraph_spacing = self.para_spacing.value()
        o.justify = self.justify.isChecked()
        return o

    def _apply_preset(self, i: int) -> None:
        key = self.preset.itemData(i)
        if not key:
            return
        for k, v in PRESETS[key][1].items():
            setattr(self.opts, k, v)
        self._load_opts()

    def _set_fmt(self, fmt: str) -> None:
        self.opts.fmt = fmt
        for k, b in self.fmt_buttons.items():
            b.setChecked(k == fmt)
        paged = fmt in ("pdf", "docx")
        self.page_box.setEnabled(paged)
        self.type_box.setEnabled(fmt in ("pdf", "docx", "epub"))
        self.page_numbers.setEnabled(paged)
        self.embed_font.setEnabled(fmt == "epub")
        self.mirror.setEnabled(paged)
        self.chapter_new_page.setEnabled(fmt in ("pdf", "docx"))
        self.toc.setEnabled(fmt in ("pdf", "docx", "epub"))
        self._update_path()

    def _target_changed(self, *_a) -> None:
        t = self.target.currentData() or ("project",)
        book_like = t[0] in ("node", "project")
        for w in (self.chapter_new_page, self.numbered, self.scene_titles, self.synopsis):
            w.setVisible(book_like)
        self.app_enc.setVisible(t[0] == "project")
        self.app_tl.setVisible(t[0] == "project")
        self._update_path()

    def _default_name(self) -> str:
        label = self.target.currentText().split(": ", 1)[-1]
        return safe_filename(label, "exportacao")

    def _update_path(self) -> None:
        ext = FORMATS[self.opts.fmt][1]
        base_dir = Path(self.ws.config.get("last_export_dir") or Path.home())
        cur = self.path.text().strip()
        if cur and Path(cur).parent.exists():
            base_dir = Path(cur).parent
        self.path.setText(str(base_dir / (self._default_name() + ext)))

    def _choose_path(self) -> None:
        ext = FORMATS[self.opts.fmt][1]
        path, _ = QFileDialog.getSaveFileName(self, "Salvar como", self.path.text(),
                                              f"{FORMATS[self.opts.fmt][0]} (*{ext})")
        if path:
            if not path.lower().endswith(ext):
                path += ext
            self.path.setText(path)

    def _export(self) -> None:
        opts = self._collect()
        target = self.target.currentData()
        path = Path(self.path.text().strip())
        if not path.name:
            return
        if path.suffix.lower() != FORMATS[opts.fmt][1]:
            path = path.with_name(path.name + FORMATS[opts.fmt][1])
        if not path.parent.exists():
            try:
                path.parent.mkdir(parents=True)
            except OSError as exc:
                error(self, "Pasta inválida", str(exc))
                return
        self.ws.commit()
        self.status.setText("Exportando…")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            doc = build(self.p, target, opts)
            write(doc, path, opts)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            import traceback
            traceback.print_exc()
            error(self, "Falha ao exportar", str(exc))
            self.status.setText("")
            return
        QApplication.restoreOverrideCursor()
        self.p.set_setting("export", opts.to_dict())
        self.ws.config.set("last_export_dir", str(path.parent))
        self.status.setText(f"Exportado: {path.name}")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle("Exportação concluída")
        box.setText("<b>Exportação concluída</b>")
        box.setInformativeText(str(path))
        open_file = box.addButton("Abrir arquivo", QMessageBox.ButtonRole.AcceptRole)
        open_file.setProperty("kind", "primary")
        open_dir = box.addButton("Abrir pasta", QMessageBox.ButtonRole.ActionRole)
        box.addButton("OK", QMessageBox.ButtonRole.RejectRole)
        exec_dialog(box)
        if box.clickedButton() is open_file:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        elif box.clickedButton() is open_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
