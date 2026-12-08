"""Biblioteca de componentes visuais reutilizáveis (cartões sociais, avatares, capas, estados vazios, filtros…).

Todos tiram as cores do tema central (``theme``) e do ambiente em que estão (escrita ou comunidade): nenhuma cor
fixa aqui. Os desenhos procedurais (avatares e capas) usam só dados públicos (nome, título, semente), nunca
imagens privadas.
"""
from __future__ import annotations

import hashlib
import math
import random
from typing import Callable, Iterable

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient)
from PySide6.QtWidgets import (QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLayout, QPushButton,
                               QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget, QWidgetItem)

from . import icons
from .theme import HUES, Theme, env_of, pal_of, theme


def seed_of(*parts) -> int:
    return int(hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:8], 16)


def initials(name: str) -> str:
    words = [w for w in (name or "?").replace("@", "").replace("_", " ").split() if w[:1].isalnum()]
    return ("".join(w[0] for w in words[:2]) or "?").upper()


def polish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


# ---- avatares procedurais ------------------------------------------------------------------------------
_AVATAR_CACHE: dict[tuple, QPixmap] = {}
AVATAR_STYLES = 7


def avatar_pixmap(name: str, seed: int, size: int, *, author: bool = False, image: str = "", dpr: float = 2.0,
                  ring: str = "") -> QPixmap:
    """Avatar redondo e único por semente: gradiente + um de vários padrões + iniciais (ou imagem do autor)."""
    key = (name, seed, size, author, image, dpr, ring)
    if key in _AVATAR_CACHE:
        return _AVATAR_CACHE[key]
    px = int(size * dpr)
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    rng = random.Random(seed)
    path = QPainterPath()
    path.addEllipse(QRectF(0, 0, px, px))
    p.setClipPath(path)
    c1 = QColor(HUES[seed % len(HUES)])
    c2 = QColor(HUES[(seed // 7 + 3) % len(HUES)])
    drew_image = False
    if image:
        img = QPixmap(image)
        if not img.isNull():
            p.drawPixmap(QRect(0, 0, px, px), img.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                         Qt.TransformationMode.SmoothTransformation))
            drew_image = True
    if not drew_image:
        g = QLinearGradient(0, 0, px, px)
        g.setColorAt(0, c1.darker(105))
        g.setColorAt(1, c2.darker(150))
        p.fillRect(QRect(0, 0, px, px), g)
        style = (seed // 3) % AVATAR_STYLES
        light = QColor(255, 255, 255, 46)
        dark = QColor(0, 0, 0, 52)
        p.setPen(Qt.PenStyle.NoPen)
        if style == 0:  # anéis
            for i in range(4, 0, -1):
                p.setBrush(light if i % 2 else dark)
                r = px * (0.22 * i)
                cx, cy = px * rng.uniform(0.2, 0.8), px * rng.uniform(0.6, 1.0)
                p.drawEllipse(QPointF(cx, cy), r, r)
        elif style == 1:  # listras diagonais
            p.setPen(QPen(light, px * 0.09))
            off = rng.uniform(0, px * 0.3)
            for i in range(-2, 7):
                x = i * px * 0.24 + off
                p.drawLine(QPointF(x, -2), QPointF(x - px * 0.6, px + 2))
        elif style == 2:  # pontos
            p.setBrush(light)
            step = px / 5
            for i in range(6):
                for j in range(6):
                    if (i + j + seed) % 3:
                        continue
                    p.drawEllipse(QPointF(i * step + step / 2, j * step + step / 2), step * 0.22, step * 0.22)
        elif style == 3:  # lua
            p.setBrush(QColor(255, 255, 255, 60))
            p.drawEllipse(QPointF(px * 0.62, px * 0.38), px * 0.36, px * 0.36)
            p.setBrush(c2.darker(150))
            p.drawEllipse(QPointF(px * 0.78, px * 0.28), px * 0.32, px * 0.32)
        elif style == 4:  # montanhas
            p.setBrush(dark)
            poly = QPolygonF([QPointF(-2, px), QPointF(px * rng.uniform(0.2, 0.45), px * 0.42),
                              QPointF(px * 0.6, px * 0.75), QPointF(px * rng.uniform(0.7, 0.9), px * 0.5),
                              QPointF(px + 2, px)])
            p.drawPolygon(poly)
        elif style == 5:  # brilho radial
            rg = QRadialGradient(QPointF(px * rng.uniform(0.2, 0.8), px * 0.25), px * 0.7)
            rg.setColorAt(0, QColor(255, 255, 255, 90))
            rg.setColorAt(1, QColor(255, 255, 255, 0))
            p.setBrush(rg)
            p.drawRect(QRect(0, 0, px, px))
        else:  # blocos
            for i in range(3):
                p.setBrush(light if i % 2 else dark)
                w = px * rng.uniform(0.3, 0.6)
                p.drawRect(QRectF(rng.uniform(-0.1, 0.7) * px, rng.uniform(-0.1, 0.7) * px, w, w))
        f = QFont("Inter")
        f.setPixelSize(int(px * (0.38 if len(initials(name)) < 2 else 0.34)))
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 235))
        p.drawText(QRect(0, 0, px, px), Qt.AlignmentFlag.AlignCenter, "✒" if author and not name else initials(name))
    p.setClipping(False)
    if ring or author:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(ring or theme.env("comunidade")["accent"]), max(2.0, px * 0.06)))
        p.drawEllipse(QRectF(px * 0.03, px * 0.03, px * 0.94, px * 0.94))
    p.end()
    pm.setDevicePixelRatio(dpr)
    if len(_AVATAR_CACHE) > 2000:
        _AVATAR_CACHE.clear()
    _AVATAR_CACHE[key] = pm
    return pm


