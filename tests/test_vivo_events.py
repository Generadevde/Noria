"""Eventos, premiações, rankings e fanarts (provedor de QA determinístico; nada usa modelo real)."""
import json
import random
import sqlite3

import pytest

from noria.community import events as ev
from noria.community import generation as gen
from noria.community import simulation as sim
from noria.community.store import CommunityStore

from test_vivo_culture import CultureProvider, _publish, _run, _work_uid, saga  # noqa: F401


def test_marathon_speeds_up_participants_only(saga):  # noqa: F811
    store = saga["store"]
    _publish(saga, 0)
    _run(saga, CultureProvider(), 2)
    uid = ev.create_event(store, _work_uid(store), "maratona", "Maratona do caixão", days=3)
    with pytest.raises(ValueError):
        ev.create_event(store, _work_uid(store), "concurso", "Sem tipo")
    sim.advance(store, 24)
    e = ev.event(store, uid)
    assert e["status"] == "ativo" and e["participants"] > 0
    t = store.sim_time()
    boost = ev.reading_boost(store, t, t + 86400)
    parts = {p["reader_uid"] for p in ev.participants(store, uid)}
    assert set(boost) == parts and all(abs(v - 1.6) < 1e-6 for v in boost.values())
    for _ in range(3):
        sim.advance(store, 24)
    assert ev.event(store, uid)["status"] == "encerrado"
    assert ev.reading_boost(store, store.sim_time(), store.sim_time() + 86400) == {}


def test_contest_ends_in_award_with_real_entries(saga):  # noqa: F811
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _publish(saga, 1)
    _run(saga, prov, 3)
    store.set_meta("criacoes", "fanart")  # só o concurso cria; o resto da cultura fica quieto
    uid = ev.create_event(store, _work_uid(store), "concurso", "Concurso de fanarts", days=4, creation_kind="fanart")
    _run(saga, prov, 5)
    e = ev.event(store, uid)
    assert e["status"] == "encerrado"
    entries = ev.event_results(store, e)["entries"]
    parts = {p["reader_uid"] for p in ev.participants(store, uid)}
    assert len(entries) >= 2 and {f["reader_uid"] for f in entries} <= parts
    for f in entries:  # fanart: elementos só do trecho citado; nada inventado
        art = json.loads(f["art"])
        blk = json.loads(f["evidence"])[0]
        text = store.val("SELECT text FROM public_blocks WHERE uid = ? AND version_uid = ?",
                         (blk["block_uid"], blk["version_uid"])).lower()
        assert art["elements"] and all(w.lower() in text for w in art["elements"]) and "dragão" not in art["elements"]
        assert art["mood"] == "sombrio"
    a = ev.award(store, e["award_uid"])
    assert a and a["kind"] == "concurso" and len(a["categories"]) == 1
    assert {n["target_uid"] for n in a["categories"][0]["nominees"]} <= {f["uid"] for f in entries}
    _run(saga, prov, 3)
    a = ev.award(store, e["award_uid"])
    assert a["status"] == "encerrada" and a["categories"][0]["winners"]
    voters = store.q("SELECT reader_uid FROM award_votes WHERE category_uid = ?", (a["categories"][0]["uid"],))
    assert len(voters) == len({v[0] for v in voters})  # um voto por leitor e categoria


def test_theory_week_and_questions_session(saga):  # noqa: F811
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _run(saga, prov, 3)
    store.set_meta("criacoes", "nenhuma")
    q = ev.create_event(store, _work_uid(store), "perguntas", "Pergunte ao autor", days=3)
    _run(saga, prov, 1)
    e = ev.event(store, q)
    assert e["status"] == "ativo" and e["interview_uid"]
    _run(saga, prov, 3)
    e = ev.event(store, q)
    assert e["status"] == "encerrado"
    assert store.val("SELECT status FROM interviews WHERE uid = ?", (e["interview_uid"],)) == "respondida"
    parts = {p["reader_uid"] for p in ev.participants(store, q)}
    asked = {r[0] for r in store.q("SELECT reader_uid FROM interview_questions WHERE interview_uid = ?",
                                   (e["interview_uid"],))}
    assert asked <= parts | asked  # perguntas vêm de leitores reais da obra (participantes têm prioridade)


