"""Organizar: dar destino a um texto (rascunho, capítulo, cena, dividir, juntar, levar a outro projeto)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QRadioButton, QStackedWidget, QVBoxLayout, QWidget)

from ...core.manuscript import DOCUMENT_KINDS, KIND_LABELS
from ...core.project import Project, ProjectError, is_project_dir
from ...core.text import format_int, plural
from ...services import desk
from ..widgets import button, error, info

OPTIONS = [
    ("draft", "Guardar como rascunho", "pen-line"),
    ("chapter", "Transformar em capítulo", "file-text"),
    ("scene", "Acrescentar como cena de um capítulo", "text"),
    ("split", "Dividir em vários textos", "rows-3"),
    ("merge", "Juntar a outro texto", "layers"),
    ("transfer", "Levar para outro projeto", "folder-open"),
]
NEW_BOOK = -100


def _books_in(folder: Path) -> list[tuple[int, str]]:
    """Livros de outro projeto, lidos sem abrir o projeto (somente leitura)."""
    try:
        con = sqlite3.connect(f"file:{folder / 'projeto.noria'}?mode=ro", uri=True, timeout=2)
        try:
            rows = con.execute("SELECT id, title FROM nodes WHERE kind = 'book' AND parent_id IS NULL AND "
                               "trashed_at IS NULL ORDER BY position, id").fetchall()
        finally:
            con.close()
        return [(int(r[0]), str(r[1])) for r in rows]
    except sqlite3.Error:
        return []


class OrganizeDialog(QDialog):
    def __init__(self, main, ws, node_id: int) -> None:
        super().__init__(main)
        self.main = main
        self.ws = ws
        self.p: Project = ws.project
        self.node_id = node_id
        self.node = self.p.manuscript.get(node_id) or {}
        self.result_ref: tuple | None = None
        self.setWindowTitle("Organizar texto")
        self.setMinimumWidth(640)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        head = QLabel(f"<b>{self.node.get('title', '')}</b> — {KIND_LABELS.get(self.node.get('kind', ''), '')}, "
                      f"{plural(int(self.node.get('word_count') or 0), 'palavra')}")
        head.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(head)
        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.setFixedWidth(250)
        from .. import icons
        for key, label, icon_name in OPTIONS:
            self.list.addItem(label)
            it = self.list.item(self.list.count() - 1)
            it.setIcon(icons.icon(icon_name))
            it.setData(Qt.ItemDataRole.UserRole, key)
        body.addWidget(self.list)
        self.pages = QStackedWidget()
        body.addWidget(self.pages, 1)
        lay.addLayout(body, 1)
        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        self.preview.setProperty("role", "hint")
        self.preview.setMinimumHeight(54)
        lay.addWidget(self.preview)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Cancelar", None, slot=self.reject))
        self.apply_btn = button("Aplicar", "primary", "check", self._apply)
        row.addWidget(self.apply_btn)
        lay.addLayout(row)
        self._build_pages()
        self.list.currentRowChanged.connect(self._page_changed)
        self.list.setCurrentRow(1 if self.node.get("kind") in ("draft", "text") else 0)

    # ---- páginas ------------------------------------------------------------
    def _form(self) -> tuple[QWidget, QFormLayout]:
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(8, 0, 0, 0)
        self.pages.addWidget(w)
        return w, f

    def _build_pages(self) -> None:
        m = self.p.manuscript
        flat = m.flat("manuscript")
        drafts = m.flat("drafts")
        # rascunho
        _w, f = self._form()
        self.folder = QComboBox()
        self.folder.addItem("Rascunhos e textos (início)", None)
        for n in drafts:
            if n.kind == "folder" and n.id != self.node_id:
                self.folder.addItem(f"Pasta: {n.title}", n.id)
        f.addRow("Onde:", self.folder)
        self.folder.currentIndexChanged.connect(self._update_preview)
        # capítulo
        _w, f = self._form()
        self.container = QComboBox()
        for n in flat:
            if n.kind == "book":
                self.container.addItem(f"Livro: {n.title}", n.id)
            elif n.kind == "part":
                self.container.addItem(f"    Parte: {n.title}", n.id)
        self.container.addItem("Um livro novo…", NEW_BOOK)
        self.new_book = QLineEdit()
        self.new_book.setPlaceholderText("Nome do livro novo")
        self.chapter_after = QComboBox()
        f.addRow("Em:", self.container)
        f.addRow("", self.new_book)
        f.addRow("Posição:", self.chapter_after)
        self.container.currentIndexChanged.connect(self._fill_chapter_after)
        self.new_book.textChanged.connect(self._update_preview)
        self.chapter_after.currentIndexChanged.connect(self._update_preview)
        self._fill_chapter_after()
        # cena
        _w, f = self._form()
        self.chapter = QComboBox()
        for n in flat:
            if n.kind == "chapter" and n.id != self.node_id:
                book = next((a["title"] for a in m.ancestors(n.id) if a["kind"] == "book"), "")
                self.chapter.addItem(f"{n.title}  ({book})" if book else n.title, n.id)
        self.scene_after = QComboBox()
        f.addRow("Capítulo:", self.chapter)
        f.addRow("Posição:", self.scene_after)
        self.chapter.currentIndexChanged.connect(self._fill_scene_after)
        self.scene_after.currentIndexChanged.connect(self._update_preview)
        self._fill_scene_after()
        # dividir
        _w, f = self._form()
        self.split_mode = QComboBox()
        self.split_mode.addItem("Nos títulos do texto", "headings")
        self.split_mode.addItem("Nos separadores de cena (* * *)", "separator")
        self.split_into = QComboBox()
        self.split_into.addItem("Mesmo tipo, no mesmo lugar", None)
        for n in flat:
            if n.kind in ("book", "part"):
                self.split_into.addItem(f"Capítulos em: {n.title}", n.id)
        self.split_list = QListWidget()
        self.split_list.setMaximumHeight(160)
        f.addRow("Dividir:", self.split_mode)
        f.addRow("Os pedaços viram:", self.split_into)
        f.addRow("Prévia:", self.split_list)
        self.split_mode.currentIndexChanged.connect(self._update_preview)
        self.split_into.currentIndexChanged.connect(self._update_preview)
        # juntar
        _w, f = self._form()
        self.merge_target = QComboBox()
        for n in flat + drafts:
            if n.kind in DOCUMENT_KINDS and n.id != self.node_id:
                self.merge_target.addItem(f"{KIND_LABELS[n.kind]}: {n.title}", n.id)
        self.merge_sep = QCheckBox("Separar com um separador de cena")
        self.merge_sep.setChecked(True)
        f.addRow("Acrescentar ao fim de:", self.merge_target)
        f.addRow("", self.merge_sep)
        self.merge_target.currentIndexChanged.connect(self._update_preview)
        # outro projeto
        _w, f = self._form()
        self.target = QComboBox()
        here = str(self.p.folder.resolve())
        inbox = desk.inbox_folder(self.main.config)
        cands = []
        if inbox.is_dir() and str(inbox.resolve()) != here and is_project_dir(inbox):
            cands.append(("Caixa de entrada", str(inbox)))
        for r in self.main.config.recent():
            pth = Path(r["path"])
            if is_project_dir(pth) and str(pth.resolve()) != here and str(pth) not in [c[1] for c in cands]:
                cands.append((r.get("name") or pth.name, str(pth)))
        for name, pth in cands:
            self.target.addItem(name, pth)
        browse = button("Procurar…", "ghost", "folder-open", self._browse)
        trow = QHBoxLayout()
        trow.addWidget(self.target, 1)
        trow.addWidget(browse)
        self.transfer_as = QComboBox()
        self.transfer_mode = QButtonGroup(self)
        mv = QRadioButton("Mover (o original vai para a lixeira deste projeto)")
        cp = QRadioButton("Copiar (o original fica aqui)")
        mv.setChecked(True)
        self.transfer_mode.addButton(mv, 0)
        self.transfer_mode.addButton(cp, 1)
        f.addRow("Projeto:", trow)
        f.addRow("Como:", self.transfer_as)
        f.addRow("", mv)
        f.addRow("", cp)
        self.target.currentIndexChanged.connect(self._fill_transfer_as)
        self.transfer_as.currentIndexChanged.connect(self._update_preview)
        self.transfer_mode.idClicked.connect(lambda _i: self._update_preview())
        self._fill_transfer_as()

    def _fill_chapter_after(self) -> None:
        cid = self.container.currentData()
        self.new_book.setVisible(cid == NEW_BOOK)
        self.chapter_after.clear()
        self.chapter_after.addItem("No fim", None)
        if cid and cid != NEW_BOOK:
            for c in self.p.manuscript.children(cid):
                if c["kind"] == "chapter" and c["id"] != self.node_id:
                    self.chapter_after.addItem(f"Depois de: {c['title']}", c["id"])
        self._update_preview()

    def _fill_scene_after(self) -> None:
        self.scene_after.clear()
        self.scene_after.addItem("No fim", None)
        cid = self.chapter.currentData()
        if cid:
            for c in self.p.manuscript.children(cid):
                if c["id"] != self.node_id:
                    self.scene_after.addItem(f"Depois de: {c['title']}", c["id"])
        self._update_preview()

    def _fill_transfer_as(self) -> None:
        self.transfer_as.clear()
        self.transfer_as.addItem("Rascunho", ("draft", None))
        pth = self.target.currentData()
        if pth:
            for bid, title in _books_in(Path(pth)):
                self.transfer_as.addItem(f"Capítulo no fim de: {title}", ("chapter", bid))
        self._update_preview()

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Escolha a pasta do projeto", str(self.main.config.projects_dir()))
        if path and is_project_dir(Path(path)):
            self.target.addItem(Path(path).name, path)
            self.target.setCurrentIndex(self.target.count() - 1)
        elif path:
            error(self, "Pasta sem projeto", "Essa pasta não é um projeto do NÓRIA.")

    def _page_changed(self, row: int) -> None:
        self.pages.setCurrentIndex(row)
        self._update_preview()

    def key(self) -> str:
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else ""

    # ---- prévia ---------------------------------------------------------------
    def _update_preview(self) -> None:
        if not hasattr(self, "apply_btn"):
            return
        k = self.key()
        title = self.node.get("title", "")
        ok, text = True, ""
        has_kids = bool(self.p.manuscript.children(self.node_id))
        if k == "draft":
            where = self.folder.currentText()
            ok = not has_kids
            text = (f"“{title}” vira um rascunho em {where}. Texto, versões, relações e menções continuam iguais."
                    if ok else "Este texto tem cenas dentro; mova as cenas antes de transformá-lo em rascunho.")
        elif k == "chapter":
            cid = self.container.currentData()
            if cid is None:
                ok, text = False, "Não há livros neste projeto. Escolha “Um livro novo…”."
            elif cid == NEW_BOOK and not self.new_book.text().strip():
                ok, text = False, "Dê um nome ao livro novo."
            else:
                where = self.new_book.text().strip() if cid == NEW_BOOK else self.container.currentText().split(": ", 1)[-1]
                text = (f"“{title}” vira um capítulo de “{where}” ({self.chapter_after.currentText().lower()}). "
                        "Nada do texto muda; o histórico de versões continua junto.")
        elif k == "scene":
            ok = self.chapter.count() > 0 and not has_kids
            text = (f"“{title}” vira uma cena de “{self.chapter.currentText()}” "
                    f"({self.scene_after.currentText().lower()})." if ok else
                    "Não há capítulos para receber a cena." if self.chapter.count() == 0 else
                    "Este texto tem itens dentro e não pode virar cena.")
        elif k == "split":
            pieces = desk.split_preview(self.p, self.node_id, self.split_mode.currentData())
            self.split_list.clear()
            for t, h in pieces:
                w, _c = desk.words_of(h)
                self.split_list.addItem(f"{t}  —  {plural(w, 'palavra')}")
            ok = len(pieces) >= 2
            into = self.split_into.currentData()
            text = (f"O texto será dividido em {len(pieces)} partes. O primeiro pedaço continua sendo este texto; "
                    f"os outros são criados logo depois{' como capítulos' if into else ''}. A versão atual "
                    "fica guardada no histórico." if ok else
                    "Não encontrei onde dividir: use títulos (Título 1, 2, 3) ou separadores de cena no texto.")
        elif k == "merge":
            ok = self.merge_target.count() > 0 and not has_kids
            text = (f"Todo o texto de “{title}” vai para o fim de “{self.merge_target.currentText()}”. A versão "
                    f"anterior do destino fica no histórico e “{title}” vai para a lixeira (dá para restaurar)."
                    if ok else "Não há outro texto para juntar, ou este texto tem itens dentro.")
        elif k == "transfer":
            if self.target.count() == 0:
                ok, text = False, "Nenhum outro projeto conhecido. Use “Procurar…”."
            else:
                rep = desk.transfer_preview(self.p, self.node_id)
                move = self.transfer_mode.checkedId() == 0
                text = (f"Uma cópia de “{title}” (com {plural(rep.revisions, 'versão', 'versões')} do histórico) "
                        f"vai para “{self.target.currentText()}” como {self.transfer_as.currentText().lower()}. "
                        + ("Depois o original vai para a lixeira deste projeto. " if move else "")
                        + ("Não vão junto: " + "; ".join(rep.left_behind) + "." if rep.left_behind else ""))
        self.preview.setText(text)
        self.apply_btn.setEnabled(ok)

    # ---- aplicar ----------------------------------------------------------------
    def _apply(self) -> None:
        self.ws.commit()
        k = self.key()
        try:
            if k == "draft":
                desk.place(self.p, self.node_id, "draft" if self.node.get("kind") != "text" else "text",
                           self.folder.currentData())
                self.result_ref = ("node", self.node_id)
            elif k == "chapter":
                cid = self.container.currentData()
                if cid == NEW_BOOK:
                    cid = self.p.manuscript.create("book", None, self.new_book.text().strip())
                desk.place(self.p, self.node_id, "chapter", cid, self.chapter_after.currentData())
                self.result_ref = ("node", self.node_id)
            elif k == "scene":
                desk.place(self.p, self.node_id, "scene", self.chapter.currentData(), self.scene_after.currentData())
                self.result_ref = ("node", self.node_id)
            elif k == "split":
                into = self.split_into.currentData()
                ids = desk.split(self.p, self.node_id, self.split_mode.currentData(),
                                 "chapter" if into else None, into if into else -1)
                self.ws.bottom.show_message(f"Texto dividido em {len(ids)} partes.")
                self.result_ref = ("node", ids[0])
            elif k == "merge":
                dst = self.merge_target.currentData()
                desk.merge(self.p, self.node_id, dst, self.merge_sep.isChecked())
                self.result_ref = ("node", dst)
            elif k == "transfer":
                self._transfer()
                return
        except ValueError as exc:
            error(self, "Não foi possível organizar", str(exc).capitalize() + ".")
            return
        self.accept()

    def _transfer(self) -> None:
        pth = Path(self.target.currentData())
        kind, book = self.transfer_as.currentData()
        try:
            dst = Project.open(pth)
        except ProjectError as exc:
            error(self, "Não foi possível abrir o outro projeto", f"{exc}\n\nFeche-o na outra janela e tente de novo.")
            return
        dst_name = dst.name
        try:
            if kind == "chapter" and not dst.manuscript.get(book):
                raise ValueError("o livro escolhido não existe mais")
            fn = desk.move_to_project if self.transfer_mode.checkedId() == 0 else desk.copy_to_project
            src_kind = self.node.get("kind")
            kind = kind if kind == "chapter" else ("text" if src_kind == "text" else "draft")
            rep = fn(self.p, self.node_id, dst, kind, book if kind == "chapter" else None)
        except ValueError as exc:
            error(self, "Não foi possível levar o texto", str(exc).capitalize() + ".")
            return
        finally:
            dst.close()
        info(self, "Texto levado", f"O texto está agora em “{dst_name}”"
                                   f" ({format_int(rep.revisions)} versões do histórico foram junto).")
        self.result_ref = None
        self.accept()
