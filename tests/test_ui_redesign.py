"""Reformulação visual: temas por ambiente, navegação, Escrivaninha, editor, publicação e comunidade social.

Verifica comportamento (não pixels): legibilidade dos temas, ambientes separados, painéis recolhíveis, botão de
publicar à vista, gaveta de discussão, páginas com e sem dados em telas pequenas e grandes."""
import json

import pytest
from PySide6.QtGui import QColor

from test_ui_universe import ModalCloser, main, pump  # noqa: F401
from test_vivo_culture import CultureProvider


def _lum(c: str) -> float:
    q = QColor(c)

    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(q.red()) + 0.7152 * ch(q.green()) + 0.0722 * ch(q.blue())


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_themes_are_legible_and_complete(qapp):
    from noria.ui.theme import READING_THEMES, THEME_ORDER, theme
    keys = {"bg0", "bg1", "bg2", "bg3", "bg4", "text", "muted", "accent", "accent_text", "link", "border"}
    for name in THEME_ORDER:
        pal = theme.palette_of(name)
        assert keys <= set(pal), name
        for bg in ("bg1", "bg2", "bg3"):
            assert contrast(pal["text"], pal[bg]) >= 7, (name, bg)  # texto principal confortável
            assert contrast(pal["muted"], pal[bg]) >= 3, (name, bg)  # texto secundário ainda legível
        assert contrast(pal["accent_text"], pal["accent"]) >= 3, name  # texto sobre o botão principal
    for key, rt in READING_THEMES.items():
        assert contrast(rt["text"], rt["page"]) >= 7, key


def test_environments_and_preferences(main, tmp_path):  # noqa: F811
    from noria.ui.theme import appearance_from, theme
    ap = {"escrita": "sepia", "comunidade": "nebulosa", "leitura": "noturno", "densidade": "compacta", "escala": 110,
          "personalizado": {"base": "literario", "destaque": "#3aa0ff", "fundo": "#101010", "superficie": "#202020",
                            "texto": "#f0f0f0"}}
    main.config.set("aparencia", ap)
    theme.configure(appearance_from(main.config))
    assert theme.name == "sepia" and not theme.dark
    assert theme.env("comunidade")["bg1"] != theme.env("escrita")["bg1"]  # duas atmosferas
    assert theme.reading()["label"] == "Noturno"
    assert abs(qapp_font_size() - 11.0) < 0.2  # escala de 110% aplicada
    ap["comunidade"] = "personalizado"
    theme.configure(ap)
    assert theme.env("comunidade")["accent"].lower() == "#3aa0ff"
    theme.apply("dark")  # nomes antigos continuam aceitos
    assert theme.name == "literario" and theme.dark


def qapp_font_size() -> float:
    from PySide6.QtWidgets import QApplication
    return QApplication.instance().font().pointSizeF()


def _project(main, tmp_path, community=True):  # noqa: F811
    from noria.core.project import Project
    from noria.services import community_link as cl, publication as pub
    p = Project.create(tmp_path / "p", "Ensaio", template="book")
    m = p.manuscript
    b = m.books()[0]["id"]
    ch = m.children(b)[0]["id"]
    texts = [["Tomé lembrava do enterro da irmã, mas o caixão era leve demais.", "Ninguém abriu o caixão."],
             ["Atrás da porta das três luas, uma voz chamou o nome de Tomé.", "Era uma voz que ele conhecia."]]
    m.save_content(ch, "".join(f"<p>{x}</p>" for x in texts[0]), "\n".join(texts[0]))
    ch2 = m.create("chapter", b, "A porta")
    m.save_content(ch2, "".join(f"<p>{x}</p>" for x in texts[1]), "\n".join(texts[1]))
    if community:
        cl.set_project_enabled(p, True)
        wid = pub.create_work(p, "As Luas", b)
        pub.publish_new(p, wid, pub.compose(p, ch))
        pub.publish_new(p, wid, pub.compose(p, ch2))
    folder = p.folder
    p.close()
    main.config.set("publish_explained", True)
    main.open_project(folder)
    return main.ws, ch, ch2


