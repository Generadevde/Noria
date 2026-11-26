"""Backups e restauração."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QHeaderView)

from ...core import backup as bk
from ...core.config import Config
from ...core.project import Project
from ...core.text import human_datetime
from ..widgets import button, confirm, error, info

REASONS = {"auto": "automático", "abertura": "ao abrir", "fechamento": "ao fechar", "manual": "manual",
           "recuperacao": "após fechamento inesperado", "antes-de-restaurar": "antes de uma restauração",
           "completo": "cópia completa", "externo": "cópia externa"}


class BackupsDialog(QDialog):
    def __init__(self, parent, p: Project, config: Config) -> None:
        super().__init__(parent)
        self.p = p
        self.config = config
        self.restore_path: Path | None = None
        self.setWindowTitle("Backups e restauração")
        self.resize(720, 520)
        lay = QVBoxLayout(self)
        h = QLabel("Backups e restauração")
        h.setProperty("role", "h2")
        lay.addWidget(h)
        hint = QLabel("O NÓRIA faz backups do projeto sozinho: ao abrir, durante a escrita e ao fechar. Restaurar "
                      "substitui os textos, fichas, notas e cronologia pelo estado do backup — o estado atual é "
                      "guardado antes, então você sempre pode voltar.")
        hint.setWordWrap(True)
        hint.setProperty("role", "muted")
        lay.addWidget(hint)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Quando", "Tipo", "Tamanho"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._sync)
        lay.addWidget(self.table, 1)
        ext = config.get("external_backup_dir")
        ext_lab = QLabel(f"Cópias completas também vão para: {ext}" if ext else
                         "Dica: defina uma pasta de cópias completas (pendrive, nuvem) em Ferramentas › Preferências.")
        ext_lab.setProperty("role", "hint")
        ext_lab.setWordWrap(True)
        lay.addWidget(ext_lab)
        row = QHBoxLayout()
        row.addWidget(button("Fazer backup agora", "ghost", "shield-check", self._backup_now))
        row.addWidget(button("Abrir pasta de backups", "ghost", "folder-open",
                             lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p.backup_dir)))))
        row.addStretch(1)
        self.restore_btn = button("Restaurar este backup…", "primary", "archive-restore", self._restore)
        row.addWidget(self.restore_btn)
        row.addWidget(button("Fechar", "ghost", slot=self.reject))
        lay.addLayout(row)
        self.refresh()

    def refresh(self) -> None:
        self.items = bk.list_backups(self.p.folder)
        self.table.setRowCount(len(self.items))
        for i, b in enumerate(self.items):
            when = QTableWidgetItem(f"{b.created:%d/%m/%Y %H:%M}  ({human_datetime(b.created.isoformat(sep=' '))})")
            kind = QTableWidgetItem(REASONS.get(b.reason, b.reason) + (" · com imagens" if b.full else ""))
            size = QTableWidgetItem(f"{b.size / 1024:.0f} KB" if b.size < 1024 * 1024 else
                                    f"{b.size / 1024 / 1024:.1f} MB")
            size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            for col, it in enumerate((when, kind, size)):
                self.table.setItem(i, col, it)
        self._sync()

    def _sync(self) -> None:
        self.restore_btn.setEnabled(bool(self.table.selectedItems()))

    def _backup_now(self) -> None:
        try:
            bk.auto_backup(self.p, "manual", int(self.config.get("backup_keep", 30)))
        except Exception as exc:
            error(self, "Falha no backup", str(exc))
            return
        self.refresh()

    def _restore(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        b = self.items[rows[0].row()]
        if confirm(self, "Restaurar backup", f"O projeto voltará ao estado de {b.created:%d/%m/%Y às %H:%M}.\n\n"
                                             "O estado atual será guardado como backup “antes de uma restauração”, "
                                             "para você poder desfazer.", "Restaurar"):
            self.restore_path = b.path
            self.accept()
