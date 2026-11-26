"""Blocos do painel de propriedades: relações, notas vinculadas, histórico, menções."""
from __future__ import annotations

import re

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from ...core.notes import NOTE_TYPE_ICONS
from ...core.text import human_datetime, plural
from .. import icons
from ..theme import theme
from ..widgets import IconButton, clear_layout

LINK_RE = re.compile(r"\[\[([^\[\]\n|]+?)(?:\|[^\[\]\n]+?)?\]\]")


class ItemRow(QWidget):
    """Linha clicável: ícone + texto + (opcional) botão de remover."""
    clicked = Signal()
    removed = Signal()

    def __init__(self, icon_name: str, text: str, sub: str = "", color: str | None = None,
                 removable: bool = False, tooltip: str = "", rich: bool = False) -> None:
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 3, 2, 3)
        lay.setSpacing(7)
        ic = QLabel()
        ic.setPixmap(icons.render(icon_name, 15, color or theme["muted"], None, self.devicePixelRatioF()))
        ic.setFixedWidth(16)
        ic.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(0)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
        col.addWidget(lab)
        if sub:
            s = QLabel(sub)
            s.setProperty("role", "hint")
            s.setWordWrap(True)
            col.addWidget(s)
        lay.addLayout(col, 1)
        if removable:
            x = IconButton("x", "Remover", size=13)
            x.clicked.connect(self.removed.emit)
            lay.addWidget(x, 0, Qt.AlignmentFlag.AlignTop)
        if tooltip:
            self.setToolTip(tooltip)
        self.setStyleSheet("ItemRow:hover { background: %s; border-radius: 6px; }" % theme["bg4"])

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


def _empty(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setProperty("role", "hint")
    lab.setWordWrap(True)
    return lab


class RelationsBox(QWidget):
    def __init__(self, ws, ref: tuple, title: str) -> None:
        super().__init__()
        self.ws = ws
        self.ref = ref
        self.title = title
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(1)
        self.refresh()

    def add(self) -> None:
        from ..dialogs.pickers import RelationDialog
        RelationDialog.create(self, self.ws.project, self.ref[:2], self.title)

    def refresh(self) -> None:
        clear_layout(self.lay)
        rels = self.ws.project.relations.for_item(self.ref[0], self.ref[1])
        if not rels:
            self.lay.addWidget(_empty("Nenhuma relação ainda. Use + para ligar este item a personagens, locais, "
                                      "capítulos, eventos ou notas."))
            return
        for r in rels:
            other = f"<b>{_esc(r.other_title)}</b>"
            text = f"{_esc(r.label)} {other}" if r.outgoing else f"{other} <i>{_esc(r.label)}</i>"
            row = ItemRow(r.other_icon, text, r.other_subtitle + (f" · {r.note}" if r.note else ""),
                          removable=True, rich=True, tooltip=r.note)
            row.clicked.connect(lambda o=r.other: self.ws.open(o))
            row.removed.connect(lambda rid=r.id: self.ws.project.relations.remove(rid))
            self.lay.addWidget(row)


def _esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class LinkedNotesBox(QWidget):
    def __init__(self, ws, ref: tuple) -> None:
        super().__init__()
        self.ws = ws
        self.ref = ref
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(1)
        self.refresh()

    def new_note(self) -> None:
        p = self.ws.project
        info = p.item_info(*self.ref[:2]) or {"title": ""}
        nid = p.notes.create("note", None, "anotacao", f"Nota sobre {info['title']}")
        p.notes.link(nid, *self.ref[:2])
        self.ws.open(("note", nid))

    def link_existing(self) -> None:
        from ..dialogs.pickers import PickDialog
        r = PickDialog.pick(self, self.ws.project, "Vincular uma nota existente", {"note"})
        if r:
            self.ws.project.notes.link(r[1], *self.ref[:2])

    def refresh(self) -> None:
        clear_layout(self.lay)
        notes = self.ws.project.notes.linked_to(*self.ref[:2])
        if not notes:
            self.lay.addWidget(_empty("Nenhuma nota vinculada."))
        for n in notes:
            preview = (n["plain"] or "").strip().replace("\n", " ")[:90]
            row = ItemRow(NOTE_TYPE_ICONS.get(n["note_type"], "sticky-note"), n["title"], preview, removable=True,
                          tooltip="Clique para abrir")
            row.clicked.connect(lambda nid=n["id"]: self.ws.open(("note", nid)))
            row.removed.connect(lambda rid=n["relation_id"]: self.ws.project.relations.remove(rid))
            self.lay.addWidget(row)


class HistoryBox(QWidget):
    def __init__(self, ws, ref: tuple) -> None:
        super().__init__()
        self.ws = ws
        self.ref = ref
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(1)
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.lay)
        revs = self.ws.project.revisions.list(self.ref[0], self.ref[1])
        if not revs:
            self.lay.addWidget(_empty("As versões são guardadas sozinhas enquanto você escreve (a cada 10 min de "
                                      "trabalho) e ao fechar o projeto."))
            return
        for r in revs[:25]:
            reason = {"manual": " · guardada por você", "antes de grande remoção": " · antes de apagar muito texto",
                      "antes de restaurar": " · antes de restaurar", "ao fechar": " · ao fechar"}.get(r["reason"], "")
            row = ItemRow("history", human_datetime(r["created_at"]), plural(r["word_count"], "palavra") + reason)
            row.clicked.connect(lambda rid=r["id"]: self.open_revision(rid))
            self.lay.addWidget(row)
        if len(revs) > 25:
            self.lay.addWidget(_empty(f"+ {len(revs) - 25} versões mais antigas"))

    def open_revision(self, rev_id: int) -> None:
        from ..dialogs.simple import RevisionDialog
        self.ws.commit()
        d = RevisionDialog(self, self.ws.project, rev_id)
        if d.exec() == QDialog.DialogCode.Accepted:
            res = self.ws.project.revisions.restore(rev_id)
            if res:
                view = self.ws.current_view()
                if hasattr(view, "reload_from_db"):
                    view.reload_from_db()
                self.ws.bottom.show_message("Versão restaurada. O texto anterior foi guardado no histórico.")
                self.refresh()


