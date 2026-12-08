"""Relógio e motor de leitura: descoberta, progresso, conclusão, reações simples e agendamento de comentários.

Tudo é determinístico para um mesmo estado + semente (útil em testes). Não há execução escondida: o tempo só
anda quando o autor pede (``advance``). Ações que exigem linguagem viram *jobs* com orçamento; o resto é
procedural e rotulado como tal. Nada aqui inventa comentário em texto.
"""
from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field
from typing import Any

from .population import decode
from .store import CommunityStore, now_iso

DISCOVER_PER_DAY = {"A": 0.6, "B": 0.35, "C": 0.15, "S": 0.08}
TEXT_CHANCE = {"A": 0.85, "B": 0.4, "C": 0.08, "S": 0.0}
REACTIONS = {"curtir": "Curtir", "emocionado": "Emocionado", "interessante": "Interessante", "divertido": "Divertido",
             "concordo": "Concordo", "discordo": "Discordo"}
DEFAULTS = {"ia_ativa": "0", "orcamento_por_avanco": "12", "profundidade_respostas": "2", "crescimento": "fixo"}


@dataclass
class AdvanceReport:
    hours: float
    discovered: int = 0
    started: int = 0
    finished: int = 0
    abandoned: int = 0
    reactions: int = 0
    jobs: int = 0
    jobs_skipped: int = 0
    notes: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [f"{self.discovered} descobriram uma obra", f"{self.started} começaram a ler",
                 f"{self.finished} terminaram uma leitura", f"{self.reactions} reações"]
        if self.jobs:
            parts.append(f"{self.jobs} comentários na fila de geração")
        if self.jobs_skipped:
            parts.append(f"{self.jobs_skipped} ficaram de fora pelo orçamento")
        return ", ".join(parts) + "."


def setting(store: CommunityStore, key: str) -> str:
    return store.meta(key, DEFAULTS.get(key, ""))


def affinity(reader_uid: str, work_uid: str, traits: dict[str, int]) -> float:
    base = random.Random(f"afinidade:{reader_uid}:{work_uid}").random()
    return max(0.0, min(1.0, 0.7 * base + 0.3 * traits.get("curiosidade", 50) / 100))


