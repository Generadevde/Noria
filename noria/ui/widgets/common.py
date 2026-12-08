"""Componentes visuais reutilizáveis."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetrics, QPainter, QPainterPath, QPixmap, QResizeEvent, QTextOption)
from PySide6.QtWidgets import (QColorDialog, QDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QLayout, QLayoutItem, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from .. import icons
from ..theme import theme

__all__ = [
    "exec_dialog",
    "hline", "vline", "IconButton", "section_label", "Collapsible", "AutoTextEdit", "SearchField", "ColorSwatches",
    "EmptyState", "card", "FlowLayout", "chip", "RoundedImage", "Debouncer", "clear_layout", "confirm", "info",
    "error", "ask_text", "pick_color", "styled", "ElidedLabel", "button", "PanelHeader", "repolish",
]



def exec_dialog(dlg) -> int:
    """Abre um diálogo modal e o descarta depois de fechado (não acumula janelas escondidas na memória).

    O descarte é adiado para o laço de eventos, então os valores do diálogo continuam legíveis logo após."""
    try:
        return dlg.exec()
    finally:
        dlg.deleteLater()

def styled(widget: QWidget, **props) -> QWidget:
    for k, v in props.items():
        widget.setProperty(k, v)
    return widget


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def hline() -> QFrame:
    f = QFrame()
    f.setProperty("line", "h")
    f.setFrameShape(QFrame.Shape.NoFrame)
    return f


def vline() -> QFrame:
    f = QFrame()
    f.setProperty("line", "v")
    f.setFrameShape(QFrame.Shape.NoFrame)
    return f


class IconButton(QToolButton):
    def __init__(self, icon_name: str, tooltip: str = "", parent: QWidget | None = None, checkable: bool = False,
                 size: int = 16, kind: str | None = None, text: str = "") -> None:
        super().__init__(parent)
        self.setIcon(icons.icon(icon_name))
        self.setIconSize(QSize(size, size))
        if tooltip:
            self.setToolTip(tooltip)
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoRaise(True)
        if kind:
            self.setProperty("kind", kind)
        if text:
            self.setText(text)
            self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    def set_icon(self, name: str) -> None:
        self.setIcon(icons.icon(name))


def button(text: str, kind: str | None = None, icon_name: str | None = None,
           slot: Callable | None = None, tooltip: str = "") -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    if icon_name:
        b.setIcon(icons.icon(icon_name, "accent_text" if kind == "primary" else None))
        b.setIconSize(QSize(15, 15))
    if slot:
        b.clicked.connect(slot)
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def section_label(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setProperty("role", "section")
    return lab


class ElidedLabel(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = text
        self.setMinimumWidth(10)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802
        self._full = text or ""
        self._elide()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, e: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._elide()

    def _elide(self) -> None:
        fm = QFontMetrics(self.font())
        super().setText(fm.elidedText(self._full, Qt.TextElideMode.ElideRight, max(10, self.width())))
        self.setToolTip(self._full if fm.horizontalAdvance(self._full) > self.width() else "")


class PanelHeader(QWidget):
    """Cabeçalho dos painéis laterais: título + botões."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PanelHeader")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 8, 6)
        lay.setSpacing(2)
        self.title = QLabel(title)
        self.title.setProperty("role", "panel-title")
        lay.addWidget(self.title)
        lay.addStretch(1)
        self._lay = lay

    def add_button(self, icon_name: str, tooltip: str, slot: Callable | None = None,
                   checkable: bool = False) -> IconButton:
        b = IconButton(icon_name, tooltip, self, checkable=checkable)
        if slot:
            b.clicked.connect(slot)
        self._lay.addWidget(b)
        return b

    def add_widget(self, w: QWidget) -> None:
        self._lay.addWidget(w)


