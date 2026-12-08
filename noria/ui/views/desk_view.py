"""Escrivaninha: o ponto de partida para escrever — continuar, escrita livre, recentes e textos livres."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ...core.manuscript import KIND_ICONS, KIND_LABELS
from ...core.text import human_datetime, plural
from ...services import desk
from ..inspector.boxes import ItemRow
from ..widgets import button, card, clear_layout, section_label


class DeskView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "center")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        host = QWidget()
        host.setProperty("panel", "center")
        scroll.setWidget(host)
        self.lay = QVBoxLayout(host)
        self.lay.setContentsMargins(36, 28, 36, 28)
        self.lay.setSpacing(14)

    def load(self, ref, **_kw) -> None:
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.lay)
        inbox = desk.is_inbox(self.p)
        title = QLabel("Caixa de entrada" if inbox else "Escrivaninha")
        title.setProperty("role", "h1")
        self.lay.addWidget(title)
        sub = QLabel("Textos livres escritos sem escolher um projeto. Quando quiser, use “Organizar” para "
                     "levar um texto a um livro, a outro projeto ou dividi-lo em capítulos."
                     if inbox else self.p.name)
        sub.setProperty("role", "muted")
        sub.setWordWrap(True)
        self.lay.addWidget(sub)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        last = desk.last_document(self.p)
        if last:
            node = self.p.manuscript.get(last)
            b = button(f"Continuar: {node['title']}" if node else "Continuar", "primary", "pen-line",
                       lambda: self.ws.open(("node", last)))
            b.setMinimumHeight(36)
            actions.addWidget(b)
        b = button("Escrita livre", None, "feather", self.ws.main.free_write,
                   "Um texto novo, sem escolher livro ou capítulo (Ctrl+Alt+L)")
        b.setMinimumHeight(36)
        actions.addWidget(b)
        if not inbox:
            b = button("Novo capítulo", None, "file-plus", lambda: self.ws.create_kind("chapter"),
                       "Logo depois do capítulo atual (Ctrl+N)")
            b.setMinimumHeight(36)
            actions.addWidget(b)
        b = button("Nova história", "ghost", "book", self.ws.main.new_story)
        actions.addWidget(b)
        actions.addStretch(1)
        self.lay.addLayout(actions)

        cols = QHBoxLayout()
        cols.setSpacing(16)
        free = desk.free_texts(self.p)
        box = card()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.addWidget(section_label("Textos livres" + (f" · {len(free)}" if free else "")))
        if not free:
            hint = QLabel("Nenhum texto livre. “Escrita livre” abre uma página em branco que salva sozinha.")
            hint.setProperty("role", "hint")
            hint.setWordWrap(True)
            bl.addWidget(hint)
        for it in free[:12]:
            row = QHBoxLayout()
            r = ItemRow("feather", it["title"], f"{plural(it['words'], 'palavra')} · "
                                                f"{human_datetime(it['updated_at'].replace('T', ' '))}")
            r.clicked.connect(lambda nid=it["id"]: self.ws.open(("node", nid)))
            row.addWidget(r, 1)
            org = button("Organizar", "link", slot=lambda _=False, nid=it["id"]: self.ws.main.organize(nid))
            row.addWidget(org, 0, Qt.AlignmentFlag.AlignTop)
            bl.addLayout(row)
        bl.addStretch(1)
        cols.addWidget(box, 1)

        if not inbox:
            box2 = card()
            b2 = QVBoxLayout(box2)
            b2.setContentsMargins(14, 12, 14, 12)
            b2.addWidget(section_label("Editados recentemente"))
            recent = [r for r in self.p.recently_edited(12) if r["type"] == "node"][:8]
            if not recent:
                hint = QLabel("Nada editado ainda.")
                hint.setProperty("role", "hint")
                b2.addWidget(hint)
            for r in recent:
                node = self.p.manuscript.get(r["id"]) or {}
                row = ItemRow(KIND_ICONS.get(node.get("kind", ""), r["icon"]), r["title"],
                              f"{KIND_LABELS.get(node.get('kind', ''), r['subtitle'])} · "
                              f"{human_datetime(r['updated_at'].replace('T', ' '))}")
                row.clicked.connect(lambda nid=r["id"]: self.ws.open(("node", nid)))
                b2.addWidget(row)
            b2.addStretch(1)
            cols.addWidget(box2, 1)
        self.lay.addLayout(cols)
        tip = QLabel("Dica: F5 abre o modo leitura do texto aberto · F11 escreve em tela cheia · "
                     "Ctrl+K vai para qualquer item.")
        tip.setProperty("role", "hint")
        tip.setWordWrap(True)
        self.lay.addWidget(tip)
        self.lay.addStretch(1)

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("tree", "trash") and self.isVisible():
            self.refresh()
