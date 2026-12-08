"""NÓRIA VIVO · Etapa 2 (Publicações): T01 (compatibilidade), T04–T09, T36 e T38."""
import sqlite3

import pytest

from noria.services import community_link as cl
from noria.services import publication as pub
from noria.services import richtext

SECRET = "SEGREDO-ZAFIRA-9931"


@pytest.fixture
def book(project):
    m = project.manuscript
    b = m.books()[0]["id"]
    ch1 = m.children(b)[0]["id"]
    m.update(ch1, title="O achado")
    html = "<p>Tomé encontrou o livro na ala norte.</p><p>A capa era fria como pedra.</p>"
    m.save_content(ch1, html, richtext.html_plain(html))
    ch2 = m.create("chapter", b, "A travessia")
    m.save_content(ch2, "<p>Texto próprio do capítulo.</p>", "Texto próprio do capítulo.")
    s1 = m.create("scene", ch2, "Porto")
    m.save_content(s1, "<p>Cena do porto com [[Ária]].</p>", "Cena do porto com [[Ária]].")
    s2 = m.create("scene", ch2, "Tempestade")
    m.save_content(s2, "<p>Cena da tempestade.</p>", "Cena da tempestade.")
    return {"book": b, "ch1": ch1, "ch2": ch2, "s1": s1, "s2": s2}


def _texts(p, vid):
    return [b["text"] for b in pub.version_blocks(p, vid)]


def test_compose_chapter_with_scenes_order_and_separators(project, book):  # T04
    prep = pub.compose(project, book["ch2"])
    texts = [b.text for b in prep.blocks]
    assert texts == ["Texto próprio do capítulo.", "* * *", "Cena do porto com Ária.", "* * *",
                     "Cena da tempestade."]
    assert "[[" not in " ".join(texts)
    prep2 = pub.compose(project, book["ch2"], include=[book["ch2"], book["s2"]])
    assert [b.text for b in prep2.blocks] == ["Texto próprio do capítulo.", "* * *", "Cena da tempestade."]
    only_scene = pub.compose(project, book["s1"])
    assert [b.text for b in only_scene.blocks] == ["Cena do porto com Ária."]


def test_publish_selection_only(project, book):  # T05
    node = project.manuscript.get(book["ch1"])
    full = richtext.html_plain(node["content"])
    start = full.index("livro")
    prep = pub.compose(project, book["ch1"], sel=(start, start + len("livro na ala norte")))
    wid = pub.create_work(project, "A Biblioteca", book["book"])
    vid = pub.publish_new(project, wid, prep)
    words = " ".join(_texts(project, vid)).split()
    assert words == ["livro", "na", "ala", "norte"]


def test_edition_is_frozen_and_errata_keeps_anchors(project, book):  # T06, T07
    wid = pub.create_work(project, "A Biblioteca", book["book"])
    v1 = pub.publish_new(project, wid, pub.compose(project, book["ch1"]))
    h1 = pub.version(project, v1)["content_hash"]
    b1 = pub.version_blocks(project, v1)
    m = project.manuscript
    m.save_content(book["ch1"], "<p>Tomé encontrou o livro na ala norte.</p><p>A capa era fria como gelo.</p>",
                   "x")
    assert pub.version(project, v1)["content_hash"] == h1
    assert _texts(project, v1)[1] == "A capa era fria como pedra."
    with pytest.raises(sqlite3.DatabaseError):
        project.db.execute("UPDATE pub_blocks SET text = 'hack' WHERE version_id = ?", (v1,))
    with pytest.raises(sqlite3.DatabaseError):
        project.db.execute("DELETE FROM pub_blocks WHERE version_id = ?", (v1,))
    item_id = pub.version(project, v1)["item_id"]
    v2 = pub.publish(project, item_id, pub.compose(project, book["ch1"]), "errata", "pedra → gelo")
    b2 = pub.version_blocks(project, v2)
    assert pub.version(project, v2)["number"] == 2 and pub.version(project, v2)["change"] == "errata"
    assert b2[0]["uid"] == b1[0]["uid"]       # parágrafo igual mantém a identidade (âncoras seguem válidas)
    assert b2[1]["uid"] != b1[1]["uid"]       # parágrafo mudado ganha identidade nova
    with pytest.raises(ValueError):
        pub.publish(project, item_id, pub.compose(project, book["ch1"]), "errata")  # nada mudou


def test_queue_reorder_cancel_and_status(project, book):  # T38 (parcial)
    wid = pub.create_work(project, "A Biblioteca", book["book"])
    a = pub.prepare(project, wid, pub.compose(project, book["ch1"]))
    b = pub.prepare(project, wid, pub.compose(project, book["ch2"]))
    pub.reorder_queue(project, wid, [b, a])
    assert [i["id"] for i in pub.items(project, wid)] == [b, a]
    pub.set_status(project, a, "cancelada")
    vb = pub.publish(project, b, pub.compose(project, book["ch2"]))
    pub.set_status(project, b, "retirada")
    assert pub.item(project, b)["status"] == "retirada"
    assert project.manuscript.get(book["ch2"])["plain"] == "Texto próprio do capítulo."  # manuscrito intacto
    assert pub.version_blocks(project, vb)  # edição intacta
    with pytest.raises(ValueError):
        pub.set_status(project, b, "cancelada")


