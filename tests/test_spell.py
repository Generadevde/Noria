"""Corretor ortográfico: motor Hunspell do sistema, palavras do projeto, dicionário pessoal, download conferido e
sublinhado no editor (sem tocar no texto salvo)."""
import hashlib
import http.server
import threading

import pytest

from noria.services import spell

AFF = "SET UTF-8\nTRY aeiosrnmtcludpvgbfhqzjxk\n"
DIC = "6\ncasa\nação\nlivro\nlhe\ndisse\nporta\n"
pytestmark = pytest.mark.skipif(not spell.engine_available(), reason="sem Hunspell neste computador")


@pytest.fixture
def tiny(tmp_home):
    folder = spell.dict_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "pt_BR.aff").write_text(AFF, encoding="utf-8")
    (folder / "pt_BR.dic").write_text(DIC, encoding="utf-8")
    spell.reset()
    yield folder
    spell.reset()


def test_checker_rules(tiny):
    aff, dic = spell.find_dictionary()
    assert aff.parent == tiny  # o dicionário baixado tem prioridade sobre o do sistema
    c = spell.SpellChecker(aff, dic)
    assert c.check("casa") and c.check("Casa") and c.check("ação")
    assert not c.check("caza") and "casa" in c.suggest("caza")
    assert c.check("disse-lhe")  # ênclise: confere as partes
    assert c.check("ONU")  # siglas curtas não são marcadas
    assert [w for _a, _b, w in c.misspelled("A casa de Valdor tem porta.")] == ["de", "Valdor", "tem"]
    c.set_project_words({"Valdor", "Tomé"})
    assert c.check("Valdor") and c.check("Tomé")
    assert not c.check("Zorblax")
    c.add_personal("Zorblax")
    assert c.check("Zorblax")
    assert "Zorblax" in spell.personal_path().read_text(encoding="utf-8")
    c2 = spell.SpellChecker(aff, dic)  # o dicionário pessoal vale nas próximas sessões
    assert c2.check("Zorblax")
    c.ignore("Blarg")
    assert c.check("Blarg")
    c.close()
    c2.close()


def test_background_load_and_status(tiny):
    st = spell.status()
    assert st.engine and st.dictionary
    spell.preload()
    assert spell.wait(10) and spell.active() is not None
    spell.enabled = False
    assert spell.active() is None
    spell.enabled = True


class _H(http.server.SimpleHTTPRequestHandler):
    files: dict = {}

    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        name = self.path.rsplit("/", 1)[-1]
        body = self.files.get(name)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_dictionary_download_is_verified(tmp_home, monkeypatch):
    aff, dic = AFF.encode(), DIC.encode()
    _H.files = {"pt_BR.aff": aff, "pt_BR.dic": dic}
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(spell, "DIC_BASE", f"http://127.0.0.1:{srv.server_address[1]}/")
        monkeypatch.setattr(spell, "DIC_FILES", {"pt_BR.aff": (len(aff), hashlib.sha256(aff).hexdigest()),
                                                 "pt_BR.dic": (len(dic), hashlib.sha256(dic).hexdigest())})
        folder = spell.download_dictionary()
        assert (folder / "pt_BR.dic").read_bytes() == dic
        _H.files["pt_BR.dic"] = dic.replace(b"casa", b"kasa")  # mesmo tamanho, conteúdo alterado
        (folder / "pt_BR.dic").unlink()
        with pytest.raises(OSError):
            spell.download_dictionary()
        assert not (folder / "pt_BR.dic").exists()  # arquivo que não confere nunca vira dicionário
    finally:
        srv.shutdown()


def test_editor_underlines_without_changing_text(tiny, main, tmp_path):  # noqa: F811
    from PySide6.QtGui import QTextCharFormat
    from noria.core.project import Project
    from test_ui_universe import pump
    p = Project.create(tmp_path / "p", "Ensaio", template="book")
    b = p.manuscript.books()[0]["id"]
    ch = p.manuscript.children(b)[0]["id"]
    p.manuscript.save_content(ch, "<p>A caza tem porta.</p>", "A caza tem porta.")
    folder = p.folder
    p.close()
    main.config.set("ortografia", True)
    main.open_project(folder)
    main.ws.open(("node", ch))
    assert spell.wait(10)
    for _ in range(30):
        pump(30)
        if not main._spell_timer.isActive():
            break
    ed = main.ws.current_view().editor
    block = ed.document().firstBlock()
    bad = [r for r in block.layout().formats()
           if r.format.underlineStyle() == QTextCharFormat.UnderlineStyle.SpellCheckUnderline]
    words = {block.text()[r.start:r.start + r.length] for r in bad}
    assert "caza" in words and "porta" not in words and "Ensaio" not in words
    assert "text-decoration" not in main.ws.project.manuscript.get(ch)["content"]  # nada vai para o arquivo
    main.actions["spell"].setChecked(False)
    main.toggle_spell()
    assert spell.active() is None
    main.actions["spell"].setChecked(True)
    main.toggle_spell()


from test_ui_universe import ModalCloser, main  # noqa: E402,F401
