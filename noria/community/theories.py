"""Teorias (entidades persistentes), posições dos leitores, cápsulas do tempo e enquetes.

- Uma teoria guarda as edições que existiam quando surgiu (``known_versions``): prova que veio ANTES de uma revelação.
- Confirmada/refutada só por declaração explícita do autor apontando uma publicação; concordância não confirma nada.
- A cápsula do tempo é gravada automaticamente antes de cada edição nova entrar no corpus (chave idempotente) e
  pode ser criada à mão. O conteúdo da cápsula nunca é reescrito.
"""
from __future__ import annotations

import json
import math
import random
from typing import Any

from .population import decode
from .store import CommunityStore, now_iso

STATUSES = {"aberta": "Aberta", "em_debate": "Em debate", "parcial": "Parcialmente sustentada",
            "confirmada": "Confirmada", "refutada": "Refutada", "inconclusiva": "Inconclusiva",
            "abandonada": "Abandonada", "reaberta": "Reaberta"}
AUTHOR_ONLY = {"confirmada", "refutada"}
STANCES = {"apoia": "Apoia", "contesta": "Contesta", "neutro": "Em dúvida", "abandona": "Abandonou"}


def known_versions(store: CommunityStore, work_uid: str, sim: float) -> list[dict[str, Any]]:
    return [{"version_uid": r["uid"], "title": r["title"]} for r in store.q(
        "SELECT v.uid, v.title FROM publication_versions v JOIN publications p ON p.uid = v.publication_uid "
        "WHERE p.work_uid = ? AND v.sim_time <= ? ORDER BY p.ordinal, v.number", (work_uid, sim))]


def create(store: CommunityStore, work_uid: str, title: str, hypothesis: str, *, creator_kind: str = "leitor",
           creator_uid: str | None = None, publication_uid: str | None = None, evidence: list | None = None,
           confidence: int | None = None, generator: str = "autor", model: str = "", job_uid: str | None = None,
           sim: float | None = None) -> str:
    title, hypothesis = title.strip(), hypothesis.strip()
    if not title or not hypothesis:
        raise ValueError("a teoria precisa de título e de hipótese")
    t = store.sim_time() if sim is None else sim
    uid = store.new_uid()
    with store.tx():
        store.x("INSERT INTO theories (uid, work_uid, publication_uid, creator_kind, creator_uid, title, hypothesis, "
                "known_versions, evidence, confidence, created_sim, updated_sim, created_at, generator, model, job_uid) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, work_uid, publication_uid, creator_kind, creator_uid, title, hypothesis,
                 json.dumps(known_versions(store, work_uid, t), ensure_ascii=False), json.dumps(evidence or []),
                 confidence, t, t, now_iso(), generator, model, job_uid))
        if creator_uid:
            store.x("INSERT INTO theory_stances (theory_uid, reader_uid, stance, reason, sim_time, generator) VALUES "
                    "(?, ?, 'apoia', 'propôs a teoria', ?, ?)", (uid, creator_uid, t, generator))
        store.x("INSERT INTO theory_status_log (theory_uid, status, reason, by_kind, sim_time) VALUES (?, 'aberta', "
                "'criação', ?, ?)", (uid, creator_kind, t))
        store.log(t, "teoria", creator_uid, uid, title)
    return uid


def get(store: CommunityStore, uid: str) -> dict[str, Any] | None:
    r = store.one("SELECT * FROM theories WHERE uid = ?", (uid,))
    if not r:
        return None
    d = dict(r)
    d["known_versions"] = json.loads(d["known_versions"] or "[]")
    d["evidence"] = json.loads(d["evidence"] or "[]")
    d["stances"] = current_stances(store, uid)
    return d


