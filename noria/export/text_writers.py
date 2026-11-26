"""Exportação em texto simples e Markdown."""
from __future__ import annotations

import os
import re
from pathlib import Path

from .model import Block, Document, ExportOptions, Run


def _atomic_write(path: Path, text: str) -> None:
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def write_txt(doc: Document, path, opts: ExportOptions) -> None:
    lines: list[str] = []
    if opts.title_page:
        lines += [doc.title.upper()]
        if doc.subtitle:
            lines.append(doc.subtitle)
        if doc.author:
            lines.append(doc.author)
        lines += ["", ""]
    for b in doc.blocks:
        t = b.text
        if b.kind == "h":
            lines += ["", t.upper() if b.level <= 1 or b.part else t, ""]
        elif b.kind == "break":
            lines += ["", (b.text or opts.separator).center(40).rstrip(), ""]
        elif b.kind == "li":
            mark = f"{b.number}." if b.ordered else "-"
            if b.checked is not None:
                mark = "[x]" if b.checked else "[ ]"
            lines.append("  " * (b.level - 1) + f"{mark} {t}")
        elif b.kind == "quote":
            lines += ["    " + t, ""]
        elif b.kind == "field":
            lines.append(f"{b.label}: {t}" if t else f"{b.label}:")
        elif b.kind == "image":
            continue
        else:
            lines += [t, ""]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"
    _atomic_write(Path(path), text)


_MD_ESC = re.compile(r"([\\`*_\[\]])")


def _md_runs(runs: list[Run]) -> str:
    out = []
    for r in runs:
        t = _MD_ESC.sub(r"\\\1", r.text)
        if not t.strip():
            out.append(t)
            continue
        lead = t[: len(t) - len(t.lstrip())]
        trail = t[len(t.rstrip()):]
        core = t.strip()
        if r.b and r.i:
            core = f"***{core}***"
        elif r.b:
            core = f"**{core}**"
        elif r.i:
            core = f"*{core}*"
        if r.s:
            core = f"~~{core}~~"
        if r.u:
            core = f"<u>{core}</u>"
        out.append(lead + core + trail)
    s = "".join(out).replace("\n", "  \n")
    return re.sub(r"^(\s*)([#>+\-]|\d+\.)(\s)", r"\1\\\2\3", s)


def write_md(doc: Document, path, opts: ExportOptions) -> None:
    lines: list[str] = []
    if opts.title_page:
        lines.append(f"# {doc.title}")
        if doc.subtitle:
            lines.append(f"*{doc.subtitle}*")
        if doc.author:
            lines.append(f"\n{doc.author}")
        lines.append("")
    shift = 1 if opts.title_page else 0
    prev = ""
    for b in doc.blocks:
        if b.kind == "h":
            level = min(6, b.level + shift)
            lines += ["", "#" * level + " " + _md_runs(b.runs).replace("  \n", " "), ""]
        elif b.kind == "break":
            lines += ["", "* * *", ""]
        elif b.kind == "li":
            indent = "  " * (b.level - 1)
            mark = f"{b.number}." if b.ordered else "-"
            if b.checked is not None:
                mark = "- [x]" if b.checked else "- [ ]"
            if prev != "li":
                lines.append("")
            lines.append(f"{indent}{mark} {_md_runs(b.runs)}")
        elif b.kind == "quote":
            lines += ["", "> " + _md_runs(b.runs), ""]
        elif b.kind == "field":
            t = _md_runs(b.runs)
            lines += ["", f"**{b.label}:** {t}".rstrip()]
        elif b.kind == "image":
            rel = Path(b.image)
            lines += ["", f"![{b.label or rel.stem}]({rel.as_uri()})", ""]
        else:
            body = _md_runs(b.runs)
            if b.align == "center":
                body = f'<p align="center">{body}</p>'
            lines += [body, ""]
        prev = b.kind
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"
    _atomic_write(Path(path), text)
