"""Diálogo do Conselho Editorial privado (IA local, opcional). Mostra o escopo exato antes de enviar."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QTextBrowser,
                               QVBoxLayout)

from ...core.text import count_words
from ...services import editorial as ed
from ..widgets import button, error

DEFAULT_URL = "http://127.0.0.1:8080"


class _Worker(QThread):
    done = Signal(object)

    def __init__(self, url: str, model: str, text: str, tasks: list[str]) -> None:
        super().__init__()
        self.url, self.model, self.text, self.tasks = url, model, text, tasks

    def run(self) -> None:
        from ...community.provider import LocalProvider, ProviderConfig
        from ...services import local_ai
        try:
            url = self.url
            if url == "gerenciada":
                url = local_ai.start()
            prov = LocalProvider(ProviderConfig(url=url, model=self.model, max_tokens=1400, temperature=0.3,
                                                timeout_s=600))
            self.done.emit(ed.analyze(prov, self.text, self.tasks))
        except Exception as exc:  # noqa: BLE001
            self.done.emit(exc)


class EditorialDialog(QDialog):
    def __init__(self, main, title: str, text: str) -> None:
        super().__init__(main)
        self.main = main
        self.text = text
        self.worker = None
        self.setWindowTitle("Conselho editorial privado")
        self.resize(760, 620)
        lay = QVBoxLayout(self)
        words = count_words(text)
        cut = len(text) > ed.MAX_CHARS
        scope = QLabel(f"<b>Escopo exato:</b> “{title}” — {words} palavras"
                       + (f" (só os primeiros {ed.MAX_CHARS} caracteres; selecione um trecho para analisar outra parte)"
                          if cut else "") + ". Vai apenas para o servidor de IA <b>deste computador</b>. Nada vai para "
                       "a comunidade, e nada no texto muda sozinho.")
        scope.setWordWrap(True)
        lay.addWidget(scope)
        grid = QGridLayout()
        self.tasks = {}
        for i, (k, label) in enumerate(ed.TASKS.items()):
            cb = QCheckBox(label.split(" (")[0].capitalize())
            cb.setToolTip(label)
            cb.setChecked(k in ("clareza", "repeticao", "dialogos"))
            self.tasks[k] = cb
            grid.addWidget(cb, i // 4, i % 4)
        lay.addLayout(grid)
        row = QHBoxLayout()
        cfg = main.config.get("editorial_ia") or {}
        from ...services import local_ai
        self.managed = local_ai.ready()
        self.url = QLineEdit(cfg.get("url", DEFAULT_URL))
        self.url.setVisible(not self.managed)
        self.model = QLineEdit(cfg.get("model", ""))
        self.model.setPlaceholderText("modelo (opcional)")
        self.model.setVisible(not self.managed)
        row.addWidget(QLabel("IA local do NÓRIA (liga sozinha)" if self.managed else "Servidor local:"))
        if not self.managed:
            row.addWidget(button("Baixar a IA (um clique)…", "ghost", "download", lambda: main.local_ai()))
        row.addWidget(self.url, 2)
        row.addWidget(self.model, 1)
        self.go = button("Analisar", "primary", "sparkles", self.start)
        row.addWidget(self.go)
        lay.addLayout(row)
        self.out = QTextBrowser()
        self.out.setHtml("<p>Escolha o foco e clique em Analisar. Cada observação mostra o trecho exato, se é erro ou "
                         "preferência e a certeza. Aplicar qualquer sugestão é com você, no editor.</p>")
        lay.addWidget(self.out, 1)
        lay.addWidget(button("Fechar", None, slot=self.reject))

    def start(self) -> None:
        tasks = [k for k, cb in self.tasks.items() if cb.isChecked()]
        self.main.config.set("editorial_ia", {"url": self.url.text().strip(), "model": self.model.text().strip()})
        self.go.setEnabled(False)
        self.out.setHtml("<p>Analisando com a IA local… (você pode continuar escrevendo em outra janela)</p>")
        url = "gerenciada" if self.managed else self.url.text().strip()
        self.worker = _Worker(url, self.model.text().strip(), self.text, tasks)
        self.worker.done.connect(self._done)
        self.worker.start()

    def _done(self, res) -> None:
        import html as _h
        self.go.setEnabled(True)
        w, self.worker = self.worker, None
        if w is not None:
            w.wait(2000)
        if isinstance(res, Exception):
            self.out.setHtml(f"<p>Não foi possível analisar: {_h.escape(str(res))}</p><p>Confira se o servidor local "
                             "está rodando (por exemplo: <code>llama-server -m modelo.gguf --port 8080</code>).</p>")
            return
        notes, dropped = res
        parts = [f"<p class='muted'>{len(notes)} observação(ões)"
                 + (f" · {dropped} descartada(s) porque o trecho citado não existe no texto" if dropped else "")
                 + ". Gerado por IA local; pode errar.</p>"]
        for n in notes:
            parts.append(f"<p><b>“{_h.escape(n.excerpt)}”</b><br>{_h.escape(n.problem)}<br><i>{_h.escape(n.kind)} · "
                         f"certeza {_h.escape(n.certainty)}</i>"
                         + (f"<br>Sugestão: {_h.escape(n.suggestion)}" if n.suggestion else "") + "</p>")
        if not notes:
            parts.append("<p>Nada importante apontado.</p>")
        self.out.setHtml("".join(parts))

    def reject(self) -> None:
        if self.worker is not None:
            error(self, "Aguarde", "A análise ainda está rodando.")
            return
        super().reject()
