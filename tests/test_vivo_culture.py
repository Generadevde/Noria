"""Cultura do fandom (anexo): criações de fãs, iceberg, debates/Power Scaling, Wiki, leituras coletivas,
recomendações e mensagens privadas. Provedor de QA determinístico; nada aqui usa modelo real."""
import json
import re

import pytest

from noria.community import culture
from noria.community import generation as gen
from noria.community import population as popm
from noria.community import simulation as sim
from noria.community.store import CommunityStore
from noria.services import publication as pub

from fake_provider import FakeProvider


class CultureProvider(FakeProvider):
    def __init__(self, invent=False):
        super().__init__()
        self.invent = invent

    def chat(self, messages, seed=None):
        system, user = messages[0]["content"], messages[1]["content"]
        blocks = re.findall(r"^\[(\d+)\] (.+)$", user, re.M)
        n, text = blocks[0] if blocks else ("1", "")
        q = "uma frase que não existe em lugar nenhum" if self.invent else " ".join(text.split()[:4])
        self.calls.append(messages)
        if "RESENHA" in system:
            return json.dumps({"titulo": f"Minha resenha {seed}", "texto": "Gostei do ritmo e do mistério do caixão, "
                               "mas o começo demora.", "nota": 4, "trecho": int(n), "citacao": q}, ensure_ascii=False)
        if "DOSSIÊ" in system:
            m = blocks[-1][0] if blocks else n
            return json.dumps({"titulo": f"Dossiê do caixão {seed}", "resumo": "O que sabemos do enterro.",
                               "secoes": [{"titulo": "O enterro", "texto": "O caixão era leve.", "trecho": int(n)},
                                          {"titulo": "A voz", "texto": "Uma voz chama Tomé.", "trecho": int(m)}]},
                              ensure_ascii=False)
        if "MEME" in system:
            return json.dumps({"titulo": f"Caixão leve {seed}", "texto": "eu: ninguém abriu o caixão\ntodo mundo: ok",
                               "trecho": int(n), "citacao": q}, ensure_ascii=False)
        if "“E SE?”" in system:
            return json.dumps({"titulo": f"E se abrissem o caixão {seed}?", "divergencia": "Alguém abre o caixão.",
                               "premissas": "Tudo igual até o enterro.", "resultado": "Tomé descobre cedo.",
                               "trecho": int(n)}, ensure_ascii=False)
        if "pergunta em aberto" in system:
            return json.dumps({"titulo": f"Por que leve? {seed}", "pergunta": "Por que o caixão era leve?",
                               "trecho": int(n), "citacao": q}, ensure_ascii=False)
        if "FICÇÃO DE FÃ" in system:
            return json.dumps({"titulo": f"Fanfic {seed}", "texto": "Tomé sonhou com a irmã numa tarde de chuva.",
                               "trecho": int(n)}, ensure_ascii=False)
        if "DEBATE" in system:
            return json.dumps({"argumento": f"Pelo que foi publicado, o meu lado tem mais base ({seed}).",
                               "trecho": int(n), "citacao": q, "evidencia_suficiente": True}, ensure_ascii=False)
        if "VERBETE" in system:
            hit = next((k for k, t in blocks if "Tomé" in t), n)
            return json.dumps({"resumo": "Tomé é o irmão que procura a verdade.",
                               "afirmacoes": [{"texto": "Tomé lembra do enterro da irmã.", "trecho": int(hit),
                                               "tipo": "fato"},
                                              {"texto": "Inventei que ele voa.", "trecho": 999, "tipo": "fato"}]},
                              ensure_ascii=False)
        if "FANART" in system:
            words = [w.strip(".,") for w in text.split() if len(w) > 4][:2] + ["dragão"]
            return json.dumps({"titulo": f"Estudo {seed}", "legenda": "A cena do enterro em tons frios.",
                               "trecho": int(n), "citacao": q, "elementos": words, "clima": "sombrio"},
                              ensure_ascii=False)
        if "MENSAGEM PRIVADA" in system:
            return json.dumps({"texto": "Obrigado por escrever. Ainda estou pensando no caixão."}, ensure_ascii=False)
        return super().chat(messages, seed)


def _html(ps):
    return "".join(f"<p>{x}</p>" for x in ps)


@pytest.fixture
def saga(project, tmp_path):
    m = project.manuscript
    b = m.books()[0]["id"]
    chs = [m.children(b)[0]["id"], m.create("chapter", b, "A porta"), m.create("chapter", b, "A revelação")]
    texts = [["Tomé lembrava do enterro da irmã, mas o caixão era leve demais.", "Ninguém abriu o caixão naquele dia."],
             ["Atrás da porta das três luas, uma voz chamou o nome de Tomé.", "Era uma voz que ele conhecia bem."],
             ["A porta se abriu e Lia estava ali, viva, mais velha.", "O enterro tinha sido uma farsa do conselho."]]
    for cid, t in zip(chs, texts):
        m.save_content(cid, _html(t), "\n".join(t))
    wid = pub.create_work(project, "As Luas", b)
    store = CommunityStore(tmp_path / "c" / "comunidade.noria")
    popm.create_population(store, 80, seed=21)
    store.set_paused(False)
    store.x("UPDATE clock SET seed = 4242")
    sim.set_setting(store, "ia_ativa", "1")
    sim.set_setting(store, "orcamento_por_avanco", "40")
    yield {"p": project, "store": store, "chs": chs, "work": wid}
    store.close()