class Collapsible(QWidget):
    """Seção recolhível do painel de propriedades."""
    toggled = Signal(bool)

    def __init__(self, title: str, content: QWidget | None = None, expanded: bool = True,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = expanded
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(10, 8, 6, 4)
        hl.setSpacing(4)
        self.arrow = QToolButton()
        self.arrow.setAutoRaise(True)
        self.arrow.setIconSize(QSize(13, 13))
        self.arrow.setCursor(Qt.CursorShape.PointingHandCursor)
        self.arrow.clicked.connect(self.toggle)
        self.label = QPushButton(title.upper())
        self.label.setFlat(True)
        self.label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.label.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; text-align: left;"
                                 f" color: {theme['muted']}; font-size: {8 * theme.scale():.1f}pt; font-weight: 600; letter-spacing: 1px; }}")
        theme.changed.connect(self._restyle)
        self.label.clicked.connect(self.toggle)
        hl.addWidget(self.arrow)
        hl.addWidget(self.label, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(0)
        hl.addLayout(self.actions)
        lay.addWidget(head)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(14, 2, 12, 10)
        self.body_layout.setSpacing(6)
        if content is not None:
            self.body_layout.addWidget(content)
        lay.addWidget(self.body)
        self._sync()

    def _restyle(self) -> None:
        self.label.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; text-align: left;"
                                 f" color: {theme['muted']}; font-size: {8 * theme.scale():.1f}pt; font-weight: 600; letter-spacing: 1px; }}")

    def add_action(self, icon_name: str, tooltip: str, slot: Callable) -> IconButton:
        b = IconButton(icon_name, tooltip, size=14)
        b.clicked.connect(slot)
        self.actions.addWidget(b)
        return b

    def set_title(self, title: str) -> None:
        self.label.setText(title.upper())

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, value: bool) -> None:
        self._expanded = value
        self._sync()
        self.toggled.emit(value)

    def is_expanded(self) -> bool:
        return self._expanded

    def _sync(self) -> None:
        self.body.setVisible(self._expanded)
        self.arrow.setIcon(icons.icon("chevron-down" if self._expanded else "chevron-right", "muted"))


