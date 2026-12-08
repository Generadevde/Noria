"""Petições dos fãs: pedido coletivo com campanha, assinaturas reais da simulação, revisões e resposta do autor.

Regras (anexo de expansão, seção 03):
- assinatura: no máximo uma por leitor por revisão (UNIQUE); só assina quem conhece o pedido e leu até o limite
  de spoiler; o placar é calculado das assinaturas válidas e nunca passa do número de elegíveis;
- meta atingida não aceita nada nem encerra sozinha; a posição do autor é separada do estado da campanha;
- revisão substancial abre nova revisão e não herda assinaturas; revisão cosmética preserva;
- nada aqui toca no manuscrito. Aceitar um pedido não cria texto nenhum.
"""
from __future__ import annotations

import json
import math
import random
from typing import Any

from . import forum
from .population import decode
from .store import CommunityStore, now_iso

CATEGORIES = {"historia_paralela": "História paralela", "personagem": "Aprofundar personagem",
              "retorno": "Retorno de personagem", "entrevista": "Entrevista", "misterio": "Esclarecer mistério",
              "extra": "Novo extra", "duelo": "Duelo hipotético", "material": "Material complementar",
              "retrospectiva": "Retrospectiva", "mapa": "Mapa público", "outro": "Outro pedido"}
STATUSES = {"rascunho": "Rascunho", "aberta": "Aberta", "meta_atingida": "Meta atingida", "encerrada": "Encerrada",
            "retirada": "Retirada", "arquivada": "Arquivada"}
POSITIONS = {"sem_resposta": "Sem resposta", "recebida": "Recebida", "em_consideracao": "Em consideração",
             "aceita": "Aceita", "aceita_parcialmente": "Aceita parcialmente", "recusada": "Recusada",
             "informativa": "Resposta informativa"}
# que traço puxa a vontade de assinar cada tipo de pedido
CATEGORY_TRAIT = {"historia_paralela": "universo", "personagem": "emocao", "retorno": "emocao",
                  "entrevista": "curiosidade", "misterio": "misterio", "extra": "entusiasmo", "duelo": "batalhas",
                  "material": "universo", "retrospectiva": "memoria", "mapa": "universo", "outro": "curiosidade"}


def suggested_goal(store: CommunityStore, work_uid: str, publication_uid: str | None) -> int:
    """Meta proporcional à comunidade real (nunca 1.000 assinaturas numa comunidade de 50)."""
    n = len(_eligible(store, work_uid, publication_uid))
    return max(3, min(n, int(round(n * 0.25)))) if n else 3


def create(store: CommunityStore, work_uid: str, title: str, request: str, justification: str = "", *,
           category: str = "outro", creator_kind: str = "autor", creator_uid: str | None = None,
           publication_uid: str | None = None, goal: int | None = None, origin_kind: str = "",
           origin_uid: str | None = None, evidence: list | None = None, deadline_days: float | None = None,
           generator: str = "autor", model: str = "", job_uid: str | None = None, sim: float | None = None) -> str:
    title, request = title.strip(), request.strip()
    if not title or not request:
        raise ValueError("a petição precisa de título e de um pedido específico")
    if category not in CATEGORIES:
        category = "outro"
    t = store.sim_time() if sim is None else sim
    uid = store.new_uid()
    goal = goal if goal is not None else suggested_goal(store, work_uid, publication_uid)
    with store.tx():
        th = forum.create_thread(store, work_uid, f"Petição: {title}", request, category="peticoes",
                                 author_kind=creator_kind, reader_uid=creator_uid, publication_uid=publication_uid,
                                 origin_kind="peticao", origin_uid=uid, sim=t)
        store.x("INSERT INTO petitions (uid, work_uid, publication_uid, creator_kind, creator_uid, title, request, "
                "justification, category, goal, status, origin_kind, origin_uid, thread_uid, evidence, created_sim, "
                "deadline_sim, updated_sim, created_at, generator, model, job_uid) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, 'aberta', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, work_uid, publication_uid, creator_kind, creator_uid, title, request, justification, category,
                 goal, origin_kind, origin_uid, th, json.dumps(evidence or []), t,
                 t + deadline_days * 86400 if deadline_days else None, t, now_iso(), generator, model, job_uid))
        store.x("INSERT INTO petition_revisions (petition_uid, revision, title, request, justification, goal, "
                "substantial, note, sim_time, created_at) VALUES (?, 1, ?, ?, ?, ?, 1, 'criação', ?, ?)",
                (uid, title, request, justification, goal, t, now_iso()))
        if origin_kind == "contrapeticao" and origin_uid:
            store.x("INSERT OR IGNORE INTO petition_links (a_uid, b_uid, kind, created_at) VALUES (?, ?, "
                    "'contrapeticao', ?)", (uid, origin_uid, now_iso()))
        if creator_kind == "leitor" and creator_uid:
            store.x("INSERT OR IGNORE INTO petition_signatures (petition_uid, revision, reader_uid, signed_sim, "
                    "discovered_via, reason) VALUES (?, 1, ?, ?, 'criador', 'criou a petição')", (uid, creator_uid, t))
        store.log(t, "peticao", creator_uid, uid, title)
    return uid


