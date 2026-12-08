"""IA local com um clique: instalação segura, download com retomada e conferência, ciclo de vida do servidor.

Nada aqui baixa da internet nem executa binários de terceiros: o “llama-server” dos testes é um script Python
falso escrito pelo próprio teste, e os downloads vêm de um servidor HTTP local."""
import hashlib
import http.server
import io
import os
import sys
import tarfile
import threading
from pathlib import Path

import pytest

from noria.services import local_ai as ai

FAKE_SERVER = '''#!{py}
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
port = int(sys.argv[sys.argv.index("--port") + 1])
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def _send(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        self._send({{"status": "ok"}} if self.path == "/health" else {{"data": [{{"id": "fake-8b"}}]}})
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n))
        assert body["chat_template_kwargs"] == {{"enable_thinking": False}}
        self._send({{"choices": [{{"message": {{"content": "<think>hmm</think>{{\\"ok\\": true}}"}}}}]}})
HTTPServer(("127.0.0.1", port), H).serve_forever()
'''


@pytest.fixture
def aihome(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    yield tmp_path
    ai.stop()


def _tar(path: Path, files: dict[str, bytes], links: dict[str, str] | None = None) -> Path:
    with tarfile.open(path, "w:gz") as tf:
        for name, data in files.items():
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(data))
        for name, target in (links or {}).items():
            ti = tarfile.TarInfo(name)
            ti.type = tarfile.SYMTYPE
            ti.linkname = target
            tf.addfile(ti)
    return path


def test_install_server_is_safe(aihome, monkeypatch):
    good = _tar(aihome / "llama-b1-bin-ubuntu-x64.tar.gz",
                {"llama-b1/llama-server": b"#!/bin/sh\n", "llama-b1/libllama.so.0": b"x"},
                {"llama-b1/libllama.so": "libllama.so.0"})
    monkeypatch.setattr(ai, "_release_asset", lambda vulkan: ("b1", "http://127.0.0.1:9/nada"))  # sem rede
    exe = ai.install_server(False, archive=good)
    assert exe.name == "llama-server" and os.access(exe, os.X_OK)
    assert ai.server_binary() == exe
    bad = _tar(aihome / "mau.tar.gz", {"../../fora.txt": b"x"})
    with pytest.raises(ai.AIError):
        ai.install_server(False, archive=bad)
    bad2 = _tar(aihome / "mau2.tar.gz", {"a/llama-server": b"x"}, {"a/link": "/etc/passwd"})
    with pytest.raises(ai.AIError):
        ai.install_server(False, archive=bad2)


class _RangeHandler(http.server.SimpleHTTPRequestHandler):
    data = b""
    calls = 0

    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        type(self).calls += 1
        rng = self.headers.get("Range")
        start = int(rng.split("=")[1].split("-")[0]) if rng else 0
        body = self.data[start:]
        self.send_response(206 if rng else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def http_file():
    data = os.urandom(3_000_000)
    _RangeHandler.data = data
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RangeHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/modelo.gguf", data
    srv.shutdown()


def test_download_resume_and_checksum(aihome, http_file, monkeypatch):
    monkeypatch.setattr(ai, "MODELS", dict(ai.MODELS))
    url, data = http_file
    dest = aihome / "m" / "modelo.gguf"
    seen = []
    with pytest.raises(ai.AIError):
        ai.download(url, dest, len(data), lambda d, t, _l: seen.append(d), cancel=lambda: len(seen) > 0 or
                    (dest.with_name("modelo.gguf.part").exists() and
                     dest.with_name("modelo.gguf.part").stat().st_size > 1_000_000))
    part = dest.with_name("modelo.gguf.part")
    assert part.exists() and not dest.exists()  # cancelado: nada pela metade com o nome final
    ai.download(url, dest, len(data))
    assert dest.read_bytes() == data and not part.exists()
    good = ai.ModelInfo("t", "Teste", "t.gguf", url, len(data), hashlib.sha256(data).hexdigest(), "MIT", "local",
                        1, "")
    ai.MODELS["t"] = good
    assert ai.install_model("t") == ai.models_dir() / "t.gguf"
    ai.MODELS["t2"] = ai.ModelInfo("t2", "Teste 2", "t2.gguf", url, len(data), "0" * 64, "MIT", "local", 1, "")
    with pytest.raises(ai.AIError):
        ai.install_model("t2")  # hash diferente: separado e não usado
    assert (ai.models_dir() / "t2.gguf.invalido").exists()


def test_server_lifecycle_on_demand(aihome):
    script = aihome / "llama-server"
    script.write_text(FAKE_SERVER.format(py=sys.executable), encoding="utf-8")
    script.chmod(0o755)
    model = aihome / "m.gguf"
    model.write_bytes(b"gguf")
    st = ai.load_state()
    st.update(server=str(script), server_kind="cpu")
    ai.save_state(st)
    ai.use_existing_model(model)
    assert ai.ready()
    u = ai.managed_url_or_none()
    assert u.startswith("http://127.0.0.1:") and ai.running()
    assert ai.start() == u  # já ligado: reaproveita
    from noria.community.provider import LocalProvider, ProviderConfig
    out = LocalProvider(ProviderConfig(url=u)).chat([{"role": "user", "content": "oi"}])
    assert out == '{"ok": true}'  # pensamento oculto removido
    assert not ai.stop_if_idle(10)
    ai._last_use -= 11 * 60
    assert ai.stop_if_idle(10) and not ai.running()
