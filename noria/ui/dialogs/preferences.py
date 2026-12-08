"""Preferências do aplicativo (valem para todos os projetos)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout)

from ...core.config import Config
from ..widgets import button


class PreferencesDialog(QDialog):
    def __init__(self, parent, config: Config) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Preferências do NÓRIA")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        h = QLabel("Preferências")
        h.setProperty("role", "h2")
        lay.addWidget(h)

        box = QGroupBox("Aparência e escrita")
        f = QFormLayout(box)
        ap_btn = button("Aparência e temas…", None, "palette", self._appearance,
                        "Temas da escrita, da comunidade e da leitura; cores, fontes, tamanho e densidade")
        f.addRow("Tema", ap_btn)
        self.format_bar = QCheckBox("Mostrar a barra de formatação no editor")
        self.format_bar.setChecked(bool(config.get("show_format_bar", True)))
        f.addRow("", self.format_bar)
        self.typewriter = QCheckBox("Rolagem de máquina de escrever no modo foco (linha atual no centro)")
        self.typewriter.setChecked(bool(config.get("typewriter", False)))
        f.addRow("", self.typewriter)
        self.reopen = QCheckBox("Ao iniciar, reabrir o último projeto direto na Escrivaninha")
        self.reopen.setChecked(bool(config.get("abrir_na_escrivaninha", True)))
        f.addRow("", self.reopen)
        self.tour = QCheckBox("Oferecer o tour guiado ao abrir um projeto pela primeira vez")
        self.tour.setChecked(bool(config.get("offer_tour", True)))
        f.addRow("", self.tour)
        from ...services.desk import NAMING_CHOICES
        self.naming = QComboBox()
        for k, label in NAMING_CHOICES.items():
            self.naming.addItem(label, k)
        self.naming.setCurrentIndex(max(0, self.naming.findData(config.get("free_text_naming", "numero"))))
        f.addRow("Nome dos textos livres", self.naming)
        lay.addWidget(box)

        box = QGroupBox("Salvamento e segurança")
        f = QFormLayout(box)
        self.autosave = QDoubleSpinBox()
        self.autosave.setRange(0.3, 10)
        self.autosave.setSingleStep(0.5)
        self.autosave.setSuffix(" s")
        self.autosave.setValue(int(config.get("autosave_ms", 1000)) / 1000)
        f.addRow("Salvar após parar de digitar", self.autosave)
        self.backup_interval = QSpinBox()
        self.backup_interval.setRange(5, 240)
        self.backup_interval.setSuffix(" min")
        self.backup_interval.setValue(int(config.get("backup_interval_min", 30)))
        f.addRow("Backup automático a cada", self.backup_interval)
        self.backup_keep = QSpinBox()
        self.backup_keep.setRange(3, 500)
        self.backup_keep.setValue(int(config.get("backup_keep", 30)))
        f.addRow("Backups guardados por projeto", self.backup_keep)
        row = QHBoxLayout()
        self.ext = QLineEdit(config.get("external_backup_dir", ""))
        self.ext.setPlaceholderText("Opcional: pendrive, HD externo ou pasta sincronizada com a nuvem")
        row.addWidget(self.ext, 1)
        row.addWidget(button("Escolher…", "ghost", slot=self._choose_ext))
        f.addRow("Pasta de cópias completas", row)
        self.ext_keep = QSpinBox()
        self.ext_keep.setRange(1, 200)
        self.ext_keep.setValue(int(config.get("external_backup_keep", 10)))
        f.addRow("Cópias completas guardadas", self.ext_keep)
        hint = QLabel("Com uma pasta definida, o NÓRIA guarda ali uma cópia completa do projeto (textos e imagens) "
                      "ao fechá-lo, no máximo uma vez por dia, e sempre que você pedir “Fazer backup agora”.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        f.addRow("", hint)
        lay.addWidget(box)

        box = QGroupBox("Projetos")
        f = QFormLayout(box)
        row = QHBoxLayout()
        self.projects = QLineEdit(str(config.projects_dir()))
        row.addWidget(self.projects, 1)
        row.addWidget(button("Escolher…", "ghost", slot=self._choose_projects))
        f.addRow("Pasta padrão", row)
        lay.addWidget(box)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Cancelar", "ghost", slot=self.reject))
        row.addWidget(button("Salvar", "primary", "check", self._save))
        lay.addLayout(row)

    def _choose_ext(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Pasta para cópias completas", self.ext.text() or str(Path.home()))
        if d:
            self.ext.setText(d)

    def _choose_projects(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Pasta padrão dos projetos", self.projects.text())
        if d:
            self.projects.setText(d)

    def _save(self) -> None:
        c = self.config
        c.set("show_format_bar", self.format_bar.isChecked(), save=False)
        c.set("typewriter", self.typewriter.isChecked(), save=False)
        c.set("offer_tour", self.tour.isChecked(), save=False)
        c.set("abrir_na_escrivaninha", self.reopen.isChecked(), save=False)
        c.set("free_text_naming", self.naming.currentData(), save=False)
        c.set("autosave_ms", int(self.autosave.value() * 1000), save=False)
        c.set("backup_interval_min", self.backup_interval.value(), save=False)
        c.set("backup_keep", self.backup_keep.value(), save=False)
        c.set("external_backup_dir", self.ext.text().strip(), save=False)
        c.set("external_backup_keep", self.ext_keep.value(), save=False)
        c.set("projects_dir", self.projects.text().strip(), save=False)
        c.save()
        self.accept()

    def _appearance(self) -> None:
        main = self.parent()
        if hasattr(main, "appearance"):
            main.appearance()
        else:
            from .appearance import AppearanceDialog
            AppearanceDialog(self, self.config).exec()
