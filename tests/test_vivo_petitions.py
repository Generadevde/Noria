"""Anexo de expansão · Petições e fórum: E02–E09, E11, E25–E27 (com fixtures sintéticas, nunca o projeto real)."""
import json

import pytest

from noria.community import forum
from noria.community import generation as gen
from noria.community import petitions as pet
from noria.community import population as popm
from noria.community import simulation as sim
from noria.community.store import CommunityStore
from noria.services import publication as pub

from fake_provider import FakeProvider


class PetitionProvider(FakeProvider):
    """Responde petições e posts com JSON plausível baseado nos trechos recebidos."""

    def chat(self, messages, seed=None):
        user = messages[1]["content"]
        if "PETIÇÃO" in messages[0]["content"]:
            self.calls.append(messages)
            counter = "VOCÊ DISCORDA" in user
            return json.dumps({"titulo": ("Um conto curto em vez de livro" if counter else
                                          f"Uma história dedicada ao Bronze {seed}"),
                               "pedido": ("Pedimos um conto curto sobre o Bronze, não um livro inteiro." if counter else
                                          "Pedimos uma história paralela sobre Vilg Bronze e sua forja."),
                               "justificativa": "Ele aparece pouco, mas cada cena dele marca.",
                               "categoria": "historia_paralela", "trecho": 1, "citacao": ""}, ensure_ascii=False)
        return super().chat(messages, seed)


@pytest.fixture
def com(project, tmp_path):
    m = project.manuscript
    b = m.books()[0]["id"]
    ch = m.children(b)[0]["id"]
    html = ("<p>Vilg Bronze bateu o martelo três vezes na bigorna.</p><p>A forja respondeu com um brilho azul.</p>"
            "<p>Ninguém em Valdor sabia de onde vinha aquele fogo.</p>")
    m.save_content(ch, html, "x")
    wid = pub.create_work(project, "Forja", b)
    pub.publish_new(project, wid, pub.compose(project, ch))
    store = CommunityStore(tmp_path / "c" / "comunidade.noria")
    pub.reconcile(project, store)
    popm.create_population(store, 80, seed=3)
    store.set_paused(False)
    store.x("UPDATE clock SET seed = 4242")  # testes determinísticos
    for _ in range(8):
        sim.advance(store, 24)
    yield store
    store.close()


def _work(store):
    return store.publications()[0]


def test_signature_unique_eligible_and_withdraw(com):  # E03, E04, E05
    store = com
    p = _work(store)
    uid = pet.create(store, p["work_uid"], "Mapa da forja", "Um mapa público de Valdor.", category="mapa",
                     publication_uid=p["uid"], goal=5)
    elig = pet._eligible(store, p["work_uid"], p["uid"])
    outsider = store.val("SELECT uid FROM readers WHERE uid NOT IN (%s) LIMIT 1" % ",".join("?" * len(elig)), elig)
    assert elig and outsider
    r = elig[0]
    assert pet.sign(store, uid, r, "teste")
    assert not pet.sign(store, uid, r, "teste")        # clique duplo / retry
    assert not pet.sign(store, uid, outsider, "teste")  # não leu: não assina
    assert pet.count(store, uid) == 1
    assert pet.withdraw(store, uid, r)
    assert pet.count(store, uid) == 0
    for _ in range(10):
        sim.advance(store, 24)
    assert pet.count(store, uid) <= len(pet._eligible(store, p["work_uid"], p["uid"]))


def test_goal_does_not_accept_or_close_and_response_persists(com, tmp_path):  # E07, E08
    store = com
    p = _work(store)
    uid = pet.create(store, p["work_uid"], "Entrevista", "Uma entrevista sobre a forja.", category="entrevista",
                     publication_uid=p["uid"], goal=2)
    for r in pet._eligible(store, p["work_uid"], p["uid"])[:3]:
        pet.sign(store, uid, r, "teste")
    d = pet.get(store, uid)
    assert d["status"] == "meta_atingida" and d["author_position"] == "sem_resposta"
    pet.respond(store, uid, "em_consideracao", "Gostei da ideia, vou pensar.")
    pet.respond(store, uid, "recusada", "Não agora: quero manter o mistério.")
    pet.respond(store, uid, "aceita", "rascunho privado", public=False)
    path = store.path
    store.close()
    s2 = CommunityStore(path)
    d = pet.get(s2, uid)
    assert d["author_position"] == "recusada"  # a resposta privada não mudou a posição pública
    assert [r["position"] for r in pet.responses(s2, uid)] == ["em_consideracao", "recusada", "aceita"]
    assert any("Resposta do autor" in x["body"] for x in forum.posts(s2, d["thread_uid"]))
    s2.close()


