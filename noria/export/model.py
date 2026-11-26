"""Modelo intermediário da exportação: blocos semânticos independentes de formato."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

PAGE_SIZES_MM = {
    "A4": (210.0, 297.0),
    "A5": (148.0, 210.0),
    "Carta": (215.9, 279.4),
    "14x21 cm": (140.0, 210.0),
    "16x23 cm": (160.0, 230.0),
    "6x9 pol.": (152.4, 228.6),
    "5,5x8,5 pol.": (139.7, 215.9),
}


@dataclass
class Run:
    text: str
    b: bool = False
    i: bool = False
    u: bool = False
    s: bool = False


@dataclass
class Block:
    kind: str                       # p | h | quote | li | break | pagebreak | image | field | spacer
    runs: list[Run] = field(default_factory=list)
    level: int = 0                  # nível do título ou da lista
    align: str = ""                 # "" | center | right | justify
    ordered: bool = False
    number: int = 0
    checked: bool | None = None
    toc: bool = False               # entra no sumário
    new_page: bool = False          # começa em página nova
    first: bool = False             # primeiro parágrafo após título/separador (sem recuo)
    image: str = ""                 # caminho da imagem
    label: str = ""                 # rótulo (fichas)
    part: bool = False              # título de parte/livro (página própria, centralizado)

    @property
    def text(self) -> str:
        return "".join(r.text for r in self.runs)


@dataclass
class Document:
    title: str
    subtitle: str = ""
    author: str = ""
    description: str = ""
    language: str = "pt-BR"
    blocks: list[Block] = field(default_factory=list)
    cover: str | None = None
    kind: str = "book"              # book | sheet

    def headings(self) -> list[Block]:
        return [b for b in self.blocks if b.kind == "h" and b.toc]


@dataclass
class ExportOptions:
    fmt: str = "pdf"
    page_size: str = "A5"
    margin_top: float = 20.0        # mm
    margin_bottom: float = 20.0
    margin_inner: float = 20.0
    margin_outer: float = 16.0
    mirror: bool = False
    font: str = "Literata"
    font_size: float = 11.0         # pt
    line_height: float = 1.2
    indent_mm: float = 6.0
    paragraph_spacing: float = 0.0  # pt depois de cada parágrafo
    justify: bool = True
    page_numbers: bool = True
    toc: bool = True
    title_page: bool = True
    chapter_new_page: bool = True
    numbered_chapters: bool = False
    scene_titles: bool = False
    separator: str = "* * *"
    embed_font: bool = True
    include_synopsis: bool = False
    appendix_encyclopedia: bool = False
    appendix_timeline: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ExportOptions":
        o = cls()
        for k, v in (data or {}).items():
            if hasattr(o, k):
                try:
                    setattr(o, k, type(getattr(o, k))(v))
                except (TypeError, ValueError):
                    pass
        return o

    def page_mm(self) -> tuple[float, float]:
        return PAGE_SIZES_MM.get(self.page_size, PAGE_SIZES_MM["A5"])
