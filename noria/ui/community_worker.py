"""Trabalho de geração fora da thread da interface (a escrita nunca espera pela IA)."""
from __future__ import annotations

import traceback
from pathlib import Path

from PySide6.QtCore import QThread, Signal


class GenerationWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal(dict)

    def __init__(self, path: Path, max_jobs: int, parent=None) -> None:
        super().__init__(parent)
        self.path = Path(path)
        self.max_jobs = max_jobs
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:  # noqa: D401 — roda em outra thread, com conexão própria ao banco
        from ..community import generation as gen
        from ..community.provider import LocalProvider, ProviderConfig, ProviderError
        from ..community.store import CommunityStore
        result = {"done": 0, "rejected": 0, "failed": 0, "error": ""}
        store = None
        try:
            store = CommunityStore(self.path)
            gen.recover_jobs(store)
            cfg = ProviderConfig.from_meta(store.meta)
            provider = LocalProvider(cfg)
            rep = gen.run_pending(store, provider, self.max_jobs, lambda: self._stop,
                                  lambda i, n, msg: self.progress.emit(i, n, msg))
            result.update(done=rep.done, rejected=rep.rejected, failed=rep.failed,
                          error="; ".join(rep.errors[:2]), cancelled=rep.cancelled)
        except ProviderError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 — nunca derruba o aplicativo
            traceback.print_exc()
            result["error"] = str(exc)
        finally:
            if store is not None:
                store.close()
        self.done.emit(result)


class AdvanceWorker(QThread):
    """Avança o relógio da comunidade fora da thread da interface (populações grandes levam alguns segundos)."""
    done = Signal(object)

    def __init__(self, path: Path, hours: float, parent=None) -> None:
        super().__init__(parent)
        self.path = Path(path)
        self.hours = hours

    def run(self) -> None:
        from ..community import simulation as sim
        from ..community.store import CommunityStore
        store = None
        try:
            store = CommunityStore(self.path)
            rep = sim.advance(store, self.hours)
            self.done.emit(rep)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.done.emit(exc)
        finally:
            if store is not None:
                store.close()
