"""Vista de livros, partes e pastas: dados, estatísticas e quadro de cartões do conteúdo."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QProgressBar, QScrollArea,
                               QToolButton, QVBoxLayout, QWidget)

from ...core.manuscript import ALLOWED_CHILDREN, KIND_ICONS, KIND_LABELS, NEW_LABELS
from ...core.text import format_int, plural
from .. import icons
from ..widgets import AutoTextEdit, ElidedLabel, IconButton, button, chip, section_label
from ..widgets.cardboard import CardBoard

ADD_LABELS = {"book": "Novo capítulo", "part": "Novo capítulo", "folder": "Novo rascunho"}


class ContainerView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.node_id: int | None = None
        self.kind = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header = QWidget()
        header.setObjectName("Header")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(12, 5, 8, 5)
        b = IconButton("arrow-left", "Voltar (Alt+←)")
        b.clicked.connect(ws.back)
        hl.addWidget(b)
        b = IconButton("arrow-right", "Avançar (Alt+→)")
        b.clicked.connect(ws.forward)
        hl.addWidget(b)
        self.crumbs = ElidedLabel()
        self.crumbs.setProperty("role", "muted")
        hl.addWidget(self.crumbs, 1)
        self.export_btn = button("Exportar…", "ghost", "file-down", tooltip="Exportar este item")
        self.export_btn.clicked.connect(lambda: ws.main.export_dialog(("node", self.node_id)))
        hl.addWidget(self.export_btn)
        outer.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(scroll, 1)
        body = QWidget()
        body.setProperty("panel", "center")
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(36, 24, 36, 24)
        lay.setSpacing(10)

        top = QHBoxLayout()
        self.kind_chip = chip("")
        top.addWidget(self.kind_chip)
        top.addStretch(1)
        lay.addLayout(top)
        self.title = QLineEdit()
        self.title.setProperty("kind", "title")
        self.title.setPlaceholderText("Título")
        self.title.editingFinished.connect(self._save_title)
        lay.addWidget(self.title)

        self.book_form = QWidget()
        bf = QFormLayout(self.book_form)
        bf.setContentsMargins(0, 0, 0, 0)
        bf.setHorizontalSpacing(12)
        self.subtitle = QLineEdit()
        self.subtitle.setPlaceholderText("Subtítulo (opcional)")
        self.subtitle.editingFinished.connect(lambda: self._save_prop("subtitle", self.subtitle.text()))
        self.author = QLineEdit()
        self.author.setPlaceholderText("Nome do autor (usado na exportação)")
        self.author.editingFinished.connect(lambda: self._save_prop("author", self.author.text()))
        self.series = QLineEdit()
        self.series.setPlaceholderText("Ex.: Volume 1 da série …")
        self.series.editingFinished.connect(lambda: self._save_prop("series", self.series.text()))
        bf.addRow("Subtítulo", self.subtitle)
        bf.addRow("Autor", self.author)
        bf.addRow("Série", self.series)
        lay.addWidget(self.book_form)

        stats = QHBoxLayout()
        stats.setSpacing(28)
        self.stat_words = self._stat(stats, "palavras")
        self.stat_ch = self._stat(stats, "capítulos")
        self.stat_sc = self._stat(stats, "cenas")
        goal_box = QVBoxLayout()
        self.goal_label = QLabel("")
        self.goal_label.setProperty("role", "muted")
        self.goal_bar = QProgressBar()
        self.goal_bar.setTextVisible(False)
        self.goal_bar.setFixedWidth(180)
        self.goal_label.setWordWrap(True)  # em área estreita quebra a linha em vez de criar rolagem lateral
        goal_box.addWidget(self.goal_label)
        goal_box.addWidget(self.goal_bar)
        stats.addLayout(goal_box, 1)
        lay.addSpacing(6)
        lay.addLayout(stats)
        lay.addSpacing(8)

        lay.addWidget(section_label("Sinopse"))
        self.synopsis = AutoTextEdit("Resumo do livro, da parte ou da pasta…", min_lines=3)
        self.synopsis.committed.connect(lambda t: self.p.manuscript.update(self.node_id, synopsis=t))
        lay.addWidget(self.synopsis)

        row = QHBoxLayout()
        self.content_label = section_label("Conteúdo")
        row.addWidget(self.content_label)
        row.addStretch(1)
        self.add_btn = QToolButton()
        self.add_btn.setProperty("kind", "text")
        self.add_btn.setText("Adicionar")
        self.add_btn.setIcon(icons.icon("plus"))
        self.add_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.add_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_menu = QMenu(self.add_btn)
        self.add_btn.setMenu(self.add_menu)
        row.addWidget(self.add_btn)
        lay.addSpacing(6)
        lay.addLayout(row)
        self.board = CardBoard()
        self.board.setMinimumHeight(330)
        self.board.openRequested.connect(lambda nid: ws.open(("node", nid)))
        self.board.addRequested.connect(self._add_default)
        self.board.reordered.connect(lambda ids: self.p.manuscript.reorder(self.node_id, ids))
        self.board.trashRequested.connect(lambda nid: ws.trash_ref(("node", nid)))
        self.board.selected.connect(lambda nid: ws.inspector.show_for(("node", nid)))
        lay.addWidget(self.board, 1)

    def _stat(self, layout, label: str) -> QLabel:
        box = QVBoxLayout()
        box.setSpacing(0)
        v = QLabel("0")
        v.setProperty("role", "stat")
        lab = QLabel(label)
        lab.setProperty("role", "muted")
        box.addWidget(v)
        box.addWidget(lab)
        layout.addLayout(box)
        v._caption = lab  # type: ignore[attr-defined]
        return v

    def load(self, ref, **_kw) -> None:
        node = self.p.manuscript.get(ref[1])
        if not node:
            return
        self.node_id = node["id"]
        self.kind = node["kind"]
        self.kind_chip.setText(KIND_LABELS[self.kind].upper())
        self.title.setText(node["title"])
        self.book_form.setVisible(self.kind == "book")
        props = node["props"]
        self.subtitle.setText(props.get("subtitle", ""))
        self.author.setText(props.get("author", "") or self.p.setting("author", ""))
        self.series.setText(props.get("series", ""))
        self.synopsis.set_value(node["synopsis"])
        self.export_btn.setVisible(self.kind in ("book", "part"))
        self.add_menu.clear()
        allowed = ALLOWED_CHILDREN.get(self.kind, set())
        order = ["part", "chapter", "folder", "draft", "text"]
        for k in order:
            if k in allowed:
                self.add_menu.addAction(icons.icon(KIND_ICONS[k]), NEW_LABELS[k],
                                        lambda _=False, kk=k: self._add(kk))
        self.refresh()

    def refresh(self) -> None:
        if self.node_id is None:
            return
        node = self.p.manuscript.get(self.node_id)
        if not node:
            return
        m = self.p.manuscript
        parts = [a["title"] for a in m.ancestors(self.node_id)]
        section = "Rascunhos e textos" if node["section"] == "drafts" else "Manuscrito"
        self.crumbs.setText("  ›  ".join([section] + parts + [node["title"]]))
        tree = None
        for root in m.tree(node["section"]):
            tree = self._find(root, self.node_id)
            if tree:
                break
        words = tree.total_words if tree else 0
        flat = []

        def walk(n):
            for c in n.children:
                flat.append(c)
                walk(c)

        if tree:
            walk(tree)
        chapters = sum(1 for n in flat if n.kind == "chapter")
        scenes = sum(1 for n in flat if n.kind == "scene")
        self.stat_words.setText(format_int(words))
        if self.kind == "folder":
            self.stat_ch.setText(format_int(sum(1 for n in flat if n.kind in ("draft", "text"))))
            self.stat_ch._caption.setText("textos")  # type: ignore[attr-defined]
            self.stat_sc.setText(format_int(sum(1 for n in flat if n.kind == "folder")))
            self.stat_sc._caption.setText("pastas")  # type: ignore[attr-defined]
        else:
            self.stat_ch.setText(format_int(chapters))
            self.stat_ch._caption.setText("capítulos")  # type: ignore[attr-defined]
            self.stat_sc.setText(format_int(scenes))
            self.stat_sc._caption.setText("cenas")  # type: ignore[attr-defined]
        goal = int(node["word_goal"] or 0)
        if goal:
            self.goal_label.setText(f"Meta: {format_int(words)} de {format_int(goal)} palavras "
                                    f"({min(100, round(words * 100 / goal))}%)")
            self.goal_bar.setMaximum(goal)
            self.goal_bar.setValue(min(goal, words))
            self.goal_bar.show()
        else:
            self.goal_label.setText("Sem meta de palavras (defina no painel à direita)")
            self.goal_bar.hide()
        infos = []
        for c in (tree.children if tree else []):
            infos.append({"id": c.id, "title": c.title, "kind": c.kind, "synopsis": c.synopsis,
                          "words": c.total_words, "status": c.status, "label_color": c.label_color})
        self.content_label.setText(f"CONTEÚDO · {plural(len(infos), 'item', 'itens')}")
        self.board.set_items(infos, ADD_LABELS.get(self.kind))

    @staticmethod
    def _find(node, nid):
        if node.id == nid:
            return node
        for c in node.children:
            r = ContainerView._find(c, nid)
            if r:
                return r
        return None

    def _add_default(self) -> None:
        self._add({"book": "chapter", "part": "chapter", "folder": "draft"}.get(self.kind, "chapter"))

    def _add(self, kind: str) -> None:
        if self.node_id is None:
            return
        try:
            nid = self.p.manuscript.create(kind, self.node_id)
        except ValueError:
            return
        if kind in ("part", "folder"):
            self.refresh()
            self.ws.inspector.show_for(("node", nid))
        else:
            self.ws.open(("node", nid))

    def _save_title(self) -> None:
        if self.node_id is None:
            return
        t = self.title.text().strip()
        node = self.p.manuscript.get(self.node_id)
        if node and t and t != node["title"]:
            self.p.manuscript.update(self.node_id, title=t)

    def _save_prop(self, key: str, value: str) -> None:
        if self.node_id is None:
            return
        node = self.p.manuscript.get(self.node_id)
        if node and node["props"].get(key, "") != value:
            self.p.manuscript.set_prop(self.node_id, key, value)

    def commit(self) -> None:
        if self.node_id is None:
            return
        self.synopsis.flush()
        if self.title.hasFocus():
            self._save_title()

    def on_project_event(self, topic: str, data: dict) -> None:
        if self.node_id is None or self.ws.current_view() is not self:
            return
        if topic in ("tree", "content") or (topic == "node"):
            if topic == "node" and data.get("id") == self.node_id:
                node = self.p.manuscript.get(self.node_id)
                if node and not self.title.hasFocus():
                    self.title.setText(node["title"])
                if node and not self.synopsis.hasFocus():
                    self.synopsis.set_value(node["synopsis"])
            QTimer.singleShot(0, self, self.refresh)