def get(store: CommunityStore, uid: str) -> dict[str, Any] | None:
    r = store.one("SELECT * FROM petitions WHERE uid = ?", (uid,))
    if not r:
        return None
    d = dict(r)
    d["signatures"] = count(store, uid)
    d["eligible"] = len(_eligible(store, d["work_uid"], d["publication_uid"]))
    return d


def listing(store: CommunityStore, status: str | None = None, work_uid: str | None = None) -> list[dict[str, Any]]:
    sql, params = "SELECT uid FROM petitions", []
    cond = []
    if status:
        cond.append("status = ?")
        params.append(status)
    if work_uid:
        cond.append("work_uid = ?")
        params.append(work_uid)
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    return [get(store, r[0]) for r in store.q(sql + " ORDER BY updated_sim DESC", params)]


def count(store: CommunityStore, uid: str) -> int:
    rev = store.val("SELECT revision FROM petitions WHERE uid = ?", (uid,), 1)
    return int(store.val("SELECT COUNT(*) FROM petition_signatures WHERE petition_uid = ? AND revision = ? AND "
                         "withdrawn_sim IS NULL", (uid, rev), 0))


def signatures(store: CommunityStore, uid: str, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    rev = store.val("SELECT revision FROM petitions WHERE uid = ?", (uid,), 1)
    return [dict(r) for r in store.q(
        "SELECT s.*, r.handle, r.name FROM petition_signatures s JOIN readers r ON r.uid = s.reader_uid WHERE "
        "s.petition_uid = ? AND s.revision = ? ORDER BY s.signed_sim LIMIT ? OFFSET ?", (uid, rev, limit, offset))]


def _eligible(store: CommunityStore, work_uid: str, publication_uid: str | None) -> list[str]:
    if publication_uid:
        rows = store.q("SELECT rp.reader_uid FROM reader_progress rp JOIN readers r ON r.uid = rp.reader_uid WHERE "
                       "rp.publication_uid = ? AND rp.status = 'concluido' AND r.active = 1", (publication_uid,))
    else:
        rows = store.q("SELECT e.a_uid FROM social_edges e JOIN readers r ON r.uid = e.a_uid WHERE "
                       "e.kind = 'segue_obra' AND e.b_uid = ? AND r.active = 1", (work_uid,))
    return [r[0] for r in rows]


def sign(store: CommunityStore, uid: str, reader_uid: str, via: str, reason: str = "",
         sim: float | None = None) -> bool:
    """Assina se for elegível e a campanha estiver aberta. Repetir (clique duplo, retry) não duplica."""
    p = store.one("SELECT * FROM petitions WHERE uid = ?", (uid,))
    if p is None or p["status"] not in ("aberta", "meta_atingida"):
        return False
    if reader_uid not in set(_eligible(store, p["work_uid"], p["publication_uid"])):
        return False
    t = store.sim_time() if sim is None else sim
    with store.tx():
        cur = store.x("INSERT OR IGNORE INTO petition_signatures (petition_uid, revision, reader_uid, signed_sim, "
                      "discovered_via, reason) VALUES (?, ?, ?, ?, ?, ?)", (uid, p["revision"], reader_uid, t, via, reason))
        if cur.rowcount:
            store.log(t, "assinou", reader_uid, uid, via)
            _check_goal(store, uid, t)
    return cur.rowcount > 0


def withdraw(store: CommunityStore, uid: str, reader_uid: str, sim: float | None = None) -> bool:
    p = store.one("SELECT * FROM petitions WHERE uid = ?", (uid,))
    if p is None or p["status"] not in ("aberta", "meta_atingida"):
        return False
    t = store.sim_time() if sim is None else sim
    with store.tx():
        cur = store.x("UPDATE petition_signatures SET withdrawn_sim = ? WHERE petition_uid = ? AND revision = ? AND "
                      "reader_uid = ? AND withdrawn_sim IS NULL", (t, uid, p["revision"], reader_uid))
        if cur.rowcount:
            store.log(t, "retirou_assinatura", reader_uid, uid, "")
    return cur.rowcount > 0


def _check_goal(store: CommunityStore, uid: str, t: float) -> None:
    p = store.one("SELECT status, goal FROM petitions WHERE uid = ?", (uid,))
    if p and p["status"] == "aberta" and p["goal"] and count(store, uid) >= p["goal"]:
        store.x("UPDATE petitions SET status = 'meta_atingida', updated_sim = ? WHERE uid = ?", (t, uid))
        store.log(t, "meta_atingida", None, uid, "")


def revise(store: CommunityStore, uid: str, *, title: str | None = None, request: str | None = None,
           justification: str | None = None, goal: int | None = None, substantial: bool, note: str = "") -> int:
    """Revisão cosmética mantém as assinaturas; substancial abre nova revisão sem herdar apoio."""
    p = store.one("SELECT * FROM petitions WHERE uid = ?", (uid,))
    if p is None:
        raise ValueError("petição inexistente")
    t = store.sim_time()
    new = {"title": title if title is not None else p["title"], "request": request if request is not None else p["request"],
           "justification": justification if justification is not None else p["justification"],
           "goal": goal if goal is not None else p["goal"]}
    rev = p["revision"] + (1 if substantial else 0)
    with store.tx():
        store.x("UPDATE petitions SET title = ?, request = ?, justification = ?, goal = ?, revision = ?, updated_sim = ?, "
                "status = CASE WHEN ? AND status = 'meta_atingida' THEN 'aberta' ELSE status END WHERE uid = ?",
                (new["title"], new["request"], new["justification"], new["goal"], rev, t, 1 if substantial else 0, uid))
        store.x("INSERT INTO petition_revisions (petition_uid, revision, title, request, justification, goal, substantial, "
                "note, sim_time, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, rev, new["title"], new["request"], new["justification"], new["goal"], 1 if substantial else 0, note,
                 t, now_iso()))
        store.log(t, "peticao_revisada", None, uid, "substancial" if substantial else "cosmética")
    return rev