def listing(store: CommunityStore, work_uid: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
    sql, cond, params = "SELECT uid FROM theories", [], []
    if work_uid:
        cond.append("work_uid = ?")
        params.append(work_uid)
    if status:
        cond.append("status = ?")
        params.append(status)
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    return [get(store, r[0]) for r in store.q(sql + " ORDER BY created_sim", params)]


def current_stances(store: CommunityStore, uid: str) -> dict[str, int]:
    """Última posição de cada leitor (histórico preservado em theory_stances)."""
    rows = store.q("SELECT s.stance FROM theory_stances s WHERE s.theory_uid = ? AND s.id = (SELECT MAX(id) FROM "
                   "theory_stances x WHERE x.theory_uid = s.theory_uid AND x.reader_uid = s.reader_uid)", (uid,))
    out: dict[str, int] = {}
    for r in rows:
        out[r[0]] = out.get(r[0], 0) + 1
    return out


def stance_history(store: CommunityStore, uid: str, limit: int = 100) -> list[dict[str, Any]]:
    return [dict(r) for r in store.q(
        "SELECT s.*, r.handle FROM theory_stances s JOIN readers r ON r.uid = s.reader_uid WHERE s.theory_uid = ? "
        "ORDER BY s.sim_time, s.id LIMIT ?", (uid, limit))]


def set_stance(store: CommunityStore, uid: str, reader_uid: str, stance: str, reason: str = "",
               evidence: list | None = None, generator: str = "procedural", sim: float | None = None) -> None:
    if stance not in STANCES:
        raise ValueError("posição inválida")
    t = store.sim_time() if sim is None else sim
    store.x("INSERT INTO theory_stances (theory_uid, reader_uid, stance, reason, evidence, sim_time, generator) VALUES "
            "(?, ?, ?, ?, ?, ?, ?)", (uid, reader_uid, stance, reason, json.dumps(evidence or []), t, generator))
    store.x("UPDATE theories SET updated_sim = ? WHERE uid = ?", (t, uid))


def set_status(store: CommunityStore, uid: str, status: str, reason: str, by_kind: str = "autor",
               source_publication: str | None = None) -> None:
    """Confirmar/refutar exige o autor e uma publicação de referência. O texto original da teoria não muda."""
    if status not in STATUSES:
        raise ValueError("estado inválido")
    if status in AUTHOR_ONLY and (by_kind != "autor" or not source_publication):
        raise ValueError("só o autor confirma ou refuta, apontando a publicação que esclarece")
    t = store.sim_time()
    with store.tx():
        store.x("UPDATE theories SET status = ?, status_reason = ?, status_source = ?, updated_sim = ? WHERE uid = ?",
                (status, reason, source_publication, t, uid))
        store.x("INSERT INTO theory_status_log (theory_uid, status, reason, source, by_kind, sim_time) VALUES "
                "(?, ?, ?, ?, ?, ?)", (uid, status, reason, source_publication, by_kind, t))
        store.log(t, "teoria_estado", None, uid, f"{STATUSES[status]}: {reason}"[:120])


def status_log(store: CommunityStore, uid: str) -> list[dict[str, Any]]:
    return [dict(r) for r in store.q("SELECT * FROM theory_status_log WHERE theory_uid = ? ORDER BY id", (uid,))]


# ---- cápsulas do tempo ------------------------------------------------------------------------
def _snapshot(store: CommunityStore) -> dict[str, Any]:
    return {"theories": [{"uid": t["uid"], "title": t["title"], "hypothesis": t["hypothesis"], "status": t["status"],
                          "stances": t["stances"], "created_sim": t["created_sim"]} for t in listing(store)],
            "petitions": [{"uid": r["uid"], "title": r["title"], "status": r["status"]}
                          for r in store.q("SELECT uid, title, status FROM petitions")]}


def capture(store: CommunityStore, title: str, reason: str, key: str | None = None) -> str | None:
    """Fotografia das teorias e posições neste instante. Com ``key``, é idempotente (não duplica)."""
    if key and store.val("SELECT 1 FROM time_capsules WHERE key = ?", (key,)):
        return None
    snap = _snapshot(store)
    if not snap["theories"] and key:
        return None  # nada a guardar ainda
    corpus = [r[0] for r in store.q("SELECT uid FROM publication_versions ORDER BY sim_time")]
    uid = store.new_uid()
    store.x("INSERT INTO time_capsules (uid, key, title, reason, corpus, snapshot, sim_time, created_at) VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?)", (uid, key or uid, title, reason, json.dumps(corpus),
                                         json.dumps(snap, ensure_ascii=False), store.sim_time(), now_iso()))
    return uid


def capture_before_publication(store: CommunityStore, version_uid: str, title: str) -> None:
    capture(store, f"Antes de “{title}”", "automática, antes de a edição entrar na comunidade",
            key=f"antes:{version_uid}")


def capsules(store: CommunityStore) -> list[dict[str, Any]]:
    return [dict(r) for r in store.q("SELECT uid, title, reason, sim_time FROM time_capsules ORDER BY sim_time DESC")]


def compare(store: CommunityStore, capsule_uid: str) -> list[dict[str, Any]]:
    """Antes × agora, só com registros que já existiam na cápsula (nada retroativo)."""
    r = store.one("SELECT * FROM time_capsules WHERE uid = ?", (capsule_uid,))
    if not r:
        return []
    snap = json.loads(r["snapshot"])
    out = []
    for t in snap["theories"]:
        now = get(store, t["uid"]) or {}
        out.append({"uid": t["uid"], "title": t["title"], "hypothesis": t["hypothesis"], "before_status": t["status"],
                    "before_stances": t["stances"], "now_status": now.get("status", "?"),
                    "now_stances": now.get("stances", {}), "status_reason": now.get("status_reason", "")})
    return out


# ---- dinâmica procedural -------------------------------------------------------------------------------
def stance_step(store: CommunityStore, rng: random.Random, sim0: float, sim1: float) -> int:
    """Leitores que conhecem a teoria (leram até onde ela fala) tomam posição por traços — sem texto."""
    hours = (sim1 - sim0) / 3600
    n = 0
    for th in store.q("SELECT * FROM theories WHERE status NOT IN ('abandonada')"):
        known = {r[0] for r in store.q("SELECT DISTINCT reader_uid FROM theory_stances WHERE theory_uid = ?",
                                       (th["uid"],))}
        if th["publication_uid"]:
            elig = [r[0] for r in store.q("SELECT reader_uid FROM reader_progress WHERE publication_uid = ? AND "
                                          "status = 'concluido'", (th["publication_uid"],))]
        else:
            elig = [r[0] for r in store.q("SELECT a_uid FROM social_edges WHERE kind = 'segue_obra' AND b_uid = ?",
                                          (th["work_uid"],))]
        for u in sorted(set(elig) - known):
            r = store.one("SELECT * FROM readers WHERE uid = ? AND active = 1", (u,))
            if not r:
                continue
            tr = decode(r)["traits"]
            if rng.random() >= 1 - math.exp(-(hours / 24) * (0.1 + tr.get("misterio", 50) / 200)):
                continue
            score = tr.get("abertura", 50) - tr.get("ceticismo", 50) + rng.gauss(0, 25)
            stance = "apoia" if score > 15 else ("contesta" if score < -15 else "neutro")
            set_stance(store, th["uid"], u, stance, "", sim=sim0 + rng.random() * (sim1 - sim0))
            n += 1
    return n


# ---- enquetes --------------------------------------------------------------------------------------
def create_poll(store: CommunityStore, work_uid: str, question: str, options: list[tuple[str, str]], *,
                publication_uid: str | None = None, multiple: bool = False, days: float | None = 7) -> str:
    """options: [(rótulo, tema)] — o tema (ex.: 'misterio', 'romance') orienta o voto procedural."""
    question = question.strip()
    opts = [(o.strip(), th) for o, th in options if o.strip()]
    if not question or len(opts) < 2:
        raise ValueError("a enquete precisa de pergunta e de pelo menos duas opções")
    t = store.sim_time()
    uid = store.new_uid()
    with store.tx():
        store.x("INSERT INTO polls (uid, work_uid, publication_uid, question, multiple, created_sim, closes_sim, "
                "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (uid, work_uid, publication_uid, question,
                                                                1 if multiple else 0, t,
                                                                t + days * 86400 if days else None, now_iso()))
        for i, (label, theme) in enumerate(opts):
            store.x("INSERT INTO poll_options (uid, poll_uid, position, label, theme) VALUES (?, ?, ?, ?, ?)",
                    (store.new_uid(), uid, i, label, theme))
        store.log(t, "enquete", None, uid, question)
    return uid


