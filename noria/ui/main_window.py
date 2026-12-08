"""Janela principal: menus, atalhos, ciclo de vida dos projetos e backups automáticos."""
from __future__ import annotations

import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QMainWindow, QProgressDialog, QStackedWidget)

from .. import APP_NAME
from ..core import backup as bk
from ..core.config import Config
from ..core.db import DatabaseError
from ..core.project import DB_FILE, Project, ProjectError, ProjectLockedError, is_project_dir
from ..core.text import format_int
from . import icons
from .editor.rich_edit import RichEdit
from .theme import theme
from .widgets import confirm, error, info
from .widgets.common import exec_dialog


class MainWindow(QMainWindow):
    def __init__(self, config: Config) -> None:
        super().__init__()
        self.config = config
        self.project: Project | None = None
        self.ws = None
        self._last_backup = time.monotonic()
        self._dirty_since_backup = False
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        self.setMinimumSize(900, 560)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        from .start_screen import StartScreen
        self.start = StartScreen(self)
        self.stack.addWidget(self.start)
        self.actions: dict[str, QAction] = {}
        self._build_menus()
        self._restore_geometry()
        self.backup_timer = QTimer(self)
        self.backup_timer.setInterval(60_000)
        self.backup_timer.timeout.connect(self._periodic_backup)
        self.backup_timer.start()
        # a IA local desliga sozinha quando fica parada (devolve a memória para o resto do computador)
        self.ai_timer = QTimer(self)
        self.ai_timer.setInterval(60_000)
        self.ai_timer.timeout.connect(self._ai_idle)
        self.ai_timer.start()
        self.update_actions()

    # ---- geometria ----------------------------------------------------------
    def _restore_geometry(self) -> None:
        win = self.config.get("window", {})
        geo = win.get("geometry")
        if geo:
            self.restoreGeometry(QByteArray.fromBase64(geo.encode()))
        else:
            screen = QApplication.primaryScreen()
            if screen:
                av = screen.availableGeometry()
                self.resize(min(1400, av.width()), min(880, av.height()))
                if av.width() <= 1440:
                    self.setWindowState(Qt.WindowState.WindowMaximized)

    def _save_geometry(self) -> None:
        win = dict(self.config.get("window", {}))
        if not (self.ws and self.ws.focus_mode):
            win["geometry"] = bytes(self.saveGeometry().toBase64()).decode()
        self.config.set("window", win)

    # ---- menus -----------------------------------------------------------------
    def _act(self, key: str, text: str, slot, shortcut: str | QKeySequence.StandardKey | None = None,
             icon_name: str | None = None, checkable: bool = False, project_only: bool = True) -> QAction:
        a = QAction(text, self)
        if icon_name:
            a.setIcon(icons.icon(icon_name))
        if shortcut is not None:
            a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        a.setCheckable(checkable)
        a.triggered.connect(lambda checked=False: self._safe(slot, checked) if checkable else self._safe(slot))
        a.setProperty("project_only", project_only)
        self.actions[key] = a
        self.addAction(a)
        return a

    def _safe(self, fn, *args) -> None:
        try:
            fn(*args)
        except Exception as exc:  # um erro numa ação nunca derruba o programa
            traceback.print_exc()
            error(self, "Algo deu errado", f"{exc}\n\nSeus textos continuam salvos.")

    def _build_menus(self) -> None:
        mb = self.menuBar()
        m = mb.addMenu("&Arquivo")
        m.addAction(self._act("continue_writing", "Continuar escrevendo", self.continue_writing, None, "pen-line",
                              False, False))
        m.addAction(self._act("free_write", "Escrita livre", self.free_write, "Ctrl+Alt+L", "feather", False, False))
        m.addAction(self._act("new_story", "Nova história…", self.new_story, None, "book", False, False))
        m.addAction(self._act("open_inbox", "Caixa de entrada (textos livres)", self.open_inbox, None, "archive",
                              False, False))
        m.addSeparator()
        m.addAction(self._act("new_project", "Novo projeto…", self.new_project, "Ctrl+Shift+N", "folder-plus", False,
                              False))
        m.addAction(self._act("open_project", "Abrir projeto…", self.open_project_dialog, "Ctrl+O", "folder-open",
                              False, False))
        self.recent_menu = m.addMenu(icons.icon("history"), "Projetos recentes")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        m.addAction(self._act("import_project", "Importar projeto (.zip)…", self.import_project, None, "upload",
                              False, False))
        m.addSeparator()
        m.addAction(self._act("save", "Salvar agora e guardar versão", self.save_now, "Ctrl+S", "save"))
        m.addAction(self._act("organize", "Organizar texto (dar destino)…", lambda: self.organize(None), None, "move"))
        m.addAction(self._act("prepare_pub", "Preparar publicação…", self.prepare_publication, None, "file-up"))
        m.addAction(self._act("import_text", "Importar texto (.txt, .md, .docx, .html)…", self.import_text, None,
                              "file-up"))
        m.addAction(self._act("export", "Exportar…", lambda: self.export_dialog(None), "Ctrl+Shift+E", "file-down"))
        m.addAction(self._act("export_project", "Exportar projeto completo (.zip)…", self.export_project, None,
                              "package-open"))
        m.addSeparator()
        m.addAction(self._act("backup_now", "Fazer backup agora", self.backup_now, None, "shield-check"))
        m.addAction(self._act("backups", "Backups e restauração…", self.backups_dialog, None, "archive-restore"))
        m.addSeparator()
        m.addAction(self._act("project_settings", "Configurações do projeto…", self.project_settings, "Ctrl+,",
                              "settings"))
        m.addAction(self._act("close_project", "Fechar projeto", self.close_project_action, "Ctrl+W", "x"))
        m.addAction(self._act("quit", "Sair", self.close, "Ctrl+Q", None, False, False))

        m = mb.addMenu("&Editar")
        for key, text, method, sc in (("undo", "Desfazer", "undo", "Ctrl+Z"), ("redo", "Refazer", "redo",
                                                                               "Ctrl+Shift+Z"),
                                      (None, None, None, None),
                                      ("cut", "Recortar", "cut", "Ctrl+X"), ("copy", "Copiar", "copy", "Ctrl+C"),
                                      ("paste", "Colar", "paste", "Ctrl+V"),
                                      ("paste_plain", "Colar sem formatação", "paste_plain", "Ctrl+Shift+V"),
                                      ("select_all", "Selecionar tudo", "selectAll", "Ctrl+A")):
            if key is None:
                m.addSeparator()
                continue
            a = QAction(f"{text}\t{sc}", self)
            a.triggered.connect(lambda _=False, mm=method: self._edit_cmd(mm))
            a.setProperty("project_only", False)
            self.actions[key] = a
            m.addAction(a)
        m.addSeparator()
        m.addAction(self._act("find", "Localizar no texto…", lambda: self._find(False), "Ctrl+F", "search"))
        m.addAction(self._act("replace", "Substituir…", lambda: self._find(True), "Ctrl+H", "replace"))
        m.addAction(self._act("global_search", "Pesquisar em todo o projeto…", self.global_search, "Ctrl+Shift+F",
                              "scan-text"))
        m.addAction(self._act("global_replace", "Substituir em todo o projeto…", self.global_replace, "Ctrl+Shift+H",
                              "replace"))
        m.addAction(self._act("quick_open", "Ir para…", self.quick_open, "Ctrl+K", "arrow-right"))
        m.addSeparator()
        a = self._act("spell", "Verificar ortografia", self.toggle_spell, "F7", "spell-check", True, False)
        a.setChecked(bool(self.config.get("ortografia", True)))
        m.addAction(a)

        m = mb.addMenu("&Inserir")
        for key, text, kind, sc, icon_name in (("new_book", "Novo livro", "book", None, "book"),
                                               ("new_part", "Nova parte", "part", None, "layers"),
                                               ("new_chapter", "Novo capítulo", "chapter", "Ctrl+N", "file-text"),
                                               ("new_scene", "Nova cena", "scene", "Ctrl+Alt+N", "text"),
                                               (None, None, None, None, None),
                                               ("new_draft", "Novo rascunho", "draft", None, "pen-line"),
                                               ("new_text", "Novo texto independente", "text", None, "file"),
                                               ("new_folder", "Nova pasta de rascunhos", "folder", None, "folder"),
                                               (None, None, None, None, None),
                                               ("new_note", "Nova nota", "note", "Ctrl+Alt+T", "sticky-note"),
                                               ("new_entry", "Novo registro na enciclopédia", "entry", "Ctrl+Alt+R",
                                                "library"),
                                               ("new_event", "Novo acontecimento na cronologia", "event", None,
                                                "milestone")):
            if key is None:
                m.addSeparator()
                continue
            m.addAction(self._act(key, text, lambda k=kind: self.ws.create_kind(k), sc, icon_name))
        m.addSeparator()
        m.addAction(self._act("import_media", "Importar imagens e documentos…", self.import_media, None, "images"))
        m.addAction(self._act("insert_separator", "Separador de cena", lambda: self._fmt("insert_separator"),
                              "Ctrl+Shift+Return", "separator-horizontal"))

        m = mb.addMenu("F&ormatar")
        from PySide6.QtGui import QTextListFormat
        fmt = [("bold", "Negrito", "toggle_bold", "Ctrl+B", "bold"),
               ("italic", "Itálico", "toggle_italic", "Ctrl+I", "italic"),
               ("underline", "Sublinhado", "toggle_underline", "Ctrl+U", "underline"),
               ("strike", "Tachado", "toggle_strike", "Ctrl+Shift+X", "strikethrough"), None,
               ("para", "Parágrafo normal", ("set_block_type", "p"), "Ctrl+Alt+0", "pilcrow"),
               ("h1", "Título 1", ("set_block_type", "h1"), "Ctrl+Alt+1", "heading-1"),
               ("h2", "Título 2", ("set_block_type", "h2"), "Ctrl+Alt+2", "heading-2"),
               ("h3", "Título 3", ("set_block_type", "h3"), "Ctrl+Alt+3", "heading-3"),
               ("quote", "Citação", ("set_block_type", "quote"), "Ctrl+Alt+Q", "quote"), None,
               ("align_left", "Alinhar à esquerda", ("set_alignment", Qt.AlignmentFlag.AlignLeft), "Ctrl+L",
                "align-left"),
               ("align_center", "Centralizar", ("set_alignment", Qt.AlignmentFlag.AlignHCenter), "Ctrl+E",
                "align-center"),
               ("align_right", "Alinhar à direita", ("set_alignment", Qt.AlignmentFlag.AlignRight), "Ctrl+R",
                "align-right"),
               ("align_justify", "Justificar", ("set_alignment", Qt.AlignmentFlag.AlignJustify), "Ctrl+J",
                "align-justify"), None,
               ("ul", "Lista com marcadores", ("toggle_list", QTextListFormat.Style.ListDisc), "Ctrl+Shift+8", "list"),
               ("ol", "Lista numerada", ("toggle_list", QTextListFormat.Style.ListDecimal), "Ctrl+Shift+7",
                "list-ordered"),
               ("todo", "Lista de tarefas", ("toggle_list", QTextListFormat.Style.ListDisc, True), "Ctrl+Shift+9",
                "list-checks"),
               ("indent_more", "Aumentar recuo", ("change_indent", 1), "Ctrl+]", "indent-increase"),
               ("indent_less", "Diminuir recuo", ("change_indent", -1), "Ctrl+[", "indent-decrease"), None,
               ("clear_fmt", "Limpar formatação", "clear_formatting", "Ctrl+Shift+Space", "type-outline")]
        for item in fmt:
            if item is None:
                m.addSeparator()
                continue
            key, text, cmd, sc, icon_name = item
            m.addAction(self._act(key, text, lambda c=cmd: self._fmt(*(c if isinstance(c, tuple) else (c,))), sc,
                                  icon_name))

        m = mb.addMenu("&Ver")
        m.addAction(self._act("toggle_left", "Painel esquerdo", lambda: self.ws.toggle_left(), "F9", "panel-left"))
        m.addAction(self._act("toggle_right", "Painel direito", lambda: self.ws.toggle_right(), "F10", "panel-right"))
        m.addAction(self._act("focus", "Modo foco (sem distrações)", lambda: self.ws.toggle_focus(), "F11",
                              "maximize"))
        m.addAction(self._act("reader", "Modo leitura", self.reader_mode, "F5", "book-open"))
        m.addAction(self._act("fullscreen", "Tela cheia", self.toggle_fullscreen, "Shift+F11", "expand", False, False))
        a = self._act("typewriter", "Rolagem de máquina de escrever (no modo foco)", self.toggle_typewriter, None,
                      None, True)
        a.setChecked(bool(self.config.get("typewriter", False)))
        m.addAction(a)
        m.addSeparator()
        a = self._act("dark", "Tema escuro", lambda _c: self.toggle_theme(), None, "moon", True, False)
        a.setChecked(theme.dark)
        m.addAction(a)
        m.addAction(self._act("appearance", "Aparência e temas…", self.appearance, None, "palette", False, False))
        m.addSeparator()
        m.addAction(self._act("zoom_in", "Aumentar zoom do editor", lambda: self.ws.set_zoom(self.ws.zoom() + 10),
                              "Ctrl+=", "zoom-in"))
        m.addAction(self._act("zoom_out", "Diminuir zoom do editor", lambda: self.ws.set_zoom(self.ws.zoom() - 10),
                              "Ctrl+-", "zoom-out"))
        m.addAction(self._act("zoom_reset", "Zoom normal (100%)", lambda: self.ws.set_zoom(100), "Ctrl+0"))
        m.addSeparator()
        m.addAction(self._act("back", "Voltar", lambda: self.ws.back(), "Alt+Left", "arrow-left"))
        m.addAction(self._act("forward", "Avançar", lambda: self.ws.forward(), "Alt+Right", "arrow-right"))
        m.addSeparator()
        for i, (key, text, icon_name) in enumerate((("overview", "Painel do autor (visão geral)", "layout-dashboard"),
                                                    ("manuscript", "Manuscritos", "book"),
                                                    ("encyclopedia", "Enciclopédia", "library"),
                                                    ("notes", "Notas", "sticky-note"),
                                                    ("timeline", "Cronologia", "calendar-range"),
                                                    ("gallery", "Galeria", "images"),
                                                    ("trash", "Lixeira", "trash-2")), start=1):
            m.addAction(self._act(f"go_{key}", text, lambda k=key: self.ws.on_activity(k), f"Ctrl+{i}", icon_name))
        m.addAction(self._act("go_desk", "Escrivaninha", lambda: self.ws.open(("desk",)), "Alt+Home", "feather"))
        m.addAction(self._act("go_publications", "Publicações", lambda: self.ws.open_environment("publications"),
                              "Ctrl+8", "book-text"))
        m.addAction(self._act("go_community", "Comunidade simulada", lambda: self.ws.open_environment("community"),
                              "Ctrl+9", "users"))

        m = mb.addMenu("&Ferramentas")
        m.addAction(self._act("integrity", "Verificar integridade do projeto…", self.integrity_dialog, None,
                              "shield-check"))
        m.addAction(self._act("local_ai", "IA local (baixar e ligar com um clique)…", self.local_ai, None, "cpu",
                              False, False))
        m.addAction(self._act("editorial", "Conselho editorial privado (IA local)…", self.editorial, None, "sparkles"))
        m.addAction(self._act("spell_dialog", "Ortografia e dicionários…", self.spell_dialog, None, "spell-check",
                              False, False))
        m.addAction(self._act("reindex", "Reconstruir índice de pesquisa", self.rebuild_index, None, "refresh-cw"))
        m.addAction(self._act("open_folder", "Abrir pasta do projeto", self.open_project_folder, None, "folder-open"))
        m.addSeparator()
        m.addAction(self._act("prefs", "Preferências do NÓRIA…", self.preferences, None, "sliders-horizontal",
                              False, False))

        m = mb.addMenu("A&juda")
        m.addAction(self._act("guide", "Tutoriais", self.show_guide, "F1", "circle-help", False, False))
        m.addAction(self._act("shortcuts", "Atalhos de teclado", self.show_shortcuts, None, "keyboard", False, False))
        m.addSeparator()
        m.addAction(self._act("about", "Sobre o NÓRIA", self.show_about, None, "info", False, False))

    def update_actions(self) -> None:
        has = self.project is not None
        for a in self.actions.values():
            if a.property("project_only"):
                a.setEnabled(has)

    def update_title(self) -> None:
        if self.project:
            self.setWindowTitle(f"{self.project.name} — {APP_NAME}")
        else:
            self.setWindowTitle(APP_NAME)

    # ---- comandos de edição ----------------------------------------------------
    def _edit_cmd(self, method: str) -> None:
        w = QApplication.focusWidget()
        if method == "paste_plain":
            if isinstance(w, RichEdit):
                w.paste_plain()
            elif w is not None and hasattr(w, "paste"):
                w.paste()
            return
        fn = getattr(w, method, None) if w is not None else None
        if callable(fn):
            fn()

    def _rich(self) -> RichEdit | None:
        w = QApplication.focusWidget()
        if isinstance(w, RichEdit):
            return w
        if self.ws is not None:
            v = self.ws.current_view()
            ed = getattr(v, "editor", None)
            if isinstance(ed, RichEdit) and ed.isVisible():
                return ed
        return None

    def _fmt(self, method: str, *args) -> None:
        ed = self._rich()
        if ed is None:
            return
        getattr(ed, method)(*args)
        ed.setFocus()

    def _find(self, replace: bool) -> None:
        v = self.ws.current_view() if self.ws else None
        if hasattr(v, "open_find"):
            v.open_find("", replace)

    # ---- projetos ---------------------------------------------------------------
    def new_project(self) -> None:
        from .dialogs.new_project import NewProjectDialog
        d = NewProjectDialog(self, self.config)
        if exec_dialog(d) != NewProjectDialog.DialogCode.Accepted:
            return
        values = d.values()
        if self.project and not self.close_project():
            return
        try:
            p = Project.create(values["folder"], values["name"], values["genre"], values["description"],
                               values["template"], values["author"], self.config.get("editor_defaults") or None)
        except (OSError, ProjectError, DatabaseError) as exc:
            error(self, "Não foi possível criar o projeto", str(exc))
            return
        self._install(p)

    # ---- escrivaninha ------------------------------------------------------------
    def free_write(self) -> None:
        """Abre uma página em branco que salva sozinha. Sem projeto aberto, vai para a caixa de entrada."""
        from ..services import desk
        if self.project is None and not self.open_inbox():
            return
        nid = desk.create_free_text(self.project, self.config.get("free_text_naming", "numero") or "numero")
        self.ws.show_panel("manuscript")
        self.ws.open(("node", nid))

    def open_inbox(self) -> bool:
        from ..services import desk
        if self.project is not None and desk.is_inbox(self.project):
            return True
        try:
            folder = desk.ensure_inbox(self.config)
        except (OSError, ProjectError, DatabaseError) as exc:
            error(self, "Não foi possível abrir a caixa de entrada", str(exc))
            return False
        return self.open_project(folder)

    def continue_writing(self) -> None:
        from ..services import desk
        sess = self.config.get("last_session") or {}
        path = sess.get("path")
        if not path or not is_project_dir(Path(path)):
            self.free_write()
            return
        if not self.open_project(path):
            return
        ref = sess.get("ref")
        nid = int(ref[1]) if ref and len(ref) > 1 else None
        if nid is None or not self.project.manuscript.get(nid) or not self.project.manuscript.is_active(nid):
            nid = desk.last_document(self.project)
        if nid:
            self.ws.open(("node", nid))
        else:
            self.ws.open(("desk",))

    def new_story(self) -> None:
        from .dialogs.new_story import NewStoryDialog
        d = NewStoryDialog(self)
        if exec_dialog(d) != NewStoryDialog.DialogCode.Accepted:
            return
        v = d.values()
        title = v["title"]
        if v["mode"] == "existing":
            if not self.open_project(v["path"]):
                return
        else:
            if self.project and not self.close_project():
                return
            try:
                if v["mode"] == "new":
                    p = Project.create(self.config.projects_dir(), v["universe"], template="empty",
                                       editor=self.config.get("editor_defaults") or None)
                else:
                    p = Project.create(self.config.projects_dir(), title, template="empty",
                                       editor=self.config.get("editor_defaults") or None)
                    p.set_meta("standalone", "1")
            except (OSError, ProjectError, DatabaseError) as exc:
                error(self, "Não foi possível criar", str(exc))
                return
            self._install(p)
        m = self.project.manuscript
        book = m.create("book", None, title)
        ch = m.create("chapter", book)
        self.ws.show_panel("manuscript")
        self.ws.open(("node", ch))

    def organize(self, node_id: int | None = None) -> None:
        if not self.ws:
            return
        if node_id is None:
            cur = self.ws.current
            node_id = cur[1] if cur and cur[0] in ("node", "reader") else None
        node = self.project.manuscript.get(node_id) if node_id else None
        if not node or node["kind"] in ("book", "folder"):
            info(self, "Organizar texto", "Abra um capítulo, cena, rascunho ou texto para dar destino a ele.")
            return
        from .dialogs.organize import OrganizeDialog
        self.ws.commit()
        d = OrganizeDialog(self, self.ws, node_id)
        if exec_dialog(d) == OrganizeDialog.DialogCode.Accepted and d.result_ref and self.ws:
            self.ws.open(d.result_ref)
        elif self.ws and self.ws.current[0] == "node" and not self.project.manuscript.is_active(self.ws.current[1]):
            self.ws.open(("desk",))

    def prepare_publication(self) -> None:
        if not self.ws:
            return
        cur = self.ws.current
        if cur and cur[0] in ("node", "reader"):
            self.ws.prepare_publication(cur[1])
        else:
            info(self, "Preparar publicação", "Abra o capítulo, cena ou rascunho que quer publicar.")

    def reader_mode(self) -> None:
        if not self.ws:
            return
        cur = self.ws.current
        if cur and cur[0] == "reader":
            self.ws.back()
            return
        if cur and cur[0] == "node":
            self.ws.open(("reader", cur[1]))
        else:
            info(self, "Modo leitura", "Abra um livro, capítulo, cena ou rascunho para lê-lo como livro.")

    def open_project_dialog(self) -> None:
        start = str(self.config.projects_dir()) if self.config.projects_dir().exists() else str(Path.home())
        path = QFileDialog.getExistingDirectory(self, "Abrir projeto (escolha a pasta do projeto)", start)
        if not path:
            return
        if not is_project_dir(Path(path)):
            # talvez a pessoa tenha escolhido a pasta-mãe; tenta achar projetos dentro
            found = [p for p in Path(path).iterdir() if p.is_dir() and is_project_dir(p)] if Path(path).is_dir() else []
            if len(found) == 1:
                path = str(found[0])
            else:
                error(self, "Pasta sem projeto", "Essa pasta não contém um projeto do NÓRIA (arquivo "
                                                 f"“{DB_FILE}”). Escolha a pasta do próprio projeto.")
                return
        self.open_project(path)

    def open_project(self, path: str | Path) -> bool:
        path = Path(path)
        if self.project and self.project.folder.resolve() == path.resolve():
            return True
        if self.project and not self.close_project():
            return False
        try:
            p = Project.open(path)
        except ProjectLockedError:
            if not confirm(self, "Projeto já aberto",
                           "Este projeto parece estar aberto em outra janela do NÓRIA. Abrir duas vezes o mesmo "
                           "projeto pode fazer uma janela sobrescrever o que a outra escreveu.\n\n"
                           "Abra mesmo assim só se tiver certeza de que a outra janela não existe mais.",
                           "Abrir mesmo assim", danger=True):
                return False
            try:
                p = Project.open(path, force=True)
            except Exception as exc:
                error(self, "Não foi possível abrir", str(exc))
                return False
        except (ProjectError, DatabaseError) as exc:
            error(self, "Não foi possível abrir o projeto", str(exc))
            return False
        except Exception as exc:
            traceback.print_exc()
            self._offer_restore(path, exc)
            return False
        self._install(p)
        return True

    def _offer_restore(self, path: Path, exc: Exception) -> None:
        backups = bk.list_backups(path)
        if not backups:
            error(self, "Não foi possível abrir o projeto", f"{exc}")
            return
        if confirm(self, "O projeto não abriu", f"Erro: {exc}\n\nExiste um backup de "
                                                f"{backups[0].created:%d/%m/%Y %H:%M}. Restaurar e abrir?",
                   "Restaurar backup"):
            try:
                bk.restore_backup(path, backups[0].path)
                (path / ".noria.lock").unlink(missing_ok=True)
            except Exception as exc2:
                error(self, "Falha ao restaurar", str(exc2))
                return
            self.open_project(path)

    def _install(self, p: Project) -> None:
        from .workspace import Workspace
        self.project = p
        if p.unclean_shutdown:
            try:
                bk.auto_backup(p, "recuperacao", int(self.config.get("backup_keep", 30)))
            except Exception:
                traceback.print_exc()
            from ..core import integrity
            rep = integrity.check(p)
            if rep.fixable:
                integrity.repair(p, rep)
        else:
            backups = bk.list_backups(p.folder)
            if not backups or datetime.now() - backups[0].created > timedelta(hours=6):
                try:
                    bk.auto_backup(p, "abertura", int(self.config.get("backup_keep", 30)))
                except Exception:
                    traceback.print_exc()
        self._last_backup = time.monotonic()
        self._dirty_since_backup = False
        p.listeners.append(self._on_project_change)
        self.ws = Workspace(self, p, self.config)
        self.stack.addWidget(self.ws)
        self.stack.setCurrentWidget(self.ws)
        self._remember_recent()
        self.update_title()
        self.update_actions()
        self.ws.restore_last()
        self.start_spell()
        done = self.config.get("tutorials_done", {}) or {}
        if self.config.get("offer_tour", True) and not done.get("primeiros"):
            from .dialogs.tutorials import start_tour
            QTimer.singleShot(700, self, lambda: start_tour(self, "primeiros") if self.ws else None)

    def _on_project_change(self, topic: str, data: dict) -> None:
        if topic not in ("settings",):
            self._dirty_since_backup = True

    def _remember_recent(self) -> None:
        p = self.project
        if not p or p.get_meta("kind") == "inbox":
            return
        info_ = p.info()
        cover = ident = None
        if info_["cover_id"]:
            t = p.media.thumb_path(info_["cover_id"])
            cover = str(t) if t else None
        if info_["image_id"]:
            t = p.media.thumb_path(info_["image_id"])
            ident = str(t) if t else None
        self.config.add_recent({"path": str(p.folder), "name": info_["name"], "genre": info_["genre"],
                                "opened_at": datetime.now().isoformat(timespec="seconds"),
                                "words": p.manuscript.total_words(), "cover": cover, "ident": ident})

    def close_project_action(self) -> None:
        self.close_project()

    def close_project(self) -> bool:
        if not self.project:
            return True
        ws = self.ws
        if ws is not None:
            if ws.focus_mode:
                ws.exit_focus()
            if not ws.commit():
                if not confirm(self, "Erro ao salvar", "Não foi possível salvar tudo. Fechar mesmo assim?",
                               "Fechar", danger=True):
                    return False
            ws.shutdown()
        p = self.project
        self._remember_recent()
        try:
            if self._dirty_since_backup or not bk.list_backups(p.folder):
                bk.auto_backup(p, "fechamento", int(self.config.get("backup_keep", 30)))
            ext = self.config.get("external_backup_dir")
            if ext:
                last = bk.last_external_backup(Path(ext), p.name)
                if last is None or datetime.now() - last > timedelta(hours=20):
                    bk.external_backup(p, Path(ext), int(self.config.get("external_backup_keep", 10)))
        except Exception:
            traceback.print_exc()
        try:
            p.listeners.remove(self._on_project_change)
        except ValueError:
            pass
        p.close()
        self.project = None
        if ws is not None:
            self.stack.removeWidget(ws)
            ws.deleteLater()
        self.ws = None
        self.start.refresh()
        self.stack.setCurrentWidget(self.start)
        self.update_title()
        self.update_actions()
        return True

    def import_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importar projeto", str(Path.home()),
                                              "Projeto ou backup do NÓRIA (*.zip)")
        if not path:
            return
        dest = self.config.projects_dir()
        try:
            folder = bk.import_archive(Path(path), dest)
        except Exception as exc:
            error(self, "Não foi possível importar", str(exc))
            return
        info(self, "Projeto importado", f"O projeto foi importado para:\n{folder}")
        self.open_project(folder)

    def export_project(self) -> None:
        if not self.project:
            return
        self.ws.commit()
        from ..core.text import safe_filename
        start = Path(self.config.get("last_export_dir") or Path.home()) / \
            f"{safe_filename(self.project.name)}_{datetime.now():%Y-%m-%d}.zip"
        path, _ = QFileDialog.getSaveFileName(self, "Exportar projeto completo", str(start), "Arquivo zip (*.zip)")
        if not path:
            return
        dlg = QProgressDialog("Exportando projeto…", None, 0, 100, self)
        dlg.setWindowTitle("Exportar projeto")
        dlg.setMinimumDuration(300)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)

        def prog(i: int, n: int) -> None:
            dlg.setMaximum(n)
            dlg.setValue(i)
            QApplication.processEvents()

        try:
            out = bk.export_archive(self.project, Path(path), progress=prog)
        except Exception as exc:
            dlg.close()
            dlg.deleteLater()
            error(self, "Falha ao exportar", str(exc))
            return
        dlg.close()
        dlg.deleteLater()
        self.config.set("last_export_dir", str(Path(path).parent))
        info(self, "Projeto exportado", f"Cópia completa salva em:\n{out}\n\nUse “Arquivo › Importar projeto” "
                                        "para abri-la em outro computador.")

    # ---- backups ----------------------------------------------------------------
    def backup_now(self) -> None:
        if not self.project:
            return
        self.ws.commit()
        try:
            path = bk.auto_backup(self.project, "manual", int(self.config.get("backup_keep", 30)))
        except Exception as exc:
            error(self, "Falha no backup", str(exc))
            return
        self._last_backup = time.monotonic()
        self._dirty_since_backup = False
        msg = f"Backup criado: {path.name}"
        ext = self.config.get("external_backup_dir")
        if ext:
            try:
                bk.external_backup(self.project, Path(ext), int(self.config.get("external_backup_keep", 10)))
                msg += " · cópia completa na pasta externa"
            except Exception as exc:
                msg += f" · falha na pasta externa: {exc}"
        self.ws.bottom.show_message(msg, 8000)
        self.ws.inspector.refresh() if self.ws.current == ("overview",) else None

    def _periodic_backup(self) -> None:
        if not self.project or not self._dirty_since_backup:
            return
        interval = max(5, int(self.config.get("backup_interval_min", 30))) * 60
        if time.monotonic() - self._last_backup < interval:
            return
        try:
            self.ws.commit()
            bk.auto_backup(self.project, "auto", int(self.config.get("backup_keep", 30)))
            self._last_backup = time.monotonic()
            self._dirty_since_backup = False
        except Exception:
            traceback.print_exc()

    def backups_dialog(self) -> None:
        if not self.project:
            return
        from .dialogs.backups import BackupsDialog
        self.ws.commit()
        d = BackupsDialog(self, self.project, self.config)
        exec_dialog(d)
        if d.restore_path:
            folder = self.project.folder
            if not self.close_project():
                return
            try:
                bk.restore_backup(folder, d.restore_path)
            except Exception as exc:
                error(self, "Falha ao restaurar", str(exc))
            self.open_project(folder)
            if self.ws:
                self.ws.bottom.show_message("Backup restaurado. O estado anterior foi guardado como backup "
                                            "“antes-de-restaurar”.", 12000)

    # ---- outras janelas ------------------------------------------------------------
    def project_settings(self) -> None:
        if not self.project:
            return
        from .dialogs.project_settings import ProjectSettingsDialog
        self.ws.commit()
        exec_dialog(ProjectSettingsDialog(self, self.ws))
        self.update_title()

    def preferences(self) -> None:
        from .dialogs.preferences import PreferencesDialog
        exec_dialog(PreferencesDialog(self, self.config))
        if self.ws:
            for v in self.ws.views.values():
                t = getattr(v, "autosave", None)
                if t is not None:
                    t.setInterval(int(self.config.get("autosave_ms", 1000)))

    def export_dialog(self, ref=None) -> None:
        if not self.project:
            return
        from .dialogs.export_dialog import ExportDialog
        self.ws.commit()
        if ref is None and self.ws.current[0] in ("node", "entry", "category"):
            ref = self.ws.current
        elif ref is None and self.ws.current[0] in ("timeline", "event"):
            ref = ("timeline", None)
        exec_dialog(ExportDialog(self, self.ws, ref))

    def integrity_dialog(self) -> None:
        from .dialogs.integrity import IntegrityDialog
        self.ws.commit()
        exec_dialog(IntegrityDialog(self, self.ws))

    def rebuild_index(self) -> None:
        self.ws.commit()
        n = self.project.search.rebuild()
        self.ws.bottom.show_message(f"Índice de pesquisa reconstruído: {format_int(n)} itens.")

    def open_project_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.project.folder)))

    def global_search(self) -> None:
        panel = self.ws.show_panel("search")
        ed = self._rich()
        text = ""
        if ed is not None and ed.textCursor().hasSelection():
            text = ed.textCursor().selectedText().replace(" ", " ")[:80]
        panel.focus_search(text)

    def editorial(self) -> None:
        """Analisa o texto aberto (ou só a seleção). Escopo mostrado antes; nada muda sozinho."""
        v = self.ws.current_view() if self.ws else None
        ed = getattr(v, "editor", None)
        if not self.ws or ed is None or self.ws.current[0] != "node":
            info(self, "Conselho editorial", "Abra o capítulo, cena ou rascunho que quer analisar.")
            return
        self.ws.commit()
        node = self.project.manuscript.get(self.ws.current[1]) or {}
        c = ed.textCursor()
        if c.hasSelection():
            text, title = c.selectedText().replace("\u2029", "\n"), f"{node.get('title', '')} (seleção)"
        else:
            text, title = ed.toPlainText(), node.get("title", "")
        from .dialogs.editorial import EditorialDialog
        exec_dialog(EditorialDialog(self, title, text))

    # ---- ortografia -----------------------------------------------------------------------------------
    def start_spell(self) -> None:
        """Carrega o dicionário em segundo plano e, quando pronto, sublinha o texto aberto."""
        from ..services import spell
        spell.enabled = bool(self.config.get("ortografia", True))
        if not spell.enabled:
            return
        spell.preload()
        if not hasattr(self, "_spell_timer"):
            self._spell_timer = QTimer(self)
            self._spell_timer.setInterval(250)
            self._spell_timer.timeout.connect(self._spell_poll)
        self._spell_tries = 0
        self._spell_timer.start()

    def _spell_poll(self) -> None:
        from ..services import spell
        self._spell_tries += 1
        chk = spell.active()
        if chk is None and self._spell_tries < 120:
            return
        self._spell_timer.stop()
        if chk is not None and self.project is not None:
            words = set()
            for r in self.project.db.query("SELECT name, aliases FROM entries"):
                for w in (r["name"] + " " + (r["aliases"] or "").replace(",", " ")).split():
                    words.add(w.strip(".,;:!?()\"'"))
            for r in self.project.db.query("SELECT title FROM nodes"):
                words.update(w.strip(".,;:!?()\"'") for w in (r["title"] or "").split())
            words.add(self.project.name)
            chk.set_project_words({w for w in words if w})
            self.rehighlight_spell()

    def rehighlight_spell(self) -> None:
        from .editor.rich_edit import RichEdit
        for ed in self.findChildren(RichEdit):
            hl = getattr(ed.document(), "_noria_highlighter", None)
            if hl is not None:
                hl.rehighlight()

    def toggle_spell(self, checked: bool | None = None) -> None:
        from ..services import spell
        on = bool(self.actions["spell"].isChecked())
        self.config.set("ortografia", on)
        spell.enabled = on
        if on and spell.active() is None:
            st = spell.status()
            if not st.dictionary or not st.engine:
                self.spell_dialog()
                return
            self.start_spell()
        self.rehighlight_spell()

    def spell_dialog(self) -> None:
        from .dialogs.spell_dialog import SpellDialog
        from .widgets.common import exec_dialog
        exec_dialog(SpellDialog(self))
        self.actions["spell"].setChecked(bool(self.config.get("ortografia", True)))

    def local_ai(self) -> None:
        from .dialogs.local_ai_dialog import LocalAIDialog
        exec_dialog(LocalAIDialog(self))
        if self.ws:
            v = self.ws.views.get("community")
            if v is not None and v.isVisible():
                v.refresh()

    def _ai_idle(self) -> None:
        from ..services import local_ai
        busy = self.ws is not None and getattr(self.ws.views.get("community"), "worker", None) is not None
        if not busy and local_ai.stop_if_idle() and self.ws:
            self.ws.bottom.show_message("IA local desligada por estar parada (memória liberada).", 6000)

    def global_replace(self) -> None:
        from .dialogs.global_replace import GlobalReplaceDialog
        exec_dialog(GlobalReplaceDialog(self, self.ws))

    def quick_open(self) -> None:
        from .dialogs.quick_open import QuickOpen
        exec_dialog(QuickOpen(self, self.ws))

    def import_media(self) -> None:
        self.ws.show_panel("gallery")
        self.ws.open(("gallery",))
        self.ws.view("gallery").import_files()

    def import_text(self) -> None:
        from .dialogs.import_text import import_text_files
        import_text_files(self, self.ws)

    def toggle_theme(self) -> None:
        ap = dict(theme.appearance)
        if theme.dark:
            ap["_escuro"] = ap.get("escrita", "literario")
            ap["escrita"] = ap.get("_claro") or "luz"
        else:
            ap["_claro"] = ap.get("escrita", "luz")
            ap["escrita"] = ap.get("_escuro") or "literario"
        theme.configure(ap)
        self.config.set("aparencia", ap)
        self.config.set("theme", "dark" if theme.dark else "light")
        self.actions["dark"].setChecked(theme.dark)

    def appearance(self) -> None:
        from .dialogs.appearance import AppearanceDialog
        from .widgets.common import exec_dialog
        exec_dialog(AppearanceDialog(self, self.config))
        self.actions["dark"].setChecked(theme.dark)

    def toggle_typewriter(self, checked: bool) -> None:
        self.config.set("typewriter", bool(checked))
        if self.ws and self.ws.focus_mode:
            v = self.ws.current_view()
            if hasattr(v, "set_focus_mode"):
                v.set_focus_mode(True)

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def save_now(self) -> None:
        if not self.ws:
            return
        v = self.ws.current_view()
        if hasattr(v, "save_version"):
            v.save_version()
        else:
            self.ws.commit()
            self.ws.bottom.show_message("Tudo salvo.")

    def show_guide(self) -> None:
        from .dialogs.about import show_guide
        show_guide(self)

    def show_shortcuts(self) -> None:
        from .dialogs.about import show_shortcuts
        show_shortcuts(self)

    def show_about(self) -> None:
        from .dialogs.about import show_about
        show_about(self)

    def _fill_recent(self) -> None:
        self.recent_menu.clear()
        items = [r for r in self.config.recent() if Path(r["path"]).exists()]
        if not items:
            a = self.recent_menu.addAction("Nenhum projeto recente")
            a.setEnabled(False)
        for r in items[:12]:
            self.recent_menu.addAction(icons.icon("book"), r.get("name") or Path(r["path"]).name,
                                       lambda pp=r["path"]: self.open_project(pp))

    # ---- fechamento -------------------------------------------------------------
    def closeEvent(self, e: QCloseEvent) -> None:  # noqa: N802
        self._save_geometry()
        if not self.close_project():
            e.ignore()
            return
        from ..services import local_ai
        local_ai.stop()
        self.config.save()
        e.accept()
