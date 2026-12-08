"""Semana de releitura, retrospectiva, aniversário e lançamento; cargos nos fã-clubes; reputação por contexto;
restaurar a comunidade. Provedor de QA determinístico; nada usa modelo real."""
import re

import pytest

from noria.community import events as ev
from noria.community import interviews as iv
from noria.community import population as popm
from noria.community import reputation as repm
from noria.community import simulation as sim
from noria.community import theories as th
from noria.community.store import CommunityStore
from noria.services import community_link as cl

from test_vivo_culture import CultureProvider, _publish, _run, _work_uid, saga  # noqa: F401


def _finished(store, reader, pub):
    return store.val("SELECT status FROM reader_progress WHERE reader_uid = ? AND publication_uid = ?",
                     (reader, pub)) == "concluido"


def test_rereading_week_only_revisits_finished_chapters(saga):  # noqa: F811
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _publish(saga, 1)
    _run(saga, prov, 6)
    uid = ev.create_event(store, _work_uid(store), "releitura", "Releitura do livro 1", days=4)
    for _ in range(5):
        sim.advance(store, 24)
    e = ev.event(store, uid)
    assert e["status"] == "encerrado" and e["session_uid"]
    sess = store.one("SELECT * FROM reading_sessions WHERE uid = ?", (e["session_uid"],))
    assert sess["rereading"] == 1 and sess["thread_uid"]
    logs = store.q("SELECT reader_uid, target_uid FROM activity_log WHERE kind = 'releu' AND detail = ?",
                   (f"evento:{uid}",))
    assert logs, "ninguém releu"
    parts = {p["reader_uid"] for p in ev.participants(store, uid)}
    for r in logs:
        assert r["reader_uid"] in parts and _finished(store, r["reader_uid"], r["target_uid"])  # nunca abre o não lido
    members = {r[0] for r in store.q("SELECT reader_uid FROM session_members WHERE session_uid = ?", (e["session_uid"],))}
    assert {r["reader_uid"] for r in logs} <= members
    res = ev.event_results(store, e)
    assert res["rereads"] == len(logs) and res["rereaders"] == len({r["reader_uid"] for r in logs})
    # com a IA ligada, os comentários da releitura são sobre capítulos que o leitor já terminou
    for j in store.q("SELECT * FROM generation_jobs WHERE key LIKE ?", (f"%evento:{uid}",)):
        assert j["kind"] == "comentario" and _finished(store, j["reader_uid"], j["publication_uid"])


def test_retrospective_and_anniversary_count_only_records(saga):  # noqa: F811
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _publish(saga, 1)
    _run(saga, prov, 5)
    w = _work_uid(store)
    with pytest.raises(ValueError):
        ev.create_event(store, None, "retrospectiva", "Sem obra")
    r_uid = ev.create_event(store, w, "retrospectiva", "Retrospectiva", days=2)
    a_uid = ev.create_event(store, w, "aniversario", "Aniversário", days=2)
    at = store.sim_time()
    sim.advance(store, 12)
    for uid in (r_uid, a_uid):
        e = ev.event(store, uid)
        t = store.one("SELECT * FROM threads WHERE uid = ?", (e["thread_uid"],))
        assert t and t["category"] == "anuncios" and t["origin_uid"] == uid
        total = store.val("SELECT COUNT(*) FROM reader_progress rp JOIN publications p ON p.uid = rp.publication_uid "
                          "WHERE p.work_uid = ? AND rp.status = 'concluido' AND rp.finished_sim <= ?", (w, at), 0)
        assert f"{total} leituras concluídas" in t["body"]  # o número bate com o registro
        assert "2 capítulo(s) publicado(s)" in t["body"]
        assert "registros desta comunidade simulada" in t["body"]
    assert "Retrospectiva de" in store.val("SELECT title FROM threads WHERE uid = ?", (ev.event(store, r_uid)["thread_uid"],))
    # sem nada registrado, a linha simplesmente não aparece (nada inventado)
    facts = ev.retrospective_facts(store, w, at)
    assert not any("petição" in f for f in facts) or store.val("SELECT COUNT(*) FROM petitions", (), 0)


