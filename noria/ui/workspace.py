"""Espaço de trabalho de um projeto aberto: atividades, painéis, área central e inspetor."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QProgressBar, QSplitter,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..core.config import Config
from ..core.project import Project
from ..core.text import fold, format_int
from . import icons
from .editor.textformat import EditorStyle
from .theme import theme
from .widgets import ElidedLabel, confirm, info

Ref = tuple

# Barra geral do programa: (chave, ícone, rótulo, explicação). None = divisória.
ACTIVITIES = [
    ("desk", "feather", "Escrivaninha", "Começar ou continuar a escrever: textos recentes, rascunhos e obras"),
    ("manuscript", "book", "Manuscritos", "Livros, capítulos, cenas e textos livres (Ctrl+2)"),
    ("encyclopedia", "library", "Enciclopédia", "Personagens, lugares e tudo do universo (Ctrl+3)"),
    ("timeline", "calendar-range", "Cronologia", "Linha do tempo do universo (Ctrl+5)"),
    ("notes", "sticky-note", "Notas", "Notas, ideias e pesquisas (Ctrl+4)"),
    ("gallery", "images", "Galeria", "Imagens e arquivos do projeto (Ctrl+6)"),
    None,
    ("publications", "book-text", "Publicações", "Preparar, publicar e reler edições (Ctrl+8)"),
    ("community", "users", "Comunidade", "Comunidade simulada e offline: leitores fictícios (Ctrl+9)"),
    None,
    ("search", "search", "Pesquisa", "Pesquisa privada em todo o projeto (Ctrl+Shift+F)"),
]
INBOX_HIDDEN = {"encyclopedia", "timeline", "notes", "gallery", "publications", "community", "overview"}


def name_of_view(v: QWidget) -> str:
    return v.__class__.__name__.replace("View", "").lower()


class ProjectBridge(QObject):
    """Converte os avisos do núcleo em sinais Qt."""
    event = Signal(str, dict)

    def __call__(self, topic: str, data: dict) -> None:
        self.event.emit(topic, data)


class ActivityBar(QWidget):
    """Barra geral: ícones com nome (ou só ícones, recolhida), Configurações no rodapé."""
    activated = Signal(str)

    WIDE, NARROW = 186, 58

    def __init__(self, parent: QWidget | None = None, compact: bool = False) -> None:
        super().__init__(parent)
        from PySide6.QtWidgets import QPushButton
        self.setObjectName("NavBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 10)
        lay.setSpacing(1)
        self.brand = QWidget()
        bl = QHBoxLayout(self.brand)
        bl.setContentsMargins(18, 2, 10, 12)
        bl.setSpacing(8)
        self.logo = QLabel()
        self.logo.setPixmap(icons.logo_pixmap(22, 2.0))
        bl.addWidget(self.logo)
        self.brand_text = QLabel("NÓRIA")
        self.brand_text.setProperty("role", "section")
        bl.addWidget(self.brand_text, 1)
        lay.addWidget(self.brand)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        self.labels: dict[str, str] = {}
        self.dividers: list[QWidget] = []
        for item in ACTIVITIES:
            if item is None:
                line = QWidget()
                line.setFixedHeight(13)
                ll = QVBoxLayout(line)
                ll.setContentsMargins(16, 6, 16, 6)
                bar = QWidget()
                bar.setFixedHeight(1)
                bar.setObjectName("ActivityDivider")
                bar.setStyleSheet(f"background: {theme['border_soft']};")
                ll.addWidget(bar)
                lay.addWidget(line)
                self.dividers.append(line)
                continue
            key, icon_name, text, tip = item
            b = self._make(key, icon_name, text, tip, checkable=True)
            self.group.addButton(b)
            lay.addWidget(b)
        lay.addStretch(1)
        self.settings_menu_btn = self._make("settings", "settings", "Configurações",
                                            "Aparência e temas, preferências, projeto, painel e lixeira",
                                            checkable=False)
        lay.addWidget(self.settings_menu_btn)
        self.buttons["trash"] = self.settings_menu_btn  # a lixeira mora no menu de Configurações
        self.collapse = self._make("collapse", "panel-left-close", "Recolher", "Recolher ou expandir esta barra",
                                   checkable=False)
        lay.addWidget(self.collapse)
        self.compact = False
        self.set_compact(compact)
        theme.changed.connect(self._restyle)

    def _make(self, key: str, icon_name: str, text: str, tip: str, checkable: bool):
        from PySide6.QtWidgets import QPushButton
        b = QPushButton(text)
        b.setProperty("kind", "nav")
        b.setIcon(icons.icon(icon_name))
        b.setIconSize(QSize(18, 18))
        b.setToolTip(f"<b>{text}</b><br>{tip}")
        b.setCheckable(checkable)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _=False, k=key: self.activated.emit(k))
        self.buttons[key] = b
        self.labels[key] = text
        return b

    def set_compact(self, on: bool) -> None:
        self.compact = on
        self.setFixedWidth(self.NARROW if on else self.WIDE)
        self.brand_text.setVisible(not on)
        self.brand.layout().setContentsMargins(18 if not on else 18, 2, 10, 12)
        for key, b in self.buttons.items():
            if key == "trash":
                continue
            b.setText("" if on else self.labels.get(key, ""))
            b.setProperty("compact", "true" if on else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        self.collapse.setIcon(icons.icon("panel-left-open" if on else "panel-left-close"))
        self.collapse.setText("" if on else "Recolher")

    def _restyle(self) -> None:
        for line in self.dividers:
            bar = line.findChild(QWidget, "ActivityDivider")
            if bar is not None:
                bar.setStyleSheet(f"background: {theme['border_soft']};")

    def set_available(self, key: str, on: bool) -> None:
        b = self.buttons.get(key)
        if b is not None and key != "trash":
            b.setVisible(on)

    def set_current(self, key: str) -> None:
        b = self.buttons.get(key)
        if b is not None and b.isCheckable():
            b.setChecked(True)


class BottomBar(QWidget):
    savedChanged = Signal(str, str)

    def __init__(self, ws: "Workspace") -> None:
        super().__init__(ws)
        self.ws = ws
        self.setObjectName("BottomBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(26)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 8, 0)
        lay.setSpacing(10)
        self.save_dot = QLabel()
        self.save_dot.setFixedSize(8, 8)
        lay.addWidget(self.save_dot)
        self.save_label = QLabel("Tudo salvo")
        lay.addWidget(self.save_label)
        self.message = ElidedLabel("")  # mensagens longas terminam em "…" (texto inteiro na dica)
        lay.addWidget(self.message, 1)
        self.counts = QLabel("")
        lay.addWidget(self.counts)
        self.goal_label = QLabel("")
        lay.addWidget(self.goal_label)
        self.goal_bar = QProgressBar()
        self.goal_bar.setFixedWidth(80)
        self.goal_bar.setTextVisible(False)
        lay.addWidget(self.goal_bar)
        self.zoom = QToolButton()
        self.zoom.setToolTip("Zoom do editor (Ctrl+roda do mouse). Clique para voltar a 100%.")
        self.zoom.clicked.connect(lambda: ws.set_zoom(100))
        lay.addWidget(self.zoom)
        self._msg_timer = QTimer(self, singleShot=True, interval=5000)
        self._msg_timer.timeout.connect(lambda: self.message.setText(""))
        self.set_saved("saved")
        theme.changed.connect(self._retheme)

    def _retheme(self) -> None:
        self.set_saved(self._state)

    def set_saved(self, state: str, when: str = "") -> None:
        self._state = state
        colors = {"saved": theme["success"], "dirty": theme["warning"], "saving": theme["info"],
                  "error": theme["danger"]}
        texts = {"saved": "Tudo salvo" + (f" · {when}" if when else ""), "dirty": "Alterações pendentes…",
                 "saving": "Salvando…", "error": "Erro ao salvar!"}
        self.save_dot.setStyleSheet(f"background: {colors.get(state, theme['muted'])}; border-radius: 4px;")
        self.save_label.setText(texts.get(state, state))
        self.savedChanged.emit(state, texts.get(state, state))

    def show_message(self, text: str, ms: int = 5000) -> None:
        self.message.setText(text)
        self._msg_timer.start(ms)

    def set_counts(self, text: str) -> None:
        self.counts.setText(text)

    def set_goal(self, today: int, goal: int) -> None:
        if goal > 0:
            self.goal_label.setText(f"Hoje: {format_int(today)} / {format_int(goal)}")
            self.goal_bar.setMaximum(goal)
            self.goal_bar.setValue(min(today, goal))
            self.goal_bar.setProperty("state", "done" if today >= goal else "")
            self.goal_bar.style().unpolish(self.goal_bar)
            self.goal_bar.style().polish(self.goal_bar)
            self.goal_bar.show()
            self.goal_bar.setToolTip(f"Meta diária: {format_int(goal)} palavras")
        else:
            self.goal_label.setText(f"Hoje: {format_int(today)} palavras")
            self.goal_bar.hide()

    def set_zoom(self, zoom: int) -> None:
        self.zoom.setText(f"{zoom}%")


class Workspace(QWidget):
    refChanged = Signal(tuple)

    def __init__(self, main, project: Project, config: Config) -> None:
        super().__init__(main)
        self.main = main
        self.project = project
        self.config = config
        self.setObjectName("Workspace")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.bridge = ProjectBridge()
        project.listeners.append(self.bridge)
        self.bridge.event.connect(self._on_event)
        self.history: list[Ref] = []
        self.hpos = -1
        self.current: Ref = ("overview",)
        self.focus_mode = False
        self._pre_focus: dict[str, bool] = {}
        self._names_cache: list[tuple[str, int]] | None = None
        self._names_folded: dict[str, int] | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root.addLayout(body, 1)
        self._mode: str | None = None
        self._saved_vis: dict | None = None
        self._nav_pref = config.get("window", {}).get("nav_compact")  # None = automático
        self.activity = ActivityBar(self, compact=bool(self._nav_pref))
        self.activity.activated.connect(self.on_activity)
        body.addWidget(self.activity)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(1)
        body.addWidget(self.splitter, 1)

        self.left = QStackedWidget()
        self.left.setProperty("panel", "side")
        self.left.setMinimumWidth(200)
        self.center = QStackedWidget()
        self.center.setProperty("panel", "center")
        self.center.setMinimumWidth(380)
        from .inspector.inspector import Inspector
        self.inspector = Inspector(self)
        self.inspector.setMinimumWidth(230)
        self.splitter.addWidget(self.left)
        self.splitter.addWidget(self.center)
        self.splitter.addWidget(self.inspector)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)

        self.bottom = BottomBar(self)
        root.addWidget(self.bottom)

        self.panels: dict[str, QWidget] = {}
        self.views: dict[str, QWidget] = {}
        self._refresh_goal_timer = QTimer(self, singleShot=True, interval=500)
        self._refresh_goal_timer.timeout.connect(self.refresh_goal)

        from ..services import desk as _desk
        self.inbox = _desk.is_inbox(project)
        for key in ("publications", "community"):
            self.activity.set_available(key, self.feature_ready(key))
        if self.inbox:
            for key in INBOX_HIDDEN:
                self.activity.set_available(key, False)
            for line in self.activity.dividers[:-1]:
                line.hide()
        self._restore_layout()
        self.bottom.set_zoom(self.zoom())
        self.refresh_goal()
        QTimer.singleShot(300, self, self.sync_community)  # entrega o que ficou pendente (ex.: queda de energia)
        QTimer.singleShot(2500, self, self.start_community_life)  # tempo real: alcança o tempo em que ficou fechado
        if self.project.unclean_shutdown:
            QTimer.singleShot(400, self, lambda: self.bottom.show_message(
                "O NÓRIA não foi fechado corretamente da última vez. Seus textos foram recuperados.", 12000))

    # ---- layout ------------------------------------------------------------------
    def _restore_layout(self) -> None:
        sizes = self.config.get("window", {}).get("splitter")
        total = max(self.width(), 1200)
        if not sizes or len(sizes) != 3:
            k = min(1.25, theme.scale())  # letras maiores pedem painéis um pouco mais largos
            left = int((250 if total < 1500 else 280) * k)
            right = int((270 if total < 1500 else 310) * k)
            sizes = [left, total - left - right, right]
        self.splitter.setSizes(sizes)
        win = self.config.get("window", {})
        self.left.setVisible(win.get("left_visible", True))
        self.inspector.setVisible(win.get("right_visible", True))
        panel = win.get("panel", "manuscript")
        if self.inbox:
            panel = "manuscript"
        self.show_panel(panel if panel in ("manuscript", "encyclopedia", "notes", "timeline", "gallery", "search")
                        else "manuscript")

    def feature_ready(self, key: str) -> bool:
        """Ambientes da expansão só aparecem quando existem de verdade (nada de telas vazias de enfeite)."""
        if getattr(self, "inbox", False):
            return False
        if key == "publications":
            return True
        if key == "community":
            from ..services import community_link as cl
            return cl.project_enabled(self.project)
        return False

    def refresh_environments(self) -> None:
        for key in ("publications", "community"):
            self.activity.set_available(key, self.feature_ready(key))
        if self.feature_ready("community"):
            QTimer.singleShot(0, self, self.start_community_life)

    def start_community_life(self) -> None:
        """A comunidade vive no tempo real mesmo fora da tela dela (sem nada rodar com o NÓRIA fechado)."""
        if not self.feature_ready("community"):
            return
        try:
            v = self.view("community")
            if not v._life.isActive():
                v.start_life()
        except Exception:  # noqa: BLE001 — a comunidade nunca atrapalha a escrita
            import traceback
            traceback.print_exc()

    def save_layout(self) -> None:
        win = dict(self.config.get("window", {}))
        sizes = self.splitter.sizes()
        if self.left.isVisible() and self.inspector.isVisible() and all(s > 0 for s in sizes):
            win["splitter"] = sizes
        roomy = self._saved_vis
        win["left_visible"] = (roomy["left"] if roomy else self.left.isVisible()) if not self.focus_mode \
            else self._pre_focus.get("left", True)
        win["right_visible"] = ((roomy["right"] if roomy else self.inspector.isVisible()) if not self.focus_mode
                                else self._pre_focus.get("right", True))
        win["nav_compact"] = self._nav_pref
        win["panel"] = self.current_panel()
        self.config.set("window", win)

    def current_panel(self) -> str:
        w = self.left.currentWidget()
        for k, v in self.panels.items():
            if v is w:
                return k
        return "manuscript"

    def toggle_left(self) -> None:
        self.left.setVisible(not self.left.isVisible())
        self._auto_nav()

    def toggle_right(self) -> None:
        self.inspector.setVisible(not self.inspector.isVisible())
        self._auto_nav()

    def _auto_nav(self) -> None:
        """Sem preferência do autor, a barra geral se recolhe sozinha quando o espaço aperta."""
        if self._nav_pref is not None:
            return
        left, right, w = self.left.isVisible(), self.inspector.isVisible(), self.width() / theme.scale()
        want = (left and right and w < 1560) or ((left or right) and w < 1180) or w < 1100
        if want != self.activity.compact:
            self.activity.set_compact(want)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._auto_nav()

    # ---- painéis e atividades ------------------------------------------------------------
    def panel(self, name: str) -> QWidget:
        if name not in self.panels:
            from .panels import encyclopedia_panel, gallery_panel, manuscript_panel, notes_panel, search_panel, \
                timeline_panel
            cls = {"manuscript": manuscript_panel.ManuscriptPanel, "encyclopedia": encyclopedia_panel.EncyclopediaPanel,
                   "notes": notes_panel.NotesPanel, "timeline": timeline_panel.TimelinePanel,
                   "gallery": gallery_panel.GalleryPanel, "search": search_panel.SearchPanel}[name]
            w = cls(self)
            self.panels[name] = w
            self.left.addWidget(w)
        return self.panels[name]

    def show_panel(self, name: str) -> QWidget:
        w = self.panel(name)
        self.left.setCurrentWidget(w)
        self.left.setVisible(True)
        self.activity.set_current(name)
        self._auto_nav()
        return w

    def settings_menu(self) -> None:
        """Configurações e ferramentas administrativas, fora do caminho da escrita."""
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        acts = self.main.actions
        for key in ("appearance", "dark", None, "prefs", "project_settings", None, "go_overview", "backups",
                    "go_trash"):
            if key is None:
                m.addSeparator()
            elif key in acts and acts[key].isVisible():
                m.addAction(acts[key])
        b = self.activity.buttons["settings"]
        m.exec(b.mapToGlobal(b.rect().topRight()))

    def on_activity(self, key: str) -> None:
        if key == "collapse":
            self._nav_pref = not self.activity.compact
            self.activity.set_compact(self._nav_pref)
            self.save_layout()
            return
        if key == "settings":
            self.settings_menu()
            return
        if key == "desk":
            self.open(("desk",))
            return
        if key == "overview":
            self.open(("overview",))
            self.activity.set_current("overview")
        elif key == "trash":
            self.open(("trash",))
        elif key == "theme":
            self.main.toggle_theme()
        elif key == "settings":
            self.main.project_settings()
        elif key == "timeline":
            self.show_panel("timeline")
            if self.current[0] not in ("timeline", "event"):
                self.open(("timeline",))
        elif key == "gallery":
            self.show_panel("gallery")
            if self.current[0] not in ("gallery", "media"):
                self.open(("gallery",))
        elif key == "search":
            p = self.show_panel("search")
            p.focus_search()
        elif key == "manuscript" and self.current[0] not in ("node", "reader"):
            self.show_panel("manuscript")
            from ..services import desk as _desk
            last = _desk.last_document(self.project)
            if last:
                self.open(("node", last))
            else:
                books = self.project.manuscript.books()
                self.open(("node", books[0]["id"]) if books else ("desk",))
            self.activity.set_current("manuscript")
        elif key in ("publications", "community"):
            self.open_environment(key)
        else:
            if self.left.isVisible() and self.current_panel() == key:
                self.left.setVisible(False)
                return
            self.show_panel(key)

    # ---- vistas centrais -----------------------------------------------------
    def view(self, name: str) -> QWidget:
        if name not in self.views:
            from .views import (container_view, document_view, entry_view, gallery_view, note_view,
                                overview_view, timeline_view, trash_view)
            from .views import desk_view, reader_view
            cls = {"overview": overview_view.OverviewView, "document": document_view.DocumentView,
                   "container": container_view.ContainerView, "entry": entry_view.EntryView,
                   "category": entry_view.CategoryView, "note": note_view.NoteView,
                   "timeline": timeline_view.TimelineView, "gallery": gallery_view.GalleryView,
                   "trash": trash_view.TrashView, "desk": desk_view.DeskView,
                   "reader": reader_view.ReaderView}.get(name)
            if cls is None:
                cls = self.extra_view_class(name)
            w = cls(self)
            self.views[name] = w
            self.center.addWidget(w)
        return self.views[name]

    def current_view(self) -> QWidget | None:
        return self.center.currentWidget()

    def commit(self) -> bool:
        """Grava o que estiver pendente na vista atual. Devolve False se falhar."""
        ok = True
        for v in list(self.views.values()):
            fn = getattr(v, "commit", None)
            if fn:
                try:
                    fn()
                except Exception as exc:  # pragma: no cover - disco cheio etc.
                    ok = False
                    self.bottom.set_saved("error")
                    from .widgets import error
                    error(self, "Não foi possível salvar", f"{exc}\n\nSeu texto continua na tela. Tente novamente "
                                                           "ou copie-o para outro lugar.")
        self.inspector.commit()
        return ok

    def open(self, ref: Ref, push: bool = True, **kw: Any) -> None:
        ref = tuple(ref)
        if not ref:
            return
        if not self.commit():
            return
        kind = ref[0]
        p = self.project
        if kind == "node":
            node = p.manuscript.get(ref[1])
            if not node or not p.manuscript.is_active(ref[1]):
                self.bottom.show_message("Esse item não existe mais (talvez esteja na lixeira).")
                return
            v = self.view("container" if node["kind"] in ("book", "part", "folder") else "document")
        elif kind == "entry":
            if not p.encyclopedia.get(ref[1]) or not p.encyclopedia.is_active(ref[1]):
                self.bottom.show_message("Esse registro não existe mais (talvez esteja na lixeira).")
                return
            v = self.view("entry")
        elif kind == "category":
            v = self.view("category")
        elif kind == "note":
            n = p.notes.get(ref[1])
            if not n or not p.notes.is_active(ref[1]) or n["kind"] != "note":
                self.bottom.show_message("Essa nota não existe mais.")
                return
            v = self.view("note")
        elif kind in ("timeline", "event"):
            v = self.view("timeline")
        elif kind in ("gallery", "media"):
            v = self.view("gallery")
        elif kind == "trash":
            v = self.view("trash")
        elif kind == "desk":
            v = self.view("desk")
        elif kind == "reader":
            if not p.manuscript.get(ref[1]) or not p.manuscript.is_active(ref[1]):
                return
            v = self.view("reader")
        elif kind in self.extra_kinds():
            v = self.view(self.extra_kinds()[kind])
        else:
            v = self.view("overview")
            ref = ("overview",)
        if name_of_view(v) != "document":
            self.bottom.set_counts("")
        self._set_mode("community" if kind == "community" else kind if kind in ("desk", "reader") else None)
        v.load(ref, **kw)
        changed = self.center.currentWidget() is not v or tuple(self.current) != ref
        self.center.setCurrentWidget(v)
        if changed and not self.focus_mode:
            self._fade_in(v)
        self.current = ref
        self.inspector.show_for(ref)
        if push:
            if self.hpos < len(self.history) - 1:
                self.history = self.history[: self.hpos + 1]
            if not self.history or self.history[-1] != ref:
                self.history.append(ref)
                if len(self.history) > 100:
                    self.history = self.history[-100:]
            self.hpos = len(self.history) - 1
        for name in ("manuscript", "encyclopedia", "notes", "gallery", "timeline"):
            panel = self.panels.get(name)
            if panel is not None and hasattr(panel, "select_ref"):
                panel.select_ref(ref)
        if kind in ("node", "entry", "note", "category"):
            p.set_setting("last_ref", list(ref))
        if kind == "node":
            node = p.manuscript.get(ref[1]) or {}
            if node.get("kind") not in ("book", "folder"):
                self.config.set("last_session", {"path": str(p.folder), "ref": list(ref), "title": node.get("title", ""),
                                                 "project": p.name, "inbox": self.inbox})
        if kind in ("node", "reader"):
            self.activity.set_current("manuscript")
        elif kind in ("publications", "edition"):
            self.activity.set_current("publications")
        elif kind in ("entry", "category"):
            self.activity.set_current("encyclopedia")
        elif kind == "note":
            self.activity.set_current("notes")
        elif kind in ("timeline", "event"):
            self.activity.set_current("timeline")
        elif kind in ("gallery", "media"):
            self.activity.set_current("gallery")
        self._auto_nav()
        self.refChanged.emit(ref)
        self.main.update_actions()

    def _set_mode(self, mode: str | None) -> None:
        """Escrivaninha e comunidade ocupam a tela toda: os painéis do projeto saem e voltam como estavam.
        Na comunidade a barra geral também sai — a navegação dela assume (e há um botão para voltar)."""
        if mode == self._mode:
            return
        if self._mode is None and mode is not None and not self.focus_mode:
            self._saved_vis = {"left": self.left.isVisible(), "right": self.inspector.isVisible()}
        if mode is not None:
            self.left.hide()
            self.inspector.hide()
        community = mode == "community"
        self.activity.setVisible(not community and not self.focus_mode)
        self.bottom.setVisible(not community and not self.focus_mode)
        if mode is None and self._saved_vis is not None:
            self.left.setVisible(self._saved_vis["left"])
            self.inspector.setVisible(self._saved_vis["right"])
            self._saved_vis = None
        self._mode = mode
        if mode == "desk":
            self.activity.set_current("desk")

    def _fade_in(self, w: QWidget) -> None:
        """Transição discreta ao trocar de tela."""
        if w.graphicsEffect() is not None:
            return
        eff = QGraphicsOpacityEffect(w)
        eff.setOpacity(0.4)
        w.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", w)
        anim.setDuration(130)
        anim.setStartValue(0.4)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: w.setGraphicsEffect(None))
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def back(self) -> None:
        if self.hpos > 0:
            self.hpos -= 1
            self.open(self.history[self.hpos], push=False)

    def forward(self) -> None:
        if self.hpos < len(self.history) - 1:
            self.hpos += 1
            self.open(self.history[self.hpos], push=False)

    def restore_last(self) -> None:
        last = self.project.setting("last_ref")
        if last:
            ref = tuple(last)
            info_ = self.project.item_info(ref[0], ref[1]) if len(ref) > 1 and ref[0] != "category" else None
            if info_ and info_["active"]:
                self.open(ref)
                return
        self.open(("desk",))

    # ---- ambientes da expansão (publicações, comunidade) -----------------------------
    def extra_kinds(self) -> dict[str, str]:
        """Tipos de referência das telas da expansão → nome da vista."""
        return {"publications": "publications", "edition": "edition", "community": "community"}

    def extra_view_class(self, name: str):
        from .views import community_view, publications_view
        return {"publications": publications_view.PublicationsView,
                "edition": publications_view.EditionView, "community": community_view.CommunityView}[name]

    def open_environment(self, key: str) -> None:
        if not self.feature_ready(key):
            self.bottom.show_message("Este ambiente não está disponível para este projeto.")
            return
        if key == "publications":
            self.open(("publications",))
            self.activity.set_current("publications")
        elif key == "community":
            self.open(("community", "inicio"))
            self.activity.set_current("community")

    def prepare_publication(self, node_id: int | None = None, item_id: int | None = None) -> None:
        if not self.feature_ready("publications"):
            self.bottom.show_message("A caixa de entrada não publica: leve o texto para um projeto antes.")
            return
        self.commit()
        sel = None
        v = self.current_view()
        if node_id is not None and getattr(v, "node_id", None) == node_id and hasattr(v, "editor"):
            c = v.editor.textCursor()
            if c.hasSelection() and v.editor.isVisible():
                sel = (c.selectionStart(), c.selectionEnd())
        from .dialogs.prepare_publication import PrepareDialog
        from .widgets import error
        from .widgets.common import exec_dialog
        try:
            d = PrepareDialog(self.main, self, node_id, sel, item_id)
        except ValueError as exc:
            error(self, "Não foi possível preparar", str(exc).capitalize() + ".")
            return
        if exec_dialog(d) != d.DialogCode.Accepted:
            return
        if d.result_version:
            delivered = self.sync_community()
            msg = "Publicado localmente."
            if delivered:
                msg += " A edição já está disponível para os leitores simulados."
            self.bottom.show_message(msg, 8000)
            self.open(("edition", d.result_version))
        elif d.result_item:
            self.bottom.show_message("Guardado na fila de publicação (nada foi publicado).", 8000)
            self.open(("publications",))

    def sync_community(self) -> int:
        """Entrega pendências da outbox à comunidade. Uma falha aqui nunca atrapalha a escrita."""
        from ..services import community_link as cl
        try:
            ok, _fail = cl.sync(self.project, self.config)
            return ok
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            self.bottom.show_message(f"Comunidade indisponível agora ({exc}). A publicação ficou guardada e será "
                                     "entregue depois.", 10000)
            return 0

    # ---- eventos do projeto ----------------------------------------------------
    def _on_event(self, topic: str, data: dict) -> None:
        if topic in ("entries", "entry", "categories"):
            self._names_cache = None
            self._names_folded = None
        if topic in ("content", "settings"):
            self._refresh_goal_timer.start()
        for w in list(self.panels.values()) + list(self.views.values()) + [self.inspector]:
            fn = getattr(w, "on_project_event", None)
            if fn:
                try:
                    fn(topic, data)
                except RuntimeError:
                    pass

    def refresh_goal(self) -> None:
        self.bottom.set_goal(self.project.stats.today(), int(self.project.setting("daily_goal") or 0))

    # ---- editor ------------------------------------------------------------
    def zoom(self) -> int:
        return int(self.config.get("editor_zoom", 100) or 100)

    def set_zoom(self, value: int) -> None:
        value = max(50, min(250, int(value)))
        self.config.set("editor_zoom", value)
        self.bottom.set_zoom(value)
        for v in self.views.values():
            fn = getattr(v, "apply_editor_style", None)
            if fn:
                fn()

    def editor_style(self) -> EditorStyle:
        return EditorStyle.from_settings(self.project.setting("editor"), self.project.setting("separator"),
                                         self.zoom())

    def link_names(self) -> list[str]:
        if self._names_cache is None:
            self._names_cache = self.project.encyclopedia.names()
            self._names_folded = {fold(n): i for n, i in self._names_cache}
        return sorted({n for n, _ in self._names_cache}, key=fold)

    def link_exists(self, name: str) -> bool:
        if self._names_folded is None:
            self.link_names()
        return fold(name.strip()) in (self._names_folded or {})

    def open_link(self, name: str) -> None:
        e = self.project.encyclopedia.find_by_name(name)
        if e:
            self.open(("entry", e["id"]))
            return
        from .dialogs.simple import choose_category
        cat = choose_category(self, self.project, f"“{name}” ainda não existe na enciclopédia. "
                                                  "Criar um registro com esse nome em qual categoria?")
        if cat:
            eid = self.project.encyclopedia.create(cat, name)
            self.open(("entry", eid))

    # ---- criação rápida ----------------------------------------------------------
    def new_node(self, kind: str, parent_id: int | None = None, after_id: int | None = None,
                 title: str | None = None) -> int | None:
        m = self.project.manuscript
        try:
            nid = m.create(kind, parent_id, title, after_id=after_id)
        except ValueError as exc:
            info(self, "Não é possível criar aqui", str(exc).capitalize() + ".")
            return None
        self.open(("node", nid))
        panel = self.panels.get("manuscript")
        if panel is not None:
            QTimer.singleShot(50, self, lambda: panel.select_ref(("node", nid), edit=kind in ("book", "part", "folder")))
        return nid

    def smart_parent(self, kind: str) -> int | None:
        """Escolhe onde criar algo novo a partir do item aberto."""
        m = self.project.manuscript
        cur = self.current
        node = m.get(cur[1]) if cur[0] == "node" else None
        wanted = {"chapter": ("part", "book"), "scene": ("chapter",), "part": ("book",),
                  "draft": ("folder",), "text": ("folder",), "folder": ("folder",)}.get(kind, ())
        chain = []
        if node:
            chain = [node] + list(reversed(m.ancestors(node["id"])))
        for n in chain:
            if n["kind"] in wanted:
                return n["id"]
        if kind in ("draft", "text", "folder", "book"):
            return None
        for info_ in m.flat("manuscript"):
            if info_.kind in wanted:
                return info_.id
        return None

    def create_kind(self, kind: str) -> None:
        if kind == "chapter":
            from ..services import desk as _desk
            if self.inbox:
                self.main.free_write()
                return
            cur = self.current[1] if self.current[0] in ("node", "reader") and len(self.current) > 1 else None
            parent, after = _desk.next_chapter_target(self.project, cur)
            if parent is None:
                from .widgets import ask_text
                name = ask_text(self, "Novo capítulo", "Ainda não há um livro neste projeto. Nome do livro:",
                                "Livro 1")
                if not name:
                    return
                parent = self.project.manuscript.create("book", None, name)
            title = None
            if after is not None:  # nome sugerido pela ordem, não pelo título dos outros
                sibs = [c["id"] for c in self.project.manuscript.children(parent) if c["kind"] == "chapter"]
                if after in sibs:
                    title = f"Capítulo {sibs.index(after) + 2}"
            self.show_panel("manuscript")
            self.new_node("chapter", parent, after_id=after, title=title)
            return
        if kind in ("book", "part", "chapter", "scene", "draft", "text", "folder"):
            parent = self.smart_parent(kind)
            if kind in ("chapter", "part") and parent is None:
                parent = self.project.manuscript.create("book", None, "Novo livro")
            if kind == "scene" and parent is None:
                book = self.smart_parent("chapter") or self.project.manuscript.create("book", None, "Novo livro")
                parent = self.project.manuscript.create("chapter", book)
            self.show_panel("manuscript")
            self.new_node(kind, parent)
        elif kind == "note":
            self.show_panel("notes").new_note("anotacao")
        elif kind == "entry":
            self.show_panel("encyclopedia").new_entry()
        elif kind == "event":
            self.show_panel("timeline")
            self.open(("timeline",))
            self.view("timeline").new_event()

    def trash_ref(self, ref: Ref) -> None:
        p = self.project
        kind, rid = ref[0], ref[1]
        title = (p.item_info(kind, rid) or {}).get("title", "") if kind != "category" else \
            (p.encyclopedia.category(rid) or {}).get("name", "")
        if kind == "node":
            n_desc = len(p.manuscript.descendant_ids(rid))
            extra = f" e tudo o que está dentro ({n_desc} itens)" if n_desc else ""
            if not confirm(self, "Mover para a lixeira", f"“{title}”{extra} irá para a lixeira. "
                                                          "Você pode restaurar depois.", "Mover para a lixeira"):
                return
            self.commit()
            p.manuscript.trash(rid)
        elif kind == "entry":
            self.commit()
            p.encyclopedia.trash(rid)
        elif kind == "category":
            n = len(p.encyclopedia.entries(rid))
            if not confirm(self, "Mover categoria para a lixeira",
                           f"A categoria “{title}” e seus {n} registro(s) irão para a lixeira.", "Mover para a lixeira"):
                return
            p.encyclopedia.trash_category(rid)
        elif kind == "note":
            self.commit()
            p.notes.trash(rid)
        elif kind == "event":
            p.timeline.trash(rid)
        elif kind == "media":
            p.media.trash(rid)
        self.bottom.show_message(f"“{title}” foi para a lixeira.")
        if self.current[:2] == tuple(ref[:2]) or (kind == "node" and self.current[0] == "node" and
                                                   not p.manuscript.is_active(self.current[1])):
            self.history = [h for h in self.history if h[:2] != tuple(ref[:2])]
            self.hpos = len(self.history) - 1
            self.open(("desk",) if kind != "media" else ("gallery",), push=False)

    # ---- modo foco ------------------------------------------------------------
    def enter_focus(self) -> None:
        v = self.current_view()
        if self.focus_mode or not hasattr(v, "set_focus_mode"):
            return
        self.commit()
        self.focus_mode = True
        self._pre_focus = {"left": self.left.isVisible(), "right": self.inspector.isVisible(),
                           "max": self.main.isMaximized(), "full": self.main.isFullScreen()}
        self.activity.hide()
        self.left.hide()
        self.inspector.hide()
        self.bottom.hide()
        self.main.menuBar().hide()
        v.set_focus_mode(True)
        self.main.showFullScreen()

    def exit_focus(self) -> None:
        if not self.focus_mode:
            return
        self.focus_mode = False
        v = self.current_view()
        if hasattr(v, "set_focus_mode"):
            v.set_focus_mode(False)
        self.activity.show()
        self.left.setVisible(self._pre_focus.get("left", True))
        self.inspector.setVisible(self._pre_focus.get("right", True))
        self.bottom.show()
        self.main.menuBar().show()
        if not self._pre_focus.get("full"):
            self.main.showNormal()
            if self._pre_focus.get("max"):
                self.main.showMaximized()

    def toggle_focus(self) -> None:
        if self.focus_mode:
            self.exit_focus()
        else:
            self.enter_focus()

    def shutdown(self) -> None:
        self.commit()
        self.save_layout()
        for v in list(self.views.values()):
            fn = getattr(v, "shutdown", None)
            if fn:
                try:
                    fn()
                except Exception:  # noqa: BLE001 — fechar nunca pode falhar por causa da comunidade
                    import traceback
                    traceback.print_exc()
        try:
            self.project.listeners.remove(self.bridge)
        except ValueError:
            pass