def vote(store: CommunityStore, poll_uid: str, option_uid: str, reader_uid: str, sim: float | None = None) -> bool:
    p = store.one("SELECT * FROM polls WHERE uid = ?", (poll_uid,))
    if not p or p["status"] != "aberta":
        return False
    if not p["multiple"] and store.val("SELECT 1 FROM poll_votes WHERE poll_uid = ? AND reader_uid = ?",
                                       (poll_uid, reader_uid)):
        return False
    cur = store.x("INSERT OR IGNORE INTO poll_votes (poll_uid, option_uid, reader_uid, sim_time) VALUES (?, ?, ?, ?)",
                  (poll_uid, option_uid, reader_uid, store.sim_time() if sim is None else sim))
    return cur.rowcount > 0


def poll_results(store: CommunityStore, poll_uid: str) -> dict[str, Any]:
    p = dict(store.one("SELECT * FROM polls WHERE uid = ?", (poll_uid,)))
    opts = [dict(r) for r in store.q("SELECT o.*, (SELECT COUNT(*) FROM poll_votes v WHERE v.option_uid = o.uid) AS n "
                                     "FROM poll_options o WHERE o.poll_uid = ? ORDER BY o.position", (poll_uid,))]
    voters = int(store.val("SELECT COUNT(DISTINCT reader_uid) FROM poll_votes WHERE poll_uid = ?", (poll_uid,), 0))
    for o in opts:
        o["pct"] = round(100 * o["n"] / voters, 1) if voters else 0.0
    p["options"], p["voters"] = opts, voters
    return p


