"""Ponto de entrada do NÓRIA."""
from __future__ import annotations

import os
import signal
import sys
import traceback
from datetime import datetime


def _log_path():
    from .core.paths import data_dir
    return data_dir() / "noria.log"


def _excepthook(exc_type, exc, tb) -> None:
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(_log_path(), "a", encoding="utf-8") as fh:
            fh.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n{text}")
    except OSError:
        pass
    sys.__stderr__.write(text)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    sys.excepthook = _excepthook
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName("NÓRIA")
    app.setApplicationDisplayName("NÓRIA")
    app.setOrganizationName("noria")
    app.setDesktopFileName("noria")

    from . import __version__
    from .core.config import Config
    from .ui import fonts
    from .ui.icons import app_icon
    from .ui.theme import appearance_from, theme

    app.setApplicationVersion(__version__)
    fonts.load()
    app.setFont(fonts.ui_font(10))
    app.setWindowIcon(app_icon())
    config = Config()
    theme.configure(appearance_from(config))

    from .ui.main_window import MainWindow
    win = MainWindow(config)
    win.show()

    # abrir projeto passado na linha de comando (ex.: duplo clique no arquivo)
    args = [a for a in argv[1:] if not a.startswith("-")]
    if args:
        QTimer.singleShot(0, lambda: win.open_project(args[0]))
    elif config.get("abrir_na_escrivaninha", True):
        # a Escrivaninha é a porta de entrada: reabre o último projeto direto nela
        from pathlib import Path as _P
        recent = [r for r in config.get("recent", []) if r.get("path") and _P(r["path"]).exists()]

        def _reopen() -> None:
            if win.project is None and recent:
                win.open_project(recent[0]["path"])
                if win.ws is not None:
                    win.ws.open(("desk",))
        if recent:
            QTimer.singleShot(0, _reopen)

    # encerramento pelo sistema (desligar, logout): fecha salvando
    def _graceful(*_a) -> None:
        QTimer.singleShot(0, win.close)

    for sig in (signal.SIGTERM, signal.SIGINT) + ((signal.SIGHUP,) if hasattr(signal, "SIGHUP") else ()):
        try:
            signal.signal(sig, _graceful)
        except (ValueError, OSError):
            pass
    # permite que o Python processe sinais enquanto o Qt roda
    tick = QTimer()
    tick.start(400)
    tick.timeout.connect(lambda: None)
    app.commitDataRequest.connect(lambda _m: win.ws.commit() if win.ws else None)
    code = app.exec()
    return _shutdown(app, win, config, tick, code)


def _shutdown(app, win, config, tick, code: int) -> int:
    """Encerramento limpo.

    Quando o laço termina, a janela já fechou o projeto (texto salvo, backup feito, trava removida).
    A janela é destruída com o aplicativo ainda vivo e o processo sai direto, sem a limpeza automática
    do PySide no fim do interpretador, que pode destruir objetos fora de ordem e travar na saída."""
    from PySide6.QtCore import QCoreApplication, QEvent
    tick.stop()
    try:
        if win.project is not None:  # saída sem passar pelo fechamento da janela
            win.ws.commit() if win.ws else None
            win.close_project()
        config.save()
    except Exception:  # noqa: BLE001 — registrar e sair mesmo assim
        _excepthook(*sys.exc_info())
    win.deleteLater()
    QCoreApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:  # noqa: BLE001
            pass
    os._exit(code)


if __name__ == "__main__":
    raise SystemExit(main())