def set_status(store: CommunityStore, uid: str, status: str) -> None:
    if status not in STATUSES:
        raise ValueError("estado inválido")
    with store.tx():
        store.x("UPDATE petitions SET status = ?, updated_sim = ? WHERE uid = ?", (status, store.sim_time(), uid))
        store.log(store.sim_time(), "peticao_estado", None, uid, status)


def respond(store: CommunityStore, uid: str, position: str, text: str = "", public: bool = True) -> int:
    """Resposta do autor. Não altera a campanha nem o manuscrito; pública vai para o fio de discussão."""
    if position not in POSITIONS:
        raise ValueError("posição inválida")
    p = store.one("SELECT * FROM petitions WHERE uid = ?", (uid,))
    if p is None:
        raise ValueError("petição inexistente")
    t = store.sim_time()
    with store.tx():
        rid = int(store.x("INSERT INTO petition_responses (petition_uid, position, text, public, sim_time, created_at) "
                          "VALUES (?, ?, ?, ?, ?, ?)", (uid, position, text.strip(), 1 if public else 0, t,
                                                        now_iso())).lastrowid)
        if public:
            store.x("UPDATE petitions SET author_position = ?, updated_sim = ? WHERE uid = ?", (position, t, uid))
            if text.strip() and p["thread_uid"]:
                forum.add_post(store, p["thread_uid"], f"[Resposta do autor · {POSITIONS[position]}] {text.strip()}",
                               author_kind="autor", sim=t)
            store.log(t, "autor_respondeu_peticao", None, uid, POSITIONS[position])
    return rid


