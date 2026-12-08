"""População de leitores fictícios: identidade persistente, traços, arquétipos e estilo — gerados por semente.

Nada aqui vem de pessoas reais: nomes saem de sílabas combinadas e apelidos de palavras comuns.
As camadas (tiers) são dinâmicas: A = núcleo detalhado, B = frequentes, C = ocasionais, S = silenciosos.
"""
from __future__ import annotations

import json
import random
import uuid
from typing import Any

from .store import CommunityStore, now_iso

TIER_LABELS = {"A": "Núcleo", "B": "Frequente", "C": "Ocasional", "S": "Silencioso"}
COMPOSITION = (("A", 0.08), ("B", 0.17), ("C", 0.30), ("S", 0.45))

TRAITS = ["atencao", "memoria", "sociabilidade", "curiosidade", "humor", "ceticismo", "paciencia", "entusiasmo",
          "criticidade", "abertura", "batalhas", "romance", "misterio", "politica", "universo", "emocao", "ritmo",
          "prosa"]
TRAIT_LABELS = {"atencao": "atenção", "memoria": "memória", "sociabilidade": "sociabilidade",
                "curiosidade": "curiosidade", "humor": "humor", "ceticismo": "ceticismo",
                "paciencia": "paciência narrativa", "entusiasmo": "entusiasmo", "criticidade": "criticidade",
                "abertura": "abertura a interpretações", "batalhas": "batalhas", "romance": "romance",
                "misterio": "mistério", "politica": "política", "universo": "mundo/lore", "emocao": "emoção",
                "ritmo": "ritmo", "prosa": "prosa"}

# arquétipo → (descrição curta, traços puxados para cima)
ARCHETYPES: dict[str, tuple[str, tuple[str, ...]]] = {
    "teorico": ("monta teorias a partir de pistas", ("misterio", "atencao", "curiosidade")),
    "critico": ("aponta forças e fraquezas do texto", ("criticidade", "prosa", "ceticismo")),
    "emocional": ("reage com o coração aos personagens", ("emocao", "entusiasmo", "romance")),
    "casual": ("lê por diversão, comenta pouco", ()),
    "resenhista": ("escreve resenhas organizadas", ("prosa", "criticidade", "paciencia")),
    "power_scaler": ("compara forças e feitos", ("batalhas", "ceticismo")),
    "historiador": ("acompanha a cronologia do mundo", ("universo", "memoria", "paciencia")),
    "arquivista": ("guarda citações e detalhes", ("memoria", "atencao")),
    "humorista": ("transforma tudo em piada", ("humor", "sociabilidade")),
    "cetico": ("duvida de tudo que não está no texto", ("ceticismo", "criticidade")),
    "fa_entusiasmado": ("vibra com cada capítulo", ("entusiasmo", "sociabilidade", "emocao")),
    "veterano": ("acompanha há muito tempo e lembra de tudo", ("memoria", "paciencia")),
    "leitor_romance": ("procura relações e afetos", ("romance", "emocao")),
    "worldbuilder": ("se encanta com o mundo e suas regras", ("universo", "politica", "curiosidade")),
    "leitor_acao": ("quer ritmo e confronto", ("batalhas", "ritmo")),
    "leitor_misterio": ("anota pistas e suspeitas", ("misterio", "atencao")),
    "leitor_prosa": ("presta atenção nas frases", ("prosa", "atencao")),
    "finais_ambiguos": ("gosta do que fica em aberto", ("abertura", "misterio")),
}

_ON = ["ma", "lu", "ca", "te", "ri", "so", "be", "ni", "ra", "fe", "la", "di", "ge", "vi", "an", "el", "ju", "ta",
       "no", "li", "mi", "ro", "sa", "ve", "ia", "ce", "do", "ga", "pa", "ze", "ti", "na", "le", "mo", "is", "au"]
_END_F = ["na", "ra", "lia", "sa", "ne", "ice", "isa", "ela", "ine", "ara", "ena", "ia"]
_END_M = ["no", "ro", "lio", "son", "el", "an", "ir", "eu", "ito", "aldo", "es", "ur"]
_SUR = ["Valen", "Moreira", "Lacerda", "Prado", "Neves", "Arruda", "Siqueira", "Braga", "Toledo", "Farias", "Quintal",
        "Ribas", "Serra", "Lago", "Pontes", "Vilar", "Cunha", "Barros", "Teles", "Amaral", "Rocha", "Lemos"]
_HANDLE_A = ["tinta", "pagina", "marcador", "lanterna", "coruja", "nevoa", "vento", "pena", "mapa", "lua", "farol",
             "cometa", "brasa", "eco", "sombra", "trilha", "capitulo", "rascunho", "estante", "verso", "nanquim"]
_HANDLE_B = ["noturna", "perdida", "curiosa", "antiga", "inquieta", "do_norte", "de_papel", "errante", "atenta",
             "silenciosa", "das_teorias", "do_sul", "acesa", "teimosa", "sonhadora", "dourada", "veloz"]
_BIO = {
    "teorico": "Tenho um caderno só para teorias. Já errei muitas, mas acerto as importantes.",
    "critico": "Leio com lápis na mão. Gosto quando a história me prova errado.",
    "emocional": "Choro em capítulo de despedida, não tenho vergonha.",
    "casual": "Leio no ônibus. Comento quando dá.",
    "resenhista": "Resenhas longas, com começo, meio e fim.",
    "power_scaler": "Quem ganha numa luta? Depende — e eu explico do que depende.",
    "historiador": "Faço linhas do tempo de tudo o que leio.",
    "arquivista": "Se alguém disse, eu tenho a citação.",
    "humorista": "Se não tem meme, eu faço.",
    "cetico": "Só acredito no que está escrito.",
    "fa_entusiasmado": "Capítulo novo é dia de festa!",
    "veterano": "Acompanho desde o primeiro capítulo.",
    "leitor_romance": "Vim pela trama, fiquei pelos personagens.",
    "worldbuilder": "Quero saber como funciona a economia desse mundo.",
    "leitor_acao": "Pula a descrição, me dá a batalha.",
    "leitor_misterio": "Toda porta trancada é uma promessa.",
    "leitor_prosa": "Uma frase bonita salva meu dia.",
    "finais_ambiguos": "Prefiro uma boa pergunta a uma resposta fácil.",
}


