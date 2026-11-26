"""PDF paginado: folha de rosto, sumário com páginas, capítulos em página nova, numeração e margens espelhadas."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextBlockFormat,
                           QTextCharFormat, QTextCursor, QTextDocument, QTextFormat, QTextFrameFormat,
                           QTextImageFormat, QTextLength, QTextListFormat, QTextOption, QTextTableFormat)

from .model import Block, Document, ExportOptions

DPI = 300
ALIGN = {"center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight,
         "justify": Qt.AlignmentFlag.AlignJustify}


def mm(v: float) -> float:
    return v / 25.4 * DPI


def pt(v: float) -> float:
    return v / 72.0 * DPI


class PdfBuilder:
    def __init__(self, doc: Document, opts: ExportOptions) -> None:
        self.d = doc
        self.o = opts
        self.heading_blocks: list[tuple[int, object]] = []  # (índice no sumário, bloco Qt)
        self.toc_number_cells: list[QTextCursor] = []

    def _font(self, size: float, bold: bool = False, italic: bool = False) -> QFont:
        f = QFont(self.o.font)
        f.setPointSizeF(size)
        f.setBold(bold)
        f.setItalic(italic)
        return f

    def _char(self, size: float | None = None, bold: bool = False, italic: bool = False) -> QTextCharFormat:
        cf = QTextCharFormat()
        cf.setFont(self._font(size or self.o.font_size, bold, italic))
        cf.setForeground(QColor("#111111"))
        return cf

    def _body_block(self, align: str = "", first: bool = False) -> QTextBlockFormat:
        o = self.o
        bf = QTextBlockFormat()
        bf.setLineHeight(o.line_height * 100, int(QTextBlockFormat.LineHeightTypes.ProportionalHeight.value))
        bf.setTextIndent(0 if (first or align in ("center", "right")) else mm(o.indent_mm))
        bf.setBottomMargin(pt(o.paragraph_spacing))
        bf.setTopMargin(0)
        a = ALIGN.get(align) or (Qt.AlignmentFlag.AlignJustify if o.justify else Qt.AlignmentFlag.AlignLeft)
        bf.setAlignment(a)
        return bf

    def build(self, page_w: float, page_h: float) -> QTextDocument:
        o, d = self.o, self.d
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(self._font(o.font_size))
        doc.setPageSize(QSizeF(page_w, page_h))
        c = QTextCursor(doc)
        first_block = True

        def new_block(bf: QTextBlockFormat, cf: QTextCharFormat | None = None) -> None:
            nonlocal first_block
            if first_block:
                c.setBlockFormat(bf)
                if cf is not None:
                    c.setBlockCharFormat(cf)
                first_block = False
            else:
                c.insertBlock(bf, cf or self._char())

        # folha de rosto
        if o.title_page:
            bf = QTextBlockFormat()
            bf.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            bf.setTopMargin(page_h * 0.28)
            bf.setBottomMargin(pt(10))
            new_block(bf)
            c.insertText(d.title, self._char(o.font_size * 2.4))
            if d.subtitle:
                bf2 = QTextBlockFormat()
                bf2.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                bf2.setBottomMargin(pt(8))
                c.insertBlock(bf2)
                c.insertText(d.subtitle, self._char(o.font_size * 1.3, italic=True))
            if d.author:
                bf3 = QTextBlockFormat()
                bf3.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                bf3.setTopMargin(page_h * 0.12)
                c.insertBlock(bf3)
                c.insertText(d.author.upper(), self._char(o.font_size * 1.05))
        # sumário
        heads = d.headings() if o.toc and len(d.headings()) > 1 else []
        if heads:
            bf = QTextBlockFormat()
            bf.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore if not first_block else
                                  QTextFormat.PageBreakFlag.PageBreak_Auto)
            bf.setBottomMargin(pt(o.font_size * 2))
            new_block(bf)
            c.insertText("Sumário", self._char(o.font_size * 1.5))
            tf = QTextTableFormat()
            tf.setBorder(0)
            tf.setCellPadding(pt(1.5))
            tf.setCellSpacing(0)
            tf.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
            tf.setColumnWidthConstraints([QTextLength(QTextLength.Type.PercentageLength, 88),
                                          QTextLength(QTextLength.Type.PercentageLength, 12)])
            table = c.insertTable(len(heads), 2, tf)
            for i, h in enumerate(heads):
                cell = table.cellAt(i, 0)
                cc = cell.firstCursorPosition()
                bf_t = QTextBlockFormat()
                bf_t.setLeftMargin(mm(5) * max(0, h.level - 1))
                cc.setBlockFormat(bf_t)
                cc.insertText(h.text, self._char(o.font_size * (1.0 if h.level <= 1 else 0.95), bold=h.part))
                cell2 = table.cellAt(i, 1)
                cc2 = cell2.firstCursorPosition()
                bf_n = QTextBlockFormat()
                bf_n.setAlignment(Qt.AlignmentFlag.AlignRight)
                cc2.setBlockFormat(bf_n)
                cc2.insertText("000", self._char(o.font_size * 0.95))
                self.toc_number_cells.append(QTextCursor(cell2.firstCursorPosition()))
            c.movePosition(QTextCursor.MoveOperation.End)
        # corpo
        started = False
        toc_index = 0
        for b in d.blocks:
            force_break = (not started and (o.title_page or heads))
            if b.kind == "h":
                level = max(1, min(4, b.level))
                sizes = {1: 1.75, 2: 1.4, 3: 1.18, 4: 1.05}
                bf = QTextBlockFormat()
                bf.setAlignment(ALIGN.get(b.align, Qt.AlignmentFlag.AlignLeft) if not b.part
                                else Qt.AlignmentFlag.AlignHCenter)
                if b.part:
                    bf.setTopMargin(page_h * 0.3)
                    bf.setBottomMargin(pt(o.font_size * 2))
                else:
                    bf.setTopMargin(page_h * 0.12 if (b.new_page and level <= 2) else pt(o.font_size * 1.6))
                    bf.setBottomMargin(pt(o.font_size * (1.6 if level <= 2 else 0.7)))
                if (b.new_page and started) or force_break or (b.part and started):
                    bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                new_block(bf, self._char(o.font_size * sizes[level], bold=level >= 3 or b.part))
                c.insertText(b.text, self._char(o.font_size * sizes[level], bold=level >= 3 or b.part))
                if b.toc and heads:
                    self.heading_blocks.append((toc_index, c.block()))
                    toc_index += 1
                if b.part:
                    # parte ocupa a página toda
                    pass
            elif b.kind == "break":
                bf = QTextBlockFormat()
                bf.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                bf.setTopMargin(pt(o.font_size * 0.9))
                bf.setBottomMargin(pt(o.font_size * 0.9))
                if force_break:
                    bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                new_block(bf)
                c.insertText(b.text or o.separator, self._char())
            elif b.kind == "image":
                if not Path(b.image).exists():
                    continue
                img = QImage(b.image)
                if img.isNull():
                    continue
                bf = QTextBlockFormat()
                bf.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                bf.setTopMargin(pt(4))
                bf.setBottomMargin(pt(6))
                if force_break:
                    bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                new_block(bf)
                max_w = min(page_w * 0.55, mm(70))
                max_h = mm(90)
                scale = min(max_w / img.width(), max_h / img.height())
                name = f"img{id(b)}"
                doc.addResource(QTextDocument.ResourceType.ImageResource, name, img)
                imf = QTextImageFormat()
                imf.setName(name)
                imf.setWidth(img.width() * scale)
                imf.setHeight(img.height() * scale)
                c.insertImage(imf)
            elif b.kind == "li":
                bf = QTextBlockFormat()
                bf.setLineHeight(o.line_height * 100, int(QTextBlockFormat.LineHeightTypes.ProportionalHeight.value))
                bf.setLeftMargin(mm(6) * b.level)
                bf.setTextIndent(-mm(4))
                bf.setBottomMargin(pt(2))
                if force_break:
                    bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                new_block(bf)
                mark = f"{b.number}. " if b.ordered else "• "
                if b.checked is not None:
                    mark = "☒ " if b.checked else "☐ "
                c.insertText(mark, self._char())
                self._runs(c, b)
            elif b.kind == "quote":
                bf = self._body_block(b.align, True)
                bf.setLeftMargin(mm(10))
                bf.setRightMargin(mm(10))
                bf.setTopMargin(pt(o.font_size * 0.5))
                bf.setBottomMargin(pt(o.font_size * 0.5))
                if force_break:
                    bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                new_block(bf)
                self._runs(c, b, italic=True)
            elif b.kind == "field":
                bf = self._body_block("", True)
                bf.setAlignment(Qt.AlignmentFlag.AlignLeft)
                bf.setTopMargin(pt(4))
                if force_break:
                    bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                new_block(bf)
                c.insertText(b.label + (": " if b.text else ""), self._char(bold=True))
                self._runs(c, b)
            elif b.kind == "pagebreak":
                bf = QTextBlockFormat()
                bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysAfter)
                new_block(bf)
            else:
                bf = self._body_block(b.align, b.first)
                if force_break:
                    bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                new_block(bf)
                self._runs(c, b)
            started = True
        return doc

    def _runs(self, c: QTextCursor, b: Block, italic: bool = False) -> None:
        for r in b.runs:
            cf = self._char(bold=r.b, italic=r.i or italic)
            cf.setFontUnderline(r.u)
            cf.setFontStrikeOut(r.s)
            c.insertText(r.text, cf)


def write_pdf(doc: Document, path, opts: ExportOptions) -> None:
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    w_mm, h_mm = opts.page_mm()
    writer = QPdfWriter(str(tmp))
    writer.setResolution(DPI)
    writer.setTitle(doc.title)
    writer.setCreator("NÓRIA")
    layout = QPageLayout(QPageSize(QSizeF(w_mm, h_mm), QPageSize.Unit.Millimeter, doc.title),
                         QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
    layout.setMode(QPageLayout.Mode.FullPageMode)
    writer.setPageLayout(layout)
    full = writer.pageLayout().fullRectPixels(DPI)
    page_w = full.width()
    page_h_total = full.height()
    text_w = page_w - mm(opts.margin_inner) - mm(opts.margin_outer)
    text_h = page_h_total - mm(opts.margin_top) - mm(opts.margin_bottom)

    builder = PdfBuilder(doc, opts)
    qdoc = builder.build(text_w, text_h)
    qdoc.documentLayout().setPaintDevice(writer)
    qdoc.setPageSize(QSizeF(text_w, text_h))
    # primeira passada: descobre a página de cada capítulo e preenche o sumário
    if builder.toc_number_cells:
        layout_ = qdoc.documentLayout()
        for (idx, block), cell_cursor in zip(builder.heading_blocks, builder.toc_number_cells):
            top = layout_.blockBoundingRect(block).top()
            page = int(top // text_h) + 1
            cur = QTextCursor(cell_cursor)
            cur.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            cur.insertText(str(page), builder._char(opts.font_size * 0.95))
        qdoc.documentLayout().setPaintDevice(writer)
        qdoc.setPageSize(QSizeF(text_w, text_h))
    pages = qdoc.pageCount()
    painter = QPainter(writer)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    num_font = QFont(opts.font)
    num_font.setPointSizeF(max(7.0, opts.font_size * 0.85))
    for i in range(pages):
        if i:
            writer.newPage()
        left = mm(opts.margin_inner)
        if opts.mirror and i % 2 == 1:
            left = mm(opts.margin_outer)
        painter.save()
        painter.translate(left, mm(opts.margin_top) - i * text_h)
        qdoc.drawContents(painter, QRectF(0, i * text_h, text_w, text_h))
        painter.restore()
        if opts.page_numbers and not (opts.title_page and i == 0):
            painter.save()
            painter.setFont(num_font)
            painter.setPen(QColor("#333333"))
            y = page_h_total - mm(opts.margin_bottom) * 0.55
            painter.drawText(QRectF(left, y - pt(10), text_w, pt(20)), Qt.AlignmentFlag.AlignHCenter, str(i + 1))
            painter.restore()
    painter.end()
    os.replace(tmp, path)
