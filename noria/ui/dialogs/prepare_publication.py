"""Preparar publicação (passo 1) e publicar localmente (passo 2), ou guardar na fila.

O autor vê exatamente o que será publicado antes de confirmar. Nada vai para a internet.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QRadioButton, QSplitter,
                               QSpinBox, QTextBrowser, QVBoxLayout, QWidget)

from ...core.manuscript import KIND_LABELS
from ...core.text import format_int
from ...services import publication as pub
from ..widgets import button, confirm, error

NEW_WORK = -1


def blocks_html(blocks) -> str:
    """HTML de leitura para uma lista de blocos públicos (PBlock ou linhas do banco)."""
    out = []
    for b in blocks:
        kind = b.kind if hasattr(b, "kind") else b["kind"]
        html = b.html if hasattr(b, "html") else b["html"]
        if kind == "break":
            out.append(f'<p align="center">{html}</p>')
        elif kind == "h":
            out.append(f"<h3>{html}</h3>")
        elif kind == "quote":
            out.append(f'<blockquote style="margin-left:24px; margin-right:24px">{html}</blockquote>')
        elif kind == "li":
            out.append(f"<p>• {html}</p>")
        else:
            out.append(f"<p>{html}</p>")
    return "\n".join(out)


class PrepareDialog(QDialog):
    def __init__(self, main, ws, node_id: int | None, selection: tuple[int, int] | None = None,
                 item_id: int | None = None) -> None:
        super().__init__(main)
        self.main = main
        self.ws = ws
        self.p = ws.project
        self.item = pub.item(self.p, item_id) if item_id else None
        src = (self.item or {}).get("source") or {}
        self.node_id = node_id or src.get("node")
        self.selection = selection
        if self.item and src.get("range") and selection is None:
            self.selection = tuple(src["range"])
        self.node = self.p.manuscript.get(self.node_id) if self.node_id else None
        if not self.node:
            raise ValueError("o texto de origem não existe mais no manuscrito")
        self.result_version: int | None = None
        self.result_item: int | None = None
        republish = self.item is not None and self.item["current_version"]
        self.setWindowTitle("Nova edição" if republish else "Preparar publicação")
        self.resize(980, 640)
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        h = QLabel("Nova edição" if republish else "Publicar")
        h.setProperty("role", "h2")
        lay.addWidget(h)
        head = QLabel("Confira a prévia ao lado e confirme — os dados do manuscrito já vêm preenchidos. "
                      "<b>Publicação local e simulada:</b> nada sai do seu computador, e a edição fica congelada "
                      "(mudar o rascunho depois não altera o que os leitores leram).")
        head.setWordWrap(True)
        head.setProperty("role", "hint")
        lay.addWidget(head)
        split = QSplitter(Qt.Orientation.Horizontal)
        lay.addWidget(split, 1)
        left = QWidget()
        form = QFormLayout(left)
        form.setContentsMargins(0, 0, 8, 0)
        self.work = QComboBox()
        book = pub.book_of(self.p, self.node_id)
        linked = pub.work_for_node(self.p, self.node_id)
        for w in pub.works(self.p):
            self.work.addItem(f"Obra: {w['title']}", w["id"])
        if not linked:
            self.work.insertItem(0, f"Nova obra: {book['title'] if book else 'Contos e extras'}", NEW_WORK)
            self.work.setCurrentIndex(0)
        else:
            self.work.setCurrentIndex(max(0, self.work.findData(linked["id"])))
        self.new_work_name = QLineEdit(book["title"] if book else "Contos e extras")
        self.kind = QComboBox()
        for k, label in pub.KINDS.items():
            self.kind.addItem(label, k)
        self.title = QLineEdit()
        self.number = QSpinBox()
        self.number.setRange(1, 9999)
        self.number.setToolTip("Numeração na obra (o próximo número livre já vem escolhido)")
        self.parts = QListWidget()
        self.parts.setMaximumHeight(150)
        self.only_sel = QCheckBox("Somente o trecho selecionado no editor")
        self.only_sel.setVisible(self.selection is not None)
        self.only_sel.setChecked(self.selection is not None)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("Nota do autor (opcional) — aparece junto da publicação")
        self.note.setMaximumHeight(70)
        if republish:
            self.work.setEnabled(False)
            self.kind.setEnabled(False)
            self.change = QButtonGroup(self)
            r1 = QRadioButton("Errata (correções pequenas: ortografia, digitação)")
            r2 = QRadioButton("Nova edição (mudança de conteúdo)")
            r1.setChecked(True)
            self.change.addButton(r1, 0)
            self.change.addButton(r2, 1)
            box = QVBoxLayout()
            box.addWidget(r1)
            box.addWidget(r2)
            hold = QWidget()
            hold.setLayout(box)
            form.addRow("Tipo de mudança:", hold)
            self.note.setPlaceholderText("O que mudou (opcional) — os leitores veem um aviso discreto")
        form.addRow("Título:", self.title)
        form.addRow("Onde:", self.work)
        form.addRow("Nome da obra:", self.new_work_name)
        form.addRow("Tipo:", self.kind)
        form.addRow("Número:", self.number)
        form.addRow("Entra na publicação:", self.parts)
        self._form = form
        if republish:
            self.number.setVisible(False)
            form.labelForField(self.number).setVisible(False)
        form.addRow("", self.only_sel)
        form.addRow("Nota:", self.note)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setProperty("role", "hint")
        form.addRow("", self.summary)
        split.addWidget(left)
        self.preview = QTextBrowser()
        self.preview.setOpenLinks(False)
        from ..theme import theme
        rt = theme.reading()
        self.preview.setStyleSheet(f"QTextBrowser {{ background: {rt['page']}; color: {rt['text']}; border: none; "
                                   f"border-radius: 10px; padding: 18px 26px; }}")
        split.addWidget(self.preview)
        split.setSizes([400, 560])
        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(button("Cancelar", None, slot=self.reject))
        self.queue_btn = button("Guardar na fila", None, "list-todo", self._queue,
                                "Prepara sem publicar. Você publica quando quiser, pela tela Publicações.")
        self.queue_btn.setVisible(not republish)
        btns.addWidget(self.queue_btn)
        self.pub_btn = button("Publicar edição" if republish else "Publicar agora", "primary", "file-up", self._publish)
        btns.addWidget(self.pub_btn)
        lay.addLayout(btns)

        prep0 = pub.compose(self.p, self.node_id)
        include = src.get("include")
        for part in prep0.parts:
            it = QListWidgetItem(f"{KIND_LABELS.get(part.kind, '')}: {part.title} ({format_int(part.words)} palavras)")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            on = part.included if include is None else part.node_id in include
            node = self.p.manuscript.get(part.node_id) or {}
            if include is None and not node.get("include_export", 1):
                on = False
            it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, part.node_id)
            self.parts.addItem(it)
        self.title.setText(self.item["title"] if self.item else prep0.title)
        k = self.item["kind"] if self.item else prep0.kind
        self.kind.setCurrentIndex(max(0, self.kind.findData(k)))
        if self.item:
            self.note.setPlainText("" if republish else self.item["author_note"])
        self.work.currentIndexChanged.connect(self._refresh)
        self.parts.itemChanged.connect(lambda _i: self._refresh())
        self.only_sel.toggled.connect(lambda _b: self._refresh())
        self.title.textChanged.connect(lambda _t: self._refresh())
        self._refresh()

    def prepared(self) -> pub.Prepared:
        include = [self.parts.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.parts.count())
                   if self.parts.item(i).checkState() == Qt.CheckState.Checked]
        sel = self.selection if (self.selection is not None and self.only_sel.isChecked()) else None
        return pub.compose(self.p, self.node_id, include, sel, self.title.text().strip(), self.kind.currentData())

    def _refresh(self) -> None:
        new = self.work.currentData() == NEW_WORK
        self.new_work_name.setVisible(new)
        self._form.labelForField(self.new_work_name).setVisible(new)
        many = self.parts.count() > 1
        self.parts.setVisible(many)
        self._form.labelForField(self.parts).setVisible(many)
        if not self.item:
            wid = self.work.currentData()
            nxt = 1 if wid == NEW_WORK else int(pub.next_ordinal(self.p, wid))
            if getattr(self, "_auto_number", None) in (None, self.number.value()):
                self.number.setValue(nxt)
                self._auto_number = nxt
        self.parts.setEnabled(not (self.selection is not None and self.only_sel.isChecked()))
        prep = self.prepared()
        from ..theme import theme
        rt = theme.reading()
        font = theme.appearance.get("fonte_leitura") or "Literata"
        size = float(theme.appearance.get("tamanho_leitura", 13.5))
        self.preview.setHtml(f"<div style=\"font-family: '{font}'; font-size: {size:.1f}pt; color: {rt['text']}\">"
                             f"<p align='center' style=\"font-family: Inter; font-size: {size * 0.62:.1f}pt; "
                             f"letter-spacing: 2px; color: {rt['accent']}\">PRÉVIA DA EDIÇÃO</p>"
                             f"<p align='center' style=\"font-size: {size * 1.7:.1f}pt\">{prep.title}</p>"
                             + blocks_html(prep.blocks) + "</div>")
        self.summary.setText(f"{format_int(prep.words)} palavras.\n{prep.describe()}")
        ok = bool(prep.words) and bool(self.title.text().strip())
        self.pub_btn.setEnabled(ok)
        self.queue_btn.setEnabled(ok)

    def _work_id(self) -> int:
        wid = self.work.currentData()
        if wid == NEW_WORK:
            book = pub.book_of(self.p, self.node_id)
            wid = pub.create_work(self.p, self.new_work_name.text().strip() or "Obra sem título",
                                  book["id"] if book else None)
        return wid

    def _explain_once(self) -> bool:
        if self.main.config.get("publish_explained"):
            return True
        ok = confirm(self, "Publicar localmente",
                     "Publicar no NÓRIA cria uma edição congelada do texto, guardada só neste computador.\n\n"
                     "• Nada é enviado para a internet nem para pessoas reais.\n"
                     "• Se a comunidade simulada estiver ativa, os leitores fictícios passam a poder ler esta "
                     "edição — e somente ela.\n"
                     "• Editar o rascunho depois não muda a edição publicada; para isso existe “Nova edição”.\n"
                     "• Publicar não marca o texto como “Final” nem muda nada no manuscrito.",
                     "Entendi, publicar")
        if ok:
            self.main.config.set("publish_explained", True)
        return ok

    def _queue(self) -> None:
        try:
            wid = self._work_id()
            self.result_item = pub.prepare(self.p, wid, self.prepared(), self.note.toPlainText().strip(),
                                           float(self.number.value()))
        except ValueError as exc:
            error(self, "Não foi possível guardar", str(exc).capitalize() + ".")
            return
        self.accept()

    def _publish(self) -> None:
        if not self._explain_once():
            return
        self.ws.commit()
        prep = self.prepared()
        try:
            if self.item:
                change = "primeira"
                if self.item["current_version"]:
                    change = "errata" if self.change.checkedId() == 0 else "nova_edicao"
                self.result_version = pub.publish(self.p, self.item["id"], prep, change,
                                                  self.note.toPlainText().strip())
                self.result_item = self.item["id"]
            else:
                wid = self._work_id()
                self.result_version = pub.publish_new(self.p, wid, prep, self.note.toPlainText().strip(),
                                                      float(self.number.value()))
                self.result_item = pub.version(self.p, self.result_version)["item_id"]
        except ValueError as exc:
            error(self, "Não foi possível publicar", str(exc).capitalize() + ".")
            return
        self.accept()