class Avatar(QLabel):
    clicked = Signal()

    def __init__(self, name: str, seed: int, size: int = 36, *, author: bool = False, image: str = "",
                 tooltip: str = "") -> None:
        super().__init__()
        self.setFixedSize(size, size)
        dpr = 2.0
        self.setPixmap(avatar_pixmap(name, int(seed or 0), size, author=author, image=image, dpr=dpr))
        if tooltip:
            self.setToolTip(tooltip)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
            e.accept()
            return
        super().mouseReleaseEvent(e)


# ---- capas procedurais ------------------------------------------------------------------------------------
_COVER_CACHE: dict[tuple, QPixmap] = {}


def cover_pixmap(title: str, subtitle: str, seed: int, w: int, h: int, dpr: float = 2.0) -> QPixmap:
    """Capa tipográfica gerada só a partir do título público (nenhuma imagem privada é usada)."""
    key = (title, subtitle, seed, w, h, dpr)
    if key in _COVER_CACHE:
        return _COVER_CACHE[key]
    W, H = int(w * dpr), int(h * dpr)
    pm = QPixmap(W, H)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    rng = random.Random(seed)
    base = QColor(HUES[seed % len(HUES)])
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, W, H), 6 * dpr, 6 * dpr)
    p.setClipPath(path)
    g = QLinearGradient(0, 0, 0, H)
    g.setColorAt(0, base.darker(170))
    g.setColorAt(1, base.darker(310))
    p.fillRect(QRect(0, 0, W, H), g)
    # lombada
    p.fillRect(QRectF(0, 0, W * 0.05, H), QColor(0, 0, 0, 70))
    p.setPen(QPen(QColor(255, 255, 255, 34), dpr))
    p.drawLine(QPointF(W * 0.05, 0), QPointF(W * 0.05, H))
    # ornamento
    gold = QColor(base.lighter(150))
    gold.setAlpha(150)
    p.setPen(QPen(gold, 1.2 * dpr))
    p.setBrush(Qt.BrushStyle.NoBrush)
    m = W * 0.11
    p.drawRect(QRectF(m, m, W - 2 * m + W * 0.02, H - 2 * m))
    style = seed % 4
    cx, cy = W * 0.53, H * 0.34
    if style == 0:
        for r in (0.16, 0.11, 0.06):
            p.drawEllipse(QPointF(cx, cy), W * r, W * r)
    elif style == 1:
        d = W * 0.15
        p.drawPolygon(QPolygonF([QPointF(cx, cy - d), QPointF(cx + d, cy), QPointF(cx, cy + d), QPointF(cx - d, cy)]))
        p.drawLine(QPointF(cx - d * 1.6, cy), QPointF(cx + d * 1.6, cy))
    elif style == 2:
        for i in range(5):
            a = i * math.pi * 2 / 5 - math.pi / 2
            p.drawLine(QPointF(cx, cy), QPointF(cx + math.cos(a) * W * 0.17, cy + math.sin(a) * W * 0.17))
        p.drawEllipse(QPointF(cx, cy), W * 0.05, W * 0.05)
    else:
        for i in range(3):
            y = cy - W * 0.1 + i * W * 0.1
            p.drawLine(QPointF(cx - W * (0.18 - i * 0.04), y), QPointF(cx + W * (0.18 - i * 0.04), y))
    # título
    f = QFont("Literata")
    size = max(9, int(H * (0.085 if len(title) < 22 else 0.068)))
    f.setPixelSize(size)
    p.setFont(f)
    p.setPen(QColor(255, 248, 232, 240))
    p.drawText(QRectF(m + W * 0.04, H * 0.52, W - 2 * m - W * 0.04, H * 0.30),
               int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap), title)
    if subtitle:
        f2 = QFont("Inter")
        f2.setPixelSize(max(7, int(H * 0.04)))
        f2.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 112)
        p.setFont(f2)
        p.setPen(QColor(255, 248, 232, 160))
        p.drawText(QRectF(m, H - m - H * 0.09, W - 2 * m + W * 0.02, H * 0.07), Qt.AlignmentFlag.AlignCenter,
                   subtitle.upper())
    rng.random()
    p.end()
    pm.setDevicePixelRatio(dpr)
    _COVER_CACHE[key] = pm
    return pm


