"""A comunidade como plataforma social própria: cabeçalho, navegação agrupada, conteúdo e gaveta lateral.

Ao entrar, a navegação geral do NÓRIA sai de cena e esta assume (o botão “Escrivaninha” volta). Tudo o que aparece
vem de registros do banco da comunidade; a indicação “simulada · offline” fica sempre visível. Controles técnicos
(tempo, IA, fila) ficam na área Simulação, sem dominar a tela.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMenu, QProgressBar, QPushButton,
                               QScrollArea, QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ...community import culture, generation as gen, simulation as sim
from ...services import community_link as cl
from ..kit import Page, Toast, chip, polish
from ..theme import theme
from ..widgets import confirm, info
from .common import ENV, author_profile, ic, when
from .forms import FormsMixin
from .pages import PagesMixin
from .pages_people import CultureMoreMixin, PeopleMixin
from .pages_talk import EventsMixin, TalkMixin
from .reading import ReadingMixin

PAGE_SIZE = 30
LIFE_TICK_MS = 5 * 60_000  # tempo real: confere o relógio a cada 5 minutos


@dataclass
class Area:
    key: str
    group: str
    label: str
    icon: str
    tip: str = ""
    available: Callable[[Any], bool] | None = None


GROUPS = [("descobrir", "Descobrir"), ("conversar", "Conversar"), ("participar", "Participar"),
          ("cultura", "Cultura da comunidade"), ("identidade", "Identidade")]
# Registro de áreas: módulos novos entram aqui (e num método page_<chave>) sem refazer a navegação.
# Áreas ainda não feitas ficam fora da navegação até existirem.
AREAS: list[Area] = [
    Area("inicio", "descobrir", "Início", "house", "O que aconteceu na comunidade, em cartões"),
    Area("obras", "descobrir", "Biblioteca", "library-big", "Obras publicadas, capítulos e leitura"),
    Area("tendencias", "descobrir", "Tendências", "trending-up", "O que mais movimentou os últimos 7 dias"),
    Area("noticias", "descobrir", "Notícias", "newspaper", "Publicações e comunicados oficiais"),
    Area("busca", "descobrir", "Pesquisa", "search", "Pesquisar tópicos, teorias, petições, leitores…"),
    Area("forum", "conversar", "Fórum", "message-square", "Categorias, tópicos e respostas"),
    Area("capitulos", "conversar", "Discussões de capítulos", "book-open", "Comentários por capítulo"),
    Area("teorias", "conversar", "Teorias", "lightbulb", "Hipóteses dos leitores, com pistas e apoio"),
    Area("powerscaling", "conversar", "Power Scaling", "swords", "Confrontos hipotéticos com fontes"),
    Area("debates", "conversar", "Debates organizados", "scale", "Posições opostas, réplicas e votos"),
    Area("iceberg", "conversar", "Iceberg de mistérios", "mountain", "Perguntas em aberto, por obscuridade"),
    Area("grupos", "participar", "Fã-clubes", "heart-handshake", "Grupos que surgem do interesse dos leitores"),
    Area("peticoes", "participar", "Petições", "flag", "Pedidos coletivos e contrapetições"),
    Area("enquetes", "participar", "Enquetes", "vote", "Perguntas rápidas aos leitores"),
    Area("eventos", "participar", "Eventos", "calendar-days", "Maratonas, semanas de teorias, concursos e sessões"),
    Area("entrevistas", "participar", "Entrevistas", "mic", "Perguntas dos leitores, respostas do autor"),
    Area("leitura_coletiva", "participar", "Leitura coletiva", "users-round", "Ler e comentar juntos"),
    Area("premiacoes", "participar", "Premiações", "trophy", "Votações dos leitores, por categoria"),
    Area("memes", "cultura", "Memes", "smile", "Humor dos fãs"),
    Area("fanarts", "cultura", "Fanarts", "palette", "Ilustrações geradas por regras a partir de trechos",
         lambda s: "fanart" in culture.enabled_types(s)),
    Area("fanfics", "cultura", "Fanfics", "feather", "Ficção de fã (não canônica)",
         lambda s: "fanfic" in culture.enabled_types(s)),
    Area("resenhas", "cultura", "Resenhas", "star", "Opiniões organizadas dos leitores"),
    Area("wiki", "cultura", "Wiki", "book-marked", "Enciclopédia dos fãs, com referências"),
    Area("documentarios", "cultura", "Documentários escritos", "film", "Dossiês com fontes"),
    Area("universos", "cultura", "Universos alternativos", "git-branch", "Cenários “E se?” (não canônicos)"),
    Area("capsulas", "cultura", "Cápsula do tempo", "hourglass", "Antes × agora das teorias"),
    Area("rankings", "cultura", "Rankings", "medal", "Capítulos, teorias, criações, leitores e Power Scaling"),
    Area("autor", "identidade", "Meu perfil", "circle-user-round", "Seu perfil de autor na comunidade"),
    Area("leitores", "identidade", "Leitores", "users", "Perfis dos leitores fictícios"),
    Area("mensagens", "identidade", "Mensagens", "mail", "Conversas privadas com leitores"),
    Area("notificacoes", "identidade", "Notificações", "bell", "Respostas, menções, petições e mais"),
    Area("painel", "identidade", "Painel do autor", "layout-dashboard", "O que espera a sua resposta"),
    Area("simulacao", "identidade", "Simulação", "gauge", "Tempo, ritmo, população, IA e fila"),
    Area("config", "identidade", "Configurações", "sliders-horizontal", "População, IA local e notificações"),
]
AREA = {a.key: a for a in AREAS}
PARENT = {"leitura": "obras", "obra": "obras", "topico": "forum", "peticao": "peticoes", "leitor": "leitores",
          "teoria": "teorias", "capsula": "capsulas", "entrevista": "entrevistas", "grupo": "grupos",
          "wiki_pagina": "wiki", "conversa": "mensagens", "sessao": "leitura_coletiva", "novo_topico": "forum",
          "nova_peticao": "peticoes", "status_teoria": "teorias", "nova_enquete": "enquetes",
          "nova_entrevista": "entrevistas", "responder_pergunta": "entrevistas", "comunicado": "autor",
          "novo_debate": "debates", "nova_sessao": "leitura_coletiva", "criacao": "memes", "evento": "eventos",
          "novo_evento": "eventos", "premiacao": "premiacoes"}
COMPOSE = ("novo_topico", "nova_peticao", "responder", "status_teoria", "nova_enquete", "nova_entrevista",
           "responder_pergunta", "comunicado", "novo_debate", "nova_sessao", "novo_evento")


class SideNav(QWidget):
    """Navegação interna: grupos recolhíveis, favoritos no topo, recolhível só com ícones."""

    def __init__(self, view: "CommunityView") -> None:
        super().__init__()
        self.view = view
        self.setObjectName("SideNav")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 8)
        outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll, 1)
        self.toggle = QPushButton()
        self.toggle.setProperty("kind", "navsub")
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.clicked.connect(self._toggle_compact)
        outer.addWidget(self.toggle)
        self.buttons: dict[str, QPushButton] = {}
        self.compact = bool(view.ws.config.get("comunidade_nav_compacta", False))
        self.rebuild()

    def _cfg(self, key: str, default):
        return self.view.ws.config.get(key, default)

    def rebuild(self) -> None:
        host = QWidget()
        host.setProperty("panel", "transparent")
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        self.buttons = {}
        store = self.view.store
        closed = set(self._cfg("comunidade_grupos_fechados", []))
        favs = [k for k in self._cfg("comunidade_favoritos", []) if k in AREA]
        sections = ([("favoritos", "Favoritos", favs)] if favs else []) + \
            [(g, t, [a.key for a in AREAS if a.group == g]) for g, t in GROUPS]
        for gkey, gtitle, keys in sections:
            keys = [k for k in keys if AREA[k].available is None or (store is not None and AREA[k].available(store))]
            if not keys:
                continue
            if not self.compact:
                head = QPushButton(("▸ " if gkey in closed else "▾ ") + gtitle.upper())
                head.setProperty("kind", "navgroup")
                head.setCursor(Qt.CursorShape.PointingHandCursor)
                head.setToolTip("Recolher ou expandir este grupo")
                head.clicked.connect(lambda _=False, g=gkey: self._toggle_group(g))
                lay.addWidget(head)
            else:
                sep = QWidget()
                sep.setFixedHeight(8)
                lay.addWidget(sep)
            if gkey in closed and not self.compact:
                continue
            for k in keys:
                a = AREA[k]
                b = QPushButton("" if self.compact else a.label)
                b.setProperty("kind", "navsub")
                b.setIcon(ic(a.icon))
                b.setIconSize(QSize(16, 16))
                b.setCheckable(True)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setToolTip(f"<b>{a.label}</b><br>{a.tip}<br><i>Clique direito: favoritar</i>")
                b.clicked.connect(lambda _=False, key=k: self.view.go(key))
                b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda _p, key=k, btn=b: self._menu(key, btn))
                lay.addWidget(b)
                if gkey != "favoritos" or k not in self.buttons:
                    self.buttons.setdefault(k, b)
        lay.addStretch(1)
        self.scroll.setWidget(host)
        self.setFixedWidth(62 if self.compact else 232)
        self.toggle.setText("" if self.compact else "Recolher menu")
        self.toggle.setIcon(ic("panel-left-open" if self.compact else "panel-left-close"))
        self.toggle.setToolTip("Expandir o menu" if self.compact else "Recolher o menu (só ícones)")
        self.set_current(self.view.page)

    def _toggle_group(self, g: str) -> None:
        closed = set(self._cfg("comunidade_grupos_fechados", []))
        closed.symmetric_difference_update({g})
        self.view.ws.config.set("comunidade_grupos_fechados", sorted(closed))
        self.rebuild()

    def _toggle_compact(self) -> None:
        self.compact = not self.compact
        self.view.ws.config.set("comunidade_nav_compacta", self.compact)
        self.rebuild()

    def _menu(self, key: str, btn: QWidget) -> None:
        favs = list(self._cfg("comunidade_favoritos", []))
        m = QMenu(self)
        if key in favs:
            m.addAction(ic("star-off"), "Remover dos favoritos", lambda: self.view.set_favorite(key, False))
        else:
            m.addAction(ic("star"), "Favoritar esta área", lambda: self.view.set_favorite(key, True))
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def set_current(self, page: str) -> None:
        key = PARENT.get(page, page)
        for k, b in self.buttons.items():
            b.setChecked(k == key)


def _span(hours: float) -> str:
    if hours < 24:
        return f"{hours:.0f} h"
    days = hours / 24
    return f"{days:.0f} dia" + ("s" if round(days) != 1 else "")


class CommunityView(PagesMixin, TalkMixin, EventsMixin, PeopleMixin, CultureMoreMixin, ReadingMixin, FormsMixin,
                    QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.store = None
        self.worker = None
        self._adv_worker = None
        self.page = "inicio"
        self.arg = None
        self.limit = PAGE_SIZE
        self.selected_block = None
        self.filters: dict[str, str] = {}
        self.session_notes: list[tuple[str, str]] = []
        self.setProperty("panel", "page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        theme.style_env(self, ENV)
        theme.changed.connect(self._retheme)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.top = self._build_top()
        root.addWidget(self.top)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(3)
        self.bar.setTextVisible(False)
        self.bar.hide()
        root.addWidget(self.bar)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root.addLayout(body, 1)
        self.ensure_store()
        self.nav = SideNav(self)
        body.addWidget(self.nav)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setHandleWidth(1)
        self.split.setChildrenCollapsible(False)
        self.split.splitterMoved.connect(self._drawer_moved)
        body.addWidget(self.split, 1)
        self.stack = QStackedWidget()
        self.stack.setProperty("panel", "page")
        self.split.addWidget(self.stack)
        self.drawer = QWidget()
        self.drawer.setObjectName("Drawer")
        self.drawer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.drawer.setMinimumWidth(300)
        self.drawer_lay = QVBoxLayout(self.drawer)
        self.drawer_lay.setContentsMargins(0, 0, 0, 0)
        self.drawer.hide()
        self.split.addWidget(self.drawer)
        self.split.setStretchFactor(0, 1)
        self.pg = Page(max_width=900)
        self.stack.addWidget(self.pg)
        self._build_reading()
        self._build_compose()
        self._build_config()
        self.toast_w = Toast(self)
        self._rhythm = QTimer(self)
        self._rhythm.setInterval(60_000)
        self._rhythm.timeout.connect(self._rhythm_tick)
        # tempo real: anda com o relógio de verdade em qualquer tela; ao abrir, alcança o tempo em que ficou fechado
        self._life = QTimer(self)
        self._life.setInterval(LIFE_TICK_MS)
        self._life.timeout.connect(self._life_tick)
        self._life_retry = 0
        self._float: QDialog | None = None

    # ---- cabeçalho -------------------------------------------------------------------------------
    def _build_top(self) -> QWidget:
        top = QWidget()
        top.setObjectName("TopBar")
        top.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(top)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(10)
        back = QPushButton("Escrivaninha")
        back.setProperty("kind", "soft")
        back.setIcon(ic("arrow-left", "accent"))
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.setToolTip("Voltar para a Escrivaninha (escrita)")
        back.clicked.connect(lambda: self.ws.open(("desk",)))
        lay.addWidget(back)
        self.back_btn = back
        brand = QLabel("Comunidade")
        brand.setProperty("role", "h3")
        lay.addWidget(brand)
        self.brand = brand
        self.sim_chip = chip("Simulada · offline", "accent", "Leitores fictícios, gerados e simulados neste computador. "
                             "Não são pessoas reais e nada vai para a internet.")
        lay.addWidget(self.sim_chip)
        self.work_sel = QComboBox()
        self.work_sel.setToolTip("Universo ou obra: filtra o feed, o fórum, teorias e o resto")
        self.work_sel.setMinimumWidth(170)
        self.work_sel.activated.connect(self._work_changed)
        lay.addWidget(self.work_sel)
        self.search = QLineEdit()
        self.search.setProperty("kind", "search")
        self.search.setPlaceholderText("Pesquisar na comunidade…")
        self.search.addAction(ic("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.returnPressed.connect(lambda: self.go("busca", self.search.text().strip() or None))
        self.search.setMinimumWidth(160)
        lay.addWidget(self.search, 1)
        self.clock_btn = QPushButton("")
        self.clock_btn.setProperty("kind", "ghost")
        self.clock_btn.setIcon(ic("gauge"))
        self.clock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clock_btn.setToolTip("Simulação: relógio, ritmo, população, IA e fila")
        self.clock_btn.clicked.connect(lambda: self.go("simulacao"))
        lay.addWidget(self.clock_btn)
        self.adv = QToolButton()
        self.adv.setText("Avançar")
        self.adv.setIcon(ic("fast-forward"))
        self.adv.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.adv.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.adv.setToolTip("Avançar o tempo da comunidade")
        m = QMenu(self.adv)
        for text, hours in (("1 hora", 1), ("6 horas", 6), ("1 dia", 24), ("3 dias", 72), ("1 semana", 168)):
            m.addAction(text, lambda h=hours: self.advance(h))
        self.adv.setMenu(m)
        lay.addWidget(self.adv)
        self.gen_btn = QPushButton("")
        self.gen_btn.setProperty("kind", "ghost")
        self.gen_btn.setIcon(ic("feather"))
        self.gen_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.gen_btn.setToolTip("Escreve, com a IA local, os textos que estão na fila (um de cada vez)")
        self.gen_btn.clicked.connect(self.toggle_generation)
        lay.addWidget(self.gen_btn)
        self.pause_btn = QPushButton("")
        self.pause_btn.setProperty("kind", "ghost")
        self.pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_btn.clicked.connect(self.toggle_pause)
        lay.addWidget(self.pause_btn)
        self.bell = QToolButton()
        self.bell.setIcon(ic("bell"))
        self.bell.setIconSize(QSize(18, 18))
        self.bell.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.bell.setToolTip("Notificações")
        self.bell.clicked.connect(lambda: self.go("notificacoes"))
        lay.addWidget(self.bell)
        self.me = QToolButton()
        self.me.setToolTip("Meu perfil de autor")
        self.me.setIconSize(QSize(30, 30))
        self.me.clicked.connect(lambda: self.go("autor"))
        lay.addWidget(self.me)
        return top

    def _retheme(self) -> None:
        theme.style_env(self, ENV)
        if self.isVisible():
            self.refresh()

    # ---- ciclo de vida --------------------------------------------------------------------------
    def ensure_store(self):
        if self.store is None:
            self.store = cl.open_store(self.ws.config)
            gen.recover_jobs(self.store)
        return self.store

    def shutdown(self) -> None:
        self._rhythm.stop()
        self._life.stop()
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(15000)
        if self._adv_worker is not None:
            stop = getattr(self._adv_worker, "stop", None)
            if stop:
                stop()  # alcançar o tempo para entre um dia e outro; o resto fica para a próxima abertura
            self._adv_worker.wait(30000)
        if self.store is not None:
            try:
                cl.backup(self.store, self.ws.config)
            except Exception:  # noqa: BLE001
                pass
            self.store.close()
            self.store = None

    def load(self, ref, **_kw) -> None:
        self.ensure_store()
        self.ws.sync_community()
        if not self._life.isActive():
            self.start_life()
        page = ref[1] if len(ref) > 1 else "inicio"
        arg = ref[2] if len(ref) > 2 else None
        same = (page, arg) == (self.page, self.arg)
        if not same:
            self.limit = PAGE_SIZE
            same_pub = page == "leitura" and self.page == "leitura" and \
                str(arg).split("|")[0] == str(self.arg).split("|")[0]
            if self.drawer.isVisible() and not same_pub:
                self.selected_block = None
                self.close_drawer()
        self.page, self.arg = page, arg
        self.nav.set_current(page)
        self.refresh(keep_scroll=same)
        self._update_rhythm()

    def hideEvent(self, e) -> None:  # noqa: N802
        self._rhythm.stop()
        super().hideEvent(e)

    def page_text(self) -> str:
        """Texto visível da tela atual (para testes e acessibilidade)."""
        import re
        w = self.stack.currentWidget()
        parts = [self.sim_chip.text()] if self.sim_chip.isVisible() else []
        def shown(x) -> bool:  # recém-criados ainda não receberam show() da fila de eventos
            return x.isVisibleTo(w) or not x.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)
        for lab in w.findChildren(QLabel):
            if shown(lab) and lab.text():
                parts.append(re.sub(r"<[^>]+>", "", lab.text()))
        for b in w.findChildren(QPushButton):
            if shown(b) and b.text():
                parts.append(b.text())
        if w is self.reading:
            parts.append(self.r_text.toPlainText())
        if self.drawer.isVisible():
            for lab in self.drawer.findChildren(QLabel):
                parts.append(re.sub(r"<[^>]+>", "", lab.text()))
        return "\n".join(parts)

    def go(self, page: str, arg: Any = None) -> None:
        self.ws.open(("community", page) + ((arg,) if arg is not None else ()))

    def toast(self, text: str, ms: int = 5000) -> None:
        if self.isVisible():
            self.toast_w.show_text(text, ms)
        self.ws.bottom.show_message(text, ms)

    def set_favorite(self, key: str, on: bool) -> None:
        favs = [k for k in self.ws.config.get("comunidade_favoritos", []) if k != key]
        if on:
            favs.append(key)
        self.ws.config.set("comunidade_favoritos", favs)
        self.nav.rebuild()

    def current_work(self) -> str | None:
        return self.ws.config.get("comunidade_obra") or None

    def _work_changed(self) -> None:
        self.ws.config.set("comunidade_obra", self.work_sel.currentData() or "")
        self.limit = PAGE_SIZE
        self.refresh()

    # ---- atualização ----------------------------------------------------------------------------
    def refresh(self, keep_scroll: bool = False) -> None:
        s = self.ensure_store()
        c = s.clock()
        self._top_texts = {"clock": f"{when(c['sim_time'])} · {'pausada' if c['paused'] else 'ativa'}",
                           "pause": "Retomar" if c["paused"] else "Pausar"}
        self.pause_btn.setIcon(ic("play" if c["paused"] else "pause"))
        self.adv.setEnabled(not c["paused"] and self._adv_worker is None)
        n_jobs = len(gen.pending(s))
        busy = self.worker is not None
        self._top_texts["gen"] = "Parar" if busy else f"Gerar textos ({n_jobs})"
        self._top_texts["gen_short"] = "" if busy else str(n_jobs)
        self._compact_top()
        self.gen_btn.setEnabled(busy or (n_jobs > 0 and not c["paused"]))
        self.gen_btn.setVisible(busy or n_jobs > 0)
        works = s.works()
        cur = self.current_work()
        self.work_sel.blockSignals(True)
        self.work_sel.clear()
        self.work_sel.addItem(ic("library-big"), "Todas as obras", "")
        for w in works:
            self.work_sel.addItem(ic("book"), w["title"], w["uid"])
        self.work_sel.setCurrentIndex(max(0, self.work_sel.findData(cur or "")))
        self.work_sel.setVisible(len(works) > 1)
        self.work_sel.blockSignals(False)
        n_not = self.notification_count(s)
        self.bell.setText(str(n_not) if n_not else "")
        self.bell.setToolTip(f"Notificações ({n_not} novas)" if n_not else "Notificações")
        me = author_profile(s)
        from ..kit import avatar_pixmap
        from PySide6.QtGui import QIcon
        self.me.setIcon(QIcon(avatar_pixmap(me["name"] if me["name"] != "Você" else "", me["seed"], 30, author=True,
                                            image=me["image"])))
        self.top.setVisible(not getattr(self, "_reading_full", False))
        self.nav.setVisible(not getattr(self, "_reading_full", False))
        page = self.page
        if page == "leitura":
            self.stack.setCurrentWidget(self.reading)
            self.show_reading()
        elif page == "config":
            self.stack.setCurrentWidget(self.config_page)
            self.fill_config()
        elif page in COMPOSE:
            self.stack.setCurrentWidget(self.compose)
            self.fill_compose()
        else:
            v = self.pg.verticalScrollBar().value()
            self._built_wide = None
            self.stack.setCurrentWidget(self.pg)
            self.pg.setUpdatesEnabled(False)
            try:
                self.pg.clear()
                fn = getattr(self, f"page_{page}", None) or self.page_inicio
                fn(s)
                self.pg.finish()
            finally:
                self.pg.setUpdatesEnabled(True)
            if keep_scroll:
                QTimer.singleShot(0, lambda: self.pg.verticalScrollBar().setValue(v))
            else:
                self.pg.verticalScrollBar().setValue(0)

    # ---- links internos (compatível com a versão anterior) ----------------------------------------
    def link(self, url: str) -> None:
        kind, _, val = url.partition(":")
        s = self.ensure_store()
        if kind == "mais":
            self.limit += PAGE_SIZE
            self.refresh(keep_scroll=True)
        elif kind in ("leitor", "pub", "topico", "peticao", "teoria", "capsula", "entrevista"):
            page = {"pub": "leitura"}.get(kind, kind)
            self.go(page, val)
        elif kind == "blk":
            self.open_block(val or None)
        elif kind == "acao":
            self.action(val)
        elif kind == "ler":
            v = s.version(val)
            if v:
                self.go("leitura", f"{v['publication_uid']}|{val}")

    def more_button(self, n_shown: int) -> None:
        if n_shown >= self.limit:
            b = QPushButton("Carregar mais")
            b.setProperty("kind", "ghost")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda: self.link("mais:"))
            self.pg.add(b, 0, Qt.AlignmentFlag.AlignHCenter)

    def like(self, uid: str, btn) -> None:
        on = culture.toggle_author_like(self.ensure_store(), uid)
        n, _mine = culture.likes(self.store, uid)
        btn.setChecked(on)
        btn.setText(str(n) if n else "Curtir")

    # ---- tempo e geração -----------------------------------------------------------------------
    def advance(self, hours: float) -> None:
        s = self.ensure_store()
        self.ws.sync_community()
        if not s.val("SELECT COUNT(*) FROM readers"):
            info(self, "Comunidade sem leitores", "Cadastre os perfis primeiro, em Configurações.")
            self.go("config")
            return
        if self._adv_worker is not None:
            return
        if s.val("SELECT COUNT(*) FROM readers") <= 1500:
            self._advanced(sim.advance(s, hours))
            return
        from ..community_worker import AdvanceWorker
        self._adv_worker = AdvanceWorker(s.path, hours, self)
        self._adv_worker.done.connect(self._advanced)
        self.adv.setEnabled(False)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.toast("Comunidade: avançando o tempo…", 4000)
        self._adv_worker.start()

    def _advanced(self, rep, quiet: bool = False, prefix: str = "Comunidade: ") -> None:
        w = self._adv_worker
        if w is not None:
            w.wait(5000)
            w.deleteLater()
            self._adv_worker = None
            self.bar.hide()
        if isinstance(rep, Exception):
            if not quiet:
                self.toast(f"Não foi possível avançar ({rep}).", 10000)
        else:
            self.last_report = rep
            msg = rep.summary() + (" " + " ".join(rep.notes) if rep.notes else "")
            if not quiet and not self._silent():
                if self.isVisible():
                    self.toast(prefix + msg, 9000)
                else:
                    self.ws.bottom.show_message(prefix + msg, 15000)
        if self.isVisible():
            self.refresh(keep_scroll=True)
        else:
            self.refresh_header()
        self._maybe_autogen()

    def toggle_pause(self) -> None:
        s = self.ensure_store()
        paused = bool(s.clock()["paused"])
        s.set_paused(not paused)
        self._stamp_now(s)  # o tempo em pausa não conta; ao retomar, começa a contar de novo a partir de agora
        if not paused and self.worker is not None:
            self.worker.stop()
        self._update_rhythm()
        self.refresh(keep_scroll=True)

    def _silent(self) -> bool:
        return self.ensure_store().meta("notif_silencio", "0") == "1"

    def _update_rhythm(self) -> None:
        s = self.ensure_store()
        r = sim.setting(s, "ritmo")
        if r in ("natural", "acelerado") and not s.clock()["paused"] and self.isVisible():
            if not self._rhythm.isActive():
                self._rhythm.start()
        else:
            self._rhythm.stop()

    def _rhythm_tick(self) -> None:
        """Ritmo natural: 1 h da comunidade por minuto aberto; acelerado: 6 h. Só com a comunidade na tela."""
        s = self.ensure_store()
        if not self.isVisible() or s.clock()["paused"] or self._adv_worker is not None:
            self._rhythm.stop()
            return
        hours = 6 if sim.setting(s, "ritmo") == "acelerado" else 1
        silent = self.toast_w
        self.toast_w = Toast(self)  # avanço automático não interrompe com avisos
        self.toast_w.hide()
        try:
            self.advance(hours)
        finally:
            self.toast_w.deleteLater()
            self.toast_w = silent

    # ---- tempo real ----------------------------------------------------------------------------
    def start_life(self) -> None:
        """Liga o tempo real desta comunidade (chamado ao abrir um projeto que participa, mesmo fora da tela)."""
        if not self._life.isActive():
            self._life.start()
        QTimer.singleShot(0, self, lambda: self._life_tick(startup=True))

    @staticmethod
    def _stamp_now(s) -> None:
        import time
        s.set_meta("relogio_real_em", f"{time.time():.0f}")

    def _life_tick(self, startup: bool = False) -> None:
        import time
        s = self.ensure_store()
        if sim.setting(s, "ritmo") != "real" or s.clock()["paused"]:
            self._stamp_now(s)  # pausado ou em outro ritmo: o tempo real não conta
            return
        if self._adv_worker is not None:
            return  # já está avançando; o tempo que passar fica para o próximo toque (nada se perde)
        stamp = float(s.meta("relogio_real_em", "0") or 0)
        now = time.time()
        if stamp <= 0 or now < stamp:  # primeira vez (ou relógio do computador voltou): começa a contar agora
            self._stamp_now(s)
            return
        hours = (now - stamp) / 3600
        if hours < 1 / 30:  # menos de 2 minutos
            return
        if not s.val("SELECT COUNT(*) FROM readers"):
            self._stamp_now(s)
            return
        if startup:
            self.ws.sync_community()
        budget = int(sim.setting(s, "orcamento_por_avanco") or 12)
        plan = sim.catch_up_plan(hours, budget) if hours > 24 else [(hours, None)]
        self._auto_paused = False
        state = {"t": stamp}

        def on_chunk(st, h):  # roda na thread de trabalho: anota até onde o tempo real já foi alcançado
            state["t"] += h * 3600
            st.set_meta("relogio_real_em", f"{state['t']:.0f}")
        from ..community_worker import AdvanceWorker
        away = hours >= 1 and startup
        self._adv_worker = AdvanceWorker(s.path, hours, self, chunks=plan, on_chunk=on_chunk)
        self._adv_worker.done.connect(lambda rep: self._advanced(
            rep, quiet=not away, prefix=f"Comunidade (enquanto o NÓRIA esteve fechado, {_span(hours)}): "))
        self._adv_worker.start()

    def refresh_header(self) -> None:
        """Atualiza só o cabeçalho (relógio, fila) quando a comunidade não está na tela."""
        try:
            s = self.ensure_store()
            c = s.clock()
            self._top_texts = getattr(self, "_top_texts", {}) or {}
            self._top_texts["clock"] = f"{when(c['sim_time'])} · {'pausada' if c['paused'] else 'ativa'}"
            n_jobs = len(gen.pending(s))
            busy = self.worker is not None
            self._top_texts["gen"] = "Parar" if busy else f"Gerar textos ({n_jobs})"
            self._top_texts["gen_short"] = "" if busy else str(n_jobs)
            self._top_texts.setdefault("pause", "Retomar" if c["paused"] else "Pausar")
            self.gen_btn.setVisible(busy or n_jobs > 0)
            self._compact_top()
        except Exception:  # noqa: BLE001 — cabeçalho nunca derruba nada
            pass

    def toggle_generation(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.gen_btn.setEnabled(False)
            self._auto_paused = True  # parou à mão: a geração automática espera o próximo avanço do tempo
            return
        s = self.ensure_store()
        if sim.setting(s, "ia_ativa") != "1":
            info(self, "IA local desligada", "Ative a IA local em Configurações. Sem ela, os leitores leem, reagem e "
                                             "assinam petições por regras, mas não escrevem textos.")
            return
        from ...services import local_ai
        managed = bool(self.ws.config.get("ia_local_gerenciada")) and local_ai.ready()
        if not managed and not self.ws.config.get("ia_local_gerenciada") and not s.meta("ia_url"):
            info(self, "IA local", "Ainda não há IA local. Use Configurações › “Baixar e ligar a IA local”.")
            return
        self._start_generation(managed)

    def _ai_available(self, s) -> tuple[bool, bool]:
        """(dá para gerar, IA gerenciada pelo NÓRIA)."""
        from ...services import local_ai
        managed = bool(self.ws.config.get("ia_local_gerenciada")) and local_ai.ready()
        return managed or bool(s.meta("ia_url")) and not self.ws.config.get("ia_local_gerenciada"), managed

    def _maybe_autogen(self) -> None:
        """Os leitores escrevem sozinhos: sem aprovação, um texto de cada vez, em segundo plano (IA local)."""
        s = self.ensure_store()
        if self.worker is not None or self._adv_worker is not None or s.clock()["paused"]:
            return
        if sim.setting(s, "gerar_sozinho") != "1" or sim.setting(s, "ia_ativa") != "1":
            return
        if getattr(self, "_auto_paused", False):
            return
        import time
        if time.monotonic() < getattr(self, "_auto_retry_at", 0.0):
            return  # a IA falhou há pouco (desligada, sem memória…): tenta de novo mais tarde, sem insistir
        ok, managed = self._ai_available(s)
        if not ok or not gen.pending(s):
            return
        self._start_generation(managed, auto=True)

    def _start_generation(self, managed: bool, auto: bool = False) -> None:
        from ..community_worker import GenerationWorker
        s = self.ensure_store()
        self._auto_gen = auto
        self.worker = GenerationWorker(s.path, int(sim.setting(s, "orcamento_por_avanco") or 12), self, managed)
        self.worker.progress.connect(self._gen_progress)
        self.worker.done.connect(self._gen_done)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.worker.start()
        if self.isVisible():
            self.refresh(keep_scroll=True)
        else:
            self.refresh_header()

    def _gen_progress(self, i: int, n: int, msg: str) -> None:
        self.bar.setRange(0, max(1, n))
        self.bar.setValue(i)
        if msg:
            if getattr(self, "_top_texts", None):
                self._top_texts["gen"] = f"Parar · {i + 1}/{n}" if n else "Parar"
                self._top_texts["gen_short"] = f"{i + 1}/{n}" if n else ""
                self._compact_top()
            self.ws.bottom.show_message(f"Comunidade: {msg} ({i + 1}/{n})", 60000)

    def _gen_done(self, res: dict) -> None:
        w = self.worker
        self.worker = None
        if w is not None:
            w.wait(2000)
            w.deleteLater()
        self.bar.hide()
        text = f"{res.get('done', 0)} textos escritos"
        if res.get("rejected"):
            text += f", {res['rejected']} recusados pela verificação (nada publicado no lugar)"
        if res.get("error"):
            text += f". Problema: {res['error']}"
        self.session_notes.append(("processamento", text))
        auto = getattr(self, "_auto_gen", False)
        import time
        first_error = bool(auto and res.get("error") and not getattr(self, "_auto_error_shown", False))
        if auto and res.get("error"):
            self._auto_retry_at = time.monotonic() + 3600  # sem insistir: tenta de novo daqui a uma hora
            self._auto_error_shown = True
        elif res.get("done"):
            self._auto_error_shown = False
        if self.ensure_store().meta("notif_processamento", "1") == "1" and not self._silent() and \
                (not auto or res.get("done") or first_error):
            if self.isVisible():
                self.toast("Comunidade: " + text, 12000)
            else:
                self.ws.bottom.show_message("Comunidade: " + text, 15000)
        if self.isVisible():
            self.refresh(keep_scroll=True)
        else:
            self.refresh_header()
        # sobrou fila que já venceu? continua sozinho (mas não insiste se deu erro: tenta no próximo avanço)
        if auto and res.get("done") and not res.get("error") and not res.get("cancelled"):
            QTimer.singleShot(3000, self, self._maybe_autogen)

    # ---- ações gerais ---------------------------------------------------------------------------
    def action(self, what: str) -> None:
        from ...community import forum, interviews as iv, petitions as pet, theories as th
        from ..widgets import error
        s = self.ensure_store()
        cmd, _, arg = what.partition("|")
        try:
            if cmd == "arquivar_topico":
                forum.set_thread_status(s, arg, "arquivado")
            elif cmd == "fixar_topico":
                forum.set_thread_status(s, arg, "fixado")
            elif cmd == "desafixar_topico":
                forum.set_thread_status(s, arg, "aberto")
            elif cmd in ("encerrar", "arquivar_peticao", "reabrir"):
                st = {"encerrar": "encerrada", "arquivar_peticao": "arquivada", "reabrir": "aberta"}[cmd]
                if cmd == "reabrir" and not confirm(self, "Reabrir petição", "A reabertura fica registrada no "
                                                                             "histórico.", "Reabrir"):
                    return
                pet.set_status(s, arg, st)
            elif cmd == "ocultar_comentario":
                gen.hide_comment(s, arg, True)
            elif cmd == "mostrar_comentario":
                gen.hide_comment(s, arg, False)
            elif cmd == "ocultar_post":
                s.x("UPDATE posts SET status = 'oculto' WHERE uid = ?", (arg,))
            elif cmd == "mostrar_post":
                s.x("UPDATE posts SET status = 'visivel' WHERE uid = ?", (arg,))
            elif cmd == "config":
                self.go("config")
                return
            elif cmd == "capsula":
                uid = th.capture(s, f"Cápsula manual · {when(s.sim_time())}", "guardada pelo autor")
                if uid:
                    self.go("capsula", uid)
                else:
                    self.toast("Nada para guardar ainda: cápsulas guardam teorias e posições.")
                return
            elif cmd == "publicar_entrevista":
                n = iv.publish(s, arg)
                self.toast(f"{n} resposta(s) publicadas no fio da entrevista.")
            elif cmd == "fechar_perguntas":
                s.x("UPDATE interviews SET status = 'respondida' WHERE uid = ?", (arg,))
            elif cmd == "fechar_enquete":
                s.x("UPDATE polls SET status = 'encerrada' WHERE uid = ?", (arg,))
            elif cmd == "fechar_debate":
                s.x("UPDATE debates SET status = 'encerrado' WHERE uid = ?", (arg,))
            elif cmd == "seguir_topico":
                self.follow_thread(arg)
            elif cmd == "cancelar_evento":
                from ...community import events as evm
                if confirm(self, "Cancelar evento", "O evento fica no histórico como cancelado.", "Cancelar evento"):
                    evm.cancel_event(s, arg)
            elif cmd == "nova_premiacao":
                from ...community import events as evm
                uid = evm.create_award(s, f"Prêmio dos leitores · {when(s.sim_time())[:10]}", self.current_work(), 3)
                if uid:
                    self.go("premiacao", uid)
                else:
                    self.toast("Ainda não há disputa real: cada categoria precisa de pelo menos dois indicados.")
                return
            elif cmd == "aprovar_wiki":
                culture.approve_revision(s, arg)
                self.toast("Revisão aprovada como referência da Wiki (continua sendo texto de fã).")
            elif cmd in COMPOSE:
                self.go(cmd, arg or None)
                return
        except ValueError as exc:
            error(self, "Não foi possível", str(exc).capitalize() + ".")
        self.refresh(keep_scroll=True)

    def follow_thread(self, uid: str) -> None:
        import json
        s = self.ensure_store()
        try:
            cur = set(json.loads(s.meta("topicos_seguidos", "[]") or "[]"))
        except ValueError:
            cur = set()
        cur.symmetric_difference_update({uid})
        s.set_meta("topicos_seguidos", json.dumps(sorted(cur)))
        self.toast("Você vai receber notificações deste tópico." if uid in cur else "Você deixou de seguir o tópico.")

    def followed_threads(self) -> set[str]:
        import json
        try:
            return set(json.loads(self.ensure_store().meta("topicos_seguidos", "[]") or "[]"))
        except ValueError:
            return set()

    def _compact_top(self) -> None:
        """Cabeçalho em telas estreitas (ou janela pela metade): os botões ficam só com ícone e a dica diz o
        resto; “← Escrivaninha” e o selo “Simulada · offline” nunca somem nem são cortados."""
        t = getattr(self, "_top_texts", None)
        if not t:
            return
        w = self.width() / theme.scale()  # com letras maiores, compacta mais cedo
        tight, tighter = w < 1280, w < 1080
        self.clock_btn.setText("" if tight else t["clock"])
        self.clock_btn.setToolTip(f"Simulação ({t['clock']}): relógio, ritmo, população, IA e fila")
        self.pause_btn.setText("" if tight else t["pause"])
        self.pause_btn.setToolTip(f"{t['pause']} a comunidade")
        self.gen_btn.setText(t["gen_short"] if tight else t["gen"])
        self.adv.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if tight
                                    else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.brand.setVisible(not tighter)
        self.search.setMinimumWidth(110 if tighter else 160)
        for b in (self.back_btn, self.sim_chip):
            b.setMinimumWidth(b.sizeHint().width())

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._compact_top()
        # páginas com coluna lateral se refazem quando a largura cruza o limite (ex.: ao abrir ou maximizar)
        built = getattr(self, "_built_wide", None)
        if built is not None and built != self.wide() and self.stack.currentWidget() is self.pg:
            self._built_wide = None
            QTimer.singleShot(0, self, lambda: self.refresh(keep_scroll=True))
        if self.toast_w.isVisible():
            self.toast_w.move(max(8, (self.width() - self.toast_w.width()) // 2),
                              self.height() - self.toast_w.height() - 18)

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic == "publications" and self.isVisible():
            QTimer.singleShot(0, self, self.refresh)


__all__ = ["CommunityView", "AREAS", "Area", "polish"]