def test_navigation_desk_and_editor(main, tmp_path):  # noqa: F811
    from noria.ui.workspace import ACTIVITIES
    ws, ch, ch2 = _project(main, tmp_path)
    for item in ACTIVITIES:
        if item:
            b = ws.activity.buttons[item[0]]
            assert b.toolTip() and item[2] in b.toolTip()  # todo ícone tem nome e explicação
    ws.open(("desk",))
    assert ws.current_view().__class__.__name__ == "DeskView"
    assert not ws.left.isVisible() and not ws.inspector.isVisible()  # a escrivaninha ocupa o centro
    texts = " ".join(w.text() for w in ws.current_view().findChildren(type(ws.activity.buttons["desk"]))) + " ".join(
        lab.text() for lab in ws.current_view().findChildren(__import__("PySide6.QtWidgets").QtWidgets.QLabel))
    for want in ("Continuar", "Escrita livre", "Novo capítulo", "Nova história", "Continuar um rascunho",
                 "Preparar publicação", "Suas obras", "Textos recentes", "Rascunhos livres"):
        assert want in texts, want
    ws.on_activity("manuscript")
    assert ws.current[0] == "node" and ws.left.isVisible()
    v = ws.current_view()
    assert v.publish_btn.isVisible() and v.publish_btn.text() == "Publicar"  # publicar sem procurar em menus
    ws.open(("node", ch))
    v.step(1)
    assert ws.current == ("node", ch2)
    v.step(-1)
    assert ws.current == ("node", ch)
    compact = ws.activity.compact
    ws.on_activity("collapse")
    assert ws.activity.compact != compact
    ws.on_activity("collapse")
    ws.toggle_left()
    assert not ws.left.isVisible()  # painéis recolhíveis
    ws.toggle_left()
    ws.open(("reader", ch))
    assert not ws.left.isVisible()  # leitura imersiva
    ws.open(("node", ch))
    assert ws.left.isVisible()  # e os painéis voltam como estavam


def _fill(view, days=8):
    from noria.community import culture, generation as gen, population as popm, simulation as sim
    s = view.store
    popm.create_population(s, 120, seed=7)
    s.set_paused(False)
    s.x("UPDATE clock SET seed = 4242")
    sim.set_setting(s, "ia_ativa", "1")
    sim.set_setting(s, "orcamento_por_avanco", "40")
    pu = s.publications()[0]
    culture.create_debate(s, pu["work_uid"], "Tomé venceria o conselho?", "Tomé", "O conselho",
                          publication_uid=pu["uid"])
    culture.request_page(s, pu["work_uid"], "Tomé")
    from noria.community import events as evm
    evm.create_event(s, pu["work_uid"], "concurso", "Concurso de fanarts", days=3, creation_kind="fanart")
    evm.create_event(s, pu["work_uid"], "maratona", "Maratona", starts_in_days=1, days=2)
    prov = CultureProvider()
    for i in range(days):
        view.advance(24)
        gen.run_pending(s, prov, 80)
        if i == 3:
            evm.create_award(s, "Prêmio dos leitores", pu["work_uid"], 2)
    return pu


