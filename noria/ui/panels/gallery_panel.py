"""Painel da galeria: categorias de imagens e arquivos."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ...core.text import format_int
from .. import icons
from ..widgets import PanelHeader, section_label

ROLE = Qt.ItemDataRole.UserRole


class GalleryPanel(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "side")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = PanelHeader("Galeria")
        head.add_button("upload", "Importar imagens e documentos", lambda: self._view().import_files())
        lay.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(10, 0, 10, 10)
        bl.setSpacing(6)
        bl.addWidget(section_label("Mostrar"))
        self.list = QListWidget()
        self.list.setIconSize(QSize(16, 16))
        self.list.currentItemChanged.connect(self._changed)
        bl.addWidget(self.list, 1)
        hint = QLabel("Imagens idênticas nunca são copiadas duas vezes. Associe imagens a personagens, locais e "
                      "capítulos pelo painel à direita.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        bl.addWidget(hint)
        lay.addWidget(body, 1)
        self._timer = QTimer(self, singleShot=True, interval=80)
        self._timer.timeout.connect(self.refresh)
        self.refresh()

    def _view(self):
        if self.ws.current[0] not in ("gallery", "media"):
            self.ws.open(("gallery",))
        return self.ws.view("gallery")

    def refresh(self) -> None:
        cur = self.filter()
        self.list.blockSignals(True)
        self.list.clear()
        allm = self.p.media.list()
        entries = [("Todas", ("all", None), "images", len(allm)),
                   ("Imagens", ("kind", "image"), "image", sum(1 for m in allm if m["kind"] == "image")),
                   ("Documentos", ("kind", "document"), "file", sum(1 for m in allm if m["kind"] == "document")),
                   ("Sem associação", ("unlinked", None), "unlink", len(self.p.media.list(unlinked=True)))]
        for label, key, icon_name, n in entries:
            it = QListWidgetItem(icons.icon(icon_name), f"{label}  ·  {format_int(n)}")
            it.setData(ROLE, key)
            self.list.addItem(it)
        sep = QListWidgetItem("CATEGORIAS")
        sep.setFlags(Qt.ItemFlag.NoItemFlags)
        f = sep.font()
        f.setPointSizeF(max(7.5, f.pointSizeF() - 2))
        sep.setFont(f)
        self.list.addItem(sep)
        counts: dict[str, int] = {}
        for m in allm:
            counts[m["category"]] = counts.get(m["category"], 0) + 1
        for c in self.p.media.categories():
            it = QListWidgetItem(icons.icon("folder"), f"{c}  ·  {format_int(counts.get(c, 0))}")
            it.setData(ROLE, ("category", c))
            self.list.addItem(it)
        if counts.get(""):
            it = QListWidgetItem(icons.icon("folder"), f"Sem categoria  ·  {format_int(counts[''])}")
            it.setData(ROLE, ("category", ""))
            self.list.addItem(it)
        idx = 0
        for row in range(self.list.count()):
            if self.list.item(row).data(ROLE) == cur:
                idx = row
        self.list.setCurrentRow(idx)
        self.list.blockSignals(False)

    def filter(self) -> tuple:
        it = self.list.currentItem()
        return it.data(ROLE) if it and it.data(ROLE) else ("all", None)

    def _changed(self, *_a) -> None:
        self._view().refresh()

    def select_ref(self, ref, **_kw) -> None:
        pass

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("media", "media_links", "trash"):
            self._timer.start()