class AutoTextEdit(QPlainTextEdit):
    """Campo de texto que cresce com o conteúdo e confirma as mudanças sozinho."""
    committed = Signal(str)

    def __init__(self, placeholder: str = "", parent: QWidget | None = None, min_lines: int = 2,
                 max_height: int = 2000, kind: str = "field") -> None:
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setProperty("kind", kind)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self._min_lines = min_lines
        self._max_height = max_height
        self._last = ""
        self._timer = QTimer(self, singleShot=True, interval=700)
        self._timer.timeout.connect(self._commit)
        self.textChanged.connect(self._changed)
        self.document().documentLayout().documentSizeChanged.connect(lambda *_: self._fit())
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, text: str) -> None:
        self.blockSignals(True)
        self.setPlainText(text or "")
        self.blockSignals(False)
        self._last = text or ""
        self._fit()

    def value(self) -> str:
        return self.toPlainText()

    def _changed(self) -> None:
        self._fit()
        self._timer.start()

    def _commit(self) -> None:
        v = self.toPlainText()
        if v != self._last:
            self._last = v
            self.committed.emit(v)

    def flush(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
        self._commit()

    def focusOutEvent(self, e) -> None:  # noqa: N802
        super().focusOutEvent(e)
        self.flush()

    def _fit(self) -> None:
        # QPlainTextEdit mede o documento em linhas; converte para pixels
        line = QFontMetrics(self.font()).lineSpacing()
        lines = self.document().blockCount()
        layout_lines = 0
        b = self.document().begin()
        while b.isValid():
            layout_lines += max(1, b.layout().lineCount())
            b = b.next()
        h = max(layout_lines, self._min_lines, lines) * line + 16
        self.setFixedHeight(min(h, self._max_height))

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        QTimer.singleShot(0, self, self._fit)


class SearchField(QLineEdit):
    def __init__(self, placeholder: str = "Pesquisar…", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setProperty("kind", "search")
        self.setClearButtonEnabled(True)
        self.addAction(icons.icon("search", "muted"), QLineEdit.ActionPosition.LeadingPosition)


class ColorSwatches(QWidget):
    colorChosen = Signal(str)

    def __init__(self, colors: list[str], allow_none: bool = True, parent: QWidget | None = None,
                 size: int = 18, custom: bool = False) -> None:
        super().__init__(parent)
        self.colors = list(colors)
        self.allow_none = allow_none
        self.size = size
        self.custom = custom
        self.current = ""
        self.setMouseTracking(True)
        self._hover = -1
        n = len(self.colors) + (1 if allow_none else 0) + (1 if custom else 0)
        self.setFixedHeight(size + 6)
        self.setMinimumWidth(n * (size + 6))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_current(self, color: str) -> None:
        self.current = color or ""
        self.update()

    def _items(self) -> list[str]:
        items = ([""] if self.allow_none else []) + self.colors
        if self.custom:
            items.append("+")
        return items

    def _rect(self, i: int) -> QRect:
        return QRect(3 + i * (self.size + 6), 3, self.size, self.size)

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, c in enumerate(self._items()):
            r = QRectF(self._rect(i))
            if c == "":
                p.setPen(theme.color("faint"))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(r.adjusted(1, 1, -1, -1))
                p.drawLine(r.adjusted(4, 4, -4, -4).topRight(), r.adjusted(4, 4, -4, -4).bottomLeft())
            elif c == "+":
                p.setPen(theme.color("muted"))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(r.adjusted(1, 1, -1, -1))
                p.drawPixmap(r.adjusted(3, 3, -3, -3).toRect(), icons.render("plus", self.size - 6, theme["muted"],
                                                                            None, self.devicePixelRatioF()))
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(c))
                p.drawEllipse(r.adjusted(1, 1, -1, -1))
            selected = (c == self.current) or (c == "+" and self.current and self.current not in self._items())
            if selected or i == self._hover:
                pen_col = theme.color("text") if selected else theme.color("muted")
                p.setPen(pen_col)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(r.adjusted(-2, -2, 2, 2))

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        idx = -1
        for i in range(len(self._items())):
            if self._rect(i).adjusted(-2, -2, 2, 2).contains(e.position().toPoint()):
                idx = i
        if idx != self._hover:
            self._hover = idx
            self.update()

    def leaveEvent(self, e) -> None:  # noqa: N802
        self._hover = -1
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        for i, c in enumerate(self._items()):
            if self._rect(i).adjusted(-2, -2, 2, 2).contains(e.position().toPoint()):
                if c == "+":
                    chosen = pick_color(self, self.current or "#d9a35b")
                    if not chosen:
                        return
                    c = chosen
                self.current = c
                self.update()
                self.colorChosen.emit(c)
                return


def pick_color(parent: QWidget, initial: str = "#d9a35b", title: str = "Escolher cor") -> str | None:
    c = QColorDialog.getColor(QColor(initial or "#d9a35b"), parent, title)
    return c.name() if c.isValid() else None


class EmptyState(QWidget):
    def __init__(self, icon_name: str, title: str, text: str = "", action_text: str = "",
                 action: Callable | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(8)
        lay.addStretch(1)
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_name = icon_name
        self._paint_icon()
        theme.changed.connect(self._paint_icon)
        lay.addWidget(self.icon)
        self.title = QLabel(title)
        self.title.setProperty("role", "h3")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        self.text = QLabel(text)
        self.text.setProperty("role", "muted")
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text.setVisible(bool(text))
        lay.addWidget(self.text)
        self.button = None
        if action_text and action:
            row = QHBoxLayout()
            row.addStretch(1)
            self.button = button(action_text, "primary", slot=action)
            row.addWidget(self.button)
            row.addStretch(1)
            lay.addSpacing(6)
            lay.addLayout(row)
        lay.addStretch(2)

    def _paint_icon(self) -> None:
        self.icon.setPixmap(icons.render(self._icon_name, 40, theme["faint"], 1.5, self.devicePixelRatioF()))


def card(soft: bool = False) -> QFrame:
    f = QFrame()
    f.setProperty("card", "soft" if soft else "true")
    return f


def chip(text: str, color: str | None = None) -> QLabel:
    lab = QLabel(text)
    lab.setProperty("role", "chip")
    if color:
        c = QColor(color)
        lab.setStyleSheet(f"QLabel {{ background: rgba({c.red()},{c.green()},{c.blue()},0.16); color: {color}; }}")
    return lab


class FlowLayout(QLayout):
    """Layout que quebra linha (para etiquetas e miniaturas)."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int) -> QLayoutItem | None:  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int) -> QLayoutItem | None:  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, w: int) -> int:  # noqa: N802
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return s + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do(self, rect: QRect, test: bool) -> int:
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = r.x(), r.y(), 0
        for it in self._items:
            if it.widget() is not None and it.widget().isHidden():
                continue
            hint = it.sizeHint()
            nx = x + hint.width() + self._spacing
            if nx - self._spacing > r.right() + 1 and line_h > 0:
                x = r.x()
                y += line_h + self._spacing
                nx = x + hint.width() + self._spacing
                line_h = 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x = nx
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


class RoundedImage(QLabel):
    """Imagem com cantos arredondados; clicável; mostra um ícone quando vazia."""
    clicked = Signal()

    def __init__(self, w: int, h: int, radius: int = 10, placeholder_icon: str = "image",
                 parent: QWidget | None = None, circle: bool = False) -> None:
        super().__init__(parent)
        self.setFixedSize(w, h)
        self.radius = radius
        self.circle = circle
        self.placeholder_icon = placeholder_icon
        self._source: QPixmap | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        theme.changed.connect(self.update)

    def set_path(self, path) -> None:
        pm = QPixmap(str(path)) if path else QPixmap()
        self._source = pm if not pm.isNull() else None
        self.update()

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self._source = pm if pm is not None and not pm.isNull() else None
        self.update()

    def has_image(self) -> bool:
        return self._source is not None

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        if self.circle:
            path.addEllipse(r)
        else:
            path.addRoundedRect(r, self.radius, self.radius)
        if self._source is None:
            p.fillPath(path, theme.color("bg3"))
            p.setPen(theme.color("border"))
            p.drawPath(path)
            s = min(self.width(), self.height()) // 3
            pm = icons.render(self.placeholder_icon, s, theme["faint"], 1.5, self.devicePixelRatioF())
            p.drawPixmap((self.width() - s) // 2, (self.height() - s) // 2, pm)
            return
        p.setClipPath(path)
        src = self._source
        scaled = src.scaled(self.size() * self.devicePixelRatioF(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation)
        scaled.setDevicePixelRatio(self.devicePixelRatioF())
        sw = scaled.width() / self.devicePixelRatioF()
        sh = scaled.height() / self.devicePixelRatioF()
        p.drawPixmap(int((self.width() - sw) / 2), int((self.height() - sh) / 2), scaled)
        p.setClipping(False)
        p.setPen(theme.color("border"))
        p.drawPath(path)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class Debouncer:
    def __init__(self, parent, ms: int, fn: Callable[[], None]) -> None:
        self.timer = QTimer(parent)
        self.timer.setSingleShot(True)
        self.timer.setInterval(ms)
        self.timer.timeout.connect(fn)
        self.fn = fn

    def __call__(self, *args) -> None:
        self.timer.start()

    def flush(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.fn()

    def cancel(self) -> None:
        self.timer.stop()


def clear_layout(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def _box(parent, icon, title, text, buttons, default):
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(f"<b>{title}</b>")
    box.setInformativeText(text)
    return box


def confirm(parent: QWidget, title: str, text: str, ok_text: str = "Confirmar", danger: bool = False,
            cancel_text: str = "Cancelar") -> bool:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning if danger else QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(f"<b>{title}</b>")
    box.setInformativeText(text)
    ok = box.addButton(ok_text, QMessageBox.ButtonRole.AcceptRole)
    ok.setProperty("kind", "danger" if danger else "primary")
    cancel = box.addButton(cancel_text, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel if danger else ok)
    exec_dialog(box)
    return box.clickedButton() is ok


def info(parent: QWidget, title: str, text: str) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle(title)
    box.setText(f"<b>{title}</b>")
    box.setInformativeText(text)
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole).setProperty("kind", "primary")
    exec_dialog(box)


def error(parent: QWidget, title: str, text: str) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Critical)
    box.setWindowTitle(title)
    box.setText(f"<b>{title}</b>")
    box.setInformativeText(text)
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    exec_dialog(box)


def ask_text(parent: QWidget, title: str, label: str, default: str = "") -> str | None:
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setTextValue(default)
    dlg.setOkButtonText("OK")
    dlg.setCancelButtonText("Cancelar")
    dlg.resize(380, dlg.sizeHint().height())
    if exec_dialog(dlg) == QDialog.DialogCode.Accepted:
        v = dlg.textValue().strip()
        return v or None
    return None
