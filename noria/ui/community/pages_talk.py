"""Conversar e participar: fórum, capítulos, teorias, debates/Power Scaling, iceberg, petições, enquetes,
entrevistas, fã-clubes e leitura coletiva."""
from __future__ import annotations


from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from ...community import culture, forum, interviews as iv, petitions as pet, simulation as sim, theories as th
from ..kit import Bars, Card, ClickRow, FlowLayout, Meter, Segmented, action, chip, label, pbutton
from .common import ENV, PostCard, author_profile, avatar_for, body_label, evidence_of, quote_label, when

CAT_ICONS = {"capitulos": "book-open", "personagens": "users", "lore": "scroll-text", "misterios": "lightbulb",
             "poderes": "sparkles", "teorias": "lightbulb", "criticas": "star", "conversa": "message-circle",
             "peticoes": "flag", "anuncios": "megaphone"}


class TalkMixin:
    # ---- Fórum ------------------------------------------------------------------------------------------
    def page_forum(self, s) -> None:
        self.pg.set_max_width(1100)
        cat = self.filters.get("forum_cat", "")
        self.head("Fórum", "Tópicos por obra. Só participa quem leu até o limite de spoiler do tópico.",
                  "message-square", [("Novo tópico", "primary", "plus", lambda: self.go("novo_topico"))])
        wsql, wp = self.work_filter_sql("t.work_uid")
        counts = {r[0]: (r[1], r[2]) for r in s.q("SELECT t.category, COUNT(*), MAX(t.last_sim) FROM threads t WHERE "
                                                  "t.status != 'arquivado'" + wsql + " GROUP BY t.category", wp)}
        host = QWidget()
        flow = FlowLayout(host, spacing=10)
        for key, name in [("", "Todas")] + list(forum.CATEGORIES.items()):
            n = sum(v[0] for v in counts.values()) if not key else counts.get(key, (0, 0))[0]
            if key and not n and key != cat:
                continue
            tile = Card("tile", clickable=True, margins=(12, 9, 14, 9), spacing=0)
            if key == cat:
                tile.setProperty("card", "accent")
            row = QHBoxLayout()
            row.setSpacing(8)
            from .common import icon_pix
            row.addWidget(icon_pix(CAT_ICONS.get(key, "layout-grid"), 16, "accent"))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(name, "title"))
            col.addWidget(label(f"{n} tópicos", "small"))
            row.addLayout(col)
            tile.lay.addLayout(row)
            tile.clicked.connect(lambda k=key: (self.filters.__setitem__("forum_cat", k), self.refresh()))
            flow.addWidget(tile)
        self.pg.add(host)
        rows = s.q("SELECT t.*, r.handle, r.name, r.avatar, (SELECT COUNT(*) FROM posts p WHERE p.thread_uid = t.uid "
                   "AND p.status = 'visivel') AS n, (SELECT COUNT(*) FROM posts p WHERE p.thread_uid = t.uid AND "
                   "p.sim_time > ?) AS recent FROM threads t LEFT JOIN readers r ON r.uid = t.reader_uid WHERE 1 = 1"
                   + wsql + (" AND t.category = ?" if cat else "") + " ORDER BY CASE t.status WHEN 'fixado' THEN 0 "
                   "ELSE 1 END, t.last_sim DESC LIMIT ?", [self.now() - 7 * 86400] + wp + ([cat] if cat else []) +
                   [self.limit])
        if not rows:
            self.empty("message-square", "Nenhum tópico aqui ainda", "Abra o primeiro: os leitores que leram até o "
                       "limite de spoiler podem responder quando você avançar o tempo.", "Novo tópico",
                       lambda: self.go("novo_topico"))
            return
        pinned = [r for r in rows if r["status"] == "fixado"]
        popular = sorted([r for r in rows if r["recent"]], key=lambda r: -r["recent"])[:3]
        if pinned:
            self.section("Fixados", icon_name="pin")
            for r in pinned:
                self.pg.add(self.thread_row(s, r))
        if popular and not cat:
            self.section("Populares nesta semana", icon_name="flame")
            for r in popular:
                self.pg.add(self.thread_row(s, r))
        self.section("Recentes", icon_name="history")
        for r in rows:
            if r["status"] != "fixado":
                self.pg.add(self.thread_row(s, r))
        self.more_button(len(rows))

    def thread_row(self, s, t) -> Card:
        card = Card("social", clickable=True, margins=(14, 10, 14, 10), spacing=4)
        card.clicked.connect(lambda u=t["uid"]: self.go("topico", u))
        row = QHBoxLayout()
        row.setSpacing(12)
        p = self.P(t["author_kind"], t["reader_uid"], t["handle"], t["name"], t["avatar"])
        row.addWidget(avatar_for(p, 34), 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(6)
        if t["status"] == "fixado":
            top.addWidget(chip("Fixado", "warning"))
        if t["status"] == "arquivado":
            top.addWidget(chip("Arquivado", "neutral"))
        top.addWidget(label(t["title"], "title", wrap=True), 1)
        col.addLayout(top)
        who = "você (autor)" if t["author_kind"] == "autor" else f"@{t['handle']}"
        col.addWidget(label(f"{forum.CATEGORIES.get(t['category'], '')} · por {who} · última atividade "
                            f"{self.ago(t['last_sim'])}", "small"))
        row.addLayout(col, 1)
        n = QVBoxLayout()
        n.setSpacing(0)
        big = label(str(t["n"]), "h3")
        big.setAlignment(Qt.AlignmentFlag.AlignCenter)
        n.addWidget(big)
        small = label("respostas", "small")
        small.setAlignment(Qt.AlignmentFlag.AlignCenter)
        n.addWidget(small)
        row.addLayout(n)
        card.lay.addLayout(row)
        return card

    def page_topico(self, s) -> None:
        t = forum.thread(s, self.arg)
        if not t:
            self.empty("message-square", "Tópico não encontrado")
            return
        limit = (s.publication(t["publication_uid"]) or {}).get("title", "") if t["publication_uid"] else ""
        followed = t["uid"] in self.followed_threads()
        acts = [("Seguindo" if followed else "Seguir", "soft" if followed else "ghost", "bookmark",
                 lambda: self.action(f"seguir_topico|{t['uid']}"))]
        self.head(t["title"], f"{forum.CATEGORIES.get(t['category'], '')}" +
                  (f" · só para quem leu até “{limit}”" if limit else " · aberto a quem acompanha a obra"),
                  CAT_ICONS.get(t["category"], "message-square"), acts, fav="forum")
        chips = QHBoxLayout()
        if t["status"] == "fixado":
            chips.addWidget(chip("Fixado", "warning"))
        if t["status"] == "arquivado":
            chips.addWidget(chip("Arquivado: sem novas respostas", "neutral"))
        if t["origin_kind"] == "peticao":
            b = pbutton("Ver a petição", "link", None, lambda: self.go("peticao", t["origin_uid"]), env=ENV)
            chips.addWidget(b)
        if t["origin_kind"] == "entrevista":
            chips.addWidget(pbutton("Ver a entrevista", "link", None, lambda: self.go("entrevista", t["origin_uid"]),
                                    env=ENV))
        chips.addStretch(1)
        mod = []
        mod.append(action("Desafixar" if t["status"] == "fixado" else "Fixar", "pin",
                          lambda: self.action(("desafixar_topico|" if t["status"] == "fixado" else "fixar_topico|")
                                              + t["uid"]), "Fixar no topo do fórum", ENV))
        if t["status"] != "arquivado":
            mod.append(action("Arquivar", "archive", lambda: self.action(f"arquivar_topico|{t['uid']}"),
                              "Arquivar: o tópico fica visível, sem novas respostas", ENV))
        for m in mod:
            chips.addWidget(m)
        self.pg.add_layout(chips)
        op = self.P(t["author_kind"], t["reader_uid"])
        self.pg.add(PostCard(self, op, when_text=when(t["created_sim"]), body=t["body"], target_uid=t["uid"],
                             voice="declaracao" if t["category"] == "anuncios" else "opiniao",
                             kicker="Mensagem original"))
        posts = forum.posts(s, t["uid"])
        by_uid = {p["uid"]: p for p in posts}
        self.section(f"{sum(1 for p in posts if p['status'] == 'visivel')} respostas", icon_name="message-circle")
        for p in posts:
            if p["status"] != "visivel":
                box = Card("soft", margins=(14, 8, 14, 8))
                r = QHBoxLayout()
                r.addWidget(label("Mensagem ocultada pela moderação.", "small"), 1)
                r.addWidget(action("Mostrar", "eye", lambda u=p["uid"]: self.action(f"mostrar_post|{u}"), "", ENV))
                box.lay.addLayout(r)
                self.pg.add(box)
                continue
            who = self.P(p["author_kind"], p["reader_uid"], p["handle"], p["name"], p["avatar"])
            parent = by_uid.get(p["parent_uid"]) if p["parent_uid"] else None
            quote = ""
            if parent:
                pw = "você" if parent["author_kind"] == "autor" else f"@{parent['handle']}"
                quote = f"{pw}: {parent['body'][:160]}"
            handle = "você" if p["author_kind"] == "autor" else f"@{p['handle']}"
            card = PostCard(self, who, when_text=self.ago(p["sim_time"]), body=p["body"], quote=quote,
                            generated=p["generator"] == "modelo", target_uid=p["uid"], voice="opiniao",
                            on_reply=(lambda u=p["uid"], h=handle: self.reply_to(t["uid"], u, h, "")) if
                            t["status"] != "arquivado" else None,
                            on_quote=(lambda u=p["uid"], h=handle, b=p["body"]: self.reply_to(t["uid"], u, h, b)) if
                            t["status"] != "arquivado" else None,
                            extra_actions=[action("Ocultar", "eye-off", lambda u=p["uid"]: self.action(
                                f"ocultar_post|{u}"), "Moderação: ocultar esta mensagem", ENV)])
            if parent:
                wrap = QWidget()
                wl = QHBoxLayout(wrap)
                wl.setContentsMargins(28, 0, 0, 0)
                wl.addWidget(card)
                self.pg.add(wrap)
            else:
                self.pg.add(card)
        if t["status"] != "arquivado":
            self.composer(f"Responder em “{t['title']}”", "Escreva como autor (é a sua opinião; não vira fato da "
                          "história)…", lambda text: self._post_reply(t["uid"], text))
        else:
            self.note("Tópico arquivado: continua visível, mas não recebe respostas.")

    def composer(self, title: str, placeholder: str, send, initial: str = "") -> QPlainTextEdit:
        card = Card("social", margins=(14, 12, 14, 12), spacing=8)
        top = QHBoxLayout()
        top.addWidget(avatar_for(author_profile(self.store), 30))
        top.addWidget(label(title, "title"), 1)
        card.lay.addLayout(top)
        box = QPlainTextEdit(initial)
        box.setProperty("kind", "composer")
        box.setPlaceholderText(placeholder)
        box.setMinimumHeight(84)
        box.setMaximumHeight(160)
        card.lay.addWidget(box)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(pbutton("Enviar", "primary", "send", lambda: send(box.toPlainText()), env=ENV))
        card.lay.addLayout(row)
        self.pg.add(card)
        self._composer_box = box
        self.reply_parent = None
        return box

    def reply_to(self, thread_uid: str, post_uid: str, handle: str, quote: str) -> None:
        self.reply_parent = post_uid
        box = getattr(self, "_composer_box", None)
        if box is None:
            return
        if quote:
            box.setPlainText(f"> {handle}: {quote[:200]}\n\n")
        elif handle and handle != "você":
            box.setPlainText(f"{handle} ")
        box.setFocus()
        c = box.textCursor()
        c.movePosition(c.MoveOperation.End)
        box.setTextCursor(c)
        self.pg.ensureWidgetVisible(box)

    def _post_reply(self, thread_uid: str, text: str) -> None:
        from ..widgets import error
        try:
            forum.add_post(self.ensure_store(), thread_uid, text, parent_uid=getattr(self, "reply_parent", None))
        except ValueError as exc:
            error(self, "Não foi possível responder", str(exc).capitalize() + ".")
            return
        self.reply_parent = None
        self.toast("Resposta publicada. Leitores elegíveis podem responder quando você avançar o tempo.")
        self.refresh()
        self.pg.verticalScrollBar().setValue(self.pg.verticalScrollBar().maximum())

    def page_capitulos(self, s) -> None:
        self.head("Discussões de capítulos", "Cada capítulo publicado e o que os leitores disseram dele.", "book-open")
        pubs = [p for p in s.publications() if not self.current_work() or p["work_uid"] == self.current_work()]
        if not pubs:
            self.empty("book-open", "Nenhum capítulo publicado")
            return
        for p in reversed(pubs):
            st = sim.reader_stats(s, p["uid"])
            card = Card("social", clickable=True, margins=(16, 12, 16, 12), spacing=6)
            card.clicked.connect(lambda u=p["uid"]: self.go("leitura", u))
            top = QHBoxLayout()
            top.addWidget(label(f"{int(p['ordinal'])}. {p['title']}", "title"), 1)
            top.addWidget(chip(f"{st['comentarios']} comentários", "accent"))
            card.lay.addLayout(top)
            card.lay.addWidget(label(f"{st['concluiram']} terminaram · {st['lendo']} lendo · {st['abandonaram']} pararam"
                                     f" · {st['reacoes']} reações", "small"))
            best = s.q("SELECT c.*, r.handle, r.name, r.avatar, (SELECT COUNT(*) FROM reactions x WHERE x.target_uid = "
                       "c.uid AND x.kind = 'curtir') AS likes FROM comments c LEFT JOIN readers r ON r.uid = "
                       "c.reader_uid WHERE c.publication_uid = ? AND c.status = 'visivel' AND c.author_kind = "
                       "'leitor' ORDER BY likes DESC, c.sim_time DESC LIMIT 1", (p["uid"],))
            for c in best:
                card.lay.addWidget(PostCard(self, self.P("leitor", c["reader_uid"], c["handle"], c["name"],
                                                         c["avatar"]), when_text=self.ago(c["sim_time"]),
                                            body=c["body"], limit=220, quote=c["anchor_excerpt"] or "", compact=True,
                                            generated=c["generator"] == "modelo", target_uid=c["uid"],
                                            kicker="Comentário mais curtido"))
            self.pg.add(card)

    # ---- Teorias ------------------------------------------------------------------------------------------
    def page_teorias(self, s) -> None:
        status = self.filters.get("teorias", "")
        self.head("Teorias", "Hipóteses com a data e o que estava publicado quando surgiram. Concordância não "
                  "confirma nada: só você confirma ou refuta, apontando a publicação.", "lightbulb",
                  [("Guardar cápsula do tempo", "ghost", "hourglass", lambda: self.action("capsula"))])
        seg = Segmented([("", "Todas"), ("aberta", "Abertas"), ("em_debate", "Em debate"), ("confirmada", "Confirmadas"),
                         ("refutada", "Refutadas")], status)
        seg.changed.connect(lambda k: (self.filters.__setitem__("teorias", k), self.refresh()))
        self.pg.add(seg)
        items = th.listing(s, work_uid=self.current_work(), status=status or None)
        if not items:
            self.empty("lightbulb", "Nenhuma teoria aqui", "Teorias surgem de leitores de mistério depois de lerem — "
                       "com a IA local ligada. Ninguém inventa teoria para encher a tela.")
            return
        for t in reversed(items[-self.limit:]):
            self.pg.add(self.theory_card(s, t))

    def page_teoria(self, s) -> None:
        t = th.get(s, self.arg)
        if not t:
            self.empty("lightbulb", "Teoria não encontrada")
            return
        self.head(t["title"], f"{th.STATUSES.get(t['status'], '')} · proposta {when(t['created_sim'])}",
                  "lightbulb", [("Confirmar, refutar…", "primary", "badge-check",
                                 lambda: self.go("status_teoria", t["uid"]))], fav="teorias")
        p = self.P(t["creator_kind"], t["creator_uid"])
        card = PostCard(self, p, when_text=when(t["created_sim"]), title="Hipótese (texto original, nunca reescrito)",
                        body=t["hypothesis"], generated=t.get("generator") == "modelo", target_uid=t["uid"])
        known = ", ".join(f"“{k['title']}”" for k in t["known_versions"])
        card.lay.addWidget(label(f"Quando surgiu, estavam publicados: {known or '—'}", "small", wrap=True))
        if t["confidence"] is not None:
            card.lay.addWidget(label(f"Confiança declarada pelo leitor: {t['confidence']}%", "small"))
        self.pg.add(card)
        if t["evidence"]:
            self.section("Pistas citadas", "Trechos publicados que o leitor usou (conferidos no texto).", icon_name="quote")
            for ev in t["evidence"]:
                row = Card("soft", margins=(14, 10, 14, 10), spacing=6)
                row.lay.addWidget(quote_label(ev.get("excerpt", ""), 300))
                row.lay.addWidget(pbutton("Abrir a edição", "link", None, lambda v=ev["version_uid"]: self.link(
                    f"ler:{v}"), env=ENV), 0, Qt.AlignmentFlag.AlignLeft)
                self.pg.add(row)
        if t["status_reason"]:
            me = author_profile(s)
            self.pg.add(PostCard(self, me, title=f"Declaração autoral · {th.STATUSES.get(t['status'], '')}",
                                 body=t["status_reason"], voice="revelado" if t["status"] in th.AUTHOR_ONLY else
                                 "declaracao"))
        self.section("Apoio da comunidade", "Posições atuais de quem leu.", icon_name="users")
        tot = sum(t["stances"].values()) or 1
        self.pg.add(Bars([(th.STANCES[k], v, 100 * v / tot) for k, v in t["stances"].items()]))
        hist = th.stance_history(s, t["uid"], self.limit)
        if hist:
            self.section("Histórico de posições", icon_name="history")
            for h in hist[:25]:
                self.pg.add(ClickRow("circle-dot", f"@{h['handle']}: {th.STANCES.get(h['stance'], '')}",
                                     (h["reason"] or "") + f" · {self.ago(h['sim_time'])}" +
                                     (" · IA local" if h["generator"] == "modelo" else ""),
                                     lambda u=h["reader_uid"]: self.go("leitor", u), ENV))
        logs = th.status_log(s, t["uid"])
        if logs:
            self.section("Situação ao longo do tempo", icon_name="milestone")
            for lg in logs:
                self.pg.add(ClickRow("milestone", th.STATUSES.get(lg["status"], ""),
                                     f"{when(lg['sim_time'])} · {lg['by_kind']} · {lg['reason']}", None, ENV))

    # ---- Debates e Power Scaling ----------------------------------------------------------------------------
    def page_powerscaling(self, s) -> None:
        self._debates(s, "confronto", "Power Scaling", "Confrontos hipotéticos discutidos só com o que foi publicado: "
                      "feitos demonstrados, condições e fontes. “Evidência insuficiente” é uma resposta válida.",
                      "swords")

    def page_debates(self, s) -> None:
        self._debates(s, "interpretacao", "Debates organizados", "Duas posições, rodadas de argumentos com fontes e "
                      "votação do público. Ninguém precisa vencer.", "scale")

    def _debates(self, s, kind: str, title: str, sub: str, icon_name: str) -> None:
        self.head(title, sub, icon_name, [("Novo debate", "primary", "plus", lambda: self.go("novo_debate", kind))])
        rows = [d for d in culture.debates(s) if d["kind"] == kind and (not self.current_work() or
                                                                       d["work_uid"] == self.current_work())]
        if not rows:
            self.empty(icon_name, "Nenhum debate ainda", "Proponha uma pergunta e dois lados. Leitores que leram até o "
                       "limite escrevem os argumentos (com IA local) e votam.", "Novo debate",
                       lambda: self.go("novo_debate", kind))
            return
        for d in rows:
            self.pg.add(self.debate_card(s, d))

    def page_debate(self, s) -> None:
        d = culture.debate(s, self.arg)
        if not d:
            self.empty("scale", "Debate não encontrado")
            return
        kind = "powerscaling" if d["kind"] == "confronto" else "debates"
        acts = [("Encerrar", "ghost", "x", lambda: self.action(f"fechar_debate|{d['uid']}"))] if \
            d["status"] == "aberto" else []
        self.head(d["question"], ("Power Scaling" if d["kind"] == "confronto" else "Debate organizado") +
                  f" · {d['rounds']} rodada(s) · {d['status']}", "swords" if d["kind"] == "confronto" else "scale",
                  acts, fav=kind)
        if d["conditions"]:
            self.pg.add(label(f"Condições: {d['conditions']}", "quote", wrap=True))
        limit = (s.publication(d["publication_uid"]) or {}).get("title") if d["publication_uid"] else None
        self.note(f"Só argumenta quem leu até “{limit}”." if limit else "Só argumenta quem acompanha a obra.")
        cols = QHBoxLayout()
        cols.setSpacing(14)
        for side, name in (("a", d["side_a"]), ("b", d["side_b"])):
            col = QVBoxLayout()
            col.setSpacing(8)
            head = Card("accent" if side == "a" else "tile", margins=(14, 10, 14, 10), spacing=2)
            head.lay.addWidget(label(name, "h3", wrap=True))
            head.lay.addWidget(label(f"{d['votes'].get(side, 0)} votos", "small"))
            col.addWidget(head)
            args = [a for a in d["arguments"] if a["side"] == side]
            if not args:
                col.addWidget(label("Ainda sem argumentos.", "muted"))
            for a in args:
                p = self.P("leitor", a["reader_uid"], a["handle"]) if a["reader_uid"] else author_profile(s)
                ev = evidence_of(a)
                card = PostCard(self, p, when_text=f"rodada {a['round']}", body=a["body"],
                                quote=ev[0]["excerpt"] if ev else "", generated=a["generator"] == "modelo",
                                target_uid=a["uid"], compact=True)
                if not ev:
                    card.lay.addWidget(chip("sem citação", "neutral", "Argumento sem trecho citado"))
                col.addWidget(card)
            col.addStretch(1)
            cols.addLayout(col, 1)
        host = QWidget()
        host.setLayout(cols)
        self.pg.add(host)
        self.section("Votação do público", "Um voto por leitor; argumentos com fontes pesam mais.", icon_name="vote")
        tot = sum(d["votes"].values()) or 1
        labels_ = {"a": d["side_a"], "b": d["side_b"], "insuficiente": "Evidência insuficiente", "empate": "Depende / empate"}
        self.pg.add(Bars([(labels_[k], d["votes"].get(k, 0), 100 * d["votes"].get(k, 0) / tot)
                          for k in ("a", "b", "insuficiente", "empate")]))

    # ---- Iceberg ------------------------------------------------------------------------------------------
    def page_iceberg(self, s) -> None:
        self.head("Iceberg de mistérios", "Perguntas em aberto levantadas pelos leitores. A profundidade é "
                  "obscuridade (quantos notaram a pista), não importância nem verdade.", "mountain")
        rows = s.q("SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = f.reader_uid "
                   "WHERE f.kind = 'misterio'" + self.work_filter_sql("f.work_uid")[0] + " ORDER BY f.level, "
                   "f.sim_time DESC", self.work_filter_sql("f.work_uid")[1])
        if not rows:
            self.empty("mountain", "O iceberg ainda está vazio", "Mistérios surgem de leitores atentos às pistas "
                       "(com IA local). Você pode esclarecê-los depois, apontando a publicação.")
            return
        pal = self._pal()
        from ..theme import Theme
        base = Theme.to_qcolor(pal["accent"])
        for lvl in (1, 2, 3, 4):
            items = [dict(r) for r in rows if (r["level"] or 4) == lvl]
            band = Card("social", margins=(16, 12, 16, 14), spacing=8)
            c = base.darker(100 + lvl * 45)
            band.setStyleSheet(f"QFrame[card='social'] {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
                               f"stop:0 {c.name()}, stop:1 {pal['bg3']}); border: 1px solid {pal['border']}; }}")
            band.lay.addWidget(label(f"NÍVEL {lvl} · {culture.ICEBERG[lvl].upper()}", "section"))
            if not items:
                band.lay.addWidget(label("Nada neste nível.", "small"))
            for f in items:
                band.lay.addWidget(self.creation_card(s, f, compact=True))
            self.pg.add(band)

    # ---- Petições ------------------------------------------------------------------------------------------
    def page_peticoes(self, s) -> None:
        st = self.filters.get("peticoes", "")
        self.head("Petições", "Pedidos coletivos dos fãs. São sugestões: nada muda na história sem você. Assinaturas "
                  "contadas uma a uma, só de quem leu.", "flag",
                  [("Abrir consulta", "primary", "plus", lambda: self.go("nova_peticao"))])
        seg = Segmented([("", "Todas"), ("aberta", "Abertas"), ("meta_atingida", "Meta atingida"),
                         ("encerrada", "Encerradas")], st)
        seg.changed.connect(lambda k: (self.filters.__setitem__("peticoes", k), self.refresh()))
        self.pg.add(seg)
        items = pet.listing(s, status=st or None, work_uid=self.current_work())
        if not items:
            self.empty("flag", "Nenhuma petição aqui", "Elas surgem de leitores que acompanham a obra e já mostraram "
                       "interesse — nunca para encher a tela.")
            return
        for p in items[: self.limit]:
            self.pg.add(self.petition_card(s, p))

    def page_peticao(self, s) -> None:
        p = pet.get(s, self.arg)
        if not p:
            self.empty("flag", "Petição não encontrada")
            return
        self.head(p["title"], f"{pet.CATEGORIES.get(p['category'], '')} · revisão {p['revision']} · criada "
                  f"{when(p['created_sim'])}", "flag",
                  [("Responder", "primary", "reply", lambda: self.go("responder", f"peticao:{p['uid']}"))],
                  fav="peticoes")
        goal = p["goal"] or max(10, p["eligible"])
        hero = Card("hero", margins=(18, 14, 18, 14), spacing=8)
        r = QHBoxLayout()
        big = label(str(p["signatures"]), "display")
        r.addWidget(big)
        r.addWidget(label(f"assinaturas válidas\nde {goal} (meta) · {p['eligible']} perfis podem assinar", "muted"), 1)
        r.addWidget(chip(pet.STATUSES.get(p["status"], ""), "success" if p["status"] == "meta_atingida" else "accent"))
        hero.lay.addLayout(r)
        hero.lay.addWidget(Meter(p["signatures"] / max(1, goal), height=10))
        who = self.P(p["creator_kind"], p["creator_uid"])
        org = QHBoxLayout()
        org.addWidget(avatar_for(who, 26, (lambda: self.go("leitor", who["uid"])) if who["kind"] == "leitor" else None))
        org.addWidget(label(f"Organizada por {'você' if who['kind'] == 'autor' else '@' + who['handle']}", "small"), 1)
        hero.lay.addLayout(org)
        self.pg.add(hero)
        self.pg.add(PostCard(self, who, title="Pedido", body=p["request"] + (f"\n\nJustificativa: {p['justification']}"
                                                                              if p["justification"] else ""),
                             generated=p.get("generator") == "modelo"))
        for ev in evidence_of(p):
            b = s.block(ev["version_uid"], ev["block_uid"])
            if b:
                self.pg.add(quote_label(b["text"], 260))
        resp = pet.responses(s, p["uid"])
        if resp:
            self.section("Respostas do autor", icon_name="badge-check")
            for rr in resp:
                card = PostCard(self, author_profile(s), when_text=when(rr["sim_time"]),
                                title=pet.POSITIONS.get(rr["position"], ""), body=rr["text"],
                                voice="declaracao" if rr["public"] else "", category="Resposta oficial" if rr["public"]
                                else "Rascunho privado", tone="success" if rr["public"] else "neutral")
                self.pg.add(card)
        links = pet.links(s, p["uid"])
        if links:
            self.section("Contrapetições e relacionadas", icon_name="git-branch")
            for ln in links:
                other = ln["a_uid"] if ln["b_uid"] == p["uid"] else ln["b_uid"]
                o = pet.get(s, other)
                if o:
                    rel = "Contrapetição" if ln["b_uid"] == p["uid"] else "É contrapetição de"
                    self.pg.add(ClickRow("flag", f"{rel}: {o['title']}", f"{o['signatures']} assinaturas",
                                         lambda u=o["uid"]: self.go("peticao", u), ENV))
        acts = QHBoxLayout()
        acts.addWidget(pbutton("Discussão", "ghost", "message-square", lambda: self.go("topico", p["thread_uid"]),
                               env=ENV))
        if p["status"] in ("encerrada", "arquivada"):
            acts.addWidget(pbutton("Reabrir", "ghost", "rotate-ccw", lambda: self.action(f"reabrir|{p['uid']}"), env=ENV))
        else:
            acts.addWidget(pbutton("Encerrar campanha", "ghost", "x", lambda: self.action(f"encerrar|{p['uid']}"),
                                   env=ENV))
            acts.addWidget(pbutton("Arquivar", "ghost", "archive", lambda: self.action(f"arquivar_peticao|{p['uid']}"),
                                   env=ENV))
        acts.addStretch(1)
        self.pg.add_layout(acts)
        sigs = pet.signatures(s, p["uid"], self.limit)
        self.section(f"Apoiadores · {p['signatures']}", icon_name="users")
        if not sigs:
            self.note("Ninguém assinou ainda.")
        host = QWidget()
        flow = FlowLayout(host, spacing=6)
        for g in sigs:
            pp = self.P("leitor", g["reader_uid"], g["handle"])
            a = avatar_for(pp, 32, lambda u=g["reader_uid"]: self.go("leitor", u))
            a.setToolTip(f"@{g['handle']} · {when(g['signed_sim'])} · via {g['discovered_via']}" +
                         (" · retirou" if g["withdrawn_sim"] else ""))
            flow.addWidget(a)
        self.pg.add(host)
        self.more_button(len(sigs))
        revs = pet.revisions(s, p["uid"])
        if revs:
            self.section("Histórico", icon_name="history")
            for rv in revs:
                self.pg.add(ClickRow("milestone", f"Revisão {rv['revision']} · "
                                     f"{'substancial' if rv['substantial'] else 'cosmética'}",
                                     f"{when(rv['sim_time'])} · {rv['note']}", None, ENV))

    # ---- Enquetes, entrevistas, fã-clubes, leitura coletiva --------------------------------------------------
    def page_enquetes(self, s) -> None:
        self.head("Enquetes", "Votos de quem leu até o limite, um por pessoa. O resultado não obriga nada.", "vote",
                  [("Nova enquete", "primary", "plus", lambda: self.go("nova_enquete"))])
        ps = th.polls(s)
        if not ps:
            self.empty("vote", "Nenhuma enquete ainda", "Pergunte algo aos leitores: escolhas de capítulo, "
                       "personagens favoritos, o que querem reler.", "Nova enquete", lambda: self.go("nova_enquete"))
            return
        for p in ps:
            self.pg.add(self.poll_card(s, p))

    def page_entrevistas(self, s) -> None:
        self.head("Entrevistas", "Você abre a sessão; leitores que leram mandam perguntas; você responde quando "
                  "quiser. Nada é publicado sem você publicar.", "mic",
                  [("Abrir entrevista", "primary", "plus", lambda: self.go("nova_entrevista"))])
        items = iv.listing(s)
        if not items:
            self.empty("mic", "Nenhuma entrevista ainda", "", "Abrir entrevista", lambda: self.go("nova_entrevista"))
            return
        for e in items:
            answered = sum(1 for q in e["questions"] if q["answer"] is not None)
            card = Card("social", clickable=True, margins=(16, 12, 16, 12), spacing=6)
            card.clicked.connect(lambda u=e["uid"]: self.go("entrevista", u))
            top = QHBoxLayout()
            top.addWidget(label(e["title"], "title"), 1)
            top.addWidget(chip({"aberta": "Recebendo perguntas", "respondida": "Fechada"}.get(e["status"], e["status"]),
                               "accent" if e["status"] == "aberta" else "neutral"))
            card.lay.addLayout(top)
            card.lay.addWidget(label(f"{len(e['questions'])} de {e['max_questions']} perguntas · {answered} "
                                     f"respondidas", "small"))
            card.lay.addWidget(Meter(len(e["questions"]) / max(1, e["max_questions"]), height=5))
            self.pg.add(card)

    def page_entrevista(self, s) -> None:
        e = iv.get(s, self.arg)
        if not e:
            self.empty("mic", "Entrevista não encontrada")
            return
        sub = (f"{'recebendo perguntas' if e['status'] == 'aberta' else 'perguntas fechadas'} · até "
               f"{e['max_questions']} perguntas" + (f" · temas: {e['allowed']}" if e["allowed"] else "") +
               (f" · proibidos: {e['forbidden']}" if e["forbidden"] else ""))
        acts = [("Publicar respostas", "primary", "send", lambda: self.action(f"publicar_entrevista|{e['uid']}"))]
        if e["status"] == "aberta":
            acts.insert(0, ("Parar perguntas", "ghost", "x", lambda: self.action(f"fechar_perguntas|{e['uid']}")))
        self.head(e["title"], sub, "mic", acts, fav="entrevistas")
        if e["thread_uid"]:
            self.pg.add(pbutton("Ver a discussão pública", "link", None, lambda: self.go("topico", e["thread_uid"]),
                                env=ENV), 0, Qt.AlignmentFlag.AlignLeft)
        if not e["questions"]:
            self.empty("mic", "Sem perguntas ainda", "Com a IA local ligada, avance o tempo e gere textos.")
        me = author_profile(s)
        for q in e["questions"]:
            card = PostCard(self, self.P("leitor", q["reader_uid"], q["handle"]), body=q["text"],
                            generated=q["generator"] == "modelo", kicker="Pergunta")
            if q["answer"] is not None:
                ans = Card("accent", margins=(12, 10, 12, 10), spacing=4)
                r = QHBoxLayout()
                r.addWidget(avatar_for(me, 24))
                r.addWidget(label(f"Sua resposta · {iv.ANSWER_KINDS.get(q['answer_kind'], '')}", "title"), 1)
                r.addWidget(chip("Publicada" if q["public"] else "Rascunho privado",
                                 "success" if q["public"] else "neutral"))
                ans.lay.addLayout(r)
                ans.lay.addWidget(body_label(q["answer"]))
                card.lay.addWidget(ans)
            else:
                card.lay.addWidget(chip(iv.Q_STATUS.get(q["status"], ""), "neutral"))
            card.lay.addWidget(pbutton("Responder ou pular", "soft", "reply",
                                       lambda u=q["uid"]: self.go("responder_pergunta", u), env=ENV), 0,
                               Qt.AlignmentFlag.AlignLeft)
            self.pg.add(card)

    def page_grupos(self, s) -> None:
        self.head("Fã-clubes", "Surgem quando vários leitores mostram interesse persistente; cada um decide entrar ou "
                  "sair. Nunca são criados vazios.", "heart-handshake")
        gs = [g for g in iv.groups(s) if not self.current_work() or g["work_uid"] == self.current_work()]
        if not gs:
            self.empty("heart-handshake", "Nenhum fã-clube ainda", "Eles aparecem com o tempo, se houver interesse.")
            return
        for g in gs:
            self.pg.add(self.group_card(s, g))

    def page_grupo(self, s) -> None:
        g = s.one("SELECT * FROM groups WHERE uid = ?", (self.arg,))
        if not g:
            self.empty("heart-handshake", "Fã-clube não encontrado")
            return
        g = dict(g)
        self.pg.add(self.group_card(s, g))
        ms = iv.members(s, g["uid"])
        founder = g["founder_uid"]
        active = [m for m in ms if not m["left_sim"]]
        self.section("Líderes", icon_name="crown")
        self.pg.add(ClickRow("crown", f"@{s.val('SELECT handle FROM readers WHERE uid = ?', (founder,), '?')}",
                             "fundador(a)", lambda: self.go("leitor", founder), ENV))
        from ...community.reputation import scores
        rep = scores(s, g["work_uid"])
        leaders = [m for m in active if m["role"] == "lider"]
        for m in leaders:
            self.pg.add(ClickRow("crown", f"@{m['handle']}", f"líder · reputação {rep.get(m['reader_uid'], 0):.0f} "
                                 "nesta obra", lambda u=m["reader_uid"]: self.go("leitor", u), ENV))
        slots = iv.leader_slots(len(active))
        self.note("Os líderes são escolhidos pela reputação na obra (contada nos registros) e mudam com o tempo."
                  if slots else "Com 6 membros ou mais, o clube passa a ter líderes escolhidos pela reputação na obra.")
        self.section(f"Membros · {len(active)}", icon_name="users")
        host = QWidget()
        flow = FlowLayout(host, spacing=6)
        for m in active[:120]:
            pp = self.P("leitor", m["reader_uid"], m["handle"])
            flow.addWidget(avatar_for(pp, 34, lambda u=m["reader_uid"]: self.go("leitor", u)))
        self.pg.add(host)
        acts = s.q("SELECT a.*, r.handle FROM activity_log a LEFT JOIN readers r ON r.uid = a.reader_uid WHERE "
                   "a.reader_uid IN (SELECT reader_uid FROM group_members WHERE group_uid = ? AND left_sim IS NULL) "
                   "AND a.kind IN ('comentou', 'postou', 'teoria', 'peticao', 'criacao') ORDER BY a.sim_time DESC "
                   "LIMIT 12", (g["uid"],))
        if acts:
            self.section("Atividade dos membros", icon_name="activity")
            for a in acts:
                self.pg.add(ClickRow("circle-dot", f"@{a['handle']}: {a['detail'][:90]}", self.ago(a["sim_time"]),
                                     lambda u=a["reader_uid"]: self.go("leitor", u), ENV))

    def page_leitura_coletiva(self, s) -> None:
        self.head("Leitura coletiva", "Sessões para ler e comentar juntos. Entrar numa sessão não marca nada como "
                  "lido: o progresso de cada um é o real.", "users-round",
                  [("Nova sessão", "primary", "plus", lambda: self.go("nova_sessao"))])
        items = culture.sessions(s)
        if not items:
            self.empty("users-round", "Nenhuma sessão", "Escolha uma obra e um intervalo de capítulos; quem acompanha "
                       "pode entrar.", "Nova sessão", lambda: self.go("nova_sessao"))
            return
        for x in items:
            card = Card("social", clickable=True, margins=(16, 12, 16, 12), spacing=6)
            card.clicked.connect(lambda u=x["thread_uid"]: self.go("topico", u))
            top = QHBoxLayout()
            top.addWidget(label(x["title"], "title"), 1)
            top.addWidget(chip("Releitura" if x["rereading"] else "Primeira leitura", "info"))
            card.lay.addLayout(top)
            card.lay.addWidget(label(f"Capítulos {int(x['first_ordinal'])}–{int(x['last_ordinal'])} · {x['members']} "
                                     f"participantes · {x['finished']} terminaram a sessão", "small"))
            card.lay.addWidget(Meter(x["finished"] / max(1, x["members"]), height=6))
            self.pg.add(card)


class EventsMixin:
    """Eventos e premiações."""

    def event_card(self, s, e: dict) -> Card:
        from ...community import events as evm
        k = evm.EVENT_KINDS.get(e["kind"], {})
        card = Card("social", clickable=True, margins=(16, 12, 16, 12), spacing=6)
        card.clicked.connect(lambda u=e["uid"]: self.go("evento", u))
        top = QHBoxLayout()
        from .common import icon_pix
        top.addWidget(icon_pix(k.get("icon", "calendar-days"), 20, "accent"))
        top.addWidget(label(e["title"], "title", wrap=True), 1)
        tone = {"ativo": "success", "agendado": "info", "encerrado": "neutral", "cancelado": "danger"}[e["status"]]
        top.addWidget(chip(evm.STATUSES.get(e["status"], ""), tone))
        card.lay.addLayout(top)
        card.lay.addWidget(label(f"{k.get('label', '')} · de {when(e['start_sim'])[:16]} a {when(e['end_sim'])[:16]} · "
                                 f"{e['participants']} participantes", "small", wrap=True))
        now = self.now()
        if e["status"] == "ativo":
            frac = (now - e["start_sim"]) / max(1.0, e["end_sim"] - e["start_sim"])
            card.lay.addWidget(Meter(frac, f"{int(frac * 100)}% do tempo", "success", 6))
        if e["description"]:
            card.lay.addWidget(body_label(e["description"], "body", 220))
        return card

    def page_eventos(self, s) -> None:
        from ...community import events as evm
        self.head("Eventos", "Você cria; os leitores decidem entrar. Cada evento tem um efeito concreto e registrado.",
                  "calendar-days", [("Novo evento", "primary", "plus", lambda: self.go("novo_evento"))])
        items = [e for e in evm.events(s) if not self.current_work() or e["work_uid"] == self.current_work()]
        if not items:
            self.empty("calendar-days", "Nenhum evento ainda", "Maratona, semana de teorias, concurso, sessão de "
                       "perguntas, semana de releitura, retrospectiva, aniversário da obra ou lançamento. Nada "
                       "acontece sem você criar.", "Novo evento", lambda: self.go("novo_evento"))
            return
        for e in items:
            self.pg.add(self.event_card(s, e))

    def page_evento(self, s) -> None:
        from ...community import culture as cu, events as evm
        e = evm.event(s, self.arg)
        if not e:
            self.empty("calendar-days", "Evento não encontrado")
            return
        k = evm.EVENT_KINDS[e["kind"]]
        acts = [("Cancelar evento", "ghost", "x", lambda: self.action(f"cancelar_evento|{e['uid']}"))] if \
            e["status"] in ("agendado", "ativo") else []
        sub = f"{k['label']} · {evm.STATUSES[e['status']]} · de {when(e['start_sim'])[:16]} a {when(e['end_sim'])[:16]}"
        if e["creation_kind"]:
            sub += f" · {cu.CREATION_TYPES.get(e['creation_kind'], {}).get('label', '')}"
        self.head(e["title"], sub, k["icon"], acts, fav="eventos")
        box = Card("accent", margins=(14, 10, 14, 10), spacing=4)
        box.lay.addWidget(label("EFEITO", "section"))
        box.lay.addWidget(body_label(k["effect"]))
        if e["description"]:
            box.lay.addWidget(body_label(e["description"]))
        self.pg.add(box)
        res = evm.event_results(s, e)
        if e["kind"] == "maratona":
            self.pg.add(StatRow([(str(res["finished"]), "leituras concluídas por participantes durante o evento")]))
        if e["kind"] == "semana_teorias":
            self.section(f"Teorias da semana · {len(res['theories'])}", icon_name="lightbulb")
            for t in res["theories"]:
                self.pg.add(ClickRow("lightbulb", t["title"], "", lambda u=t["uid"]: self.go("teoria", u), ENV))
        if e["kind"] == "concurso":
            self.section(f"Participações · {len(res.get('entries', []))}", icon_name="sparkles")
            for f in res.get("entries", []):
                self.pg.add(self.creation_card(s, f, compact=True))
            if e["award_uid"]:
                self.pg.add(pbutton("Ver a premiação do concurso", "soft", "trophy",
                                    lambda: self.go("premiacao", e["award_uid"]), env=ENV), 0, Qt.AlignmentFlag.AlignLeft)
        if e["kind"] == "perguntas" and e["interview_uid"]:
            self.pg.add(pbutton("Abrir a entrevista", "soft", "mic", lambda: self.go("entrevista", e["interview_uid"]),
                                env=ENV), 0, Qt.AlignmentFlag.AlignLeft)
        if e["kind"] == "releitura":
            self.pg.add(StatRow([(str(res.get("rereads", 0)), "releituras registradas"),
                                 (str(res.get("rereaders", 0)), "leitores voltaram aos capítulos")]))
            if e.get("session_uid"):
                th = s.val("SELECT thread_uid FROM reading_sessions WHERE uid = ?", (e["session_uid"],))
                if th:
                    self.pg.add(pbutton("Abrir a leitura coletiva de releitura", "soft", "users-round",
                                        lambda: self.go("topico", th), env=ENV), 0, Qt.AlignmentFlag.AlignLeft)
        if e["kind"] in evm.DISCOVERY:
            stats = [(str(res.get("discovered", 0)), "leitores descobriram a obra por causa do evento")]
            if e["kind"] == "lancamento":
                stats.append((str(res.get("launch_finished", 0)), f"terminaram “{res.get('launch_title', '')}” "
                                                                   "durante o lançamento"))
            self.pg.add(StatRow(stats))
        if e.get("thread_uid"):
            self.pg.add(StatRow([(str(res.get("posts", 0)), "respostas no tópico do evento")]))
            self.pg.add(pbutton("Abrir o tópico do evento", "soft", "message-square",
                                lambda: self.go("topico", e["thread_uid"]), env=ENV), 0, Qt.AlignmentFlag.AlignLeft)
        from ...community import simulation as simm
        if simm.setting(s, "ia_ativa") != "1" and e["kind"] in ("semana_teorias", "concurso", "perguntas", "releitura",
                                                                "retrospectiva", "aniversario"):
            self.note("Sem a IA local ligada, os leitores entram no evento mas não escrevem textos.")
        parts = evm.participants(s, e["uid"])
        self.section(f"Participantes · {e['participants']}", icon_name="users")
        if not parts:
            self.note("Ninguém entrou ainda. Leitores que acompanham a obra decidem entrar conforme o tempo passa.")
        host = QWidget()
        flow = FlowLayout(host, spacing=6)
        for pp in parts[:150]:
            who = self.P("leitor", pp["reader_uid"], pp["handle"], pp["name"], pp["avatar"])
            flow.addWidget(avatar_for(who, 32, lambda u=pp["reader_uid"]: self.go("leitor", u)))
        self.pg.add(host)

    def award_card(self, s, a: dict) -> Card:
        card = Card("social", clickable=True, margins=(16, 12, 16, 12), spacing=6)
        card.clicked.connect(lambda u=a["uid"]: self.go("premiacao", u))
        top = QHBoxLayout()
        from .common import icon_pix
        top.addWidget(icon_pix("trophy", 20, "accent"))
        top.addWidget(label(a["title"], "title", wrap=True), 1)
        top.addWidget(chip("Votação aberta" if a["status"] == "votacao" else "Resultado", "info" if
                           a["status"] == "votacao" else "success"))
        card.lay.addLayout(top)
        total = sum(c["total"] for c in a["categories"])
        card.lay.addWidget(label(f"{len(a['categories'])} categorias · {total} votos · "
                                 f"{'até ' + when(a['closes_sim'])[:16] if a['status'] == 'votacao' else 'encerrada'}",
                                 "small"))
        if a["status"] == "encerrada":
            for c in a["categories"][:3]:
                wins = [n["label"] for n in c["nominees"] if n["id"] in c["winners"]]
                if wins:
                    card.lay.addWidget(label(f"🏆 {c['title']}: {' / '.join(wins)}", "body", wrap=True))
        return card

    def page_premiacoes(self, s) -> None:
        from ...community import events as evm
        self.head("Premiações", "Os leitores votam uma vez por categoria, só no que conhecem. O resultado é deles e "
                  "não obriga nada.", "trophy",
                  [("Abrir premiação dos leitores", "primary", "plus", lambda: self.action("nova_premiacao"))])
        items = evm.awards(s)
        if not items:
            self.empty("trophy", "Nenhuma premiação ainda", "Os indicados saem dos registros (capítulos mais lidos, "
                       "teorias mais apoiadas, criações mais curtidas…). Concursos também terminam aqui.")
            return
        for a in items:
            self.pg.add(self.award_card(s, a))

    def page_premiacao(self, s) -> None:
        from ...community import events as evm
        a = evm.award(s, self.arg)
        if not a:
            self.empty("trophy", "Premiação não encontrada")
            return
        sub = ("Votação aberta até " + when(a["closes_sim"])[:16]) if a["status"] == "votacao" else "Resultado final"
        self.head(a["title"], sub + " · indicados tirados dos registros", "trophy", fav="premiacoes")
        go = {"publicacao": "leitura", "teoria": "teoria", "criacao": "criacao", "verbete": "wiki_pagina"}
        for c in a["categories"]:
            card = Card("social", margins=(16, 12, 16, 12), spacing=8)
            card.lay.addWidget(label(c["title"], "h3"))
            total = c["total"] or 1
            for n in c["nominees"]:
                r = QHBoxLayout()
                win = n["id"] in c["winners"]
                if win:
                    r.addWidget(chip("Vencedor", "success"))
                link = pbutton(n["label"], "link", None, (lambda k=n["target_kind"], u=n["target_uid"]: self.go(
                    go[k], u)) if n["target_kind"] in go else None, env=ENV)
                r.addWidget(link, 1)
                r.addWidget(label(f"{n['votes']} votos", "small"))
                card.lay.addLayout(r)
                card.lay.addWidget(Meter(n["votes"] / total, n["detail"], "success" if win else "accent", 6))
            self.pg.add(card)
        self.note("Cada leitor vota uma vez por categoria e só entre indicados que conhece (por exemplo: só vota em "
                  "capítulo quem leu).")


class StatRow(QWidget):
    def __init__(self, items: list[tuple[str, str]]) -> None:
        super().__init__()
        from ..kit import StatTile
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        for v, t in items:
            lay.addWidget(StatTile(v, t, "", ENV), 1)
