"""Escolher imagens da galeria (ou importar novas) e visualizar imagens."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
                               QListView, QListWidget, QListWidgetItem, QScrollArea, QVBoxLayout)

from ...core.media import IMAGE_EXTS
from ...core.project import Project
from .. import icons
from ..widgets import SearchField, button

IMAGE_FILTER = "Imagens (" + " ".join(f"*.{e}" for e in sorted(IMAGE_EXTS)) + ")"


def import_images(parent, p: Project, category: str = "", multiple: bool = True) -> list[int]:
    if multiple:
        paths, _ = QFileDialog.getOpenFileNames(parent, "Importar imagens", str(Path.home()), IMAGE_FILTER)
    else:
        path, _ = QFileDialog.getOpenFileName(parent, "Importar imagem", str(Path.home()), IMAGE_FILTER)
        paths = [path] if path else []
    ids = []
    for path in paths:
        try:
            mid, _new = p.media.import_file(path, category=category)
            ids.append(mid)
        except OSError:
            continue
    return ids


class MediaPickDialog(QDialog):
    def __init__(self, parent, p: Project, multi: bool = True, images_only: bool = True) -> None:
        super().__init__(parent)
        self.p = p
        self.setWindowTitle("Escolher da galeria")
        self.resize(720, 540)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.search = SearchField("Buscar imagem…")
        self.search.textChanged.connect(self._fill)
        row.addWidget(self.search, 1)
        row.addWidget(button("Importar do computador…", "ghost", "upload", self._import))
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.setViewMode(QListView.ViewMode.IconMode)
        self.list.setIconSize(QSize(140, 110))
        self.list.setGridSize(QSize(160, 146))
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setMovement(QListView.Movement.Static)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if multi
                                   else QAbstractItemView.SelectionMode.SingleSelection)
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        lay.addWidget(self.list, 1)
        self.images_only = images_only
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Escolher")
        bb.button(QDialogButtonBox.StandardButton.Ok).setProperty("kind", "primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._fill()

    def _fill(self, *_a) -> None:
        self.list.clear()
        for m in self.p.media.list(kind="image" if self.images_only else None, query=self.search.text()):
            thumb = self.p.media.thumb_path(m)
            ic = QIcon(QPixmap(str(thumb))) if thumb else icons.icon("file")
            it = QListWidgetItem(ic, m["title"] or m["filename"])
            it.setData(Qt.ItemDataRole.UserRole, m["id"])
            it.setToolTip(m["filename"])
            self.list.addItem(it)

    def _import(self) -> None:
        ids = import_images(self, self.p)
        self._fill()
        for row in range(self.list.count()):
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) in ids:
                self.list.item(row).setSelected(True)

    def selected_ids(self) -> list[int]:
        return [it.data(Qt.ItemDataRole.UserRole) for it in self.list.selectedItems()]


class ImageViewer(QDialog):
    def __init__(self, parent, path: str, title: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle(title or "Imagem")
        self.resize(980, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.label)
        self.scroll.setWidgetResizable(True)
        lay.addWidget(self.scroll)
        self.source = QPixmap(path)
        self.fit = True
        self.label.mousePressEvent = lambda _e: self._toggle()
        self.label.setToolTip("Clique para alternar entre ajustar à janela e tamanho real")

    def _toggle(self) -> None:
        self.fit = not self.fit
        self.scroll.setWidgetResizable(self.fit)
        self._render()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._render()

    def _render(self) -> None:
        if self.source.isNull():
            self.label.setText("Não foi possível abrir a imagem.")
            return
        if self.fit:
            vp = self.scroll.viewport().size()
            dpr = self.devicePixelRatioF()
            pm = self.source.scaled(vp * dpr, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            self.label.setPixmap(pm)
        else:
            self.label.setPixmap(self.source)
            self.label.adjustSize()
