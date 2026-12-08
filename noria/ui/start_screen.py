"""Tela inicial: criar, abrir e importar projetos; projetos recentes."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QScrollArea, QVBoxLayout,
                               QWidget)

from .. import __version__
from ..core.project import is_project_dir
from ..core.text import format_int, human_datetime
from . import icons
from .theme import theme
from .widgets import RoundedImage, button, clear_layout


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
        cover = info.get("cover") or info.get("ident")
        if cover and Path(cover).exists():
            img = RoundedImage(62, 92, 6, "book")
            img.set_path(cover)
        else:  # sem capa: uma capa tipográfica gerada do nome (nunca imagem inventada de terceiros)
            from .kit import Cover, seed_of
            name_ = info.get("name") or Path(info["path"]).name
            img = Cover(name_, info.get("genre", ""), seed_of(name_, name_), 62)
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
        name.setStyleSheet(f"font-family: 'Literata'; font-size: {11.5 * theme.scale():.1f}pt;")
        col.addWidget(name)
        if info.get("genre"):
            g = QLabel(info["genre"])
            g.setProperty("role", "accent")
            g.setStyleSheet(f"font-size: {8.5 * theme.scale():.1f}pt;")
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
        sl.setContentsMargins(34, 30, 34, 18)
        sl.setSpacing(8)
        self.logo = QLabel()
        self.logo.setPixmap(icons.logo_pixmap(60, self.devicePixelRatioF()))
        sl.addWidget(self.logo)
        sl.addSpacing(6)
        title = QLabel("NÓRIA")
        title.setStyleSheet(f"font-family: 'Literata'; font-size: {30 * theme.scale():.1f}pt; letter-spacing: 6px;")
        sl.addWidget(title)
        tag = QLabel("Estúdio de escrita e criação literária")
        tag.setProperty("role", "muted")
        sl.addWidget(tag)
        sl.addSpacing(18)
        self.continue_btn = button("Continuar escrevendo", "primary", "pen-line", self.main.continue_writing)
        self.continue_btn.setMinimumHeight(40)
        sl.addWidget(self.continue_btn)
        self.continue_hint = QLabel("")
        self.continue_hint.setProperty("role", "hint")
        self.continue_hint.setWordWrap(True)
        sl.addWidget(self.continue_hint)
        b = button("Escrita livre", None, "feather", self.main.free_write,
                   "Uma página em branco que salva sozinha — sem escolher livro, capítulo ou universo (Ctrl+Alt+L)")
        b.setMinimumHeight(38)
        sl.addWidget(b)
        b = button("Nova história…", None, "book", self.main.new_story, "Só o título e o destino; o resto fica para depois")
        b.setMinimumHeight(38)
        sl.addWidget(b)
        b = button("Abrir projeto…", None, "folder-open", self.main.open_project_dialog)
        b.setMinimumHeight(38)
        sl.addWidget(b)
        sl.addSpacing(6)
        sl.addWidget(button("Novo projeto completo…", "ghost", "folder-plus", self.main.new_project))
        sl.addWidget(button("Importar projeto (.zip)…", "ghost", "upload", self.main.import_project))
        sl.addWidget(button("Tutoriais", "ghost", "circle-help", self.main.show_guide))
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
        ml.setContentsMargins(40, 30, 40, 18)
        ml.setSpacing(12)
        self.inbox_row = QHBoxLayout()
        ml.addLayout(self.inbox_row)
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
        theme.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        self.logo.setPixmap(icons.logo_pixmap(60, self.devicePixelRatioF()))
        self._refresh_continue()
        self._refresh_inbox()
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

    def _refresh_continue(self) -> None:
        sess = self.main.config.get("last_session") or {}
        ok = bool(sess.get("path")) and is_project_dir(Path(sess["path"]))
        if ok:
            where = "Caixa de entrada" if sess.get("inbox") else (sess.get("project") or Path(sess["path"]).name)
            self.continue_hint.setText(f"{sess.get('title') or 'Último texto'} · {where}")
            self.continue_btn.setToolTip("Volta ao último texto, no mesmo ponto do cursor e da rolagem")
        else:
            self.continue_hint.setText("Nenhum texto ainda: começa uma escrita livre.")
        self.continue_hint.setVisible(True)

    def _refresh_inbox(self) -> None:
        from ..services import desk
        clear_layout(self.inbox_row)
        n = desk.inbox_count(self.main.config)
        if not n:
            return
        c = QFrame()
        c.setProperty("card", "soft")
        c.setCursor(Qt.CursorShape.PointingHandCursor)
        cl = QHBoxLayout(c)
        cl.setContentsMargins(14, 10, 14, 10)
        ic = QLabel()
        ic.setPixmap(icons.render("archive", 20, theme["accent"], None, self.devicePixelRatioF()))
        cl.addWidget(ic)
        t = QLabel(f"<b>Caixa de entrada</b> · {n} texto{'s' if n != 1 else ''} livre{'s' if n != 1 else ''} "
                   "esperando destino")
        cl.addWidget(t, 1)
        cl.addWidget(button("Abrir", "ghost", "arrow-right", self.main.open_inbox))
        c.mousePressEvent = lambda _e: self.main.open_inbox()
        self.inbox_row.addWidget(c, 1)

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
        m.deleteLater()