class MentionsBox(QWidget):
    """Onde este registro é citado com [[nome]]."""

    def __init__(self, ws, entry_id: int) -> None:
        super().__init__()
        self.ws = ws
        self.entry_id = entry_id
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(1)
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.lay)
        p = self.ws.project
        e = p.encyclopedia.get(self.entry_id)
        if not e:
            return
        names = [e["name"]] + [a.strip() for a in (e["aliases"] or "").split(",") if a.strip()]
        found = p.search.mentions(names, exclude=("entry", self.entry_id))
        if not found:
            self.lay.addWidget(_empty(f"Escreva [[{e['name']}]] em qualquer texto para criar uma referência "
                                      "cruzada até aqui."))
            return
        for kind, rid, title in found:
            info = p.item_info(kind, rid)
            if not info or not info["active"]:
                continue
            row = ItemRow(info["icon"], title, info["subtitle"])
            name = e["name"]
            row.clicked.connect(lambda k=kind, i=rid, n=name: self.ws.open((k, i), focus_text=f"[[{n}") if k == "node"
                                else self.ws.open((k, i)))
            self.lay.addWidget(row)


class WikiLinksBox(QWidget):
    """Registros citados com [[nome]] no texto aberto."""

    def __init__(self, ws, ref: tuple) -> None:
        super().__init__()
        self.ws = ws
        self.ref = ref
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(1)
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.lay)
        p = self.ws.project
        table = {"node": "nodes", "note": "notes"}.get(self.ref[0])
        if not table:
            return
        plain = p.db.scalar(f"SELECT plain FROM {table} WHERE id = ?", (self.ref[1],), "") or ""
        seen = []
        for m in LINK_RE.finditer(plain):
            name = m.group(1).strip()
            if name.lower() not in [s.lower() for s in seen]:
                seen.append(name)
        if not seen:
            self.lay.addWidget(_empty("Escreva [[Nome]] no texto para citar um registro da enciclopédia "
                                      "(Ctrl+clique abre o registro)."))
            return
        for name in seen:
            e = p.encyclopedia.find_by_name(name)
            if e:
                info = p.item_info("entry", e["id"]) or {}
                row = ItemRow(info.get("icon", "user"), e["name"], info.get("subtitle", ""),
                              color=info.get("color") or None)
                row.clicked.connect(lambda eid=e["id"]: self.ws.open(("entry", eid)))
            else:
                row = ItemRow("circle-plus", name, "Não existe ainda — clique para criar", color=theme["warning"])
                row.clicked.connect(lambda n=name: self.ws.open_link(n))
            self.lay.addWidget(row)


class InfoGrid(QWidget):
    def __init__(self, rows: list[tuple[str, str]]) -> None:
        super().__init__()
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(4)
        for i, (k, v) in enumerate(rows):
            a = QLabel(k)
            a.setProperty("role", "hint")
            b = QLabel(v)
            b.setWordWrap(True)
            b.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            g.addWidget(a, i, 0, Qt.AlignmentFlag.AlignTop)
            g.addWidget(b, i, 1)
        g.setColumnStretch(1, 1)
