"""Peças visuais da comunidade: autores, cartões de publicação, comentários, criações e rótulos honestos."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ...community import culture, population as popm
from .. import icons
from ..kit import Avatar, Card, action, chip, label, seed_of

ENV = "comunidade"

INTERESTS = {"teorico": "Teorias", "critico": "Crítica", "emocional": "Emoção", "casual": "Leitura leve",
             "resenhista": "Resenhas", "power_scaler": "Power scaling", "historiador": "Cronologia",
             "arquivista": "Citações", "humorista": "Humor", "cetico": "Ceticismo", "fa_entusiasmado": "Entusiasmo",
             "veterano": "Veterano", "leitor_romance": "Romance", "worldbuilder": "Worldbuilding",
             "leitor_acao": "Ação", "leitor_misterio": "Mistério", "leitor_prosa": "Prosa",
             "finais_ambiguos": "Finais em aberto"}
# Como o autor aparece: opinião, declaração autoral, revelação oficial e cânone publicado são coisas diferentes
VOICE = {"opiniao": ("Opinião do autor", "neutral", "É a sua opinião como membro: não vira fato da história."),
         "declaracao": ("Declaração autoral", "accent", "Uma declaração sua sobre a obra (fora do texto publicado)."),
         "revelado": ("Revelado oficialmente", "success", "Esclarecido pelo autor apontando a publicação."),
         "canone": ("Publicado · canônico", "info", "Faz parte de uma edição publicada e congelada.")}


def ic(name: str, color_key: str | None = None):
    return icons.icon(name, color_key, env=ENV)


def when(t: float | None) -> str:
    if not t:
        return ""
    return datetime.fromtimestamp(float(t)).strftime("%d/%m/%Y %H:%M")


def ago(t: float | None, now: float | None) -> str:
    """Tempo relativo ao relógio da comunidade (“há 3 h”, “ontem”, data)."""
    if not t:
        return ""
    if not now:
        return when(t)
    d = float(now) - float(t)
    if d < 90:
        return "agora"
    if d < 3600:
        return f"há {int(d // 60)} min"
    if d < 86400:
        return f"há {int(d // 3600)} h"
    if d < 2 * 86400:
        return "ontem"
    if d < 8 * 86400:
        return f"há {int(d // 86400)} dias"
    return datetime.fromtimestamp(float(t)).strftime("%d/%m/%Y")


def author_profile(store) -> dict[str, Any]:
    return {"kind": "autor", "uid": "autor", "name": store.meta("autor_nome", "") or "Você",
            "handle": store.meta("autor_handle", "") or "autor", "bio": store.meta("autor_bio", ""),
            "image": store.meta("autor_avatar", ""), "seed": seed_of("autor", store.meta("autor_nome", ""))}


def person(store, kind: str, reader_uid: str | None, handle: str | None = None, name: str | None = None,
           seed: Any = None) -> dict[str, Any]:
    if kind == "autor" or not reader_uid:
        return author_profile(store)
    if handle is None or name is None:
        r = store.one("SELECT handle, name, avatar FROM readers WHERE uid = ?", (reader_uid,))
        handle, name, seed = (r["handle"], r["name"], r["avatar"]) if r else ("?", "?", 0)
    return {"kind": "leitor", "uid": reader_uid, "handle": handle, "name": name,
            "seed": int(seed or 0) * 7919 + seed_of(handle) % 997}


def avatar_for(p: dict, size: int, on_click: Callable | None = None) -> Avatar:
    a = Avatar(p["name"] if p["kind"] == "leitor" else (p["name"] if p["name"] != "Você" else ""), p["seed"], size,
               author=p["kind"] == "autor", image=p.get("image", ""),
               tooltip=("Você (autor)" if p["kind"] == "autor" else f"@{p['handle']}"))
    if on_click:
        a.setCursor(Qt.CursorShape.PointingHandCursor)
        a.clicked.connect(on_click)
    return a


class NameLine(QWidget):
    """Nome, @usuário, tempo e selos (autor, IA local)."""

    def __init__(self, p: dict, time_text: str = "", generated: bool = False, on_click: Callable | None = None,
                 extra: list[QWidget] | None = None) -> None:
        super().__init__()
        from ..kit import FlowLayout
        lay = FlowLayout(self, spacing=6)  # quebra a linha em colunas estreitas (gaveta, celular de tela pequena)
        name = QLabel(f"<b>{_esc(p['name'])}</b>")
        name.setProperty("role", "body")
        if on_click:
            name.setCursor(Qt.CursorShape.PointingHandCursor)
            name.mousePressEvent = lambda _e: on_click()  # type: ignore[method-assign]
        lay.addWidget(name)
        if p["kind"] == "autor":
            lay.addWidget(chip("Autor", "accent", "Você, o autor da obra, participando como membro"))
        else:
            lay.addWidget(label(f"@{p['handle']}", "small"))
        if time_text:
            lay.addWidget(label("· " + time_text, "small"))
        if generated:
            lay.addWidget(chip("IA local", "neutral", "Texto escrito pela IA local deste computador para um leitor "
                                                      "fictício. Conferido antes de aparecer."))
        for w in extra or []:
            lay.addWidget(w)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)


def _esc(s) -> str:
    import html
    return html.escape(str(s or ""))


def body_label(text: str, role: str = "body", limit: int = 0) -> QLabel:
    t = text or ""
    if limit and len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    lab = label(t, role, wrap=True, selectable=True)
    lab.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    return lab


def quote_label(text: str, limit: int = 220) -> QLabel:
    t = (text or "").strip()
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    q = label(f"“{t}”", "quote", wrap=True)
    return q


class PostCard(Card):
    """Cartão social: avatar, nome, tempo, categoria, título, texto, citação e ações (curtir, responder…)."""

    def __init__(self, view, p: dict, *, when_text: str = "", title: str = "", body: str = "", category: str = "",
                 tone: str = "neutral", quote: str = "", generated: bool = False, target_uid: str | None = None,
                 replies: int | None = None, on_open: Callable | None = None, on_reply: Callable | None = None,
                 on_quote: Callable | None = None, limit: int = 0, voice: str = "", compact: bool = False,
                 extra_actions: list[QWidget] | None = None, kicker: str = "", body_role: str = "body") -> None:
        super().__init__("social", clickable=on_open is not None, margins=(14, 12, 14, 10) if compact else
                         (16, 14, 16, 12), spacing=6)
        if on_open:
            self.clicked.connect(on_open)
        open_profile = (lambda: view.go("leitor", p["uid"])) if p["kind"] == "leitor" else \
            (lambda: view.go("autor"))
        if kicker:
            self.lay.addWidget(label(kicker, "small"))
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(avatar_for(p, 30 if compact else 38, open_profile), 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        extras = []
        if voice and p["kind"] == "autor" and voice in VOICE:
            text, vtone, tip = VOICE[voice]
            extras.append(chip(text, vtone, tip))
        col.addWidget(NameLine(p, when_text, generated, open_profile, extras))
        if category:
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(chip(category, tone))
            row.addStretch(1)
            col.addLayout(row)
        head.addLayout(col, 1)
        self.lay.addLayout(head)
        if title:
            t = label(title, "title", wrap=True)
            self.lay.addWidget(t)
        if quote:
            self.lay.addWidget(quote_label(quote))
        if body:
            self.lay.addWidget(body_label(body, body_role, limit=limit))
        acts: list[QWidget] = []
        if target_uid:
            n, mine = culture.likes(view.store, target_uid)
            b = action(f"{n}" if n else "Curtir", "heart", None, "Curtir (como autor)", ENV, checked=mine)
            b.clicked.connect(lambda _=False, u=target_uid, btn=b: view.like(u, btn))
            acts.append(b)
        if replies is not None:
            acts.append(action(f"{replies}", "message-circle", on_open, "Respostas", ENV))
        if on_reply:
            acts.append(action("Responder", "reply", on_reply, "Responder como autor", ENV))
        if on_quote:
            acts.append(action("Citar", "quote", on_quote, "Citar na resposta", ENV))
        acts += extra_actions or []
        if acts:
            row = QHBoxLayout()
            row.setSpacing(2)
            for a in acts:
                row.addWidget(a)
            row.addStretch(1)
            self.lay.addLayout(row)


def stance_meter_text(stances: dict[str, int]) -> tuple[float, str]:
    yes, no = stances.get("apoia", 0), stances.get("contesta", 0)
    tot = sum(stances.values())
    return (yes / max(1, yes + no)), f"{yes} apoiam · {no} contestam · {tot} posições"


def interests_of(r: dict) -> list[str]:
    return [INTERESTS[a] for a in r.get("archetypes", []) if a in INTERESTS]


def creation_tag(kind: str) -> tuple[str, str]:
    t = culture.CREATION_TYPES.get(kind, {})
    tone = {"alternativo": "warning", "fanfic": "warning", "meme": "info", "resenha": "neutral", "dossie": "success",
            "misterio": "accent"}.get(kind, "neutral")
    return t.get("tag", ""), tone


def evidence_of(row: dict, key: str = "evidence") -> list[dict]:
    try:
        return json.loads(row.get(key) or "[]")
    except (ValueError, TypeError):
        return []


def tier_label(t: str) -> str:
    return popm.TIER_LABELS.get(t, "")


def icon_pix(name: str, size: int = 16, color_key: str = "muted") -> QLabel:
    lab = QLabel()
    lab.setPixmap(ic(name, color_key).pixmap(QSize(size, size)))
    return lab
