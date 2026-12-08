"""IA local com um clique: baixar o llama.cpp e o modelo, testar, desligar e apagar."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout)

from ...services import local_ai as ai
from ..widgets import button, confirm, error, info


def gb(n: int) -> str:
    return f"{n / 1e9:.1f}".replace(".", ",") + " GB"


class _Job(QThread):
    progress = Signal(int, int, str)
    done = Signal(object)

    def __init__(self, fn) -> None:
        super().__init__()
        self.fn = fn
        self.cancelled = False

    def run(self) -> None:
        try:
            self.done.emit(self.fn(self))
        except Exception as exc:  # noqa: BLE001
            self.done.emit(exc)


class LocalAIDialog(QDialog):
    def __init__(self, main) -> None:
        super().__init__(main)
        self.main = main
        self.job: _Job | None = None
        self.setWindowTitle("IA local do NÓRIA")
        self.setMinimumWidth(720)
        lay = QVBoxLayout(self)
        m = ai.MODELS[ai.DEFAULT_MODEL]
        head = QLabel(f"<h3>{m.name}</h3>"
                      f"<p>{m.note}</p>"
                      f"<p><b>Tamanho:</b> {gb(m.size)} · <b>licença:</b> {m.license} · <b>origem:</b> {m.origin} · "
                      f"precisa de ~{m.ram_gb:.0f} GB de RAM livres <i>só enquanto estiver ligada</i>.<br>"
                      "<b>Programa:</b> llama.cpp (licença MIT), baixado das versões oficiais no GitHub.</p>"
                      "<p>A internet é usada só para baixar estes arquivos. Depois, tudo roda neste computador, "
                      "desconectado: nenhum texto seu sai daqui. A IA liga quando a comunidade ou o conselho editorial "
                      f"precisam e desliga sozinha depois de {ai.IDLE_MINUTES} minutos parada.</p>")
        head.setWordWrap(True)
        lay.addWidget(head)
        self.vulkan = QCheckBox("Usar a placa de vídeo integrada (Vulkan) — mais rápido, experimental")
        self.vulkan.setChecked(ai.load_state().get("server_kind") == "vulkan")
        lay.addWidget(self.vulkan)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.hide()
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.go = button("Baixar e ligar", "primary", "download", self.install)
        row.addWidget(self.go)
        self.test_btn = button("Testar", None, "refresh-cw", self.test)
        row.addWidget(self.test_btn)
        self.eval_btn = button("Testar com meus capítulos", None, "flask-conical", self.evaluate,
                               "Pede ~11 textos de leitores (comentários, teoria, resenha, fanart, Wiki…) numa cópia "
                               "descartável da comunidade e grava um relatório para você avaliar a qualidade")
        row.addWidget(self.eval_btn)
        self.cancel_btn = button("Cancelar", None, "x", self.cancel)
        row.addWidget(self.cancel_btn)
        row.addStretch(1)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(button("Usar meu arquivo .gguf…", "ghost", "file", self.own_file,
                              "Se você já tem um modelo baixado, use-o no lugar do Qwen3 8B"))
        row2.addWidget(button("Desligar", "ghost", "circle", self.stop, "Libera a memória agora"))
        row2.addWidget(button("Apagar a IA", "ghost", "trash-2", self.remove, "Apaga o programa e os modelos baixados"))
        row2.addStretch(1)
        row2.addWidget(button("Fechar", None, slot=self.accept))
        lay.addLayout(row2)
        self.refresh()

    def refresh(self, msg: str = "") -> None:
        exe, model = ai.server_binary(), ai.model_path()
        st = ai.load_state()
        parts = [f"Programa: {'instalado (' + st.get('server_tag', '') + ', ' + st.get('server_kind', '') + ')' if exe else 'não instalado'}",
                 f"Modelo: {model.name if model else 'não baixado'}",
                 f"Agora: {'ligada em ' + (ai.url() or '') if ai.running() else 'desligada'}"]
        self.status.setText(" · ".join(parts) + (f"\n{msg}" if msg else ""))
        busy = self.job is not None
        self.go.setEnabled(not busy)
        self.go.setText("Atualizar / reinstalar" if ai.ready() else "Baixar e ligar")
        self.test_btn.setEnabled(not busy and ai.ready())
        self.eval_btn.setEnabled(not busy and ai.ready())
        self.cancel_btn.setVisible(busy)

    def _run(self, fn, on_done) -> None:
        self.job = _Job(fn)
        self.job.progress.connect(self._progress)
        self.job.done.connect(lambda res: self._finished(res, on_done))
        self.bar.setRange(0, 0)
        self.bar.show()
        self.refresh()
        self.job.start()

    def _progress(self, done: int, total: int, label: str) -> None:
        if done < 0:  # contagem de textos (teste com capítulos), não de bytes
            k = -done - 1
            self.bar.setRange(0, total)
            self.bar.setValue(k)
            self.status.setText(f"Texto {k + 1} de {total}: {label}…" if k < total else "Gravando o relatório…")
        elif total:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(1000 * done / total))
            self.status.setText(f"{label}: {gb(done)} de {gb(total)}")
        else:
            self.status.setText(f"{label}: {gb(done)}")

    def _finished(self, res, on_done) -> None:
        job, self.job = self.job, None
        if job is not None:
            job.wait(2000)
        self.bar.hide()
        if isinstance(res, Exception):
            self.refresh(f"Não foi possível: {res}")
        else:
            on_done(res)

    def install(self) -> None:
        vulkan = self.vulkan.isChecked()

        def work(job: _Job):
            prog = lambda d, t, label: job.progress.emit(d, t, label)  # noqa: E731
            stop = lambda: job.cancelled  # noqa: E731
            if not ai.server_binary() or ai.load_state().get("server_kind") != ("vulkan" if vulkan else "cpu"):
                ai.install_server(vulkan, prog, stop)
            if not ai.model_path():
                ai.install_model(ai.DEFAULT_MODEL, prog, stop)
            job.progress.emit(0, 0, "Ligando a IA (carregando o modelo na memória)")
            t0 = time.monotonic()
            ai.start()
            return time.monotonic() - t0

        def done(secs: float) -> None:
            self.main.config.set("ia_local_gerenciada", True)
            self.refresh(f"Pronta! O modelo carregou em {secs:.0f} s. A comunidade e o conselho editorial já podem "
                         "usá-la.")

        self._run(work, done)

    def test(self) -> None:
        def work(_job: _Job):
            from ...community.provider import LocalProvider, ProviderConfig
            t0 = time.monotonic()
            u = ai.start()
            t1 = time.monotonic()
            out = LocalProvider(ProviderConfig(url=u, max_tokens=60, temperature=0.2)).chat(
                [{"role": "system", "content": "Responda só com JSON."},
                 {"role": "user", "content": 'Diga em português uma frase curta sobre livros. Formato: {"frase": "..."}'}])
            return t1 - t0, time.monotonic() - t1, out

        def done(res) -> None:
            load, gen_s, out = res
            self.refresh(f"Carregou em {load:.0f} s e respondeu em {gen_s:.0f} s: {out[:200]}")

        self._run(work, done)

    def evaluate(self) -> None:
        from ...services import ai_eval, community_link
        path = community_link.community_path(self.main.config)
        if not path.is_file():
            info(self, "Testar com meus capítulos", "Ainda não há comunidade. Publique um capítulo, cadastre leitores e "
                                                   "avance o tempo; depois volte aqui.")
            return
        if not confirm(self, "Testar com meus capítulos",
                       "A IA vai escrever ~11 textos como se fossem leitores, usando os capítulos que eles já leram. "
                       "Num notebook sem placa de vídeo isso costuma levar de 5 a 20 minutos.\n\nTudo acontece numa "
                       "cópia descartável: nada aparece na comunidade. No fim, um relatório é salvo em Documentos › "
                       "NÓRIA › Relatórios.", "Começar"):
            return

        def work(job: _Job):
            from ...community.provider import LocalProvider, ProviderConfig
            from ...community.store import CommunityStore
            st = CommunityStore(path)
            cfg = ProviderConfig.from_meta(st.meta)
            st.close()
            job.progress.emit(0, 0, "Ligando a IA (carregando o modelo na memória)")
            cfg.url = ai.start()
            cfg.timeout_s = max(cfg.timeout_s, 300.0)

            def prog(i: int, n: int, msg: str) -> None:
                ai.touch()
                job.progress.emit(-i - 1, n, msg)

            return ai_eval.evaluate(path, LocalProvider(cfg), prog, lambda: job.cancelled)

        def done(rep) -> None:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            self.refresh(f"{'Interrompido. ' if rep.cancelled else ''}{rep.accepted} de {len(rep.items)} textos "
                         f"aceitos pela verificação, {rep.mean_seconds:.0f} s em média por texto. Relatório: "
                         f"{rep.path}")
            if rep.path:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(rep.path)))

        self._run(work, done)

    def cancel(self) -> None:
        if self.job is not None:
            self.job.cancelled = True
            self.status.setText("Cancelando… (o que já foi baixado fica guardado para continuar depois)")

    def stop(self) -> None:
        ai.stop()
        self.refresh("Desligada. A memória foi liberada.")

    def own_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Escolha o modelo (.gguf)", str(Path.home()), "Modelo GGUF (*.gguf)")
        if not path:
            return
        try:
            ai.use_existing_model(Path(path))
        except ai.AIError as exc:
            error(self, "Modelo", str(exc))
            return
        self.refresh(f"Modelo escolhido: {Path(path).name}. Se o programa ainda não estiver instalado, use "
                     "“Baixar e ligar” (o modelo não será baixado de novo).")

    def remove(self) -> None:
        size = sum(f.stat().st_size for f in ai.base_dir().rglob("*") if f.is_file())
        if confirm(self, "Apagar a IA local", f"Apagar {gb(size)} de arquivos da IA (programa e modelos baixados pelo "
                                              "NÓRIA)? Seus textos e a comunidade não são tocados.", "Apagar",
                   danger=True):
            ai.remove_all()
            self.main.config.set("ia_local_gerenciada", False)
            self.refresh("Arquivos apagados.")

    def reject(self) -> None:
        self.accept()

    def accept(self) -> None:
        if self.job is not None:
            info(self, "Aguarde", "Um download está em andamento. Cancele antes de fechar (dá para continuar depois).")
            return
        super().accept()

