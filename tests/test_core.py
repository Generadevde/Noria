import json
import sqlite3
import zipfile

import pytest

from noria.core import backup, integrity
from noria.core.project import DB_FILE, LOCK_FILE, Project, ProjectLockedError
from noria.core.text import count_words, fold, html_to_plain


# ---- texto -------------------------------------------------------------------
def test_count_words_portuguese():
    assert count_words("O guarda-chuva d'água — de João, 3 vezes!") == 7
    assert count_words("") == 0
    assert count_words("Olá\nmundo") == 2


def test_fold_preserves_length():
    s = "Coração AÇÃO Ñandú ẞ İstanbul"
    assert len(fold(s)) == len(s)
    assert fold("Coração") == "coracao"


def test_html_to_plain_skips_style():
    html = "<html><head><style>p{}</style></head><body><p>Um</p><p>Dois &amp; três</p></body></html>"
    assert html_to_plain(html) == "Um\nDois & três"


# ---- projeto -----------------------------------------------------------------
def test_create_and_reopen(project, tmp_path):
    folder = project.folder
    assert (folder / DB_FILE).exists()
    assert (folder / LOCK_FILE).exists()
    books = project.manuscript.books()
    assert len(books) == 1 and books[0]["title"] == "A Roda"
    assert len(project.encyclopedia.categories()) == 6
    project.close()
    assert not (folder / LOCK_FILE).exists()
    p2 = Project.open(folder)
    assert p2.name == "A Roda"
    assert not p2.unclean_shutdown
    p2.close()


def test_lock_detects_other_instance_and_crash(project):
    folder = project.folder
    # simula outra instância viva (o próprio processo pai do pytest existe)
    import os
    import socket
    (folder / LOCK_FILE).write_text(json.dumps({"pid": os.getppid(), "host": socket.gethostname()}))
    with pytest.raises(ProjectLockedError):
        Project.open(folder)
    # simula queda: pid inexistente
    (folder / LOCK_FILE).write_text(json.dumps({"pid": 999999, "host": socket.gethostname()}))
    project.db.close()
    project.closed = True
    p2 = Project.open(folder)
    assert p2.unclean_shutdown
    p2.close()


def test_settings_roundtrip(project):
    project.set_setting("daily_goal", 750)
    ed = dict(project.setting("editor"))
    ed["size"] = 15
    project.set_setting("editor", ed)
    folder = project.folder
    project.close()
    p = Project.open(folder)
    assert p.setting("daily_goal") == 750
    assert p.setting("editor")["size"] == 15
    assert p.setting("editor")["font"] == "Literata"  # padrão preservado
    p.close()


# ---- manuscrito --------------------------------------------------------------
def test_manuscript_structure_rules(project):
    m = project.manuscript
    book = m.books()[0]["id"]
    part = m.create("part", book, "Parte I")
    ch = m.create("chapter", part, "O começo")
    sc = m.create("scene", ch)
    assert m.get(sc)["title"] == "Cena 1"
    with pytest.raises(ValueError):
        m.create("scene", book)
    with pytest.raises(ValueError):
        m.create("book", ch)
    draft = m.create("draft", None)
    assert m.get(draft)["section"] == "drafts"
    with pytest.raises(ValueError):
        m.move(ch, ch, 0)
    with pytest.raises(ValueError):
        m.move(part, ch, 0)


def test_move_and_order(project):
    m = project.manuscript
    book = m.books()[0]["id"]
    c1 = m.children(book)[0]["id"]
    c2 = m.create("chapter", book, "Dois")
    c3 = m.create("chapter", book, "Três")
    m.move(c3, book, 0)
    assert [c["id"] for c in m.children(book)] == [c3, c1, c2]
    book2 = m.create("book", None, "Livro 2")
    m.move(c1, book2, 0)
    assert [c["id"] for c in m.children(book2)] == [c1]
    # mover rascunho para dentro de livro é proibido sem converter
    d = m.create("draft", None, "Ideia solta")
    with pytest.raises(ValueError):
        m.move(d, book, 0)
    m.convert(d, "chapter")
    assert m.get(d)["kind"] == "chapter"
    assert m.get(d)["section"] == "manuscript"