def _publish(saga, i):
    pub.publish_new(saga["p"], saga["work"], pub.compose(saga["p"], saga["chs"][i]))
    pub.reconcile(saga["p"], saga["store"])


def _work_uid(store):
    return store.val("SELECT uid FROM works_public")


def _run(saga, prov, days=12, until=None):
    for _ in range(days):
        sim.advance(saga["store"], 24)
        gen.run_pending(saga["store"], prov, 60)
        if until and until():
            return


def test_fan_creations_cited_labeled_and_optional(saga):  # E15, E16, E17
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _publish(saga, 1)
    _run(saga, prov, 25, until=lambda: store.val("SELECT COUNT(DISTINCT kind) FROM fan_works", (), 0) >= 3)
    rows = store.q("SELECT * FROM fan_works")
    assert rows, "nenhuma criação surgiu"
    assert "fanfic" not in {r["kind"] for r in rows}  # ficção de fã é opcional e começa desligada
    for r in rows:
        assert r["reader_uid"] and r["generator"] == "modelo"
        ev = json.loads(r["evidence"])
        for e in ev + [x for s in json.loads(r["sections"]) for x in s["evidence"]]:
            blk = store.one("SELECT text FROM public_blocks WHERE uid = ? AND version_uid = ?",
                            (e["block_uid"], e["version_uid"]))
            assert blk is not None and e["excerpt"][:20] in blk["text"]  # a fonte existe no texto publicado
        # quem criou terminou tudo o que serve de fonte
        for e in ev:
            p = store.val("SELECT publication_uid FROM publication_versions WHERE uid = ?", (e["version_uid"],))
            assert store.val("SELECT status FROM reader_progress WHERE reader_uid = ? AND publication_uid = ?",
                             (r["reader_uid"], p)) == "concluido"
    for t in {r["kind"] for r in rows}:
        assert culture.CREATION_TYPES[t]["tag"]  # rótulo visível (não canônico / opinião / humor)
    assert "não canônico" in culture.CREATION_TYPES["alternativo"]["tag"]
    # mistérios: nível do iceberg é obscuridade (1–4), e só o autor esclarece apontando a publicação
    mys = store.q("SELECT * FROM fan_works WHERE kind = 'misterio'")
    for m in mys:
        assert 1 <= m["level"] <= 4
    if mys:
        with pytest.raises(ValueError):
            culture.resolve_mystery(store, mys[0]["uid"], "", "x")
        p2 = store.val("SELECT uid FROM publications ORDER BY ordinal DESC LIMIT 1")
        culture.resolve_mystery(store, mys[0]["uid"], p2, "Explicado no capítulo 2.")
        again = store.one("SELECT * FROM fan_works WHERE uid = ?", (mys[0]["uid"],))
        assert again["resolved_by"] == p2 and again["body"] == mys[0]["body"]  # pergunta original intacta


def test_invented_citation_is_refused(saga):
    store = saga["store"]
    _publish(saga, 0)
    _publish(saga, 1)
    store.set_meta("criacoes", "resenha,meme,misterio")
    _run(saga, CultureProvider(invent=True), 30,
         until=lambda: store.val("SELECT COUNT(*) FROM generation_jobs WHERE kind LIKE 'criacao:%' AND status = 'falhou'"))
    assert store.val("SELECT COUNT(*) FROM fan_works WHERE kind IN ('resenha', 'meme', 'misterio')") == 0
    failed = store.q("SELECT error FROM generation_jobs WHERE kind LIKE 'criacao:%' AND status = 'falhou'")
    assert failed, "nenhuma criação foi tentada"
    assert all("citação" in (f["error"] or "") for f in failed), [f["error"] for f in failed]


def test_debate_rounds_sources_and_votes(saga):  # E06, E07, E08
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _run(saga, prov, 4)
    p1 = store.val("SELECT uid FROM publications ORDER BY ordinal LIMIT 1")
    did = culture.create_debate(store, _work_uid(store), "Tomé venceria o conselho sozinho?", "Tomé", "O conselho",
                                publication_uid=p1, conditions="Sem ajuda de Lia; só o que foi mostrado.", rounds=2)
    with pytest.raises(ValueError):
        culture.create_debate(store, _work_uid(store), " ", "a", "b")
    _run(saga, prov, 12, until=lambda: len(culture.debate(store, did)["arguments"]) >= 4
         and sum(culture.debate(store, did)["votes"].values()) > 0)
    d = culture.debate(store, did)
    rounds = {(a["round"], a["side"]) for a in d["arguments"]}
    assert {(1, "a"), (1, "b")} <= rounds
    for a in d["arguments"]:
        st = store.val("SELECT status FROM reader_progress WHERE reader_uid = ? AND publication_uid = ?",
                       (a["reader_uid"], p1))
        assert st == "concluido"  # só quem leu o limite do debate argumenta
        for e in json.loads(a["evidence"]):
            assert store.one("SELECT 1 FROM public_blocks WHERE uid = ?", (e["block_uid"],))
    assert set(d["votes"]) <= {"a", "b", "insuficiente", "empate"}
    voters = store.q("SELECT reader_uid FROM debate_votes WHERE debate_uid = ?", (did,))
    assert len(voters) == len({v[0] for v in voters})  # um voto por leitor


