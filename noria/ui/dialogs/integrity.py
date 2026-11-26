"""Verificação de integridade do projeto."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QVBoxLayout)

from ...core import backup as bk
from ...core import integrity
from .. import icons
from ..theme import theme
from ..widgets import button


class IntegrityDialog(QDialog):
    def __init__(self, parent, ws) -> None:
        super().__init__(parent)
        self.ws = ws
        self.p = ws.project
        self.report = None
        self.setWindowTitle("Verificar integridade")
        self.resize(640, 480)
        lay = QVBoxLayout(self)
        h = QLabel("Verificação de integridade")
        h.setProperty("role", "h2")
        lay.addWidget(h)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        self.deep = QCheckBox("Verificação profunda (confere o conteúdo de cada imagem e arquivo; mais lenta)")
        lay.addWidget(self.deep)
        row = QHBoxLayout()
        row.addWidget(button("Verificar de novo", "ghost", "refresh-cw", self.run))
        row.addStretch(1)
        self.fix_btn = button("Reparar", "primary", "shield-check", self.repair)
        row.addWidget(self.fix_btn)
        row.addWidget(button("Fechar", "ghost", slot=self.accept))
        lay.addLayout(row)
        self.run()

    def run(self) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.report = integrity.check(self.p, deep=self.deep.isChecked())
        finally:
            QApplication.restoreOverrideCursor()
        self.list.clear()
        colors = {"erro": theme["danger"], "aviso": theme["warning"], "info": theme["info"]}
        icon_names = {"erro": "triangle-alert", "aviso": "triangle-alert", "info": "info"}
        for item in self.report.checked:
            it = QListWidgetItem(icons.icon("circle-check", fixed=theme["success"]), f"Verificado: {item}")
            self.list.addItem(it)
        for issue in self.report.issues:
            it = QListWidgetItem(icons.icon(icon_names.get(issue.severity, "info"), fixed=colors.get(issue.severity)),
                                 issue.message + ("  (reparável)" if issue.fix else ""))
            self.list.addItem(it)
        if self.report.ok and not self.report.issues:
            self.summary.setText("Tudo certo. O projeto está íntegro.")
            self.summary.setProperty("role", "success")
        elif self.report.ok:
            self.summary.setText("O projeto está íntegro. Há só detalhes de manutenção, que podem ser reparados.")
            self.summary.setProperty("role", "")
        else:
            self.summary.setText("Foram encontrados problemas. “Reparar” faz um backup antes e corrige o que for "
                                 "possível automaticamente.")
            self.summary.setProperty("role", "danger")
        self.summary.style().unpolish(self.summary)
        self.summary.style().polish(self.summary)
        self.fix_btn.setEnabled(bool(self.report.fixable))

    def repair(self) -> None:
        if not self.report or not self.report.fixable:
            return
        try:
            bk.auto_backup(self.p, "antes-de-reparar", int(self.ws.config.get("backup_keep", 30)))
        except Exception:
            pass
        n = integrity.repair(self.p, self.report)
        self.ws.bottom.show_message(f"{n} problema(s) reparado(s).")
        self.run()
