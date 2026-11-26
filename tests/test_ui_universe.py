"""Teste de ponta a ponta pela interface: cria um universo completo e confere tudo após fechar e reabrir."""
import zipfile

import pytest
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox


def pump(ms=30):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class ModalCloser:
    """Fecha diálogos modais que aparecerem (aceitando avisos informativos)."""

    def __init__(self):
        self.seen = []
        self.accept_next = False
        self.t = QTimer()
        self.t.timeout.connect(self.check)
        self.t.start(100)

    def check(self):
        w = QApplication.activeModalWidget()
        if w is None:
            return
        if isinstance(w, QMessageBox):
            self.seen.append(w.text())
            if self.accept_next or w.icon() == QMessageBox.Icon.Information:
                btn = next((b for b in w.buttons() if w.buttonRole(b) == QMessageBox.ButtonRole.AcceptRole), None)
                if btn is not None and w.icon() != QMessageBox.Icon.Information:
                    btn.click()
                    self.accept_next = False
                    return
            w.reject()
        elif isinstance(w, QDialog):
            self.seen.append(w.windowTitle())
            w.reject()


@pytest.fixture
def main(tmp_home, qapp):
    from noria.core.config import Config
    from noria.ui.main_window import MainWindow
    from noria.ui.theme import theme
    cfg = Config()
    cfg.set("offer_tour", False)
    theme.apply("dark")
    w = MainWindow(cfg)
    w.show()
    w.setWindowState(Qt.WindowState.WindowNoState)
    w.resize(1366, 740)
    closer = ModalCloser()
    yield w
    closer.t.stop()
    if w.project:
        w.close_project()
    w.close()
    # destrói a janela de verdade (como o app faz ao sair) para não deixar widgets vivos entre testes
    from PySide6.QtCore import QCoreApplication, QEvent
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))


def type_into(editor, text):
    editor.setFocus()
    c = editor.textCursor()
    c.movePosition(QTextCursor.MoveOperation.End)
    editor.setTextCursor(c)
    QTest.keyClicks(editor, text)
    pump(20)