class Cover(QLabel):
    clicked = Signal()

    def __init__(self, title: str, subtitle: str = "", seed: int | None = None, width: int = 120) -> None:
        super().__init__()
        h = int(width * 1.5)
        self.setFixedSize(width, h)
        self.setPixmap(cover_pixmap(title, subtitle, seed if seed is not None else seed_of(title), width, h))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


# ---- blocos básicos -------------------------------------------------------------------------------------
def label(text: str, role: str = "", wrap: bool = False, selectable: bool = False) -> QLabel:
    lab = QLabel(text)
    if role:
        lab.setProperty("role", role)
    if wrap:
        lab.setWordWrap(True)
    if selectable:
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |
                                    Qt.TextInteractionFlag.LinksAccessibleByMouse)
    return lab


def chip(text: str, tone: str = "accent", tooltip: str = "") -> QLabel:
    c = QLabel(text)
    c.setProperty("role", "chip")
    if tone != "accent":
        c.setProperty("tone", tone)
    if tooltip:
        c.setToolTip(tooltip)
    c.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return c


def hline() -> QFrame:
    f = QFrame()
    f.setProperty("line", "h")
    return f


def pbutton(text: str, kind: str | None = None, icon_name: str | None = None, slot: Callable | None = None,
            tooltip: str = "", env: str = "escrita") -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    if icon_name:
        b.setIcon(icons.icon(icon_name, "accent_text" if kind == "primary" else ("accent" if kind == "soft" else None),
                             env=env))
    if slot:
        b.clicked.connect(lambda _=False: slot())
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def action(text: str, icon_name: str, slot: Callable | None = None, tooltip: str = "", env: str = "escrita",
           checked: bool | None = None) -> QToolButton:
    """Botão pequeno de ação em cartões (curtir, responder, citar…)."""
    b = QToolButton()
    b.setProperty("kind", "action")
    b.setText(text)
    b.setIcon(icons.icon(icon_name, env=env))
    b.setIconSize(QSize(14, 14))
    b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if checked is not None:
        b.setCheckable(True)
        b.setChecked(checked)
    if tooltip:
        b.setToolTip(tooltip)
    if slot:
        b.clicked.connect(lambda _=False: slot())
    return b


class Card(QFrame):
    """Cartão com cantos arredondados; ``clickable`` ativa realce e o sinal ``clicked``."""
    clicked = Signal()

    def __init__(self, kind: str = "social", clickable: bool = False, margins: tuple = (16, 14, 16, 14),
                 spacing: int = 8) -> None:
        super().__init__()
        self.setProperty("card", kind)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        if clickable:
            self.setProperty("clickable", "true")
            self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clickable = clickable
        self.lay = QVBoxLayout(self)
        k = theme.density()
        self.lay.setContentsMargins(*(int(m * k) for m in margins))
        self.lay.setSpacing(int(spacing * k))

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._clickable and e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
            e.accept()
            return
        super().mouseReleaseEvent(e)