def advance(store: CommunityStore, hours: float) -> AdvanceReport:
    """Avança o relógio da comunidade e simula a leitura no intervalo."""
    rep = AdvanceReport(hours)
    clock = store.clock()
    if clock["paused"]:
        rep.notes.append("A comunidade está pausada.")
        return rep
    sim0 = float(clock["sim_time"])
    sim1 = sim0 + hours * 3600
    rng = random.Random(f"{clock['seed']}:{sim0:.0f}:{hours}")
    text_on = setting(store, "ia_ativa") == "1"
    budget = int(setting(store, "orcamento_por_avanco") or 12)
    pubs = [dict(r) for r in store.q(
        "SELECT p.*, v.words, (SELECT COUNT(*) FROM public_blocks b WHERE b.version_uid = p.current_version) AS n "
        "FROM publications p JOIN publication_versions v ON v.uid = p.current_version WHERE p.status = 'publicada' "
        "ORDER BY p.work_uid, p.ordinal")]
    if not pubs:
        with store.tx():
            store.set_sim_time(sim1)
        rep.notes.append("Nenhuma obra publicada ainda: o tempo passou, mas não há o que ler.")
        return rep
    by_work: dict[str, list[dict]] = {}
    for p in pubs:
        by_work.setdefault(p["work_uid"], []).append(p)
    follows = {(r[0], r[1]) for r in store.q("SELECT a_uid, b_uid FROM social_edges WHERE kind = 'segue_obra'")}
    progress = {(r["reader_uid"], r["publication_uid"]): dict(r) for r in store.q("SELECT * FROM reader_progress")}
    finishers = {w: int(store.val("SELECT COUNT(DISTINCT rp.reader_uid) FROM reader_progress rp JOIN publications p ON "
                                  "p.uid = rp.publication_uid WHERE p.work_uid = ? AND rp.status = 'concluido'", (w,), 0))
                 for w in by_work}
    readers = [decode(r) for r in store.q("SELECT * FROM readers WHERE active = 1 AND joined_sim <= ? ORDER BY uid",
                                          (sim1,))]
    job_candidates: list[tuple[float, dict, dict, float]] = []
    with store.tx():
        for rd in readers:
            r_uid, tier, tr, pf = rd["uid"], rd["tier"], rd["traits"], rd["prefs"]
            hours_reading = hours * float(pf.get("horas_por_dia", 0.8)) / 24 * rng.uniform(0.4, 1.6)
            words_budget = hours_reading * int(pf.get("palavras_por_hora", 12000))
            for w_uid, wpubs in by_work.items():
                aff = affinity(r_uid, w_uid, tr)
                if (r_uid, w_uid) not in follows:
                    rate = DISCOVER_PER_DAY.get(tier, 0.1) * (0.3 + aff) * (1 + 0.15 * math.log1p(finishers[w_uid]))
                    if rng.random() >= 1 - math.exp(-(hours / 24) * rate):
                        continue
                    t = sim0 + rng.random() * (sim1 - sim0)
                    store.x("INSERT OR IGNORE INTO social_edges (a_uid, b_uid, kind, weight, updated_sim) VALUES "
                            "(?, ?, 'segue_obra', ?, ?)", (r_uid, w_uid, aff, t))
                    follows.add((r_uid, w_uid))
                    store.log(t, "descobriu", r_uid, w_uid, "")
                    rep.discovered += 1
                for p in wpubs:
                    if words_budget <= 0:
                        break
                    key = (r_uid, p["uid"])
                    prog = progress.get(key)
                    n = max(1, int(p["n"]))
                    per_block = max(1.0, (p["words"] or n) / n)
                    if prog is None:
                        if (p["first_sim"] or sim0) > sim1:
                            continue
                        t = sim0 + rng.random() * (sim1 - sim0) * 0.5
                        prog = {"reader_uid": r_uid, "publication_uid": p["uid"], "version_uid": p["current_version"],
                                "status": "lendo", "read_upto": 0, "total": n, "started_sim": t, "updated_sim": t,
                                "finished_sim": None}
                        store.x("INSERT INTO reader_progress (reader_uid, publication_uid, version_uid, status, "
                                "read_upto, total, started_sim, updated_sim) VALUES (?, ?, ?, 'lendo', 0, ?, ?, ?)",
                                (r_uid, p["uid"], p["current_version"], n, t, t))
                        progress[key] = prog
                        rep.started += 1
                    if prog["status"] in ("concluido", "abandonado"):
                        continue
                    if aff < 0.22 and rng.random() < 0.06 * (hours / 24 + 0.2):
                        store.x("UPDATE reader_progress SET status = 'abandonado', updated_sim = ? WHERE reader_uid = ? "
                                "AND publication_uid = ?", (sim1, r_uid, p["uid"]))
                        prog["status"] = "abandonado"
                        rep.abandoned += 1
                        store.log(sim1, "abandonou", r_uid, p["uid"], "")
                        break
                    total = int(prog["total"])
                    can = int(words_budget / per_block)
                    new_upto = min(total, int(prog["read_upto"]) + max(0, can))
                    if new_upto <= prog["read_upto"]:
                        break
                    words_budget -= (new_upto - prog["read_upto"]) * per_block
                    t = max(float(prog["updated_sim"]), sim0 + (sim1 - sim0) * rng.uniform(0.1, 1.0))
                    prog["read_upto"] = new_upto
                    if new_upto >= total:
                        prog["status"] = "concluido"
                        store.x("UPDATE reader_progress SET read_upto = ?, status = 'concluido', updated_sim = ?, "
                                "finished_sim = ? WHERE reader_uid = ? AND publication_uid = ?",
                                (new_upto, t, t, r_uid, p["uid"]))
                        rep.finished += 1
                        store.log(t, "concluiu", r_uid, p["uid"], "")
                        store.x("INSERT INTO reader_memories (reader_uid, kind, text, publication_uid, version_uid, "
                                "importance, sim_time, created_at) VALUES (?, 'leitura', ?, ?, ?, 0.2, ?, ?)",
                                (r_uid, f"Li “{p['title']}”.", p["uid"], prog["version_uid"], t, now_iso()))
                        # reação simples (procedural, sem texto)
                        chance = (0.12 if tier == "S" else 0.2) + tr.get("entusiasmo", 50) / 250
                        if rng.random() < chance:
                            kind = _reaction_kind(rng, tr)
                            cur = store.x("INSERT OR IGNORE INTO reactions (target_uid, reader_uid, kind, sim_time) "
                                          "VALUES (?, ?, ?, ?)", (p["uid"], r_uid, kind, t))
                            rep.reactions += cur.rowcount
                        if text_on and rng.random() < TEXT_CHANCE.get(tier, 0) * (0.35 + tr.get("sociabilidade", 50) / 100):
                            job_candidates.append((rng.random(), rd, p, t + rng.uniform(0.3, 10) * 3600))
                    else:
                        store.x("UPDATE reader_progress SET read_upto = ?, updated_sim = ? WHERE reader_uid = ? AND "
                                "publication_uid = ?", (new_upto, t, r_uid, p["uid"]))
        # comentários: orçamento por avanço; o que passar do limite NÃO é inventado nem enfileirado
        job_candidates.sort(key=lambda c: c[0])
        from .generation import schedule_job
        for _prio, rd, p, due in job_candidates:
            if rep.jobs >= budget:
                rep.jobs_skipped += 1
                continue
            if schedule_job(store, "comentario", rd["uid"], p["uid"], _version_of(store, rd["uid"], p["uid"]), due):
                rep.jobs += 1
        rep.jobs += _schedule_replies_to_author(store, rng, sim0, sim1, max(0, budget - rep.jobs)) if text_on else 0
        store.set_sim_time(sim1)
        store.log(sim1, "avanco", None, None, f"{hours:g} h · " + rep.summary())
    return rep


