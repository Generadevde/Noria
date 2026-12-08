"""Teorias, cápsulas do tempo e enquetes: T18, T19, T24 (com fixtures sintéticas e provedor de QA)."""
import json
import re

import pytest

from noria.community import generation as gen
from noria.community import population as popm
from noria.community import simulation as sim
from noria.community import theories as th
from noria.community.store import CommunityStore
from noria.services import publication as pub

from fake_provider import FakeProvider


class TheoryProvider(FakeProvider):
    def chat(self, messages, seed=None):
        system, user = messages[0]["content"], messages[1]["content"]
        blocks = re.findall(r"^\[(\d+)\] (.+)$", user, re.M)
        n, text = blocks[0] if blocks else ("1", "")
        if '"hipotese"' in system:
            self.calls.append(messages)
            return json.dumps({"titulo": f"A irmã está viva {seed}", "hipotese": "A voz atrás da porta é a irmã de "
                               "Tomé, que nunca morreu de verdade.", "trecho": int(n),
                               "citacao": " ".join(text.split()[:4]), "confianca": 70}, ensure_ascii=False)
        if '"posicao"' in system:
            self.calls.append(messages)
            return json.dumps({"posicao": "reforca", "motivo": "O capítulo novo mostra a porta de novo e a voz chama "
                               "por ele.", "trecho": None, "citacao": ""}, ensure_ascii=False)
        return super().chat(messages, seed)


def _html(ps):
    return "".join(f"<p>{x}</p>" for x in ps)


@pytest.fixture
def saga(project, tmp_path):
    m = project.manuscript
    b = m.books()[0]["id"]
    chs = [m.children(b)[0]["id"], m.create("chapter", b, "A porta"), m.create("chapter", b, "A revelação")]
    texts = [["Tomé lembrava do enterro da irmã, mas o caixão era leve demais.", "Ninguém abriu o caixão."],
             ["Atrás da porta das três luas, uma voz chamou o nome de Tomé.", "Era uma voz que ele conhecia."],
             ["A porta se abriu e Lia estava ali, viva, mais velha.", "O enterro tinha sido uma farsa do conselho."]]
    for cid, t in zip(chs, texts):
        m.save_content(cid, _html(t), "\n".join(t))
    wid = pub.create_work(project, "As Luas", b)
    store = CommunityStore(tmp_path / "c" / "comunidade.noria")
    popm.create_population(store, 80, seed=21)
    store.set_paused(False)
    store.x("UPDATE clock SET seed = 777")
    sim.set_setting(store, "ia_ativa", "1")
    sim.set_setting(store, "orcamento_por_avanco", "30")
    yield {"p": project, "store": store, "chs": chs, "work": wid}
    store.close()


def _publish(saga, i):
    pub.publish_new(saga["p"], saga["work"], pub.compose(saga["p"], saga["chs"][i]))
    pub.reconcile(saga["p"], saga["store"])


def test_theory_before_revelation_and_capsule(saga):  # T18, T19
    store, prov = saga["store"], TheoryProvider()
    _publish(saga, 0)
    _publish(saga, 1)
    for _ in range(25):
        sim.advance(store, 24)
        gen.run_pending(store, prov, 30)
        if store.val("SELECT COUNT(*) FROM theories"):
            break
    t = store.one("SELECT * FROM theories")
    assert t is not None, "nenhuma teoria surgiu"
    original = dict(t)
    known_before = [k["title"] for k in json.loads(t["known_versions"])]
    assert "A revelação" not in known_before
    ev = json.loads(t["evidence"])
    blk = store.one("SELECT text FROM public_blocks WHERE uid = ?", (ev[0]["block_uid"],))
    assert ev[0]["excerpt"] in blk["text"]  # a pista citada existe no texto publicado
    # publicar a revelação grava antes uma cápsula automática (uma só, mesmo reaplicando)
    _publish(saga, 2)
    caps = th.capsules(store)
    assert any("A revelação" in c["title"] for c in caps)
    pub.reconcile(saga["p"], store)
    assert len(th.capsules(store)) == len(caps)
    rev = [x for x in store.publications() if x["title"] == "A revelação"][0]
    with pytest.raises(ValueError):
        th.set_status(store, t["uid"], "confirmada", "a maioria concorda")  # sem publicação de referência
    with pytest.raises(ValueError):
        th.set_status(store, t["uid"], "confirmada", "x", by_kind="leitor", source_publication=rev["uid"])
    th.set_status(store, t["uid"], "confirmada", "Lia aparece viva em “A revelação”.", source_publication=rev["uid"])
    cap = [c for c in caps if "A revelação" in c["title"]][0]
    cmp = {x["uid"]: x for x in th.compare(store, cap["uid"])}[t["uid"]]
    assert cmp["before_status"] == "aberta" and cmp["now_status"] == "confirmada"
    now = store.one("SELECT * FROM theories WHERE uid = ?", (t["uid"],))
    assert now["hypothesis"] == original["hypothesis"] and now["known_versions"] == original["known_versions"]
    # quem propôs pode revisitar a teoria depois de ler a revelação
    for _ in range(15):
        sim.advance(store, 24)
        gen.run_pending(store, prov, 30)
    hist = th.stance_history(store, t["uid"])
    assert any(h["stance"] in th.STANCES for h in hist)


