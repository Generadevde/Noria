"""Teste de qualidade da IA local com os seus próprios capítulos — numa cópia descartável da comunidade.

Escolhe leitores que realmente terminaram de ler, pede ~11 textos de tipos diferentes (comentários, teoria,
resenha, dossiê, fanart, mistério, verbete da Wiki, argumento de debate e resposta privada), mede o tempo de cada um,
registra o que a verificação aceitou ou recusou (e por quê) e grava um relatório em Markdown para você avaliar.
Nada disso aparece na sua comunidade: a cópia é apagada no fim.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from ..core.paths import documents_dir

PLAN = [("comentario", 3), ("teoria", 1), ("criacao:resenha", 1), ("criacao:dossie", 1), ("criacao:fanart", 1),
        ("criacao:misterio", 1), ("wiki", 1), ("argumento", 1), ("dm", 1)]
KIND_LABELS = {"comentario": "Comentário num trecho", "teoria": "Teoria", "criacao:resenha": "Resenha",
               "criacao:dossie": "Dossiê", "criacao:fanart": "Fanart (descrição e elementos)",
               "criacao:misterio": "Mistério", "wiki": "Verbete da Wiki", "argumento": "Argumento de debate",
               "dm": "Resposta a mensagem privada"}
TEXT_KEYS = ("titulo", "texto", "hipotese", "argumento", "resumo", "pergunta", "legenda", "divergencia", "premissas",
             "resultado")


class EvalError(Exception):
    pass


@dataclass
class Item:
    kind: str
    reader: str
    profile: str
    seconds: float = 0.0
    status: str = ""
    text: str = ""
    reason: str = ""
    attempts: int = 0


@dataclass
class Report:
    items: list[Item] = field(default_factory=list)
    model: str = ""
    started: str = ""
    path: Path | None = None
    cancelled: bool = False

    @property
    def accepted(self) -> int:
        return sum(1 for i in self.items if i.status == "aceito")

    @property
    def mean_seconds(self) -> float:
        done = [i.seconds for i in self.items if i.status in ("aceito", "recusado")]
        return sum(done) / len(done) if done else 0.0


class _Recorder:
    """Guarda o que o modelo respondeu (cada tentativa) sem mudar nada no caminho normal."""

    def __init__(self, inner) -> None:
        self.inner = inner
        self.raw: list[str] = []

    def chat(self, messages, seed=None):
        out = self.inner.chat(messages, seed)
        self.raw.append(out)
        return out

    def model_label(self) -> str:
        f = getattr(self.inner, "model_label", None)
        return f() if f else "modelo"


def _readable(raw: str) -> str:
    from ..community.generation import parse
    try:
        data = parse(raw)
    except Exception:  # noqa: BLE001
        return raw.strip()[:1200]
    parts = []
    for k in TEXT_KEYS:
        v = data.get(k)
        if v:
            parts.append(f"{k}: {v}")
    if data.get("secoes"):
        parts += [f"seção: {s.get('titulo', '')} — {s.get('texto', '')}" for s in data["secoes"]]
    if data.get("afirmacoes"):
        parts += [f"afirmação ({a.get('tipo', '')}): {a.get('texto', '')}" for a in data["afirmacoes"]]
    if data.get("elementos"):
        parts.append("elementos: " + ", ".join(map(str, data["elementos"])))
    if data.get("citacao"):
        parts.append(f"citação: “{data['citacao']}”")
    return "\n".join(parts) or json.dumps(data, ensure_ascii=False)[:1200]


def _hardware() -> str:
    mem = ""
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem = f"{int(line.split()[1]) / 1024 / 1024:.0f} GB de RAM"
    except OSError:
        pass
    return f"{os.cpu_count()} núcleos lógicos" + (f", {mem}" if mem else "")


def evaluate(community_path: Path, provider, progress: Callable[[int, int, str], None] | None = None,
             cancel: Callable[[], bool] = lambda: False, out_dir: Path | None = None, seed: int = 7) -> Report:
    from ..community import culture, generation as gen
    from ..community.population import describe, reader
    from ..community.store import CommunityStore
    tmp = Path(tempfile.mkdtemp(prefix="noria-avaliacao-"))
    rep = Report(started=datetime.now().strftime("%d/%m/%Y %H:%M"))
    rec = _Recorder(provider)
    rep.model = rec.model_label()
    try:
        src = CommunityStore(community_path)
        src.backup_to(tmp / "avaliacao.noria")
        src.close()
        store = CommunityStore(tmp / "avaliacao.noria")
        store.x("DELETE FROM generation_jobs")
        store.set_paused(False)
        rows = store.q("SELECT rp.reader_uid, rp.publication_uid, rp.version_uid, p.work_uid FROM reader_progress rp "
                       "JOIN readers r ON r.uid = rp.reader_uid JOIN publications p ON p.uid = rp.publication_uid "
                       "WHERE rp.status = 'concluido' AND r.tier IN ('A', 'B') ORDER BY rp.finished_sim DESC LIMIT 300")
        if not rows:
            raise EvalError("Ainda ninguém terminou de ler: publique um capítulo, cadastre leitores e avance o tempo "
                            "na comunidade antes de testar.")
        rng = random.Random(seed)
        rows = [dict(r) for r in rows]
        rng.shuffle(rows)
        now = store.sim_time()
        jobs: list[tuple[str, dict]] = []
        i = 0
        for kind, n in PLAN:
            for _ in range(n):
                r = rows[i % len(rows)]
                i += 1
                parent, suffix = None, "avaliacao"
                if kind == "wiki":
                    terms = culture.suggest_terms(store, r["work_uid"]) or ["Protagonista"]
                    parent = culture.request_page(store, r["work_uid"], terms[0])
                elif kind == "argumento":
                    parent = culture.create_debate(store, r["work_uid"], "O que pesa mais nesta história até agora: a "
                                                   "coragem ou o medo?", "A coragem", "O medo", kind="interpretacao",
                                                   publication_uid=r["publication_uid"])
                    suffix = "1|a"
                elif kind == "dm":
                    mid = culture.send_message(store, r["reader_uid"], "Oi! O que você achou do último capítulo que "
                                                                       "leu? Pode ser sincero.")
                    suffix = str(mid)
                if gen.schedule_job(store, kind, r["reader_uid"], r["publication_uid"], r["version_uid"], now,
                                    parent_uid=parent, key_suffix=suffix):
                    job = store.one("SELECT * FROM generation_jobs ORDER BY rowid DESC LIMIT 1")
                    jobs.append((kind, dict(job)))
        for n, (kind, job) in enumerate(jobs):
            if cancel():
                rep.cancelled = True
                break
            rd = reader(store, job["reader_uid"]) or {}
            it = Item(kind, rd.get("handle", "?"), describe(rd) if rd else "")
            if progress:
                progress(n, len(jobs), f"{KIND_LABELS.get(kind, kind)} de @{it.reader}")
            before = len(rec.raw)
            t0 = time.monotonic()
            try:
                uid = gen.run_job(store, rec, job)
                it.status = "aceito" if uid else "recusado"
            except Exception as exc:  # noqa: BLE001 — servidor fora do ar, tempo esgotado…
                it.status = "erro"
                it.reason = str(exc)[:300]
            it.seconds = time.monotonic() - t0
            it.attempts = len(rec.raw) - before
            if rec.raw[before:]:
                it.text = _readable(rec.raw[-1])
            if it.status == "recusado":
                it.reason = store.val("SELECT error FROM generation_jobs WHERE uid = ?", (job["uid"],), "") or ""
            rep.items.append(it)
        if progress:
            progress(len(jobs), len(jobs), "Pronto")
        store.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rep.path = write_report(rep, out_dir)
    return rep


def write_report(rep: Report, out_dir: Path | None = None) -> Path:
    folder = out_dir or (documents_dir() / "NÓRIA" / "Relatórios")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"avaliacao-ia-{datetime.now().strftime('%Y%m%d-%H%M%S')}.md"
    lines = [f"# Teste da IA local — {rep.started}", "",
             f"- Modelo: {rep.model}", f"- Computador: {_hardware()}",
             f"- Textos pedidos: {len(rep.items)} · aceitos pela verificação: {rep.accepted} · tempo médio: "
             f"{rep.mean_seconds:.0f} s" + (" · **interrompido**" if rep.cancelled else ""), "",
             "Feito numa cópia descartável da comunidade (nada aparece para os leitores).", "",
             "## Como avaliar (marque à mão)", "",
             "- [ ] Os leitores soam como pessoas diferentes (perfil, vocabulário, opinião)?",
             "- [ ] As citações e referências estão certas e fazem sentido?",
             "- [ ] Nenhum texto conta algo que o leitor ainda não leu?",
             "- [ ] O português está natural (sem tradução, sem jargão de IA)?",
             "- [ ] O tempo por texto é aceitável no seu uso?", ""]
    for n, it in enumerate(rep.items, 1):
        lines += [f"## {n}. {KIND_LABELS.get(it.kind, it.kind)} — @{it.reader}", "",
                  f"- Resultado: **{it.status}** em {it.seconds:.0f} s ({it.attempts} tentativa(s))"
                  + (f" — motivo: {it.reason}" if it.reason else ""),
                  f"- Perfil: {it.profile}", "", "```", it.text or "(sem resposta)", "```", "",
                  "Nota (1–5): ___  Comentário: ________________", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
