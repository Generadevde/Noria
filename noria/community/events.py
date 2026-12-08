"""Eventos, premiações e rankings da comunidade.

* **Eventos** são criados pelo autor, com começo e fim no relógio da comunidade. Leitores que acompanham a obra
  decidem entrar (sociabilidade e interesse). Efeitos são concretos e registrados: maratona acelera a leitura dos
  participantes; semana de teorias e concursos agendam textos (com IA local, dentro do orçamento); sessão de
  perguntas abre uma entrevista. Concurso termina numa premiação. Semana de releitura abre uma leitura coletiva de
  releitura e registra quem volta aos capítulos antigos; retrospectiva e aniversário abrem um tópico com números
  contados nos registros; lançamento e aniversário fazem mais leitores descobrirem a obra (com a origem registrada).
* **Premiações** têm categorias com indicados tirados dos registros (capítulos, teorias, criações, comentários,
  verbetes); cada leitor vota uma vez por categoria e só entre o que conhece. Resultado não obriga nada.
* **Rankings** são calculados dos registros por período, com histórico diário para mostrar subidas e descidas.
"""
from __future__ import annotations

import json
import math
import random
from typing import Any

from .store import CommunityStore, now_iso

DAY = 86400.0
EVENT_KINDS: dict[str, dict[str, Any]] = {
    "maratona": {"label": "Maratona de leitura", "icon": "book-open",
                 "effect": "Participantes leem mais rápido durante o evento.",
                 "arch": ("casual", "fa_entusiasmado", "veterano", "leitor_prosa", "emocional")},
    "semana_teorias": {"label": "Semana de teorias", "icon": "lightbulb",
                       "effect": "Leitores de mistério participantes propõem teorias (com IA local).",
                       "arch": ("teorico", "leitor_misterio", "arquivista", "cetico")},
    "concurso": {"label": "Concurso de criações", "icon": "trophy",
                 "effect": "Participantes criam no tipo escolhido; no fim, uma premiação escolhe as favoritas.",
                 "arch": ("humorista", "emocional", "worldbuilder", "resenhista", "fa_entusiasmado")},
    "perguntas": {"label": "Sessão de perguntas", "icon": "mic",
                  "effect": "Abre uma entrevista: participantes mandam perguntas; você responde quando quiser.",
                  "arch": ("teorico", "critico", "veterano", "fa_entusiasmado")},
    "releitura": {"label": "Semana de releitura", "icon": "rotate-ccw",
                  "effect": "Quem já terminou volta aos capítulos antigos: abre uma leitura coletiva de releitura, as "
                            "releituras ficam registradas e, com a IA local, surgem comentários sobre pistas antigas.",
                  "arch": ("arquivista", "veterano", "teorico", "leitor_misterio", "historiador")},
    "retrospectiva": {"label": "Retrospectiva", "icon": "history",
                      "effect": "Abre um tópico com o que aconteceu desde o primeiro capítulo, contado nos registros "
                                "(mais lidos, teorias, petições, criações, prêmios); participantes relembram.",
                      "arch": ("veterano", "arquivista", "historiador", "fa_entusiasmado", "emocional")},
    "aniversario": {"label": "Aniversário da obra", "icon": "sparkles",
                    "effect": "Comemora o tempo desde o primeiro capítulo: abre um tópico de comemoração e mais leitores "
                              "ficam sabendo da obra (cada descoberta fica registrada com a origem).",
                    "arch": ("fa_entusiasmado", "casual", "emocional", "veterano")},
    "lancamento": {"label": "Lançamento", "icon": "megaphone",
                   "effect": "Divulga um capítulo: mais leitores descobrem a obra durante o evento e quem participa "
                             "lê mais depressa (descobertas e leituras do capítulo lançado ficam registradas).",
                   "arch": ("casual", "fa_entusiasmado", "leitor_acao", "leitor_prosa", "leitor_romance")},
}
DISCOVERY = {"lancamento": 2.5, "aniversario": 1.6}  # multiplicador da chance de descobrir a obra
NEEDS_WORK = {"releitura", "retrospectiva", "aniversario", "lancamento"}
STATUSES = {"agendado": "Agendado", "ativo": "Acontecendo", "encerrado": "Encerrado", "cancelado": "Cancelado"}
RANKINGS = {"capitulos": "Capítulos", "teorias": "Teorias", "peticoes": "Petições", "criacoes": "Criações",
            "comentarios": "Comentários", "leitores": "Leitores mais ativos", "powerscaling": "Power Scaling"}
PERIODS = {"7": "7 dias", "30": "30 dias", "tudo": "Desde o início"}


def _followers(store: CommunityStore, work_uid: str | None) -> list[str]:
    if work_uid:
        return [r[0] for r in store.q("SELECT a_uid FROM social_edges WHERE kind = 'segue_obra' AND b_uid = ? "
                                      "ORDER BY a_uid", (work_uid,))]
    return [r[0] for r in store.q("SELECT DISTINCT a_uid FROM social_edges WHERE kind = 'segue_obra' ORDER BY a_uid")]


