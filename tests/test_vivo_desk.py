"""NÓRIA VIVO · Etapa 1 (Escrivaninha): escrita livre, continuar, destino do texto e leitura.

Cobre os testes de aceitação T02 (escrita livre sem projeto) e T03 (converter rascunho sem perder nada)."""
import pytest
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest

from noria.services import desk, richtext

HTML_TITLES = ("<h1>Primeiro</h1><p>Texto <b>um</b> com [[Ária]].</p><h1>Segundo</h1><p>Texto dois.</p>"
               "<h1>Terceiro</h1><p>Texto três.</p>")
HTML_SEPS = "<p>Antes do corte.</p><p align=\"center\">* * *</p><p>Depois do corte.</p>"


def pump(ms=30):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


# ---- núcleo / serviços --------------------------------------------------------------
def test_split_and_merge_preserve_words(qapp):
    parts = richtext.split_html(HTML_TITLES, "headings", "Texto")
    assert [t for t, _ in parts] == ["Primeiro", "Segundo", "Terceiro"]
    assert "[[Ária]]" in richtext.html_plain(parts[0][1])
    assert "<b>" in parts[0][1] or "font-weight" in parts[0][1]
    seps = richtext.split_html(HTML_SEPS, "separator", "Cena")
    assert [richtext.html_plain(h).strip() for _, h in seps] == ["Antes do corte.", "Depois do corte."]
    merged = richtext.merge_html("<p>A.</p>", "<p>B.</p>", "* * *")
    assert richtext.html_plain(merged).split() == ["A.", "*", "*", "*", "B."]


def test_free_text_and_place(project):
    nid = desk.create_free_text(project)
    node = project.manuscript.get(nid)
    assert node["kind"] == "draft" and node["section"] == "drafts" and node["props"]["livre"]
    project.manuscript.save_content(nid, "<p>Era uma noite fria em Valdor.</p>", "Era uma noite fria em Valdor.")
    project.relations.add("node", nid, "relacionado a", "node", project.manuscript.books()[0]["id"])
    rev_before = len(project.revisions.list("node", nid))
    book = project.manuscript.books()[0]["id"]
    first_ch = project.manuscript.children(book)[0]["id"]
    desk.place(project, nid, "chapter", book, after_id=first_ch)  # T03: transforma mantendo identidade
    node = project.manuscript.get(nid)
    assert node["kind"] == "chapter" and node["parent_id"] == book and node["section"] == "manuscript"
    assert node["plain"] == "Era uma noite fria em Valdor."
    assert [c["id"] for c in project.manuscript.children(book)] == [first_ch, nid]
    assert len(project.revisions.list("node", nid)) == rev_before
    assert project.relations.raw_for("node", nid)
    desk.place(project, nid, "scene", first_ch)
    assert project.manuscript.get(nid)["parent_id"] == first_ch
    with pytest.raises(ValueError):
        desk.place(project, first_ch, "scene", first_ch)


def test_naming_by_start_is_opt_in(project):
    a = desk.create_free_text(project)
    assert project.manuscript.get(a)["title"].startswith("Texto livre")
    b = desk.create_free_text(project, "inicio")
    project.manuscript.save_content(b, "<p>O vento uivava sobre as colinas de Valdor naquela noite</p>",
                                    "O vento uivava sobre as colinas de Valdor naquela noite")
    assert desk.maybe_name_from_start(project, b)
    assert project.manuscript.get(b)["title"] == "O vento uivava sobre as colinas…"
    assert not desk.maybe_name_from_start(project, a)


def test_split_merge_nodes(project):
    nid = desk.create_free_text(project)
    project.manuscript.save_content(nid, HTML_TITLES, richtext.html_plain(HTML_TITLES))
    book = project.manuscript.books()[0]["id"]
    ids = desk.split(project, nid, "headings", "chapter", book)
    assert len(ids) == 3 and ids[0] == nid
    titles = [project.manuscript.get(i)["title"] for i in ids]
    assert titles == ["Primeiro", "Segundo", "Terceiro"]
    assert all(project.manuscript.get(i)["kind"] == "chapter" for i in ids)
    total = " ".join(project.manuscript.get(i)["plain"] for i in ids)
    for w in ("um", "dois", "três"):
        assert w in total
    # a versão completa anterior à divisão continua no histórico
    assert any("Terceiro" in (project.revisions.get(r["id"]) or {}).get("content", "")
               for r in project.revisions.list("node", nid))
    desk.merge(project, ids[2], ids[1])
    assert "três" in project.manuscript.get(ids[1])["plain"]
    assert not project.manuscript.is_active(ids[2])


def test_move_between_projects(project, tmp_path):
    from noria.core.project import Project
    other = Project.create(tmp_path / "outros", "Outro", template="book")
    try:
        nid = desk.create_free_text(project)
        project.manuscript.save_content(nid, "<p>Viajante.</p>", "Viajante.")
        project.revisions.snapshot_current("node", nid, "manual")
        book = other.manuscript.books()[0]["id"]
        rep = desk.move_to_project(project, nid, other, "chapter", book)
        new = other.manuscript.get(rep.new_id)
        assert new["kind"] == "chapter" and new["plain"] == "Viajante." and new["parent_id"] == book
        assert len(other.revisions.list("node", rep.new_id)) >= 1
        assert not project.manuscript.is_active(nid)  # original na lixeira, restaurável
        project.manuscript.restore(nid)
        assert project.manuscript.is_active(nid)
    finally:
        other.close()