def test_save_content_counts_revisions_and_protection(project):
    m = project.manuscript
    ch = m.children(m.books()[0]["id"])[0]["id"]
    text = " ".join(["palavra"] * 400)
    r = m.save_content(ch, f"<p>{text}</p>", text)
    assert r["words"] == 400
    assert project.stats.today() == 400
    assert len(project.revisions.list("node", ch)) == 1
    text2 = text + " mais dez palavras novas aqui para testar a proteção ok"
    m.save_content(ch, f"<p>{text2}</p>", text2)
    assert len(project.revisions.list("node", ch)) == 1  # intervalo mínimo entre versões
    # apaga quase tudo: deve guardar a versão anterior antes
    m.save_content(ch, "<p>fim</p>", "fim")
    revs = project.revisions.list("node", ch)
    assert any(r["reason"] == "antes de grande remoção" and r["word_count"] == 410 for r in revs)
    assert m.get(ch)["word_count"] == 1
    # versão manual e restauração
    rid = [r for r in revs if r["word_count"] == 400][0]["id"]
    assert project.revisions.get(rid)["content"].startswith("<p>palavra")


def test_trash_restore_delete(project):
    m = project.manuscript
    book = m.books()[0]["id"]
    ch = m.children(book)[0]["id"]
    sc = m.create("scene", ch, "Cena perdida")
    m.save_content(sc, "<p>texto importante</p>", "texto importante")
    entry = project.encyclopedia.create(project.encyclopedia.category_by_key("characters")["id"], "Aria")
    project.relations.add("entry", entry, "aparece em", "node", sc)
    m.trash(ch)
    assert m.is_active(sc) is False
    assert not project.search.search("importante")
    assert project.relations.for_item("entry", entry) == []
    items = project.trash_items()
    assert [i for i in items if i["type"] == "node" and i["id"] == ch]
    project.restore_item("node", ch)
    assert m.is_active(sc)
    assert project.search.search("importante")
    assert len(project.relations.for_item("entry", entry)) == 1
    m.trash(ch)
    project.delete_item("node", ch)
    assert m.get(sc) is None
    assert project.relations.raw_for("entry", entry) == []


def test_restore_child_when_parent_gone(project):
    m = project.manuscript
    book = m.books()[0]["id"]
    ch = m.children(book)[0]["id"]
    sc = m.create("scene", ch, "Órfã")
    m.trash(sc)
    m.trash(ch)
    m.delete_permanently(ch)  # apaga também a cena (cascata)
    assert m.get(sc) is None
    sc2 = m.create("scene", m.create("chapter", book), "Outra")
    parent = m.get(sc2)["parent_id"]
    m.trash(sc2)
    m.trash(parent)
    m.restore(sc2)  # pai continua na lixeira → vai para outro capítulo ativo
    assert m.is_active(sc2)


def test_duplicate_subtree(project):
    m = project.manuscript
    book = m.books()[0]["id"]
    ch = m.children(book)[0]["id"]
    m.create("scene", ch, "A")
    m.create("scene", ch, "B")
    dup = m.duplicate(ch)
    assert [c["title"] for c in m.children(dup)] == ["A", "B"]


# ---- enciclopédia, relações, notas, cronologia -----------------------------------
def test_encyclopedia_and_links(project):
    enc = project.encyclopedia
    chars = enc.category_by_key("characters")["id"]
    places = enc.category_by_key("places")["id"]
    aria = enc.create(chars, "Ária Valente")
    enc.update(aria, aliases="Ari, A Ruiva", summary="Guardiã da roda")
    enc.set_field(aria, "age", "27")
    city = enc.create(places, "Valdor")
    project.relations.add("entry", aria, "mora em", "entry", city)
    rels = project.relations.for_item("entry", city)
    assert rels[0].label == "mora em" and not rels[0].outgoing and rels[0].other_title == "Ária Valente"
    assert enc.find_by_name("aria valente")["id"] == aria
    assert enc.find_by_name("a ruiva")["id"] == aria
    res = project.search.search("guardia")
    assert res and res[0].kind == "entry"
    # categoria personalizada
    cid = enc.create_category("Navios", "ship", "#123456", [{"key": "porto", "label": "Porto", "type": "short"}])
    nav = enc.create(cid, "Albatroz")
    enc.set_field(nav, "porto", "Valdor")
    assert project.search.search("porto valdor")
    enc.trash_category(cid)
    assert not project.search.search("albatroz")
    project.restore_item("category", cid)
    assert project.search.search("albatroz")