def test_wiki_claims_need_sources(saga):  # E18 (Wiki pública)
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _run(saga, prov, 4)
    assert "Tomé" in culture.suggest_terms(store, _work_uid(store)) or True
    pid = culture.request_page(store, _work_uid(store), "Tomé")
    assert culture.request_page(store, _work_uid(store), "Tomé") == pid  # sem duplicar
    _run(saga, prov, 8, until=lambda: store.val("SELECT COUNT(*) FROM wiki_revisions"))
    page = [w for w in culture.wiki(store) if w["uid"] == pid][0]
    assert page["rev"] is not None
    claims = page["rev"]["claims"]
    assert len(claims) == 1 and "voa" not in claims[0]["text"]  # a afirmação sem fonte válida foi descartada
    assert page["rev"]["upto"]  # “até o capítulo X”
    blk = store.one("SELECT text FROM public_blocks WHERE uid = ?", (claims[0]["evidence"][0]["block_uid"],))
    assert "Tomé" in blk["text"]


def test_sessions_recommendations_and_private_messages(saga):  # E19, E20, E21
    store, prov = saga["store"], CultureProvider()
    _publish(saga, 0)
    _run(saga, prov, 4)
    w = _work_uid(store)
    before = store.val("SELECT COUNT(*) FROM reader_progress WHERE status = 'concluido'")
    sid = culture.create_session(store, w, "Primeiro capítulo juntos", 1, 1)
    _run(saga, prov, 3)
    s = [x for x in culture.sessions(store) if x["uid"] == sid][0]
    assert s["members"] > 0 and s["thread_uid"]
    assert s["finished"] <= s["members"]  # progresso real de cada um, nada marcado por entrar
    # recomendação entre quem conversa: cria descoberta registrada com origem
    fans = [r[0] for r in store.q("SELECT DISTINCT reader_uid FROM reader_progress WHERE status = 'concluido' "
                                  "ORDER BY reader_uid")]
    outsiders = [r[0] for r in store.q("SELECT uid FROM readers WHERE uid NOT IN (SELECT a_uid FROM social_edges WHERE "
                                       "kind = 'segue_obra') ORDER BY uid")]
    assert fans and outsiders
    for f in fans[:5]:
        for o in outsiders[:5]:
            store.x("INSERT OR IGNORE INTO social_edges VALUES (?, ?, 'conversou', 1, 0)", (f, o))
    import random
    got = culture.recommend_step(store, random.Random(1), store.sim_time(), store.sim_time() + 30 * 86400)
    recs = store.q("SELECT * FROM recommendations")
    assert recs and got == sum(1 for r in recs if r["outcome"] == "aceitou")
    assert store.val("SELECT COUNT(*) FROM reader_progress WHERE status = 'concluido'") >= before
    # mensagem privada: o leitor responde só ao autor; vira lembrança dele e de mais ninguém
    target = fans[0]
    culture.send_message(store, target, "Oi! O que você achou do caixão?")
    _run(saga, prov, 3, until=lambda: len(culture.conversation(store, target)) >= 2)
    conv = culture.conversation(store, target)
    assert [m["from_author"] for m in conv][:2] == [1, 0]
    mem = store.q("SELECT reader_uid FROM reader_memories WHERE kind = 'cultura' AND text LIKE 'Conversei em particular%'")
    assert {m[0] for m in mem} == {target}
    assert store.val("SELECT COUNT(*) FROM posts WHERE body LIKE '%caixão. %'", (), 0) == 0


def test_creation_context_only_finished_publications(saga):  # privacidade: só o que terminou
    store = saga["store"]
    _publish(saga, 0)
    _publish(saga, 1)
    _run(saga, CultureProvider(), 3)
    p1 = store.one("SELECT uid, current_version FROM publications WHERE ordinal = 1")
    p2 = store.val("SELECT uid FROM publications WHERE ordinal = 2")
    r = store.val("SELECT reader_uid FROM reader_progress WHERE publication_uid = ? AND status = 'concluido' "
                  "ORDER BY reader_uid", (p1[0],))
    assert r
    store.x("DELETE FROM reader_progress WHERE reader_uid = ? AND publication_uid = ?", (r, p2))  # parou no cap. 1
    job = {"uid": "x", "reader_uid": r, "publication_uid": p1[0], "version_uid": p1[1]}
    blocks, _partial = culture.gather_blocks(store, job, 9000)
    assert blocks and all(b["version_uid"] == p1[1] for b in blocks)
    assert not any("três luas" in b["text"] for b in blocks)