def test_positions_and_next_chapter(project):
    book = project.manuscript.books()[0]["id"]
    ch1 = project.manuscript.children(book)[0]["id"]
    ch2 = project.manuscript.create("chapter", book)
    assert desk.next_chapter_target(project, ch1) == (book, ch1)
    scene = project.manuscript.create("scene", ch2)
    assert desk.next_chapter_target(project, scene) == (book, ch2)
    desk.remember_position(project, ch1, 12, 5, 300)
    assert desk.saved_position(project, ch1)["anchor"] == 5


# ---- interface ------------------------------------------------------------------------
@pytest.fixture
def main(tmp_home, tmp_path, qapp):
    from noria.core.config import Config
    from noria.ui.main_window import MainWindow
    from noria.ui.theme import theme
    cfg = Config()
    cfg.set("offer_tour", False)
    cfg.set("projects_dir", str(tmp_path / "Documentos" / "NÓRIA"))
    theme.apply("dark")
    w = MainWindow(cfg)
    w.show()
    w.setWindowState(Qt.WindowState.WindowNoState)
    w.resize(1366, 740)
    yield w
    if w.project:
        w.close_project()
    w.close()
    from PySide6.QtCore import QCoreApplication, QEvent
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))


def test_free_writing_without_project_and_continue(main):
    """T02: começar a digitar sem hierarquia, autosave, fechar/reabrir e recuperar texto e cursor."""
    assert main.project is None
    main.free_write()
    pump(60)
    assert main.project is not None and desk.is_inbox(main.project)
    view = main.ws.current_view()
    ed = view.editor
    ed.setFocus()
    QTest.keyClicks(ed, "Primeira linha escrita sem escolher nada. Segunda frase.")
    pump(1300)  # autosave
    nid = view.node_id
    assert "Segunda frase" in main.project.manuscript.get(nid)["plain"]
    c = ed.textCursor()
    c.setPosition(8)
    ed.setTextCursor(c)
    main.close_project()
    assert main.project is None
    assert main.config.recent() == [] or all("Caixa" not in r.get("name", "") for r in main.config.recent())
    main.continue_writing()
    pump(80)
    view = main.ws.current_view()
    assert view.node_id == nid
    assert view.editor.textCursor().position() == 8
    assert "Primeira linha" in view.editor.toPlainText()


def test_new_story_and_reader(main):
    from noria.ui.dialogs.new_story import NewStoryDialog
    NewStoryDialog.exec = lambda self: (self.title.setText("A Roda d'Água"), self.r_alone.setChecked(True),
                                        self.done(1), 1)[-1]
    main.new_story()
    pump(60)
    assert main.project is not None and main.project.name == "A Roda d'Água"
    view = main.ws.current_view()
    node = main.project.manuscript.get(view.node_id)
    assert node["kind"] == "chapter"
    QTest.keyClicks(view.editor, "No inicio era a agua.")
    main.ws.commit()
    main.reader_mode()
    pump(50)
    reader = main.ws.current_view()
    assert reader.__class__.__name__ == "ReaderView"
    assert "No inicio era a agua." in reader.reader.browser.toPlainText()
    main.reader_mode()  # F5 de novo volta à escrita
    pump(30)
    assert main.ws.current_view().__class__.__name__ == "DocumentView"


def test_global_replace_with_preview_and_versions(project):
    from noria.services import publication as pub
    from noria.services import replace as rep
    from noria.services.textdiff import diff_html
    m = project.manuscript
    b = m.books()[0]["id"]
    ch1 = m.children(b)[0]["id"]
    h1 = "<p>Tomé viu <b>Tomé</b> no espelho. Tomézinho riu.</p>"
    m.save_content(ch1, h1, richtext.html_plain(h1))
    ch2 = m.create("chapter", b, "Dois")
    m.save_content(ch2, "<p>Chamaram Tomé de novo.</p>", "Chamaram Tomé de novo.")
    wid = pub.create_work(project, "Obra", b)
    vid = pub.publish_new(project, wid, pub.compose(project, ch1))
    hits = rep.find(project, "Tomé")
    assert len(hits) == 3  # palavra inteira: “Tomézinho” fica de fora
    chosen = [h for h in hits if not (h.node_id == ch1 and h.start > 0)]  # pula a 2ª ocorrência do cap. 1
    assert rep.apply(project, "Tomé", "Tomás", chosen) == 2
    assert m.get(ch1)["plain"].startswith("Tomás viu Tomé no espelho. Tomézinho")
    assert "<b>" in m.get(ch1)["content"] or "font-weight" in m.get(ch1)["content"]  # formatação preservada
    assert m.get(ch2)["plain"].strip() == "Chamaram Tomás de novo."
    # o texto de antes da troca continua no histórico
    assert any("Tomé viu" in (project.revisions.get(r["id"]) or {}).get("content", "")
               for r in project.revisions.list("node", ch1))
    assert pub.version_blocks(project, vid)[0]["text"].startswith("Tomé viu Tomé")  # publicado não muda
    html, st = diff_html("Tomé viu o mar", "Tomás viu o mar")
    assert st == {"removidas": 1, "inseridas": 1} and "line-through" in html


def test_editorial_council_only_keeps_real_excerpts():
    import json
    from noria.services import editorial as ed
    text = "Ele andou andou pela rua escura. A chuva caía devagar sobre os telhados."
    msgs = ed.build_messages(text, ["repeticao"])
    assert "<<<" in msgs[1]["content"] and "repetições" in msgs[1]["content"]
    raw = json.dumps({"observacoes": [
        {"trecho": "andou andou pela rua", "problema": "palavra repetida", "tipo": "erro", "certeza": "alta",
         "sugestao": "andou pela rua"},
        {"trecho": "frase que não está no texto", "problema": "x", "tipo": "erro", "certeza": "alta"}]})
    notes, dropped = ed.parse_notes(raw, text)
    assert len(notes) == 1 and dropped == 1 and notes[0].kind == "erro"
