"""Reputação dos leitores: decorre de acontecimentos registrados e varia por contexto (obra e área).

Nada aqui é atributo fixo do perfil: é contado nos registros (teorias confirmadas, curtidas e respostas recebidas,
criações premiadas, argumentos com fonte, petições que bateram a meta, verbetes aprovados). Um leitor pode ser
referência em teorias de uma obra e desconhecido em outra. Também escolhe quem lidera os fã-clubes.
"""
from __future__ import annotations

from typing import Any

from .store import CommunityStore

AREAS: dict[str, tuple[str, str]] = {
    "teorias": ("Teorias", "lightbulb"),
    "comentarios": ("Comentários", "message-circle"),
    "criacoes": ("Criações", "palette"),
    "debates": ("Debates e Power Scaling", "swords"),
    "peticoes": ("Petições", "flag"),
    "wiki": ("Wiki", "book-open"),
}
LEVELS = [(30.0, "referência"), (12.0, "reconhecido(a)"), (4.0, "em ascensão")]


def level(score: float) -> str:
    for cut, name in LEVELS:
        if score >= cut:
            return name
    return "iniciante"


def _filters(col_reader: str, col_work: str, reader_uid: str | None, work_uid: str | None) -> tuple[str, list]:
    sql, params = "", []
    if reader_uid:
        sql += f" AND {col_reader} = ?"
        params.append(reader_uid)
    if work_uid:
        sql += f" AND {col_work} = ?"
        params.append(work_uid)
    return sql, params