def _name(rng: random.Random) -> str:
    fem = rng.random() < 0.5
    first = rng.choice(_ON) + (rng.choice(_ON) if rng.random() < 0.45 else "") + rng.choice(_END_F if fem else _END_M)
    first = first.capitalize()
    return f"{first} {rng.choice(_SUR)}" if rng.random() < 0.7 else first


def _handle(rng: random.Random, taken: set[str]) -> str:
    for _ in range(50):
        h = f"{rng.choice(_HANDLE_A)}_{rng.choice(_HANDLE_B)}"
        if rng.random() < 0.4:
            h += str(rng.randint(2, 99))
        if h not in taken:
            taken.add(h)
            return h
    while True:
        h = f"leitor{rng.randint(1000, 999999)}"
        if h not in taken:
            taken.add(h)
            return h


def _profile(rng: random.Random, tier: str) -> dict[str, Any]:
    n_arch = rng.choice((1, 1, 2, 2, 3))
    archs = rng.sample(list(ARCHETYPES), n_arch)
    traits = {t: max(0, min(100, int(rng.gauss(45, 18)))) for t in TRAITS}
    for a in archs:
        for t in ARCHETYPES[a][1]:
            traits[t] = max(0, min(100, traits[t] + rng.randint(15, 35)))
    if tier == "S":
        traits["sociabilidade"] = min(traits["sociabilidade"], 25)
    style = {"tamanho": rng.choice(["curto", "curto", "medio", "medio", "longo"]),
             "registro": rng.choice(["coloquial", "coloquial", "formal", "brincalhao"]),
             "emoji": rng.random() < 0.25, "pontuacao": rng.choice(["cuidadosa", "solta"])}
    prefs = {"tolerancia_spoiler": rng.randint(0, 100), "horas_por_dia": round(rng.uniform(0.2, 2.5), 2),
             "palavras_por_hora": rng.randint(9000, 18000)}
    bio = _BIO.get(archs[0], "")
    return {"archetypes": archs, "traits": traits, "style": style, "prefs": prefs, "bio": bio}


def _tier_for(i: int, n: int) -> str:
    acc = 0.0
    frac = (i + 0.5) / max(1, n)
    for tier, share in COMPOSITION:
        acc += share
        if frac <= acc:
            return tier
    return "S"


def create_population(store: CommunityStore, n: int, seed: int | None = None) -> int:
    """Cria (ou completa até) ``n`` leitores. Leitores existentes nunca são alterados nem apagados."""
    existing = int(store.val("SELECT COUNT(*) FROM readers", (), 0))
    if existing >= n:
        return 0
    clock = store.clock()
    seed = int(clock["seed"] if seed is None else seed)
    rng = random.Random(f"populacao:{seed}:{existing}")
    taken = {r[0] for r in store.q("SELECT handle FROM readers")}
    now = now_iso()
    sim = float(clock["sim_time"])
    total = n
    with store.tx():
        for i in range(existing, n):
            tier = _tier_for(i, total) if existing == 0 else rng.choice(["B", "C", "C", "S", "S", "S"])
            prof = _profile(rng, tier)
            uid = str(uuid.UUID(int=rng.getrandbits(128), version=4))
            store.x("INSERT INTO readers (uid, handle, name, bio, avatar, joined_sim, tier, archetypes, traits, style, "
                    "prefs, active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
                    (uid, _handle(rng, taken), _name(rng), prof["bio"], rng.randint(0, 10_000),
                     sim - rng.uniform(0, 86400 * 400), tier, json.dumps(prof["archetypes"]),
                     json.dumps(prof["traits"]), json.dumps(prof["style"], ensure_ascii=False),
                     json.dumps(prof["prefs"]), now))
        store.log(sim, "populacao", None, None, f"{n - existing} perfis cadastrados (total {n})")
    return n - existing


def reader(store: CommunityStore, uid: str) -> dict[str, Any] | None:
    r = store.one("SELECT * FROM readers WHERE uid = ?", (uid,))
    return decode(r) if r else None


def decode(r) -> dict[str, Any]:
    d = dict(r)
    for k in ("archetypes", "traits", "style", "prefs"):
        try:
            d[k] = json.loads(d[k] or "{}")
        except ValueError:
            d[k] = {}
    return d


def describe(r: dict[str, Any]) -> str:
    archs = ", ".join(ARCHETYPES[a][0] for a in r["archetypes"] if a in ARCHETYPES)
    top = sorted(r["traits"].items(), key=lambda kv: -kv[1])[:4]
    tops = ", ".join(TRAIT_LABELS.get(k, k) for k, _v in top)
    st = r["style"]
    reg = {"brincalhao": "brincalhona"}.get(st.get("registro"), st.get("registro"))
    size = {"curto": "curta", "medio": "média", "longo": "longa"}.get(st.get("tamanho"), st.get("tamanho"))
    return (f"{r['name']} (@{r['handle']}): {archs}. Mais forte em: {tops}. Escreve de forma {reg} "
            f"e {size}{', às vezes com emoji' if st.get('emoji') else ''}.")
