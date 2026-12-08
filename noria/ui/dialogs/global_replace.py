"""Substituir em todo o projeto, com prévia de cada ocorrência."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QVBoxLayout)

from ...services import replace as rep
from ..widgets import button, confirm


class GlobalReplaceDialog(QDialog):
    def __init__(self, main, ws) -> None:
        super().__init__(main)
        self.ws = ws
        self.p = ws.project
        self.hits: list[rep.Hit] = []
        self.setWindowTitle("Substituir em todo o projeto")
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.find = QLineEdit()
        self.repl = QLineEdit()
        self.scope = QComboBox()
        self.scope.addItem("Todo o manuscrito e rascunhos", None)
        for b in self.p.manuscript.books():
            self.scope.addItem(f"Só o livro: {b['title']}", b["id"])
        self.whole = QCheckBox("Palavra inteira")
        self.whole.setChecked(True)
        self.case = QCheckBox("Diferenciar maiúsculas")
        opts = QHBoxLayout()
        opts.addWidget(self.whole)
        opts.addWidget(self.case)
        opts.addStretch(1)
        opts.addWidget(button("Procurar", None, "search", self.search))
        form.addRow("Procurar:", self.find)
        form.addRow("Substituir por:", self.repl)
        form.addRow("Onde:", self.scope)
        form.addRow("", opts)
        lay.addLayout(form)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        self.info = QLabel("Edições já publicadas nunca mudam. Antes de alterar, cada texto ganha uma versão no "
                           "histórico.")
        self.info.setWordWrap(True)
        self.info.setProperty("role", "hint")
        lay.addWidget(self.info)
        row = QHBoxLayout()
        row.addWidget(button("Marcar todas", "ghost", slot=lambda: self._mark(True)))
        row.addWidget(button("Desmarcar todas", "ghost", slot=lambda: self._mark(False)))
        row.addStretch(1)
        row.addWidget(button("Fechar", None, slot=self.reject))
        self.go = button("Substituir marcadas", "primary", "replace", self.apply)
        self.go.setEnabled(False)
        row.addWidget(self.go)
        lay.addLayout(row)
        self.find.returnPressed.connect(self.search)

    def search(self) -> None:
        self.ws.commit()
        self.hits = rep.find(self.p, self.find.text(), self.scope.currentData(), self.whole.isChecked(),
                             self.case.isChecked())
        self.list.clear()
        for h in self.hits:
            it = QListWidgetItem(f"{h.title} — …{h.context}…")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.list.addItem(it)
        self.info.setText(f"{len(self.hits)} ocorrência(s). Desmarque as que não devem mudar.")
        self.go.setEnabled(bool(self.hits))

    def _mark(self, on: bool) -> None:
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def apply(self) -> None:
        chosen = [h for i, h in enumerate(self.hits) if self.list.item(i).checkState() == Qt.CheckState.Checked]
        if not chosen or not confirm(self, "Substituir", f"Trocar {len(chosen)} ocorrência(s) de “{self.find.text()}” "
                                                         f"por “{self.repl.text()}”?", "Substituir"):
            return
        n = rep.apply(self.p, self.find.text(), self.repl.text(), chosen, self.whole.isChecked(), self.case.isChecked())
        for v in self.ws.views.values():
            fn = getattr(v, "reload_from_db", None)
            if fn and getattr(v, "node_id", None) in {h.node_id for h in chosen}:
                fn()
        self.ws.bottom.show_message(f"{n} ocorrência(s) substituída(s). As versões anteriores estão no histórico.")
        self.search()
