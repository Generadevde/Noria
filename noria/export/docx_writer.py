"""Gerador de DOCX (Office Open XML) próprio: estilos, sumário, numeração de páginas, listas e imagens."""
from __future__ import annotations

import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from .model import Block, Document, ExportOptions, Run

W_NS = ('xmlns:wpc="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')


def tw(mm: float) -> int:
    return int(round(mm / 25.4 * 1440))


def _t(text: str) -> str:
    # tabulações e quebras de linha dentro do parágrafo
    parts = []
    for i, seg in enumerate(text.split("\n")):
        if i:
            parts.append("<w:br/>")
        for j, s2 in enumerate(seg.split("\t")):
            if j:
                parts.append("<w:tab/>")
            if s2:
                parts.append(f'<w:t xml:space="preserve">{escape(s2)}</w:t>')
    return "".join(parts)


def _run(r: Run, extra: str = "") -> str:
    props = extra
    if r.b:
        props += "<w:b/><w:bCs/>"
    if r.i:
        props += "<w:i/><w:iCs/>"
    if r.u:
        props += '<w:u w:val="single"/>'
    if r.s:
        props += "<w:strike/>"
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    return f"<w:r>{rpr}{_t(r.text)}</w:r>"


def _p(runs_xml: str, style: str = "", jc: str = "", extra_ppr: str = "") -> str:
    ppr = ""
    if style:
        ppr += f'<w:pStyle w:val="{style}"/>'
    ppr += extra_ppr
    if jc:
        ppr += f'<w:jc w:val="{jc}"/>'
    return f"<w:p>{'<w:pPr>' + ppr + '</w:pPr>' if ppr else ''}{runs_xml}</w:p>"


JC = {"center": "center", "right": "right", "justify": "both"}


