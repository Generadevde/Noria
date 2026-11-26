"""Utilidades de texto: contagem de palavras, normalização para busca, HTML → texto."""
from __future__ import annotations

import html
import re
import unicodedata
from datetime import datetime
from html.parser import HTMLParser

WORD_RE = re.compile(r"[^\W_]+(?:[-'’][^\W_]+)*", re.UNICODE)


def count_words(text: str) -> int:
    if not text:
        return 0
    return sum(1 for _ in WORD_RE.finditer(text))


def count_chars(text: str, spaces: bool = True) -> int:
    if not text:
        return 0
    text = text.replace(" ", "\n").replace(" ", "\n")
    if spaces:
        return len(text.replace("\n", ""))
    return sum(1 for c in text if not c.isspace())


_FOLD_CACHE: dict[str, str] = {}


def _fold_char(c: str) -> str:
    r = _FOLD_CACHE.get(c)
    if r is not None:
        return r
    base = unicodedata.normalize("NFD", c)[0] if c else c
    low = base.lower()
    r = low if len(low) == 1 else base
    if len(r) != 1:
        r = c
    _FOLD_CACHE[c] = r
    return r


def fold(text: str) -> str:
    """Minúsculas e sem acentos, preservando o comprimento (índices batem com o original)."""
    if not text:
        return ""
    if text.isascii():
        return text.lower()
    return "".join(_fold_char(c) for c in text)


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def today_iso() -> str:
    return datetime.now().date().isoformat()


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def human_datetime(value: str | None) -> str:
    dt = parse_iso(value)
    if not dt:
        return "—"
    now = datetime.now()
    if dt.date() == now.date():
        return f"hoje, {dt:%H:%M}"
    delta = (now.date() - dt.date()).days
    if delta == 1:
        return f"ontem, {dt:%H:%M}"
    if dt.year == now.year:
        return f"{dt.day} {MONTHS[dt.month - 1]}, {dt:%H:%M}"
    return f"{dt.day} {MONTHS[dt.month - 1]} {dt.year}"


def plural(n: int, singular: str, plural_form: str | None = None) -> str:
    word = singular if n == 1 else (plural_form or singular + "s")
    return f"{format_int(n)} {word}"


def format_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


class _TextExtractor(HTMLParser):
    BLOCKS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "tr", "br", "hr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "head", "script", "title"):
            self._skip += 1
        elif tag in self.BLOCKS and self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style", "head", "script", "title"):
            self._skip = max(0, self._skip - 1)
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_plain(markup: str) -> str:
    if not markup:
        return ""
    if "<" not in markup:
        return markup
    p = _TextExtractor()
    p.feed(markup)
    p.close()
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]*\n[ \t\r\f\v]*", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def plain_to_html(text: str) -> str:
    """Texto simples → HTML mínimo de parágrafos (para importação)."""
    paras = [p for p in re.split(r"\n\s*\n|\n", text or "")]
    return "".join(f"<p>{html.escape(p)}</p>" for p in paras)


def safe_filename(name: str, fallback: str = "sem-titulo") -> str:
    name = unicodedata.normalize("NFC", name or "").strip()
    name = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name[:80] or fallback


def snippet(body: str, body_folded: str, needle_folded: str, radius: int = 70) -> tuple[str, list[tuple[int, int]]]:
    """Trecho em torno da primeira ocorrência; devolve (texto, [(ini, fim)] destaques)."""
    idx = body_folded.find(needle_folded) if needle_folded else -1
    if idx < 0:
        s = body[: radius * 2].replace("\n", " ")
        return (s + ("…" if len(body) > radius * 2 else "")), []
    start = max(0, idx - radius)
    end = min(len(body), idx + len(needle_folded) + radius)
    if start > 0:
        sp = body.rfind(" ", start - 15, start + 10)
        if sp > 0:
            start = sp + 1
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(body) else ""
    chunk = body[start:end].replace("\n", " ")
    chunk_f = body_folded[start:end]
    hl = []
    pos = 0
    while True:
        j = chunk_f.find(needle_folded, pos)
        if j < 0:
            break
        hl.append((j + len(prefix), j + len(prefix) + len(needle_folded)))
        pos = j + max(1, len(needle_folded))
    return prefix + chunk + suffix, hl
