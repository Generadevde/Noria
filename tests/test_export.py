import zipfile
import xml.etree.ElementTree as ET

import pytest

from noria.export import ExportOptions, write
from noria.export.builders import build, html_to_blocks

RICH = ("<h2>Um título interno</h2><p>Era uma vez <b>negrito</b>, <i>itálico</i> e <u>sublinhado</u> com "
        "[[Ária Valente]] e [[Valdor|a cidade]].</p><p>Segundo parágrafo &amp; símbolos &lt;especiais&gt;.</p>"
        "<p align=\"center\">* * *</p><p>Depois do separador.</p><ul><li>item um</li><li>item dois</li></ul>"
        "<ol><li>primeiro</li></ol><blockquote>uma citação</blockquote>")


@pytest.fixture
def universe(project, sample_image):
    m = project.manuscript
    b1 = m.books()[0]["id"]
    m.set_prop(b1, "subtitle", "Volume um")
    m.set_prop(b1, "author", "J. A. Oliveira")
    ch1 = m.children(b1)[0]["id"]
    m.save_content(ch1, RICH, "texto")
    part = m.create("part", b1, "Parte II")
    ch2 = m.create("chapter", part, "A travessia")
    s1 = m.create("scene", ch2, "Cena do porto")
    m.save_content(s1, "<p>Cena um no porto.</p>", "Cena um no porto.")
    s2 = m.create("scene", ch2, "Cena da tempestade")
    m.save_content(s2, "<p>Cena dois na tempestade.</p>", "Cena dois na tempestade.")
    hidden = m.create("chapter", b1, "Capítulo oculto")
    m.save_content(hidden, "<p>não deve sair</p>", "não deve sair")
    m.update(hidden, include_export=False)
    enc = project.encyclopedia
    chars = enc.category_by_key("characters")["id"]
    aria = enc.create(chars, "Ária Valente")
    enc.update(aria, summary="Guardiã da roda")
    enc.set_field(aria, "age", "27")
    mid, _ = project.media.import_file(sample_image)
    enc.update(aria, image_id=mid)
    t = project.timeline
    ev = t.create(t.ensure_default(), "Fundação de Valdor", 12, description="A cidade nasce.")
    t.set_participants(ev, [aria])
    return {"book": b1, "ch1": ch1, "part": part, "ch2": ch2, "aria": aria, "chars": chars}


def test_html_to_blocks(qapp):
    blocks = html_to_blocks(RICH, "* * *", heading_shift=1)
    kinds = [b.kind for b in blocks]
    assert kinds[:3] == ["h", "p", "p"] and "break" in kinds and kinds.count("li") == 3 and "quote" in kinds
    assert blocks[0].level == 3
    p1 = blocks[1]
    assert any(r.b and r.text == "negrito" for r in p1.runs)
    assert "Ária Valente" in p1.text and "a cidade" in p1.text and "[[" not in p1.text
    assert blocks[1].first and not blocks[2].first
    after = blocks[kinds.index("break") + 1]
    assert after.first


def _pdf_text(page):
    import re
    return re.sub(r"[ \t]+", " ", page.extract_text())


def _opts(fmt, **kw):
    o = ExportOptions(fmt=fmt)
    for k, v in kw.items():
        setattr(o, k, v)
    return o


def test_book_structure(project, universe):
    doc = build(project, ("node", universe["book"]), _opts("txt"))
    heads = [b.text for b in doc.headings()]
    assert heads == ["Capítulo 1", "Parte II", "A travessia"]
    assert doc.subtitle == "Volume um" and doc.author == "J. A. Oliveira"
    texts = " ".join(b.text for b in doc.blocks)
    assert "não deve sair" not in texts
    assert "Cena um no porto." in texts and "Cena dois" in texts
    breaks = [b for b in doc.blocks if b.kind == "break"]
    assert len(breaks) == 2  # separador do texto + entre as duas cenas
    numbered = build(project, ("node", universe["book"]), _opts("txt", numbered_chapters=True))
    assert numbered.headings()[2].text == "Capítulo 2: A travessia"


