"""Vista da cronologia: linhas temporais em colunas, eras como faixas, acontecimentos como cartões."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMenu, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout,
                               QWidget)

from ...core.text import format_int, plural
from ...core.timeline import format_date, sort_key
from .. import icons
from ..theme import theme
from ..widgets import EmptyState, button, confirm
from .entry_view import _header

AXIS_W = 118
HEAD_H = 40
CARD_H = 74
GAP = 10
ERA_H = 30
MIN_COL = 210


@dataclass
class Card:
    rect: QRectF
    event: dict
    color: QColor
    names: str


class TimelineCanvas(QWidget):
    eventClicked = Signal(int)
    eventDoubleClicked = Signal(int)
    eventMenu = Signal(int, QPoint)
    emptyDoubleClicked = Signal(int, int)  # timeline_id, ano

    def __init__(self, view: "TimelineView") -> None:
        super().__init__()
        self.view = view
        self.setMouseTracking(True)
        self.timelines: list[dict] = []
        self.events: list[dict] = []
        self.eras: list[dict] = []
        self.cards: list[Card] = []
        self.rows: list[tuple] = []
        self.hover: int | None = None
        self.selected: int | None = None
        self.col_w = MIN_COL
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.names: dict[int, str] = {}

    def set_data(self, timelines, events, eras, names) -> None:
        self.timelines = timelines
        self.events = events
        self.eras = eras
        self.names = names
        self.layout_cards()

    def layout_cards(self) -> None:
        self.cards = []
        self.rows = []
        n = max(1, len(self.timelines))
        avail = (self.parentWidget().width() if self.parentWidget() else 900) - AXIS_W - 16
        self.col_w = max(MIN_COL, avail / n)
        col_of = {t["id"]: i for i, t in enumerate(self.timelines)}
        color_of = {t["id"]: QColor(t["color"] or theme["accent"]) for t in self.timelines}
        groups: list[tuple[tuple, list[dict]]] = []
        for ev in self.events:
            key = (ev["year"], ev.get("month") or 0, ev.get("day") or 0)
            if groups and groups[-1][0] == key:
                groups[-1][1].append(ev)
            else:
                groups.append((key, [ev]))
        y = HEAD_H + 12
        current_era = None
        for key, evs in groups:
            era = self._era_for(key[0])
            if era is not None and (current_era is None or era["id"] != current_era["id"]):
                self.rows.append(("era", y, era))
                y += ERA_H + 6
            current_era = era
            per_col: dict[int, int] = {}
            row_top = y
            for ev in evs:
                c = col_of.get(ev["timeline_id"])
                if c is None:
                    continue
                k = per_col.get(c, 0)
                per_col[c] = k + 1
                x = AXIS_W + c * self.col_w + 10
                r = QRectF(x, row_top + k * (CARD_H + 6), self.col_w - 20, CARD_H)
                col = QColor(ev["color"]) if ev.get("color") else color_of.get(ev["timeline_id"], QColor(theme["accent"]))
                self.cards.append(Card(r, ev, col, self.names.get(ev["id"], "")))
            height = max(per_col.values() or [1]) * (CARD_H + 6) - 6
            self.rows.append(("date", row_top, evs[0], height))
            y = row_top + height + GAP
        total_w = int(AXIS_W + n * self.col_w + 8)
        vp = self.parentWidget()
        vw = vp.width() if vp else total_w
        vh = vp.height() if vp else 400
        self.setFixedSize(max(total_w, vw), int(max(y + 30, vh)))
        self.update()

    def _era_for(self, year: int):
        best = None
        for era in self.eras:
            end = era["end_year"] if era["end_year"] is not None else 10 ** 15
            if era["start_year"] <= year <= end and (best is None or era["start_year"] >= best["start_year"]):
                best = era
        return best

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        vis = self.visibleRegion().boundingRect()
        w = self.width()
        base = QFont(self.font())
        small = QFont(base)
        small.setPointSizeF(base.pointSizeF() - 1)
        # colunas
        for i, t in enumerate(self.timelines):
            x = AXIS_W + i * self.col_w
            if i % 2 == 1:
                p.fillRect(QRectF(x, 0, self.col_w, self.height()), theme.color("bg1"))
            line = QColor(t["color"] or theme["accent"])
            line.setAlphaF(0.35)
            p.setPen(QPen(line, 2))
            p.drawLine(QPointF(x + 10, HEAD_H), QPointF(x + 10, self.height()))
        # eras e datas
        for row in self.rows:
            if row[0] == "era":
                _, y, era = row
                c = QColor(era["color"] or theme["info"])
                band = QColor(c)
                band.setAlphaF(0.13)
                r = QRectF(0, y, w, ERA_H)
                p.fillRect(r, band)
                p.fillRect(QRectF(0, y, 4, ERA_H), c)
                p.setPen(c)
                f = QFont(base)
                f.setWeight(QFont.Weight.DemiBold)
                p.setFont(f)
                end = "…" if era["end_year"] is None else format_int(era["end_year"])
                p.drawText(r.adjusted(14, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter,
                           f"{era['name']}   ·   anos {format_int(era['start_year'])} a {end}")
            else:
                _, y, ev, h = row
                p.setFont(small)
                p.setPen(theme.color("muted"))
                label = format_date(ev["year"], ev.get("month"), ev.get("day"))
                p.drawText(QRectF(10, y + 4, AXIS_W - 18, h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop |
                           Qt.TextFlag.TextWordWrap, label)
                p.setPen(QPen(theme.color("border"), 1, Qt.PenStyle.DotLine))
                p.drawLine(QPointF(AXIS_W - 4, y + 12), QPointF(w, y + 12))
        # cartões
        fm_small = QFontMetrics(small)
        title_font = QFont(base)
        title_font.setWeight(QFont.Weight.DemiBold)
        fm_title = QFontMetrics(title_font)
        for card in self.cards:
            r = card.rect
            if not r.intersects(QRectF(vis)):
                continue
            ev = card.event
            hover = self.hover == ev["id"]
            sel = self.selected == ev["id"]
            path = QPainterPath()
            path.addRoundedRect(r, 8, 8)
            p.fillPath(path, theme.color("bg3"))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(theme.color("accent") if sel else (theme.color("faint") if hover else theme.color("border")),
                          1.6 if sel else 1))
            p.drawPath(path)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(card.color)
            p.drawRoundedRect(QRectF(r.left(), r.top() + 8, 3.5, r.height() - 16), 1.5, 1.5)
            p.setBrush(Qt.BrushStyle.NoBrush)
            x = r.left() + 14
            p.setFont(title_font)
            p.setPen(theme.color("text"))
            p.drawText(QRectF(x, r.top() + 8, r.width() - 22, fm_title.height()), Qt.AlignmentFlag.AlignLeft,
                       fm_title.elidedText(ev["title"], Qt.TextElideMode.ElideRight, int(r.width() - 22)))
            p.setFont(small)
            p.setPen(theme.color("muted"))
            meta = ev["date_label"] or format_date(ev["year"], ev.get("month"), ev.get("day"))
            if ev["category"]:
                meta = f"{ev['category']} · {meta}"
            p.drawText(QRectF(x, r.top() + 10 + fm_title.height(), r.width() - 22, fm_small.height()),
                       Qt.AlignmentFlag.AlignLeft, fm_small.elidedText(meta, Qt.TextElideMode.ElideRight,
                                                                       int(r.width() - 22)))
            if card.names or ev["description"]:
                p.setPen(theme.color("text2"))
                txt = card.names or ev["description"].replace("\n", " ")
                p.drawText(QRectF(x, r.top() + 12 + fm_title.height() + fm_small.height(), r.width() - 22,
                                  fm_small.height()), Qt.AlignmentFlag.AlignLeft,
                           fm_small.elidedText(txt, Qt.TextElideMode.ElideRight, int(r.width() - 22)))
        # cabeçalho fixo
        top = vis.top()
        p.fillRect(QRectF(0, top, w, HEAD_H), theme.color("bg2"))
        p.setPen(theme.color("border"))
        p.drawLine(QPointF(0, top + HEAD_H - 0.5), QPointF(w, top + HEAD_H - 0.5))
        hf = QFont(base)
        hf.setWeight(QFont.Weight.DemiBold)
        p.setFont(hf)
        fm = QFontMetrics(hf)
        for i, t in enumerate(self.timelines):
            x = AXIS_W + i * self.col_w
            c = QColor(t["color"] or theme["accent"])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(x + 14, top + HEAD_H / 2), 4.5, 4.5)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(theme.color("text"))
            label = t["name"] + (f"  ({t['_count']})" if t.get("_count") is not None else "")
            p.drawText(QRectF(x + 26, top, self.col_w - 34, HEAD_H), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(label, Qt.TextElideMode.ElideRight, int(self.col_w - 34)))
        p.setPen(theme.color("muted"))
        p.setFont(small)
        p.drawText(QRectF(10, top, AXIS_W - 18, HEAD_H), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   "Data")

    def _card_at(self, pos: QPointF) -> Card | None:
        for c in self.cards:
            if c.rect.contains(pos):
                return c
        return None

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        c = self._card_at(e.position())
        hid = c.event["id"] if c else None
        if hid != self.hover:
            self.hover = hid
            self.setCursor(Qt.CursorShape.PointingHandCursor if c else Qt.CursorShape.ArrowCursor)
            self.setToolTip(c.event["title"] + ("\n\n" + c.event["description"][:400] if c and c.event["description"]
                                                else "") if c else "")
            self.update()

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.hover = None
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        c = self._card_at(e.position())
        if c is None:
            return
        self.selected = c.event["id"]
        self.update()
        if e.button() == Qt.MouseButton.RightButton:
            self.eventMenu.emit(c.event["id"], e.globalPosition().toPoint())
        else:
            self.eventClicked.emit(c.event["id"])

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        c = self._card_at(e.position())
        if c is not None:
            self.eventDoubleClicked.emit(c.event["id"])
            return
        x = e.position().x()
        if x > AXIS_W and self.timelines:
            col = int((x - AXIS_W) // self.col_w)
            if 0 <= col < len(self.timelines):
                year = 0
                y = e.position().y()
                for row in self.rows:
                    if row[0] == "date" and row[1] <= y:
                        year = row[2]["year"]
                self.emptyDoubleClicked.emit(self.timelines[col]["id"], year)

    def card_rect(self, event_id: int) -> QRectF | None:
        for c in self.cards:
            if c.event["id"] == event_id:
                return c.rect
        return None


class TimelineView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.book_id: int | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        header, self.crumbs, hl = _header(ws, self)
        hl.addWidget(button("Nova era", "ghost", "hourglass", lambda: ws.panel("timeline").new_era()))
        hl.addWidget(button("Exportar…", "ghost", "file-down", lambda: ws.main.export_dialog(("timeline", None))))
        hl.addWidget(button("Novo acontecimento", "primary", "plus", lambda: self.new_event()))
        lay.addWidget(header)
        self.info = QLabel("")
        self.info.setProperty("role", "muted")
        self.info.setContentsMargins(16, 8, 16, 4)
        lay.addWidget(self.info)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(False)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setProperty("panel", "center")
        self.canvas = TimelineCanvas(self)
        self.canvas.eventClicked.connect(lambda i: ws.inspector.show_for(("event", i)))
        self.canvas.eventDoubleClicked.connect(self.edit_event)
        self.canvas.eventMenu.connect(self._menu)
        self.canvas.emptyDoubleClicked.connect(lambda tid, year: self.new_event(timeline_id=tid, year=year))
        self.scroll.setWidget(self.canvas)
        self.scroll.verticalScrollBar().valueChanged.connect(lambda _v: self.canvas.update())
        lay.addWidget(self.scroll, 1)
        self.empty = EmptyState("calendar-range", "Nenhum acontecimento ainda",
                                "Organize a história do seu universo: crie acontecimentos com data, personagens e "
                                "locais. Use várias linhas temporais (universo, cada livro, cada reino) e eras.",
                                "Criar o primeiro acontecimento", lambda: self.new_event())
        lay.addWidget(self.empty, 1)
        self._timer = QTimer(self, singleShot=True, interval=60)
        self._timer.timeout.connect(self.refresh)
        theme.changed.connect(self.canvas.update)

    def load(self, ref, book_id: int | None = None, **_kw) -> None:
        panel = self.ws.panel("timeline")
        if book_id is not None:
            panel.set_book(book_id)
        self.refresh()
        if ref[0] == "event":
            self.canvas.selected = ref[1]
            QTimer.singleShot(0, lambda: self._scroll_to(ref[1]))

    def _scroll_to(self, event_id: int) -> None:
        r = self.canvas.card_rect(event_id)
        if r is not None:
            self.scroll.ensureVisible(int(r.center().x()), int(r.center().y()), 50, 120)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if self.canvas.timelines:
            self.canvas.layout_cards()

    def refresh(self) -> None:
        panel = self.ws.panel("timeline")
        f = panel.filters()
        self.book_id = f["book_id"]
        all_tl = self.p.timeline.timelines()
        visible = [t for t in all_tl if t["visible"]]
        events = self.p.timeline.events([t["id"] for t in visible], f["category"] or None, self.book_id)
        if self.book_id is not None:
            used = {e["timeline_id"] for e in events}
            visible = [t for t in visible if t["id"] in used or t.get("book_id") == self.book_id]
        counts: dict[int, int] = {}
        for ev in events:
            counts[ev["timeline_id"]] = counts.get(ev["timeline_id"], 0) + 1
        for t in visible:
            t["_count"] = counts.get(t["id"], 0)
        eras = self.p.timeline.eras()
        names: dict[int, str] = {}
        for ev in events:
            ids = self.p.timeline.participants(ev["id"]) + self.p.timeline.places(ev["id"])
            ns = []
            for i in ids:
                e = self.p.encyclopedia.get(i)
                if e and not e["trashed_at"]:
                    ns.append(e["name"])
            names[ev["id"]] = ", ".join(ns)
        book = self.p.manuscript.get(self.book_id) if self.book_id else None
        scope = f"Cronologia do livro “{book['title']}”" if book else "Cronologia do universo"
        self.crumbs.setText(f"Cronologia  ›  {'Livro ' + book['title'] if book else 'Universo'}")
        hidden = len(all_tl) - len([t for t in all_tl if t["visible"]])
        self.info.setText(f"{scope} · {plural(len(events), 'acontecimento')} · "
                          f"{plural(len(visible), 'linha temporal', 'linhas temporais')}"
                          + (f" · {hidden} oculta(s)" if hidden else "")
                          + " · duplo clique numa coluna cria um acontecimento")
        has = bool(events) or bool(visible and self.p.timeline.events())
        self.scroll.setVisible(bool(events))
        self.empty.setVisible(not events)
        if not events and self.p.timeline.events():
            self.empty.title.setText("Nada para mostrar com esses filtros")
            self.empty.text.setText("Mude o escopo, a categoria ou marque mais linhas temporais no painel à esquerda.")
        else:
            self.empty.title.setText("Nenhum acontecimento ainda")
        self.canvas.set_data(visible or all_tl[:1], events, eras, names)

    def new_event(self, timeline_id: int | None = None, year: int | None = None) -> None:
        from ..dialogs.timeline_dialogs import EventDialog
        if timeline_id is None and self.book_id is not None:
            for t in self.p.timeline.timelines():
                if t.get("book_id") == self.book_id:
                    timeline_id = t["id"]
                    break
        d = EventDialog(self, self.p, None, timeline_id, year, self.book_id)
        if d.exec() and d.event_id:
            self.refresh()
            self.canvas.selected = d.event_id
            self.ws.inspector.show_for(("event", d.event_id))
            QTimer.singleShot(0, lambda: self._scroll_to(d.event_id))

    def edit_event(self, event_id: int) -> None:
        from ..dialogs.timeline_dialogs import EventDialog
        d = EventDialog(self, self.p, event_id)
        if d.exec():
            self.refresh()
            self.ws.inspector.show_for(("event", event_id))

    def _menu(self, event_id: int, pos: QPoint) -> None:
        m = QMenu(self)
        m.addAction(icons.icon("pencil"), "Editar…", lambda: self.edit_event(event_id))
        m.addAction(icons.icon("copy"), "Duplicar", lambda: self._duplicate(event_id))
        mv = m.addMenu(icons.icon("calendar-range"), "Mover para a linha")
        ev = self.p.timeline.get(event_id)
        for t in self.p.timeline.timelines():
            if ev and t["id"] != ev["timeline_id"]:
                mv.addAction(icons.icon("calendar-range", fixed=t["color"] or None), t["name"],
                             lambda _=False, tid=t["id"]: self.p.timeline.update(event_id, timeline_id=tid))
        m.addSeparator()
        m.addAction(icons.icon("trash-2"), "Mover para a lixeira", lambda: self.ws.trash_ref(("event", event_id)))
        m.exec(pos)

    def _duplicate(self, event_id: int) -> None:
        ev = self.p.timeline.get(event_id)
        if not ev:
            return
        new = self.p.timeline.create(ev["timeline_id"], ev["title"] + " (cópia)", ev["year"], ev["month"], ev["day"],
                                     date_label=ev["date_label"], category=ev["category"], color=ev["color"],
                                     description=ev["description"])
        self.p.timeline.set_participants(new, self.p.timeline.participants(event_id))
        self.p.timeline.set_places(new, self.p.timeline.places(event_id))
        self.p.timeline.set_books(new, self.p.timeline.books(event_id))
        self.refresh()

    def on_project_event(self, topic: str, data: dict) -> None:
        if self.ws.current_view() is self and topic in ("timeline", "event", "entries", "entry", "trash", "relations"):
            self._timer.start()