@pytest.mark.parametrize("size", [(1366, 740), (1920, 1040)])
def test_community_pages_with_data(main, tmp_path, size):  # noqa: F811
    from noria.community import culture
    from noria.ui.community.shell import AREAS
    main.resize(*size)
    ws, ch, _ch2 = _project(main, tmp_path)
    ws.open_environment("community")
    view = ws.current_view()
    pu = _fill(view)
    s = view.store
    for a in AREAS:
        ws.open(("community", a.key))
        pump(5)
        assert view.page == a.key
        assert "Simulada · offline" in view.page_text()
    # páginas de detalhe com dados reais
    d = culture.debates(s)[0]
    ws.open(("community", "debate", d["uid"]))
    assert d["question"] in view.page_text() and "Evidência insuficiente" in view.page_text()
    for f in s.q("SELECT uid FROM fan_works LIMIT 3"):
        ws.open(("community", "criacao", f["uid"]))
        assert "IA local" in view.page_text()
    from noria.community import events as evm
    for e in evm.events(s):
        ws.open(("community", "evento", e["uid"]))
        assert e["title"] in view.page_text() and "EFEITO" in view.page_text()
    for a in evm.awards(s):
        ws.open(("community", "premiacao", a["uid"]))
        assert a["title"] in view.page_text()
    for k in evm.RANKINGS:
        view.filters["ranking"] = k
        ws.open(("community", "rankings"))
    assert s.val("SELECT COUNT(*) FROM fan_works WHERE kind = 'fanart'") > 0
    ws.open(("community", "fanarts"))
    from noria.ui.kit import Fanart
    assert view.pg.findChildren(Fanart)  # a ilustração procedural aparece
    ws.open(("community", "novo_evento"))
    view.c_evkind.setCurrentIndex(view.c_evkind.findData("semana_teorias"))
    view.c_subject.setText("Semana das luas")
    view._compose_send()
    assert view.page == "evento" and "Semana das luas" in view.page_text()
    page = culture.wiki(s)[0]
    ws.open(("community", "wiki_pagina", page["uid"]))
    assert "Tomé" in view.page_text()
    ws.open(("community", "obra", pu["work_uid"]))
    assert "Capítulos publicados" in view.page_text()
    # favoritos e grupos recolhíveis
    view.set_favorite("teorias", True)
    assert "teorias" in ws.config.get("comunidade_favoritos")
    view.nav._toggle_group("cultura")
    assert "cultura" in ws.config.get("comunidade_grupos_fechados")
    view.nav._toggle_group("cultura")
    view.nav._toggle_compact()
    assert view.nav.width() < 100
    view.nav._toggle_compact()
    # curtir como autor (participa como membro) e notificações
    c = s.one("SELECT uid FROM comments WHERE author_kind = 'leitor' LIMIT 1")
    assert culture.toggle_author_like(s, c["uid"]) and culture.likes(s, c["uid"])[1]
    culture.toggle_author_like(s, c["uid"])
    n = view.notification_count(s)
    ws.open(("community", "notificacoes"))
    view._mark_seen()
    assert view.notification_count(s) <= n
    s.set_meta("notif_silencio", "1")
    assert view.notification_count(s) == 0
    # leitura: gaveta só abre ao clicar num trecho; comentários gerais separados; tela cheia liga e desliga
    ws.open(("community", "leitura", pu["uid"]))
    assert not view.drawer.isVisible() and "Clique num parágrafo" in view.r_hint.text()
    blk = s.blocks(pu["current_version"])[0]
    view.link(f"blk:{blk['uid']}")
    assert view.drawer.isVisible() and view._drawer_kind == "trecho"
    view.open_general()
    assert view._drawer_kind == "geral"
    view.r_box.setPlainText("Comentário geral do autor.")
    view._author_comment()
    assert s.val("SELECT COUNT(*) FROM comments WHERE author_kind = 'autor' AND anchor_block IS NULL") == 1
    view.close_drawer()
    view.toggle_reading_full()
    assert not view.top.isVisible() and not view.nav.isVisible()
    view.toggle_reading_full()
    assert view.top.isVisible()
    # mensagens privadas e pesquisa
    r = s.val("SELECT reader_uid FROM reader_progress WHERE status = 'concluido' LIMIT 1")
    ws.open(("community", "conversa", r))
    view._composer_box.setPlainText("Oi!")
    culture.send_message(s, r, "Oi!")
    ws.open(("community", "busca", "Tomé"))
    assert "Tomé" in view.page_text()
    # voltar à Escrivaninha devolve a navegação geral
    view.back_btn.click()
    assert ws.current == ("desk",) and ws.activity.isVisible()


def test_community_empty_states(main, tmp_path):  # noqa: F811
    from noria.ui.community.shell import AREAS
    ws, _ch, _ch2 = _project(main, tmp_path)
    ws.open_environment("community")
    view = ws.current_view()
    for a in AREAS:  # sem leitores: nada quebra, nada é inventado
        ws.open(("community", a.key))
        assert "Simulada · offline" in view.page_text()
    assert view.store.val("SELECT COUNT(*) FROM comments") == 0
    assert view.store.val("SELECT COUNT(*) FROM fan_works") == 0


def test_publish_dialog_one_step(main, tmp_path):  # noqa: F811
    from noria.ui.dialogs.prepare_publication import PrepareDialog
    from noria.services import publication as pub
    ws, ch, ch2 = _project(main, tmp_path, community=False)
    ws.open(("node", ch))
    d = PrepareDialog(main, ws, ch, None, None)
    assert d.title.text() and d.pub_btn.isEnabled()  # dados do manuscrito já preenchidos
    assert not d.parts.isVisible()  # um texto só: nada para escolher
    d.number.setValue(5)
    d._publish()
    it = pub.items(ws.project)[0]
    assert it["status"] == "publicada" and it["ordinal"] == 5
    assert "prologo" in pub.KINDS and "epilogo" in pub.KINDS and "texto_livre" in pub.KINDS


def test_appearance_dialog_saves_and_cancel_restores(main, tmp_path):  # noqa: F811
    from noria.ui.dialogs.appearance import AppearanceDialog
    from noria.ui.theme import theme
    before = dict(theme.appearance)
    d = AppearanceDialog(main, main.config)
    d._choose("escrita", "luz")
    assert theme.name == "luz"  # prévia na hora
    d.reject()
    assert theme.name == before["escrita"]  # cancelar devolve o que era
    d = AppearanceDialog(main, main.config)
    d._choose("comunidade", "noturno")
    d._choose_reading("sepia")
    d._save()
    saved = main.config.get("aparencia")
    assert saved["comunidade"] == "noturno" and saved["leitura"] == "sepia"
    assert json.dumps(saved)  # salvo nas preferências


