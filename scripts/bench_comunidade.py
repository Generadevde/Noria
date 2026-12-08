"""Benchmark da comunidade (sem IA): avanço do relógio, consultas das páginas e tamanho do banco.

    python scripts/bench_comunidade.py --leitores 1000 --capitulos 20 --dias 14
Usa um diretório temporário; nunca toca nos seus projetos. Números dependem da máquina.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def rss_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    return 0.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--leitores", type=int, default=1000)
    ap.add_argument("--capitulos", type=int, default=20)
    ap.add_argument("--dias", type=int, default=14)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    from noria.community import petitions as pet
    from noria.community import population as popm
    from noria.community import simulation as sim
    from noria.community.store import CommunityStore
    tmp = Path(tempfile.mkdtemp(prefix="noria-bench-com-"))
    s = CommunityStore(tmp / "comunidade.noria")
    rng = random.Random(1)
    words = "vento noite livro porta luz sombra rei rio torre carta segredo forja fogo".split()
    work = {"project_uid": str(uuid.uuid4()), "project_name": "Bench", "work_uid": str(uuid.uuid4()),
            "title": "Obra de teste", "synopsis": ""}
    for i in range(a.capitulos):
        blocks = []
        off = 0
        for pos in range(60):
            text = " ".join(rng.choice(words) for _ in range(rng.randint(20, 70))) + "."
            blocks.append({"uid": str(uuid.uuid4()), "position": pos, "kind": "p", "html": text, "text": text,
                           "hash": str(pos), "offset": off})
            off += len(text) + 1
        wc = sum(len(b["text"].split()) for b in blocks)
        s.apply_projection("versao", {"work": work, "item": {"uid": str(uuid.uuid4()), "kind": "capitulo",
                                                              "title": f"Capítulo {i + 1}", "ordinal": i + 1,
                                                              "author_note": "", "status": "publicada"},
                                      "version": {"uid": str(uuid.uuid4()), "number": 1, "change": "primeira",
                                                  "title": f"Capítulo {i + 1}", "content_hash": str(i), "words": wc,
                                                  "note": "", "created_at": "2026-12-07T00:00:00"},
                                      "blocks": blocks})
    res = {"leitores": a.leitores, "capitulos": a.capitulos, "dias": a.dias}
    t0 = time.perf_counter()
    popm.create_population(s, a.leitores, seed=9)
    res["criar_populacao_s"] = round(time.perf_counter() - t0, 2)
    s.set_paused(False)
    pub0 = s.publications()[0]
    pet.create(s, work["work_uid"], "Mapa", "Um mapa público.", category="mapa", publication_uid=pub0["uid"])
    times = []
    for _ in range(a.dias):
        t0 = time.perf_counter()
        sim.advance(s, 24)
        times.append(time.perf_counter() - t0)
    res["avanco_1_dia_s_mediana"] = round(statistics.median(times), 3)
    res["avanco_1_dia_s_max"] = round(max(times), 3)
    qs = {
        "feed_40": ("SELECT * FROM activity_log ORDER BY sim_time DESC, id DESC LIMIT 40", ()),
        "estatisticas_publicacao": None,
        "leitores_pagina": ("SELECT r.*, (SELECT COUNT(*) FROM reader_progress rp WHERE rp.reader_uid = r.uid AND "
                            "rp.status = 'concluido') AS lidos FROM readers r ORDER BY r.tier LIMIT 40", ()),
    }
    for name, q in qs.items():
        t0 = time.perf_counter()
        for _ in range(20):
            if q is None:
                sim.reader_stats(s, pub0["uid"])
            else:
                s.q(*q)
        res[f"consulta_{name}_ms"] = round((time.perf_counter() - t0) * 1000 / 20, 2)
    res["progresso_registros"] = s.val("SELECT COUNT(*) FROM reader_progress")
    res["atividades_registradas"] = s.val("SELECT COUNT(*) FROM activity_log")
    res["assinaturas"] = s.val("SELECT COUNT(*) FROM petition_signatures")
    s.close()
    res["banco_mb"] = round(sum(f.stat().st_size for f in tmp.glob("comunidade.noria*")) / 1e6, 2)
    res["rss_mb"] = rss_mb()
    text = json.dumps(res, ensure_ascii=False, indent=2)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    raise SystemExit(main())
