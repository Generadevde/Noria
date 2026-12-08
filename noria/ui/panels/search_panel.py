"""Pesquisa global em todo o projeto."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QToolButton, QVBoxLayout, QWidget)

from ...core.search import KIND_GROUP_LABELS
from ...core.text import plural
from .. import icons
from ..theme import theme
from ..widgets import PanelHeader, SearchField

ROLE = Qt.ItemDataRole.UserRole


def _mark(text: str, spans: list[tuple[int, int]]) -> str:
    out, last = [], 0
    for a, b in sorted(spans):
        if a < last:
            continue
        out.append(escape(text[last:a]))
        out.append(f"<b style='color:{theme['accent']}'>" + escape(text[a:b]) + "</b>")
        last = b
    out.append(escape(text[last:]))
    return "".join(out)


class ResultWidget(QWidget):
    def __init__(self, icon_name: str, color: str | None, title: str, title_hl, sub: str, snippet: str, hl) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 5, 6, 5)
        lay.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icons.render(icon_name, 15, color or theme["muted"], None, self.devicePixelRatioF()))
        ic.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel(_mark(title, title_hl))
        t.setTextFormat(Qt.TextFormat.RichText)
        t.setWordWrap(True)
        col.addWidget(t)
        s = QLabel(sub)
        s.setProperty("role", "hint")
        col.addWidget(s)
        if snippet:
            sn = QLabel(_mark(snippet, hl))
            sn.setTextFormat(Qt.TextFormat.RichText)
            sn.setWordWrap(True)
            sn.setStyleSheet(f"color: {theme['text2']}; font-size: {8.5 * theme.scale():.1f}pt;")
            col.addWidget(sn)
        col.addStretch(1)
        lay.addLayout(col, 1)


class SearchPanel(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "side")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(PanelHeader("Pesquisa"))
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(10, 0, 10, 6)
        bl.setSpacing(6)
        self.field = SearchField("Pesquisar em todo o projeto…")
        self.field.textChanged.connect(lambda _t: self._timer.start())
        self.field.returnPressed.connect(self.run)
        bl.addWidget(self.field)
        self.chips: dict[str, QToolButton] = {}
        rows = [(("all", "Tudo"), ("node", "Textos"), ("entry", "Fichas")),
                (("note", "Notas"), ("event", "Eventos"), ("media", "Imagens"))]
        for row_items in rows:
            chips = QHBoxLayout()
            chips.setSpacing(4)
            for key, label in row_items:
                b = QToolButton()
                b.setText(label)
                b.setProperty("kind", "chip")
                b.setCheckable(True)
                b.setChecked(key == "all")
                b.clicked.connect(lambda _=False, k=key: self._chip(k))
                chips.addWidget(b)
                self.chips[key] = b
            chips.addStretch(1)
            bl.addLayout(chips)
        tip = QLabel("Ignora acentos e maiúsculas.\nUse aspas para frase exata.")
        tip.setProperty("role", "hint")
        bl.addWidget(tip)
        lay.addWidget(box)
        self.count = QLabel("")
        self.count.setProperty("role", "muted")
        self.count.setContentsMargins(14, 2, 10, 4)
        lay.addWidget(self.count)
        self.list = QListWidget()
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.itemClicked.connect(self._open)
        self.list.itemActivated.connect(self._open)
        lay.addWidget(self.list, 1)
        self._timer = QTimer(self, singleShot=True, interval=250)
        self._timer.timeout.connect(self.run)
        theme.changed.connect(self._retheme)

    def _retheme(self) -> None:
        if self.field.text().strip():
            self._timer.start()

    def _chip(self, key: str) -> None:
        if key == "all":
            for k, b in self.chips.items():
                b.setChecked(k == "all")
        else:
            self.chips["all"].setChecked(False)
            if not any(b.isChecked() for k, b in self.chips.items() if k != "all"):
                self.chips["all"].setChecked(True)
        self.run()

    def focus_search(self, text: str = "") -> None:
        if text:
            self.field.setText(text)
        self.field.setFocus()
        self.field.selectAll()

    def run(self) -> None:
        self._timer.stop()
        q = self.field.text().strip()
        self.list.clear()
        if not q:
            self.count.setText("")
            return
        kinds = None if self.chips["all"].isChecked() else {k for k, b in self.chips.items() if b.isChecked()}
        results = self.p.search.search(q, kinds)
        self.count.setText(plural(len(results), "resultado") if results else "Nada encontrado.")
        last_kind = None
        for r in results:
            if r.kind != last_kind:
                last_kind = r.kind
                head = QListWidgetItem(KIND_GROUP_LABELS.get(r.kind, r.kind).upper())
                head.setFlags(Qt.ItemFlag.NoItemFlags)
                f = head.font()
                f.setPointSizeF(max(7.5, f.pointSizeF() - 2))
                head.setFont(f)
                head.setForeground(theme.color("muted"))
                self.list.addItem(head)
            info = self.p.item_info(r.kind, r.ref_id) or {"icon": "file", "subtitle": ""}
            it = QListWidgetItem()
            it.setData(ROLE, (r.kind, r.ref_id, q))
            w = ResultWidget(info["icon"], info.get("color"), r.title, r.title_highlights,
                             info.get("subtitle", "") + (f" · {r.matches} ocorrência(s)" if r.matches > 1 else ""),
                             r.snippet if r.highlights or r.kind != "media" else "", r.highlights)
            width = max(160, self.list.viewport().width() - 8)
            w.setFixedWidth(width)
            h = w.heightForWidth(width) if w.hasHeightForWidth() else w.sizeHint().height()
            it.setSizeHint(QSize(width, max(h, w.sizeHint().height()) + 4))
            self.list.addItem(it)
            self.list.setItemWidget(it, w)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if self.field.text().strip():
            self._timer.start()

    def _open(self, item: QListWidgetItem) -> None:
        data = item.data(ROLE)
        if not data:
            return
        kind, rid, q = data
        if kind == "node":
            terms = q.strip('"')
            self.ws.open(("node", rid), focus_text=terms.split()[0] if not q.startswith('"') else terms)
        elif kind == "event":
            self.ws.open(("event", rid))
        elif kind == "media":
            self.ws.open(("media", rid))
            self.ws.inspector.show_for(("media", rid))
        else:
            self.ws.open((kind, rid))

    def select_ref(self, ref, **_kw) -> None:
        pass

    def on_project_event(self, topic: str, data: dict) -> None:
        pass