def _rows(store: CommunityStore, reader_uid: str | None, work_uid: str | None) -> list[tuple[str, str, str, float, str]]:
    """(leitor, obra, área, pontos, evidência) — uma linha por leitor, obra e área com algum registro."""
    out: list[tuple[str, str, str, float, str]] = []
    # teorias: confirmadas valem mais; apoios de outros leitores contam
    f, p = _filters("t.creator_uid", "t.work_uid", reader_uid, work_uid)
    for r in store.q("SELECT t.creator_uid AS u, t.work_uid AS w, COUNT(*) AS n, SUM(t.status = 'confirmada') AS c, "
                     "SUM(t.status = 'parcial') AS pa, (SELECT COUNT(DISTINCT s.theory_uid || ':' || s.reader_uid) FROM theory_stances s JOIN theories x ON x.uid = "
                     "s.theory_uid WHERE x.creator_uid = t.creator_uid AND x.work_uid = t.work_uid AND s.stance = 'apoia' "
                     "AND s.reader_uid != t.creator_uid) AS a FROM theories t WHERE t.creator_uid IS NOT NULL" + f +
                     " GROUP BY t.creator_uid, t.work_uid", p):
        score = 6 * (r["c"] or 0) + 3 * (r["pa"] or 0) + 0.5 * (r["a"] or 0) + 1.0 * r["n"]
        out.append((r["u"], r["w"], "teorias", score, f"{r['n']} teoria(s), {r['c'] or 0} confirmada(s), "
                                                     f"{r['a'] or 0} apoio(s) de outros leitores"))
    # comentários: curtidas e respostas de outros leitores
    f, p = _filters("c.reader_uid", "pb.work_uid", reader_uid, work_uid)
    for r in store.q("SELECT c.reader_uid AS u, pb.work_uid AS w, COUNT(*) AS n, SUM((SELECT COUNT(*) FROM reactions x "
                     "WHERE x.target_uid = c.uid AND x.reader_uid != c.reader_uid)) AS l, SUM((SELECT COUNT(*) FROM "
                     "comments y WHERE y.parent_uid = c.uid AND (y.reader_uid IS NULL OR y.reader_uid != c.reader_uid)))"
                     " AS rp FROM comments c JOIN publications pb ON pb.uid = c.publication_uid WHERE c.reader_uid IS "
                     "NOT NULL AND c.status = 'visivel'" + f + " GROUP BY c.reader_uid, pb.work_uid", p):
        score = 1.0 * (r["l"] or 0) + 0.8 * (r["rp"] or 0) + 0.2 * r["n"]
        out.append((r["u"], r["w"], "comentarios", score, f"{r['n']} comentário(s), {r['l'] or 0} curtida(s), "
                                                          f"{r['rp'] or 0} resposta(s) recebida(s)"))
    # criações: curtidas e prêmios vencidos (votação encerrada, mais votos da categoria)
    f, p = _filters("f.reader_uid", "f.work_uid", reader_uid, work_uid)
    for r in store.q("SELECT f.reader_uid AS u, f.work_uid AS w, COUNT(*) AS n, SUM((SELECT COUNT(*) FROM reactions x "
                     "WHERE x.target_uid = f.uid AND x.reader_uid != f.reader_uid)) AS l, SUM((SELECT COUNT(*) FROM "
                     "award_nominees n JOIN award_categories c ON c.uid = n.category_uid JOIN awards a ON a.uid = "
                     "c.award_uid WHERE n.target_uid = f.uid AND a.status = 'encerrada' AND (SELECT COUNT(*) FROM "
                     "award_votes v WHERE v.nominee_id = n.id) > 0 AND (SELECT COUNT(*) FROM award_votes v WHERE "
                     "v.nominee_id = n.id) >= (SELECT MAX(k) FROM (SELECT COUNT(*) AS k FROM award_votes v2 JOIN "
                     "award_nominees n2 ON n2.id = v2.nominee_id WHERE n2.category_uid = c.uid GROUP BY n2.id)))) AS pr "
                     "FROM fan_works f WHERE f.reader_uid IS NOT NULL AND f.status = 'visivel'" + f +
                     " GROUP BY f.reader_uid, f.work_uid", p):
        score = 1.0 * (r["l"] or 0) + 8 * (r["pr"] or 0) + 1.0 * r["n"]
        out.append((r["u"], r["w"], "criacoes", score, f"{r['n']} criação(ões), {r['l'] or 0} curtida(s), "
                                                       f"{r['pr'] or 0} prêmio(s)"))
    # debates: argumentos, com peso maior quando trazem fonte
    f, p = _filters("g.reader_uid", "d.work_uid", reader_uid, work_uid)
    for r in store.q("SELECT g.reader_uid AS u, d.work_uid AS w, COUNT(*) AS n, SUM(g.evidence != '[]') AS e FROM "
                     "debate_arguments g JOIN debates d ON d.uid = g.debate_uid WHERE g.reader_uid IS NOT NULL" + f +
                     " GROUP BY g.reader_uid, d.work_uid", p):
        score = 1.0 * r["n"] + 1.5 * (r["e"] or 0)
        out.append((r["u"], r["w"], "debates", score, f"{r['n']} argumento(s), {r['e'] or 0} com fonte"))
    # petições organizadas: assinaturas reunidas e metas atingidas
    f, p = _filters("t.creator_uid", "t.work_uid", reader_uid, work_uid)
    for r in store.q("SELECT t.creator_uid AS u, t.work_uid AS w, COUNT(*) AS n, SUM(t.status = 'meta_atingida') AS m, "
                     "SUM((SELECT COUNT(*) FROM petition_signatures s WHERE s.petition_uid = t.uid AND s.withdrawn_sim "
                     "IS NULL)) AS s FROM petitions t WHERE t.creator_uid IS NOT NULL" + f +
                     " GROUP BY t.creator_uid, t.work_uid", p):
        score = 0.2 * (r["s"] or 0) + 5 * (r["m"] or 0) + 1.0 * r["n"]
        out.append((r["u"], r["w"], "peticoes", score, f"{r['n']} petição(ões), {r['s'] or 0} assinatura(s), "
                                                       f"{r['m'] or 0} com a meta atingida"))
    # Wiki: verbetes escritos e aprovados
    f, p = _filters("v.reader_uid", "g.work_uid", reader_uid, work_uid)
    for r in store.q("SELECT v.reader_uid AS u, g.work_uid AS w, COUNT(*) AS n, SUM(v.approved = 1) AS a FROM "
                     "wiki_revisions v JOIN wiki_pages g ON g.uid = v.page_uid WHERE v.reader_uid IS NOT NULL" + f +
                     " GROUP BY v.reader_uid, g.work_uid", p):
        score = 1.0 * r["n"] + 3 * (r["a"] or 0)
        out.append((r["u"], r["w"], "wiki", score, f"{r['n']} edição(ões) de verbete, {r['a'] or 0} aprovada(s)"))
    return [x for x in out if x[3] > 0]


def reputation(store: CommunityStore, reader_uid: str, work_uid: str | None = None) -> list[dict[str, Any]]:
    """Reputação de um leitor por obra e área, da mais forte para a mais fraca."""
    titles = {r[0]: r[1] for r in store.q("SELECT uid, title FROM works_public")}
    out = [{"work_uid": w, "work": titles.get(w, ""), "area": a, "label": AREAS[a][0], "icon": AREAS[a][1],
            "score": round(sc, 1), "level": level(sc), "evidence": ev}
           for _u, w, a, sc, ev in _rows(store, reader_uid, work_uid)]
    return sorted(out, key=lambda d: -d["score"])


def scores(store: CommunityStore, work_uid: str) -> dict[str, float]:
    """Reputação total de cada leitor numa obra (todas as áreas somadas)."""
    out: dict[str, float] = {}
    for u, _w, _a, sc, _ev in _rows(store, None, work_uid):
        out[u] = out.get(u, 0.0) + sc
    return out
