"""Detalhes da interface: arrastar e soltar na árvore, editor (listas, títulos, colar), atalhos e tema."""
from PySide6.QtCore import QMimeData, QPointF, Qt
from PySide6.QtGui import QTextListFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView

from test_ui_universe import ModalCloser, main, pump  # noqa: F401  (fixture reaproveitada)


class FakeDrop:
    def __init__(self, pos):
        self._pos = QPointF(pos)

    def position(self):
        return self._pos


def _open(main, tmp_path):
    from noria.core.project import Project
    p = Project.create(tmp_path / "p", "Teste", template="book")
    folder = p.folder
    p.close()
    main.open_project(folder)
    return main.ws, main.project


def test_tree_drop_rules(main, tmp_path):
    ws, p = _open(main, tmp_path)
    m = p.manuscript
    book = m.books()[0]["id"]
    ch1 = m.children(book)[0]["id"]
    ch2 = m.create("chapter", book, "Dois")
    sc = m.create("scene", ch2, "Cena")
    draft = m.create("draft", None, "Solto")
    panel = ws.show_panel("manuscript")
    panel.refresh()
    tree = panel.tree
    Drop = QAbstractItemView.DropIndicatorPosition

    def target(drag_id, onto_id, ind):
        tree.setCurrentItem(panel.items[drag_id])
        it = panel.items[onto_id]
        tree.scrollToItem(it)
        rect = tree.visualItemRect(it)
        tree.dropIndicatorPosition = lambda: ind
        return tree._target(FakeDrop(rect.center()))

    # cena solta sobre outro capítulo → vira filha dele
    assert target(sc, ch1, Drop.OnItem) == (ch1, "manuscript", 0)
    # capítulo acima de outro capítulo → mesmo livro, antes dele
    assert target(ch2, ch1, Drop.AboveItem) == (book, "manuscript", 0)
    # cena sobre o livro → proibido (livro não aceita cenas diretamente)
    assert target(sc, book, Drop.OnItem) is None or target(sc, book, Drop.OnItem)[0] != book
    # rascunho sobre capítulo → proibido
    assert target(draft, ch1, Drop.OnItem) is None
    panel.move_node(sc, ch1, "manuscript", 0)
    assert m.get(sc)["parent_id"] == ch1


def test_editor_commands(main, tmp_path):
    ws, p = _open(main, tmp_path)
    ch = p.manuscript.children(p.manuscript.books()[0]["id"])[0]["id"]
    ws.open(("node", ch))
    ed = ws.current_view().editor
    ed.setFocus()
    QTest.keyClicks(ed, "Titulo interno")
    ed.set_block_type("h2")
    QTest.keyClick(ed, Qt.Key.Key_Return)
    assert ed.format_state()["kind"] == "p"  # depois de um título volta ao parágrafo
    QTest.keyClicks(ed, "item um")
    ed.toggle_list(QTextListFormat.Style.ListDisc)
    QTest.keyClick(ed, Qt.Key.Key_Return)
    QTest.keyClicks(ed, "item dois")
    QTest.keyClick(ed, Qt.Key.Key_Return)
    QTest.keyClick(ed, Qt.Key.Key_Return)  # Enter em item vazio sai da lista
    assert ed.format_state()["list"] is None
    QTest.keyClicks(ed, "fim")
    md = QMimeData()
    md.setHtml("<p style='font-family:Comic Sans MS; color:red'>colado <b>forte</b></p>")
    md.setText("colado forte")
    ed.insertFromMimeData(md)
    ws.current_view().commit()
    html = p.manuscript.get(ch)["content"]
    assert "Comic Sans" not in html and "color:#ff0000" not in html
    plain = p.manuscript.get(ch)["plain"]
    assert "item dois" in plain and "colado forte" in plain
    from noria.export.builders import html_to_blocks
    kinds = [b.kind for b in html_to_blocks(html)]
    assert kinds.count("li") == 2 and "h" in kinds


def test_theme_toggle_and_settings_apply(main, tmp_path):
    ws, p = _open(main, tmp_path)
    from noria.ui.theme import theme
    was_dark = theme.dark
    main.toggle_theme()
    assert theme.dark != was_dark
    main.toggle_theme()
    assert theme.dark == was_dark
    assert main.config.get("aparencia")["escrita"] == theme.name
    ch = p.manuscript.children(p.manuscript.books()[0]["id"])[0]["id"]
    ws.open(("node", ch))
    ed = dict(p.setting("editor"))
    ed.update(font="EB Garamond", size=16, bg_color="#f4ecd8", text_color="#222222")
    p.set_setting("editor", ed)
    pump(50)
    view = ws.current_view()
    assert view.editor.document().defaultFont().family() == "EB Garamond"
    assert "f4ecd8" in view.editor.styleSheet()


