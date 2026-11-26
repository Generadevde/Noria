"""Regras de formatação compartilhadas pelo editor e pela exportação."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import (QFont, QTextBlock, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument,
                           QTextFormat, QTextListFormat)

QUOTE_MARGIN = 36.0
SEPARATOR_CHOICES = ["* * *", "⁂", "❦", "#", "~", "· · ·", "— — —", "◇"]
KNOWN_SEPARATORS = set(SEPARATOR_CHOICES) | {"***", "* * * *", "*", "---", "—", "o", "x"}
HEADING_ADJ = {1: 3, 2: 2, 3: 1}
LINE_HEIGHT_TYPE = int(QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
SINGLE_HEIGHT_TYPE = int(QTextBlockFormat.LineHeightTypes.SingleHeight.value)

_BODY_RE = re.compile(r"<body[^>]*>", re.IGNORECASE)
_ROOT_OPEN_RE = re.compile(r'<table style="-qt-table-type: root;[^"]*">\s*<tr>\s*<td style="border: none;">',
                           re.IGNORECASE)


def clean_html(html: str) -> str:
    """Remove do HTML o que é aparência da tela (fonte padrão, margens da página)."""
    if not html:
        return html
    html = _BODY_RE.sub("<body>", html, count=1)
    m = _ROOT_OPEN_RE.search(html)
    if m:
        html = html[:m.start()] + html[m.end():]
        end = html.rfind("</td></tr></table>")
        if end >= 0:
            html = html[:end] + html[end + len("</td></tr></table>"):]
    return html


@dataclass
class EditorStyle:
    font: str = "Literata"
    size: float = 13.0
    line_height: int = 165
    indent: float = 1.6
    paragraph_spacing: int = 4
    width: int = 720
    margin_top: int = 36
    margin_side: int = 40
    align: str = "left"
    text_color: str = ""
    bg_color: str = ""
    page_mode: bool = False
    separator: str = "* * *"
    zoom: int = 100
    first_indent_after_break: bool = True
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_settings(cls, editor: dict[str, Any], separator: str = "* * *", zoom: int = 100) -> "EditorStyle":
        s = cls()
        for k, v in (editor or {}).items():
            if hasattr(s, k) and k != "extra":
                try:
                    setattr(s, k, type(getattr(s, k))(v) if not isinstance(getattr(s, k), str) else str(v))
                except (TypeError, ValueError):
                    pass
        s.separator = separator or "* * *"
        s.zoom = zoom
        return s

    @property
    def point_size(self) -> float:
        return max(6.0, self.size * self.zoom / 100.0)

    @property
    def em_px(self) -> float:
        return self.size * 96.0 / 72.0

    def font_obj(self) -> QFont:
        f = QFont(self.font)
        f.setPointSizeF(self.point_size)
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        return f


def is_separator(text: str, configured: str = "") -> bool:
    t = text.strip()
    if not t or len(t) > 12:
        return False
    return t in KNOWN_SEPARATORS or (configured and t == configured.strip())


def is_quote(fmt: QTextBlockFormat) -> bool:
    return fmt.leftMargin() >= QUOTE_MARGIN - 1 and fmt.rightMargin() >= QUOTE_MARGIN - 1


def block_kind(block: QTextBlock, separator: str = "") -> str:
    fmt = block.blockFormat()
    level = fmt.headingLevel()
    if 1 <= level <= 6:
        return f"h{min(level, 3)}"
    if block.textList() is not None:
        return "list"
    if is_separator(block.text(), separator):
        return "separator"
    if is_quote(fmt):
        return "quote"
    return "p"


def style_block_format(fmt: QTextBlockFormat, kind: str, st: EditorStyle, first: bool = False,
                       after_break: bool = False) -> QTextBlockFormat:
    em = st.em_px
    if kind.startswith("h"):
        fmt.setLineHeight(118, LINE_HEIGHT_TYPE)
        fmt.setTextIndent(0)
        fmt.setTopMargin(0 if first else em * 1.3)
        fmt.setBottomMargin(em * 0.55)
    elif kind == "separator":
        fmt.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        fmt.setLineHeight(100, SINGLE_HEIGHT_TYPE)
        fmt.setTextIndent(0)
        fmt.setTopMargin(em * 0.9)
        fmt.setBottomMargin(em * 0.9)
    elif kind == "list":
        fmt.setLineHeight(st.line_height, LINE_HEIGHT_TYPE)
        fmt.setTextIndent(0)
        fmt.setTopMargin(0)
        fmt.setBottomMargin(max(1, st.paragraph_spacing // 2))
    elif kind == "quote":
        fmt.setLineHeight(st.line_height, LINE_HEIGHT_TYPE)
        fmt.setTextIndent(0)
        fmt.setTopMargin(st.paragraph_spacing + 4)
        fmt.setBottomMargin(st.paragraph_spacing + 6)
    else:
        fmt.setLineHeight(st.line_height, LINE_HEIGHT_TYPE)
        no_indent = after_break and not st.first_indent_after_break
        centered = fmt.alignment() & (Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignRight)
        fmt.setTextIndent(0 if (no_indent or centered) else st.indent * em)
        fmt.setTopMargin(0)
        fmt.setBottomMargin(st.paragraph_spacing)
    if kind in ("p", "quote", "list"):
        a = fmt.alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        if a in (Qt.AlignmentFlag(0), Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignLeading,
                 Qt.AlignmentFlag.AlignJustify) or not fmt.hasProperty(QTextFormat.Property.BlockAlignment):
            fmt.setAlignment(Qt.AlignmentFlag.AlignJustify if st.align == "justify" else Qt.AlignmentFlag.AlignLeft)
    return fmt


def apply_style(doc: QTextDocument, st: EditorStyle) -> None:
    """Aplica o estilo do projeto (entrelinha, recuo, espaçamento) a todos os parágrafos."""
    doc.setDefaultFont(st.font_obj())
    doc.setDocumentMargin(0)
    doc.setIndentWidth(st.em_px * 2)
    cursor = QTextCursor(doc)
    block = doc.begin()
    prev_kind = None
    first = True
    while block.isValid():
        kind = block_kind(block, st.separator)
        fmt = style_block_format(QTextBlockFormat(block.blockFormat()), kind, st, first,
                                 after_break=prev_kind in (None, "separator", "h1", "h2", "h3"))
        cursor.setPosition(block.position())
        cursor.setBlockFormat(fmt)
        prev_kind = kind
        first = False
        block = block.next()


def restyle_blocks(doc: QTextDocument, st: EditorStyle, start: int, end: int, cursor: QTextCursor) -> None:
    block = doc.findBlock(start)
    last = doc.findBlock(end)
    prev = block.previous()
    prev_kind = block_kind(prev, st.separator) if prev.isValid() else None
    while block.isValid():
        kind = block_kind(block, st.separator)
        fmt = style_block_format(QTextBlockFormat(block.blockFormat()), kind, st, not prev.isValid(),
                                 after_break=prev_kind in (None, "separator", "h1", "h2", "h3"))
        cursor.setPosition(block.position())
        cursor.setBlockFormat(fmt)
        prev_kind = kind
        prev = block
        if block == last:
            break
        block = block.next()


def heading_char_format(level: int) -> QTextCharFormat:
    cf = QTextCharFormat()
    cf.setProperty(QTextFormat.Property.FontSizeAdjustment, HEADING_ADJ.get(level, 1))
    cf.setFontWeight(QFont.Weight.Bold)
    return cf


def sanitize_document(src: QTextDocument, separator: str = "") -> QTextDocument:
    """Copia só a formatação literária (negrito, itálico, títulos, listas, citações) de um texto colado."""
    out = QTextDocument()
    c = QTextCursor(out)
    first = True
    block = src.begin()
    current_list = None
    current_list_key = None
    while block.isValid():
        bf_src = block.blockFormat()
        bf = QTextBlockFormat()
        level = bf_src.headingLevel()
        if 1 <= level <= 3:
            bf.setHeadingLevel(level)
        if is_quote(bf_src) and not block.textList():
            bf.setLeftMargin(QUOTE_MARGIN)
            bf.setRightMargin(QUOTE_MARGIN)
        a = bf_src.alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        if a in (Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignRight):
            bf.setAlignment(a)
        if first:
            c.setBlockFormat(bf)
            first = False
        else:
            c.insertBlock(bf, QTextCharFormat())
        tl = block.textList()
        if tl is not None:
            key = id(tl)
            if key != current_list_key:
                lf = QTextListFormat()
                lf.setStyle(tl.format().style())
                lf.setIndent(max(1, tl.format().indent()))
                current_list = c.createList(lf)
                current_list_key = key
            else:
                current_list.add(c.block())
            m = bf_src.marker()
            if m != QTextBlockFormat.MarkerType.NoMarker:
                f2 = c.blockFormat()
                f2.setMarker(m)
                c.setBlockFormat(f2)
        else:
            current_list_key = None
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                src_cf = frag.charFormat()
                cf = QTextCharFormat()
                if src_cf.fontWeight() >= 600 and not (1 <= level <= 3):
                    cf.setFontWeight(QFont.Weight.Bold)
                if src_cf.fontItalic():
                    cf.setFontItalic(True)
                if src_cf.fontUnderline() and not src_cf.isAnchor():
                    cf.setFontUnderline(True)
                if src_cf.fontStrikeOut():
                    cf.setFontStrikeOut(True)
                if 1 <= level <= 3:
                    cf.merge(heading_char_format(level))
                text = frag.text().replace("￼", "")
                if text:
                    c.insertText(text, cf)
            it += 1
        block = block.next()
    return out
