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
    ap.add_argument("--qa-texts", action="store_true", help="preencher a comunidade com textos de QA (capturas)")
    ap.add_argument("--dic", default="", help="pasta com pt_BR.aff/.dic para mostrar o corretor ortográfico")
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
    pub.publish_new(p, wid, pub.compose(p, ch), note="Primeiro capítulo!")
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
        pump(900)  # espera a transição suave e o primeiro desenho dos cartões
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
    from PySide6.QtWidgets import QApplication
    from noria.ui.dialogs.prepare_publication import PrepareDialog
    win.ws.open(("node", ch2))
    dlg = PrepareDialog(win, win.ws, ch2, None, None)
    dlg.show()
    pump(300)
    dlg.grab().save(str(out / "05-publicar.png"))
    shots.append(out / "05-publicar.png")
    dlg.reject()
    win.ws.open(("publications",))
    grab("06-publicacoes")
    from noria.community import culture, forum, generation as gen, petitions as pet, population as popm
    from noria.community import simulation as simm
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
    th = forum.create_thread(view.store, pu["work_uid"], "De onde veio o livro?", "Quero ouvir as teorias de vocês.",
                             category="misterios", publication_uid=pu["uid"])
    puid = pet.create(view.store, pu["work_uid"], "Mapa da ala norte", "Um mapa público da biblioteca.",
                      category="mapa", publication_uid=pu["uid"], origin_kind="autor")
    did = culture.create_debate(view.store, pu["work_uid"], "Tomé venceria o conselho?", "Tomé", "O conselho",
                                publication_uid=pu["uid"], conditions="Só o que foi mostrado no capítulo 1.")
    if a.qa_texts:
        # textos de QA (determinísticos), só para mostrar a interface com conteúdo; não é a IA real
        sys.path.insert(0, str(ROOT / "tests"))
        from test_vivo_culture import CultureProvider
        simm.set_setting(view.store, "ia_ativa", "1")
        simm.set_setting(view.store, "orcamento_por_avanco", "40")
        culture.request_page(view.store, pu["work_uid"], "Tomé")
        from noria.community import events as evm
        ev = evm.create_event(view.store, pu["work_uid"], "concurso", "Concurso de fanarts de dezembro",
                              "Mostre a biblioteca como você imagina.", days=3, creation_kind="fanart")
        evm.create_event(view.store, pu["work_uid"], "maratona", "Maratona do fim de semana", days=2,
                         starts_in_days=1)
        ev_re = evm.create_event(view.store, pu["work_uid"], "releitura", "Semana de releitura", days=6)
        ev_retro = evm.create_event(view.store, pu["work_uid"], "retrospectiva", "Retrospectiva", days=6,
                                    starts_in_days=3)
        prov = CultureProvider()
        aw = None
        for i in range(6):
            view.advance(24)
            gen.run_pending(view.store, prov, 80)
            if i == 1:
                aw = evm.create_award(view.store, "Prêmio dos leitores", pu["work_uid"], 3)
    view.advance(24)
    view.toast_w.hide()
    pages = [("07-comunidade-inicio", ("community", "inicio")), ("08-biblioteca", ("community", "obras")),
             ("09-obra", ("community", "obra", pu["work_uid"])), ("10-leitura-social", ("community", "leitura",
                                                                                         pu["uid"])),
             ("12-forum", ("community", "forum")), ("13-topico", ("community", "topico", th)),
             ("14-peticao", ("community", "peticao", puid)), ("15-debate", ("community", "debate", did)),
             ("16-leitores", ("community", "leitores")), ("18-autor", ("community", "autor")),
             ("19-notificacoes", ("community", "notificacoes")), ("20-simulacao", ("community", "simulacao")),
             ("21-config", ("community", "config"))]
    for name, ref in pages:
        win.ws.open(ref)
        view.toast_w.hide()
        grab(name)
        if name == "10-leitura-social":
            view.open_block(blk["uid"])
            grab("11-trecho")
            view.close_drawer()
    if a.qa_texts:
        more = [("23-eventos", ("community", "eventos")), ("24-evento", ("community", "evento", ev)),
                ("25-premiacao", ("community", "premiacao", aw)), ("26-rankings", ("community", "rankings")),
                ("27-fanarts", ("community", "fanarts")), ("30-evento-releitura", ("community", "evento", ev_re))]
        th_retro = evm.event(view.store, ev_retro)["thread_uid"]
        if th_retro:
            more.append(("31-retrospectiva", ("community", "topico", th_retro)))
        g = view.store.val("SELECT uid FROM groups LIMIT 1")
        if g:
            more.append(("32-fa-clube", ("community", "grupo", g)))
        for name, ref in more:
            win.ws.open(ref)
            view.toast_w.hide()
            grab(name)
        from noria.community.reputation import scores
        rs = scores(view.store, pu["work_uid"])
        if rs:
            view.filters["perfil"] = "reputacao"
            win.ws.open(("community", "leitor", max(rs, key=rs.get)))
            view.toast_w.hide()
            grab("33-reputacao")
            view.filters["perfil"] = "atividade"
    r = view.store.val("SELECT reader_uid FROM reader_progress WHERE status = 'concluido' ORDER BY reader_uid LIMIT 1")
    win.ws.open(("community", "leitor", r))
    grab("17-perfil-leitor")
    from noria.ui.dialogs.appearance import AppearanceDialog
    dlg = AppearanceDialog(win, cfg)
    dlg.show()
    pump(300)
    dlg.grab().save(str(out / "22-aparencia.png"))
    shots.append(out / "22-aparencia.png")
    dlg.reject()
    if a.dic:
        import shutil
        from noria.services import spell as sp
        sp.dict_dir().mkdir(parents=True, exist_ok=True)
        for f in ("pt_BR.aff", "pt_BR.dic"):
            shutil.copy(Path(a.dic) / f, sp.dict_dir() / f)
        sp.reset()
        cfg.set("ortografia", True)
        win.ws.open(("desk",))
        mm = win.ws.project.manuscript
        ch4 = mm.create("chapter", book, "A porta das três luas")
        mm.save_content(
            ch4, "<p>As letras se moviam quando ninguem olhava. Lia sabia que o conselho mentia, mas a excessão era o "
                 "previlégio do Tomé.</p><p>— Abra a porta — disse a voz.</p>", "x")
        win.start_spell()
        sp.wait(15)
        pump(600)
        win.ws.open(("node", ch4))
        grab("28-ortografia")
    from noria.ui.dialogs.local_ai_dialog import LocalAIDialog
    dlg = LocalAIDialog(win)
    dlg.show()
    pump(300)
    dlg.grab().save(str(out / "29-ia-local.png"))
    shots.append(out / "29-ia-local.png")
    dlg.accept()
    QApplication.processEvents()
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