def test_recovery_after_crash(main, tmp_path):
    """Simula queda de energia: trava antiga no projeto → backup de recuperação e aviso."""
    import json
    import socket
    from noria.core import backup as bk
    from noria.core.project import LOCK_FILE, Project
    p = Project.create(tmp_path / "p", "Queda", template="book")
    ch = p.manuscript.children(p.manuscript.books()[0]["id"])[0]["id"]
    p.manuscript.save_content(ch, "<p>texto antes da queda</p>", "texto antes da queda")
    folder = p.folder
    p.db.conn.close()  # "desliga" sem fechar direito: a trava fica
    (folder / LOCK_FILE).write_text(json.dumps({"pid": 999999, "host": socket.gethostname()}))
    assert main.open_project(folder)
    assert main.project.unclean_shutdown
    assert any(b.reason == "recuperacao" for b in bk.list_backups(folder))
    assert main.project.manuscript.get(ch)["plain"] == "texto antes da queda"
    pump(600)
    assert "não foi fechado corretamente" in main.ws.bottom.message.full_text()


def test_every_menu_action_runs(main, tmp_path):
    """Aciona cada item de menu em várias telas; nenhum pode gerar exceção."""
    import sys
    errors = []
    old = sys.excepthook
    sys.excepthook = lambda *a: errors.append(a)
    try:
        ws, p = _open(main, tmp_path)
        folder = p.folder
        ch = p.manuscript.children(p.manuscript.books()[0]["id"])[0]["id"]
        cat = p.encyclopedia.category_by_key("characters")["id"]
        e = p.encyclopedia.create(cat, "Ana")
        skip = {"quit", "close_project"}
        for ref in [("node", ch), ("overview",), ("entry", e), ("timeline",), ("gallery",), ("trash",)]:
            ws.open(ref)
            pump(20)
            for key, act in list(main.actions.items()):
                if key in skip or not act.isEnabled():
                    continue
                act.trigger()
                pump(5)
                from noria.ui.dialogs.tutorials import TourOverlay
                for ov in main.findChildren(TourOverlay):
                    ov.finish()
                if main.project is None or main.project.folder != folder:
                    # alguma ação fechou ou trocou o projeto (ex.: caixa de entrada): volta ao do teste
                    main.open_project(folder)
                    ws = main.ws
                    ws.open(ref)
                if ws.focus_mode:
                    ws.exit_focus()
        assert not errors, errors[:3]
    finally:
        sys.excepthook = old


def test_context_menus_open_and_run(main, tmp_path, sample_image):
    """Abre o menu de contexto de cada lista e aciona cada item dele (diálogos são recusados)."""
    import sys
    from PySide6.QtCore import QPoint, QTimer
    from PySide6.QtWidgets import QApplication, QMenu
    errors = []
    old = sys.excepthook
    sys.excepthook = lambda *a: errors.append(a)
    try:
        ws, p = _open(main, tmp_path)
        cat = p.encyclopedia.category_by_key("characters")["id"]
        p.encyclopedia.create(cat, "Ana")
        p.notes.create("note", None, title="Ideia solta")
        tl = p.timeline.create_timeline("Principal")
        p.timeline.create_era("Antiga", 0, 100)
        p.timeline.create(tl, "Batalha", 10)
        p.media.import_file(sample_image)

        done = []

        def run_menu(open_menu, label):
            """Abre o menu várias vezes, acionando um item diferente de cada vez."""
            idx = 0
            while True:
                picked = {}

                def act():
                    m = QApplication.activePopupWidget()
                    if not isinstance(m, QMenu):
                        return
                    acts = [a for a in m.actions() if not a.isSeparator() and a.isEnabled() and a.menu() is None]
                    picked["n"] = len(acts)
                    if idx < len(acts):
                        picked["text"] = acts[idx].text()
                        done.append((label, acts[idx].text()))
                        m.close()
                        acts[idx].trigger()
                    else:
                        m.close()

                QTimer.singleShot(30, act)
                open_menu()
                pump(30)
                idx += 1
                if idx >= picked.get("n", 0) or idx > 25:
                    break

        def tree_menu(panel_name, tree_attr, menu_attr="_menu"):
            panel = ws.show_panel(panel_name)
            panel.refresh() if hasattr(panel, "refresh") else None
            tree = getattr(panel, tree_attr)
            it = tree.topLevelItem(0) if hasattr(tree, "topLevelItem") else None
            if it is not None:
                tree.setCurrentItem(it)
                pos = tree.visualItemRect(it).center()
            else:
                pos = QPoint(5, 5)
            run_menu(lambda: getattr(panel, menu_attr)(pos), panel_name)

        for name, attr in (("manuscript", "tree"), ("encyclopedia", "tree"), ("notes", "tree")):
            tree_menu(name, attr)
            if main.project is None:
                ws, p = _open(main, tmp_path)
        tp = ws.show_panel("timeline")
        for lst, meth in ((tp.timelines, "_tl_menu"), (tp.eras, "_era_menu")):
            if lst.count():
                lst.setCurrentRow(0)
                rect = lst.visualItemRect(lst.item(0))
                run_menu(lambda m=meth, r=rect: getattr(tp, m)(r.center()), meth)
        ws.open(("gallery",))
        g = ws.current_view()
        pump(50)
        if g.list.count():
            g.list.setCurrentRow(0)
            rect = g.list.visualItemRect(g.list.item(0))
            run_menu(lambda: g._menu(rect.center()), "gallery")
        assert not errors, errors[:3]
        assert {lbl for lbl, _t in done} >= {"manuscript", "encyclopedia", "notes", "_tl_menu", "_era_menu", "gallery"}
        print(len(done), "itens de menu acionados")
    finally:
        sys.excepthook = old
