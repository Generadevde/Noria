"""Diálogos simples e reutilizáveis."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QPushButton, QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QTextBrowser,
                               QVBoxLayout)

from ...core.project import Project
from ...core.text import human_datetime, plural
from .. import icons
from ..widgets.common import exec_dialog


def _buttons(dlg: QDialog, ok: str = "OK", cancel: str | None = "Cancelar", danger: bool = False) -> QDialogButtonBox:
    flags = QDialogButtonBox.StandardButton.Ok
    if cancel:
        flags |= QDialogButtonBox.StandardButton.Cancel
    bb = QDialogButtonBox(flags)
    b = bb.button(QDialogButtonBox.StandardButton.Ok)
    b.setText(ok)
    b.setProperty("kind", "danger" if danger else "primary")
    if cancel:
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    return bb


def choose_category(parent, p: Project, text: str) -> int | None:
    dlg = QDialog(parent)
    dlg.setWindowTitle("Escolher categoria")
    dlg.resize(380, 420)
    lay = QVBoxLayout(dlg)
    lab = QLabel(text)
    lab.setWordWrap(True)
    lay.addWidget(lab)
    lst = QListWidget()
    lst.setIconSize(QSize(18, 18))
    for c in p.encyclopedia.categories():
        it = QListWidgetItem(icons.icon(c["icon"], fixed=c["color"] or None), c["name"])
        it.setData(Qt.ItemDataRole.UserRole, c["id"])
        lst.addItem(it)
    if lst.count():
        lst.setCurrentRow(0)
    lst.itemDoubleClicked.connect(lambda _i: dlg.accept())
    lay.addWidget(lst, 1)
    lay.addWidget(_buttons(dlg, "Criar registro"))
    if exec_dialog(dlg) == QDialog.DialogCode.Accepted and lst.currentItem():
        return lst.currentItem().data(Qt.ItemDataRole.UserRole)
    return None


class RevisionDialog(QDialog):
    """Mostra uma versão antiga do texto e permite restaurá-la."""

    def __init__(self, parent, p: Project, rev_id: int) -> None:
        super().__init__(parent)
        rev = p.revisions.get(rev_id) or {}
        self.setWindowTitle("Versão anterior")
        self.resize(720, 620)
        lay = QVBoxLayout(self)
        title = QLabel(f"{rev.get('title', '')}")
        title.setProperty("role", "h2")
        lay.addWidget(title)
        reason = {"auto": "automática", "manual": "guardada por você", "ao fechar": "ao fechar o projeto",
                  "antes de grande remoção": "antes de uma grande remoção de texto",
                  "antes de restaurar": "antes de restaurar outra versão"}.get(rev.get("reason", ""), rev.get("reason", ""))
        sub = QLabel(f"{human_datetime(rev.get('created_at'))} · {plural(rev.get('word_count', 0), 'palavra')} · "
                     f"versão {reason}")
        sub.setProperty("role", "muted")
        lay.addWidget(sub)
        view = QTextBrowser()
        view.setOpenLinks(False)
        from ..editor.textformat import clean_html
        view.setHtml(clean_html(rev.get("content", "")))
        lay.addWidget(view, 1)
        # comparar com o texto atual (só leitura): o que saiu aparece riscado, o que entrou sublinhado
        from PySide6.QtWidgets import QApplication, QCheckBox, QHBoxLayout
        from ...services.richtext import html_plain
        from ...services.textdiff import diff_html
        from ..theme import theme
        current = ""
        if rev.get("target_type") == "node":
            current = (p.manuscript.get(rev.get("target_id")) or {}).get("plain", "")
        elif rev.get("target_type") == "note":
            current = (p.notes.get(rev.get("target_id")) or {}).get("plain", "")
        row = QHBoxLayout()
        cmp = QCheckBox("Comparar com o texto atual")
        stat = QLabel("")
        stat.setProperty("role", "hint")

        def toggle(on: bool) -> None:
            if on:
                body, st = diff_html(html_plain(rev.get("content", "")), current, theme["danger"], theme["success"])
                view.setHtml(f"<div style='line-height:150%'>{body}</div>")
                stat.setText(f"Riscado: só nesta versão ({st['removidas']} palavras) · sublinhado: só no texto atual "
                             f"({st['inseridas']} palavras). Selecione um trecho e copie para recuperá-lo.")
            else:
                view.setHtml(clean_html(rev.get("content", "")))
                stat.setText("")

        cmp.toggled.connect(toggle)
        copy = QPushButton("Copiar seleção")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(view.textCursor().selectedText()
                                                                      .replace("\u2029", "\n")))
        row.addWidget(cmp)
        row.addWidget(stat, 1)
        row.addWidget(copy)
        lay.addLayout(row)
        hint = QLabel("Restaurar substitui o texto atual por esta versão. O texto atual é guardado antes no histórico, "
                      "então nada se perde.")
        hint.setWordWrap(True)
        hint.setProperty("role", "hint")
        lay.addWidget(hint)
        lay.addWidget(_buttons(self, "Restaurar esta versão", "Fechar"))


def text_dialog(parent, title: str, text: str) -> None:
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.resize(560, 480)
    lay = QVBoxLayout(dlg)
    view = QTextBrowser()
    view.setOpenExternalLinks(True)
    view.setHtml(text)
    lay.addWidget(view, 1)
    lay.addWidget(_buttons(dlg, "Fechar", None))
    exec_dialog(dlg)
