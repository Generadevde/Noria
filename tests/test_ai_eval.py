"""Teste da IA com os próprios capítulos: roda o caminho real (contexto → modelo → verificação), numa cópia
descartável, e grava um relatório. Aqui o "modelo" é o provedor determinístico de QA."""
from noria.community import population as popm
from noria.community import simulation as sim
from noria.community.store import CommunityStore
from noria.services import ai_eval
from noria.services import publication as pub

from test_vivo_culture import CultureProvider, _html


def _community(project, tmp_path):
    m = project.manuscript
    b = m.books()[0]["id"]
    cid = m.children(b)[0]["id"]
    t = ["Tomé lembrava do enterro da irmã, mas o caixão era leve demais.", "Ninguém abriu o caixão naquele dia.",
         "Atrás da porta das três luas, uma voz chamou o nome de Tomé."]
    m.save_content(cid, _html(t), "\n".join(t))
    wid = pub.create_work(project, "As Luas", b)
    path = tmp_path / "c" / "comunidade.noria"
    store = CommunityStore(path)
    popm.create_population(store, 60, seed=3)
    store.set_paused(False)
    pub.publish_new(project, wid, pub.compose(project, cid))
    pub.reconcile(project, store)
    for _ in range(6):
        sim.advance(store, 24)
    return path, store


def test_eval_runs_real_pipeline_on_a_copy_and_writes_report(project, tmp_path):
    path, store = _community(project, tmp_path)
    before = (store.val("SELECT COUNT(*) FROM comments", (), 0), store.val("SELECT COUNT(*) FROM fan_works", (), 0),
              store.val("SELECT COUNT(*) FROM generation_jobs", (), 0), store.val("SELECT COUNT(*) FROM messages", (), 0))
    store.close()
    seen = []
    rep = ai_eval.evaluate(path, CultureProvider(), progress=lambda i, n, m: seen.append((i, n)),
                           out_dir=tmp_path / "rel")
    assert len(rep.items) == sum(n for _, n in ai_eval.PLAN)
    assert {i.kind for i in rep.items} == {k for k, _ in ai_eval.PLAN}
    assert rep.accepted >= 6  # o provedor de QA cita trechos reais; quase tudo passa
    assert all(i.status in ("aceito", "recusado") and i.attempts >= 1 for i in rep.items)
    assert all(i.reason for i in rep.items if i.status == "recusado")  # recusa sempre explica o motivo
    assert seen and seen[-1][0] == seen[-1][1]
    text = rep.path.read_text(encoding="utf-8")
    assert "Teste da IA local" in text and "Nota (1–5)" in text and "Tomé" in text
    # a comunidade de verdade não mudou nada
    store = CommunityStore(path)
    after = (store.val("SELECT COUNT(*) FROM comments", (), 0), store.val("SELECT COUNT(*) FROM fan_works", (), 0),
             store.val("SELECT COUNT(*) FROM generation_jobs", (), 0), store.val("SELECT COUNT(*) FROM messages", (), 0))
    store.close()
    assert after == before


def test_eval_explains_when_nobody_read_yet(project, tmp_path):
    path = tmp_path / "vazia.noria"
    store = CommunityStore(path)
    popm.create_population(store, 20, seed=1)
    store.close()
    try:
        ai_eval.evaluate(path, CultureProvider(), out_dir=tmp_path / "rel")
    except ai_eval.EvalError as exc:
        assert "terminou de ler" in str(exc)
    else:
        raise AssertionError("deveria explicar que ninguém leu ainda")


def test_eval_cancel_and_server_down(project, tmp_path):
    path, store = _community(project, tmp_path)
    store.close()

    class Down:
        def chat(self, messages, seed=None):
            raise ConnectionError("servidor desligado")

    rep = ai_eval.evaluate(path, Down(), out_dir=tmp_path / "rel")
    assert rep.items and all(i.status == "erro" and "desligado" in i.reason for i in rep.items)
    rep = ai_eval.evaluate(path, CultureProvider(), cancel=lambda: True, out_dir=tmp_path / "rel")
    assert rep.cancelled and not rep.items and "interrompido" in rep.path.read_text(encoding="utf-8")


def test_dialog_button_runs_eval_in_background(project, tmp_path, monkeypatch, qapp):
    import time as _t

    from PySide6.QtWidgets import QWidget

    from noria.community import provider as provm
    from noria.services import local_ai
    from noria.ui.dialogs import local_ai_dialog as dlgm

    path, store = _community(project, tmp_path)
    store.close()

    class Cfg:
        def __init__(self):
            self.d = {"community_path": str(path)}

        def get(self, k, default=None):
            return self.d.get(k, default)

        def set(self, k, v):
            self.d[k] = v

    class Main(QWidget):
        config = Cfg()

    monkeypatch.setattr(local_ai, "ready", lambda: True)
    monkeypatch.setattr(local_ai, "start", lambda *a, **k: "http://127.0.0.1:1")
    monkeypatch.setattr(local_ai, "touch", lambda: None)
    monkeypatch.setattr(provm, "LocalProvider", lambda cfg: CultureProvider())
    monkeypatch.setattr(dlgm, "confirm", lambda *a, **k: True)
    opened = []
    monkeypatch.setattr("PySide6.QtGui.QDesktopServices.openUrl", lambda url: opened.append(url))
    monkeypatch.setattr(ai_eval, "documents_dir", lambda: tmp_path / "docs")
    main = Main()
    d = dlgm.LocalAIDialog(main)
    assert d.eval_btn.isEnabled()
    d.evaluate()
    t0 = _t.monotonic()
    while d.job is not None and _t.monotonic() - t0 < 30:
        qapp.processEvents()
        _t.sleep(0.01)
    assert d.job is None
    assert "aceitos pela verificação" in d.status.text()
    assert opened and list((tmp_path / "docs" / "NÓRIA" / "Relatórios").glob("avaliacao-ia-*.md"))
    d.close()
    main.deleteLater()
