"""Entrevistas com o autor e fã-clubes.

Entrevista: o autor abre a sessão (temas permitidos/proibidos, limite de spoiler), leitores que leram enviam
perguntas (texto gerado com orçamento), o autor responde em ordem livre, pula ou marca “não vou revelar”. Respostas
nascem privadas e só viram públicas quando o autor publica — aí entram no fio de discussão da entrevista e na memória
de quem perguntou. Declaração do autor não vira fato canônico por si só.

Fã-clube: surge quando vários leitores mostraram o mesmo interesse persistente numa obra (reações, teorias ou petição
com apoio); adesão e saída são decisões dos perfis. Nunca é criado vazio.
"""
from __future__ import annotations

import math
import random
from typing import Any

from . import forum
from .population import decode
from .store import CommunityStore, now_iso

ANSWER_KINDS = {"declaracao": "Declaração do autor", "processo": "Bastidores do processo", "hipotese": "Hipótese",
                "nao_revelar": "Não vou revelar"}
Q_STATUS = {"pendente": "Aguardando", "respondida": "Respondida", "pulada": "Pulada", "nao_revelar": "Não revelada"}


def create_interview(store: CommunityStore, work_uid: str, title: str, *, publication_uid: str | None = None,
                     allowed: str = "", forbidden: str = "", max_questions: int = 5) -> str:
    title = title.strip()
    if not title:
        raise ValueError("a entrevista precisa de um título")
    t = store.sim_time()
    uid = store.new_uid()
    with store.tx():
        store.x("INSERT INTO interviews (uid, work_uid, publication_uid, title, allowed, forbidden, max_questions, "
                "created_sim, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, work_uid, publication_uid, title, allowed.strip(), forbidden.strip(), max(1, int(max_questions)),
                 t, now_iso()))
        store.log(t, "entrevista", None, uid, title)
    return uid


def get(store: CommunityStore, uid: str) -> dict[str, Any] | None:
    r = store.one("SELECT * FROM interviews WHERE uid = ?", (uid,))
    if not r:
        return None
    d = dict(r)
    d["questions"] = [dict(q) for q in store.q(
        "SELECT q.*, r.handle, a.text AS answer, a.kind AS answer_kind, a.public FROM interview_questions q JOIN "
        "readers r ON r.uid = q.reader_uid LEFT JOIN interview_answers a ON a.question_uid = q.uid WHERE "
        "q.interview_uid = ? ORDER BY q.sim_time", (uid,))]
    return d


def listing(store: CommunityStore) -> list[dict[str, Any]]:
    return [get(store, r[0]) for r in store.q("SELECT uid FROM interviews ORDER BY created_sim DESC")]