class DocxBuilder:
    def __init__(self, doc: Document, opts: ExportOptions) -> None:
        self.doc = doc
        self.o = opts
        self.images: list[tuple[str, str, int, int]] = []  # (rid, caminho, cx, cy)
        self.body: list[str] = []
        self.bookmark = 0

    def _image(self, path: str) -> str:
        from PySide6.QtGui import QImageReader
        size = QImageReader(path).size()
        if not size.isValid():
            return ""
        w_page = self.o.page_mm()[0] - self.o.margin_inner - self.o.margin_outer
        max_w_mm = min(70.0, w_page)
        ratio = size.height() / max(1, size.width())
        w_mm = max_w_mm
        h_mm = w_mm * ratio
        if h_mm > 90:
            h_mm = 90
            w_mm = h_mm / ratio
        cx, cy = int(w_mm * 36000), int(h_mm * 36000)
        n = len(self.images) + 1
        rid = f"rIdImg{n}"
        ext = Path(path).suffix.lower().lstrip(".") or "png"
        if ext not in ("png", "jpeg", "jpg", "gif", "bmp"):
            return ""
        self.images.append((rid, path, cx, cy))
        return (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
                f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{n}" name="Imagem {n}"/>'
                f'<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
                f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="img{n}.{ext}"/><pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
                f'</wp:inline></w:drawing></w:r>')

    def build_body(self) -> str:
        d, o = self.doc, self.o
        out = self.body
        if o.title_page:
            out.append(_p("", "", "", '<w:spacing w:before="2400"/>'))
            out.append(_p(_run(Run(d.title)), "Title", "center"))
            if d.subtitle:
                out.append(_p(_run(Run(d.subtitle)), "Subtitle", "center"))
            if d.author:
                out.append(_p(_run(Run(d.author)), "Author", "center"))
            out.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        if o.toc and len(d.headings()) > 1:
            out.append(_p(_run(Run("Sumário")), "TOCHeading"))
            entries = "".join(_p(_run(Run(h.text)), f"TOC{min(3, h.level)}") for h in d.headings())
            out.append('<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
                       '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u </w:instrText></w:r>'
                       '<w:r><w:fldChar w:fldCharType="separate"/></w:r></w:p>')
            out.append(entries)
            out.append('<w:p><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
            out.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        first_heading = True
        for b in d.blocks:
            out.append(self._block(b, first_heading))
            if b.kind == "h" and b.toc:
                first_heading = False
        return "".join(out)

    def _block(self, b: Block, first_heading: bool) -> str:
        runs = "".join(_run(r) for r in b.runs)
        if b.kind == "h":
            style = "PartTitle" if b.part else f"Heading{min(4, max(1, b.level))}"
            extra = ""
            if b.new_page and not first_heading:
                extra += '<w:pageBreakBefore/>'
            if not b.toc:
                extra += '<w:outlineLvl w:val="9"/>'
            self.bookmark += 1
            bm = (f'<w:bookmarkStart w:id="{self.bookmark}" w:name="_Toc{self.bookmark:06d}"/>{runs}'
                  f'<w:bookmarkEnd w:id="{self.bookmark}"/>')
            return _p(bm, style, JC.get(b.align, ""), extra)
        if b.kind == "break":
            return _p(_run(Run(b.text or self.o.separator)), "SceneBreak", "center")
        if b.kind == "pagebreak":
            return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
        if b.kind == "quote":
            return _p(runs, "Quote", JC.get(b.align, ""))
        if b.kind == "li":
            if b.checked is not None:
                box = "☒ " if b.checked else "☐ "
                return _p(_run(Run(box)) + runs, "ListParagraph", "",
                          f'<w:ind w:left="{360 * b.level}" w:hanging="0"/>')
            num = 2 if b.ordered else 1
            return _p(runs, "ListParagraph", "",
                      f'<w:numPr><w:ilvl w:val="{min(8, b.level - 1)}"/><w:numId w:val="{num}"/></w:numPr>')
        if b.kind == "field":
            label = _run(Run(b.label + (": " if b.text else "")), "<w:b/>")
            return _p(label + runs, "Field")
        if b.kind == "image":
            drawing = self._image(b.image)
            return _p(drawing, "", "center") if drawing else ""
        style = "FirstParagraph" if b.first else ""
        jc = JC.get(b.align, "")
        return _p(runs, style, jc)

    # ---- partes do pacote -------------------------------------------------------------
    def styles(self) -> str:
        o = self.o
        sz = int(round(o.font_size * 2))
        line = int(round(o.line_height * 240))
        after = int(round(o.paragraph_spacing * 20))
        indent = tw(o.indent_mm)
        font = escape(o.font)
        jc = '<w:jc w:val="both"/>' if o.justify else ""
        hfont = f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>'

        def h(n: int, size: float, before: int, after_: int, center: bool = False) -> str:
            hjc = '<w:jc w:val="center"/>' if center else '<w:jc w:val="left"/>'
            return (f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/>'
                    f'<w:basedOn w:val="Normal"/><w:next w:val="FirstParagraph"/><w:uiPriority w:val="9"/><w:qFormat/>'
                    f'<w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="{before}" w:after="{after_}" '
                    f'w:line="276" w:lineRule="auto"/><w:ind w:firstLine="0"/>'
                    f'{hjc}'
                    f'<w:outlineLvl w:val="{n - 1}"/></w:pPr>'
                    f'<w:rPr>{hfont}<w:b/><w:sz w:val="{int(size * 2)}"/></w:rPr></w:style>')

        toc_styles = "".join(
            f'<w:style w:type="paragraph" w:styleId="TOC{i}"><w:name w:val="toc {i}"/><w:basedOn w:val="Normal"/>'
            f'<w:next w:val="Normal"/><w:uiPriority w:val="39"/><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" '
            f'w:pos="9000"/></w:tabs><w:spacing w:after="60"/><w:ind w:left="{(i - 1) * 360}" w:firstLine="0"/>'
            f'<w:jc w:val="left"/></w:pPr></w:style>' for i in (1, 2, 3))
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<w:styles {W_NS}>'
                f'<w:docDefaults><w:rPrDefault><w:rPr>{hfont}<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>'
                f'<w:lang w:val="pt-BR"/></w:rPr></w:rPrDefault>'
                f'<w:pPrDefault><w:pPr><w:spacing w:after="{after}" w:line="{line}" w:lineRule="auto"/></w:pPr>'
                f'</w:pPrDefault></w:docDefaults>'
                f'<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/>'
                f'<w:pPr><w:ind w:firstLine="{indent}"/>{jc}<w:widowControl/></w:pPr></w:style>'
                f'<w:style w:type="paragraph" w:styleId="FirstParagraph"><w:name w:val="First Paragraph"/>'
                f'<w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:ind w:firstLine="0"/></w:pPr>'
                f'</w:style>'
                f'<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/>'
                f'<w:qFormat/><w:pPr><w:spacing w:after="240"/><w:ind w:firstLine="0"/><w:jc w:val="center"/></w:pPr>'
                f'<w:rPr><w:sz w:val="{int(o.font_size * 2 * 2.6)}"/></w:rPr></w:style>'
                f'<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/><w:basedOn w:val="Normal"/>'
                f'<w:qFormat/><w:pPr><w:spacing w:after="480"/><w:ind w:firstLine="0"/><w:jc w:val="center"/></w:pPr>'
                f'<w:rPr><w:i/><w:sz w:val="{int(o.font_size * 2 * 1.4)}"/></w:rPr></w:style>'
                f'<w:style w:type="paragraph" w:styleId="Author"><w:name w:val="Author"/><w:basedOn w:val="Normal"/>'
                f'<w:pPr><w:spacing w:before="960"/><w:ind w:firstLine="0"/><w:jc w:val="center"/></w:pPr>'
                f'<w:rPr><w:caps/><w:spacing w:val="20"/></w:rPr></w:style>'
                f'<w:style w:type="paragraph" w:styleId="PartTitle"><w:name w:val="Part Title"/>'
                f'<w:basedOn w:val="Heading1"/><w:next w:val="FirstParagraph"/><w:pPr><w:pageBreakBefore/>'
                f'<w:spacing w:before="3600" w:after="600"/><w:jc w:val="center"/><w:outlineLvl w:val="0"/></w:pPr>'
                f'<w:rPr><w:sz w:val="{int(o.font_size * 2 * 2)}"/></w:rPr></w:style>'
                + h(1, o.font_size * 1.7, 1440 if o.chapter_new_page else 480, 480)
                + h(2, o.font_size * 1.35, 360, 200) + h(3, o.font_size * 1.15, 280, 120)
                + h(4, o.font_size * 1.0, 200, 80)
                + f'<w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/><w:basedOn w:val="Normal"/>'
                f'<w:qFormat/><w:pPr><w:spacing w:before="160" w:after="160"/><w:ind w:left="720" w:right="720" '
                f'w:firstLine="0"/></w:pPr><w:rPr><w:i/></w:rPr></w:style>'
                f'<w:style w:type="paragraph" w:styleId="SceneBreak"><w:name w:val="Scene Break"/>'
                f'<w:basedOn w:val="Normal"/><w:next w:val="FirstParagraph"/><w:pPr><w:keepNext/>'
                f'<w:spacing w:before="240" w:after="240"/><w:ind w:firstLine="0"/><w:jc w:val="center"/></w:pPr>'
                f'</w:style>'
                f'<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/>'
                f'<w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="720" w:firstLine="0"/><w:jc w:val="left"/></w:pPr>'
                f'</w:style>'
                f'<w:style w:type="paragraph" w:styleId="Field"><w:name w:val="Field"/><w:basedOn w:val="Normal"/>'
                f'<w:pPr><w:spacing w:before="80" w:after="60"/><w:ind w:firstLine="0"/><w:jc w:val="left"/></w:pPr>'
                f'</w:style>'
                f'<w:style w:type="paragraph" w:styleId="TOCHeading"><w:name w:val="TOC Heading"/>'
                f'<w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="480" w:after="360"/><w:ind w:firstLine="0"/>'
                f'<w:jc w:val="center"/></w:pPr><w:rPr><w:sz w:val="{int(o.font_size * 2 * 1.5)}"/></w:rPr></w:style>'
                + toc_styles +
                f'<w:style w:type="paragraph" w:styleId="Footer"><w:name w:val="footer"/><w:basedOn w:val="Normal"/>'
                f'<w:pPr><w:ind w:firstLine="0"/><w:jc w:val="center"/></w:pPr>'
                f'<w:rPr><w:sz w:val="{max(16, sz - 4)}"/></w:rPr></w:style>'
                f'</w:styles>')

    @staticmethod
    def numbering() -> str:
        def levels(ordered: bool) -> str:
            out = []
            bullets = ["•", "◦", "▪"]
            for i in range(9):
                if ordered:
                    fmt, text = "decimal", f"%{i + 1}."
                else:
                    fmt, text = "bullet", bullets[i % 3]
                out.append(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/>'
                           f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/><w:pPr>'
                           f'<w:ind w:left="{720 + 360 * i}" w:hanging="360"/></w:pPr></w:lvl>')
            return "".join(out)
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering {W_NS}>'
                f'<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>{levels(False)}'
                f'</w:abstractNum><w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>'
                f'{levels(True)}</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
                f'<w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num></w:numbering>')

    def section(self) -> str:
        o = self.o
        w, h = o.page_mm()
        footer = '<w:footerReference w:type="default" r:id="rIdFooter1"/>' if o.page_numbers else ""
        return (f'<w:sectPr>{footer}<w:pgSz w:w="{tw(w)}" w:h="{tw(h)}"/>'
                f'<w:pgMar w:top="{tw(o.margin_top)}" w:right="{tw(o.margin_outer)}" w:bottom="{tw(o.margin_bottom)}" '
                f'w:left="{tw(o.margin_inner)}" w:header="{tw(max(5.0, o.margin_top / 2))}" '
                f'w:footer="{tw(max(5.0, o.margin_bottom / 2))}" w:gutter="0"/>'
                f'{"<w:titlePg/>" if o.title_page else ""}</w:sectPr>')

    @staticmethod
    def footer() -> str:
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {W_NS}><w:p><w:pPr>'
                f'<w:pStyle w:val="Footer"/><w:jc w:val="center"/></w:pPr>'
                f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE '
                f'</w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r>'
                f'<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>')

    def settings(self) -> str:
        mirror = "<w:mirrorMargins/>" if self.o.mirror else ""
        update = '<w:updateFields w:val="true"/>' if self.o.toc else ""
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:settings {W_NS}>{mirror}{update}'
                f'<w:defaultTabStop w:val="720"/><w:characterSpacingControl w:val="doNotCompress"/>'
                f'<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word"'
                f' w:val="15"/></w:compat></w:settings>')


