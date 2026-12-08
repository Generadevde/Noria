"""Operações sobre o texto rico do editor (HTML do Qt): dividir, juntar e extrair texto simples."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextBlockFormat, QTextCursor, QTextDocument, QTextDocumentFragment

from ..ui.editor.textformat import clean_html, is_separator


def _doc(html: str) -> QTextDocument:
    doc = QTextDocument()
    if html and "<" in html:
        doc.setHtml(clean_html(html))
    elif html:
        doc.setPlainText(html)
    return doc


def plain_of(doc: QTextDocument) -> str:
    return doc.toPlainText().replace(" ", "\n").replace(" ", "\n").replace("￼", "")


def html_plain(html: str) -> str:
    return plain_of(_doc(html))


def _slice(doc: QTextDocument, start: int, end: int) -> str:
    """HTML do trecho [start, end) do documento ("" se só houver espaços)."""
    if end <= start:
        return ""
    c = QTextCursor(doc)
    c.setPosition(start)
    c.setPosition(min(end, doc.characterCount() - 1), QTextCursor.MoveMode.KeepAnchor)
    sub = QTextDocument()
    QTextCursor(sub).insertFragment(QTextDocumentFragment(c))
    if not sub.toPlainText().strip():
        return ""
    return clean_html(sub.toHtml())


def split_html(html: str, mode: str, fallback_title: str, separator: str = "* * *") -> list[tuple[str, str]]:
    """Divide um texto em pedaços [(título, html)].

    ``mode="headings"``: divide pelo nível de título mais alto presente; o título vira o nome do pedaço.
    ``mode="separator"``: divide nos separadores de cena (* * *, ⁂…); os pedaços recebem nomes numerados.
    Nenhuma palavra é perdida: o que vem antes do primeiro título fica num pedaço próprio.
    """
    doc = _doc(html)
    pieces: list[tuple[str, int, int]] = []
    if mode == "headings":
        levels = []
        b = doc.begin()
        while b.isValid():
            lv = b.blockFormat().headingLevel()
            if lv and b.text().strip():
                levels.append(lv)
            b = b.next()
        if not levels:
            return [(fallback_title, clean_html(doc.toHtml()) if doc.toPlainText().strip() else "")]
        top = min(levels)
        title, start = None, 0
        b = doc.begin()
        while b.isValid():
            if b.blockFormat().headingLevel() == top and b.text().strip():
                if b.position() > start or title is not None:
                    pieces.append((title or fallback_title, start, b.position()))
                title = b.text().strip()
                start = b.position() + b.length()
            b = b.next()
        pieces.append((title or fallback_title, start, doc.characterCount()))
    elif mode == "separator":
        start, n = 0, 1
        b = doc.begin()
        while b.isValid():
            if is_separator(b.text(), separator):
                pieces.append((f"{fallback_title} {n}", start, b.position()))
                n += 1
                start = b.position() + b.length()
            b = b.next()
        pieces.append((f"{fallback_title} {n}", start, doc.characterCount()))
    else:
        raise ValueError(f"modo de divisão desconhecido: {mode}")
    out: list[tuple[str, str]] = []
    for title, s, e in pieces:
        h = _slice(doc, s, e)
        if h or (mode == "headings" and title != fallback_title):
            out.append((title, h))
    return out


def merge_html(first: str, second: str, separator: str | None = "* * *") -> str:
    """Junta dois textos, opcionalmente com um separador de cena centralizado entre eles."""
    doc = _doc(first)
    c = QTextCursor(doc)
    c.movePosition(QTextCursor.MoveOperation.End)
    if doc.toPlainText().strip():
        if separator:
            c.insertBlock()
            fmt = QTextBlockFormat()
            fmt.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            c.setBlockFormat(fmt)
            c.insertText(separator)
        c.insertBlock()
        c.setBlockFormat(QTextBlockFormat())
    other = _doc(second)
    oc = QTextCursor(other)
    oc.select(QTextCursor.SelectionType.Document)
    c.insertFragment(QTextDocumentFragment(oc))
    return clean_html(doc.toHtml())


def selection_html(html: str, start: int, end: int) -> str:
    """HTML de um intervalo de caracteres do texto (posições do QTextDocument)."""
    return _slice(_doc(html), start, end)