# ---- eventos ----------------------------------------------------------------------------------------------
def create_event(store: CommunityStore, work_uid: str | None, kind: str, title: str, description: str = "", *,
                 starts_in_days: float = 0, days: float = 3, creation_kind: str | None = None,
                 publication_uid: str | None = None) -> str:
    if kind not in EVENT_KINDS:
        raise ValueError("tipo de evento desconhecido")
    if kind in NEEDS_WORK and not work_uid:
        raise ValueError("escolha a obra do evento")
    if kind in ("releitura", "retrospectiva", "aniversario", "lancamento") and not store.val(
            "SELECT 1 FROM publications WHERE work_uid = ? AND status = 'publicada'", (work_uid,)):
        raise ValueError("esta obra ainda não tem capítulos publicados")
    if kind == "lancamento":
        publication_uid = publication_uid or store.val(
            "SELECT uid FROM publications WHERE work_uid = ? AND status = 'publicada' ORDER BY ordinal DESC LIMIT 1",
            (work_uid,))
        if not store.val("SELECT 1 FROM publications WHERE uid = ? AND work_uid = ?", (publication_uid, work_uid)):
            raise ValueError("escolha o capítulo lançado")
    title = title.strip() or EVENT_KINDS[kind]["label"]
    if days <= 0 or days > 60:
        raise ValueError("a duração precisa ficar entre algumas horas e 60 dias")
    if kind == "concurso":
        from .culture import CREATION_TYPES
        if creation_kind not in CREATION_TYPES or creation_kind == "misterio":
            raise ValueError("escolha o tipo de criação do concurso")
    now = store.sim_time()
    uid = store.new_uid()
    start = now + max(0.0, starts_in_days) * DAY
    store.x("INSERT INTO events (uid, work_uid, kind, title, description, creation_kind, start_sim, end_sim, status, "
            "created_sim, created_at, publication_uid) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'agendado', ?, ?, ?)",
            (uid, work_uid, kind, title, description.strip(), creation_kind, start, start + days * DAY, now, now_iso(),
             publication_uid if kind == "lancamento" else None))
    store.log(now, "evento", None, uid, title)
    return uid


def cancel_event(store: CommunityStore, uid: str) -> None:
    store.x("UPDATE events SET status = 'cancelado' WHERE uid = ? AND status IN ('agendado', 'ativo')", (uid,))


def event(store: CommunityStore, uid: str) -> dict | None:
    r = store.one("SELECT * FROM events WHERE uid = ?", (uid,))
    if not r:
        return None
    d = dict(r)
    d["participants"] = int(store.val("SELECT COUNT(*) FROM event_participants WHERE event_uid = ?", (uid,), 0))
    return d


def events(store: CommunityStore, work_uid: str | None = None) -> list[dict]:
    sql = "SELECT uid FROM events" + (" WHERE work_uid = ?" if work_uid else "") + \
        " ORDER BY CASE status WHEN 'ativo' THEN 0 WHEN 'agendado' THEN 1 ELSE 2 END, start_sim DESC"
    return [event(store, r[0]) for r in store.q(sql, (work_uid,) if work_uid else ())]


def reading_boost(store: CommunityStore, sim0: float, sim1: float) -> dict[str, float]:
    """Fator de leitura por leitor nas maratonas ativas no intervalo (proporcional à sobreposição)."""
    out: dict[str, float] = {}
    span = max(1.0, sim1 - sim0)
    for e in store.q("SELECT uid, kind, start_sim, end_sim FROM events WHERE kind IN ('maratona', 'lancamento') AND "
                     "status IN ('agendado', 'ativo') AND start_sim < ? AND end_sim > ?", (sim1, sim0)):
        overlap = (min(sim1, e["end_sim"]) - max(sim0, e["start_sim"])) / span
        gain = 0.6 if e["kind"] == "maratona" else 0.35
        for (u,) in store.q("SELECT reader_uid FROM event_participants WHERE event_uid = ?", (e["uid"],)):
            out[u] = max(out.get(u, 1.0), 1.0 + gain * max(0.0, min(1.0, overlap)))
    return out


def discovery_boost(store: CommunityStore, sim0: float, sim1: float) -> dict[str, tuple[float, str]]:
    """Lançamentos e aniversários ativos: por obra, (multiplicador da chance de descoberta, evento de origem)."""
    out: dict[str, tuple[float, str]] = {}
    span = max(1.0, sim1 - sim0)
    for e in store.q("SELECT uid, kind, work_uid, start_sim, end_sim FROM events WHERE kind IN ('lancamento', "
                     "'aniversario') AND status IN ('agendado', 'ativo') AND start_sim < ? AND end_sim > ? AND work_uid "
                     "IS NOT NULL", (sim1, sim0)):
        overlap = max(0.0, min(1.0, (min(sim1, e["end_sim"]) - max(sim0, e["start_sim"])) / span))
        f = 1.0 + (DISCOVERY[e["kind"]] - 1.0) * overlap
        if f > out.get(e["work_uid"], (1.0, ""))[0]:
            out[e["work_uid"]] = (f, e["uid"])
    return out


