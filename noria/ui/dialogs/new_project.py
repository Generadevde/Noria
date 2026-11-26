"""Diálogo de novo projeto."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QRadioButton, QVBoxLayout)

from ...core.config import Config
from ...core.project import GENRES
from ...core.text import safe_filename
from ..widgets import button


class NewProjectDialog(QDialog):
    def __init__(self, parent, config: Config) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Novo projeto")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        h = QLabel("Novo projeto")
        h.setProperty("role", "h2")
        lay.addWidget(h)
        sub = QLabel("Um projeto guarda um universo inteiro: livros, personagens, locais, cronologias e notas.")
        sub.setProperty("role", "muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Ex.: As Sete Esferas")
        self.name.textChanged.connect(self._update_path)
        form.addRow("Nome", self.name)
        self.genre = QComboBox()
        self.genre.setEditable(True)
        self.genre.addItems([""] + GENRES)
        self.genre.lineEdit().setPlaceholderText("Escolha ou escreva")
        form.addRow("Gênero", self.genre)
        self.author = QLineEdit()
        self.author.setPlaceholderText("Seu nome ou pseudônimo (opcional)")
        form.addRow("Autor", self.author)
        self.desc = QPlainTextEdit()
        self.desc.setPlaceholderText("Premissa, ideia central… (opcional)")
        self.desc.setFixedHeight(70)
        form.addRow("Descrição", self.desc)
        prow = QHBoxLayout()
        self.folder = QLineEdit(str(config.projects_dir()))
        prow.addWidget(self.folder, 1)
        prow.addWidget(button("Alterar…", "ghost", slot=self._choose))
        form.addRow("Salvar em", prow)
        self.path_hint = QLabel("")
        self.path_hint.setProperty("role", "hint")
        self.path_hint.setWordWrap(True)
        form.addRow("", self.path_hint)
        lay.addLayout(form)
        lay.addWidget(QLabel("Começar com"))
        self.tpl = QButtonGroup(self)
        for i, (key, text) in enumerate((("book", "Um livro com o primeiro capítulo"),
                                         ("series", "Uma série com três livros"),
                                         ("stories", "Uma pasta para contos"),
                                         ("empty", "Projeto em branco"))):
            r = QRadioButton(text)
            r.setProperty("tpl", key)
            if i == 0:
                r.setChecked(True)
            self.tpl.addButton(r)
            lay.addWidget(r)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = bb.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText("Criar projeto")
        self.ok.setProperty("kind", "primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addSpacing(6)
        lay.addWidget(bb)
        self._update_path()
        self.name.setFocus()

    def _choose(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Onde salvar o projeto", self.folder.text())
        if d:
            self.folder.setText(d)
            self._update_path()

    def _update_path(self) -> None:
        name = safe_filename(self.name.text(), "Projeto")
        self.path_hint.setText(f"Será criada a pasta: {Path(self.folder.text()) / name}")
        self.ok.setEnabled(bool(self.name.text().strip()))

    def _accept(self) -> None:
        if not self.name.text().strip():
            return
        self.accept()

    def values(self) -> dict:
        tpl = self.tpl.checkedButton().property("tpl") if self.tpl.checkedButton() else "book"
        return {"name": self.name.text().strip(), "genre": self.genre.currentText().strip(),
                "author": self.author.text().strip(), "description": self.desc.toPlainText().strip(),
                "folder": Path(self.folder.text().strip() or str(self.config.projects_dir())), "template": tpl}
