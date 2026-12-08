"""Publicações: obras, fila de lançamentos, edições, erratas e leitura das edições congeladas."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ...core.text import format_int, human_datetime
from ...services import community_link as cl
from ...services import publication as pub
from ..widgets import ElidedLabel, IconButton, ask_text, button, confirm, info
from .reader_view import ReaderWidget

ROLE = Qt.ItemDataRole.UserRole


class PublicationsView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "center")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 16)
        lay.setSpacing(10)
        top = QHBoxLayout()
        t = QLabel("Publicações")
        t.setProperty("role", "h1")
        top.addWidget(t)
        top.addStretch(1)
        top.addWidget(button("Nova obra…", "ghost", "plus", self._new_work))
        lay.addLayout(top)
        hint = QLabel("Edições locais e simuladas: nada sai deste computador. Cada edição publicada fica congelada; "
                      "o rascunho continua livre para você mexer.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.community = QLabel("")
        self.community.setWordWrap(True)
        crow = QHBoxLayout()
        crow.addWidget(self.community, 1)
        self.community_btn = button("", "ghost", "users", self._toggle_community)
        crow.addWidget(self.community_btn)
        lay.addLayout(crow)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Obra / publicação", "Tipo", "Situação", "Edição", "Palavras", "Data"])
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, 6):
            h.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemSelectionChanged.connect(self._sync_buttons)
        self.tree.itemDoubleClicked.connect(lambda *_: self._read())
        lay.addWidget(self.tree, 1)
        acts = QHBoxLayout()
        acts.setSpacing(6)
        self.btns = {}
        for key, label, icon_name, slot in (
                ("read", "Ler edição", "book-open", self._read),
                ("publish", "Publicar", "file-up", self._publish_queued),
                ("edition", "Nova edição…", "refresh-cw", self._new_edition),
                ("up", "", "chevron-up", lambda: self._move(-1)),
                ("down", "", "chevron-down", lambda: self._move(1)),
                ("archive", "Arquivar", "archive", lambda: self._status("arquivada")),
                ("withdraw", "Retirar de circulação", "eye-off", lambda: self._status("retirada")),
                ("restore", "Voltar a circular", "eye", lambda: self._status("publicada")),
                ("cancel", "Cancelar", "x", lambda: self._status("cancelada")),
                ("source", "Abrir o rascunho", "pen-line", self._open_source)):
            b = button(label, "ghost", icon_name, slot)
            if not label:
                b.setToolTip("Mover na fila" if key in ("up", "down") else "")
            self.btns[key] = b
            acts.addWidget(b)
        acts.addStretch(1)
        lay.addLayout(acts)
        self.empty = QLabel("Nada publicado ainda. Abra um capítulo, cena ou rascunho e use “Publicar…” no topo do "
                            "texto (ou o menu do botão direito no manuscrito).")
        self.empty.setProperty("role", "muted")
        self.empty.setWordWrap(True)
        lay.addWidget(self.empty)

    def load(self, ref, **_kw) -> None:
        self.refresh()

    def refresh(self) -> None:
        sel = self._selected()
        self.tree.clear()
        on = cl.project_enabled(self.p)
        pending = len(pub.pending_outbox(self.p))
        if on:
            self.community.setText("<b>Comunidade simulada:</b> este projeto participa. Os leitores fictícios só "
                                   "enxergam as edições publicadas." + (f" {pending} entrega(s) pendente(s)."
                                                                         if pending else ""))
            self.community_btn.setText("Sair da comunidade")
        else:
            self.community.setText("<b>Comunidade simulada:</b> desligada para este projeto. Publicar funciona "
                                   "igual; ninguém (fictício) lê até você ativar.")
            self.community_btn.setText("Participar da comunidade…")
        works = pub.works(self.p, include_archived=True)
        self.empty.setVisible(not works)
        for w in works:
            top = QTreeWidgetItem([w["title"], "Obra", "arquivada" if w["archived_at"] else "", "", "", ""])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            top.setData(0, ROLE, ("work", w["id"]))
            self.tree.addTopLevelItem(top)
            n = 0
            for it in pub.items(self.p, w["id"]):
                if it["status"] == "cancelada":
                    continue
                n += 1
                v = pub.version(self.p, it["current_version"]) if it["current_version"] else None
                row = QTreeWidgetItem([f"{n}. {it['title']}", pub.KINDS.get(it["kind"], it["kind"]),
                                       pub.STATUS_LABELS.get(it["status"], it["status"]),
                                       f"{v['number']}ª · {pub.CHANGE_LABELS.get(v['change'], '')}" if v else "—",
                                       format_int(v["words"]) if v else "",
                                       human_datetime((it["published_at"] or it["created_at"]).replace("T", " "))])
                row.setData(0, ROLE, ("item", it["id"]))
                top.addChild(row)
                if sel == ("item", it["id"]):
                    self.tree.setCurrentItem(row)
            top.setExpanded(True)
        self._sync_buttons()

    def _selected(self):
        it = self.tree.currentItem()
        return it.data(0, ROLE) if it else None

    def _item(self):
        s = self._selected()
        return pub.item(self.p, s[1]) if s and s[0] == "item" else None

    def _sync_buttons(self) -> None:
        it = self._item()
        st = it["status"] if it else ""
        vis = {"read": bool(it and it["current_version"]), "publish": st == "preparada",
               "edition": st in ("publicada", "arquivada", "retirada"), "up": st == "preparada",
               "down": st == "preparada", "archive": st == "publicada", "withdraw": st in ("publicada", "arquivada"),
               "restore": st in ("arquivada", "retirada"), "cancel": st == "preparada", "source": bool(it)}
        for k, b in self.btns.items():
            b.setVisible(vis.get(k, False))

    # ---- ações ----------------------------------------------------------------
    def _read(self) -> None:
        it = self._item()
        if it and it["current_version"]:
            self.ws.open(("edition", it["current_version"]))

    def _open_source(self) -> None:
        it = self._item()
        nid = (it or {}).get("source", {}).get("node")
        if nid and self.p.manuscript.get(nid) and self.p.manuscript.is_active(nid):
            self.ws.open(("node", nid))
        else:
            info(self, "Rascunho", "O texto de origem não está mais no manuscrito (talvez na lixeira). As edições "
                                   "publicadas continuam intactas.")

    def _publish_queued(self) -> None:
        it = self._item()
        if it:
            self.ws.prepare_publication(None, item_id=it["id"])

    def _new_edition(self) -> None:
        it = self._item()
        if it:
            self.ws.prepare_publication(None, item_id=it["id"])

    def _status(self, status: str) -> None:
        it = self._item()
        if not it:
            return
        texts = {"arquivada": "Arquivar mantém tudo (edições, comentários e memórias dos leitores) e para de "
                              "destacar a publicação.",
                 "retirada": "Retirar de circulação impede que novos leitores comecem a ler. Quem já leu continua "
                             "lembrando — memórias não são apagadas automaticamente. O manuscrito não muda.",
                 "publicada": "A publicação volta a circular.",
                 "cancelada": "O item sai da fila. Nada foi publicado e o manuscrito não muda."}
        if not confirm(self, pub.STATUS_LABELS[status], texts[status], "Confirmar"):
            return
        try:
            pub.set_status(self.p, it["id"], status)
        except ValueError as exc:
            info(self, "Não foi possível", str(exc).capitalize() + ".")
        self.ws.sync_community()
        self.refresh()

    def _move(self, delta: int) -> None:
        it = self._item()
        if not it:
            return
        queue = [i["id"] for i in pub.items(self.p, it["work_id"], ("preparada",))]
        i = queue.index(it["id"])
        j = max(0, min(len(queue) - 1, i + delta))
        queue[i], queue[j] = queue[j], queue[i]
        pub.reorder_queue(self.p, it["work_id"], queue)
        self.refresh()

    def _new_work(self) -> None:
        name = ask_text(self, "Nova obra", "Nome da obra (por exemplo, uma coletânea de contos):")
        if name:
            pub.create_work(self.p, name)
            self.refresh()

    def _toggle_community(self) -> None:
        on = cl.project_enabled(self.p)
        if on:
            if confirm(self, "Sair da comunidade", "Novas publicações deste projeto deixam de chegar aos leitores "
                                                   "fictícios. O que já foi publicado continua lá.", "Sair"):
                cl.set_project_enabled(self.p, False)
        else:
            if not confirm(self, "Participar da comunidade simulada",
                           "A comunidade é uma simulação local: leitores fictícios, sem pessoas reais e sem internet. "
                           f"Ela fica num arquivo separado ({cl.community_path(self.ws.config)}) e só recebe as "
                           "edições que você publicar — nunca rascunhos, notas ou fichas.\n\nAtivar para este projeto?",
                           "Ativar"):
                return
            cl.set_project_enabled(self.p, True)
            self.ws.sync_community()
        self.ws.refresh_environments()
        self.refresh()

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("publications", "settings") and self.isVisible():
            self.refresh()


class EditionView(QWidget):
    """Leitura de uma edição publicada (congelada), com troca entre edições."""

    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.version_id: int | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QWidget()
        head.setObjectName("Header")
        head.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(12, 5, 8, 5)
        b = IconButton("arrow-left", "Voltar (Alt+←)")
        b.clicked.connect(ws.back)
        hl.addWidget(b)
        self.crumbs = ElidedLabel()
        self.crumbs.setProperty("role", "muted")
        hl.addWidget(self.crumbs, 1)
        self.editions = QComboBox()
        self.editions.currentIndexChanged.connect(self._switch)
        hl.addWidget(self.editions)
        lay.addWidget(head)
        self.reader = ReaderWidget(self)
        lay.addWidget(self.reader, 1)

    def load(self, ref, **_kw) -> None:
        vid = int(ref[1])
        v = pub.version(self.p, vid)
        if not v:
            return
        self.version_id = vid
        it = pub.item(self.p, v["item_id"])
        st = self.ws.editor_style()
        self.reader.set_style(st)
        self.reader.set_sections([(vid, v["title"], 1, self._html(vid))])
        self.crumbs.setText(f"Publicações  ›  {it['title']}  ·  {v['number']}ª edição "
                            f"({pub.CHANGE_LABELS.get(v['change'], '')}) · congelada · "
                            f"{human_datetime(v['created_at'].replace('T', ' '))}")
        self.editions.blockSignals(True)
        self.editions.clear()
        for e in pub.versions(self.p, v["item_id"]):
            self.editions.addItem(f"Edição {e['number']} · {pub.CHANGE_LABELS.get(e['change'], '')}", e["id"])
        self.editions.setCurrentIndex(max(0, self.editions.findData(vid)))
        self.editions.blockSignals(False)

    def _html(self, vid: int) -> str:
        from ..dialogs.prepare_publication import blocks_html
        return blocks_html(pub.version_blocks(self.p, vid))

    def _switch(self, _i: int) -> None:
        vid = self.editions.currentData()
        if vid and vid != self.version_id:
            self.ws.open(("edition", vid))