def add_question(store: CommunityStore, uid: str, reader_uid: str, text: str, *, generator: str = "modelo",
                 model: str = "", job_uid: str | None = None, sim: float | None = None) -> str | None:
    iv = store.one("SELECT * FROM interviews WHERE uid = ?", (uid,))
    if not iv or iv["status"] != "aberta":
        raise ValueError("entrevista fechada para perguntas")
    if store.val("SELECT COUNT(*) FROM interview_questions WHERE interview_uid = ?", (uid,), 0) >= iv["max_questions"]:
        raise ValueError("a entrevista já tem todas as perguntas")
    qid = store.new_uid()
    cur = store.x("INSERT OR IGNORE INTO interview_questions (uid, interview_uid, reader_uid, text, sim_time, generator, "
                  "model, job_uid) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                  (qid, uid, reader_uid, text.strip(), store.sim_time() if sim is None else sim, generator, model, job_uid))
    return qid if cur.rowcount else None


def answer(store: CommunityStore, question_uid: str, text: str, kind: str = "declaracao") -> None:
    """Resposta privada (rascunho). Pular = kind 'pulada'; não revelar = kind 'nao_revelar'."""
    if kind == "pulada":
        store.x("UPDATE interview_questions SET status = 'pulada' WHERE uid = ?", (question_uid,))
        return
    if kind not in ANSWER_KINDS:
        raise ValueError("tipo de resposta inválido")
    with store.tx():
        store.x("INSERT INTO interview_answers (uid, question_uid, text, kind, public, sim_time) VALUES (?, ?, ?, ?, 0, ?) "
                "ON CONFLICT(question_uid) DO UPDATE SET text = excluded.text, kind = excluded.kind",
                (store.new_uid(), question_uid, text.strip(), kind, store.sim_time()))
        store.x("UPDATE interview_questions SET status = ? WHERE uid = ?",
                ("nao_revelar" if kind == "nao_revelar" else "respondida", question_uid))


def publish(store: CommunityStore, uid: str) -> int:
    """Publica só as respostas escritas. Cria/usa o fio da entrevista e avisa quem perguntou (memória)."""
    iv = get(store, uid)
    if not iv:
        raise ValueError("entrevista inexistente")
    t = store.sim_time()
    n = 0
    with store.tx():
        th = iv["thread_uid"] or forum.create_thread(store, iv["work_uid"], f"Entrevista: {iv['title']}",
                                                     "Perguntas dos leitores e respostas do autor.",
                                                     category="anuncios", publication_uid=iv["publication_uid"],
                                                     origin_kind="entrevista", origin_uid=uid, sim=t)
        store.x("UPDATE interviews SET thread_uid = ?, status = 'publicada' WHERE uid = ?", (th, uid))
        for q in iv["questions"]:
            if q["answer"] is None or q["public"]:
                continue
            label = ANSWER_KINDS.get(q["answer_kind"], "")
            forum.add_post(store, th, f"@{q['handle']} perguntou: {q['text']}\n[{label}] {q['answer']}", sim=t)
            store.x("UPDATE interview_answers SET public = 1, published_sim = ? WHERE question_uid = ?", (t, q["uid"]))
            store.x("INSERT INTO reader_memories (reader_uid, kind, text, source_uid, importance, sim_time, created_at) "
                    "VALUES (?, 'entrevista', ?, ?, 0.8, ?, ?)", (q["reader_uid"], f"O autor respondeu minha pergunta "
                                                                  f"“{q['text']}” ({label}): {q['answer'][:200]}",
                                                                  q["uid"], t, now_iso()))
            n += 1
        store.log(t, "entrevista_publicada", None, uid, f"{n} respostas")
    return n


def schedule_questions(store: CommunityStore, rng: random.Random, sim0: float, sim1: float, budget: int) -> int:
    from .generation import schedule_job
    n = 0
    for iv in store.q("SELECT * FROM interviews WHERE status = 'aberta'"):
        have = store.val("SELECT COUNT(*) FROM interview_questions WHERE interview_uid = ?", (iv["uid"],), 0)
        queued = store.val("SELECT COUNT(*) FROM generation_jobs WHERE kind = 'pergunta' AND parent_uid = ? AND "
                           "status IN ('pendente', 'executando')", (iv["uid"],), 0)
        room = iv["max_questions"] - have - queued
        if room <= 0:
            continue
        if iv["publication_uid"]:
            rows = store.q("SELECT rp.reader_uid, rp.publication_uid, rp.version_uid FROM reader_progress rp JOIN readers "
                           "r ON r.uid = rp.reader_uid WHERE rp.publication_uid = ? AND rp.status = 'concluido' AND "
                           "r.tier IN ('A', 'B') ORDER BY rp.reader_uid", (iv["publication_uid"],))
        else:
            rows = store.q("SELECT rp.reader_uid, rp.publication_uid, rp.version_uid FROM reader_progress rp JOIN "
                           "publications p ON p.uid = rp.publication_uid JOIN readers r ON r.uid = rp.reader_uid WHERE "
                           "p.work_uid = ? AND rp.status = 'concluido' AND r.tier IN ('A', 'B') ORDER BY rp.reader_uid",
                           (iv["work_uid"],))
        asked = {r[0] for r in store.q("SELECT reader_uid FROM interview_questions WHERE interview_uid = ?", (iv["uid"],))}
        cands = [r for r in rows if r[0] not in asked]
        rng.shuffle(cands)
        for r in cands[:room]:
            if n >= budget:
                return n
            if schedule_job(store, "pergunta", r[0], r[1], r[2], sim0 + rng.uniform(0.1, 1.0) * (sim1 - sim0),
                            parent_uid=iv["uid"]):
                n += 1
    return n


# ---- fã-clubes --------------------------------------------------------------------------------
GROUP_NAMES = ["Guardiões de {w}", "Clube de leitura de {w}", "Teóricos de {w}", "Amigos de {w}", "Arquivo de {w}"]


def groups(store: CommunityStore) -> list[dict[str, Any]]:
    return [dict(r) | {"members": store.val("SELECT COUNT(*) FROM group_members WHERE group_uid = ? AND left_sim IS NULL",
                                            (r["uid"],), 0)}
            for r in store.q("SELECT * FROM groups ORDER BY created_sim")]


def members(store: CommunityStore, group_uid: str) -> list[dict[str, Any]]:
    return [dict(r) for r in store.q("SELECT m.*, r.handle FROM group_members m JOIN readers r ON r.uid = m.reader_uid "
                                     "WHERE m.group_uid = ? ORDER BY m.joined_sim", (group_uid,))]


def group_step(store: CommunityStore, rng: random.Random, sim0: float, sim1: float) -> int:
    """Forma um clube quando há interesse persistente (≥5 leitores engajados na mesma obra) e deixa entrar/sair."""
    hours = (sim1 - sim0) / 3600
    changes = 0
    for w in store.q("SELECT uid, title FROM works_public"):
        engaged = [r[0] for r in store.q(
            "SELECT x.reader_uid FROM (SELECT reader_uid FROM reactions re JOIN publications p ON p.uid = re.target_uid "
            "WHERE p.work_uid = ?1 AND re.kind IN ('emocionado', 'interessante') UNION ALL SELECT creator_uid FROM theories "
            "WHERE work_uid = ?1 AND creator_uid IS NOT NULL UNION ALL SELECT s.reader_uid FROM petition_signatures s JOIN "
            "petitions pt ON pt.uid = s.petition_uid WHERE pt.work_uid = ?1 UNION ALL SELECT c.reader_uid FROM comments c "
            "JOIN publications p ON p.uid = c.publication_uid WHERE p.work_uid = ?1 AND c.reader_uid IS NOT NULL) x "
            "GROUP BY x.reader_uid HAVING COUNT(*) >= 2 ORDER BY x.reader_uid", (w["uid"],))]
        existing = store.one("SELECT * FROM groups WHERE work_uid = ? AND status = 'ativo'", (w["uid"],))
        if existing is None:
            if len(engaged) < 5 or rng.random() >= min(0.5, 0.1 * hours / 24 + 0.05):
                continue
            readers = [decode(r) for r in store.q("SELECT * FROM readers WHERE uid IN (%s)" % ",".join("?" * len(engaged)),
                                                  engaged)]
            founder = max(readers, key=lambda r: (r["traits"].get("sociabilidade", 0), r["uid"]))
            gid = store.new_uid()
            t = sim0 + rng.random() * (sim1 - sim0)
            name = rng.choice(GROUP_NAMES).format(w=w["title"])
            store.x("INSERT INTO groups (uid, work_uid, name, description, focus, founder_uid, origin_kind, created_sim, "
                    "created_at) VALUES (?, ?, ?, ?, 'obra', ?, 'interesse', ?, ?)",
                    (gid, w["uid"], name, f"Leitores que acompanham “{w['title']}” de perto.", founder["uid"], t,
                     now_iso()))
            store.x("INSERT INTO group_members (group_uid, reader_uid, role, joined_sim) VALUES (?, ?, 'fundador', ?)",
                    (gid, founder["uid"], t))
            store.log(t, "grupo", founder["uid"], gid, name)
            changes += 1
            continue
        inside = {r[0] for r in store.q("SELECT reader_uid FROM group_members WHERE group_uid = ? AND left_sim IS NULL",
                                        (existing["uid"],))}
        for u in engaged:
            if u in inside:
                continue
            r = store.one("SELECT * FROM readers WHERE uid = ?", (u,))
            soc = decode(r)["traits"].get("sociabilidade", 50) if r else 0
            if rng.random() < 1 - math.exp(-(hours / 24) * soc / 120):
                t = sim0 + rng.random() * (sim1 - sim0)
                store.x("INSERT INTO group_members (group_uid, reader_uid, joined_sim) VALUES (?, ?, ?) ON CONFLICT"
                        "(group_uid, reader_uid) DO UPDATE SET left_sim = NULL, joined_sim = excluded.joined_sim",
                        (existing["uid"], u, t))
                store.log(t, "entrou_grupo", u, existing["uid"], existing["name"])
                changes += 1
        changes += update_leaders(store, dict(existing), sim1)
    return changes


ROLES = {"fundador": "fundador(a)", "lider": "líder", "membro": "membro"}


def leader_slots(n_members: int) -> int:
    """Clubes pequenos não precisam de líderes além de quem fundou; depois, um a cada 12 membros (até 3)."""
    return 0 if n_members < 6 else min(3, 1 + n_members // 12)


def update_leaders(store: CommunityStore, g: dict, t: float) -> int:
    """Líderes são os membros com mais reputação na obra do clube (contada nos registros). Quem já lidera só sai se
    cair para fora da folga (evita troca a cada avanço). Mudanças ficam no histórico."""
    from .reputation import scores
    active = [r[0] for r in store.q("SELECT reader_uid FROM group_members WHERE group_uid = ? AND left_sim IS NULL AND "
                                    "role != 'fundador' ORDER BY reader_uid", (g["uid"],))]
    n_all = len(active) + (1 if g.get("founder_uid") else 0)
    slots = leader_slots(n_all)
    rep = scores(store, g["work_uid"]) if active else {}
    ranked = sorted((u for u in active if rep.get(u, 0) > 0), key=lambda u: (-rep[u], u))
    current = {r[0] for r in store.q("SELECT reader_uid FROM group_members WHERE group_uid = ? AND role = 'lider' AND "
                                     "left_sim IS NULL", (g["uid"],))}
    keep = {u for u in current if u in ranked[:slots + 1]}
    new = list(keep)
    for u in ranked:
        if len(new) >= slots:
            break
        if u not in new:
            new.append(u)
    new_set = set(new[:slots]) if slots else set()
    changes = 0
    for u in current - new_set:
        store.x("UPDATE group_members SET role = 'membro' WHERE group_uid = ? AND reader_uid = ?", (g["uid"], u))
        store.log(t, "deixou_lideranca", u, g["uid"], g["name"])
        changes += 1
    for u in new_set - current:
        store.x("UPDATE group_members SET role = 'lider' WHERE group_uid = ? AND reader_uid = ?", (g["uid"], u))
        store.log(t, "lideranca", u, g["uid"], f"{g['name']} · reputação {rep.get(u, 0):.0f} na obra")
        changes += 1
    # quem saiu do clube deixa de liderar
    store.x("UPDATE group_members SET role = 'membro' WHERE group_uid = ? AND role = 'lider' AND left_sim IS NOT NULL",
            (g["uid"],))
    return changes
