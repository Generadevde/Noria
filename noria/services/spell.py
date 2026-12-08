"""Corretor ortográfico opcional (português do Brasil por padrão).

Usa a biblioteca Hunspell do sistema (no Linux Mint ela já vem instalada; é a mesma do LibreOffice e do
Firefox) por ``ctypes`` — rápida e sem dependências novas. Se ela não existir, tenta o ``spylls`` (Python puro), se
estiver instalado. Sem nenhum dos dois, o corretor fica desligado e a interface explica por quê.

O dicionário pt_BR vem do sistema (``/usr/share/hunspell``) ou é baixado com um clique do repositório oficial de
dicionários do LibreOffice (VERO, LGPLv3/MPL), numa versão fixa conferida por SHA-256. Nada do texto sai do
computador: a verificação é toda local.

Palavras do próprio universo (títulos e apelidos da enciclopédia, nomes do manuscrito) contam como corretas; o
dicionário pessoal fica em ``<dados>/dicionarios/pessoal.txt``.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import hashlib
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..core.paths import data_dir

WORD_RE = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")
DIC_COMMIT = "79195b017e6d70151337856c59e7d13d311d6630"
DIC_BASE = f"https://raw.githubusercontent.com/LibreOffice/dictionaries/{DIC_COMMIT}/pt_BR/"
DIC_FILES = {"pt_BR.aff": (979_792, "21d8ad2a769a60e17e2b5ea4ef11d4d593a58b9e2a82d642ef82d6a4c5523865"),
             "pt_BR.dic": (4_477_695, "a38bfb26b68ece2834e79fe83e48d5792652970ace12db89d1b9674bf9933183")}
SYSTEM_DIRS = ["/usr/share/hunspell", "/usr/share/myspell/dicts", "/usr/share/myspell", "/usr/local/share/hunspell",
               "/opt/homebrew/share/hunspell", "/Library/Spelling"]
LIB_NAMES = ["libhunspell-1.7.so.0", "libhunspell-1.6.so.0", "libhunspell.so", "libhunspell-1.7.dylib",
             "libhunspell.dylib", "libhunspell-1.7-0.dll", "libhunspell.dll", "hunspell.dll"]


def dict_dir() -> Path:
    return data_dir() / "dicionarios"


def personal_path() -> Path:
    return dict_dir() / "pessoal.txt"


def find_dictionary(lang: str = "pt_BR") -> tuple[Path, Path] | None:
    for folder in [dict_dir()] + [Path(d) for d in SYSTEM_DIRS]:
        aff, dic = folder / f"{lang}.aff", folder / f"{lang}.dic"
        if aff.exists() and dic.exists():
            return aff, dic
    return None


def _load_lib():
    names = list(LIB_NAMES)
    found = ctypes.util.find_library("hunspell") or ctypes.util.find_library("hunspell-1.7")
    if found:
        names.insert(0, found)
    for n in names:
        try:
            lib = ctypes.CDLL(n)
        except OSError:
            continue
        c_char_pp = ctypes.POINTER(ctypes.c_char_p)
        lib.Hunspell_create.restype = ctypes.c_void_p
        lib.Hunspell_create.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        lib.Hunspell_destroy.argtypes = [ctypes.c_void_p]
        lib.Hunspell_spell.restype = ctypes.c_int
        lib.Hunspell_spell.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.Hunspell_suggest.restype = ctypes.c_int
        lib.Hunspell_suggest.argtypes = [ctypes.c_void_p, ctypes.POINTER(c_char_pp), ctypes.c_char_p]
        lib.Hunspell_free_list.argtypes = [ctypes.c_void_p, ctypes.POINTER(c_char_pp), ctypes.c_int]
        lib.Hunspell_add.restype = ctypes.c_int
        lib.Hunspell_add.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        return lib
    return None


def engine_available() -> str:
    """Qual motor existe neste computador: 'hunspell', 'spylls' ou ''."""
    if _load_lib() is not None:
        return "hunspell"
    try:
        import spylls  # noqa: F401
        return "spylls"
    except ImportError:
        return ""


class _Hunspell:
    def __init__(self, aff: Path, dic: Path) -> None:
        self.lib = _load_lib()
        if self.lib is None:
            raise OSError("biblioteca Hunspell não encontrada")
        enc = "utf-8"
        with open(aff, "rb") as f:
            for line in f:
                if line.startswith(b"SET "):
                    enc = line.split()[1].decode("ascii", "replace").lower().replace("microsoft-cp", "cp")
                    break
        self.enc = enc
        self.h = self.lib.Hunspell_create(os.fsencode(str(aff)), os.fsencode(str(dic)))
        if not self.h:
            raise OSError("não foi possível abrir o dicionário")
        self.lock = threading.Lock()

    def _b(self, w: str) -> bytes | None:
        try:
            return w.encode(self.enc)
        except UnicodeEncodeError:
            return None

    def spell(self, w: str) -> bool:
        b = self._b(w)
        if b is None:
            return False
        with self.lock:
            return bool(self.lib.Hunspell_spell(self.h, b))

    def suggest(self, w: str) -> list[str]:
        b = self._b(w)
        if b is None:
            return []
        lst = ctypes.POINTER(ctypes.c_char_p)()
        with self.lock:
            n = self.lib.Hunspell_suggest(self.h, ctypes.byref(lst), b)
            out = [lst[i].decode(self.enc, "replace") for i in range(n)]
            if n:
                self.lib.Hunspell_free_list(self.h, ctypes.byref(lst), n)
        return out

    def add(self, w: str) -> None:
        b = self._b(w)
        if b is not None:
            with self.lock:
                self.lib.Hunspell_add(self.h, b)

    def close(self) -> None:
        if self.h:
            self.lib.Hunspell_destroy(self.h)
            self.h = None


class _Spylls:
    def __init__(self, aff: Path, dic: Path) -> None:
        from spylls.hunspell import Dictionary
        self.d = Dictionary.from_files(str(aff.with_suffix("")))
        self.extra: set[str] = set()

    def spell(self, w: str) -> bool:
        return w in self.extra or bool(self.d.lookup(w))

    def suggest(self, w: str) -> list[str]:
        out = []
        for s in self.d.suggest(w):
            out.append(s)
            if len(out) >= 8:
                break
        return out

    def add(self, w: str) -> None:
        self.extra.add(w)

    def close(self) -> None:
        pass


@dataclass
class Status:
    engine: str
    dictionary: str
    ready: bool
    message: str


class SpellChecker:
    def __init__(self, aff: Path, dic: Path) -> None:
        try:
            self.backend = _Hunspell(aff, dic)
            self.engine = "hunspell"
        except OSError:
            self.backend = _Spylls(aff, dic)
            self.engine = "spylls"
        self.cache: dict[str, bool] = {}
        self.project_words: set[str] = set()
        self.ignored: set[str] = set()
        self.personal: set[str] = set()
        p = personal_path()
        if p.exists():
            for w in p.read_text(encoding="utf-8").splitlines():
                if w.strip():
                    self.personal.add(w.strip())
                    self.backend.add(w.strip())

    def known_extra(self, w: str) -> bool:
        lw = w.lower()
        return lw in self.project_words or w in self.ignored or w in self.personal or lw in self.personal

    def check(self, word: str) -> bool:
        r = self.cache.get(word)
        if r is not None:
            return r
        w = word.replace("’", "'")
        if len(w) < 2 or (w.isupper() and len(w) <= 5) or self.known_extra(w):
            ok = True
        else:
            ok = self.backend.spell(w)
            if not ok and "-" in w:  # ênclises e compostos: “disse-lhe”, “bem-te-vi”
                ok = all(self.backend.spell(part) or self.known_extra(part) for part in w.split("-") if part)
            if not ok and w[:1].isupper() and w[1:].islower():
                ok = self.backend.spell(w.lower())
        if len(self.cache) > 200_000:
            self.cache.clear()
        self.cache[word] = ok
        return ok

    def misspelled(self, text: str) -> list[tuple[int, int, str]]:
        return [(m.start(), m.end(), m.group(0)) for m in WORD_RE.finditer(text) if not self.check(m.group(0))]

    def suggest(self, word: str, n: int = 7) -> list[str]:
        return self.backend.suggest(word.replace("’", "'"))[:n]

    def ignore(self, word: str) -> None:
        self.ignored.add(word)
        self.cache.pop(word, None)

    def add_personal(self, word: str) -> None:
        self.personal.add(word)
        self.backend.add(word)
        self.cache.pop(word, None)
        p = personal_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(word + "\n")

    def set_project_words(self, words: set[str]) -> None:
        self.project_words = {w.lower() for w in words}
        self.cache.clear()

    def close(self) -> None:
        self.backend.close()


# ---- instância única, carregada em segundo plano -------------------------------------------------------------
_checker: SpellChecker | None = None
_loading: threading.Thread | None = None
_error = ""
enabled = True


def active() -> SpellChecker | None:
    return _checker if enabled else None


def preload(lang: str = "pt_BR") -> None:
    """Carrega o dicionário sem travar a interface (a chamada à biblioteca C libera o interpretador)."""
    global _loading
    if _checker is not None or (_loading is not None and _loading.is_alive()):
        return
    found = find_dictionary(lang)
    if not found or not engine_available():
        return

    def run():
        global _checker, _error
        try:
            _checker = SpellChecker(*found)
        except Exception as exc:  # noqa: BLE001
            _error = str(exc)
    _loading = threading.Thread(target=run, daemon=True)
    _loading.start()


def wait(timeout: float = 10.0) -> bool:
    if _loading is not None:
        _loading.join(timeout)
    return _checker is not None


def reset() -> None:
    global _checker, _loading
    if _checker is not None:
        _checker.close()
    _checker, _loading = None, None


def status(lang: str = "pt_BR") -> Status:
    eng = engine_available()
    found = find_dictionary(lang)
    if not eng:
        return Status("", "", False, "Falta a biblioteca Hunspell (no Linux Mint ela já vem com o sistema; em outros, "
                                     "instale o pacote “hunspell”).")
    if not found:
        return Status(eng, "", False, "Falta o dicionário de português: um clique baixa (cerca de 5 MB).")
    return Status(eng, str(found[1].parent), _checker is not None, "Pronto." if _checker else "Carregando…")


def download_dictionary(progress: Callable[[int, int, str], None] | None = None,
                        cancel: Callable[[], bool] | None = None) -> Path:
    """Baixa o pt_BR do repositório oficial do LibreOffice (versão fixa) e confere o SHA-256 de cada arquivo."""
    from .local_ai import download
    folder = dict_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for name, (size, sha) in DIC_FILES.items():
        dest = folder / name
        if dest.exists() and dest.stat().st_size == size and _sha256(dest) == sha:
            continue
        tmp = folder / (name + ".baixando")
        download(DIC_BASE + name, tmp, size, progress, cancel or (lambda: False), f"Dicionário: {name}")
        if _sha256(tmp) != sha:
            tmp.unlink(missing_ok=True)
            raise OSError(f"o arquivo {name} não confere (download incompleto ou alterado)")
        tmp.replace(dest)
    return folder


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
