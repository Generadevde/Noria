"""Fórum: tópicos e respostas. O autor participa de verdade; leitores respondem por geração com orçamento."""
from __future__ import annotations

import json
from typing import Any

from .store import CommunityStore, now_iso

CATEGORIES = {"capitulos": "Discussão de capítulos", "personagens": "Personagens", "lore": "História e lore",
              "misterios": "Mistérios", "poderes": "Sistemas de poderes", "teorias": "Teorias",
              "criticas": "Críticas e resenhas", "conversa": "Conversa geral", "peticoes": "Petições",
              "anuncios": "Anúncios do autor"}


def create_thread(store: CommunityStore, work_uid: str, title: str, body: str, *, category: str = "conversa",
                  author_kind: str = "autor", reader_uid: str | None = None, publication_uid: str | None = None,
                  origin_kind: str = "", origin_uid: str | None = None, sim: float | None = None) -> str:
    """``publication_uid`` é o limite de spoiler: só quem leu até ali participa do tópico."""
    title, body = title.strip(), body.strip()
    if not title:
        raise ValueError("o tópico precisa de um título")
    if category not in CATEGORIES:
        category = "conversa"
    uid = store.new_uid()
    t = store.sim_time() if sim is None else sim
    with store.tx():
        store.x("INSERT INTO threads (uid, work_uid, publication_uid, title, body, category, author_kind, reader_uid, "
                "origin_kind, origin_uid, created_sim, last_sim, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, work_uid, publication_uid, title, body, category, author_kind, reader_uid, origin_kind,
                 origin_uid, t, t, now_iso()))
        store.log(t, "topico", reader_uid, uid, title)
    return uid


def add_post(store: CommunityStore, thread_uid: str, body: str, *, author_kind: str = "autor",
             reader_uid: str | None = None, parent_uid: str | None = None, generator: str = "autor",
             model: str = "", job_uid: str | None = None, evidence: list | None = None, sim: float | None = None) -> str:
    body = body.strip()
    if not body:
        raise ValueError("mensagem vazia")
    th = store.one("SELECT status FROM threads WHERE uid = ?", (thread_uid,))
    if th is None:
        raise ValueError("tópico inexistente")
    if th["status"] == "arquivado":
        raise ValueError("tópico arquivado")
    uid = store.new_uid()
    t = store.sim_time() if sim is None else sim
    with store.tx():
        store.x("INSERT INTO posts (uid, thread_uid, author_kind, reader_uid, parent_uid, body, evidence, sim_time, "
                "created_at, generator, model, job_uid) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, thread_uid, author_kind, reader_uid, parent_uid, body, json.dumps(evidence or []), t, now_iso(),
                 generator, model, job_uid))
        store.x("UPDATE threads SET last_sim = MAX(last_sim, ?) WHERE uid = ?", (t, thread_uid))
        store.log(t, "postou" if author_kind == "leitor" else "autor_postou", reader_uid, thread_uid, body[:120])
    return uid


def threads(store: CommunityStore, work_uid: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
    sql = ("SELECT t.*, (SELECT COUNT(*) FROM posts p WHERE p.thread_uid = t.uid AND p.status = 'visivel') AS n, "
           "r.handle FROM threads t LEFT JOIN readers r ON r.uid = t.reader_uid")
    params: list[Any] = []
    if work_uid:
        sql += " WHERE t.work_uid = ?"
        params.append(work_uid)
    sql += " ORDER BY CASE t.status WHEN 'fixado' THEN 0 ELSE 1 END, t.last_sim DESC LIMIT ? OFFSET ?"
    return [dict(r) for r in store.q(sql, params + [limit, offset])]


def thread(store: CommunityStore, uid: str) -> dict | None:
    r = store.one("SELECT * FROM threads WHERE uid = ?", (uid,))
    return dict(r) if r else None


def posts(store: CommunityStore, thread_uid: str, limit: int = 200) -> list[dict]:
    return [dict(r) for r in store.q(
        "SELECT p.*, r.handle, r.name, r.avatar, r.tier FROM posts p LEFT JOIN readers r ON r.uid = p.reader_uid "
        "WHERE p.thread_uid = ? ORDER BY p.sim_time LIMIT ?", (thread_uid, limit))]


def set_thread_status(store: CommunityStore, uid: str, status: str) -> None:
    if status not in ("aberto", "fixado", "arquivado"):
        raise ValueError("estado inválido")
    store.x("UPDATE threads SET status = ? WHERE uid = ?", (status, uid))


def eligible_readers(store: CommunityStore, thread_uid: str) -> list[str]:
    """Quem pode participar: segue a obra e leu até o limite de spoiler do tópico."""
    th = thread(store, thread_uid)
    if not th:
        return []
    if th["publication_uid"]:
        rows = store.q("SELECT rp.reader_uid FROM reader_progress rp JOIN readers r ON r.uid = rp.reader_uid WHERE "
                       "rp.publication_uid = ? AND rp.status = 'concluido' AND r.active = 1", (th["publication_uid"],))
    else:
        rows = store.q("SELECT e.a_uid FROM social_edges e JOIN readers r ON r.uid = e.a_uid WHERE e.kind = 'segue_obra' "
                       "AND e.b_uid = ? AND r.active = 1", (th["work_uid"],))
    return [r[0] for r in rows]