def _version_of(store: CommunityStore, reader_uid: str, pub_uid: str) -> str:
    return str(store.val("SELECT version_uid FROM reader_progress WHERE reader_uid = ? AND publication_uid = ?",
                         (reader_uid, pub_uid)))


def _reaction_kind(rng: random.Random, tr: dict[str, int]) -> str:
    weights = {"curtir": 40, "emocionado": tr.get("emocao", 50), "interessante": (tr.get("misterio", 50) +
                                                                                  tr.get("curiosidade", 50)) / 2,
               "divertido": tr.get("humor", 50) / 2}
    total = sum(weights.values())
    x = rng.random() * total
    for k, w in weights.items():
        x -= w
        if x <= 0:
            return k
    return "curtir"


def _schedule_replies_to_author(store: CommunityStore, rng: random.Random, sim0: float, sim1: float, budget: int) -> int:
    """Comentários do autor sem resposta: leitores que leram aquele trecho podem responder (ou não)."""
    from .generation import schedule_job
    n = 0
    for c in store.q("SELECT * FROM comments WHERE author_kind = 'autor' AND status = 'visivel' AND sim_time <= ? AND "
                     "NOT EXISTS (SELECT 1 FROM comments r WHERE r.parent_uid = comments.uid) ORDER BY sim_time", (sim1,)):
        if n >= budget:
            break
        eligible = knowers(store, c["publication_uid"], c["version_uid"], c["anchor_block"])
        eligible = [r for r in eligible if r["tier"] in ("A", "B")]
        rng.shuffle(eligible)
        for rd in eligible[:2]:
            if n >= budget:
                break
            if rng.random() < 0.35 + rd["traits"].get("sociabilidade", 50) / 200:
                if schedule_job(store, "resposta", rd["uid"], c["publication_uid"], c["version_uid"],
                                sim0 + rng.uniform(0.2, 0.9) * (sim1 - sim0), parent_uid=c["uid"]):
                    n += 1
    return n


def knowers(store: CommunityStore, pub_uid: str, version_uid: str, block_uid: str | None) -> list[dict[str, Any]]:
    """Leitores que leram aquele trecho daquela edição (ou a publicação inteira, se não houver trecho)."""
    pos = None
    if block_uid:
        b = store.one("SELECT position FROM public_blocks WHERE version_uid = ? AND uid = ?", (version_uid, block_uid))
        pos = b["position"] if b else None
    rows = store.q("SELECT r.* FROM readers r JOIN reader_progress rp ON rp.reader_uid = r.uid WHERE "
                   "rp.publication_uid = ? AND rp.version_uid = ? AND r.active = 1 AND "
                   "(rp.status = 'concluido' OR rp.read_upto > ?)", (pub_uid, version_uid, -1 if pos is None else pos))
    return [decode(r) for r in rows]


def reader_stats(store: CommunityStore, pub_uid: str) -> dict[str, int]:
    """Números de uma publicação, sempre calculados a partir dos registros (nada inventado)."""
    def c(sql: str) -> int:
        return int(store.val(sql, (pub_uid,), 0))
    return {
        "lendo": c("SELECT COUNT(*) FROM reader_progress WHERE publication_uid = ? AND status = 'lendo'"),
        "concluiram": c("SELECT COUNT(*) FROM reader_progress WHERE publication_uid = ? AND status = 'concluido'"),
        "abandonaram": c("SELECT COUNT(*) FROM reader_progress WHERE publication_uid = ? AND status = 'abandonado'"),
        "comentarios": c("SELECT COUNT(*) FROM comments WHERE publication_uid = ? AND status = 'visivel'"),
        "reacoes": c("SELECT COUNT(*) FROM reactions WHERE target_uid = ?"),
    }


def reaction_counts(store: CommunityStore, target_uid: str) -> dict[str, int]:
    return {r[0]: int(r[1]) for r in store.q("SELECT kind, COUNT(*) FROM reactions WHERE target_uid = ? GROUP BY kind",
                                             (target_uid,))}


def set_setting(store: CommunityStore, key: str, value: Any) -> None:
    store.set_meta(key, value if not isinstance(value, (dict, list)) else json.dumps(value))