def event_step(store: CommunityStore, rng: random.Random, sim0: float, sim1: float, budget: int) -> dict[str, int]:
    """Começa, encerra e movimenta eventos. Devolve contagens (entradas, textos agendados, premiações abertas)."""
    from .generation import schedule_job
    from .population import decode
    res = {"joined": 0, "jobs": 0, "awards": 0}
    hours = (sim1 - sim0) / 3600
    for e in store.q("SELECT * FROM events WHERE status IN ('agendado', 'ativo') ORDER BY start_sim"):
        e = dict(e)
        if e["status"] == "agendado" and e["start_sim"] <= sim1:
            store.x("UPDATE events SET status = 'ativo' WHERE uid = ?", (e["uid"],))
            store.log(e["start_sim"], "evento_comecou", None, e["uid"], e["title"])
            e["status"] = "ativo"
            if e["kind"] == "perguntas" and not e["interview_uid"] and e["work_uid"]:
                from .interviews import create_interview
                iuid = create_interview(store, e["work_uid"], e["title"], max_questions=12)
                store.x("UPDATE events SET interview_uid = ? WHERE uid = ?", (iuid, e["uid"]))
            _on_start(store, e)
        # inscrições: antes e durante o evento, quem acompanha a obra pode entrar
        inside = {r[0] for r in store.q("SELECT reader_uid FROM event_participants WHERE event_uid = ?", (e["uid"],))}
        fit = set(EVENT_KINDS[e["kind"]]["arch"])
        for u in _followers(store, e["work_uid"]):
            if u in inside:
                continue
            r = store.one("SELECT * FROM readers WHERE uid = ? AND active = 1", (u,))
            if not r:
                continue
            d = decode(r)
            rate = d["traits"].get("sociabilidade", 50) / 260 + (0.25 if fit & set(d["archetypes"]) else 0)
            if rng.random() < 1 - math.exp(-(hours / 24) * rate):
                store.x("INSERT OR IGNORE INTO event_participants (event_uid, reader_uid, joined_sim) VALUES (?, ?, ?)",
                        (e["uid"], u, sim0 + rng.random() * (sim1 - sim0)))
                res["joined"] += 1
        active_from, active_to = max(sim0, e["start_sim"]), min(sim1, e["end_sim"])
        if e["status"] == "ativo" and active_to > active_from and e["kind"] == "releitura":
            res["rereads"] = res.get("rereads", 0) + _rereads(store, rng, e, active_from, active_to)
        if e["status"] == "ativo" and active_to > active_from and res["jobs"] < budget:
            res["jobs"] += _event_jobs(store, rng, e, active_from, active_to, budget - res["jobs"], schedule_job)
        if e["status"] == "ativo" and e["end_sim"] <= sim1:
            store.x("UPDATE events SET status = 'encerrado' WHERE uid = ?", (e["uid"],))
            store.log(e["end_sim"], "evento_encerrou", None, e["uid"], e["title"])
            if e["kind"] == "concurso":
                a = _contest_award(store, e)
                if a:
                    res["awards"] += 1
            if e["kind"] == "perguntas" and e["interview_uid"]:
                store.x("UPDATE interviews SET status = 'respondida' WHERE uid = ? AND status = 'aberta'",
                        (e["interview_uid"],))
    return res


def _last_finished(store: CommunityStore, reader_uid: str, work_uid: str | None):
    sql = ("SELECT rp.publication_uid, rp.version_uid FROM reader_progress rp JOIN publications p ON p.uid = "
           "rp.publication_uid WHERE rp.reader_uid = ? AND rp.status = 'concluido'")
    params: list[Any] = [reader_uid]
    if work_uid:
        sql += " AND p.work_uid = ?"
        params.append(work_uid)
    return store.one(sql + " ORDER BY p.ordinal DESC LIMIT 1", params)


def _event_jobs(store, rng, e: dict, t0: float, t1: float, budget: int, schedule_job) -> int:
    from .simulation import setting
    if setting(store, "ia_ativa") != "1":
        return 0
    kind = {"semana_teorias": "teoria", "concurso": f"criacao:{e['creation_kind']}",
            "perguntas": "pergunta", "releitura": "comentario"}.get(e["kind"])
    if not kind:
        return 0
    n = 0
    days = (t1 - t0) / DAY
    parts = [r[0] for r in store.q("SELECT reader_uid FROM event_participants WHERE event_uid = ? AND joined_sim <= ? "
                                   "ORDER BY reader_uid", (e["uid"], t1))]
    rng.shuffle(parts)
    for u in parts:
        if n >= budget or n >= max(1, int(3 * days + 0.999)):
            break
        tier = store.val("SELECT tier FROM readers WHERE uid = ?", (u,))
        if tier not in ("A", "B"):
            continue
        last = _reread_target(store, rng, u, e["work_uid"]) if kind == "comentario" else \
            _last_finished(store, u, e["work_uid"])
        if not last or rng.random() > 0.5:
            continue
        parent = e["interview_uid"] if kind == "pergunta" else None
        if kind == "pergunta" and not parent:
            continue
        if schedule_job(store, kind, u, last[0], last[1], t0 + rng.random() * (t1 - t0), parent_uid=parent,
                        key_suffix=f"evento:{e['uid']}"):
            n += 1
    return n


def _reread_target(store: CommunityStore, rng: random.Random, reader_uid: str, work_uid: str | None):
    """Um capítulo que o leitor JÁ terminou (de preferência antigo): releitura nunca abre o que ele não leu."""
    rows = store.q("SELECT rp.publication_uid, rp.version_uid FROM reader_progress rp JOIN publications p ON p.uid = "
                   "rp.publication_uid WHERE rp.reader_uid = ? AND rp.status = 'concluido' AND p.work_uid = ? "
                   "ORDER BY p.ordinal", (reader_uid, work_uid))
    if not rows:
        return None
    older = rows[:-1] or rows
    return rng.choice(older)


def _rereads(store: CommunityStore, rng: random.Random, e: dict, t0: float, t1: float) -> int:
    """Participantes voltam a um capítulo que já leram (registrado); entram na sessão de releitura."""
    days = (t1 - t0) / DAY
    n = 0
    for (u,) in store.q("SELECT reader_uid FROM event_participants WHERE event_uid = ? AND joined_sim <= ? ORDER BY "
                        "reader_uid", (e["uid"], t1)):
        if rng.random() >= 1 - math.exp(-days * 0.7):
            continue
        target = _reread_target(store, rng, u, e["work_uid"])
        if not target:
            continue
        t = t0 + rng.random() * (t1 - t0)
        store.log(t, "releu", u, target[0], f"evento:{e['uid']}")
        if e.get("session_uid"):
            store.x("INSERT OR IGNORE INTO session_members (session_uid, reader_uid, joined_sim) VALUES (?, ?, ?)",
                    (e["session_uid"], u, t))
        n += 1
    return n


