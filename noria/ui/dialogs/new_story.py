"""Nova história: só o título e o destino; o resto é opcional e fica para depois."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QRadioButton, QVBoxLayout)

from ...core.project import is_project_dir
from ...services import desk
from ..widgets import button


class NewStoryDialog(QDialog):
    def __init__(self, main) -> None:
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Nova história")
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        hint = QLabel("Só o título é necessário. Sinopse, capa e fichas podem vir depois — ou nunca.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        form = QFormLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText("Título da história")
        form.addRow("Título:", self.title)
        lay.addLayout(form)
        self.group = QButtonGroup(self)
        self.r_existing = QRadioButton("Num universo que já existe")
        self.r_new = QRadioButton("Num universo novo")
        self.r_alone = QRadioButton("História independente (um projeto só para ela)")
        for i, r in enumerate((self.r_existing, self.r_new, self.r_alone)):
            self.group.addButton(r, i)
        self.universe = QComboBox()
        cur = main.project.folder.resolve() if main.project is not None and not desk.is_inbox(main.project) else None
        if cur is not None:
            self.universe.addItem(f"{main.project.name} (aberto agora)", str(cur))
        inbox = desk.inbox_folder(main.config)
        for r in main.config.recent():
            p = Path(r["path"])
            if is_project_dir(p) and (cur is None or p.resolve() != cur) and p.resolve() != inbox.resolve():
                self.universe.addItem(r.get("name") or p.name, str(p))
        self.universe_name = QLineEdit()
        self.universe_name.setPlaceholderText("Nome do universo (se vazio, usa o título)")
        lay.addWidget(self.r_existing)
        row = QHBoxLayout()
        row.setContentsMargins(24, 0, 0, 0)
        row.addWidget(self.universe)
        lay.addLayout(row)
        lay.addWidget(self.r_new)
        row = QHBoxLayout()
        row.setContentsMargins(24, 0, 0, 0)
        row.addWidget(self.universe_name)
        lay.addLayout(row)
        lay.addWidget(self.r_alone)
        if self.universe.count():
            self.r_existing.setChecked(True)
        else:
            self.r_existing.setEnabled(False)
            self.universe.setEnabled(False)
            self.r_alone.setChecked(True)
        self.group.idClicked.connect(lambda _i: self._sync())
        self.title.textChanged.connect(lambda _t: self._sync())
        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(button("Cancelar", None, slot=self.reject))
        self.ok = button("Começar a escrever", "primary", "pen-line", self.accept)
        btns.addWidget(self.ok)
        lay.addLayout(btns)
        self._sync()
        self.title.setFocus()

    def _sync(self) -> None:
        self.universe.setEnabled(self.r_existing.isChecked())
        self.universe_name.setEnabled(self.r_new.isChecked())
        self.ok.setEnabled(bool(self.title.text().strip()))

    def values(self) -> dict:
        mode = {0: "existing", 1: "new", 2: "alone"}[self.group.checkedId()]
        return {"title": self.title.text().strip(), "mode": mode, "path": self.universe.currentData(),
                "universe": self.universe_name.text().strip() or self.title.text().strip()}
