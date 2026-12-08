"""Comparação entre versões: diferenças por palavra, sem alterar nenhuma das duas."""
from __future__ import annotations

import difflib
import html
import re

TOKEN = re.compile(r"\s+|[^\s]+")


def diff_html(old: str, new: str, del_color: str = "#e0766a", ins_color: str = "#86c27f") -> tuple[str, dict]:
    """HTML com o que saiu (riscado) e o que entrou (sublinhado), e um resumo {removidas, inseridas}."""
    a, b = TOKEN.findall(old or ""), TOKEN.findall(new or "")
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out: list[str] = []
    stats = {"removidas": 0, "inseridas": 0}

    def chunk(tokens: list[str]) -> str:
        return html.escape("".join(tokens)).replace("\n", "<br>")

    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            out.append(chunk(a[i1:i2]))
            continue
        if op in ("delete", "replace"):
            stats["removidas"] += sum(1 for t in a[i1:i2] if t.strip())
            out.append(f'<span style="color:{del_color}; text-decoration: line-through">{chunk(a[i1:i2])}</span>')
        if op in ("insert", "replace"):
            stats["inseridas"] += sum(1 for t in b[j1:j2] if t.strip())
            out.append(f'<span style="color:{ins_color}; text-decoration: underline">{chunk(b[j1:j2])}</span>')
    return "".join(out), stats