def test_launch_brings_discoveries_with_origin(saga, tmp_path):  # noqa: F811
    store = saga["store"]
    popm.create_population(store, 200, seed=33)
    _publish(saga, 0)
    _publish(saga, 1)
    sim.advance(store, 24)
    copy_path = tmp_path / "sem-evento.noria"
    store.backup_to(copy_path)
    other = CommunityStore(copy_path)
    w = _work_uid(store)
    pubs = store.publications(w)
    with pytest.raises(ValueError):
        ev.create_event(store, w, "lancamento", "Errado", publication_uid="nao-existe")
    uid = ev.create_event(store, w, "lancamento", "Lançamento", days=3, publication_uid=pubs[-1]["uid"])
    assert ev.event(store, uid)["publication_uid"] == pubs[-1]["uid"]
    with_ev = without = 0
    for _ in range(3):
        with_ev += sim.advance(store, 24).discovered
        without += sim.advance(other, 24).discovered
    other.close()
    tagged = store.val("SELECT COUNT(*) FROM activity_log WHERE kind = 'descobriu' AND detail = ?", (f"evento:{uid}",), 0)
    assert tagged > 0 and with_ev > without  # o evento trouxe gente, e cada uma ficou marcada com a origem
    res = ev.event_results(store, ev.event(store, uid))
    assert res["discovered"] == tagged and res["launch_title"] == pubs[-1]["title"]
    t = store.sim_time()
    assert ev.discovery_boost(store, t, t + 86400) == {}  # acabou o lançamento, acabou o empurrão


def test_reputation_comes_from_records_and_varies_by_context(saga):  # noqa: F811
    store = saga["store"]
    _publish(saga, 0)
    _run(saga, CultureProvider(), 4)
    w = _work_uid(store)
    me = store.val("SELECT reader_uid FROM reader_progress WHERE status = 'concluido' ORDER BY reader_uid LIMIT 1")
    others = [r[0] for r in store.q("SELECT uid FROM readers WHERE uid != ? ORDER BY uid LIMIT 6", (me,))]
    before = {r["area"]: r["score"] for r in repm.reputation(store, me, w)}
    tuid = th.create(store, w, "O caixão estava vazio", "Lia está viva.", creator_uid=me, generator="modelo")
    for o in others:
        store.x("INSERT INTO theory_stances (theory_uid, reader_uid, stance, sim_time) VALUES (?, ?, 'apoia', ?)",
                (tuid, o, store.sim_time()))
    mid = {r["area"]: r["score"] for r in repm.reputation(store, me, w)}
    assert mid["teorias"] > before.get("teorias", 0)
    store.x("UPDATE theories SET status = 'confirmada' WHERE uid = ?", (tuid,))
    after = {r["area"]: r for r in repm.reputation(store, me, w)}
    assert after["teorias"]["score"] >= mid["teorias"] + 6 and "1 confirmada" in after["teorias"]["evidence"]
    # outra obra: nenhuma reputação herdada
    store.x("INSERT INTO works_public (uid, project_uid, title, synopsis, created_at, updated_at) SELECT 'outra', "
            "project_uid, 'Outra obra', '', created_at, updated_at FROM works_public WHERE uid = ?", (w,))
    assert repm.reputation(store, me, "outra") == []
    assert repm.level(0) == "iniciante" and repm.level(12) == "reconhecido(a)" and repm.level(31) == "referência"
    assert repm.scores(store, w).get(me, 0) == pytest.approx(sum(r["score"] for r in after.values()), abs=0.2)


