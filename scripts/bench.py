"""Benchmark reproduzível do núcleo e da interface do NÓRIA.

Cria um universo sintético descartável (num diretório temporário, nunca nos seus projetos) e mede:
abertura do projeto, pesquisa global, exportação PDF de um livro, memória e abertura pela interface.

Uso:
    QT_QPA_PLATFORM=offscreen python scripts/bench.py [--words 300000] [--out resultado.json]

Os números dependem da máquina. Compare sempre antes/depois na MESMA máquina.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

VOCAB = ("a o e de que do da em um uma para com não os as se na no por mais dos das como mas foi ao ele ela "
         "seu sua ou quando muito nos já eu também só pelo pela até isso entre depois sem mesmo aos seus "
         "quem nas me esse eles você essa num nem suas meu às minha numa pelos elas qual nós lhe deles "
         "essas esses pelas este dele tu te vocês vos lhes meus minhas tua teu nossa nosso vento noite "
         "cidade império rei rainha espada livro biblioteca torre rio montanha floresta sombra luz fogo "
         "água pedra memória segredo promessa caminho porta janela carta conselho guerra paz magia esfera "
         "corrupção guardião viajante estrela lua sol mar navio porto ponte muralha castelo aldeia "
         "mercado ferreiro soldado capitão sacerdote ladrão herdeira mapa chave anel coroa trono sangue "
         "silêncio grito sussurro olhar mão rosto voz passo tempo ano dia manhã tarde inverno verão "
         "olhou disse pensou correu caiu levantou abriu fechou guardou perdeu encontrou lembrou esqueceu "
         "antigo novo escuro claro frio quente longo breve estranho velho jovem cansado ferido calmo").split()


def rss_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def paragraphs(rng: random.Random, words: int) -> tuple[str, str]:
    out_html, out_plain, left = [], [], words
    while left > 0:
        n = min(left, rng.randint(40, 120))
        ws = [rng.choice(VOCAB) for _ in range(n)]
        ws[0] = ws[0].capitalize()
        text = " ".join(ws) + "."
        out_html.append(f"<p>{text}</p>")
        out_plain.append(text)
        left -= n
    return "".join(out_html), "\n".join(out_plain)


def populate(project, total_words: int, rng: random.Random) -> dict:
    m = project.manuscript
    books = 3
    chapters_per_book = 25
    per_chapter = max(50, total_words // (books * chapters_per_book))
    first_book = m.books()[0]["id"] if m.books() else m.create("book", None, "Livro 1")
    book_ids = [first_book]
    for i in range(2, books + 1):
        book_ids.append(m.create("book", None, f"Livro {i}"))
    for b in book_ids:
        existing = m.children(b)
        for c in range(chapters_per_book):
            cid = existing[0]["id"] if (c == 0 and existing) else m.create("chapter", b, f"Capítulo {c + 1}")
            html, plain = paragraphs(rng, per_chapter)
            m.save_content(cid, html, plain, count_progress=False)
    enc = project.encyclopedia
    cats = [c["id"] for c in enc.categories()]
    for i in range(200):
        eid = enc.create(cats[i % len(cats)], f"Registro {i} {rng.choice(VOCAB)}")
        enc.update(eid, summary=" ".join(rng.choice(VOCAB) for _ in range(12)))
    t = project.timeline
    tl = t.ensure_default()
    for i in range(150):
        t.create(tl, f"Acontecimento {i}", rng.randint(-3000, 900), description=" ".join(
            rng.choice(VOCAB) for _ in range(20)))
    return {"books": book_ids}


def bench(total_words: int, ui: bool) -> dict:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    tmp = Path(tempfile.mkdtemp(prefix="noria-bench-"))
    os.environ["XDG_CONFIG_HOME"] = str(tmp / "config")
    os.environ["XDG_DATA_HOME"] = str(tmp / "data")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(["noria-bench"])
    from noria import __version__
    from noria.core.project import Project
    from noria.ui import fonts
    fonts.load()

    res: dict = {"version": __version__, "python": platform.python_version(), "machine": platform.machine(),
                 "cpu": platform.processor() or platform.machine(), "system": platform.platform(),
                 "words_target": total_words, "rss_start_mb": rss_mb()}
    rng = random.Random(1234)
    t0 = time.perf_counter()
    p = Project.create(tmp / "projetos", "Bench", template="book")
    meta = populate(p, total_words, rng)
    res["populate_s"] = round(time.perf_counter() - t0, 2)
    res["words_real"] = p.manuscript.total_words()
    folder = p.folder
    p.close()
    res["db_mb"] = round((folder / "projeto.noria").stat().st_size / 1e6, 1)

    t0 = time.perf_counter()
    p = Project.open(folder)
    res["open_core_s"] = round(time.perf_counter() - t0, 3)
    res["rss_after_open_mb"] = rss_mb()

    queries = ["biblioteca", "segredo do rei", "\"vento uivava\"", "corrupção", "ferreiro", "Registro 17",
               "acontecimento", "porto navio", "esfera", "olhou"]
    times = []
    for _ in range(3):
        for q in queries:
            t0 = time.perf_counter()
            p.search.search(q)
            times.append((time.perf_counter() - t0) * 1000)
    res["search_ms_median"] = round(statistics.median(times), 1)
    res["search_ms_p95"] = round(sorted(times)[int(len(times) * 0.95) - 1], 1)

    from noria.export import ExportOptions, write
    from noria.export.builders import build
    opts = ExportOptions()
    opts.fmt = "pdf"
    book = meta["books"][0]
    t0 = time.perf_counter()
    doc = build(p, ("node", book), opts)
    write(doc, tmp / "livro.pdf", opts)
    res["pdf_book_s"] = round(time.perf_counter() - t0, 2)
    res["pdf_book_words"] = p.manuscript.subtree_words(book)
    p.close()

    if ui:
        from noria.core.config import Config
        from noria.ui.main_window import MainWindow
        from noria.ui.theme import theme
        cfg = Config()
        cfg.set("offer_tour", False)
        theme.apply("dark")
        win = MainWindow(cfg)
        win.resize(1366, 768)
        win.show()
        app.processEvents()
        t0 = time.perf_counter()
        win.open_project(folder)
        app.processEvents()
        res["open_ui_s"] = round(time.perf_counter() - t0, 3)
        res["rss_ui_mb"] = rss_mb()
        win.close_project()
        app.processEvents()
        win.close()
    res["rss_end_mb"] = rss_mb()
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", type=int, default=300_000)
    ap.add_argument("--no-ui", action="store_true")
    ap.add_argument("--out", type=str, default="")
    a = ap.parse_args()
    res = bench(a.words, not a.no_ui)
    text = json.dumps(res, ensure_ascii=False, indent=2)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    raise SystemExit(main())
