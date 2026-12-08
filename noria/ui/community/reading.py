"""Leitura social com cara de livro publicado: página centralizada, tipografia literária, temas de papel, progresso,
capítulo anterior/seguinte e tela cheia. Comentários por trecho abrem numa gaveta lateral que some ao fechar."""
from __future__ import annotations

import html

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QPushButton,
                               QScrollArea, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from ...community import generation as gen, simulation as sim
from ..kit import Card, Meter, chip, label, pbutton
from ..theme import READING_THEMES, theme
from .common import ENV, PostCard, author_profile, avatar_for, ic, quote_label, when


def esc(s) -> str:
    return html.escape(str(s or ""))


class ReadingMixin:
    # ---- montagem --------------------------------------------------------------------------------------
    def _build_reading(self) -> None:
        self.reading = QWidget()
        self.reading.setProperty("panel", "page")
        lay = QVBoxLayout(self.reading)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("Header")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 6, 12, 6)
        bl.setSpacing(8)
        self.r_back = pbutton("Obra", "ghost", "arrow-left", self._reading_back, env=ENV)
        bl.addWidget(self.r_back)
        self.r_title = QLabel("")
        self.r_title.setProperty("role", "title")
        bl.addWidget(self.r_title, 1)
        self.r_edition = QComboBox()
        self.r_edition.setToolTip("Edições publicadas (congeladas) deste capítulo")
        self.r_edition.activated.connect(self._edition_changed)
        bl.addWidget(self.r_edition)
        self.r_general = pbutton("Comentários do capítulo", "soft", "message-circle", self.open_general, env=ENV)
        bl.addWidget(self.r_general)
        self.r_marks = QToolButton()
        self.r_marks.setCheckable(True)
        self.r_marks.setChecked(True)
        self.r_marks.setIcon(ic("message-square"))
        self.r_marks.setToolTip("Marcadores de comentário e clique no parágrafo para discutir")
        self.r_marks.toggled.connect(lambda _b: self.show_reading(keep=True))
        bl.addWidget(self.r_marks)
        self.r_aa = QToolButton()
        self.r_aa.setText("Aa")
        self.r_aa.setToolTip("Aparência da leitura: papel, sépia, noturno, claro; tamanho da letra")
        self.r_aa.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        m = QMenu(self.r_aa)
        for key, rt in READING_THEMES.items():
            m.addAction(rt["label"], lambda k=key: self._set_reading(leitura=k))
        m.addSeparator()
        m.addAction("Letra maior", lambda: self._set_reading(tamanho_leitura=min(24.0, self._rsize() + 1)))
        m.addAction("Letra menor", lambda: self._set_reading(tamanho_leitura=max(10.0, self._rsize() - 1)))
        m.addAction("Coluna mais larga", lambda: self._set_reading(largura_leitura=min(1000, self._rwidth() + 60)))
        m.addAction("Coluna mais estreita", lambda: self._set_reading(largura_leitura=max(420, self._rwidth() - 60)))
        self.r_aa.setMenu(m)
        bl.addWidget(self.r_aa)
        self.r_full = QToolButton()
        self.r_full.setIcon(ic("maximize"))
        self.r_full.setToolTip("Leitura em tela cheia (Esc sai)")
        self.r_full.clicked.connect(self.toggle_reading_full)
        bl.addWidget(self.r_full)
        lay.addWidget(bar)
        self.r_text = QTextBrowser()
        self.r_text.setProperty("kind", "page")
        self.r_text.setOpenLinks(False)
        self.r_text.setOpenExternalLinks(False)
        self.r_text.anchorClicked.connect(lambda url: self.link(url.toString()))
        self.r_text.viewport().installEventFilter(self)
        self.r_text.verticalScrollBar().valueChanged.connect(self._reading_progress)
        lay.addWidget(self.r_text, 1)
        foot = QWidget()
        foot.setObjectName("Header")
        foot.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(12, 6, 12, 6)
        self.r_prev = pbutton("Anterior", "ghost", "chevron-left", lambda: self._step_chapter(-1), env=ENV)
        fl.addWidget(self.r_prev)
        self.r_meter = Meter(0, "0%", height=5)  # com texto desde o início: altura certa para o número
        fl.addWidget(self.r_meter, 1)
        self.r_hint = label("", "small")
        fl.addWidget(self.r_hint)
        self.r_next = pbutton("Próximo", "ghost", "chevron-right", lambda: self._step_chapter(1), env=ENV)
        self.r_next.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        fl.addWidget(self.r_next)
        lay.addWidget(foot)
        self.stack.addWidget(self.reading)
        self.r_box = QPlainTextEdit()  # caixa do autor (recriada na gaveta)
        self._reading_full = False

    def _rsize(self) -> float:
        return float(theme.appearance.get("tamanho_leitura", 13.5))

    def _rwidth(self) -> int:
        return int(theme.appearance.get("largura_leitura", 680))

    def _set_reading(self, **kw) -> None:
        ap = dict(theme.appearance)
        ap.update(kw)
        self.ws.config.set("aparencia", ap)
        theme.configure(ap)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        if ev.type() == QEvent.Type.Resize and obj is self.r_text.viewport():
            QTimer.singleShot(0, self._center_column)
        return super().eventFilter(obj, ev)

    def _center_column(self) -> None:
        w = self.r_text.width()
        col = min(self._rwidth(), max(320, w - 60))
        side = max(24, (w - col) // 2)
        self.r_text.setViewportMargins(side, 0, side, 0)

    # ---- dados -----------------------------------------------------------------------------------------
    def _current_pub(self):
        s = self.ensure_store()
        pub_uid, _, ver = (self.arg or "").partition("|")
        p = s.publication(pub_uid)
        if not p:
            return None, None
        return p, (ver or p["current_version"])

    def _edition_changed(self, _i: int) -> None:
        p, _v = self._current_pub()
        if p:
            self.go("leitura", f"{p['uid']}|{self.r_edition.currentData()}")

    def _reading_back(self) -> None:
        p, _v = self._current_pub()
        if self._reading_full:
            self.toggle_reading_full()
        self.go("obra", p["work_uid"]) if p else self.go("obras")

    def _siblings(self, p) -> list[dict]:
        return self.ensure_store().publications(p["work_uid"])

    def _step_chapter(self, d: int) -> None:
        p, _v = self._current_pub()
        if not p:
            return
        sib = self._siblings(p)
        idx = next((i for i, x in enumerate(sib) if x["uid"] == p["uid"]), -1) + d
        if 0 <= idx < len(sib):
            self.selected_block = None
            self.close_drawer()
            self.go("leitura", sib[idx]["uid"])

    def _reading_progress(self) -> None:
        sb = self.r_text.verticalScrollBar()
        frac = 1.0 if sb.maximum() <= 0 else sb.value() / sb.maximum()
        self.r_meter.value = frac
        self.r_meter.text = f"{int(frac * 100)}%"
        self.r_meter.update()

    # ---- página do livro --------------------------------------------------------------------------------
    def show_reading(self, keep: bool = False) -> None:
        s = self.ensure_store()
        p, vuid = self._current_pub()
        if not p:
            self.r_title.setText("Publicação não encontrada")
            self.r_text.setHtml("")
            return
        v = s.version(vuid)
        work = s.one("SELECT title FROM works_public WHERE uid = ?", (p["work_uid"],))
        self.r_title.setText(f"{work['title'] if work else ''}  ·  {p['title']}")
        self.r_edition.blockSignals(True)
        self.r_edition.clear()
        for e in s.versions(p["uid"]):
            self.r_edition.addItem(f"Edição {e['number']}", e["uid"])
        self.r_edition.setCurrentIndex(max(0, self.r_edition.findData(vuid)))
        self.r_edition.setVisible(self.r_edition.count() > 1)
        self.r_edition.blockSignals(False)
        counts = {r[0]: r[1] for r in s.q("SELECT anchor_block, COUNT(*) FROM comments WHERE version_uid = ? AND "
                                         "status = 'visivel' AND anchor_block IS NOT NULL GROUP BY anchor_block",
                                         (vuid,))}
        general = s.val("SELECT COUNT(*) FROM comments WHERE publication_uid = ? AND anchor_block IS NULL AND "
                        "parent_uid IS NULL AND status = 'visivel'", (p["uid"],), 0)
        self.r_general.setText(f"Comentários do capítulo ({general})")
        rt = theme.reading()
        font = theme.appearance.get("fonte_leitura") or "Literata"
        size = self._rsize()
        marks = self.r_marks.isChecked()
        self.r_text.setStyleSheet(f"QTextBrowser {{ background: {rt['page']}; color: {rt['text']}; border: none; "
                                  f"border-radius: 0; }}")
        sib = self._siblings(p)
        idx = next((i for i, x in enumerate(sib) if x["uid"] == p["uid"]), 0)
        self.r_prev.setEnabled(idx > 0)
        self.r_next.setEnabled(idx < len(sib) - 1)
        self.r_hint.setText("Clique num parágrafo para discutir o trecho" if marks else "")
        out = [f"<div style=\"font-family: '{esc(font)}'; font-size: {size:.1f}pt; color: {rt['text']}\">",
               f"<p align='center' style=\"margin-top: 28px; font-family: Inter; font-size: {size * 0.62:.1f}pt; "
               f"letter-spacing: 3px; color: {rt['muted']}\">{esc(work['title'] if work else '').upper()}</p>",
               f"<p align='center' style=\"font-family: Inter; font-size: {size * 0.62:.1f}pt; letter-spacing: 2px; "
               f"color: {rt['accent']}; margin-top: 18px\">{'CAPÍTULO ' + str(int(p['ordinal']))}</p>",
               f"<p align='center' style=\"font-size: {size * 1.9:.1f}pt; margin: 6px 0 4px 0\">{esc(p['title'])}</p>",
               f"<p align='center' style=\"color: {rt['muted']}; font-family: Inter; font-size: {size * 0.6:.1f}pt; "
               f"margin-bottom: 26px\">edição {v['number']} · {v['words']} palavras · publicada e congelada</p>"]
        if p["author_note"]:
            out.append(f"<p align='center' style=\"font-style: italic; color: {rt['muted']}; margin-bottom: 24px\">"
                       f"Nota do autor: {esc(p['author_note'])}</p>")
        first = True
        for b in s.blocks(vuid):
            n = counts.get(b["uid"], 0)
            sel = b["uid"] == self.selected_block
            bg = f" background-color: {rt['mark']};" if sel else ""
            if b["kind"] == "break":
                out.append(f"<p align='center' style=\"color: {rt['accent']}; letter-spacing: 8px; margin: 22px 0\">"
                           f"* * *</p>")
                first = True
                continue
            inner = b["html"]
            if marks:
                inner = (f"<a href='blk:{b['uid']}' style=\"color: {rt['text']}; text-decoration: none\">{inner}</a>")
                if n:
                    inner += (f" <a href='blk:{b['uid']}' style=\"color: {rt['accent']}; text-decoration: none; "
                              f"font-family: Inter; font-size: {size * 0.62:.1f}pt\">&nbsp;◆&nbsp;{n}</a>")
            if b["kind"] == "h":
                out.append(f"<p align='center' style=\"font-size: {size * 1.25:.1f}pt; margin: 18px 0 10px 0;{bg}\">"
                           f"{inner}</p>")
                first = True
            else:
                indent = "0" if first else "1.6em"
                out.append(f"<p align='justify' style=\"text-indent: {indent}; margin: 0 0 {size * 0.55:.0f}px 0; "
                           f"line-height: 148%;{bg}\">{inner}</p>")
                first = False
        nxt = sib[idx + 1]["title"] if idx < len(sib) - 1 else ""
        out.append(f"<p align='center' style=\"color: {rt['accent']}; margin-top: 30px\">❦</p>")
        out.append(f"<p align='center' style=\"color: {rt['muted']}; font-family: Inter; font-size: {size * 0.65:.1f}pt;"
                   f" margin-bottom: 40px\">" + (f"Próximo: {esc(nxt)}" if nxt else "Fim do que foi publicado até agora")
                   + "</p></div>")
        bar = self.r_text.verticalScrollBar()
        pos = bar.value()
        self.r_text.setHtml("".join(out))
        self._center_column()
        if keep:
            QTimer.singleShot(0, lambda: bar.setValue(pos))
        else:
            bar.setValue(0)
        self._reading_progress()
        if self.drawer.isVisible() and getattr(self, "_drawer_kind", "") in ("trecho", "geral") and keep:
            self._fill_discussion()

    # ---- gaveta lateral ---------------------------------------------------------------------------------
    def open_drawer(self, content: QWidget, title: str, kind: str) -> None:
        self.close_drawer(keep_kind=True)
        self._drawer_kind = kind
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 10, 8, 6)
        hl.addWidget(label(title, "h3"), 1)
        det = QToolButton()
        det.setIcon(ic("arrow-up-right"))
        det.setToolTip("Destacar em uma janela separada")
        det.clicked.connect(lambda: self._detach(content, title))
        hl.addWidget(det)
        close = QToolButton()
        close.setIcon(ic("x"))
        close.setToolTip("Fechar o painel (a leitura recupera o espaço)")
        close.clicked.connect(self.close_drawer)
        hl.addWidget(close)
        self.drawer_lay.addWidget(head)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content.setMinimumWidth(0)
        sc.setWidget(content)
        self.drawer_lay.addWidget(sc, 1)
        self._drawer_content = content
        self.drawer.show()
        total = self.split.width()
        want = int(self.ws.config.get("comunidade_gaveta", 380))
        self.split.setSizes([max(400, total - want), want])

    def _drawer_moved(self, *_a) -> None:
        if self.drawer.isVisible():
            self.ws.config.set("comunidade_gaveta", self.split.sizes()[1], save=False)

    def close_drawer(self, keep_kind: bool = False) -> None:
        while self.drawer_lay.count():
            it = self.drawer_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.drawer.hide()
        if not keep_kind:
            self._drawer_kind = ""
            if self.selected_block and self.page == "leitura":
                self.selected_block = None
                self.show_reading(keep=True)

    def _detach(self, content: QWidget, title: str) -> None:
        d = QDialog(self)
        d.setWindowTitle(title)
        d.setWindowFlag(Qt.WindowType.Tool, True)
        theme.style_env(d, ENV)
        lay = QVBoxLayout(d)
        lay.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        lay.addWidget(sc)
        holder = self._drawer_content
        self._drawer_content = None
        while self.drawer_lay.count():
            it = self.drawer_lay.takeAt(0)
            w = it.widget()
            if w is not None and w is not holder:
                if isinstance(w, QScrollArea):
                    w.takeWidget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.drawer.hide()
        sc.setWidget(holder)
        d.resize(420, 620)
        d.show()

    # ---- discussão do trecho e do capítulo --------------------------------------------------------------
    def open_block(self, uid: str | None) -> None:
        if not uid:
            self.selected_block = None
            self.open_general()
            return
        self.selected_block = uid
        if self.page == "leitura":
            self.show_reading(keep=True)
        self._drawer_kind = "trecho"
        self._fill_discussion()

    def open_general(self) -> None:
        self.selected_block = None
        if self.page == "leitura":
            self.show_reading(keep=True)
        self._drawer_kind = "geral"
        self._fill_discussion()

    def _fill_discussion(self) -> None:
        s = self.ensure_store()
        p, vuid = self._current_pub()
        if not p:
            return
        kind = getattr(self, "_drawer_kind", "geral")
        blk = self.selected_block if kind == "trecho" else None
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 4, 14, 14)
        lay.setSpacing(10)
        st = sim.reader_stats(s, p["uid"])
        reac = sim.reaction_counts(s, p["uid"])
        line = f"{st['concluiram']} terminaram · {st['lendo']} lendo"
        if reac:
            line += " · " + " · ".join(f"{sim.REACTIONS.get(k, k)} {n}" for k, n in reac.items())
        lay.addWidget(label(line, "small", wrap=True))
        if blk:
            b = s.block(vuid, blk)
            if b:
                lay.addWidget(quote_label(b["text"], 260))
            rows = s.q("SELECT c.*, r.handle, r.name, r.avatar FROM comments c LEFT JOIN readers r ON r.uid = "
                       "c.reader_uid WHERE c.version_uid = ? AND (c.anchor_block = ? OR c.parent_uid IN (SELECT uid "
                       "FROM comments WHERE anchor_block = ?)) ORDER BY c.sim_time", (vuid, blk, blk))
        else:
            lay.addWidget(label("Comentários gerais do capítulo (sem trecho marcado).", "small", wrap=True))
            rows = s.q("SELECT c.*, r.handle, r.name, r.avatar FROM comments c LEFT JOIN readers r ON r.uid = "
                       "c.reader_uid WHERE c.publication_uid = ? AND (c.anchor_block IS NULL OR c.parent_uid IN "
                       "(SELECT uid FROM comments WHERE publication_uid = ? AND anchor_block IS NULL)) ORDER BY "
                       "c.sim_time", (p["uid"], p["uid"]))
        if not rows:
            lay.addWidget(label("Sem comentários aqui ainda. Pode ser fila pendente, leitores que ainda não chegaram "
                                "neste trecho ou falta de interesse — nada é inventado para preencher.", "hint",
                                wrap=True))
        by_parent: dict = {}
        for c in rows:
            by_parent.setdefault(c["parent_uid"], []).append(c)

        def add(c, depth):
            if c["status"] != "visivel":
                r = QHBoxLayout()
                r.addWidget(label("Comentário oculto.", "small"), 1)
                r.addWidget(pbutton("Mostrar", "link", None, lambda u=c["uid"]: self.action(f"mostrar_comentario|{u}"),
                                    env=ENV))
                lay.addLayout(r)
                return
            who = self.P(c["author_kind"], c["reader_uid"], c["handle"], c["name"], c["avatar"])
            other = "" if c["version_uid"] == vuid else " · sobre outra edição"
            card = PostCard(self, who, when_text=self.ago(c["sim_time"]) + other, body=c["body"],
                            generated=c["generator"] == "modelo", target_uid=c["uid"], compact=True,
                            voice="opiniao", on_reply=lambda u=c["uid"], h=who: self._reply_comment(u, h),
                            extra_actions=[] if c["author_kind"] == "autor" else
                            [_mini("Ocultar", lambda u=c["uid"]: self.action(f"ocultar_comentario|{u}"))])
            if depth:
                wrap = QWidget()
                wl = QHBoxLayout(wrap)
                wl.setContentsMargins(min(3, depth) * 18, 0, 0, 0)
                wl.addWidget(card)
                lay.addWidget(wrap)
            else:
                lay.addWidget(card)
            for ch in by_parent.get(c["uid"], []):
                add(ch, depth + 1)
        roots = [c for c in rows if c["parent_uid"] is None or c["parent_uid"] not in {x["uid"] for x in rows}]
        for c in roots:
            add(c, 0)
        lay.addWidget(label("RESPONDER COMO AUTOR", "section"))
        self.r_box = QPlainTextEdit()
        self.r_box.setProperty("kind", "composer")
        self.r_box.setPlaceholderText("Sua opinião (não vira fato da história)…")
        self.r_box.setMinimumHeight(80)
        self.r_box.setMaximumHeight(140)
        lay.addWidget(self.r_box)
        self.r_reply = None
        self.r_reply_lab = label("", "small")
        lay.addWidget(self.r_reply_lab)
        self.r_send = pbutton("Comentar neste trecho" if blk else "Comentário geral", "primary", "send",
                              self._author_comment, env=ENV)
        lay.addWidget(self.r_send, 0, Qt.AlignmentFlag.AlignRight)
        lay.addStretch(1)
        self.open_drawer(w, "Discussão do trecho" if blk else "Comentários do capítulo", kind)

    def _reply_comment(self, uid: str, who: dict) -> None:
        self.r_reply = uid
        self.r_reply_lab.setText(f"Respondendo a {'você' if who['kind'] == 'autor' else '@' + who['handle']} · "
                                 "Esc no texto cancela")
        self.r_send.setText("Responder")
        self.r_box.setFocus()

    def _author_comment(self) -> None:
        s = self.ensure_store()
        p, vuid = self._current_pub()
        text = self.r_box.toPlainText().strip()
        if not p or not text:
            return
        blk = self.selected_block if getattr(self, "_drawer_kind", "trecho") != "geral" else None
        gen.author_comment(s, p["uid"], vuid, text, blk or None, getattr(self, "r_reply", None))
        self.r_box.clear()
        self.toast("Comentário publicado. Leitores que leram este trecho podem responder quando o tempo avançar.")
        self.show_reading(keep=True)
        self._fill_discussion()

    # ---- tela cheia -------------------------------------------------------------------------------------
    def toggle_reading_full(self) -> None:
        main = self.ws.main
        self._reading_full = not self._reading_full
        self.top.setVisible(not self._reading_full)
        self.nav.setVisible(not self._reading_full)
        main.menuBar().setVisible(not self._reading_full)
        if self._reading_full:
            self._was_max = main.isMaximized()
            main.showFullScreen()
            from PySide6.QtGui import QKeySequence, QShortcut
            self._esc_full = QShortcut(QKeySequence(Qt.Key.Key_Escape), self.reading)
            self._esc_full.activated.connect(self.toggle_reading_full)
        else:
            main.showNormal()
            if getattr(self, "_was_max", False):
                main.showMaximized()
            if getattr(self, "_esc_full", None) is not None:
                self._esc_full.setEnabled(False)
                self._esc_full.deleteLater()
                self._esc_full = None
        self.r_full.setIcon(ic("minimize" if self._reading_full else "maximize"))


def _mini(text: str, slot):
    from ..kit import action
    return action(text, "eye-off", slot, "Moderação: ocultar", ENV)


__all__ = ["ReadingMixin", "Card", "chip", "author_profile", "avatar_for", "when", "QPushButton", "QSize"]