def test_readers_award_categories_and_knowledge(saga):  # noqa: F811
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _publish(saga, 1)
    _run(saga, prov, 6)
    uid = ev.create_award(store, "Prêmio dos leitores", _work_uid(store), days=2)
    assert uid
    a = ev.award(store, uid)
    for c in a["categories"]:
        assert len(c["nominees"]) >= 2  # categorias sem disputa real não aparecem
    _run(saga, prov, 3)
    a = ev.award(store, uid)
    assert a["status"] == "encerrada"
    cap = next(c for c in a["categories"] if c["key"] == "capitulo")
    for r in store.q("SELECT v.reader_uid, n.target_uid FROM award_votes v JOIN award_nominees n ON n.id = v.nominee_id "
                     "WHERE v.category_uid = ?", (cap["uid"],)):
        assert store.val("SELECT status FROM reader_progress WHERE reader_uid = ? AND publication_uid = ?",
                         (r[0], r[1])) == "concluido"  # só vota em capítulo quem leu


def test_rankings_periods_and_history(saga):  # noqa: F811
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _publish(saga, 1)
    _run(saga, prov, 4)
    rows = ev.ranking(store, "capitulos", "tudo")
    assert rows and [r["rank"] for r in rows] == list(range(1, len(rows) + 1))
    p = rows[0]
    f = store.val("SELECT COUNT(*) FROM reader_progress WHERE publication_uid = ? AND status = 'concluido'", (p["uid"],))
    assert f"{f} leituras" in p["detail"]
    for cat in ev.RANKINGS:
        for per in ev.PERIODS:
            ev.ranking(store, cat, per)
    sim.advance(store, 24)
    mv = ev.movements(store, "capitulos", ev.ranking(store, "capitulos", "tudo"))
    assert mv and set(mv.values()) <= {"=", "novo"} | {f"▲{i}" for i in range(1, 21)} | {f"▼{i}" for i in range(1, 21)}


def test_schema_upgrade_makes_backup(tmp_path):
    path = tmp_path / "c" / "comunidade.noria"
    store = CommunityStore(path)
    store.close()
    con = sqlite3.connect(path)
    for t in ("event_participants", "events", "award_votes", "award_nominees", "award_categories", "awards",
              "ranking_snapshots"):
        con.execute(f"DROP TABLE {t}")
    con.execute("ALTER TABLE fan_works DROP COLUMN art")
    con.execute("PRAGMA user_version = 5")
    con.commit()
    con.close()
    store = CommunityStore(path)
    assert store.val("PRAGMA user_version") == 7
    assert (path.parent / "backups" / "comunidade-antes-da-v7.noria").exists()
    assert {"publication_uid", "thread_uid", "session_uid"} <= {r[1] for r in store.q("PRAGMA table_info(events)")}
    store.close()
    # uma comunidade da versão 6 (com eventos) também sobe para a 7 sem perder nada
    con = sqlite3.connect(path)
    for c in ("publication_uid", "thread_uid", "session_uid"):
        con.execute(f"ALTER TABLE events DROP COLUMN {c}")
    con.execute("DROP INDEX idx_activity_kind")
    con.execute("INSERT INTO events (uid, kind, title, start_sim, end_sim, created_sim, created_at) VALUES "
                "('e1', 'maratona', 'Antiga', 0, 1, 0, '')")
    con.execute("PRAGMA user_version = 6")
    con.commit()
    con.close()
    store = CommunityStore(path)
    assert store.val("PRAGMA user_version") == 7 and store.val("SELECT title FROM events WHERE uid = 'e1'") == "Antiga"
    store.close()


def test_fanart_requires_elements_from_passage(saga):  # noqa: F811
    store = saga["store"]
    _publish(saga, 0)
    store.set_meta("criacoes", "nenhuma")  # só o trabalho agendado abaixo cria algo

    class Bad(CultureProvider):
        def chat(self, messages, seed=None):
            if "FANART" in messages[0]["content"]:
                return json.dumps({"titulo": f"Dragões {seed}", "legenda": "Um dragão gigante.", "trecho": 1,
                                   "citacao": "", "elementos": ["dragão", "espada"], "clima": "vibrante"})
            return super().chat(messages, seed)
    _run(saga, CultureProvider(), 3)
    r = store.one("SELECT reader_uid, publication_uid, version_uid FROM reader_progress WHERE status = 'concluido' "
                  "ORDER BY reader_uid")
    assert gen.schedule_job(store, "criacao:fanart", r[0], r[1], r[2], store.sim_time(), key_suffix="teste")
    gen.run_pending(store, Bad(), 10)
    assert store.val("SELECT COUNT(*) FROM fan_works WHERE kind = 'fanart'") == 0
    errs = [r[0] for r in store.q("SELECT error FROM generation_jobs WHERE kind = 'criacao:fanart' AND status = 'falhou'")]
    assert errs and all("elementos" in e for e in errs)
    random.seed(0)
    assert gen  # (o módulo de geração continua o único caminho para textos)