def test_wiki_mentions(project):
    m = project.manuscript
    ch = m.children(m.books()[0]["id"])[0]["id"]
    m.save_content(ch, "<p>Então [[Ária Valente]] chegou.</p>", "Então [[Ária Valente]] chegou.")
    found = project.search.mentions(["Ária Valente"])
    assert ("node", ch) in [(k, i) for k, i, _ in found]
    assert project.search.mentions(["Ária"]) == []  # nome parcial não conta


def test_notes_and_links(project):
    n = project.notes
    folder = n.create("folder", None, title="Pesquisa")
    note = n.create("note", folder, "pesquisa", "Moinhos medievais")
    n.save_content(note, "<p>As nórias elevavam água.</p>", "As nórias elevavam água.")
    ch = project.manuscript.children(project.manuscript.books()[0]["id"])[0]["id"]
    n.link(note, "node", ch)
    linked = n.linked_to("node", ch)
    assert linked and linked[0]["id"] == note
    assert project.search.search("norias")[0].kind == "note"
    todo = n.create("note", None, "tarefas", "Revisões")
    assert "unchecked" in n.get(todo)["content"]
    n.trash(folder)
    assert not n.is_active(note)
    n.restore(folder)
    assert n.is_active(note)


def test_timeline(project):
    t = project.timeline
    main = t.ensure_default()
    other = t.create_timeline("Linha da Corrupção")
    t.create_era("Era das Rodas", 0, 500, timeline_id=None)
    e1 = t.create(main, "Fundação de Valdor", 12)
    e2 = t.create(other, "Queda", -40, category="Catástrofe")
    e3 = t.create(main, "Batalha", 12, 3, 4)
    assert [e["id"] for e in t.events()] == [e2, e1, e3]
    assert t.era_for(100)["name"] == "Era das Rodas"
    assert t.era_for(-40) is None
    chars = project.encyclopedia.category_by_key("characters")["id"]
    aria = project.encyclopedia.create(chars, "Ária")
    t.set_participants(e3, [aria])
    assert t.participants(e3) == [aria]
    assert project.search.search("batalha aria")
    rel = project.relations.for_item("entry", aria)
    assert rel and rel[0].other == ("event", e3)
    t.trash_timeline(other)
    assert [e["id"] for e in t.events()] == [e1, e3]


def test_media_dedup_and_links(project, sample_image):
    mid, new = project.media.import_file(sample_image, category="Mapas")
    assert new
    mid2, new2 = project.media.import_file(sample_image)
    assert mid2 == mid and not new2
    m = project.media.get(mid)
    assert m["width"] == 640 and m["height"] == 400
    assert project.media.thumb_path(mid).exists()
    chars = project.encyclopedia.category_by_key("characters")["id"]
    e = project.encyclopedia.create(chars, "Ária")
    project.media.link(mid, "entry", e)
    assert [x["id"] for x in project.media.for_target("entry", e)] == [mid]
    project.media.trash(mid)
    assert project.media.for_target("entry", e) == []
    project.media.restore(mid)
    project.media.delete_permanently(mid)
    assert not (project.folder / m["rel_path"]).exists()


# ---- pesquisa -----------------------------------------------------------------
def test_search_accents_phrases_and_kinds(project):
    m = project.manuscript
    ch = m.children(m.books()[0]["id"])[0]["id"]
    m.save_content(ch, "<p>O coração da roda girava.</p>", "O coração da roda girava.")
    r = project.search.search("CORACAO")
    assert r and r[0].ref_id == ch and r[0].highlights
    assert project.search.search('"da roda"')
    assert not project.search.search('"roda da"')
    assert not project.search.search("coracao", kinds={"entry"})
    assert project.search.titles("cap")[0].title == "Capítulo 1"
    assert project.search.search("100%") == []


# ---- backup, exportação e restauração ----------------------------------------
def test_auto_backup_and_restore(project, tmp_path):
    m = project.manuscript
    ch = m.children(m.books()[0]["id"])[0]["id"]
    m.save_content(ch, "<p>versão um</p>", "versão um")
    b = backup.auto_backup(project, "teste", keep=5)
    assert b.exists() and backup.read_manifest(b)["reason"] == "teste"
    m.save_content(ch, "<p>versão dois</p>", "versão dois")
    folder = project.folder
    project.close()
    safety = backup.restore_backup(folder, b)
    assert safety.exists()
    p = Project.open(folder)
    assert "versão um" in p.manuscript.get(ch)["content"]
    p.close()