def test_fan_club_leaders_follow_reputation(saga):  # noqa: F811
    store = saga["store"]
    _publish(saga, 0)
    _run(saga, CultureProvider(), 3)
    w = _work_uid(store)
    readers = [r[0] for r in store.q("SELECT uid FROM readers ORDER BY uid LIMIT 8")]
    gid = "g-teste"
    store.x("INSERT INTO groups (uid, work_uid, name, focus, founder_uid, created_sim, created_at) VALUES (?, ?, "
            "'Clube', 'obra', ?, 0, '')", (gid, w, readers[0]))
    store.x("INSERT INTO group_members (group_uid, reader_uid, role, joined_sim) VALUES (?, ?, 'fundador', 0)",
            (gid, readers[0]))
    for u in readers[1:4]:
        store.x("INSERT INTO group_members (group_uid, reader_uid, joined_sim) VALUES (?, ?, 0)", (gid, u))
    star = readers[2]
    tuid = th.create(store, w, "Teoria forte", "Algo.", creator_uid=star, generator="modelo")
    store.x("UPDATE theories SET status = 'confirmada' WHERE uid = ?", (tuid,))
    for o in readers[3:8]:
        store.x("INSERT INTO theory_stances (theory_uid, reader_uid, stance, sim_time) VALUES (?, ?, 'apoia', 0)",
                (tuid, o))
    g = dict(store.one("SELECT * FROM groups WHERE uid = ?", (gid,)))
    assert iv.leader_slots(4) == 0 and iv.update_leaders(store, g, 1.0) == 0  # clube pequeno: só quem fundou
    for u in readers[4:8]:
        store.x("INSERT INTO group_members (group_uid, reader_uid, joined_sim) VALUES (?, ?, 0)", (gid, u))
    assert iv.update_leaders(store, g, 2.0) >= 1
    role = lambda u: store.val("SELECT role FROM group_members WHERE group_uid = ? AND reader_uid = ?", (gid, u))  # noqa
    rep = repm.scores(store, w)
    best = max(readers[1:8], key=lambda u: (rep.get(u, 0), u))
    assert best == star and role(star) == "lider" and role(readers[0]) == "fundador"
    assert store.val("SELECT COUNT(*) FROM activity_log WHERE kind = 'lideranca' AND reader_uid = ?", (star,), 0) == 1
    assert iv.update_leaders(store, g, 3.0) == 0  # estável: não troca a cada avanço
    store.x("UPDATE group_members SET left_sim = 4 WHERE group_uid = ? AND reader_uid = ?", (gid, star))
    iv.update_leaders(store, g, 4.0)
    assert role(star) == "membro"


def test_restore_community_keeps_safety_copy_and_redelivers(saga, tmp_path):  # noqa: F811
    from noria.core.config import Config
    store, p = saga["store"], saga["p"]
    cfg = Config(tmp_path / "config.json")
    cfg.set("community_path", str(store.path))
    _publish(saga, 0)
    _run(saga, CultureProvider(), 2)
    snap = cl.backup(store, cfg)
    n_then = store.val("SELECT COUNT(*) FROM reader_progress", (), 0)
    _publish(saga, 1)  # publicado DEPOIS da cópia
    for _ in range(3):
        sim.advance(store, 24)
    n_now = store.val("SELECT COUNT(*) FROM reader_progress", (), 0)
    assert n_now > n_then
    store.close()
    bad = tmp_path / "estragado.noria"
    bad.write_bytes(b"isto nao e um banco")
    with pytest.raises(ValueError):
        cl.restore(cfg, bad)
    assert CommunityStore(store.path).val("SELECT COUNT(*) FROM reader_progress", (), 0) == n_now  # intacta
    safety = cl.restore(cfg, snap)
    assert safety.exists() and CommunityStore(safety).val("SELECT COUNT(*) FROM reader_progress", (), 0) == n_now
    back = CommunityStore(store.path)
    assert back.val("SELECT COUNT(*) FROM reader_progress", (), 0) == n_then
    assert len(back.publications()) == 1
    back.close()
    # ao sincronizar, o capítulo publicado depois da cópia volta (uma vez só; idempotente)
    cl.set_project_enabled(p, True)
    cl.sync(p, cfg)
    cl.sync(p, cfg)
    back = CommunityStore(store.path)
    assert len(back.publications()) == 2
    saga["store"] = back
    names = [b["name"] for b in cl.list_backups(cfg)]
    assert safety.name in names and snap.name in names
    assert re.match(r"seguranca-antes-de-restaurar-", safety.name)
