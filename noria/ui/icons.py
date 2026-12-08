"""Ícones vetoriais (Lucide) coloridos de acordo com o tema, renderizados sob demanda."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QIconEngine, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..core.paths import resource
from .theme import theme


@lru_cache(maxsize=512)
def _svg_source(name: str) -> str:
    path = resource("icons", f"{name}.svg")
    if not path.exists():
        path = resource("icons", "circle-help.svg")
    return path.read_text(encoding="utf-8")


_pix_cache: dict[tuple, QPixmap] = {}


def render(name: str, size: int, color: str | QColor, stroke: float | None = None, dpr: float = 1.0) -> QPixmap:
    col = color.name(QColor.NameFormat.HexArgb) if isinstance(color, QColor) else color
    key = (name, size, col, stroke, round(dpr, 2))
    pm = _pix_cache.get(key)
    if pm is not None:
        return pm
    svg = _svg_source(name).replace("currentColor", col if not col.startswith("#ff") or len(col) != 9 else "#" + col[3:])
    if isinstance(color, QColor) and color.alpha() < 255:
        svg = svg.replace('stroke="#', f'stroke-opacity="{color.alphaF():.2f}" stroke="#', 1)
    if stroke:
        svg = svg.replace('stroke-width="2"', f'stroke-width="{stroke}"')
    px = max(1, int(round(size * dpr)))
    img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(svg.encode("utf-8")).render(p, QRectF(0, 0, px, px))
    p.end()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(dpr)
    if len(_pix_cache) > 3000:
        _pix_cache.clear()
    _pix_cache[key] = pm
    return pm


class _ThemedEngine(QIconEngine):
    """Desenha o ícone com as cores do tema atual (troca de tema sem recriar widgets)."""

    def __init__(self, name: str, color_key: str | None = None, fixed: str | None = None,
                 stroke: float | None = None, env: str = "escrita") -> None:
        super().__init__()
        self.name = name
        self.color_key = color_key
        self.fixed = fixed
        self.stroke = stroke
        self.env = env

    def _color(self, mode: QIcon.Mode, state: QIcon.State) -> str:
        pal = theme.env(self.env)
        if mode == QIcon.Mode.Disabled:
            return pal["faint"]
        if self.fixed:
            return self.fixed
        if state == QIcon.State.On:
            return pal["accent"]
        if self.color_key:
            return pal[self.color_key]
        if mode in (QIcon.Mode.Active, QIcon.Mode.Selected):
            return pal["text"]
        return pal["text2"]

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State) -> None:
        dpr = painter.device().devicePixelRatioF() if painter.device() else 1.0
        size = min(rect.width(), rect.height())
        pm = render(self.name, size, self._color(mode, state), self.stroke, dpr)
        x = rect.x() + (rect.width() - size) // 2
        y = rect.y() + (rect.height() - size) // 2
        painter.drawPixmap(QPoint(x, y), pm)

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        s = min(size.width(), size.height())
        return render(self.name, s, self._color(mode, state), self.stroke, 1.0)

    def scaledPixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State, scale: float) -> QPixmap:
        s = min(size.width(), size.height())
        pm = render(self.name, max(1, int(s / max(scale, 1e-3))) if s > 64 else s, self._color(mode, state),
                    self.stroke, 1.0)
        return render(self.name, s, self._color(mode, state), self.stroke, 1.0) if pm.isNull() else pm

    def clone(self) -> "QIconEngine":
        return _ThemedEngine(self.name, self.color_key, self.fixed, self.stroke, self.env)

    def key(self) -> str:
        return "noria-themed"


def icon(name: str, color_key: str | None = None, fixed: str | None = None, stroke: float | None = None,
         env: str = "escrita") -> QIcon:
    return QIcon(_ThemedEngine(name, color_key, fixed, stroke, env))


def pixmap(name: str, size: int, color: str | None = None, dpr: float = 1.0) -> QPixmap:
    return render(name, size, color or theme["text2"], None, dpr)


def app_icon() -> QIcon:
    ic = QIcon()
    path = resource("logo", "noria.svg")
    renderer = QSvgRenderer(str(path))
    for s in (16, 24, 32, 48, 64, 128, 256):
        img = QImage(s, s, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(p, QRectF(0, 0, s, s))
        p.end()
        ic.addPixmap(QPixmap.fromImage(img))
    return ic


def logo_pixmap(size: int, dpr: float = 1.0) -> QPixmap:
    px = int(size * dpr)
    img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(str(resource("logo", "noria.svg"))).render(p, QRectF(0, 0, px, px))
    p.end()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(dpr)
    return pm
