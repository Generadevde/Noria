"""Tempo real (decisão do autor, 08/12/2026): a comunidade anda com o relógio de verdade em qualquer tela; ao abrir,
alcança o tempo em que o NÓRIA ficou fechado (nada roda escondido). Com a IA ligada, os leitores escrevem sozinhos."""
import time

from noria.community import generation as gen
from noria.community import population as popm
from noria.community import simulation as sim

from test_ui_redesign import _project
from test_ui_universe import ModalCloser, main, pump  # noqa: F401
from test_vivo_culture import CultureProvider


def _wait(cond, secs=30):
    t0 = time.monotonic()
    while not cond() and time.monotonic() - t0 < secs:
        pump(20)
    return cond()


def test_catch_up_plan_and_report_merge():
    plan = sim.catch_up_plan(72, 12)
    assert [h for h, _ in plan] == [24, 24, 24] and [b for _, b in plan] == [0, 12, 12]
    long = sim.catch_up_plan(24 * 45, 12)
    assert abs(sum(h for h, _ in long) - 24 * 45) < 1e-6
    assert all(h == 24 for h, _ in long[:30]) and long[30][0] == 24 * 7  # depois de um mês, semana a semana
    assert sum(1 for _, b in long if b) == 2  # só os trechos mais recentes viram texto
    a, b = sim.AdvanceReport(24), sim.AdvanceReport(24)
    a.finished, b.finished, b.notes = 3, 4, ["x"]
    m = sim.merge_reports([a, b])
    assert m.hours == 48 and m.finished == 7 and m.notes == ["x"]


def _community(main, tmp_path, n=120):  # noqa: F811
    ws, ch, _ch2 = _project(main, tmp_path)
    ws.open_environment("community")
    view = ws.current_view()
    s = view.store
    popm.create_population(s, n, seed=7)
    s.set_paused(False)
    return ws, view, s


def test_real_time_catches_up_what_passed_while_closed(main, tmp_path):  # noqa: F811
    ws, view, s = _community(main, tmp_path)
    assert sim.setting(s, "ritmo") == "real"  # padrão: tempo real
    t0 = s.sim_time()
    s.set_meta("relogio_real_em", f"{time.time() - 3 * 86400:.0f}")  # como se o NÓRIA tivesse ficado 3 dias fechado
    ws.open(("desk",))  # em qualquer tela
    view._life_tick(startup=True)
    assert _wait(lambda: view._adv_worker is None)
    assert abs((s.sim_time() - t0) / 3600 - 72) < 0.5
    assert abs(float(s.meta("relogio_real_em")) - time.time()) < 120
    assert s.val("SELECT COUNT(*) FROM reader_progress WHERE status = 'concluido'", (), 0) > 0  # viveram esses dias
    assert "enquanto o NÓRIA esteve fechado" in ws.bottom.message.full_text()
    # poucos segundos depois: nada a alcançar
    t1 = s.sim_time()
    view._life_tick()
    assert view._adv_worker is None and s.sim_time() == t1


def test_paused_time_does_not_count(main, tmp_path):  # noqa: F811
    ws, view, s = _community(main, tmp_path)
    view.toggle_pause()
    assert s.clock()["paused"]
    s.set_meta("relogio_real_em", f"{time.time() - 2 * 86400:.0f}")
    t0 = s.sim_time()
    view._life_tick(startup=True)
    assert view._adv_worker is None and s.sim_time() == t0
    assert abs(float(s.meta("relogio_real_em")) - time.time()) < 120  # retomar começa a contar de agora
    view.toggle_pause()
    view._life_tick()
    assert s.sim_time() == t0


def test_manual_rhythm_still_available(main, tmp_path):  # noqa: F811
    ws, view, s = _community(main, tmp_path)
    s.set_meta("ritmo", "manual")
    s.set_meta("relogio_real_em", f"{time.time() - 86400:.0f}")
    t0 = s.sim_time()
    view._life_tick(startup=True)
    assert view._adv_worker is None and s.sim_time() == t0


def test_readers_write_by_themselves_without_approval(main, tmp_path, monkeypatch):  # noqa: F811
    from noria.community import provider as provm
    monkeypatch.setattr(provm, "LocalProvider", lambda cfg: CultureProvider())
    ws, view, s = _community(main, tmp_path)
    ws.config.set("ia_local_gerenciada", False)
    s.set_meta("ia_url", "http://127.0.0.1:8080")
    sim.set_setting(s, "ia_ativa", "1")
    sim.set_setting(s, "orcamento_por_avanco", "20")
    s.set_meta("relogio_real_em", f"{time.time() - 4 * 86400:.0f}")
    ws.open(("desk",))
    view._life_tick(startup=True)
    assert _wait(lambda: view._adv_worker is None)
    assert _wait(lambda: view.worker is None and s.val("SELECT COUNT(*) FROM comments WHERE generator = 'modelo'", (), 0)
                 > 0, 60), "ninguém escreveu sozinho"
    # desligado: a fila espera o clique
    sim.set_setting(s, "gerar_sozinho", "0")
    n = len(gen.pending(s, due_only=False))
    s.set_meta("relogio_real_em", f"{time.time() - 86400:.0f}")
    view._life_tick()
    assert _wait(lambda: view._adv_worker is None)
    pump(100)
    assert view.worker is None and len(gen.pending(s, due_only=False)) >= n


def test_opening_a_participating_project_starts_real_time(main, tmp_path):  # noqa: F811
    ws, _ch, _ch2 = _project(main, tmp_path)
    assert "community" not in ws.views
    assert _wait(lambda: "community" in ws.views and ws.views["community"]._life.isActive(), 6)