def write_docx(doc: Document, path, opts: ExportOptions) -> None:
    b = DocxBuilder(doc, opts)
    body = b.build_body()
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W_NS}><w:body>{body}'
                f'{b.section()}</w:body></w:document>')
    rels = ['<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'styles" Target="styles.xml"/>',
            '<Relationship Id="rIdNum" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'numbering" Target="numbering.xml"/>',
            '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/settings" Target="settings.xml"/>']
    if opts.page_numbers:
        rels.append('<Relationship Id="rIdFooter1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                    'relationships/footer" Target="footer1.xml"/>')
    media = []
    for i, (rid, src, _cx, _cy) in enumerate(b.images, start=1):
        ext = Path(src).suffix.lower().lstrip(".")
        ext = "jpeg" if ext == "jpg" else ext
        name = f"media/image{i}.{ext}"
        media.append((name, src))
        rels.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                    f'relationships/image" Target="{name}"/>')
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" '
                     'ContentType="image/jpeg"/><Default Extension="gif" ContentType="image/gif"/>'
                     '<Default Extension="bmp" ContentType="image/bmp"/>'
                     '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
                     'officedocument.wordprocessingml.document.main+xml"/>'
                     '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-'
                     'officedocument.wordprocessingml.styles+xml"/>'
                     '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-'
                     'officedocument.wordprocessingml.numbering+xml"/>'
                     '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-'
                     'officedocument.wordprocessingml.settings+xml"/>'
                     '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-'
                     'officedocument.wordprocessingml.footer+xml"/>'
                     '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.'
                     'core-properties+xml"/><Override PartName="/docProps/app.xml" ContentType="application/vnd.'
                     'openxmlformats-officedocument.extended-properties+xml"/></Types>')
    root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                 'officeDocument" Target="word/document.xml"/>'
                 '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/'
                 'core-properties" Target="docProps/core.xml"/>'
                 '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                 'extended-properties" Target="docProps/app.xml"/></Relationships>')
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{escape(doc.title)}</dc:title><dc:creator>{escape(doc.author or "")}</dc:creator>'
            f'<dc:language>{escape(doc.language)}</dc:language>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
            f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>')
    app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties xmlns="http://schemas.openxmlformats.'
           'org/officeDocument/2006/extended-properties"><Application>NÓRIA</Application></Properties>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.'
                'openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>")
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("docProps/core.xml", core)
        z.writestr("docProps/app.xml", app)
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", b.styles())
        z.writestr("word/numbering.xml", b.numbering())
        z.writestr("word/settings.xml", b.settings())
        z.writestr("word/footer1.xml", b.footer())
        z.writestr("word/_rels/document.xml.rels", doc_rels)
        for name, src in media:
            z.write(src, f"word/{name}")
    os.replace(tmp, path)