def polls(store: CommunityStore) -> list[dict[str, Any]]:
    return [poll_results(store, r[0]) for r in store.q("SELECT uid FROM polls ORDER BY created_sim DESC")]


def poll_step(store: CommunityStore, rng: random.Random, sim0: float, sim1: float) -> int:
    """Votos procedurais: só quem leu até o limite da enquete; escolha guiada pelos traços, uma vez por leitor."""
    hours = (sim1 - sim0) / 3600
    n = 0
    for p in store.q("SELECT * FROM polls WHERE status = 'aberta'"):
        if p["closes_sim"] and p["closes_sim"] <= sim1:
            store.x("UPDATE polls SET status = 'encerrada' WHERE uid = ?", (p["uid"],))
            continue
        opts = store.q("SELECT * FROM poll_options WHERE poll_uid = ? ORDER BY position", (p["uid"],))
        if p["publication_uid"]:
            elig = [r[0] for r in store.q("SELECT reader_uid FROM reader_progress WHERE publication_uid = ? AND status = "
                                          "'concluido'", (p["publication_uid"],))]
        else:
            elig = [r[0] for r in store.q("SELECT a_uid FROM social_edges WHERE kind = 'segue_obra' AND b_uid = ?",
                                          (p["work_uid"],))]
        voted = {r[0] for r in store.q("SELECT reader_uid FROM poll_votes WHERE poll_uid = ?", (p["uid"],))}
        for u in sorted(set(elig) - voted):
            r = store.one("SELECT * FROM readers WHERE uid = ?", (u,))
            if not r or rng.random() >= 1 - math.exp(-(hours / 24) * 0.6):
                continue
            tr = decode(r)["traits"]
            weights = [max(1.0, tr.get(o["theme"], 50) + rng.gauss(0, 20)) if o["theme"] else 50 + rng.gauss(0, 20)
                       for o in opts]
            best = max(range(len(opts)), key=lambda i: weights[i])
            if vote(store, p["uid"], opts[best]["uid"], u, sim0 + rng.random() * (sim1 - sim0)):
                n += 1
    return n