def test_small_window_keeps_essentials_without_side_scroll(main, tmp_path):  # noqa: F811
    """Janela pequena ou pela metade da tela (1024×600): nada de rolagem lateral nas telas principais; “Publicar”,
    “← Escrivaninha” e o selo “Simulada · offline” continuam visíveis e inteiros."""
    from PySide6.QtWidgets import QAbstractScrollArea, QScrollArea

    from noria.ui.theme import theme
    theme.configure({})  # escala 100% (outros testes mudam a aparência)
    ws, ch, _ch2 = _project(main, tmp_path, community=True)
    main.resize(1024, 600)
    pump(80)
    b = main.ws.project.manuscript.books()[0]["id"]
    for ref in (("desk",), ("node", ch), ("node", b), ("publications",), ("community", "inicio"),
                ("community", "obras"), ("community", "rankings")):
        ws.open(ref)
        pump(60)
        for sa in ws.current_view().findChildren(QAbstractScrollArea):
            if type(sa) is QScrollArea and sa.isVisible():
                assert sa.horizontalScrollBar().maximum() <= 4, (ref, sa.horizontalScrollBar().maximum())
        if ref[0] == "node" and ref[1] == ch:
            v = ws.current_view()
            assert v.publish_btn.isVisible() and v.publish_btn.width() >= v.publish_btn.sizeHint().width()
        if ref == ("community", "inicio"):
            v = ws.current_view()
            assert v.back_btn.isVisible() and v.back_btn.width() >= v.back_btn.sizeHint().width()
            assert v.sim_chip.isVisible() and "offline" in v.sim_chip.text()
            assert v.sim_chip.width() >= v.sim_chip.sizeHint().width()
            assert "Simulação" in v.clock_btn.toolTip()  # relógio só com ícone, mas a dica diz a data
    main.resize(1600, 900)
    pump(60)
    ws.open(("community", "inicio"))
    pump(60)
    assert ws.current_view().clock_btn.text()  # com espaço, o relógio volta a mostrar a data


def test_new_events_reputation_leaders_and_restore_in_ui(main, tmp_path):  # noqa: F811
    from noria.community import events as evm, population as popm
    from noria.services import community_link as cl
    ws, _ch, _ch2 = _project(main, tmp_path)
    ws.open_environment("community")
    view = ws.current_view()
    pu = _fill(view, days=5)
    s = view.store
    # formulário: o efeito de cada tipo aparece; lançamento pede o capítulo
    ws.open(("community", "novo_evento"))
    view.c_evkind.setCurrentIndex(view.c_evkind.findData("lancamento"))
    pump(5)
    assert view.c_launch.isVisible() and view.c_launch.count() == 2 and "descobrem" in view.c_evinfo.text()
    view.c_subject.setText("Lançamento da porta")
    view._compose_send()
    assert view.page == "evento" and "Lançamento da porta" in view.page_text()
    for kind in ("releitura", "retrospectiva", "aniversario"):
        evm.create_event(s, pu["work_uid"], kind, evm.EVENT_KINDS[kind]["label"], days=2)
    view.advance(24)
    for e in evm.events(s):
        ws.open(("community", "evento", e["uid"]))
        txt = view.page_text()
        if e["kind"] == "releitura":
            assert "releituras registradas" in txt and "leitura coletiva de releitura" in txt
        if e["kind"] in ("retrospectiva", "aniversario"):
            assert "Abrir o tópico do evento" in txt
        if e["kind"] == "lancamento":
            assert "descobriram a obra por causa do evento" in txt
    # perfil: aba de reputação explica de onde vem
    r = s.val("SELECT reader_uid FROM comments WHERE reader_uid IS NOT NULL LIMIT 1")
    view.filters["perfil"] = "reputacao"
    ws.open(("community", "leitor", r))
    assert "não é um atributo do perfil" in view.page_text()
    # fã-clube: líderes aparecem quando o clube cresce
    g = s.val("SELECT uid FROM groups LIMIT 1")
    if g:
        ws.open(("community", "grupo", g))
        assert "Líderes" in view.page_text() and "reputação" in view.page_text()
    # restaurar: volta à cópia e guarda a de agora
    snap = cl.backup(s, ws.config)
    before = s.val("SELECT COUNT(*) FROM readers", (), 0)
    popm.create_population(s, before + 40)
    view.restore_backup(str(snap))
    assert view.store.val("SELECT COUNT(*) FROM readers", (), 0) == before
    assert any(b["name"].startswith("seguranca-antes-de-restaurar") for b in cl.list_backups(ws.config))
    assert view.page_text()
