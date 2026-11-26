"""EPUB 3 (compatível com leitores EPUB 2): capítulos separados, sumário navegável, capa e fonte incorporada."""
from __future__ import annotations

import os
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from ..core.paths import resource
from .model import Block, Document, ExportOptions, Run

FONT_FILES = {
    "Literata": "Literata", "EB Garamond": "EBGaramond", "Courier Prime": "CourierPrime", "Inter": "Inter",
}


def _runs(runs: list[Run]) -> str:
    out = []
    for r in runs:
        t = escape(r.text).replace("\n", "<br/>")
        if r.b:
            t = f"<strong>{t}</strong>"
        if r.i:
            t = f"<em>{t}</em>"
        if r.u:
            t = f'<span class="u">{t}</span>'
        if r.s:
            t = f"<del>{t}</del>"
        out.append(t)
    return "".join(out)


def _xhtml(title: str, body: str, lang: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" '
            f'xml:lang="{lang}"><head><meta charset="utf-8"/><title>{escape(title)}</title>'
            '<link rel="stylesheet" type="text/css" href="estilo.css"/></head>'
            f'<body>{body}</body></html>')


def _css(opts: ExportOptions, font_face: str) -> str:
    family = f'"{opts.font}", serif' if font_face else "serif"
    align = "justify" if opts.justify else "left"
    return f"""{font_face}
body {{ font-family: {family}; line-height: {opts.line_height}; margin: 0 5%; }}
p {{ margin: 0 0 {opts.paragraph_spacing / 12:.2f}em 0; text-indent: {opts.indent_mm / 4.2:.2f}em; text-align: {align};
     hyphens: auto; -epub-hyphens: auto; }}
p.first, p.center, p.right, p.field {{ text-indent: 0; }}
p.center {{ text-align: center; }}
p.right {{ text-align: right; }}
p.scene {{ text-align: center; text-indent: 0; margin: 1.2em 0; }}
p.field {{ margin-top: 0.4em; text-align: left; }}
h1, h2, h3, h4 {{ font-weight: normal; line-height: 1.25; page-break-after: avoid; }}
h1 {{ font-size: 1.7em; margin: 2.5em 0 1.2em 0; text-align: center; }}
h2 {{ font-size: 1.35em; margin: 1.6em 0 0.8em 0; }}
h3 {{ font-size: 1.15em; margin: 1.2em 0 0.5em 0; font-weight: bold; }}
h4 {{ font-size: 1em; margin: 1em 0 0.4em 0; font-weight: bold; }}
h1.part, h2.part {{ margin-top: 35%; text-align: center; font-size: 2em; }}
.titlepage {{ text-align: center; margin-top: 30%; }}
.titlepage h1 {{ font-size: 2.2em; margin: 0 0 0.5em 0; }}
.titlepage .subtitle {{ font-style: italic; font-size: 1.2em; text-indent: 0; text-align: center; }}
.titlepage .author {{ margin-top: 3em; letter-spacing: 0.1em; text-transform: uppercase; text-indent: 0;
                      text-align: center; }}
blockquote {{ margin: 1em 2em; font-style: italic; }}
blockquote p {{ text-indent: 0; }}
ul, ol {{ margin: 0.5em 0 0.5em 1.5em; padding: 0; }}
li {{ margin: 0.2em 0; }}
ul.check {{ list-style: none; margin-left: 0.5em; }}
.u {{ text-decoration: underline; }}
img {{ max-width: 70%; height: auto; }}
div.img {{ text-align: center; margin: 1em 0; }}
nav ol {{ list-style: none; }}
"""


def _block_html(b: Block) -> str:
    if b.kind == "h":
        lvl = max(1, min(4, b.level))
        cls = ' class="part"' if b.part else ""
        return f"<h{lvl}{cls}>{_runs(b.runs)}</h{lvl}>"
    if b.kind == "break":
        return f'<p class="scene">{escape(b.text)}</p>'
    if b.kind == "quote":
        return f"<blockquote><p>{_runs(b.runs)}</p></blockquote>"
    if b.kind == "field":
        label = escape(b.label) + (":" if b.text else "")
        return f'<p class="field"><strong>{label}</strong> {_runs(b.runs)}</p>'
    if b.kind == "pagebreak":
        return ""
    cls = []
    if b.first:
        cls.append("first")
    if b.align in ("center", "right"):
        cls.append(b.align)
    c = f' class="{" ".join(cls)}"' if cls else ""
    return f"<p{c}>{_runs(b.runs)}</p>"


