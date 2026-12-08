"""IA local com um clique: baixa o llama.cpp e um modelo, liga o servidor só quando precisa e desliga quando para.

- Downloads opcionais, com origem, licença e tamanho mostrados antes; dá para cancelar e retomar (arquivo ``.part``).
- O modelo é conferido pelo tamanho e pelo SHA-256 publicado pela origem.
- O servidor escuta só em 127.0.0.1, roda com prioridade baixa (``nice``) e deixa núcleos livres para a escrita.
- Nada aqui envia texto para fora: a internet só é usada para baixar os arquivos, quando o autor clica.
Sem Qt: pode rodar em threads de trabalho.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..core import paths

RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=20"
FALLBACK_TAG = "b11785"  # versão conferida em 07/12/2026; usada se a consulta à lista de versões falhar
IDLE_MINUTES = 10


@dataclass(frozen=True)
class ModelInfo:
    key: str
    name: str
    file: str
    url: str
    size: int
    sha256: str
    license: str
    origin: str
    ram_gb: float
    note: str


MODELS = {
    "qwen3-8b": ModelInfo(
        "qwen3-8b", "Qwen3 8B (Q4_K_M)", "Qwen3-8B-Q4_K_M.gguf",
        "https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q4_K_M.gguf",
        5_027_783_488, "d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785",
        "Apache 2.0", "huggingface.co/Qwen/Qwen3-8B-GGUF", 7.0,
        "Bom em português e em textos longos. Recomendado para 16 GB de RAM ou mais."),
}
DEFAULT_MODEL = "qwen3-8b"

ProgressCb = Callable[[int, int, str], None]


class AIError(Exception):
    pass


def base_dir() -> Path:
    d = paths.data_dir() / "ia"
    d.mkdir(parents=True, exist_ok=True)
    return d


def models_dir() -> Path:
    d = base_dir() / "modelos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def state_file() -> Path:
    return base_dir() / "estado.json"


def load_state() -> dict:
    try:
        return json.loads(state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(st: dict) -> None:
    tmp = state_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, state_file())


def server_binary() -> Path | None:
    p = load_state().get("server")
    return Path(p) if p and Path(p).is_file() else None


def model_path() -> Path | None:
    p = load_state().get("model")
    return Path(p) if p and Path(p).is_file() else None


def ready() -> bool:
    return server_binary() is not None and model_path() is not None


# ---- downloads --------------------------------------------------------------------------------
def _opener():
    return urllib.request.build_opener()


def download(url: str, dest: Path, size: int | None, progress: ProgressCb | None = None,
             cancel: Callable[[], bool] = lambda: False, label: str = "") -> Path:
    """Baixa com retomada (``.part``). Só renomeia para o nome final quando terminou inteiro."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(url, headers={"User-Agent": "NORIA-local-ai"})
    if have:
        req.add_header("Range", f"bytes={have}-")
    try:
        resp = _opener().open(req, timeout=60)
    except OSError as exc:
        raise AIError(f"não foi possível baixar {label or url}: {exc}") from exc
    with resp:
        if have and resp.status != 206:  # servidor não aceitou retomar: começa de novo
            have = 0
        total = size or (int(resp.headers.get("Content-Length") or 0) + have)
        mode = "ab" if have else "wb"
        last = 0.0
        with open(part, mode) as fh:
            done = have
            while True:
                if cancel():
                    raise AIError("download cancelado (dá para continuar depois de onde parou)")
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if progress and time.monotonic() - last > 0.25:
                    last = time.monotonic()
                    # tamanho informado pelo servidor nem sempre é o real: nunca mostrar "1,6 GB de 0,7 GB"
                    progress(done, total if total >= done else 0, label)
            fh.flush()
            os.fsync(fh.fileno())
    if size and part.stat().st_size != size:
        raise AIError(f"o arquivo veio incompleto ({part.stat().st_size} de {size} bytes); tente de novo para continuar")
    os.replace(part, dest)
    if progress:
        progress(dest.stat().st_size, dest.stat().st_size, label)
    return dest


