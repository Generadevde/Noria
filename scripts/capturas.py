"""Capturas de tela reais da interface (para documentação e conferência em resoluções pequenas).

Usa um diretório temporário descartável; nunca toca nos seus projetos.
    QT_QPA_PLATFORM=offscreen python scripts/capturas.py --out /tmp/capturas --size 1366x768
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEXT = ("<p>O vento uivava sobre as colinas de Valdor quando Tomé encontrou o livro. "
        "Ninguém sabia de onde ele viera, nem quem o deixara ali, entre as prateleiras esquecidas da ala norte.</p>"
        "<p>— Quem está aí? — perguntou, com a voz trêmula.</p><p align=\"center\">* * *</p>"
        "<p>Do outro lado do império, o conselho se reunia em silêncio. Ninguém ousava dizer o nome da "
        "[[Corrupção]] em voz alta.</p>")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/capturas")
    ap.add_argument("--size", default="1366x768")
    ap.add_argument("--theme", default="dark")
    a = ap.parse_args()
    w_, h_ = (int(x) for x in a.size.split("x"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="noria-cap-"))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["XDG_CONFIG_HOME"] = str(tmp / "config")
    os.environ["XDG_DATA_HOME"] = str(tmp / "data")
    os.environ["HOME"] = str(tmp / "home")
    (tmp / "home").mkdir()
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(["noria-capturas"])
    from noria.core.config import Config
    from noria.core.project import Project
    from noria.ui import fonts
    from noria.ui.main_window import MainWindow
    from noria.ui.theme import theme
    fonts.load()
    app.setFont(fonts.ui_font(10))

    def pump(ms: int = 120) -> None:
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    cfg = Config()
    cfg.set("offer_tour", False)
    cfg.set("projects_dir", str(tmp / "home" / "NÓRIA"))
    theme.apply(a.theme)
    p = Project.create(tmp / "home" / "NÓRIA", "As Sete Esferas", genre="Fantasia", template="book")
    m = p.manuscript
    book = m.books()[0]["id"]
    m.update(book, title="A Biblioteca Esquecida")
    ch = m.children(book)[0]["id"]
    m.update(ch, title="O livro amaldiçoado")
    from noria.services import desk, richtext
    m.save_content(ch, TEXT, richtext.html_plain(TEXT))
    ch2 = m.create("chapter", book, "A voz nas páginas")
    m.save_content(ch2, "<p>As letras se moviam quando ninguém olhava.</p>", "As letras se moviam quando ninguém olhava.")
    from noria.services import publication as pub
    wid = pub.create_work(p, "A Biblioteca Esquecida", book)
    vid = pub.publish_new(p, wid, pub.compose(p, ch), note="Primeiro capítulo!")
    pub.prepare(p, wid, pub.compose(p, ch2))
    from noria.services import community_link as cl
    cl.set_project_enabled(p, True)
    free = desk.create_free_text(p)
    m.save_content(free, "<p>Ideia: e se a biblioteca fosse viva?</p>", "Ideia: e se a biblioteca fosse viva?")
    folder = p.folder
    p.close()

    from PySide6.QtCore import Qt
    win = MainWindow(cfg)
    win.setWindowState(Qt.WindowState.WindowNoState)
    win.resize(w_, h_)
    win.show()
    pump(200)
    shots = []

    def grab(name: str) -> None:
        pump(250)
        path = out / f"{name}.png"
        win.grab().save(str(path))
        shots.append(path)

    grab("01-inicio")
    win.open_project(folder)
    win.ws.open(("desk",))
    grab("02-escrivaninha")
    win.ws.open(("node", ch))
    grab("03-editor")
    win.ws.open(("reader", book))
    grab("04-leitura")
    win.ws.open(("publications",))
    grab("05-publicacoes")
    win.ws.open(("edition", vid))
    grab("06-edicao")
    from noria.community import forum, generation as gen, petitions as pet, population as popm
    win.ws.open_environment("community")
    view = win.ws.current_view()
    popm.create_population(view.store, 300, seed=11)
    view.store.set_paused(False)
    for _ in range(4):
        view.advance(24)
    pu = view.store.publications()[0]
    blk = view.store.blocks(pu["current_version"])[0]
    gen.author_comment(view.store, pu["uid"], pu["current_version"], "Obrigado por lerem! Quem desconfia do livro?",
                       blk["uid"])
    forum.create_thread(view.store, pu["work_uid"], "De onde veio o livro?", "Quero ouvir as teorias de vocês.",
                        category="misterios", publication_uid=pu["uid"])
    puid = pet.create(view.store, pu["work_uid"], "Mapa da ala norte", "Um mapa público da biblioteca.",
                      category="mapa", publication_uid=pu["uid"], origin_kind="autor")
    view.advance(24)
    win.ws.open(("community", "inicio"))
    grab("07-comunidade-inicio")
    win.ws.open(("community", "obras"))
    grab("08-comunidade-obras")
    win.ws.open(("community", "leitura", pu["uid"]))
    view.link(f"blk:{blk['uid']}")
    grab("09-leitura-social")
    win.ws.open(("community", "peticao", puid))
    grab("10-peticao")
    win.ws.open(("community", "leitores"))
    grab("11-leitores")
    win.ws.open(("community", "config"))
    grab("12-config")
    for extra in getattr(win.ws, "capture_targets", lambda: [])():
        win.ws.open(extra[1])
        grab(extra[0])
    win.close_project()
    win.close()
    for s in shots:
        print(s)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    raise SystemExit(main())
