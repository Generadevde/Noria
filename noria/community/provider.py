"""Provedor de IA local, desacoplado do editor.

Fala o protocolo compatível com OpenAI (``/v1/chat/completions``), que o ``llama-server`` do llama.cpp, o Ollama
e outros servidores locais oferecem. Por segurança só aceita endereços do próprio computador (loopback):
nenhum manuscrito sai da máquina. Sem dependências extras (usa ``urllib`` da biblioteca padrão).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}


class ProviderError(Exception):
    pass


@dataclass
class ProviderConfig:
    url: str = "http://127.0.0.1:8080"
    model: str = ""
    temperature: float = 0.8
    max_tokens: int = 420
    timeout_s: float = 120.0

    @classmethod
    def from_meta(cls, get) -> "ProviderConfig":
        c = cls()
        c.url = get("ia_url", c.url) or c.url
        c.model = get("ia_modelo", "") or ""
        try:
            c.temperature = float(get("ia_temperatura", c.temperature))
            c.max_tokens = int(get("ia_max_tokens", c.max_tokens))
            c.timeout_s = float(get("ia_timeout", c.timeout_s))
        except ValueError:
            pass
        return c


def check_loopback(url: str) -> str:
    u = urlparse(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ProviderError("Endereço inválido. Exemplo: http://127.0.0.1:8080")
    if u.hostname not in LOOPBACK:
        raise ProviderError("Por segurança, só servidores deste computador são aceitos (127.0.0.1 ou localhost). "
                            "Nenhum texto é enviado para fora.")
    return url.strip().rstrip("/")


class LocalProvider:
    """Cliente mínimo para um servidor local compatível com OpenAI."""

    name = "servidor local"

    def __init__(self, cfg: ProviderConfig) -> None:
        self.cfg = cfg
        self.base = check_loopback(cfg.url)
        # nunca usa proxy: o pedido não deve sair da máquina
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _req(self, path: str, body: dict | None, timeout: float) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method="POST" if body is not None else "GET",
                                     headers={"Content-Type": "application/json"})
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ProviderError(f"o servidor respondeu com erro {exc.code}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise ProviderError(f"não foi possível falar com o servidor local ({exc})") from exc
        except ValueError as exc:
            raise ProviderError("resposta inválida do servidor") from exc

    def test(self) -> str:
        t0 = time.perf_counter()
        info = self._req("/v1/models", None, 10)
        models = [m.get("id", "") for m in info.get("data", [])] if isinstance(info, dict) else []
        dt = time.perf_counter() - t0
        return f"Conectado em {dt * 1000:.0f} ms. Modelos: {', '.join(models) or 'nenhum listado'}."

    def model_label(self) -> str:
        return self.cfg.model or "modelo do servidor local"

    def chat(self, messages: list[dict], seed: int | None = None) -> str:
        body = {"messages": messages, "temperature": self.cfg.temperature, "max_tokens": self.cfg.max_tokens,
                "response_format": {"type": "json_object"}, "stream": False,
                # modelos com "modo pensamento" (Qwen3…): resposta direta, sem raciocínio escondido
                "chat_template_kwargs": {"enable_thinking": False}}
        if self.cfg.model:
            body["model"] = self.cfg.model
        if seed is not None:
            body["seed"] = seed
        out = self._req("/v1/chat/completions", body, self.cfg.timeout_s)
        try:
            text = out["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("resposta do servidor sem texto") from exc
        import re
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