def responses(store: CommunityStore, uid: str, include_private: bool = True) -> list[dict[str, Any]]:
    sql = "SELECT * FROM petition_responses WHERE petition_uid = ?" + ("" if include_private else " AND public = 1")
    return [dict(r) for r in store.q(sql + " ORDER BY sim_time, id", (uid,))]


def revisions(store: CommunityStore, uid: str) -> list[dict[str, Any]]:
    return [dict(r) for r in store.q("SELECT * FROM petition_revisions WHERE petition_uid = ? ORDER BY id", (uid,))]


def links(store: CommunityStore, uid: str) -> list[dict[str, Any]]:
    return [dict(r) for r in store.q("SELECT * FROM petition_links WHERE a_uid = ? OR b_uid = ?", (uid, uid))]


def campaign_step(store: CommunityStore, rng: random.Random, sim0: float, sim1: float) -> int:
    """Campanha: quem conhece o pedido decide assinar ou não, por preferências e relações (não por moeda)."""
    hours = (sim1 - sim0) / 3600
    signed = 0
    for p in store.q("SELECT * FROM petitions WHERE status IN ('aberta', 'meta_atingida')"):
        if p["deadline_sim"] and p["deadline_sim"] <= sim1:
            store.x("UPDATE petitions SET status = 'encerrada', updated_sim = ? WHERE uid = ?", (p["deadline_sim"], p["uid"]))
            store.log(p["deadline_sim"], "peticao_encerrada", None, p["uid"], "prazo")
            continue
        elig = set(_eligible(store, p["work_uid"], p["publication_uid"]))
        already = {r[0] for r in store.q("SELECT reader_uid FROM petition_signatures WHERE petition_uid = ? AND "
                                         "revision = ?", (p["uid"], p["revision"]))}
        supporters = len(already)
        friends = set()
        if p["creator_uid"]:
            friends = {r[0] for r in store.q("SELECT a_uid FROM social_edges WHERE b_uid = ? AND kind = 'conversou' UNION "
                                             "SELECT b_uid FROM social_edges WHERE a_uid = ? AND kind = 'conversou'",
                                             (p["creator_uid"], p["creator_uid"]))}
        trait = CATEGORY_TRAIT.get(p["category"], "curiosidade")
        for r in store.q("SELECT * FROM readers WHERE active = 1 ORDER BY uid"):
            if r["uid"] not in elig or r["uid"] in already:
                continue
            rd = decode(r)
            friend = rd["uid"] in friends
            # exposição: amigos do organizador veem logo; os demais pelo feed/fio, mais quando há apoio
            p_see = 1 - math.exp(-(hours / 24) * (0.25 + (0.9 if friend else 0) + supporters / 40) *
                                 (0.4 + rd["traits"].get("sociabilidade", 50) / 100))
            if rng.random() >= p_see:
                continue
            tr = rd["traits"]
            want = (tr.get(trait, 50) / 100) * 0.7 + (0.25 if friend else 0) - tr.get("ceticismo", 50) / 400
            if rng.random() < max(0.03, min(0.9, want - 0.15)):
                t = sim0 + rng.random() * (sim1 - sim0)
                via = "conversa com o organizador" if friend else ("fio de discussão" if rng.random() < 0.5 else "feed")
                store.x("INSERT OR IGNORE INTO petition_signatures (petition_uid, revision, reader_uid, signed_sim, "
                        "discovered_via) VALUES (?, ?, ?, ?, ?)", (p["uid"], p["revision"], rd["uid"], t, via))
                store.log(t, "assinou", rd["uid"], p["uid"], via)
                signed += 1
        _check_goal(store, p["uid"], sim1)
    return signed