def test_substantial_revision_does_not_inherit_support(com):  # E06
    store = com
    p = _work(store)
    uid = pet.create(store, p["work_uid"], "Extra", "Um extra sobre a forja.", category="extra",
                     publication_uid=p["uid"], goal=50)
    for r in pet._eligible(store, p["work_uid"], p["uid"])[:4]:
        pet.sign(store, uid, r, "teste")
    assert pet.count(store, uid) == 4
    pet.revise(store, uid, title="Extra!", substantial=False, note="título")
    assert pet.count(store, uid) == 4
    pet.revise(store, uid, request="Um livro inteiro sobre outro personagem.", substantial=True, note="mudou o pedido")
    assert pet.count(store, uid) == 0
    assert [r["revision"] for r in pet.revisions(store, uid)] == [1, 1, 2]


def test_spontaneous_petition_counter_and_single_object(com):  # E02, E09, E25
    store = com
    sim.set_setting(store, "ia_ativa", "1")
    sim.set_setting(store, "orcamento_por_avanco", "30")
    prov = PetitionProvider()
    created = None
    for _ in range(40):
        sim.advance(store, 24)
        gen.run_pending(store, prov, 30)
        if store.val("SELECT COUNT(*) FROM petitions WHERE creator_kind = 'leitor'"):
            created = store.one("SELECT * FROM petitions WHERE creator_kind = 'leitor'")
            break
    assert created is not None, "nenhuma petição espontânea surgiu"
    # origem registrada, criador com exposição real e comentário anterior sobre a obra
    assert created["origin_kind"] in ("leitura", "contrapeticao")
    assert store.val("SELECT status FROM reader_progress WHERE reader_uid = ? AND publication_uid = ?",
                     (created["creator_uid"], created["publication_uid"])) == "concluido"
    u = created["creator_uid"]
    interest = (store.val("SELECT COUNT(*) FROM comments WHERE reader_uid = ?", (u,)) +
                store.val("SELECT COUNT(*) FROM posts WHERE reader_uid = ?", (u,)) +
                store.val("SELECT COUNT(*) FROM reactions WHERE reader_uid = ? AND kind IN ('emocionado', "
                          "'interessante')", (u,)))
    assert interest >= 1  # só propõe quem já demonstrou interesse pela obra
    # um único objeto: o fio de discussão aponta para a mesma petição
    th = forum.thread(store, created["thread_uid"])
    assert th["origin_uid"] == created["uid"]
    # contrapetição convive com a original, com assinaturas próprias
    for r in pet._eligible(store, created["work_uid"], created["publication_uid"])[:5]:
        pet.sign(store, created["uid"], r, "teste")
    for _ in range(40):
        sim.advance(store, 24)
        gen.run_pending(store, prov, 30)
        if pet.links(store, created["uid"]):
            break
    links = pet.links(store, created["uid"])
    if links:  # depende da população ter um cético elegível; quando há, a ligação é explícita
        counter = pet.get(store, links[0]["a_uid"])
        assert counter["uid"] != created["uid"] and counter["origin_uid"] == created["uid"]
    # cadeias têm fim: nenhum tópico passa do limite de mensagens geradas
    for t in store.q("SELECT thread_uid, COUNT(*) FROM posts WHERE generator = 'modelo' GROUP BY thread_uid"):
        assert t[1] <= 11


def test_author_forum_topic_gets_replies(com):  # E11
    store = com
    sim.set_setting(store, "ia_ativa", "1")
    p = _work(store)
    tuid = forum.create_thread(store, p["work_uid"], "De onde vem o fogo azul?", "Quero ouvir as teorias de vocês.",
                               category="misterios", publication_uid=p["uid"])
    sim.advance(store, 24)
    jobs = store.q("SELECT * FROM generation_jobs WHERE kind = 'post' AND parent_uid = ?", (tuid,))
    assert jobs
    store.set_sim_time(store.sim_time() + 86400)
    gen.run_pending(store, PetitionProvider(), 10)
    ps = forum.posts(store, tuid)
    assert ps and all(x["author_kind"] == "leitor" and x["reader_uid"] for x in ps)


def test_crash_mid_signature_keeps_integrity(com):  # E27
    store = com
    p = _work(store)
    uid = pet.create(store, p["work_uid"], "Retrospectiva", "Uma retrospectiva do arco.", category="retrospectiva",
                     publication_uid=p["uid"], goal=10)
    r = pet._eligible(store, p["work_uid"], p["uid"])[0]
    with pytest.raises(RuntimeError):
        with store.tx():
            store.x("INSERT INTO petition_signatures (petition_uid, revision, reader_uid, signed_sim, discovered_via) "
                    "VALUES (?, 1, ?, 0, 'queda')", (uid, r))
            raise RuntimeError("queda de energia")
    assert pet.count(store, uid) == 0
    assert pet.sign(store, uid, r, "feed")
    assert pet.count(store, uid) == 1