@pytest.mark.parametrize("fmt", ["txt", "md"])
def test_text_formats(project, universe, tmp_path, fmt):
    out = tmp_path / f"livro.{fmt}"
    doc = build(project, ("node", universe["book"]), _opts(fmt))
    write(doc, out, _opts(fmt))
    text = out.read_text(encoding="utf-8")
    assert "A travessia" in text and "Cena dois na tempestade." in text
    if fmt == "md":
        assert "**negrito**" in text and "*itálico*" in text and "> uma citação" in text and "- item um" in text


def test_docx(project, universe, tmp_path):
    docx = pytest.importorskip("docx")
    out = tmp_path / "livro.docx"
    o = _opts("docx", page_size="A5", mirror=True)
    write(build(project, ("node", universe["book"]), o), out, o)
    with zipfile.ZipFile(out) as z:
        for name in z.namelist():
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(z.read(name))  # XML bem formado
    d = docx.Document(str(out))
    texts = [p.text for p in d.paragraphs]
    styles = {p.style.name for p in d.paragraphs}
    assert "As Sete Esferas" not in texts  # o livro se chama A Roda
    assert "A Roda" in texts and "Volume um" in texts
    assert "A travessia" in texts and "heading 1" in {s.lower() for s in styles}
    assert any("negrito" in p.text for p in d.paragraphs)
    sec = d.sections[0]
    assert abs(sec.page_width.mm - 148) < 1 and abs(sec.page_height.mm - 210) < 1


def test_docx_sheet_with_image(project, universe, tmp_path):
    docx = pytest.importorskip("docx")
    out = tmp_path / "ficha.docx"
    o = _opts("docx")
    write(build(project, ("entry", universe["aria"]), o), out, o)
    d = docx.Document(str(out))
    assert len(d.inline_shapes) == 1
    assert any("Idade" in p.text and "27" in p.text for p in d.paragraphs)


def test_pdf(project, universe, tmp_path):
    pypdf = pytest.importorskip("pypdf")
    out = tmp_path / "livro.pdf"
    o = _opts("pdf", page_size="A5", toc=True, title_page=True)
    write(build(project, ("node", universe["book"]), o), out, o)
    r = pypdf.PdfReader(str(out))
    assert len(r.pages) >= 4
    page0 = _pdf_text(r.pages[0])
    assert "A Roda" in page0
    toc_page = _pdf_text(r.pages[1])
    assert "Sumário" in toc_page and "A travessia" in toc_page
    full = "\n".join(_pdf_text(p) for p in r.pages)
    assert "Cena dois na tempestade." in full and "não deve sair" not in full
    # o número de página do sumário aponta para a página certa
    import re
    m = re.search(r"A travessia\s*(\d+)", toc_page)
    assert m, toc_page
    target = int(m.group(1))
    assert "A travessia" in _pdf_text(r.pages[target - 1])
    w = float(r.pages[0].mediabox.width) / 72 * 25.4
    assert abs(w - 148) < 1


def test_pdf_timeline_and_encyclopedia(project, universe, tmp_path):
    pypdf = pytest.importorskip("pypdf")
    for target in (("timeline", None), ("encyclopedia",), ("project",)):
        out = tmp_path / f"{target[0]}.pdf"
        o = _opts("pdf", appendix_encyclopedia=True, appendix_timeline=True)
        write(build(project, target, o), out, o)
        text = "\n".join(_pdf_text(p) for p in pypdf.PdfReader(str(out)).pages)
        assert "Fundação de Valdor" in text or target[0] == "encyclopedia"
        if target[0] != "timeline":
            assert "Ária Valente" in text


def test_epub(project, universe, tmp_path):
    out = tmp_path / "livro.epub"
    project.update_info(cover_id=project.media.list()[0]["id"])
    o = _opts("epub")
    write(build(project, ("project",), o), out, o)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert names[0] == "mimetype"
        assert z.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
        assert z.read("mimetype") == b"application/epub+zip"
        for n in names:
            if n.endswith((".xhtml", ".opf", ".ncx", ".xml")):
                ET.fromstring(z.read(n))
        opf = z.read("OEBPS/content.opf").decode()
        assert 'properties="cover-image"' in opf and "Literata-Regular.ttf" in opf
        nav = z.read("OEBPS/nav.xhtml").decode()
        assert "A travessia" in nav and "Parte II" in nav
        allx = "".join(z.read(n).decode() for n in names if n.endswith(".xhtml"))
        assert "<strong>negrito</strong>" in allx and "Cena dois na tempestade." in allx