def test_outbox_crash_recovery_is_idempotent(project, book, tmp_path):  # T08
    from noria.community.store import CommunityStore
    cl.set_project_enabled(project, True)
    wid = pub.create_work(project, "A Biblioteca", book["book"])
    pub.publish_new(project, wid, pub.compose(project, book["ch1"]))
    assert len(pub.pending_outbox(project)) == 1  # "queda" antes da projeção
    store = CommunityStore(tmp_path / "c" / "comunidade.noria")
    assert pub.reconcile(project, store) == (1, 0)
    # a mesma mensagem reaplicada (ex.: outbox não marcada antes da queda) não duplica nada
    project.db.execute("UPDATE pub_outbox SET status = 'pendente'")
    assert pub.reconcile(project, store) == (1, 0)
    assert store.val("SELECT COUNT(*) FROM publication_versions") == 1
    assert store.val("SELECT COUNT(*) FROM public_blocks") == 2
    store.close()


def test_private_material_never_reaches_community(project, book, tmp_path):  # T09
    from noria.community.store import CommunityStore
    m = project.manuscript
    enc = project.encyclopedia
    eid = enc.create(enc.category_by_key("characters")["id"], "Ária")
    enc.update(eid, summary=f"Na verdade é a rainha. {SECRET}")
    project.notes.create("note", None, title=f"Plano secreto {SECRET}")
    m.update(book["ch1"], synopsis=f"sinopse privada {SECRET}", notes=f"anotação {SECRET}")
    future = m.create("chapter", book["book"], f"Capítulo futuro {SECRET}")
    m.save_content(future, f"<p>Revelação {SECRET}</p>", f"Revelação {SECRET}")
    cl.set_project_enabled(project, True)
    wid = pub.create_work(project, "A Biblioteca", book["book"])
    pub.prepare(project, wid, pub.compose(project, future))           # na fila: não vai para a comunidade
    pub.publish_new(project, wid, pub.compose(project, book["ch2"]))  # tem [[Ária]] no texto
    path = tmp_path / "c" / "comunidade.noria"
    store = CommunityStore(path)
    pub.reconcile(project, store)
    store.close()
    raw = path.read_bytes() + (path.with_name(path.name + "-wal").read_bytes()
                               if path.with_name(path.name + "-wal").exists() else b"")
    assert SECRET.encode() not in raw
    assert b"rainha" not in raw
    assert "Cena do porto com Ária.".encode() in raw


def test_old_version_still_opens_project(project, book):  # T01
    from noria.core import integrity
    from noria.core.db import SCHEMA_VERSION
    wid = pub.create_work(project, "A Biblioteca", book["book"])
    pub.publish_new(project, wid, pub.compose(project, book["ch1"]))
    assert project.db.user_version() == SCHEMA_VERSION == 1  # o NÓRIA 1.0.0 continua abrindo
    rep = integrity.check(project)
    assert rep.ok, rep
    from noria.core.project import Project
    folder = project.folder
    project.close()
    p2 = Project.open(folder)
    assert pub.items(p2)
    p2.close()


def test_export_has_no_community_content(project, book, tmp_path):  # T36
    from noria.export import ExportOptions, write
    from noria.export.builders import build
    wid = pub.create_work(project, "A Biblioteca", book["book"])
    pub.publish_new(project, wid, pub.compose(project, book["ch1"]), note="Nota do autor para leitores")
    opts = ExportOptions()
    opts.fmt = "txt"
    out = tmp_path / "livro.txt"
    write(build(project, ("node", book["book"]), opts), out, opts)
    txt = out.read_text(encoding="utf-8")
    assert "Tomé encontrou o livro" in txt and "Nota do autor" not in txt


def test_publish_through_dialog(tmp_path, qapp, tmp_home):
    """Fluxo da interface: abrir capítulo → Publicar… → edição aberta no modo leitura."""
    from PySide6.QtCore import Qt
    from noria.core.config import Config
    from noria.core.project import Project
    from noria.ui.dialogs import prepare_publication as pp
    from noria.ui.main_window import MainWindow
    cfg = Config()
    cfg.set("offer_tour", False)
    cfg.set("publish_explained", True)
    cfg.set("projects_dir", str(tmp_path / "docs"))
    p = Project.create(tmp_path / "docs", "Ensaio", template="book")
    ch = p.manuscript.children(p.manuscript.books()[0]["id"])[0]["id"]
    p.manuscript.save_content(ch, "<p>Primeiro capítulo publicado.</p>", "Primeiro capítulo publicado.")
    folder = p.folder
    p.close()
    w = MainWindow(cfg)
    w.setWindowState(Qt.WindowState.WindowNoState)
    w.resize(1366, 740)
    w.show()
    try:
        w.open_project(folder)
        w.ws.open(("node", ch))
        pp.PrepareDialog.exec = lambda self: (self._publish(), self.result())[-1]
        w.prepare_publication()
        view = w.ws.current_view()
        assert view.__class__.__name__ == "EditionView"
        assert "Primeiro capítulo publicado." in view.reader.browser.toPlainText()
        w.ws.open(("publications",))
        assert w.ws.current_view().tree.topLevelItemCount() == 1
    finally:
        w.close_project()
        w.close()
        w.deleteLater()