class ClickRow(Card):
    """Linha de lista clicável: ícone, título e detalhe."""

    def __init__(self, icon_name: str, title: str, sub: str = "", slot: Callable | None = None,
                 env: str = "escrita", trailing: QWidget | None = None) -> None:
        super().__init__("row", clickable=True, margins=(8, 6, 8, 6), spacing=0)
        lay = QHBoxLayout()
        lay.setSpacing(10)
        lay.addWidget(icon_label(icon_name, 16, "muted", env), 0, Qt.AlignmentFlag.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(0)
        t = label(title or "Sem título", "body", wrap=True)
        col.addWidget(t)
        if sub:
            col.addWidget(label(sub, "small"))
        lay.addLayout(col, 1)
        if trailing is not None:
            lay.addWidget(trailing)
        self.lay.addLayout(lay)
        if slot:
            self.clicked.connect(slot)


class EmptyState(QWidget):
    """Estado vazio elegante: ícone, título, explicação honesta e, se fizer sentido, uma ação."""

    def __init__(self, icon_name: str, title: str, text: str = "", action_label: str = "",
                 action_slot: Callable | None = None, env: str = "escrita") -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 36, 24, 36)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(icons.icon(icon_name, "faint", env=env).pixmap(QSize(44, 44)))
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ic)
        t = label(title, "h3")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)
        if text:
            d = label(text, "muted", wrap=True)
            d.setAlignment(Qt.AlignmentFlag.AlignCenter)
            d.setMaximumWidth(520)
            d.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            hb = QHBoxLayout()
            hb.addStretch(1)
            hb.addWidget(d, 10)
            hb.addStretch(1)
            lay.addLayout(hb)
        if action_label and action_slot:
            b = pbutton(action_label, "primary", None, action_slot, env=env)
            lay.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", action_label: str = "", action_slot: Callable | None = None,
                 icon_name: str = "", env: str = "escrita", role: str = "h3") -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 2)
        lay.setSpacing(8)
        if icon_name:
            ic = QLabel()
            ic.setPixmap(icons.icon(icon_name, "accent", env=env).pixmap(QSize(18, 18)))
            lay.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(label(title, role))
        if subtitle:
            col.addWidget(label(subtitle, "small", wrap=True))
        lay.addLayout(col, 1)
        if action_label and action_slot:
            b = QPushButton(action_label)
            b.setProperty("kind", "link")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False: action_slot())
            lay.addWidget(b, 0, Qt.AlignmentFlag.AlignBottom)


