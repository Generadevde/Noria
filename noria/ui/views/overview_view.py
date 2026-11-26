"""Visão geral do projeto: capa, dados, estatísticas, metas e itens recentes."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from ...core.project import GENRES
from ...core.text import format_int, human_datetime, plural
from .. import icons
from ..theme import theme
from ..widgets import AutoTextEdit, RoundedImage, button, card, clear_layout, section_label
from ..inspector.boxes import ItemRow

WEEKDAYS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


class DaysChart(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.data: list[tuple[str, int]] = []
        self.goal = 0
        self.setMinimumHeight(110)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        theme.changed.connect(self.update)

    def set_data(self, data: list[tuple[str, int]], goal: int) -> None:
        self.data = data
        self.goal = goal
        self.update()

    def paintEvent(self, e) -> None:  # noqa: N802
        if not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        n = len(self.data)
        top_pad, bottom_pad = 16, 22
        goal_text = f"meta {format_int(self.goal)}" if self.goal else ""
        label_w = self.fontMetrics().horizontalAdvance(goal_text) + 14 if self.goal else 0
        peak = max([v for _, v in self.data] + [self.goal, 1])
        bw = (w - label_w) / n
        if self.goal:
            gy = top_pad + (h - top_pad - bottom_pad) * (1 - self.goal / peak)
            col = theme.color("muted")
            col.setAlphaF(0.6)
            p.setPen(QPen(col, 1, Qt.PenStyle.DashLine))
            p.drawLine(0, int(gy), int(w - label_w + 4), int(gy))
            p.setPen(theme.color("muted"))
            p.drawText(QRectF(w - label_w + 8, gy - 8, label_w - 8, 16), Qt.AlignmentFlag.AlignLeft |
                       Qt.AlignmentFlag.AlignVCenter, goal_text)
        today = date.today().isoformat()
        for i, (day, v) in enumerate(self.data):
            bh = (h - top_pad - bottom_pad) * (v / peak) if peak else 0
            x = i * bw + bw * 0.2
            r = QRectF(x, h - bottom_pad - bh, bw * 0.6, max(bh, 2 if v else 1))
            col = theme.color("accent")
            if not v:
                col = theme.color("bg4")
            elif self.goal and v < self.goal:
                col.setAlphaF(0.55)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(r, 3, 3)
            p.setPen(theme.color("text") if day == today else theme.color("faint"))
            d = date.fromisoformat(day)
            label = "hoje" if day == today else WEEKDAYS[d.weekday()]
            p.drawText(QRectF(i * bw, h - bottom_pad + 4, bw, 16), Qt.AlignmentFlag.AlignHCenter, label)
            if v:
                p.setPen(theme.color("muted"))
                p.drawText(QRectF(i * bw - 10, h - bottom_pad - bh - 15, bw + 20, 14), Qt.AlignmentFlag.AlignHCenter,
                           format_int(v) if v < 10000 else f"{v // 1000}k")


class OverviewView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        body = QWidget()
        body.setProperty("panel", "center")
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(36, 28, 36, 28)
        lay.setSpacing(16)

        top = QHBoxLayout()
        top.setSpacing(22)
        self.cover = RoundedImage(150, 210, 10, "book")
        self.cover.setToolTip("Clique para escolher a capa do projeto")
        self.cover.clicked.connect(self._choose_cover)
        top.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(6)
        genre_row = QHBoxLayout()
        self.ident = RoundedImage(30, 30, 15, "feather", circle=True)
        self.ident.setToolTip("Imagem de identificação do projeto (clique para trocar)")
        self.ident.clicked.connect(self._choose_ident)
        genre_row.addWidget(self.ident)
        self.genre = QComboBox()
        self.genre.setEditable(True)
        self.genre.setProperty("kind", "flat")
        self.genre.addItems([""] + GENRES)
        self.genre.lineEdit().setPlaceholderText("Gênero")
        self.genre.setFixedWidth(200)
        self.genre.lineEdit().editingFinished.connect(self._save_genre)
        self.genre.activated.connect(lambda _i: self._save_genre())
        genre_row.addWidget(self.genre)
        genre_row.addStretch(1)
        info.addLayout(genre_row)
        self.name = QLineEdit()
        self.name.setProperty("kind", "title")
        self.name.setPlaceholderText("Nome do projeto")
        self.name.editingFinished.connect(self._save_name)
        info.addWidget(self.name)
        self.desc = AutoTextEdit("Descreva o seu universo, a premissa da história…", min_lines=3, kind="flat")
        self.desc.committed.connect(lambda t: self.p.update_info(description=t))
        info.addWidget(self.desc)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        for text, icon_name, kind in (("Novo capítulo", "file-text", "chapter"), ("Novo personagem", "users", "char"),
                                      ("Nova nota", "sticky-note", "note"), ("Novo evento", "milestone", "event")):
            b = button(text, "ghost", icon_name)
            b.clicked.connect(lambda _=False, k=kind: self._quick(k))
            actions.addWidget(b)
        actions.addStretch(1)
        info.addLayout(actions)
        info.addStretch(1)
        top.addLayout(info, 1)
        lay.addLayout(top)

        self.stats_grid = QGridLayout()
        self.stats_grid.setHorizontalSpacing(12)
        self.stats_grid.setVerticalSpacing(12)
        lay.addLayout(self.stats_grid)

        goals = card()
        gl = QVBoxLayout(goals)
        gl.setContentsMargins(18, 14, 18, 14)
        row = QHBoxLayout()
        row.addWidget(section_label("Escrita nos últimos 14 dias"))
        row.addStretch(1)
        self.streak = QLabel("")
        self.streak.setProperty("role", "muted")
        row.addWidget(self.streak)
        gl.addLayout(row)
        self.chart = DaysChart()
        gl.addWidget(self.chart)
        self.project_goal = QLabel("")
        self.project_goal.setProperty("role", "muted")
        self.project_bar = QProgressBar()
        self.project_bar.setTextVisible(False)
        gl.addWidget(self.project_goal)
        gl.addWidget(self.project_bar)
        lay.addWidget(goals)

        lower = QHBoxLayout()
        lower.setSpacing(12)
        self.recent_card = card()
        rl = QVBoxLayout(self.recent_card)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.addWidget(section_label("Editados recentemente"))
        self.recent = QVBoxLayout()
        self.recent.setSpacing(0)
        rl.addLayout(self.recent)
        rl.addStretch(1)
        lower.addWidget(self.recent_card, 3)
        self.books_card = card()
        bl = QVBoxLayout(self.books_card)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.addWidget(section_label("Livros do universo"))
        self.books = QVBoxLayout()
        self.books.setSpacing(0)
        bl.addLayout(self.books)
        bl.addStretch(1)
        lower.addWidget(self.books_card, 2)
        lay.addLayout(lower)
        lay.addStretch(1)
        self._timer = QTimer(self, singleShot=True, interval=300)
        self._timer.timeout.connect(self.refresh)
        theme.changed.connect(self._timer.start)

    def load(self, ref, **_kw) -> None:
        self.refresh()

    def refresh(self) -> None:
        p = self.p
        info = p.info()
        if not self.name.hasFocus():
            self.name.setText(info["name"])
        if not self.genre.hasFocus():
            self.genre.setCurrentText(info["genre"])
        if not self.desc.hasFocus():
            self.desc.set_value(info["description"])
        cover = p.media.get(info["cover_id"]) if info["cover_id"] else None
        self.cover.set_path(p.media.thumb_path(cover) if cover else None)
        ident = p.media.get(info["image_id"]) if info["image_id"] else None
        self.ident.set_path(p.media.thumb_path(ident) if ident else None)
        ov = p.overview()
        clear_layout(self.stats_grid)
        stats = [("Palavras nos livros", ov["words"], "book-open"), ("Livros", ov["books"], "library"),
                 ("Capítulos", ov["chapters"], "file-text"), ("Cenas", ov["scenes"], "text"),
                 ("Personagens", ov["characters"], "users"), ("Registros", ov["entries"], "book-text"),
                 ("Acontecimentos", ov["events"], "milestone"), ("Notas", ov["notes"], "sticky-note")]
        cols = 4
        for i, (label, value, icon_name) in enumerate(stats):
            c = card()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 10, 14, 10)
            cl.setSpacing(0)
            top = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(icons.render(icon_name, 15, theme["accent"], None, self.devicePixelRatioF()))
            top.addWidget(ic)
            lab = QLabel(label)
            lab.setProperty("role", "muted")
            top.addWidget(lab, 1)
            cl.addLayout(top)
            v = QLabel(format_int(value))
            v.setProperty("role", "stat")
            cl.addWidget(v)
            self.stats_grid.addWidget(c, i // cols, i % cols)
        daily = int(p.setting("daily_goal") or 0)
        self.chart.set_data(p.stats.last_days(14), daily)
        streak = p.stats.streak()
        self.streak.setText(f"Hoje: {format_int(ov['today'])} palavras" +
                            (f" · {plural(streak, 'dia seguido', 'dias seguidos')}" if streak > 1 else ""))
        goal = int(p.setting("project_goal") or 0)
        if goal:
            text = (f"Meta do projeto: {format_int(ov['words'])} de {format_int(goal)} palavras "
                    f"({min(100, round(ov['words'] * 100 / goal))}%)")
            deadline = p.setting("deadline") or ""
            if deadline:
                try:
                    days = (date.fromisoformat(deadline) - date.today()).days
                except ValueError:
                    days = None
                missing = max(0, goal - ov["words"])
                if days is not None and days > 0 and missing:
                    text += (f" · faltam {format_int(missing)} palavras em {plural(days, 'dia')} — "
                             f"{format_int(-(-missing // days))} por dia")
                elif days is not None and days <= 0 and missing:
                    text += " · o prazo chegou"
                elif not missing:
                    text += " · meta alcançada!"
            self.project_goal.setText(text)
            self.project_bar.setMaximum(goal)
            self.project_bar.setValue(min(goal, ov["words"]))
            self.project_bar.show()
        else:
            self.project_goal.setText("Defina metas diárias e do projeto no painel à direita.")
            self.project_bar.hide()
        clear_layout(self.recent)
        items = p.recently_edited(7)
        if not items:
            lab = QLabel("Nada editado ainda.")
            lab.setProperty("role", "hint")
            self.recent.addWidget(lab)
        for it in items:
            row = ItemRow(it["icon"], it["title"], f"{it['subtitle']} · {human_datetime(it['updated_at'])}")
            row.clicked.connect(lambda t=it["type"], i=it["id"]: self.ws.open((t, i)))
            self.recent.addWidget(row)
        clear_layout(self.books)
        for b in p.manuscript.books():
            words = p.manuscript.subtree_words(b["id"])
            row = ItemRow("book", b["title"], plural(words, "palavra"))
            row.clicked.connect(lambda i=b["id"]: self.ws.open(("node", i)))
            self.books.addWidget(row)
        add = button("Novo livro", "link")
        add.clicked.connect(lambda: self.ws.create_kind("book"))
        self.books.addWidget(add)

    def _save_name(self) -> None:
        t = self.name.text().strip()
        if t and t != self.p.name:
            self.p.update_info(name=t)
            self.ws.main.update_title()

    def _save_genre(self) -> None:
        g = self.genre.currentText().strip()
        if g != self.p.get_meta("genre"):
            self.p.update_info(genre=g)

    def _choose_cover(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Escolher capa", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if not path:
            return
        try:
            mid, _new = self.p.media.import_file(path, category="Capas", title="Capa do projeto")
        except OSError as exc:
            self.ws.bottom.show_message(f"Não foi possível importar a imagem: {exc}")
            return
        self.p.update_info(cover_id=mid)
        self.refresh()

    def _choose_ident(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Imagem de identificação", "",
                                              "Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if not path:
            return
        mid, _new = self.p.media.import_file(path, category="Capas", title="Imagem do projeto")
        self.p.update_info(image_id=mid)
        self.refresh()

    def _quick(self, kind: str) -> None:
        if kind == "chapter":
            self.ws.create_kind("chapter")
        elif kind == "note":
            self.ws.create_kind("note")
        elif kind == "event":
            self.ws.create_kind("event")
        elif kind == "char":
            cat = self.p.encyclopedia.category_by_key("characters")
            panel = self.ws.show_panel("encyclopedia")
            panel.new_entry(cat["id"] if cat else None)

    def commit(self) -> None:
        self.desc.flush()

    def on_project_event(self, topic: str, data: dict) -> None:
        if self.ws.current_view() is self and topic in ("project", "tree", "content", "entries", "notes",
                                                        "timeline", "settings", "media"):
            self._timer.start()