def retrospective_facts(store: CommunityStore, work_uid: str, upto: float | None = None) -> list[str]:
    """Fatos contados nos registros (nada inventado; sem registro, a linha não aparece)."""
    upto = store.sim_time() if upto is None else upto
    w = store.one("SELECT title FROM works_public WHERE uid = ?", (work_uid,))
    pubs = store.q("SELECT uid, title, first_sim FROM publications WHERE work_uid = ? AND status = 'publicada' AND "
                   "first_sim <= ? ORDER BY ordinal", (work_uid, upto))
    out: list[str] = []
    if not w or not pubs:
        return out
    first = min(float(p["first_sim"] or upto) for p in pubs)
    days = max(0, int((upto - first) // DAY))
    out.append(f"{len(pubs)} capítulo(s) publicado(s) em {days} dia(s) de comunidade.")
    fin = store.q("SELECT p.title, COUNT(*) AS n FROM reader_progress rp JOIN publications p ON p.uid = "
                  "rp.publication_uid WHERE p.work_uid = ? AND rp.status = 'concluido' AND rp.finished_sim <= ? GROUP "
                  "BY p.uid ORDER BY n DESC, p.ordinal LIMIT 1", (work_uid, upto))
    total = store.val("SELECT COUNT(*) FROM reader_progress rp JOIN publications p ON p.uid = rp.publication_uid "
                      "WHERE p.work_uid = ? AND rp.status = 'concluido' AND rp.finished_sim <= ?", (work_uid, upto), 0)
    readers = store.val("SELECT COUNT(DISTINCT rp.reader_uid) FROM reader_progress rp JOIN publications p ON p.uid = "
                        "rp.publication_uid WHERE p.work_uid = ? AND rp.status = 'concluido' AND rp.finished_sim <= ?",
                        (work_uid, upto), 0)
    if total:
        out.append(f"{total} leituras concluídas por {readers} leitor(es).")
    if fin:
        out.append(f"Capítulo mais lido: “{fin[0]['title']}” ({fin[0]['n']} leituras).")
    nc = store.val("SELECT COUNT(*) FROM comments c JOIN publications p ON p.uid = c.publication_uid WHERE p.work_uid = ? "
                   "AND c.status = 'visivel' AND c.sim_time <= ?", (work_uid, upto), 0)
    if nc:
        out.append(f"{nc} comentário(s) nos capítulos.")
    th = store.q("SELECT t.title, (SELECT COUNT(*) FROM theory_stances s WHERE s.theory_uid = t.uid AND s.stance = "
                 "'apoia') AS a FROM theories t WHERE t.work_uid = ? AND t.created_sim <= ? ORDER BY a DESC, "
                 "t.created_sim LIMIT 1", (work_uid, upto))
    nt = store.val("SELECT COUNT(*) FROM theories WHERE work_uid = ? AND created_sim <= ?", (work_uid, upto), 0)
    if nt:
        out.append(f"{nt} teoria(s)" + (f"; a mais apoiada: “{th[0]['title']}” ({th[0]['a']} apoios)."
                                        if th and th[0]["a"] else "."))
    met = store.val("SELECT COUNT(*) FROM petitions WHERE work_uid = ? AND status IN ('meta_atingida', 'atendida', "
                    "'respondida') AND created_sim <= ?", (work_uid, upto), 0)
    npet = store.val("SELECT COUNT(*) FROM petitions WHERE work_uid = ? AND created_sim <= ?", (work_uid, upto), 0)
    if npet:
        out.append(f"{npet} petição(ões)" + (f", {met} com a meta atingida (isso nunca obrigou nada)." if met else "."))
    fw = store.q("SELECT f.title, f.kind, (SELECT COUNT(*) FROM reactions r WHERE r.target_uid = f.uid) AS l FROM "
                 "fan_works f WHERE f.work_uid = ? AND f.status = 'visivel' AND f.sim_time <= ? ORDER BY l DESC, "
                 "f.sim_time LIMIT 1", (work_uid, upto))
    nfw = store.val("SELECT COUNT(*) FROM fan_works WHERE work_uid = ? AND status = 'visivel' AND sim_time <= ?",
                    (work_uid, upto), 0)
    if nfw:
        out.append(f"{nfw} criação(ões) de fãs" + (f"; a mais curtida: “{fw[0]['title']}” ({fw[0]['l']} curtidas)."
                                                   if fw and fw[0]["l"] else "."))
    for a in store.q("SELECT uid, title FROM awards WHERE work_uid = ? AND status = 'encerrada' AND closes_sim <= ? "
                     "ORDER BY closes_sim", (work_uid, upto)):
        d = award(store, a["uid"])
        wins = [n["label"] for c in (d or {}).get("categories", []) for n in c["nominees"] if n["id"] in c["winners"]]
        if wins:
            out.append(f"{a['title']}: venceu {', '.join(f'“{x}”' for x in wins[:3])}.")
    ng = store.val("SELECT COUNT(*) FROM groups WHERE work_uid = ? AND created_sim <= ?", (work_uid, upto), 0)
    if ng:
        out.append(f"{ng} fã-clube(s) formado(s).")
    return out


def _on_start(store: CommunityStore, e: dict) -> None:
    """Efeitos de abertura: sessão de releitura ou tópico com números dos registros."""
    from . import forum
    from .culture import create_session
    if e["kind"] == "releitura" and not e.get("session_uid"):
        o = store.one("SELECT MIN(ordinal), MAX(ordinal) FROM publications WHERE work_uid = ? AND status = 'publicada'",
                      (e["work_uid"],))
        if o and o[0] is not None:
            sid = create_session(store, e["work_uid"], e["title"], float(o[0]), float(o[1]), rereading=True)
            store.x("UPDATE events SET session_uid = ? WHERE uid = ?", (sid, e["uid"]))
            e["session_uid"] = sid
    elif e["kind"] in ("retrospectiva", "aniversario") and not e.get("thread_uid"):
        facts = retrospective_facts(store, e["work_uid"], e["start_sim"])
        wt = store.val("SELECT title FROM works_public WHERE uid = ?", (e["work_uid"],), "a obra")
        if e["kind"] == "retrospectiva":
            title = e["title"] if e["title"] != EVENT_KINDS["retrospectiva"]["label"] else f"Retrospectiva de “{wt}”"
            intro = "O que aconteceu até aqui, contado nos registros desta comunidade simulada:"
            outro = "Qual foi o seu momento favorito?"
        else:
            title = e["title"] if e["title"] != EVENT_KINDS["aniversario"]["label"] else f"Aniversário de “{wt}”"
            intro = "Hoje a comunidade comemora a obra. Os números, contados nos registros desta comunidade simulada:"
            outro = "Obrigado a quem acompanha desde o começo — e boas-vindas a quem está chegando."
        body = "\n".join([intro, *[f"• {f}" for f in facts], "", outro])
        tid = forum.create_thread(store, e["work_uid"], title, body, category="anuncios", origin_kind="evento",
                                  origin_uid=e["uid"], sim=e["start_sim"])
        store.x("UPDATE events SET thread_uid = ? WHERE uid = ?", (tid, e["uid"]))
        e["thread_uid"] = tid


def participants(store: CommunityStore, uid: str, limit: int = 200) -> list[dict]:
    return [dict(r) for r in store.q("SELECT p.*, r.handle, r.name, r.avatar FROM event_participants p JOIN readers r "
                                     "ON r.uid = p.reader_uid WHERE p.event_uid = ? ORDER BY p.joined_sim LIMIT ?",
                                     (uid, limit))]


def event_results(store: CommunityStore, e: dict) -> dict[str, Any]:
    """O que o evento produziu, contado nos registros (sem inventar)."""
    parts = "SELECT reader_uid FROM event_participants WHERE event_uid = ?"
    a, b = e["start_sim"], min(e["end_sim"], store.sim_time())
    out: dict[str, Any] = {}
    out["finished"] = int(store.val(f"SELECT COUNT(*) FROM reader_progress WHERE reader_uid IN ({parts}) AND "
                                    "finished_sim BETWEEN ? AND ?", (e["uid"], a, b), 0))
    out["theories"] = [dict(r) for r in store.q(f"SELECT uid, title FROM theories WHERE creator_uid IN ({parts}) AND "
                                                "created_sim BETWEEN ? AND ?", (e["uid"], a, b))]
    tag = f"evento:{e['uid']}"
    if e["kind"] == "releitura":
        out["rereads"] = int(store.val("SELECT COUNT(*) FROM activity_log WHERE kind = 'releu' AND detail = ?", (tag,), 0))
        out["rereaders"] = int(store.val("SELECT COUNT(DISTINCT reader_uid) FROM activity_log WHERE kind = 'releu' AND "
                                         "detail = ?", (tag,), 0))
    if e["kind"] in DISCOVERY:
        out["discovered"] = int(store.val("SELECT COUNT(*) FROM activity_log WHERE kind = 'descobriu' AND detail = ?",
                                          (tag,), 0))
    if e["kind"] == "lancamento" and e.get("publication_uid"):
        out["launch_title"] = store.val("SELECT title FROM publications WHERE uid = ?", (e["publication_uid"],), "")
        out["launch_finished"] = int(store.val("SELECT COUNT(*) FROM reader_progress WHERE publication_uid = ? AND "
                                               "finished_sim BETWEEN ? AND ?", (e["publication_uid"], a, b), 0))
    if e.get("thread_uid"):
        out["posts"] = int(store.val("SELECT COUNT(*) FROM posts WHERE thread_uid = ? AND status = 'visivel'",
                                     (e["thread_uid"],), 0))
    if e["creation_kind"]:
        out["entries"] = [dict(r) for r in store.q(
            f"SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = f.reader_uid "
            f"WHERE f.kind = ? AND f.reader_uid IN ({parts}) AND f.sim_time BETWEEN ? AND ? ORDER BY f.sim_time",
            (e["creation_kind"], e["uid"], a, b))]
    return out


# ---- premiações -------------------------------------------------------------------------------------------
def _nominees(store: CommunityStore, key: str, work_uid: str | None, since: float = 0.0) -> list[tuple]:
    """(alvo, rótulo, detalhe, mérito) por categoria, tirados dos registros."""
    w = " AND p.work_uid = ?" if work_uid else ""
    wp = [work_uid] if work_uid else []
    if key == "capitulo":
        rows = store.q("SELECT p.uid, p.title, (SELECT COUNT(*) FROM reader_progress x WHERE x.publication_uid = p.uid "
                       "AND x.status = 'concluido') AS f, (SELECT COUNT(*) FROM comments c WHERE c.publication_uid = "
                       "p.uid) AS c, (SELECT COUNT(*) FROM reactions r WHERE r.target_uid = p.uid) AS r FROM "
                       "publications p WHERE p.status = 'publicada'" + w, wp)
        return [("publicacao", r["uid"], r["title"], f"{r['f']} leram · {r['c']} comentários",
                 r["f"] + 2 * r["c"] + 0.5 * r["r"]) for r in rows]
    if key == "teoria":
        rows = store.q("SELECT t.uid, t.title, (SELECT COUNT(*) FROM theory_stances s WHERE s.theory_uid = t.uid AND "
                       "s.stance = 'apoia') AS a FROM theories t WHERE t.status IN ('aberta', 'em_debate', 'confirmada')"
                       + (" AND t.work_uid = ?" if work_uid else ""), wp)
        return [("teoria", r["uid"], r["title"], f"{r['a']} apoios", float(r["a"])) for r in rows]
    if key == "criacao":
        rows = store.q("SELECT f.uid, f.title, f.kind, (SELECT COUNT(*) FROM reactions r WHERE r.target_uid = f.uid) "
                       "AS l FROM fan_works f WHERE f.status = 'visivel' AND f.kind != 'misterio' AND f.sim_time >= ?"
                       + (" AND f.work_uid = ?" if work_uid else ""), [since] + wp)
        return [("criacao", r["uid"], r["title"], f"{r['kind']} · {r['l']} curtidas", float(r["l"]) + 1) for r in rows]
    if key == "comentario":
        rows = store.q("SELECT c.uid, c.body, r.handle, (SELECT COUNT(*) FROM reactions x WHERE x.target_uid = c.uid) "
                       "AS l FROM comments c JOIN publications p ON p.uid = c.publication_uid JOIN readers r ON r.uid = "
                       "c.reader_uid WHERE c.status = 'visivel' AND c.author_kind = 'leitor'" + w, wp)
        return [("comentario", r["uid"], f"@{r['handle']}: {r['body'][:70]}", f"{r['l']} curtidas", float(r["l"]))
                for r in rows]
    if key == "verbete":
        rows = store.q("SELECT g.uid, g.title, COUNT(w.id) AS n FROM wiki_pages g JOIN wiki_revisions w ON w.page_uid = "
                       "g.uid" + (" WHERE g.work_uid = ?" if work_uid else "") + " GROUP BY g.uid", wp)
        return [("verbete", r["uid"], r["title"], "verbete da Wiki", float(r["n"])) for r in rows]
    return []


AWARD_CATEGORIES = [("capitulo", "Capítulo favorito"), ("teoria", "Melhor teoria"), ("criacao", "Melhor criação de fã"),
                    ("comentario", "Comentário mais marcante"), ("verbete", "Personagem ou elemento favorito (Wiki)")]


def create_award(store: CommunityStore, title: str, work_uid: str | None = None, days: float = 3.0, *,
                 categories: list[tuple[str, str]] | None = None, event_uid: str | None = None,
                 since: float = 0.0, only: list[tuple] | None = None) -> str | None:
    """Abre a votação. Só entram categorias com pelo menos dois indicados reais (até cinco, por mérito)."""
    now = store.sim_time()
    cats = []
    for key, ctitle in categories or AWARD_CATEGORIES:
        noms = only if only is not None and key == "criacao" else _nominees(store, key, work_uid, since)
        noms = sorted(noms, key=lambda n: -n[4])[:5]
        if len(noms) >= 2:
            cats.append((key, ctitle, noms))
    if not cats:
        return None
    uid = store.new_uid()
    with store.tx():
        store.x("INSERT INTO awards (uid, title, work_uid, kind, status, opens_sim, closes_sim, event_uid, created_sim, "
                "created_at) VALUES (?, ?, ?, ?, 'votacao', ?, ?, ?, ?, ?)",
                (uid, title.strip() or "Prêmio dos leitores", work_uid, "concurso" if event_uid else "premio", now,
                 now + days * DAY, event_uid, now, now_iso()))
        for i, (key, ctitle, noms) in enumerate(cats):
            cuid = store.new_uid()
            store.x("INSERT INTO award_categories (uid, award_uid, key, title, position) VALUES (?, ?, ?, ?, ?)",
                    (cuid, uid, key, ctitle, i))
            for kind, target, lab, detail, merit in noms:
                store.x("INSERT INTO award_nominees (category_uid, target_kind, target_uid, label, detail, merit) "
                        "VALUES (?, ?, ?, ?, ?, ?)", (cuid, kind, target, lab, detail, merit))
        store.log(now, "premiacao", None, uid, title)
    return uid


def _contest_award(store: CommunityStore, e: dict) -> str | None:
    entries = event_results(store, e).get("entries", [])
    noms = [("criacao", f["uid"], f["title"], f"por @{f['handle']}", 1.0 + float(store.val(
        "SELECT COUNT(*) FROM reactions WHERE target_uid = ?", (f["uid"],), 0))) for f in entries]
    if len(noms) < 2:
        store.log(e["end_sim"], "evento_sem_premio", None, e["uid"], "menos de duas participações")
        return None
    from .culture import CREATION_TYPES
    label = CREATION_TYPES.get(e["creation_kind"], {}).get("label", "Criação")
    uid = create_award(store, e["title"], e["work_uid"], 2.0,
                       categories=[("criacao", f"{label} favorita do concurso")], event_uid=e["uid"], only=noms)
    if uid:
        store.x("UPDATE events SET award_uid = ? WHERE uid = ?", (uid, e["uid"]))
    return uid


def _knows(store: CommunityStore, reader_uid: str, kind: str, target: str) -> bool:
    if kind == "publicacao":
        return bool(store.val("SELECT 1 FROM reader_progress WHERE reader_uid = ? AND publication_uid = ? AND status = "
                              "'concluido'", (reader_uid, target)))
    if kind == "teoria":
        return bool(store.val("SELECT 1 FROM theory_stances WHERE reader_uid = ? AND theory_uid = ?",
                              (reader_uid, target))) or rand_seen(reader_uid, target)
    if kind == "comentario":
        c = store.one("SELECT publication_uid FROM comments WHERE uid = ?", (target,))
        return bool(c) and bool(store.val("SELECT 1 FROM reader_progress WHERE reader_uid = ? AND publication_uid = ?",
                                          (reader_uid, c[0])))
    return True


def rand_seen(reader_uid: str, target: str) -> bool:
    """Parte de quem acompanha a obra viu a teoria no fórum mesmo sem tomar posição (determinístico)."""
    import zlib
    return (zlib.crc32((reader_uid + target).encode()) & 0xFF) < 90


def award_step(store: CommunityStore, rng: random.Random, sim0: float, sim1: float) -> int:
    from .population import decode
    votes = 0
    for a in store.q("SELECT * FROM awards WHERE status = 'votacao' ORDER BY created_sim"):
        voters = _followers(store, a["work_uid"])
        cats = store.q("SELECT * FROM award_categories WHERE award_uid = ? ORDER BY position", (a["uid"],))
        t1 = min(sim1, a["closes_sim"])
        if t1 > sim0:
            for c in cats:
                noms = [dict(n) for n in store.q("SELECT * FROM award_nominees WHERE category_uid = ?", (c["uid"],))]
                done = {r[0] for r in store.q("SELECT reader_uid FROM award_votes WHERE category_uid = ?",
                                              (c["uid"],))}
                for u in voters:
                    if u in done:
                        continue
                    r = store.one("SELECT * FROM readers WHERE uid = ?", (u,))
                    if not r:
                        continue
                    d = decode(r)
                    p = 1 - math.exp(-((t1 - sim0) / 3600 / 24) * (0.15 + d["traits"].get("sociabilidade", 50) / 200))
                    if rng.random() >= p:
                        continue
                    known = [n for n in noms if _knows(store, u, n["target_kind"], n["target_uid"])]
                    if not known:
                        continue
                    weights = [max(0.1, n["merit"] + 1) * rng.uniform(0.5, 1.5) for n in known]
                    pick = known[max(range(len(known)), key=lambda i: weights[i])]
                    store.x("INSERT OR IGNORE INTO award_votes (category_uid, reader_uid, nominee_id, sim_time) VALUES "
                            "(?, ?, ?, ?)", (c["uid"], u, pick["id"], sim0 + rng.random() * (t1 - sim0)))
                    votes += 1
        if a["closes_sim"] <= sim1:
            store.x("UPDATE awards SET status = 'encerrada' WHERE uid = ?", (a["uid"],))
            store.log(a["closes_sim"], "premiacao_resultado", None, a["uid"], a["title"])
    return votes


def award(store: CommunityStore, uid: str) -> dict | None:
    a = store.one("SELECT * FROM awards WHERE uid = ?", (uid,))
    if not a:
        return None
    d = dict(a)
    d["categories"] = []
    for c in store.q("SELECT * FROM award_categories WHERE award_uid = ? ORDER BY position", (uid,)):
        noms = [dict(n) for n in store.q(
            "SELECT n.*, (SELECT COUNT(*) FROM award_votes v WHERE v.nominee_id = n.id) AS votes FROM award_nominees n "
            "WHERE n.category_uid = ? ORDER BY votes DESC, n.merit DESC", (c["uid"],))]
        total = sum(n["votes"] for n in noms)
        top = noms[0]["votes"] if noms else 0
        winners = [n["id"] for n in noms if n["votes"] == top and top > 0] if d["status"] == "encerrada" else []
        d["categories"].append({"uid": c["uid"], "key": c["key"], "title": c["title"], "nominees": noms,
                                "total": total, "winners": winners})
    return d


def awards(store: CommunityStore) -> list[dict]:
    return [award(store, r[0]) for r in store.q("SELECT uid FROM awards ORDER BY created_sim DESC")]


# ---- rankings ---------------------------------------------------------------------------------------------
def ranking(store: CommunityStore, category: str, period: str = "tudo", work_uid: str | None = None,
            limit: int = 20) -> list[dict]:
    now = store.sim_time()
    since = 0.0 if period == "tudo" else now - float(period) * DAY
    w = " AND p.work_uid = ?" if work_uid else ""
    wp = [work_uid] if work_uid else []
    rows: list[dict] = []
    if category == "capitulos":
        for r in store.q("SELECT p.uid, p.title, (SELECT COUNT(*) FROM reader_progress x WHERE x.publication_uid = "
                         "p.uid AND x.status = 'concluido' AND x.finished_sim >= ?) AS f, (SELECT COUNT(*) FROM comments "
                         "c WHERE c.publication_uid = p.uid AND c.sim_time >= ?) AS c, (SELECT COUNT(*) FROM reactions "
                         "x WHERE x.target_uid = p.uid AND x.sim_time >= ?) AS r FROM publications p WHERE p.status = "
                         "'publicada'" + w, [since, since, since] + wp):
            rows.append({"uid": r["uid"], "label": r["title"], "value": r["f"] + 2 * r["c"] + 0.5 * r["r"],
                         "detail": f"{r['f']} leituras · {r['c']} comentários · {r['r']} reações",
                         "go": ("leitura", r["uid"])})
    elif category == "teorias":
        for r in store.q("SELECT t.uid, t.title, SUM(CASE WHEN s.stance = 'apoia' THEN 1 ELSE 0 END) AS a, COUNT(s.id) "
                         "AS n FROM theories t LEFT JOIN theory_stances s ON s.theory_uid = t.uid AND s.sim_time >= ? "
                         "WHERE 1 = 1" + (" AND t.work_uid = ?" if work_uid else "") + " GROUP BY t.uid",
                         [since] + wp):
            rows.append({"uid": r["uid"], "label": r["title"], "value": float(r["a"] or 0),
                         "detail": f"{r['a'] or 0} apoios · {r['n']} posições", "go": ("teoria", r["uid"])})
    elif category == "peticoes":
        for r in store.q("SELECT p.uid, p.title, COUNT(g.reader_uid) AS n FROM petitions p LEFT JOIN petition_signatures "
                         "g ON g.petition_uid = p.uid AND g.withdrawn_sim IS NULL AND g.signed_sim >= ? WHERE 1 = 1" +
                         (" AND p.work_uid = ?" if work_uid else "") + " GROUP BY p.uid", [since] + wp):
            rows.append({"uid": r["uid"], "label": r["title"], "value": float(r["n"]), "detail": f"{r['n']} assinaturas",
                         "go": ("peticao", r["uid"])})
    elif category == "criacoes":
        for r in store.q("SELECT f.uid, f.title, f.kind, COUNT(x.reader_uid) AS n FROM fan_works f LEFT JOIN reactions x "
                         "ON x.target_uid = f.uid AND x.sim_time >= ? WHERE f.status = 'visivel'" +
                         (" AND f.work_uid = ?" if work_uid else "") + " GROUP BY f.uid", [since] + wp):
            rows.append({"uid": r["uid"], "label": r["title"], "value": float(r["n"]),
                         "detail": f"{r['kind']} · {r['n']} curtidas", "go": ("criacao", r["uid"])})
    elif category == "comentarios":
        for r in store.q("SELECT c.uid, c.body, c.publication_uid, c.version_uid, r.handle, COUNT(x.reader_uid) AS n FROM "
                         "comments c JOIN publications p ON p.uid = c.publication_uid JOIN readers r ON r.uid = "
                         "c.reader_uid LEFT JOIN reactions x ON x.target_uid = c.uid AND x.sim_time >= ? WHERE c.status "
                         "= 'visivel'" + w + " GROUP BY c.uid HAVING n > 0", [since] + wp):
            rows.append({"uid": r["uid"], "label": f"@{r['handle']}: {r['body'][:80]}", "value": float(r["n"]),
                         "detail": f"{r['n']} curtidas", "go": ("leitura", f"{r['publication_uid']}|{r['version_uid']}")})
    elif category == "leitores":
        for r in store.q("SELECT a.reader_uid, r.handle, COUNT(*) AS n FROM activity_log a JOIN readers r ON r.uid = "
                         "a.reader_uid WHERE a.sim_time >= ? AND a.kind NOT IN ('descobriu') GROUP BY a.reader_uid "
                         "ORDER BY n DESC LIMIT 200", (since,)):
            rows.append({"uid": r["reader_uid"], "label": f"@{r['handle']}", "value": float(r["n"]),
                         "detail": f"{r['n']} ações públicas", "go": ("leitor", r["reader_uid"])})
    elif category == "powerscaling":
        tally: dict[str, list[float]] = {}
        for d in store.q("SELECT * FROM debates WHERE kind = 'confronto' AND created_sim >= ?" +
                         (" AND work_uid = ?" if work_uid else ""), [since] + wp):
            v = {k: n for k, n in store.q("SELECT choice, COUNT(*) FROM debate_votes WHERE debate_uid = ? GROUP BY "
                                          "choice", (d["uid"],))}
            tot = v.get("a", 0) + v.get("b", 0)
            if not tot:
                continue
            for side, name in (("a", d["side_a"]), ("b", d["side_b"])):
                t = tally.setdefault(name.strip(), [0.0, 0.0])
                t[0] += v.get(side, 0) / tot
                t[1] += 1
        for name, (score, n) in tally.items():
            rows.append({"uid": name, "label": name, "value": round(100 * score / n, 1),
                         "detail": f"{score / n:.0%} dos votos em {int(n)} confronto(s)", "go": ("powerscaling", None)})
    rows.sort(key=lambda r: (-r["value"], r["label"]))
    rows = [r for r in rows if r["value"] > 0][:limit]
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


def snapshot_rankings(store: CommunityStore) -> None:
    """Guarda as posições do dia (uma vez por dia da simulação) para mostrar subidas e descidas."""
    day = int(store.sim_time() // DAY)
    for cat in RANKINGS:
        rows = ranking(store, cat, "tudo", None, 20)
        store.x("INSERT OR IGNORE INTO ranking_snapshots (category, work_uid, sim_day, data) VALUES (?, '', ?, ?)",
                (cat, day, json.dumps([r["uid"] for r in rows])))


def movements(store: CommunityStore, category: str, rows: list[dict]) -> dict[str, str]:
    """“▲2”, “▼1”, “novo” ou “=” em relação ao último dia guardado antes de hoje."""
    day = int(store.sim_time() // DAY)
    prev = store.val("SELECT data FROM ranking_snapshots WHERE category = ? AND work_uid = '' AND sim_day < ? ORDER BY "
                     "sim_day DESC LIMIT 1", (category, day))
    if not prev:
        return {}
    old = json.loads(prev)
    out = {}
    for r in rows:
        if r["uid"] not in old:
            out[r["uid"]] = "novo"
        else:
            d = old.index(r["uid"]) + 1 - r["rank"]
            out[r["uid"]] = f"▲{d}" if d > 0 else (f"▼{-d}" if d < 0 else "=")
    return out
