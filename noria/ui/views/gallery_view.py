"""Galeria visual de referências: grade de imagens e documentos do projeto."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QModelIndex, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QLabel, QListView, QListWidget, QListWidgetItem,
                               QMenu, QSlider, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from ...core.media import DOC_EXTS, IMAGE_EXTS
from ...core.text import plural
from .. import icons
from ..theme import theme
from ..widgets import EmptyState, SearchField, button
from .entry_view import _header
from ..widgets.common import exec_dialog

ROLE = Qt.ItemDataRole.UserRole


class ThumbDelegate(QStyledItemDelegate):
    def __init__(self, view: "GalleryView") -> None:
        super().__init__(view)
        self.view = view

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        s = self.view.thumb_size
        return QSize(s + 16, int(s * 0.78) + 48)

    def paint(self, p: QPainter, option, index: QModelIndex) -> None:
        m = index.data(ROLE + 1) or {}
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(option.rect).adjusted(8, 8, -8, -8)
        sel = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        img_r = QRectF(r.left(), r.top(), r.width(), r.height() - 34)
        path = QPainterPath()
        path.addRoundedRect(img_r, 8, 8)
        p.fillPath(path, theme.color("bg3"))
        pm = self.view.pixmap(m)
        if pm is not None:
            dpr = p.device().devicePixelRatioF()
            sc = pm.scaled((img_r.size() * dpr).toSize(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                           Qt.TransformationMode.SmoothTransformation)
            sc.setDevicePixelRatio(dpr)
            p.save()
            p.setClipPath(path)
            p.drawPixmap(int(img_r.center().x() - sc.width() / dpr / 2), int(img_r.center().y() - sc.height() / dpr / 2),
                         sc)
            p.restore()
        else:
            ext = (m.get("ext") or "").upper()
            ic = icons.render("file", 34, theme["muted"], 1.5, p.device().devicePixelRatioF())
            p.drawPixmap(int(img_r.center().x() - 17), int(img_r.center().y() - 26), ic)
            p.setPen(theme.color("muted"))
            p.drawText(img_r.adjusted(0, 30, 0, 0), Qt.AlignmentFlag.AlignCenter, ext)
        p.setPen(theme.color("accent") if sel else (theme.color("faint") if hover else theme.color("border")))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        f = QFont(option.font)
        p.setFont(f)
        fm = QFontMetrics(f)
        p.setPen(theme.color("text"))
        title = m.get("title") or m.get("filename", "")
        p.drawText(QRectF(r.left() + 2, img_r.bottom() + 6, r.width() - 4, fm.height()), Qt.AlignmentFlag.AlignLeft,
                   fm.elidedText(title, Qt.TextElideMode.ElideRight, int(r.width() - 4)))
        if m.get("category"):
            sf = QFont(option.font)
            sf.setPointSizeF(option.font.pointSizeF() - 1.5)
            p.setFont(sf)
            p.setPen(theme.color("muted"))
            p.drawText(QRectF(r.left() + 2, img_r.bottom() + 6 + fm.height(), r.width() - 4, fm.height()),
                       Qt.AlignmentFlag.AlignLeft, m["category"])
        p.restore()


class GalleryView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.thumb_size = int(ws.config.get("gallery_size", 170))
        self._pix: dict[int, QPixmap] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        header, self.crumbs, hl = _header(ws, self)
        self.crumbs.setText("Galeria de referências")
        self.search = SearchField("Buscar imagens…")
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(lambda _t: self._timer.start())
        hl.addWidget(self.search)
        self.size = QSlider(Qt.Orientation.Horizontal)
        self.size.setRange(110, 300)
        self.size.setValue(self.thumb_size)
        self.size.setFixedWidth(90)
        self.size.setToolTip("Tamanho das miniaturas")
        self.size.valueChanged.connect(self._resize_thumbs)
        hl.addWidget(self.size)
        hl.addWidget(button("Importar…", "primary", "upload", self.import_files))
        lay.addWidget(header)
        self.info = QLabel("")
        self.info.setProperty("role", "muted")
        self.info.setContentsMargins(18, 8, 18, 0)
        lay.addWidget(self.info)
        self.list = QListWidget()
        self.list.setProperty("kind", "cards")
        self.list.setViewMode(QListView.ViewMode.ListMode)
        self.list.setFlow(QListView.Flow.LeftToRight)
        self.list.setWrapping(True)
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setUniformItemSizes(True)
        self.list.setMouseTracking(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setItemDelegate(ThumbDelegate(self))
        self.list.setContentsMargins(10, 10, 10, 10)
        self.list.itemClicked.connect(lambda it: ws.inspector.show_for(("media", it.data(ROLE))))
        self.list.itemDoubleClicked.connect(lambda it: self.view_image(it.data(ROLE)))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.setAcceptDrops(True)
        self.list.viewport().setAcceptDrops(True)
        self.list.dragEnterEvent = self._drag_enter
        self.list.dragMoveEvent = self._drag_enter
        self.list.dropEvent = self._drop
        lay.addWidget(self.list, 1)
        self.empty = EmptyState("images", "Nenhuma imagem ainda",
                                "Importe retratos de personagens, mapas, paisagens, capas e documentos de pesquisa. "
                                "Você também pode arrastar arquivos para cá.", "Importar arquivos", self.import_files)
        lay.addWidget(self.empty, 1)
        self._timer = QTimer(self, singleShot=True, interval=120)
        self._timer.timeout.connect(self.refresh)

    def load(self, ref, **_kw) -> None:
        self.refresh()
        if ref[0] == "media":
            for row in range(self.list.count()):
                it = self.list.item(row)
                if it.data(ROLE) == ref[1]:
                    self.list.setCurrentItem(it)
                    self.list.scrollToItem(it)

    def pixmap(self, m: dict) -> QPixmap | None:
        if m.get("kind") != "image":
            return None
        mid = m["id"]
        if mid not in self._pix:
            path = self.p.media.thumb_path(m)
            self._pix[mid] = QPixmap(str(path)) if path else QPixmap()
        pm = self._pix[mid]
        return None if pm.isNull() else pm

    def _resize_thumbs(self, v: int) -> None:
        self.thumb_size = v
        self.ws.config.set("gallery_size", v, save=False)
        self.list.setUniformItemSizes(False)
        self.list.setUniformItemSizes(True)
        self.list.doItemsLayout()

    def refresh(self) -> None:
        panel = self.ws.panel("gallery")
        kind, value = panel.filter()
        q = self.search.text().strip()
        if kind == "kind":
            items = self.p.media.list(kind=value, query=q)
        elif kind == "category":
            items = self.p.media.list(category=value, query=q)
        elif kind == "unlinked":
            items = self.p.media.list(unlinked=True, query=q)
        else:
            items = self.p.media.list(query=q)
        selected = {it.data(ROLE) for it in self.list.selectedItems()}
        self.list.clear()
        for m in items:
            it = QListWidgetItem()
            it.setData(ROLE, m["id"])
            it.setData(ROLE + 1, m)
            it.setToolTip(f"{m['title'] or m['filename']}\n{m['filename']}")
            self.list.addItem(it)
            if m["id"] in selected:
                it.setSelected(True)
        total = len(self.p.media.list())
        self.info.setText(f"{plural(len(items), 'arquivo')} nesta visão · {plural(total, 'arquivo')} no projeto · "
                          "duplo clique para ampliar")
        self.list.setVisible(bool(items) or total > 0)
        self.empty.setVisible(total == 0)

    def import_files(self, paths: list[str] | None = None) -> None:
        if not paths:
            exts = " ".join(f"*.{e}" for e in sorted(IMAGE_EXTS | DOC_EXTS))
            paths, _ = QFileDialog.getOpenFileNames(self, "Importar imagens e documentos", str(Path.home()),
                                                    f"Imagens e documentos ({exts});;Todos os arquivos (*)")
        if not paths:
            return
        kind, value = self.ws.panel("gallery").filter()
        category = value if kind == "category" else ""
        new = dup = 0
        last = None
        for path in paths:
            try:
                mid, created = self.p.media.import_file(path, category=category)
                last = mid
                new += int(created)
                dup += int(not created)
            except OSError as exc:
                self.ws.bottom.show_message(f"Falha ao importar {Path(path).name}: {exc}")
        msg = f"{plural(new, 'arquivo importado', 'arquivos importados')}"
        if dup:
            msg += f" · {dup} já existia(m) na galeria (não duplicado)"
        self.ws.bottom.show_message(msg, 7000)
        self.refresh()
        if last:
            self.ws.inspector.show_for(("media", last))

    def _drag_enter(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            e.ignore()

    def _drop(self, e) -> None:
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        e.acceptProposedAction()
        if paths:
            self.import_files(paths)

    def view_image(self, mid: int) -> None:
        m = self.p.media.get(mid)
        if not m:
            return
        path = self.p.media.abs_path(m)
        if m["kind"] != "image":
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            return
        from ..dialogs.media_picker import ImageViewer
        exec_dialog(ImageViewer(self, str(path), m["title"] or m["filename"]))

    def _menu(self, pos) -> None:
        it = self.list.itemAt(pos)
        if it is None:
            return
        ids = [i.data(ROLE) for i in self.list.selectedItems()] or [it.data(ROLE)]
        mid = it.data(ROLE)
        m = QMenu(self)
        m.addAction(icons.icon("eye"), "Abrir / ampliar", lambda: self.view_image(mid))
        m.addAction(icons.icon("link"), "Associar a um registro…", lambda: self._link(ids))
        cm = m.addMenu(icons.icon("folder"), "Mudar categoria")
        for c in self.p.media.categories():
            cm.addAction(c, lambda _=False, cc=c: [self.p.media.update(i, category=cc) for i in ids])
        cm.addAction("Sem categoria", lambda: [self.p.media.update(i, category="") for i in ids])
        m.addAction(icons.icon("image"), "Usar como capa do projeto", lambda: self.p.update_info(cover_id=mid))
        m.addSeparator()
        m.addAction(icons.icon("trash-2"), f"Mover para a lixeira ({len(ids)})",
                    lambda: [self.p.media.trash(i) for i in ids])
        m.exec(self.list.viewport().mapToGlobal(pos))
        m.deleteLater()

    def _link(self, ids: list[int]) -> None:
        from ..dialogs.pickers import PickDialog
        r = PickDialog.pick(self, self.p, "Associar a…")
        if r:
            for i in ids:
                self.p.media.link(i, r[0], r[1])
            self.ws.bottom.show_message("Imagens associadas.")

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("media", "media_links", "trash"):
            if topic == "media":
                self._pix.clear()
            if self.ws.current_view() is self:
                self._timer.start()