class Meter(QWidget):
    """Barra de progresso desenhada (com rótulo opcional à direita)."""

    def __init__(self, value: float, text: str = "", tone: str = "accent", height: int = 8) -> None:
        super().__init__()
        self.value = max(0.0, min(1.0, value))
        self.text = text
        self.tone = tone
        self.bar_h = height
        self.setMinimumHeight(max(height, self.fontMetrics().height() + 2 if text else height))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _e) -> None:  # noqa: N802
        pal = pal_of(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tw = 0
        if self.text:
            p.setPen(Theme.to_qcolor(pal["muted"]))
            tw = p.fontMetrics().horizontalAdvance(self.text) + 10
            p.drawText(QRect(self.width() - tw + 10, 0, tw, self.height()), Qt.AlignmentFlag.AlignVCenter,
                       self.text)
        y = (self.height() - self.bar_h) / 2
        w = self.width() - tw
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(Theme.to_qcolor(pal["bg4"]))
        p.drawRoundedRect(QRectF(0, y, w, self.bar_h), self.bar_h / 2, self.bar_h / 2)
        if self.value > 0:
            p.setBrush(Theme.to_qcolor(pal.get(self.tone, pal["accent"])))
            p.drawRoundedRect(QRectF(0, y, max(self.bar_h, w * self.value), self.bar_h), self.bar_h / 2, self.bar_h / 2)
        p.end()


class Bars(QWidget):
    """Resultados de votação: uma barra por opção (rótulo, contagem e porcentagem)."""

    def __init__(self, rows: list[tuple[str, int, float]], highlight: int | None = None) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        for i, (text, n, pct) in enumerate(rows):
            row = QVBoxLayout()
            row.setSpacing(2)
            top = QHBoxLayout()
            top.addWidget(label(text, "body"), 1)
            top.addWidget(label(f"{n} · {pct:.0f}%", "small"))
            row.addLayout(top)
            row.addWidget(Meter(pct / 100, tone="accent" if highlight in (None, i) else "faint", height=7))
            lay.addLayout(row)


class StatTile(Card):
    def __init__(self, value: str, text: str, icon_name: str = "", env: str = "escrita") -> None:
        super().__init__("tile", margins=(14, 10, 14, 10), spacing=2)
        top = QHBoxLayout()
        if icon_name:
            ic = QLabel()
            ic.setPixmap(icons.icon(icon_name, "accent", env=env).pixmap(QSize(16, 16)))
            top.addWidget(ic)
        v = label(value, "stat")
        top.addWidget(v)
        top.addStretch(1)
        self.lay.addLayout(top)
        self.lay.addWidget(label(text, "small", wrap=True))


class Segmented(QWidget):
    """Alternador de opções (ex.: Cartões | Lista, filtros)."""
    changed = Signal(str)

    def __init__(self, options: Iterable[tuple[str, str]], current: str = "") -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.buttons: dict[str, QPushButton] = {}
        for key, text in options:
            b = QPushButton(text)
            b.setProperty("kind", "pill")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setChecked(key == current)
            b.clicked.connect(lambda _=False, k=key: self.set_current(k, emit=True))
            lay.addWidget(b)
            self.buttons[key] = b
        lay.addStretch(1)
        self.current = current

    def set_current(self, key: str, emit: bool = False) -> None:
        self.current = key
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        if emit:
            self.changed.emit(key)


class FlowLayout(QLayout):
    """Distribui itens em linhas que quebram conforme a largura (grade de capas, chips)."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 12) -> None:
        super().__init__(parent)
        self._items: list = []
        self._sp = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def addWidget(self, w: QWidget) -> None:  # noqa: N802
        self.addChildWidget(w)
        self.addItem(QWidgetItem(w))

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, w: int) -> int:  # noqa: N802
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, r: QRect) -> None:  # noqa: N802
        super().setGeometry(r)
        self._do(r, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _do(self, r: QRect, test: bool) -> int:
        x, y, line = r.x(), r.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            nx = x + hint.width() + self._sp
            if nx - self._sp > r.right() and line > 0:
                x, y = r.x(), y + line + self._sp
                nx = x + hint.width() + self._sp
                line = 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x = nx
            line = max(line, hint.height())
        return y + line - r.y()


class Page(QScrollArea):
    """Página rolável com coluna central de largura máxima (leitura confortável em qualquer tela)."""

    def __init__(self, max_width: int = 860, margins: tuple = (28, 20, 28, 28), spacing: int = 12) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        host.setProperty("panel", "transparent")
        self.setWidget(host)
        outer = QHBoxLayout(host)
        k = theme.density()
        outer.setContentsMargins(*(int(m * k) for m in margins))
        outer.addStretch(1)
        self.column = QWidget()
        self.column.setMaximumWidth(max_width)
        self.column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        outer.addWidget(self.column, 100)
        outer.addStretch(1)
        self.col = QVBoxLayout(self.column)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(int(spacing * k))

    def set_max_width(self, w: int) -> None:
        self.column.setMaximumWidth(w)

    def clear(self) -> None:
        clear(self.col)

    def add(self, w: QWidget, stretch: int = 0, align=None) -> QWidget:
        if align is not None:
            self.col.addWidget(w, stretch, align)
        else:
            self.col.addWidget(w, stretch)
        return w

    def add_layout(self, lay: QLayout) -> None:
        self.col.addLayout(lay)

    def finish(self) -> None:
        self.col.addStretch(1)


def clear(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear(item.layout())


class Toast(QLabel):
    """Aviso discreto que aparece sobre a tela e some sozinho (sem pressionar o autor)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWordWrap(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._fade)
        self._eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._eff)

    def show_text(self, text: str, ms: int = 4500) -> None:
        pal = pal_of(self.parentWidget())
        self.setStyleSheet(f"background: {pal['bg3']}; color: {pal['text']}; border: 1px solid {pal['border']}; "
                           f"border-radius: 10px; padding: 10px 14px;")
        self.setText(text)
        par = self.parentWidget()
        w = min(560, max(260, self.fontMetrics().horizontalAdvance(text) + 34), max(260, par.width() - 40))
        self.setFixedWidth(w)
        self.setFixedHeight(self.heightForWidth(w) if self.heightForWidth(w) > 0 else self.sizeHint().height())
        self.move(max(8, (par.width() - self.width()) // 2), par.height() - self.height() - 18)
        self._eff.setOpacity(1.0)
        self.show()
        self.raise_()
        self._timer.start(ms)

    def _fade(self) -> None:
        anim = QPropertyAnimation(self._eff, b"opacity", self)
        anim.setDuration(300)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(self.hide)
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


def row(*widgets, spacing: int = 8, stretch_last: bool = False) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for w in widgets:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, QLayout):
            lay.addLayout(w)
        else:
            lay.addWidget(w)
    if stretch_last:
        lay.addStretch(1)
    return lay


def icon_label(icon_name: str, size: int = 16, color_key: str = "muted", env: str = "escrita") -> QLabel:
    ic = QLabel()
    ic.setPixmap(icons.icon(icon_name, color_key, env=env).pixmap(QSize(size, size)))
    ic.setFixedSize(size, size)
    return ic


__all__ = ["Avatar", "Bars", "Card", "Cover", "EmptyState", "FlowLayout", "Meter", "Page", "SectionHeader",
           "Segmented", "StatTile", "Toast", "action", "avatar_pixmap", "chip", "clear", "cover_pixmap", "env_of",
           "hline", "icon_label", "initials", "label", "pbutton", "polish", "row", "seed_of"]


# ---- fanart procedural ------------------------------------------------------------------------------------
MOODS = {"calmo": ("#9fc0d6", "#f2e4c8", "#ffffff"), "sombrio": ("#151924", "#3b4058", "#d9dce8"),
         "vibrante": ("#ff7b54", "#ffd36e", "#fff6e0"), "melancolico": ("#56657c", "#bba99f", "#eee6dd"),
         "misterioso": ("#24183f", "#6a4c93", "#e6dcff")}
_FANART_CACHE: dict[tuple, QPixmap] = {}


def _has(elems: list[str], *keys: str) -> bool:
    return any(any(k in e for k in keys) for e in elems)


def fanart_pixmap(seed: int, elements: list[str], mood: str, w: int, h: int, dpr: float = 2.0) -> QPixmap:
    """Ilustração desenhada por regras a partir dos elementos que o leitor tirou do trecho (sem imagens de fora)."""
    key = (seed, tuple(elements), mood, w, h, dpr)
    if key in _FANART_CACHE:
        return _FANART_CACHE[key]
    W, H = int(w * dpr), int(h * dpr)
    pm = QPixmap(W, H)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    rng = random.Random(seed)
    top, bottom, light = (QColor(c) for c in MOODS.get(mood, MOODS["calmo"]))
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, W, H), 10 * dpr, 10 * dpr)
    p.setClipPath(clip)
    g = QLinearGradient(0, 0, 0, H)
    g.setColorAt(0, top)
    g.setColorAt(1, bottom)
    p.fillRect(QRect(0, 0, W, H), g)
    horizon = H * rng.uniform(0.62, 0.72)
    p.setPen(Qt.PenStyle.NoPen)
    names = [x for x in elements if x[:1].isupper()]
    e = [x.lower() for x in elements]
    if _has(e, "estrela", "noite", "céu") or mood in ("sombrio", "misterioso"):
        p.setBrush(QColor(255, 255, 255, 170))
        for _ in range(40):
            r = rng.uniform(0.6, 1.8) * dpr
            p.drawEllipse(QPointF(rng.uniform(0, W), rng.uniform(0, horizon * 0.8)), r, r)
    if _has(e, "lua", "luas"):
        n = 3 if _has(e, "três", "tres", "luas") else 1
        for i in range(n):
            r = W * rng.uniform(0.045, 0.075)
            c = QColor(light)
            c.setAlpha(230)
            p.setBrush(c)
            p.drawEllipse(QPointF(W * (0.2 + 0.28 * i + rng.uniform(-0.04, 0.04)), H * rng.uniform(0.14, 0.3)), r, r)
    if _has(e, "sol", "amanhecer", "manhã", "luz"):
        rg = QRadialGradient(QPointF(W * 0.72, horizon * 0.55), W * 0.25)
        rg.setColorAt(0, QColor(255, 240, 200, 230))
        rg.setColorAt(1, QColor(255, 240, 200, 0))
        p.setBrush(rg)
        p.drawRect(QRect(0, 0, W, H))
    far = QColor(bottom).darker(150)
    if _has(e, "montanha", "colina", "serra", "pico"):
        p.setBrush(far)
        pts = [QPointF(-5, horizon)]
        x = 0.0
        while x < W:
            x += W * rng.uniform(0.12, 0.25)
            pts.append(QPointF(x, horizon - H * rng.uniform(0.12, 0.3)))
            x += W * rng.uniform(0.08, 0.15)
            pts.append(QPointF(x, horizon - H * rng.uniform(0.02, 0.08)))
        pts.append(QPointF(W + 5, horizon))
        p.drawPolygon(QPolygonF(pts))
    ground = QColor(bottom).darker(230)
    if _has(e, "torre", "castelo", "cidade", "biblioteca", "casa", "templo", "muralha"):
        p.setBrush(ground.lighter(115))
        x = W * 0.05
        while x < W * 0.95:
            bw, bh = W * rng.uniform(0.05, 0.11), H * rng.uniform(0.08, 0.32)
            p.drawRect(QRectF(x, horizon - bh, bw, bh + 2))
            if rng.random() < 0.3:
                p.drawPolygon(QPolygonF([QPointF(x - bw * 0.1, horizon - bh), QPointF(x + bw / 2, horizon - bh - bw),
                                         QPointF(x + bw * 1.1, horizon - bh)]))
            x += bw + W * rng.uniform(0.0, 0.05)
    p.setBrush(ground)
    p.drawRect(QRectF(0, horizon, W, H - horizon))
    if _has(e, "mar", "rio", "água", "agua", "lago", "onda"):
        p.setBrush(QColor(top).darker(120))
        p.drawRect(QRectF(0, horizon, W, H - horizon))
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.4 * dpr))
        for i in range(8):
            y = horizon + (H - horizon) * (i + 0.5) / 8
            p.drawLine(QPointF(W * rng.uniform(0, 0.4), y), QPointF(W * rng.uniform(0.6, 1), y))
        p.setPen(Qt.PenStyle.NoPen)
    if _has(e, "árvore", "arvore", "floresta", "bosque", "jardim"):
        p.setBrush(ground.lighter(130))
        for _ in range(9):
            x, s = rng.uniform(0, W), H * rng.uniform(0.1, 0.22)
            p.drawPolygon(QPolygonF([QPointF(x, horizon - s), QPointF(x - s * 0.3, horizon + 2),
                                     QPointF(x + s * 0.3, horizon + 2)]))
    if _has(e, "porta", "portão", "portal", "passagem"):
        dw, dh = W * 0.14, H * 0.34
        x0, y0 = W * 0.5 - dw / 2, horizon - dh
        glow = QRadialGradient(QPointF(W * 0.5, horizon - dh * 0.45), dw * 1.6)
        glow.setColorAt(0, QColor(light.red(), light.green(), light.blue(), 150))
        glow.setColorAt(1, QColor(light.red(), light.green(), light.blue(), 0))
        p.setBrush(glow)
        p.drawRect(QRectF(x0 - dw, y0 - dw, dw * 3, dh + dw))
        door = QPainterPath()
        door.moveTo(x0, horizon)
        door.lineTo(x0, y0 + dw / 2)
        door.arcTo(QRectF(x0, y0, dw, dw), 180, -180)
        door.lineTo(x0 + dw, horizon)
        door.closeSubpath()
        p.setBrush(QColor(20, 16, 12, 220))
        p.drawPath(door)
    if _has(e, "fogo", "chama", "vela", "fogueira", "incêndio"):
        for _ in range(3):
            x = W * rng.uniform(0.2, 0.8)
            rg = QRadialGradient(QPointF(x, horizon - H * 0.03), W * 0.08)
            rg.setColorAt(0, QColor(255, 200, 90, 230))
            rg.setColorAt(1, QColor(255, 90, 40, 0))
            p.setBrush(rg)
            p.drawEllipse(QPointF(x, horizon - H * 0.03), W * 0.08, W * 0.08)
    if _has(e, "livro", "página", "pagina", "carta", "letra"):
        cx, by = W * 0.5, H * 0.9
        p.setBrush(QColor(light.red(), light.green(), light.blue(), 220))
        for sgn in (-1, 1):
            p.drawPolygon(QPolygonF([QPointF(cx, by), QPointF(cx + sgn * W * 0.16, by - H * 0.04),
                                     QPointF(cx + sgn * W * 0.16, by - H * 0.14), QPointF(cx, by - H * 0.1)]))
    if _has(e, "caixão", "caixao", "túmulo", "tumulo", "enterro", "cemitério"):
        p.setBrush(QColor(10, 8, 8, 200))
        cx, cy = W * rng.uniform(0.25, 0.75), horizon + (H - horizon) * 0.45
        p.drawPolygon(QPolygonF([QPointF(cx - W * 0.05, cy), QPointF(cx - W * 0.03, cy - H * 0.04),
                                 QPointF(cx + W * 0.07, cy - H * 0.04), QPointF(cx + W * 0.09, cy),
                                 QPointF(cx + W * 0.07, cy + H * 0.03), QPointF(cx - W * 0.03, cy + H * 0.03)]))
    if _has(e, "chuva", "tempestade"):
        p.setPen(QPen(QColor(255, 255, 255, 60), 1.0 * dpr))
        for _ in range(70):
            x, y = rng.uniform(0, W), rng.uniform(0, H)
            p.drawLine(QPointF(x, y), QPointF(x - 4 * dpr, y + 14 * dpr))
        p.setPen(Qt.PenStyle.NoPen)
    known = ("estrela", "noite", "céu", "lua", "sol", "amanhecer", "manhã", "luz", "montanha", "colina", "serra", "pico",
             "torre", "castelo", "cidade", "biblioteca", "casa", "templo", "muralha", "mar", "rio", "água", "agua",
             "lago", "onda", "árvore", "arvore", "floresta", "bosque", "jardim", "porta", "portão", "portal",
             "passagem", "fogo", "chama", "vela", "fogueira", "incêndio", "livro", "página", "pagina", "carta", "letra",
             "caixão", "caixao", "túmulo", "tumulo", "enterro", "cemitério", "chuva", "tempestade", "três", "tres")
    if _has(e, "vento", "ventania", "brisa", "uivava"):
        p.setPen(QPen(QColor(255, 255, 255, 55), 1.6 * dpr))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for _ in range(6):
            y = rng.uniform(H * 0.15, horizon * 0.9)
            x = rng.uniform(-W * 0.1, W * 0.6)
            path = QPainterPath(QPointF(x, y))
            path.cubicTo(QPointF(x + W * 0.15, y - H * 0.05), QPointF(x + W * 0.25, y + H * 0.05),
                         QPointF(x + W * 0.4, y))
            p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
    figures = [x for x in names if not any(k in x.lower() for k in known)][:3]
    for i, _f in enumerate(figures):  # nomes próprios viram silhuetas (ninguém é “retratado” de fato)
        x = W * (0.3 + 0.2 * i + rng.uniform(-0.05, 0.05))
        s = H * rng.uniform(0.12, 0.18)
        p.setBrush(QColor(8, 6, 6, 210))
        p.drawEllipse(QPointF(x, horizon - s * 0.95), s * 0.13, s * 0.13)
        body = QPainterPath()
        body.moveTo(x - s * 0.18, horizon)
        body.quadTo(x - s * 0.16, horizon - s * 0.75, x, horizon - s * 0.82)
        body.quadTo(x + s * 0.16, horizon - s * 0.75, x + s * 0.18, horizon)
        p.drawPath(body)
    vg = QRadialGradient(QPointF(W / 2, H / 2), max(W, H) * 0.75)
    vg.setColorAt(0.6, QColor(0, 0, 0, 0))
    vg.setColorAt(1, QColor(0, 0, 0, 110))
    p.setBrush(vg)
    p.drawRect(QRect(0, 0, W, H))
    p.end()
    pm.setDevicePixelRatio(dpr)
    if len(_FANART_CACHE) > 300:
        _FANART_CACHE.clear()
    _FANART_CACHE[key] = pm
    return pm


class Fanart(QLabel):
    def __init__(self, seed: int, elements: list[str], mood: str, width: int = 360) -> None:
        super().__init__()
        h = int(width * 0.62)
        self.setFixedSize(width, h)
        self.setPixmap(fanart_pixmap(seed, elements, mood, width, h))
        self.setToolTip("Arte gerada por regras a partir dos elementos que o leitor escolheu no trecho: " +
                        ", ".join(elements))