def test_prune_backups(project):
    for i in range(6):
        backup.auto_backup(project, f"b{i}", keep=3)
    assert len(backup.list_backups(project.folder)) == 3


def test_export_import_archive(project, tmp_path, sample_image):
    project.media.import_file(sample_image)
    arch = backup.export_archive(project, tmp_path / "saida" / "copia")
    assert arch.suffix == ".zip"
    with zipfile.ZipFile(arch) as zf:
        names = zf.namelist()
    assert DB_FILE in names and any(n.startswith("midia/") for n in names)
    assert not any("miniaturas" in n for n in names)
    folder = backup.import_archive(arch, tmp_path / "importados")
    p = Project.open(folder)
    assert p.name == "A Roda"
    assert len(p.media.list()) == 1
    assert p.media.abs_path(p.media.list()[0]).exists()
    p.close()


def test_import_rejects_unsafe_zip(tmp_path):
    bad = tmp_path / "ruim.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("noria-manifest.json", json.dumps({"app": "NÓRIA", "name": "x"}))
        zf.writestr("../fora.txt", "x")
    with pytest.raises(Exception):
        backup.import_archive(bad, tmp_path / "dest")
    assert not (tmp_path / "fora.txt").exists()


# ---- integridade --------------------------------------------------------------
def test_integrity_detects_and_repairs(project, sample_image):
    rep = integrity.check(project)
    assert rep.ok, [i.message for i in rep.issues]
    db = project.db
    db.execute("UPDATE nodes SET word_count = 999 WHERE kind = 'chapter'")
    db.execute("INSERT INTO relations (src_type, src_id, label, dst_type, dst_id, created_at) "
               "VALUES ('entry', 9999, 'x', 'node', 1, '2026-01-01')")
    db.execute("DELETE FROM search_index")
    mid, _ = project.media.import_file(sample_image)
    path = project.media.abs_path(mid)
    stray = path.parent / "solto.png"
    stray.write_bytes(path.read_bytes() + b"x")
    rep = integrity.check(project)
    msgs = " ".join(i.message for i in rep.issues)
    assert "palavras" in msgs and "relação" in msgs and "Índice" in msgs and "não estão cadastrados" in msgs
    integrity.repair(project, rep)
    rep2 = integrity.check(project)
    assert rep2.ok, [i.message for i in rep2.issues]
    assert any(m["category"] == "Recuperados" for m in project.media.list())


def test_database_survives_external_reader(project):
    # outro leitor (ex.: backup) não bloqueia gravações (WAL)
    other = sqlite3.connect(str(project.folder / DB_FILE))
    other.execute("BEGIN")
    other.execute("SELECT COUNT(*) FROM nodes").fetchone()
    m = project.manuscript
    ch = m.children(m.books()[0]["id"])[0]["id"]
    m.save_content(ch, "<p>ok</p>", "ok")
    other.rollback()
    other.close()


def test_universe_with_many_books(project):
    """Universo: personagens compartilhados entre livros, cronologia geral e por livro."""
    m, enc, t = project.manuscript, project.encyclopedia, project.timeline
    b1 = m.books()[0]["id"]
    b2 = m.create("book", None, "O Segundo Livro")
    chars = enc.category_by_key("characters")["id"]
    aria = enc.create(chars, "Ária")
    enc.set_field(aria, "importance", "Principal")
    bruno = enc.create(chars, "Bruno")
    enc.set_field(bruno, "importance", "Secundário")
    enc.set_books(aria, [b1, b2])
    enc.set_books(bruno, [b2])
    assert [e["name"] for e in enc.entries(chars, book_id=b1)] == ["Ária"]
    assert [e["name"] for e in enc.entries(chars, book_id=b2)] == ["Ária", "Bruno"]
    assert enc.entries(chars)[0]["fields"]["importance"] == "Principal"
    universe = t.ensure_default()
    tl_b2 = t.create_timeline("Cronologia do livro 2", book_id=b2)
    e1 = t.create(universe, "Criação do mundo", -1000)
    e2 = t.create(universe, "Guerra das Rodas", 10)
    e3 = t.create(tl_b2, "Bruno parte", 30)
    t.set_books(e2, [b1, b2])
    assert [e["id"] for e in t.events()] == [e1, e2, e3]
    assert [e["id"] for e in t.events(book_id=b1)] == [e2]
    assert [e["id"] for e in t.events(book_id=b2)] == [e2, e3]
    assert t.books(e2) == [b1, b2]