def test_polls_unique_and_consistent(saga):  # T24
    store = saga["store"]
    _publish(saga, 0)
    for _ in range(4):
        sim.advance(store, 24)
    pu = store.publications()[0]
    uid = th.create_poll(store, pu["work_uid"], "Quem é o mais misterioso?", [("O conselho", "politica"),
                                                                             ("A voz", "misterio")],
                         publication_uid=pu["uid"])
    reader = store.val("SELECT reader_uid FROM reader_progress WHERE status = 'concluido' LIMIT 1")
    opt = store.val("SELECT uid FROM poll_options WHERE poll_uid = ? LIMIT 1", (uid,))
    assert th.vote(store, uid, opt, reader)
    assert not th.vote(store, uid, opt, reader)
    for _ in range(4):
        sim.advance(store, 24)
    res = th.poll_results(store, uid)
    elig = store.val("SELECT COUNT(*) FROM reader_progress WHERE publication_uid = ? AND status = 'concluido'",
                     (pu["uid"],))
    assert 0 < res["voters"] <= elig
    assert sum(o["n"] for o in res["options"]) == res["voters"]
    assert abs(sum(o["pct"] for o in res["options"]) - 100) < 0.5


class QuestionProvider(TheoryProvider):
    def chat(self, messages, seed=None):
        if '"pergunta"' in messages[0]["content"]:
            self.calls.append(messages)
            return json.dumps({"pergunta": f"Você já sabia, desde o começo, quem estava atrás da porta? ({seed})"},
                              ensure_ascii=False)
        return super().chat(messages, seed)


def test_interview_private_until_published_and_groups(saga):  # T23, T22 (parcial)
    from noria.community import forum
    from noria.community import interviews as iv
    store = saga["store"]
    _publish(saga, 0)
    _publish(saga, 1)
    for _ in range(4):
        sim.advance(store, 24)
    pu = store.publications()[0]
    uid = iv.create_interview(store, pu["work_uid"], "Bastidores das luas", publication_uid=pu["uid"],
                              forbidden="final do livro", max_questions=3)
    prov = QuestionProvider()
    for _ in range(4):
        sim.advance(store, 24)
        gen.run_pending(store, prov, 30)
    e = iv.get(store, uid)
    assert 1 <= len(e["questions"]) <= 3
    q1 = e["questions"][0]
    iv.answer(store, q1["uid"], "Sabia, sim. A porta veio antes da história.", "processo")
    if len(e["questions"]) > 1:
        iv.answer(store, e["questions"][1]["uid"], "", "pulada")
    # antes de publicar: nada no fórum, nada na memória de quem perguntou
    assert not store.val("SELECT COUNT(*) FROM interview_answers WHERE public = 1")
    assert not store.val("SELECT COUNT(*) FROM reader_memories WHERE kind = 'entrevista'")
    assert iv.publish(store, uid) == 1
    e = iv.get(store, uid)
    posts = forum.posts(store, e["thread_uid"])
    assert len(posts) == 1 and "A porta veio antes" in posts[0]["body"]
    assert store.val("SELECT COUNT(*) FROM reader_memories WHERE kind = 'entrevista' AND reader_uid = ?",
                     (q1["reader_uid"],)) == 1
    # fã-clube só nasce com interesse persistente e nunca vazio
    for _ in range(30):
        sim.advance(store, 24)
    for g in iv.groups(store):
        assert g["members"] >= 1 and g["founder_uid"]
