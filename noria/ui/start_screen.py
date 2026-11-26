"""Tela inicial: criar, abrir e importar projetos; projetos recentes."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QPixmap
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from .. import __version__
from ..core.project import is_project_dir
from ..core.text import format_int, human_datetime
from . import icons
from .theme import theme
from .widgets import RoundedImage, button, clear_layout, section_label


class ProjectCard(QFrame):
    clicked = Signal(str)

    def __init__(self, info: dict, parent=None) -> None:
        super().__init__(parent)
        self.info = info
        self.setProperty("card", "true")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(QSize(214, 118))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)
        img = RoundedImage(62, 92, 6, "book")
        cover = info.get("cover") or info.get("ident")
        if cover and Path(cover).exists():
            img.set_path(cover)
        img.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay.addWidget(img)
        col = QVBoxLayout()
        col.setSpacing(2)
        ident = info.get("ident")
        if ident and Path(ident).exists() and info.get("cover"):
            badge = RoundedImage(22, 22, 11, "feather", circle=True)
            badge.set_path(ident)
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            col.addWidget(badge)
        name = QLabel(info.get("name") or Path(info["path"]).name)
        name.setWordWrap(True)
        name.setStyleSheet("font-family: 'Literata'; font-size: 11.5pt;")
        col.addWidget(name)
        if info.get("genre"):
            g = QLabel(info["genre"])
            g.setProperty("role", "accent")
            g.setStyleSheet("font-size: 8.5pt;")
            col.addWidget(g)
        col.addStretch(1)
        meta = QLabel(f"{format_int(int(info.get('words') or 0))} palavras\n"
                      f"aberto {human_datetime((info.get('opened_at') or '').replace('T', ' '))}")
        meta.setProperty("role", "hint")
        col.addWidget(meta)
        lay.addLayout(col, 1)
        self.setToolTip(info["path"])

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.info["path"])

    def enterEvent(self, e) -> None:  # noqa: N802
        self.setStyleSheet(f"QFrame[card=\"true\"] {{ border-color: {theme['accent']}; }}")

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.setStyleSheet("")


class StartScreen(QWidget):
    def __init__(self, main) -> None:
        super().__init__(main)
        self.main = main
        self.setObjectName("StartScreen")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        side = QWidget()
        side.setObjectName("ActivityBar")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side.setFixedWidth(330)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(36, 44, 36, 24)
        sl.setSpacing(10)
        self.logo = QLabel()
        self.logo.setPixmap(icons.logo_pixmap(76, self.devicePixelRatioF()))
        sl.addWidget(self.logo)
        sl.addSpacing(6)
        title = QLabel("NÓRIA")
        title.setStyleSheet("font-family: 'Literata'; font-size: 30pt; letter-spacing: 6px;")
        sl.addWidget(title)
        tag = QLabel("Estúdio de escrita e criação literária")
        tag.setProperty("role", "muted")
        sl.addWidget(tag)
        sl.addSpacing(26)
        b = button("Novo projeto", "primary", "plus", self.main.new_project)
        b.setMinimumHeight(40)
        sl.addWidget(b)
        b = button("Abrir projeto…", None, "folder-open", self.main.open_project_dialog)
        b.setMinimumHeight(38)
        sl.addWidget(b)
        b = button("Importar projeto (.zip)…", "ghost", "upload", self.main.import_project)
        sl.addWidget(b)
        b = button("Tutoriais", "ghost", "circle-help", self.main.show_guide)
        sl.addWidget(b)
        sl.addStretch(1)
        row = QHBoxLayout()
        self.theme_btn = button("", "ghost", "sun", self.main.toggle_theme, "Alternar tema claro/escuro")
        row.addWidget(self.theme_btn)
        row.addWidget(button("Preferências", "ghost", "settings", self.main.preferences))
        row.addStretch(1)
        sl.addLayout(row)
        ver = QLabel(f"versão {__version__}")
        ver.setProperty("role", "faint")
        sl.addWidget(ver)
        root.addWidget(side)

        main_area = QWidget()
        ml = QVBoxLayout(main_area)
        ml.setContentsMargins(44, 44, 44, 24)
        ml.setSpacing(14)
        head = QHBoxLayout()
        h = QLabel("Projetos recentes")
        h.setProperty("role", "h2")
        head.addWidget(h)
        head.addStretch(1)
        ml.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(14)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.scroll.setWidget(self.grid_host)
        ml.addWidget(self.scroll, 1)
        tips = QLabel("Dica: cada projeto é uma pasta independente com seus textos, fichas, imagens e backups. "
                      "Copie a pasta (ou use Arquivo › Exportar projeto) para levá-lo a outro computador.")
        tips.setWordWrap(True)
        tips.setProperty("role", "hint")
        ml.addWidget(tips)
        root.addWidget(main_area, 1)
        self._cols = 0
        self.refresh()

    def refresh(self) -> None:
        self.logo.setPixmap(icons.logo_pixmap(76, self.devicePixelRatioF()))
        clear_layout(self.grid)
        items = [r for r in self.main.config.recent() if is_project_dir(Path(r["path"]))]
        if not items:
            empty = QLabel("Nenhum projeto ainda.\nCrie seu primeiro universo com “Novo projeto”.")
            empty.setProperty("role", "muted")
            self.grid.addWidget(empty, 0, 0)
            return
        cols = max(1, (self.scroll.viewport().width() or 800) // 228)
        self._cols = cols
        for i, info in enumerate(items[:24]):
            c = ProjectCard(info)
            c.clicked.connect(self.main.open_project)
            c.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            c.customContextMenuRequested.connect(lambda pos, cc=c: self._menu(cc, pos))
            self.grid.addWidget(c, i // cols, i % cols)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        cols = max(1, (self.scroll.viewport().width() or 800) // 228)
        if cols != self._cols:
            self.refresh()

    def _menu(self, card: ProjectCard, pos) -> None:
        m = QMenu(self)
        path = card.info["path"]
        m.addAction(icons.icon("folder-open"), "Abrir", lambda: self.main.open_project(path))
        m.addAction(icons.icon("external-link"), "Mostrar pasta no gerenciador de arquivos",
                    lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(path)))
        m.addSeparator()
        m.addAction(icons.icon("x"), "Remover da lista (não apaga o projeto)",
                    lambda: (self.main.config.remove_recent(path), self.refresh()))
        m.exec(card.mapToGlobal(pos))