def sha256_of(path: Path, progress: ProgressCb | None = None, cancel: Callable[[], bool] = lambda: False) -> str:
    h = hashlib.sha256()
    total = path.stat().st_size
    done = 0
    with open(path, "rb") as fh:
        while True:
            if cancel():
                raise AIError("conferência cancelada")
            b = fh.read(1 << 22)
            if not b:
                break
            h.update(b)
            done += len(b)
            if progress:
                progress(done, total, "conferindo o arquivo")
    return h.hexdigest()


def _release_asset(vulkan: bool) -> tuple[str, str]:
    """(tag, url) do pacote para Linux x64 (CPU ou Vulkan) ou Windows x64 (CPU)."""
    if sys.platform.startswith("win"):
        pat = re.compile(r"^llama-(b\d+)-bin-win-cpu-x64\.zip$")
    else:
        pat = re.compile(r"^llama-(b\d+)-bin-ubuntu-%sx64\.(tar\.gz|zip)$" % ("vulkan-" if vulkan else ""))
    try:
        with _opener().open(urllib.request.Request(RELEASES_API, headers={"User-Agent": "NORIA-local-ai"}),
                            timeout=30) as resp:
            releases = json.loads(resp.read().decode("utf-8"))
        for rel in releases:
            for a in rel.get("assets", []):
                m = pat.match(a.get("name", ""))
                if m:
                    return m.group(1), a["browser_download_url"]
    except (OSError, ValueError):
        pass
    tag = FALLBACK_TAG
    if sys.platform.startswith("win"):
        name = f"llama-{tag}-bin-win-cpu-x64.zip"
    else:
        name = f"llama-{tag}-bin-ubuntu-{'vulkan-' if vulkan else ''}x64.tar.gz"
    return tag, f"https://github.com/ggml-org/llama.cpp/releases/download/{tag}/{name}"


def _safe_extract(archive: Path, dest: Path) -> None:
    """Extrai sem deixar nada escapar da pasta (caminhos absolutos, '..', links para fora)."""
    dest = dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)

    def inside(p: Path) -> bool:
        try:
            p.resolve().relative_to(dest)
            return True
        except ValueError:
            return False

    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            for n in zf.namelist():
                if not inside(dest / n):
                    raise AIError(f"arquivo suspeito no pacote: {n}")
            zf.extractall(dest)
        return
    with tarfile.open(archive, "r:*") as tf:
        members = []
        for m in tf.getmembers():
            target = dest / m.name
            if not inside(target) or m.isdev():
                raise AIError(f"arquivo suspeito no pacote: {m.name}")
            if m.issym() or m.islnk():
                link = (target.parent / m.linkname) if m.issym() else (dest / m.linkname)
                if os.path.isabs(m.linkname) or not inside(link):
                    raise AIError(f"link suspeito no pacote: {m.name}")
            members.append(m)
        kw = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
        tf.extractall(dest, members=members, **kw)


