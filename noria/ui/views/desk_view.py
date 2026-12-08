"""Escrivaninha: a porta de entrada do escritor.

Continuar escrevendo, escrita livre, novo capítulo, nova história, rascunhos e publicação ficam à mão; as obras
aparecem com capa, progresso e números reais. Metas, backups e dados do projeto ficam numa área recolhível.
Nada obriga a organizar um texto antes de escrevê-lo.
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget

from ...core.manuscript import KIND_ICONS, KIND_LABELS
from ...core.text import format_int, human_datetime, plural
from ...services import desk
from .. import icons
from ..kit import Card, ClickRow, Cover, EmptyState, FlowLayout, Meter, Page, SectionHeader, label, pbutton, seed_of
from ..theme import theme


def greeting() -> str:
    h = datetime.now().hour
    return "Bom dia" if 5 <= h < 12 else "Boa tarde" if 12 <= h < 18 else "Boa noite"


def excerpt_end(plain: str, n: int = 220) -> str:
    """O fim do texto: onde o escritor parou."""
    t = " ".join((plain or "").split())
    if len(t) <= n:
        return t
    cut = t[-n:]
    sp = cut.find(" ")
    return "…" + (cut[sp + 1:] if 0 <= sp < 40 else cut)


class ActionTile(Card):
    """Ação da escrivaninha: ícone, nome e uma linha de explicação."""

    def __init__(self, icon_name: str, title: str, text: str, slot, tooltip: str = "") -> None:
        super().__init__("tile", clickable=True, margins=(14, 11, 12, 11), spacing=0)
        self.setToolTip(tooltip or text)
        lay = QHBoxLayout()
        lay.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(icons.icon(icon_name, "accent").pixmap(QSize(22, 22)))
        lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(label(title, "title"))
        col.addWidget(label(text, "small", wrap=True))
        lay.addLayout(col, 1)
        self.lay.addLayout(lay)
        self.clicked.connect(slot)


class DeskView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.setProperty("panel", "center")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.page = Page(max_width=1160, margins=(34, 26, 34, 30), spacing=16)
        lay.addWidget(self.page)
        theme.changed.connect(self._on_theme)

    def _on_theme(self) -> None:
        if self.isVisible():
            self.refresh()

    def load(self, ref, **_kw) -> None:
        self.refresh()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._reflow()

    def _reflow(self) -> None:
        """Área estreita (tela pequena ou janela pela metade): as ações rápidas descem para baixo do cartão."""
        from PySide6.QtWidgets import QBoxLayout
        box = getattr(self, "_hero_box", None)
        if box is None:
            return
        try:
            want = (QBoxLayout.Direction.TopToBottom if self.width() / theme.scale() < 900
                    else QBoxLayout.Direction.LeftToRight)
            if box.direction() != want:
                box.setDirection(want)
        except RuntimeError:  # layout já descartado numa reconstrução
            self._hero_box = None

    # ---- montagem ------------------------------------------------------------------------------
    def refresh(self) -> None:
        self.page.clear()
        inbox = desk.is_inbox(self.p)
        self._hero(inbox)
        if not inbox:
            self._works()
        self._columns(inbox)
        self._project_tools(inbox)
        self.page.finish()

    def _hero(self, inbox: bool) -> None:
        top = QHBoxLayout()
        top.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(f"{greeting()}." if not inbox else "Caixa de entrada", "small"))
        col.addWidget(label(self.p.name if not inbox else "Textos livres", "display"))
        today = self.p.stats.today()
        goal = int(self.p.setting("daily_goal") or 0)
        sub = f"{format_int(today)} palavras hoje" + (f" · meta {format_int(goal)}" if goal else "")
        if inbox:
            sub = ("Escreva sem escolher projeto. Quando quiser, “Organizar” leva o texto a um livro, a outro "
                   "projeto, ou divide em capítulos.")
        col.addWidget(label(sub, "muted", wrap=True))
        top.addLayout(col, 1)
        self.page.add_layout(top)

        hero = QHBoxLayout()
        hero.setSpacing(14)
        last = desk.last_document(self.p)
        cont = Card("hero", margins=(22, 18, 22, 18), spacing=8)
        if last:
            node = self.p.manuscript.get(last) or {}
            cont.lay.addWidget(label("CONTINUAR ESCREVENDO", "section"))
            cont.lay.addWidget(label(node.get("title") or "Sem título", "h1"))
            where = [a["title"] for a in self.p.manuscript.ancestors(last)][-2:]
            meta = " › ".join(where + [KIND_LABELS.get(node.get("kind", ""), "")]) if where else \
                KIND_LABELS.get(node.get("kind", ""), "")
            cont.lay.addWidget(label(f"{meta} · {plural(int(node.get('word_count') or 0), 'palavra')} · editado "
                                     f"{human_datetime(str(node.get('updated_at', '')).replace('T', ' '))}", "small"))
            ex = excerpt_end(node.get("plain", ""))
            if ex:
                q = label(ex, "quote", wrap=True)
                q.setStyleSheet(f"font-family: '{theme.fonts()['read']}'; font-size: {11 * theme.scale():.1f}pt;")
                cont.lay.addWidget(q)
            btns = QHBoxLayout()
            btns.addWidget(pbutton("Continuar", "primary", "pen-line", lambda: self.ws.open(("node", last)),
                                   "Abre o texto onde você parou"))
            if self.ws.feature_ready("publications") and node.get("kind") in ("chapter", "scene", "draft", "text",
                                                                              "part"):
                btns.addWidget(pbutton("Publicar…", "soft", "file-up", lambda: self.ws.prepare_publication(last),
                                       "Escolher, conferir a prévia e confirmar (nada sai sem você)"))
            btns.addStretch(1)
            cont.lay.addLayout(btns)
        else:
            cont.lay.addWidget(label("COMECE AQUI", "section"))
            cont.lay.addWidget(label("Uma página em branco espera por você.", "h2", wrap=True))
            cont.lay.addWidget(label("Escreva primeiro; organizar fica para depois.", "muted", wrap=True))
            cont.lay.addWidget(pbutton("Escrita livre", "primary", "feather", self.ws.main.free_write),
                               0, Qt.AlignmentFlag.AlignLeft)
        cont.lay.addStretch(1)
        hero.addWidget(cont, 5)

        grid = QGridLayout()
        grid.setSpacing(10)
        tiles = [ActionTile("feather", "Escrita livre", "Página em branco que salva sozinha", self.ws.main.free_write,
                            "Um texto novo, sem escolher livro ou capítulo (Ctrl+Alt+L)")]
        if not inbox:
            tiles.append(ActionTile("file-plus", "Novo capítulo", "Logo depois do capítulo atual",
                                    lambda: self.ws.create_kind("chapter"), "Ctrl+N"))
        tiles.append(ActionTile("book", "Nova história", "Um livro novo neste projeto ou em outro",
                                self.ws.main.new_story))
        tiles.append(ActionTile("square-pen", "Continuar um rascunho", "Escolha entre os textos livres",
                                self._draft_menu))
        if self.ws.feature_ready("publications"):
            tiles.append(ActionTile("file-up", "Preparar publicação", "Escrever, publicar, conferir, confirmar",
                                    lambda: self.ws.prepare_publication(last)))
        for i, t in enumerate(tiles):
            grid.addWidget(t, i // 2, i % 2)
        grid.setRowStretch((len(tiles) + 1) // 2, 1)
        gw = QWidget()
        gw.setLayout(grid)
        hero.addWidget(gw, 6)
        self.page.add_layout(hero)
        self._hero_box = hero
        self._reflow()

    def _draft_menu(self) -> None:
        free = desk.free_texts(self.p)
        if not free:
            self.ws.main.free_write()
            return
        m = QMenu(self)
        for it in free[:15]:
            a = m.addAction(icons.icon("feather"), f"{it['title']}  ·  {plural(it['words'], 'palavra')}")
            a.triggered.connect(lambda _=False, nid=it["id"]: self.ws.open(("node", nid)))
        m.addSeparator()
        m.addAction(icons.icon("plus"), "Novo texto livre", self.ws.main.free_write)
        from PySide6.QtGui import QCursor
        m.exec(QCursor.pos())

    def _works(self) -> None:
        books = self.p.manuscript.books()
        if not books:
            return
        self.page.add(SectionHeader("Suas obras", "Capítulos, palavras e o que já foi publicado.", "Nova história",
                                    self.ws.main.new_story, "library"))
        from ...services import publication as pub
        host = QWidget()
        flow = FlowLayout(host, spacing=14)
        for b in books:
            nid = b["id"]
            chapters = self._chapters(nid)
            words = self.p.manuscript.subtree_words(nid)
            published = 0
            work = None
            try:
                work = self.p.db.one("SELECT * FROM pub_works WHERE source_node = ? AND archived_at IS NULL", (nid,)) \
                    if pub.has_schema(self.p) else None
                if work:
                    published = int(self.p.db.scalar("SELECT COUNT(*) FROM pub_items WHERE work_id = ? AND status = "
                                                     "'publicada'", (work["id"],)) or 0)
            except Exception:  # noqa: BLE001
                published = 0
            card = Card("tile", clickable=True, margins=(12, 12, 12, 12), spacing=6)
            card.setFixedWidth(250)
            r = QHBoxLayout()
            r.setSpacing(12)
            cov = Cover(b["title"], self.p.name, seed_of(self.p.name, b["title"]), 78)
            cov.clicked.connect(lambda n=nid: self.ws.open(("node", n)))
            r.addWidget(cov, 0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addWidget(label(b["title"], "title", wrap=True))
            col.addWidget(label(f"{plural(len(chapters), 'capítulo')}\n{format_int(words)} palavras", "small"))
            if work:
                col.addWidget(label(f"{published} publicado(s)", "small"))
                col.addWidget(Meter(published / max(1, len(chapters)), height=5))
            col.addStretch(1)
            r.addLayout(col, 1)
            card.lay.addLayout(r)
            card.clicked.connect(lambda n=nid: self.ws.open(("node", n)))
            flow.addWidget(card)
        self.page.add(host)

    def _chapters(self, book_id: int) -> list[int]:
        out = []
        for i in self.p.manuscript.descendant_ids(book_id):
            n = self.p.db.one("SELECT kind, trashed_at FROM nodes WHERE id = ?", (i,))
            if n and n["kind"] == "chapter" and not n["trashed_at"]:
                out.append(i)
        return out

    def _columns(self, inbox: bool) -> None:
        cols = QHBoxLayout()
        cols.setSpacing(16)
        # recentes
        if not inbox:
            box = Card("social", margins=(16, 14, 16, 12), spacing=4)
            box.lay.addWidget(SectionHeader("Textos recentes", icon_name="history"))
            recent = [r for r in self.p.recently_edited(14) if r["type"] == "node"][:7]
            if not recent:
                box.lay.addWidget(label("Nada editado ainda.", "muted"))
            for r in recent:
                node = self.p.manuscript.get(r["id"]) or {}
                box.lay.addWidget(self._row(KIND_ICONS.get(node.get("kind", ""), r["icon"]), r["title"],
                                            f"{KIND_LABELS.get(node.get('kind', ''), r['subtitle'])} · "
                                            f"{human_datetime(r['updated_at'].replace('T', ' '))}",
                                            lambda nid=r["id"]: self.ws.open(("node", nid))))
            box.lay.addStretch(1)
            cols.addWidget(box, 1)
        # rascunhos livres
        free = desk.free_texts(self.p)
        box2 = Card("social", margins=(16, 14, 16, 12), spacing=4)
        box2.lay.addWidget(SectionHeader("Rascunhos livres" + (f" · {len(free)}" if free else ""),
                                         icon_name="feather"))
        if not free:
            box2.lay.addWidget(EmptyState("feather", "Nenhum rascunho livre",
                                          "“Escrita livre” abre uma página em branco. Organizar fica para depois."))
        for it in free[:7]:
            rowl = QHBoxLayout()
            rowl.addWidget(self._row("feather", it["title"], f"{plural(it['words'], 'palavra')} · "
                                     f"{human_datetime(it['updated_at'].replace('T', ' '))}",
                                     lambda nid=it["id"]: self.ws.open(("node", nid))), 1)
            org = QPushButton("Organizar")
            org.setProperty("kind", "link")
            org.setToolTip("Transformar em capítulo, cena, conto, rascunho ou nova obra")
            org.clicked.connect(lambda _=False, nid=it["id"]: self.ws.main.organize(nid))
            rowl.addWidget(org, 0, Qt.AlignmentFlag.AlignVCenter)
            box2.lay.addLayout(rowl)
        box2.lay.addStretch(1)
        cols.addWidget(box2, 1)
        self.page.add_layout(cols)

    def _row(self, icon_name: str, title: str, sub: str, slot) -> QWidget:
        return ClickRow(icon_name, title, sub, slot)

    def _project_tools(self, inbox: bool) -> None:
        """Metas, backups e dados do projeto: secundário e recolhível (lembrado entre sessões)."""
        if inbox:
            return
        open_ = bool(self.ws.config.get("desk_tools_open", False))
        toggle = QPushButton(("▾ " if open_ else "▸ ") + "Ferramentas do projeto: metas, backups e dados")
        toggle.setProperty("kind", "link")
        toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        toggle.clicked.connect(lambda: (self.ws.config.set("desk_tools_open", not open_), self.refresh()))
        self.page.add(toggle)
        if not open_:
            return
        card = Card("soft", margins=(16, 12, 16, 12))
        today = self.p.stats.today()
        goal = int(self.p.setting("daily_goal") or 0)
        r = QHBoxLayout()
        colg = QVBoxLayout()
        colg.addWidget(label("Meta de hoje", "section"))
        colg.addWidget(label(f"{format_int(today)} / {format_int(goal)} palavras" if goal else
                             f"{format_int(today)} palavras (sem meta)", "body"))
        if goal:
            colg.addWidget(Meter(today / goal, tone="success" if today >= goal else "accent"))
        r.addLayout(colg, 2)
        colb = QVBoxLayout()
        colb.addWidget(label("Backups", "section"))
        from ...core.backup import list_backups
        try:
            bk = list_backups(self.p.folder)
            last = human_datetime(bk[0].created.strftime("%Y-%m-%d %H:%M:%S")) if bk else "nenhum ainda"
        except Exception:  # noqa: BLE001
            last = "—"
        colb.addWidget(label(f"Último: {last}", "body"))
        colb.addWidget(pbutton("Backups e restauração…", "link", None, self.ws.main.backups_dialog
                               if hasattr(self.ws.main, "backups_dialog") else
                               lambda: self.ws.main.actions["backups"].trigger()))
        r.addLayout(colb, 2)
        colp = QVBoxLayout()
        colp.addWidget(label("Projeto", "section"))
        colp.addWidget(label(f"{format_int(self.p.manuscript.total_words())} palavras no manuscrito", "body"))
        colp.addWidget(pbutton("Painel do projeto", "link", None, lambda: self.ws.open(("overview",))))
        r.addLayout(colp, 2)
        card.lay.addLayout(r)
        self.page.add(card)

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic in ("tree", "trash") and self.isVisible():
            self.refresh()
