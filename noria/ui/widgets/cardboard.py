"""Quadro de cartões (estilo cortiça): capítulos e cenas com sinopse, para reorganizar arrastando."""
from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QTextLayout, QTextOption
from PySide6.QtWidgets import (QAbstractItemView, QListView, QListWidget, QListWidgetItem, QMenu, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem)

from ...core.manuscript import KIND_ICONS, KIND_LABELS, STATUS_LABELS
from ...core.text import format_int
from .. import icons
from ..theme import theme

CARD_W, CARD_H = 228, 150
ROLE_INFO = Qt.ItemDataRole.UserRole + 1


class CardDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(CARD_W + 14, CARD_H + 14)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        info = index.data(ROLE_INFO) or {}
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(7, 7, -7, -7)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        if info.get("add"):
            pen = QPen(theme.color("accent" if hover else "faint"), 1.4, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            pm = icons.render("plus", 22, theme["accent"] if hover else theme["muted"], None, p.device().devicePixelRatioF())
            p.drawPixmap(int(r.center().x() - 11), int(r.center().y() - 22), pm)
            p.setPen(theme.color("accent" if hover else "muted"))
            p.drawText(r.adjusted(8, 0, -8, -22), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                       info.get("title", "Novo"))
            p.restore()
            return
        p.fillPath(path, theme.color("bg3"))
        p.setPen(QPen(theme.color("accent" if selected else ("faint" if hover else "border")), 1.4 if selected else 1))
        p.drawPath(path)
        label = info.get("label_color")
        if label:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(label))
            p.drawRoundedRect(QRectF(r.left() + 12, r.top(), r.width() - 24, 3), 1.5, 1.5)
        dpr = p.device().devicePixelRatioF()
        x0, y0 = r.left() + 12, r.top() + 12
        pm = icons.render(KIND_ICONS.get(info.get("kind", ""), "file"), 14, theme["muted"], None, dpr)
        p.drawPixmap(int(x0), int(y0 + 1), pm)
        small = QFont(option.font)
        small.setPointSizeF(max(7.5, option.font.pointSizeF() - 1.5))
        p.setFont(small)
        p.setPen(theme.color("muted"))
        meta = KIND_LABELS.get(info.get("kind", ""), "")
        if info.get("index"):
            meta += f" {info['index']}"
        p.drawText(QRectF(x0 + 20, y0, r.width() - 44, 16), Qt.AlignmentFlag.AlignVCenter, meta)
        words = info.get("words", 0)
        p.drawText(QRectF(x0, y0, r.width() - 24, 16), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   f"{format_int(words)} pal.")
        title_font = QFont("Literata")
        title_font.setPointSizeF(option.font.pointSizeF() + 1.5)
        p.setFont(title_font)
        p.setPen(theme.color("text"))
        fm = QFontMetrics(title_font)
        title = fm.elidedText(info.get("title", ""), Qt.TextElideMode.ElideRight, int(r.width() - 24))
        p.drawText(QRectF(x0, y0 + 22, r.width() - 24, fm.height() + 2), Qt.AlignmentFlag.AlignLeft, title)
        syn = info.get("synopsis") or ""
        body_rect = QRectF(x0, y0 + 26 + fm.height(), r.width() - 24, r.height() - 72 - fm.height() + 20)
        p.setFont(small)
        if syn:
            p.setPen(theme.color("text2"))
            self._draw_wrapped(p, syn, body_rect, small)
        else:
            p.setPen(theme.color("faint"))
            p.drawText(body_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, "Sem sinopse")
        status = STATUS_LABELS.get(info.get("status") or "", "")
        if status and info.get("status"):
            p.setPen(theme.color("muted"))
            p.drawText(QRectF(x0, r.bottom() - 22, r.width() - 24, 16), Qt.AlignmentFlag.AlignLeft, status)
        p.restore()

    @staticmethod
    def _draw_wrapped(p: QPainter, text: str, rect: QRectF, font: QFont) -> None:
        fm = QFontMetrics(font)
        layout = QTextLayout(text.replace("\n", " "), font)
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(opt)
        layout.beginLayout()
        y = 0.0
        lines = []
        max_lines = max(1, int(rect.height() // fm.lineSpacing()))
        while len(lines) < max_lines:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(rect.width())
            line.setPosition(QPoint(0, int(y)))
            y += fm.lineSpacing()
            lines.append(line)
        layout.endLayout()
        full = len(lines) == max_lines and lines and lines[-1].textStart() + lines[-1].textLength() < len(text)
        for i, line in enumerate(lines):
            if full and i == len(lines) - 1:
                seg = text.replace("\n", " ")[line.textStart():]
                p.drawText(QRectF(rect.left(), rect.top() + line.y(), rect.width(), fm.height()),
                           Qt.AlignmentFlag.AlignLeft, fm.elidedText(seg, Qt.TextElideMode.ElideRight,
                                                                     int(rect.width())))
            else:
                line.draw(p, rect.topLeft())


class CardBoard(QListWidget):
    """Cartões dos filhos de um item. Arraste para reordenar; duplo clique abre."""
    openRequested = Signal(int)
    addRequested = Signal()
    reordered = Signal(list)
    trashRequested = Signal(int)
    selected = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("kind", "cards")
        self.setViewMode(QListView.ViewMode.ListMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setItemDelegate(CardDelegate(self))
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.itemDoubleClicked.connect(self._double)
        self.itemClicked.connect(self._clicked)
        self.model().rowsMoved.connect(self._moved)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.add_label = "Novo"
        theme.changed.connect(self.viewport().update)

    def set_items(self, infos: list[dict], add_label: str | None = None) -> None:
        self.blockSignals(True)
        self.clear()
        for i, info in enumerate(infos, start=1):
            it = QListWidgetItem()
            info = dict(info, index=i)
            it.setData(ROLE_INFO, info)
            it.setData(Qt.ItemDataRole.UserRole, info["id"])
            it.setToolTip(info.get("title", ""))
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled)
            self.addItem(it)
        if add_label:
            it = QListWidgetItem()
            it.setData(ROLE_INFO, {"add": True, "title": add_label})
            it.setData(Qt.ItemDataRole.UserRole, -1)
            it.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.addItem(it)
        self.blockSignals(False)

    def _double(self, item: QListWidgetItem) -> None:
        nid = item.data(Qt.ItemDataRole.UserRole)
        if nid and nid > 0:
            self.openRequested.emit(nid)

    def _clicked(self, item: QListWidgetItem) -> None:
        nid = item.data(Qt.ItemDataRole.UserRole)
        if nid == -1:
            self.addRequested.emit()
        elif nid:
            self.selected.emit(nid)

    def _moved(self, *_a) -> None:
        ids = []
        for i in range(self.count()):
            nid = self.item(i).data(Qt.ItemDataRole.UserRole)
            if nid and nid > 0:
                ids.append(nid)
        # o cartão "novo" volta para o fim
        for i in range(self.count()):
            if self.item(i).data(Qt.ItemDataRole.UserRole) == -1 and i != self.count() - 1:
                it = self.takeItem(i)
                self.addItem(it)
                break
        self.reordered.emit(ids)

    def _menu(self, pos: QPoint) -> None:
        item = self.itemAt(pos)
        if not item or item.data(Qt.ItemDataRole.UserRole) in (None, -1):
            return
        nid = item.data(Qt.ItemDataRole.UserRole)
        m = QMenu(self)
        m.addAction(icons.icon("external-link"), "Abrir", lambda: self.openRequested.emit(nid))
        m.addSeparator()
        m.addAction(icons.icon("trash-2"), "Mover para a lixeira", lambda: self.trashRequested.emit(nid))
        m.exec(self.viewport().mapToGlobal(pos))
        m.deleteLater()
