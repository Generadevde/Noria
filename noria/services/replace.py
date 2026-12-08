"""Substituição global com prévia: encontra ocorrências no manuscrito, o autor escolhe quais trocar.

Cada texto alterado ganha antes uma versão no histórico ("antes de substituir"). Edições publicadas nunca são tocadas
(ficam em outras tabelas, congeladas)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QTextCursor, QTextDocument

from ..core.manuscript import DOCUMENT_KINDS
from ..core.project import Project
from ..ui.editor.textformat import clean_html
from .richtext import plain_of


@dataclass
class Hit:
    node_id: int
    title: str
    start: int
    end: int
    context: str


def _regex(term: str, whole: bool, case: bool) -> QRegularExpression:
    pat = re.escape(term)
    if whole:
        pat = rf"(?<![\w]){pat}(?![\w])"
    rx = QRegularExpression(pat)
    opts = QRegularExpression.PatternOption.UseUnicodePropertiesOption
    if not case:
        opts |= QRegularExpression.PatternOption.CaseInsensitiveOption
    rx.setPatternOptions(opts)
    return rx


def _nodes(p: Project, scope: int | None) -> list[dict]:
    m = p.manuscript
    if scope is None:
        infos = m.flat("manuscript") + m.flat("drafts")
        ids = [i.id for i in infos if i.kind in DOCUMENT_KINDS]
    else:
        ids = [i for i in [scope] + m.descendant_ids(scope) if m.is_active(i)]
    out = []
    for nid in ids:
        n = m.get(nid)
        if n and n["kind"] in DOCUMENT_KINDS:
            out.append(n)
    return out


def find(p: Project, term: str, scope: int | None = None, whole: bool = True, case: bool = False) -> list[Hit]:
    if not term.strip():
        return []
    rx = _regex(term, whole, case)
    hits: list[Hit] = []
    for n in _nodes(p, scope):
        if term.lower() not in (n["plain"] or "").lower():
            continue
        doc = QTextDocument()
        doc.setHtml(clean_html(n["content"]) if "<" in (n["content"] or "") else "")
        if not n["content"] or "<" not in n["content"]:
            doc.setPlainText(n["content"] or "")
        plain = plain_of(doc)
        c = doc.find(rx, 0)
        while not c.isNull():
            s, e = c.selectionStart(), c.selectionEnd()
            ctx = plain[max(0, s - 50):s] + "[" + plain[s:e] + "]" + plain[e:e + 50]
            hits.append(Hit(n["id"], n["title"], s, e, " ".join(ctx.split())))
            c = doc.find(rx, c)
    return hits


def apply(p: Project, term: str, replacement: str, chosen: list[Hit], whole: bool = True, case: bool = False) -> int:
    """Troca só as ocorrências escolhidas. Devolve quantas foram trocadas."""
    by_node: dict[int, set[int]] = {}
    for h in chosen:
        by_node.setdefault(h.node_id, set()).add(h.start)
    rx = _regex(term, whole, case)
    done = 0
    for nid, starts in by_node.items():
        n = p.manuscript.get(nid)
        if not n:
            continue
        doc = QTextDocument()
        if "<" in (n["content"] or ""):
            doc.setHtml(clean_html(n["content"]))
        else:
            doc.setPlainText(n["content"] or "")
        cursors = []
        c = doc.find(rx, 0)
        while not c.isNull():
            if c.selectionStart() in starts:
                cursors.append(QTextCursor(c))
            c = doc.find(rx, c)
        if not cursors:
            continue
        p.revisions.snapshot("node", nid, n["title"], n["content"], n["word_count"], "antes de substituir", force=True)
        for cur in reversed(cursors):  # de trás para frente: posições anteriores continuam válidas
            cur.insertText(replacement)
            done += 1
        p.manuscript.save_content(nid, clean_html(doc.toHtml()), plain_of(doc), count_progress=False)
    return done