def install_server(vulkan: bool = False, progress: ProgressCb | None = None,
                   cancel: Callable[[], bool] = lambda: False, archive: Path | None = None) -> Path:
    """Baixa (ou usa ``archive``) e instala o llama-server. Devolve o caminho do executável."""
    tag, url = _release_asset(vulkan)
    kind = "vulkan" if vulkan else "cpu"
    target = base_dir() / f"llama-{tag}-{kind}"
    if archive is None:
        archive = base_dir() / url.rsplit("/", 1)[-1]
        if not archive.exists():
            download(url, archive, None, progress, cancel, "llama.cpp")
    tmp = target.with_name(target.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    _safe_extract(archive, tmp)
    exe_name = "llama-server.exe" if sys.platform.startswith("win") else "llama-server"
    found = next((Path(r) / exe_name for r, _d, fs in os.walk(tmp) if exe_name in fs), None)
    if found is None:
        raise AIError("o pacote do llama.cpp não trouxe o llama-server")
    found.chmod(found.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    shutil.rmtree(target, ignore_errors=True)
    os.replace(tmp, target)
    exe = target / found.relative_to(tmp)
    st = load_state()
    st.update(server=str(exe), server_tag=tag, server_kind=kind)
    save_state(st)
    try:
        archive.unlink()
    except OSError:
        pass
    return exe


def install_model(key: str = DEFAULT_MODEL, progress: ProgressCb | None = None,
                  cancel: Callable[[], bool] = lambda: False) -> Path:
    info = MODELS[key]
    dest = models_dir() / info.file
    if not (dest.exists() and dest.stat().st_size == info.size):
        download(info.url, dest, info.size, progress, cancel, info.name)
    digest = sha256_of(dest, progress, cancel)
    if digest != info.sha256:
        bad = dest.with_name(dest.name + ".invalido")
        os.replace(dest, bad)
        raise AIError("o arquivo baixado não confere com o publicado pela origem (SHA-256 diferente); ele foi "
                      "separado e não será usado")
    st = load_state()
    st.update(model=str(dest), model_key=key)
    save_state(st)
    return dest


def use_existing_model(path: Path) -> None:
    if not path.is_file() or path.suffix.lower() != ".gguf":
        raise AIError("escolha um arquivo .gguf")
    st = load_state()
    st.update(model=str(path), model_key="proprio")
    save_state(st)


def remove_all() -> None:
    stop()
    shutil.rmtree(base_dir(), ignore_errors=True)


# ---- servidor ------------------------------------------------------------------------------------
_lock = threading.RLock()
_proc: subprocess.Popen | None = None
_url: str | None = None
_last_use = 0.0


def _free_port(preferred: int = 8080) -> int:
    for port in [preferred] + list(range(8081, 8099)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def threads_to_use() -> int:
    n = os.cpu_count() or 4
    return max(1, min(8, n // 2 if n >= 8 else n - 1))  # metade dos núcleos lógicos: o editor fica livre


def running() -> bool:
    return _proc is not None and _proc.poll() is None


def url() -> str | None:
    return _url if running() else None


def _health(u: str) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(u + "/health", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def start(context: int = 8192, timeout_s: float = 240, log: Path | None = None) -> str:
    """Liga o servidor (se ainda não estiver ligado) e espera o modelo carregar. Devolve a URL local."""
    global _proc, _url, _last_use
    with _lock:
        if running() and _url and _health(_url):
            _last_use = time.monotonic()
            return _url
        exe, model = server_binary(), model_path()
        if exe is None or model is None:
            raise AIError("a IA local ainda não foi baixada")
        port = _free_port()
        st = load_state()
        cmd = [str(exe), "-m", str(model), "--host", "127.0.0.1", "--port", str(port), "-c", str(context),
               "-t", str(threads_to_use()), "--jinja"]
        if st.get("server_kind") == "vulkan":
            cmd += ["-ngl", "99"]
        if not sys.platform.startswith("win") and shutil.which("nice"):
            cmd = ["nice", "-n", "10"] + cmd
        env = dict(os.environ)
        env["LD_LIBRARY_PATH"] = str(exe.parent) + (os.pathsep + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH")
                                                   else "")
        logf = open(log or (base_dir() / "servidor.log"), "ab")
        kw = {}
        if sys.platform.startswith("win"):
            kw["creationflags"] = 0x08000000  # sem janela de console
        _proc = subprocess.Popen(cmd, cwd=str(exe.parent), env=env, stdout=logf, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, **kw)
        _url = f"http://127.0.0.1:{port}"
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s:
            if _proc.poll() is not None:
                raise AIError("o servidor da IA fechou ao carregar o modelo (veja servidor.log na pasta da IA)")
            if _health(_url):
                _last_use = time.monotonic()
                return _url
            time.sleep(0.5)
        stop()
        raise AIError("o modelo demorou demais para carregar")


def touch() -> None:
    global _last_use
    _last_use = time.monotonic()


def idle_minutes() -> float:
    return (time.monotonic() - _last_use) / 60 if running() else 0.0


def stop() -> None:
    global _proc, _url
    with _lock:
        if _proc is not None and _proc.poll() is None:
            _proc.terminate()
            try:
                _proc.wait(10)
            except subprocess.TimeoutExpired:
                _proc.kill()
        _proc, _url = None, None


def stop_if_idle(minutes: float = IDLE_MINUTES) -> bool:
    if running() and idle_minutes() >= minutes:
        stop()
        return True
    return False


def managed_url_or_none() -> str | None:
    """Se a IA gerenciada está instalada, liga (se preciso) e devolve a URL; senão None."""
    if not ready():
        return None
    u = start()
    touch()
    return u
