"""Provedores de teste (somente QA). Nunca são usados pelo aplicativo."""
import json
import re


class FakeProvider:
    """Responde de forma determinística a partir dos trechos recebidos: cita o primeiro trecho de verdade."""

    def __init__(self, bad_quote=False, raw=None):
        self.calls = []
        self.bad_quote = bad_quote
        self.raw = raw

    def model_label(self):
        return "fake-qa"

    def chat(self, messages, seed=None):
        self.calls.append(messages)
        if self.raw is not None:
            return self.raw
        user = messages[1]["content"]
        handle = re.search(r"@([\w.]+)\)", user)
        blocks = re.findall(r"^\[(\d+)\] (.+)$", user, re.M)
        n, text = blocks[-1] if blocks else ("1", "")
        words = text.split()
        quote = " ".join(words[:5]) if len(words) >= 5 else text
        if self.bad_quote:
            quote = "frase que nunca foi escrita no livro"
        resp = "resposta" if "TAREFA: responda" in user else "comentario"
        body = (f"Como @{handle.group(1) if handle else '?'} eu fiquei pensando no trecho {n} ({seed}); "
                f"isso muda o que eu achava, {resp} sincero.")
        return json.dumps({"tipo": "comentario", "trecho": int(n), "citacao": quote, "texto": body,
                           "lembranca": f"Lembro do trecho {n}."}, ensure_ascii=False)


class DownProvider:
    def model_label(self):
        return "fora"

    def chat(self, messages, seed=None):
        raise ConnectionError("servidor local fora do ar")