def write_epub(doc: Document, path, opts: ExportOptions) -> None:
    lang = doc.language or "pt-BR"
    book_id = f"urn:uuid:{uuid.uuid4()}"
    chapters: list[dict] = []  # {file, title, level, body}
    images: list[tuple[str, str, str]] = []  # (id, caminho no epub, origem)

    def current() -> dict:
        if not chapters:
            chapters.append({"file": "texto-000.xhtml", "title": doc.title, "level": 1, "body": [], "toc": False})
        return chapters[-1]

    list_stack: list[str] = []

    def close_lists(target: list[str]) -> None:
        while list_stack:
            target.append(f"</{list_stack.pop()}>")

    for b in doc.blocks:
        if b.kind == "h" and b.toc:
            close_lists(current()["body"])
            n = len(chapters) + 1
            chapters.append({"file": f"texto-{n:03d}.xhtml", "title": b.text, "level": b.level, "body": [],
                             "toc": True})
            chapters[-1]["body"].append(_block_html(b))
            continue
        body = current()["body"]
        if b.kind == "li":
            tag = "ol" if b.ordered else "ul"
            if b.checked is not None:
                tag = "ul"
            want = b.level
            while len(list_stack) > want:
                body.append(f"</{list_stack.pop()}>")
            while len(list_stack) < want:
                cls = ' class="check"' if b.checked is not None else ""
                body.append(f"<{tag}{cls}>")
                list_stack.append(tag)
            mark = ("☒ " if b.checked else "☐ ") if b.checked is not None else ""
            body.append(f"<li>{mark}{_runs(b.runs)}</li>")
            continue
        close_lists(body)
        if b.kind == "image":
            src = Path(b.image)
            if src.exists() and src.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif"):
                iid = f"img{len(images) + 1}"
                name = f"imagens/{iid}{src.suffix.lower()}"
                images.append((iid, name, str(src)))
                body.append(f'<div class="img"><img src="{name}" alt="{escape(b.label or "")}"/></div>')
            continue
        body.append(_block_html(b))
    for ch in chapters:
        close_lists(ch["body"])
    chapters = [c for c in chapters if c["body"]]

    font_face = ""
    font_files: list[tuple[str, str]] = []
    if opts.embed_font and opts.font in FONT_FILES:
        base = FONT_FILES[opts.font]
        for style, weight, italic in (("Regular", 400, False), ("Italic", 400, True), ("Bold", 700, False),
                                      ("BoldItalic", 700, True)):
            src = resource("fonts", f"{base}-{style}.ttf")
            if src.exists():
                name = f"fontes/{base}-{style}.ttf"
                font_files.append((name, str(src)))
                font_face += (f'@font-face {{ font-family: "{opts.font}"; font-weight: {weight}; '
                              f'font-style: {"italic" if italic else "normal"}; src: url("{name}"); }}\n')

    cover_name = None
    if doc.cover and Path(doc.cover).exists() and Path(doc.cover).suffix.lower() in (".png", ".jpg", ".jpeg"):
        cover_name = "imagens/capa" + Path(doc.cover).suffix.lower()

    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = ['<item id="css" href="estilo.css" media-type="text/css"/>',
                '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>']
    spine = []
    if cover_name:
        mt = "image/png" if cover_name.endswith(".png") else "image/jpeg"
        manifest.append(f'<item id="capa-img" href="{cover_name}" media-type="{mt}" properties="cover-image"/>')
        manifest.append('<item id="capa" href="capa.xhtml" media-type="application/xhtml+xml"/>')
        spine.append('<itemref idref="capa"/>')
    if opts.title_page:
        manifest.append('<item id="rosto" href="rosto.xhtml" media-type="application/xhtml+xml"/>')
        spine.append('<itemref idref="rosto"/>')
    for i, ch in enumerate(chapters):
        manifest.append(f'<item id="c{i}" href="{ch["file"]}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="c{i}"/>')
    for iid, name, _src in images:
        mt = "image/png" if name.endswith(".png") else "image/gif" if name.endswith(".gif") else "image/jpeg"
        manifest.append(f'<item id="{iid}" href="{name}" media-type="{mt}"/>')
    for i, (name, _src) in enumerate(font_files):
        manifest.append(f'<item id="font{i}" href="{name}" media-type="font/ttf"/>')
    opf = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" '
           f'xml:lang="{lang}"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
           f'<dc:identifier id="bookid">{book_id}</dc:identifier><dc:title>{escape(doc.title)}</dc:title>'
           f'<dc:language>{lang}</dc:language>'
           + (f'<dc:creator>{escape(doc.author)}</dc:creator>' if doc.author else "")
           + (f'<dc:description>{escape(doc.description)}</dc:description>' if doc.description else "")
           + f'<meta property="dcterms:modified">{modified}</meta>'
           + ('<meta name="cover" content="capa-img"/>' if cover_name else "")
           + '</metadata><manifest>' + "".join(manifest) + '</manifest><spine toc="ncx">' + "".join(spine)
           + '</spine></package>')
    # sumário navegável (aninhado por nível)
    toc_items = [(c["title"], c["file"], c["level"]) for c in chapters if c["toc"]]
    nav_html = ['<nav epub:type="toc" id="toc"><h1>Sumário</h1><ol>']
    stack = [min((lvl for _t, _f, lvl in toc_items), default=1)]
    first = True
    for title, file, lvl in toc_items:
        if first:
            nav_html.append(f'<li><a href="{file}">{escape(title)}</a>')
            stack = [lvl]
            first = False
            continue
        if lvl > stack[-1]:
            nav_html.append(f'<ol><li><a href="{file}">{escape(title)}</a>')
            stack.append(lvl)
        else:
            while len(stack) > 1 and lvl < stack[-1]:
                nav_html.append("</li></ol>")
                stack.pop()
            nav_html.append(f'</li><li><a href="{file}">{escape(title)}</a>')
    if not first:
        nav_html.append("</li>")
        while len(stack) > 1:
            nav_html.append("</ol></li>")
            stack.pop()
    nav_html.append("</ol></nav>")
    if not toc_items:
        nav_html = ['<nav epub:type="toc" id="toc"><h1>Sumário</h1><ol>'] + \
                   [f'<li><a href="{c["file"]}">{escape(c["title"])}</a></li>' for c in chapters] + ["</ol></nav>"]
    ncx_points = "".join(
        f'<navPoint id="p{i}" playOrder="{i + 1}"><navLabel><text>{escape(c["title"])}</text></navLabel>'
        f'<content src="{c["file"]}"/></navPoint>' for i, c in enumerate(chapters))
    ncx = ('<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
           f'<head><meta name="dtb:uid" content="{book_id}"/></head><docTitle><text>{escape(doc.title)}</text>'
           f'</docTitle><navMap>{ncx_points}</navMap></ncx>')
    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0" encoding="utf-8"?><container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile '
                   'full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
                   compress_type=zipfile.ZIP_DEFLATED)

        def w(name: str, data: str) -> None:
            z.writestr(f"OEBPS/{name}", data, compress_type=zipfile.ZIP_DEFLATED)

        w("content.opf", opf)
        w("estilo.css", _css(opts, font_face))
        w("nav.xhtml", _xhtml("Sumário", "".join(nav_html), lang))
        w("toc.ncx", ncx)
        if cover_name:
            z.write(doc.cover, f"OEBPS/{cover_name}")
            w("capa.xhtml", _xhtml("Capa", f'<div class="img"><img src="{cover_name}" alt="Capa"/></div>', lang))
        if opts.title_page:
            body = (f'<div class="titlepage"><h1>{escape(doc.title)}</h1>'
                    + (f'<p class="subtitle">{escape(doc.subtitle)}</p>' if doc.subtitle else "")
                    + (f'<p class="author">{escape(doc.author)}</p>' if doc.author else "") + "</div>")
            w("rosto.xhtml", _xhtml(doc.title, body, lang))
        for ch in chapters:
            w(ch["file"], _xhtml(ch["title"], "".join(ch["body"]), lang))
        for _iid, name, src in images:
            z.write(src, f"OEBPS/{name}")
        for name, src in font_files:
            z.write(src, f"OEBPS/{name}")
    os.replace(tmp, path)
