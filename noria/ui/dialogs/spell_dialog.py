"""Ortografia: estado do corretor, dicionário pt-BR com um clique e dicionário pessoal."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout

from ...services import spell
from ..widgets import button


class _Download(QThread):
    progress = Signal(int, int, str)
    done = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.cancelled = False

    def run(self) -> None:
        try:
            self.done.emit(spell.download_dictionary(lambda a, b, t: self.progress.emit(a, b, t),
                                                     lambda: self.cancelled))
        except Exception as exc:  # noqa: BLE001
            self.done.emit(exc)


class SpellDialog(QDialog):
    def __init__(self, main) -> None:
        super().__init__(main)
        self.main = main
        self.job: _Download | None = None
        self.setWindowTitle("Ortografia")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        h = QLabel("Corretor ortográfico")
        h.setProperty("role", "h2")
        lay.addWidget(h)
        lay.addWidget(self._hint("Sublinha palavras fora do dicionário enquanto você escreve; o botão direito mostra "
                                 "sugestões. Tudo é local: o texto não sai do computador. Nomes da sua enciclopédia "
                                 "e do manuscrito contam como corretos."))
        self.on = QCheckBox("Verificar ortografia enquanto escrevo (F7)")
        self.on.setChecked(bool(main.config.get("ortografia", True)))
        self.on.toggled.connect(self._toggle)
        lay.addWidget(self.on)
        self.state = QLabel("")
        self.state.setWordWrap(True)
        lay.addWidget(self.state)
        self.bar = QProgressBar()
        self.bar.hide()
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.get_btn = button("Baixar dicionário de português (5 MB)", "primary", "download", self._download)
        row.addWidget(self.get_btn)
        row.addWidget(button("Abrir dicionário pessoal", None, "book-marked", self._personal))
        row.addStretch(1)
        row.addWidget(button("Fechar", None, slot=self.accept))
        lay.addLayout(row)
        lay.addWidget(self._hint("Dicionário: VERO (LibreOffice), licenças LGPLv3/MPL, versão fixa conferida por "
                                 "SHA-256. Motor: Hunspell do sistema (já vem no Linux Mint)."))
        self._refresh()

    def _hint(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setProperty("role", "hint")
        return lab

    def _refresh(self) -> None:
        st = spell.status()
        where = f"<br>Dicionário em: {st.dictionary}" if st.dictionary else ""
        self.state.setText(f"<b>{'Pronto' if st.ready else 'Estado'}:</b> {st.message}{where}")
        self.get_btn.setVisible(bool(st.engine) and not st.dictionary)

    def _toggle(self, on: bool) -> None:
        self.main.config.set("ortografia", on)
        spell.enabled = on
        if on:
            self.main.start_spell()
        self.main.rehighlight_spell()

    def _download(self) -> None:
        self.get_btn.setEnabled(False)
        self.bar.show()
        self.bar.setRange(0, 0)
        self.job = _Download()
        self.job.progress.connect(self._progress)
        self.job.done.connect(self._done)
        self.job.start()

    def _progress(self, a: int, b: int, text: str) -> None:
        self.bar.setRange(0, max(1, b))
        self.bar.setValue(a)
        self.state.setText(text)

    def _done(self, res) -> None:
        self.bar.hide()
        self.get_btn.setEnabled(True)
        if isinstance(res, Exception):
            self.state.setText(f"Não foi possível baixar: {res}")
            return
        spell.reset()
        self.main.start_spell()
        self._refresh()

    def _personal(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        p = spell.personal_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch(exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def reject(self) -> None:
        if self.job is not None and self.job.isRunning():
            self.job.cancelled = True
            self.job.wait(5000)
        super().reject()