def test_full_universe(main, tmp_path, sample_image):
    from noria.core import backup as bk
    from noria.core.project import Project
    from noria.ui.dialogs.category_dialog import CategoryDialog
    from noria.ui.dialogs.export_dialog import ExportDialog
    from noria.ui.dialogs.timeline_dialogs import EraDialog, EventDialog, TimelineDialog

    p0 = Project.create(tmp_path / "projetos", "As Sete Esferas", "Fantasia", "Universo das esferas", "empty",
                        author="Autor Teste")
    folder = p0.folder
    p0.close()
    assert main.open_project(folder)
    ws, p = main.ws, main.project
    m = p.manuscript

    # ---- manuscrito: 3 livros, partes, capítulos, cenas, rascunho --------------
    books = []
    for i in range(1, 4):
        ws.create_kind("book")
        pump()
        bid = ws.current[1]
        m.update(bid, title=f"Livro {i}")
        books.append(bid)
    part = ws.new_node("part", books[0], title="Parte I")
    ch1 = ws.new_node("chapter", part, title="O livro amaldiçoado")
    pump()
    view = ws.current_view()
    type_into(view.editor, 'O vento uivava. Ele hesitou -- e abriu o livro "proibido".')
    QTest.keyClick(view.editor, Qt.Key.Key_Return)
    type_into(view.editor, "Segundo paragrafo com [[Aria Valente]].")
    pump(1300)  # salvamento automático
    saved = m.get(ch1)
    assert "hesitou — e abriu" in saved["plain"]
    assert "“proibido”" in saved["plain"]
    assert saved["word_count"] >= 13
    # formatação: negrito na primeira palavra pelo menu
    c = view.editor.textCursor()
    c.movePosition(QTextCursor.MoveOperation.Start)
    c.movePosition(QTextCursor.MoveOperation.EndOfWord, QTextCursor.MoveMode.KeepAnchor)
    view.editor.setTextCursor(c)
    main.actions["bold"].trigger()
    main.actions["insert_separator"].trigger()
    view.commit()
    assert "font-weight:700" in m.get(ch1)["content"]
    sc1 = ws.new_node("scene", ch1, title="No porto")
    type_into(ws.current_view().editor, "Cena no porto de Valdor.")
    sc2 = ws.new_node("scene", ch1, title="A tempestade")
    type_into(ws.current_view().editor, "A tempestade rosa chegou.")
    ch2 = ws.new_node("chapter", books[1], title="Outra terra")
    type_into(ws.current_view().editor, "Capitulo do segundo livro.")
    draft = ws.new_node("draft", None, title="Ideia solta")
    type_into(ws.current_view().editor, "Uma ideia para depois.")
    ws.commit()
    assert m.get(sc2)["plain"] == "A tempestade rosa chegou."
    assert [c["id"] for c in m.children(ch1)] == [sc1, sc2]
    # reordenar pelo painel (arrastar = move)
    ws.panel("manuscript").move_node(sc2, ch1, "manuscript", 0)
    assert [c["id"] for c in m.children(ch1)] == [sc2, sc1]
    # metas e propriedades
    m.update(ch1, word_goal=2000, status="rascunho", label_color="#86c27f", synopsis="Tomé acha o livro.")

    # ---- enciclopédia ---------------------------------------------------------
    enc = p.encyclopedia
    chars = enc.category_by_key("characters")["id"]
    places = enc.category_by_key("places")["id"]
    orgs = enc.category_by_key("organizations")["id"]
    panel = ws.show_panel("encyclopedia")
    panel.new_entry(chars)
    pump()
    ev_view = ws.current_view()
    aria = ev_view.entry_id
    ev_view.name.setText("Aria Valente")
    ev_view.name.editingFinished.emit()
    ev_view.field_widgets["importance"].setCurrentText("Principal")
    ev_view.field_widgets["importance"].activated.emit(1)
    ev_view.field_widgets["age"].setText("27")
    ev_view.field_widgets["age"].editingFinished.emit()
    ev_view.field_widgets["personality"].setPlainText("Teimosa e leal.")
    ev_view.field_widgets["personality"].flush()
    type_into(ev_view.editor, "Nasceu durante a tempestade.")
    ev_view.commit()
    e = enc.get(aria)
    assert e["name"] == "Aria Valente" and e["fields"]["importance"] == "Principal"
    assert e["fields"]["age"] == "27" and "tempestade" in e["plain"]
    enc.set_books(aria, [books[0], books[1]])
    bruno = enc.create(chars, "Bruno Sarraf")
    enc.set_field(bruno, "importance", "Secundário")
    enc.set_books(bruno, [books[1]])
    valdor = enc.create(places, "Valdor")
    ordem = enc.create(orgs, "Ordem da Roda")
    # categoria personalizada pelo diálogo
    dlg = CategoryDialog(main, p)
    dlg.name.setText("Navios")
    dlg.rows[0].label.setText("Porto de origem")
    dlg._save()
    navios = dlg.cat_id
    albatroz = enc.create(navios, "Albatroz")
    enc.set_field(albatroz, enc.category(navios)["fields"][0]["key"], "Valdor")
    # imagens
    mid, _ = p.media.import_file(sample_image, category="Personagens")
    ws.open(("entry", aria))
    ws.current_view().media._link(mid)
    assert enc.get(aria)["image_id"] == mid
    # relações
    p.relations.add("entry", aria, "mora em", "entry", valdor)
    p.relations.add("entry", aria, "pertence a", "entry", ordem)
    p.relations.add("entry", bruno, "é rival de", "entry", aria)
    p.relations.add("entry", aria, "aparece em", "node", ch1)

    # ---- cronologia: universo + linha de livro, eras, eventos ----------------------
    td = TimelineDialog(main, p)
    td.name.setText("Cronologia do Livro 2")
    td.book.setCurrentIndex(td.book.findData(books[1]))
    td.accept()
    era = EraDialog(main, p)
    era.name.setText("Era das Esferas")
    era.start.setValue(0)
    era.end.setValue(1200)
    era.accept()
    ed = EventDialog(main, p)
    ed.title.setText("Queda de Valdor")
    ed.year.setValue(340)
    ed.category.setCurrentText("Catástrofe")
    ed.people.selected = [("entry", aria), ("entry", bruno)]
    ed.places.selected = [("entry", valdor)]
    ed.books.selected = [("node", books[0]), ("node", books[1])]
    ed.accept()
    ev1 = ed.event_id
    ed2 = EventDialog(main, p, timeline_id=td.tid)
    ed2.title.setText("Bruno parte")
    ed2.year.setValue(342)
    ed2.accept()
    assert [e["id"] for e in p.timeline.events(book_id=books[1])] == [ev1, ed2.event_id]
    assert [e["id"] for e in p.timeline.events(book_id=books[0])] == [ev1]
    ws.show_panel("timeline")
    ws.open(("timeline",))
    pump(100)
    assert len(ws.view("timeline").canvas.cards) == 2

    # ---- notas ---------------------------------------------------------------------
    ws.show_panel("notes").new_note("pesquisa")
    pump()
    nv = ws.current_view()
    nid = nv.note_id
    nv.title.setText("Rodas d'água")
    nv.title.editingFinished.emit()
    type_into(nv.editor, "As norias elevavam agua.")
    nv.commit()
    p.notes.link(nid, "entry", valdor)

    # ---- pesquisa ---------------------------------------------------------------
    assert any(r.ref_id == ch1 for r in p.search.search("HESITOU"))
    assert p.search.search("norias")[0].kind == "note"
    assert ("node", ch1) in [(k, i) for k, i, _ in p.search.mentions(["Aria Valente"])]

    # ---- fechar e reabrir: tudo continua lá ----------------------------------------
    words_before = m.total_words()
    assert main.close_project()
    assert main.open_project(folder)
    p = main.project
    m, enc = p.manuscript, p.encyclopedia
    assert [b["title"] for b in m.books()] == ["Livro 1", "Livro 2", "Livro 3"]
    assert m.total_words() == words_before
    assert [c["id"] for c in m.children(ch1)] == [sc2, sc1]
    assert m.get(ch1)["word_goal"] == 2000 and m.get(ch1)["status"] == "rascunho"
    assert m.get(draft)["section"] == "drafts"
    assert enc.get(aria)["image_id"] == mid and set(enc.books_of(aria)) == {books[0], books[1]}
    assert len(p.relations.for_item("entry", aria)) >= 5
    assert p.timeline.era_for(340)["name"] == "Era das Esferas"
    assert "norias" in p.notes.get(nid)["plain"]
    assert p.revisions.list("node", ch1)  # histórico guardado ao fechar

    # ---- backup e restauração -------------------------------------------------------
    main.backup_now()
    good = m.get(sc1)["content"]
    main.ws.open(("node", sc1))
    view = main.ws.current_view()
    view.editor.selectAll()
    QTest.keyClicks(view.editor, "texto estragado")
    view.commit()
    assert "estragado" in m.get(sc1)["plain"]
    assert main.close_project()
    manual = next(b for b in bk.list_backups(folder) if b.reason == "manual")
    bk.restore_backup(folder, manual.path)
    assert main.open_project(folder)
    assert main.project.manuscript.get(sc1)["content"] == good

    # ---- lixeira --------------------------------------------------------------------
    p = main.project
    p.manuscript.trash(ch2)
    main.ws.open(("trash",))
    tv = main.ws.current_view()
    tv.list.setCurrentRow(0)
    tv.list.item(0).setSelected(True)
    tv.restore_selected()
    assert p.manuscript.is_active(ch2)

    # ---- exportação pelo diálogo ----------------------------------------------------
    out_dir = tmp_path / "saida"
    out_dir.mkdir()
    for fmt in ("docx", "pdf", "epub", "txt", "md"):
        d = ExportDialog(main, main.ws, ("node", books[0]))
        d._set_fmt(fmt)
        d.path.setText(str(out_dir / f"livro1.{fmt}"))
        d._export()
        assert (out_dir / f"livro1.{fmt}").stat().st_size > (100 if fmt in ("txt", "md") else 1000), fmt
    txt = (out_dir / "livro1.txt").read_text(encoding="utf-8")
    assert "O livro amaldiçoado" in txt and "Aria Valente" in txt and "[[" not in txt
    d = ExportDialog(main, main.ws, ("entry", aria))
    d._set_fmt("pdf")
    d.path.setText(str(out_dir / "ficha.pdf"))
    d._export()
    assert (out_dir / "ficha.pdf").exists()
    full = bk.export_archive(main.project, out_dir / "copia.zip")
    with zipfile.ZipFile(full) as z:
        assert any(n.startswith("midia/") for n in z.namelist())
    imported = bk.import_archive(full, tmp_path / "importado")
    p2 = Project.open(imported)
    assert len(p2.manuscript.books()) == 3 and p2.media.list()
    p2.close()
