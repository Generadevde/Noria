"""Cultura (memes, fanfics, resenhas, dossiês, “E se?”, Wiki, cápsulas) e identidade (perfis, mensagens,
notificações, painel do autor e simulação)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from ...community import culture, petitions as pet, population as popm
from ...community import simulation as sim, theories as th
from ..kit import (Card, ClickRow, FlowLayout, Meter, Segmented, StatTile, chip, label, pbutton)
from .common import (ENV, PostCard, avatar_for, author_profile, body_label, creation_tag, evidence_of, interests_of,
                     quote_label, when)


class PeopleMixin:
    # ---- Cultura: criações ----------------------------------------------------------------------------------
    def _creations(self, s, kind: str, title: str, sub: str, icon_name: str) -> None:
        tag, _tone = creation_tag(kind)
        self.head(title, sub, icon_name)
        rows = s.q("SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = f.reader_uid "
                   "WHERE f.kind = ? AND f.status = 'visivel'" + self.work_filter_sql("f.work_uid")[0] +
                   " ORDER BY f.sim_time DESC LIMIT ?", [kind] + self.work_filter_sql("f.work_uid")[1] + [self.limit])
        on = kind in culture.enabled_types(s)
        if not rows:
            self.empty(icon_name, "Nada por aqui ainda", ("Surgem de leitores com esse perfil, depois de lerem o "
                       "bastante — com a IA local ligada." if on else "Este tipo de criação está desligado em "
                       "Configurações › Criações dos fãs."))
            return
        self.note(f"Rótulo: {tag}. Criações de fãs nunca alteram o manuscrito nem o cânone.")
        if kind == "meme":
            host = QWidget()
            flow = FlowLayout(host, spacing=12)
            for f in rows:
                c = self.creation_card(s, dict(f), compact=True)
                c.setFixedWidth(360)
                flow.addWidget(c)
            self.pg.add(host)
        else:
            for f in rows:
                self.pg.add(self.creation_card(s, dict(f), compact=kind != "dossie"))
        self.more_button(len(rows))

    def page_memes(self, s) -> None:
        self._creations(s, "meme", "Memes", "Humor dos fãs a partir de trechos reais.", "smile")

    def page_fanfics(self, s) -> None:
        self._creations(s, "fanfic", "Fanfics", "Ficção de fã, não canônica, com personagens que já apareceram.",
                        "feather")

    def page_resenhas(self, s) -> None:
        self._creations(s, "resenha", "Resenhas", "Opiniões organizadas — positivas, mistas ou negativas.", "star")

    def page_documentarios(self, s) -> None:
        self._creations(s, "dossie", "Documentários escritos", "Dossiês dos fãs, seção por seção, cada uma com fonte.",
                        "film")

    def page_universos(self, s) -> None:
        self._creations(s, "alternativo", "Universos alternativos", "Cenários “E se?”: divergência, premissas e "
                        "resultado imaginado. Sempre hipotéticos.", "git-branch")

    def page_criacao(self, s) -> None:
        f = s.one("SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = f.reader_uid "
                  "WHERE f.uid = ?", (self.arg,))
        if not f:
            self.empty("sparkles", "Criação não encontrada")
            return
        f = dict(f)
        page = {"meme": "memes", "fanfic": "fanfics", "resenha": "resenhas", "dossie": "documentarios",
                "alternativo": "universos", "misterio": "iceberg"}.get(f["kind"], "memes")
        self.nav.set_current(page)
        p = self.P("leitor", f["reader_uid"], f["handle"], f["name"], f["avatar"])
        tag, tone = creation_tag(f["kind"])
        label_ = culture.CREATION_TYPES.get(f["kind"], {}).get("label", "")
        card = PostCard(self, p, when_text=when(f["sim_time"]), title=f["title"], category=f"{label_} · {tag}",
                        tone=tone, generated=True, target_uid=f["uid"])
        if f["kind"] == "resenha" and f["rating"]:
            card.lay.addWidget(label("★" * f["rating"] + "☆" * (5 - f["rating"]), "h2"))
        if f["kind"] == "alternativo":
            for line in f["body"].splitlines():
                k, _, v = line.partition(":")
                box = Card("tile", margins=(12, 8, 12, 8), spacing=2)
                box.lay.addWidget(label(k.upper(), "section"))
                box.lay.addWidget(body_label(v.strip()))
                card.lay.addWidget(box)
        else:
            card.lay.addWidget(body_label(f["body"]))
        for sec in json.loads(f["sections"] or "[]"):
            box = Card("tile", margins=(12, 10, 12, 10), spacing=4)
            box.lay.addWidget(label(sec["title"], "title"))
            box.lay.addWidget(body_label(sec["text"]))
            for ev in sec.get("evidence", []):
                box.lay.addWidget(quote_label(ev.get("excerpt", ""), 200))
                box.lay.addWidget(pbutton("Fonte: abrir a edição", "link", None,
                                          lambda v=ev["version_uid"]: self.link(f"ler:{v}"), env=ENV), 0,
                                  Qt.AlignmentFlag.AlignLeft)
            card.lay.addWidget(box)
        for ev in evidence_of(f):
            card.lay.addWidget(quote_label(ev.get("excerpt", ""), 260))
            card.lay.addWidget(pbutton("Abrir o trecho na edição", "link", None,
                                       lambda v=ev["version_uid"]: self.link(f"ler:{v}"), env=ENV), 0,
                               Qt.AlignmentFlag.AlignLeft)
        self.pg.add(card)
        if f["kind"] == "misterio":
            if f["resolved_by"]:
                pub_t = (s.publication(f["resolved_by"]) or {}).get("title", "")
                self.pg.add(PostCard(self, author_profile(s), title=f"Esclarecido em “{pub_t}”",
                                     body=f["resolved_note"], voice="revelado"))
            else:
                self._resolve_box(s, f)

    def _resolve_box(self, s, f: dict) -> None:
        from PySide6.QtWidgets import QComboBox
        card = Card("social", margins=(14, 12, 14, 12), spacing=8)
        card.lay.addWidget(label("Esclarecer este mistério (só o autor)", "title"))
        card.lay.addWidget(label("Aponte a publicação que responde. A pergunta original fica intacta.", "small",
                                 wrap=True))
        cb = QComboBox()
        for p in s.publications(f["work_uid"]):
            cb.addItem(p["title"], p["uid"])
        card.lay.addWidget(cb)
        box = QLineEdit()
        box.setPlaceholderText("Nota (opcional): onde e como foi esclarecido")
        card.lay.addWidget(box)

        def do():
            culture.resolve_mystery(s, f["uid"], cb.currentData(), box.text())
            self.toast("Mistério marcado como esclarecido.")
            self.refresh()
        card.lay.addWidget(pbutton("Marcar como esclarecido", "primary", "badge-check", do, env=ENV), 0,
                           Qt.AlignmentFlag.AlignLeft)
        self.pg.add(card)

    # ---- Wiki ----------------------------------------------------------------------------------------------
    def page_wiki(self, s) -> None:
        self.head("Wiki", "Enciclopédia dos fãs: cada afirmação aponta o trecho publicado. Separada da sua "
                  "enciclopédia privada, que nunca é usada aqui.", "book-marked")
        works = s.works()
        wuid = self.current_work() or (works[0]["uid"] if works else None)
        if wuid:
            row = QHBoxLayout()
            box = QLineEdit()
            box.setPlaceholderText("Pedir um verbete (ex.: um personagem ou lugar publicado)")
            row.addWidget(box, 1)

            def ask():
                if box.text().strip():
                    uid = culture.request_page(s, wuid, box.text())
                    self.toast("Verbete pedido. Um leitor atento escreve quando você avançar o tempo (com IA local).")
                    self.go("wiki_pagina", uid)
            box.returnPressed.connect(ask)
            row.addWidget(pbutton("Pedir verbete", "primary", "plus", ask, env=ENV))
            self.pg.add_layout(row)
            terms = culture.suggest_terms(s, wuid)
            if terms:
                host = QWidget()
                flow = FlowLayout(host, spacing=6)
                for t in terms:
                    b = pbutton(t, "pill", None, lambda t=t: (culture.request_page(s, wuid, t), self.refresh()), env=ENV)
                    b.setToolTip("Nome que aparece no texto publicado: pedir verbete")
                    flow.addWidget(b)
                self.pg.add(label("Sugestões a partir do texto publicado:", "small"))
                self.pg.add(host)
        pages = culture.wiki(s)
        if not pages:
            self.empty("book-marked", "A Wiki ainda está vazia", "Peça o primeiro verbete acima.")
            return
        for pg in pages:
            sub = (f"{len(pg['rev']['claims'])} afirmações · até “{pg['rev']['upto']}” · por @{pg['rev']['handle']}"
                   if pg["rev"] else "aguardando um leitor escrever")
            self.pg.add(ClickRow("book-marked", pg["title"], sub, lambda u=pg["uid"]: self.go("wiki_pagina", u), ENV))

    def page_wiki_pagina(self, s) -> None:
        page = next((p for p in culture.wiki(s) if p["uid"] == self.arg), None)
        if not page:
            self.empty("book-marked", "Verbete não encontrado")
            return
        rev = page["rev"]
        acts = [("Aprovar revisão", "soft", "badge-check", lambda: self.action(f"aprovar_wiki|{page['uid']}"))] if \
            rev and not rev["approved"] else []
        self.head(page["title"], ("Escrito por fãs · até “" + rev["upto"] + "”") if rev else "Verbete pedido",
                  "book-marked", acts, fav="wiki")
        if not rev:
            self.empty("book-marked", "Ainda sem texto", "Avance o tempo e gere textos (IA local): um leitor que leu "
                       "escreve o verbete, com referências.")
            return
        if rev["approved"]:
            self.pg.add(chip("Revisão aprovada pelo autor como referência (continua sendo texto de fã)", "success"))
        if rev["summary"]:
            self.pg.add(body_label(rev["summary"], "body"))
        for c in rev["claims"]:
            card = Card("social", margins=(14, 10, 14, 10), spacing=4)
            r = QHBoxLayout()
            r.addWidget(chip("Fato do texto" if c["type"] == "fato" else "Interpretação de fã",
                             "info" if c["type"] == "fato" else "warning"))
            r.addStretch(1)
            card.lay.addLayout(r)
            card.lay.addWidget(body_label(c["text"]))
            for ev in c["evidence"]:
                card.lay.addWidget(quote_label(ev["excerpt"], 180))
                pubt = s.val("SELECT p.title FROM publication_versions v JOIN publications p ON p.uid = "
                             "v.publication_uid WHERE v.uid = ?", (ev["version_uid"],), "")
                card.lay.addWidget(pbutton(f"Referência: {pubt}", "link", None,
                                           lambda v=ev["version_uid"]: self.link(f"ler:{v}"), env=ENV), 0,
                                   Qt.AlignmentFlag.AlignLeft)
            self.pg.add(card)
        hist = s.q("SELECT w.*, r.handle, p.title AS upto FROM wiki_revisions w LEFT JOIN readers r ON r.uid = "
                   "w.reader_uid LEFT JOIN publications p ON p.uid = w.upto_publication WHERE w.page_uid = ? ORDER BY "
                   "w.id DESC", (page["uid"],))
        self.section("Histórico das informações", icon_name="history")
        for h in hist:
            self.pg.add(ClickRow("history", f"@{h['handle']} · até “{h['upto']}”", when(h["sim_time"]) +
                                 (" · aprovada" if h["approved"] else ""), None, ENV))

    # ---- Cápsulas -------------------------------------------------------------------------------------------
    def page_capsulas(self, s) -> None:
        self.head("Cápsula do tempo", "Fotografias das teorias e posições. Uma é guardada sozinha antes de cada "
                  "edição nova chegar aos leitores.", "hourglass",
                  [("Guardar agora", "primary", "plus", lambda: self.action("capsula"))])
        caps = th.capsules(s)
        if not caps:
            self.empty("hourglass", "Nenhuma cápsula ainda", "Elas só existem quando há teorias para guardar.")
            return
        for c in caps:
            self.pg.add(ClickRow("hourglass", c["title"], f"{when(c['sim_time'])} · {c['reason']}",
                                 lambda u=c["uid"]: self.go("capsula", u), ENV))

    def page_capsula(self, s) -> None:
        c = s.one("SELECT * FROM time_capsules WHERE uid = ?", (self.arg,))
        if not c:
            self.empty("hourglass", "Cápsula não encontrada")
            return
        self.head(c["title"], f"guardada em {when(c['sim_time'])} · antes × agora", "hourglass", fav="capsulas")
        rows = th.compare(s, c["uid"])
        if not rows:
            self.note("A cápsula não tinha teorias.")
        for r in rows:
            card = Card("social", clickable=True, margins=(14, 12, 14, 12), spacing=6)
            card.clicked.connect(lambda u=r["uid"]: self.go("teoria", u))
            card.lay.addWidget(label(r["title"], "title"))
            card.lay.addWidget(body_label(r["hypothesis"], "small", 220))
            cols = QHBoxLayout()
            for name, st, stances in (("ANTES", r["before_status"], r["before_stances"]),
                                      ("AGORA", r["now_status"], r["now_stances"])):
                box = Card("tile", margins=(10, 8, 10, 8), spacing=2)
                box.lay.addWidget(label(name, "section"))
                box.lay.addWidget(label(th.STATUSES.get(st, st), "title"))
                box.lay.addWidget(label(", ".join(f"{th.STANCES[k]} {v}" for k, v in stances.items()) or "—", "small",
                                        wrap=True))
                cols.addWidget(box, 1)
            card.lay.addLayout(cols)
            self.pg.add(card)

    # ---- Perfis ---------------------------------------------------------------------------------------------
    def profile_hero(self, p: dict, subtitle: str, bio: str, chips_: list[str], actions: list) -> None:
        from ..theme import HUES
        card = Card("social", margins=(0, 0, 0, 16), spacing=6)
        banner = QWidget()
        banner.setFixedHeight(92)
        h1, h2 = HUES[p["seed"] % len(HUES)], HUES[(p["seed"] // 5 + 4) % len(HUES)]
        banner.setStyleSheet(f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {h1}, stop:1 {h2}); "
                             f"border-top-left-radius: 14px; border-top-right-radius: 14px;")
        card.lay.addWidget(banner)
        inner = QHBoxLayout()
        inner.setContentsMargins(124, 0, 20, 0)
        inner.setSpacing(16)
        av = avatar_for(p, 88)
        av.setParent(card)
        av.move(24, 48)
        av.raise_()
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(label(p["name"], "h1"))
        col.addWidget(label(subtitle, "muted", wrap=True))
        if bio:
            col.addWidget(body_label(bio))
        if chips_:
            row = QHBoxLayout()
            row.setSpacing(6)
            for c in chips_[:6]:
                row.addWidget(chip(c, "neutral"))
            row.addStretch(1)
            col.addLayout(row)
        inner.addLayout(col, 1)
        for a in actions:
            inner.addWidget(pbutton(a[0], a[1], a[2], a[3], env=ENV), 0, Qt.AlignmentFlag.AlignTop)
        card.lay.addLayout(inner)
        card.setMinimumHeight(190)
        self.pg.add(card)
        av.show()

    def page_leitor(self, s) -> None:
        d = popm.reader(s, self.arg)
        if not d:
            self.empty("user", "Perfil não encontrado")
            return
        self.pg.set_max_width(1000)
        p = self.P("leitor", d["uid"], d["handle"], d["name"], d["avatar"])
        self.profile_hero(p, f"@{d['handle']} · na comunidade desde {when(d['joined_sim'])[:10]}", d["bio"],
                          interests_of(d), [("Mensagem", "soft", "mail", lambda: self.go("conversa", d["uid"])),
                                            ("Inspetor técnico", "ghost", "cpu", lambda: self.inspect_reader(d["uid"]))])
        stats = QHBoxLayout()
        q = lambda sql: s.val(sql, (d["uid"],), 0)  # noqa: E731
        for v, t, i in ((q("SELECT COUNT(DISTINCT p.work_uid) FROM reader_progress rp JOIN publications p ON p.uid = "
                           "rp.publication_uid WHERE rp.reader_uid = ?"), "obras acompanhadas", "library-big"),
                        (q("SELECT COUNT(*) FROM reader_progress WHERE reader_uid = ? AND status = 'concluido'"),
                         "leituras concluídas", "book-open"),
                        (q("SELECT COUNT(*) FROM comments WHERE reader_uid = ? AND status = 'visivel'") +
                         q("SELECT COUNT(*) FROM posts WHERE reader_uid = ? AND status = 'visivel'"), "publicações",
                         "message-circle"),
                        (q("SELECT COUNT(*) FROM theories WHERE creator_uid = ?"), "teorias", "lightbulb"),
                        (q("SELECT COUNT(*) FROM group_members WHERE reader_uid = ? AND left_sim IS NULL"), "grupos",
                         "heart-handshake")):
            stats.addWidget(StatTile(str(v), t, i, ENV), 1)
        self.pg.add_layout(stats)
        from ...community import reputation as repm
        rep = repm.reputation(s, d["uid"])
        known = [r for r in rep if r["level"] != "iniciante"][:4]
        if known:  # reconhecimento conquistado (varia por obra e área; contado nos registros)
            host = QWidget()
            flow = FlowLayout(host, spacing=6)
            for r in known:
                flow.addWidget(chip(f"{r['level'].capitalize()} em {r['label'].lower()} · {r['work']}", "success",
                                    f"{r['evidence']}. Reputação calculada dos registros desta comunidade."))
            self.pg.add(host)
        tab = self.filters.get("perfil", "atividade")
        seg = Segmented([("atividade", "Atividade"), ("comentarios", "Comentários"), ("teorias", "Teorias"),
                         ("contribuicoes", "Contribuições"), ("reputacao", "Reputação"), ("leituras", "Leituras")], tab)
        seg.changed.connect(lambda k: (self.filters.__setitem__("perfil", k), self.refresh(keep_scroll=True)))
        self.pg.add(seg)
        if tab == "comentarios":
            rows = s.q("SELECT c.*, p.title FROM comments c JOIN publications p ON p.uid = c.publication_uid WHERE "
                       "c.reader_uid = ? AND c.status = 'visivel' ORDER BY c.sim_time DESC LIMIT 20", (d["uid"],))
            posts = s.q("SELECT po.*, t.title FROM posts po JOIN threads t ON t.uid = po.thread_uid WHERE "
                        "po.reader_uid = ? AND po.status = 'visivel' ORDER BY po.sim_time DESC LIMIT 20", (d["uid"],))
            if not rows and not posts:
                self.note("Nenhum comentário ainda.")
            for c in rows:
                self.pg.add(PostCard(self, p, when_text=self.ago(c["sim_time"]), body=c["body"],
                                     quote=c["anchor_excerpt"] or "", category=f"em {c['title']}",
                                     generated=c["generator"] == "modelo", target_uid=c["uid"], compact=True,
                                     on_open=lambda c=dict(c): self.open_comment(c)))
            for po in posts:
                self.pg.add(PostCard(self, p, when_text=self.ago(po["sim_time"]), body=po["body"],
                                     category=f"no fórum · {po['title']}", generated=po["generator"] == "modelo",
                                     target_uid=po["uid"], compact=True,
                                     on_open=lambda u=po["thread_uid"]: self.go("topico", u)))
        elif tab == "teorias":
            ts = [th.get(s, r[0]) for r in s.q("SELECT uid FROM theories WHERE creator_uid = ? ORDER BY created_sim DESC",
                                              (d["uid"],))]
            if not ts:
                self.note("Nenhuma teoria proposta.")
            for t in ts:
                self.pg.add(self.theory_card(s, t, compact=True))
        elif tab == "contribuicoes":
            fs = s.q("SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = f.reader_uid "
                     "WHERE f.reader_uid = ? ORDER BY f.sim_time DESC", (d["uid"],))
            ws_ = s.q("SELECT w.*, pg.title FROM wiki_revisions w JOIN wiki_pages pg ON pg.uid = w.page_uid WHERE "
                      "w.reader_uid = ?", (d["uid"],))
            gs = s.q("SELECT g.* FROM groups g JOIN group_members m ON m.group_uid = g.uid WHERE m.reader_uid = ? AND "
                     "m.left_sim IS NULL", (d["uid"],))
            if not (fs or ws_ or gs):
                self.note("Nenhuma contribuição ainda.")
            for f in fs:
                self.pg.add(self.creation_card(s, dict(f), compact=True))
            for w in ws_:
                self.pg.add(ClickRow("book-marked", f"Wiki: {w['title']}", when(w["sim_time"]),
                                     lambda u=w["page_uid"]: self.go("wiki_pagina", u), ENV))
            from ...community.interviews import ROLES
            for g in gs:
                role = s.val("SELECT role FROM group_members WHERE group_uid = ? AND reader_uid = ?", (g["uid"], d["uid"]),
                             "membro")
                self.pg.add(ClickRow("crown" if role in ("lider", "fundador") else "heart-handshake", g["name"],
                                     f"{ROLES.get(role, role)} do fã-clube", lambda u=g["uid"]: self.go("grupo", u), ENV))
        elif tab == "reputacao":
            self.note("A reputação não é um atributo do perfil: é contada no que aconteceu (teorias confirmadas, "
                      "curtidas e respostas recebidas, criações premiadas, argumentos com fonte, petições, verbetes). "
                      "Muda com o tempo e é diferente em cada obra e em cada área.")
            if not rep:
                self.note("Ainda sem reputação: nada registrado que outros leitores tenham reconhecido.")
            for r in rep:
                card = Card("row", margins=(10, 8, 10, 8), spacing=2)
                top = QHBoxLayout()
                from .common import icon_pix
                top.addWidget(icon_pix(r["icon"], 16, "accent"))
                top.addWidget(label(f"{r['label']} · {r['work']}", "body"), 1)
                top.addWidget(chip(r["level"], "success" if r["level"] != "iniciante" else "info"))
                card.lay.addLayout(top)
                pts = f"{r['score']:g}".replace(".", ",")
                card.lay.addWidget(label(f"{r['evidence']} · {pts} pontos", "small", wrap=True))
                card.lay.addWidget(Meter(min(1.0, r["score"] / 40), height=4))
                self.pg.add(card)
        elif tab == "leituras":
            for r in s.q("SELECT rp.*, p.title, p.work_uid FROM reader_progress rp JOIN publications p ON p.uid = "
                         "rp.publication_uid WHERE rp.reader_uid = ? ORDER BY rp.started_sim DESC", (d["uid"],)):
                pct = 100 if r["status"] == "concluido" else int(100 * r["read_upto"] / max(1, r["total"]))
                card = Card("row", clickable=True, margins=(8, 6, 8, 6), spacing=2)
                card.clicked.connect(lambda u=r["publication_uid"]: self.go("leitura", u))
                card.lay.addWidget(label(r["title"], "body"))
                card.lay.addWidget(Meter(pct / 100, {"concluido": "terminou", "lendo": f"{pct}%",
                                                     "abandonado": "parou"}.get(r["status"], r["status"]),
                                         "success" if r["status"] == "concluido" else "accent", 5))
                self.pg.add(card)
        else:
            acts = s.q("SELECT * FROM activity_log WHERE reader_uid = ? ORDER BY sim_time DESC LIMIT 30", (d["uid"],))
            if not acts:
                self.note("Nenhuma atividade pública ainda.")
            for a in acts:
                self.pg.add(ClickRow(self.activity_icon(a["kind"]), self.activity_text(s, a), self.ago(a["sim_time"]),
                                     None, ENV))

    ACT_ICONS = {"descobriu": "compass", "concluiu": "book-open", "abandonou": "circle", "comentou": "message-circle",
                 "topico": "message-square", "postou": "message-circle", "peticao": "flag", "assinou": "flag",
                 "teoria": "lightbulb", "perguntou": "mic", "grupo": "heart-handshake", "entrou_grupo": "heart-handshake",
                 "criacao": "sparkles", "argumentou": "swords", "wiki": "book-marked", "releu": "rotate-ccw",
                 "lideranca": "crown", "deixou_lideranca": "crown"}

    def activity_icon(self, kind: str) -> str:
        return self.ACT_ICONS.get(kind, "circle-dot")

    def activity_text(self, s, r) -> str:
        k, t, d = r["kind"], r["target_uid"], r["detail"] or ""
        pubt = (s.publication(t) or {}).get("title", "") if t else ""
        if k == "descobriu" and d.startswith("evento:"):
            d = "por causa de um evento"
        return {"descobriu": "descobriu uma obra" + (f" ({d})" if d else ""), "concluiu": f"terminou de ler “{pubt}”",
                "releu": f"voltou a “{pubt}” (releitura)", "lideranca": f"virou líder do fã-clube {d.split(' · ')[0]}",
                "deixou_lideranca": f"deixou a liderança do fã-clube {d}",
                "abandonou": f"parou de ler “{pubt}”", "comentou": f"comentou: “{d}”", "topico": f"abriu o tópico “{d}”",
                "postou": f"respondeu no fórum: “{d}”", "peticao": f"criou a petição “{d}”",
                "assinou": "assinou uma petição", "teoria": f"propôs a teoria “{d}”", "perguntou": f"perguntou: “{d}”",
                "grupo": f"fundou o fã-clube {d}", "entrou_grupo": f"entrou no fã-clube {d}", "criacao": d,
                "argumentou": f"argumentou num debate: “{d}”", "wiki": "escreveu na Wiki"}.get(k, f"{k} {d}")

    def inspect_reader(self, uid: str) -> None:
        """Modo de inspeção (só para você): traços, memória e parâmetros — fora do perfil público."""
        d = popm.reader(self.ensure_store(), uid)
        if not d:
            return
        s = self.store
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)
        lay.addWidget(label("Inspetor técnico", "h2"))
        lay.addWidget(label("Só você vê isto. Nada aqui aparece para outros leitores.", "hint", wrap=True))
        lay.addWidget(label(f"Camada: {popm.TIER_LABELS.get(d['tier'], '')} · ativo: {'sim' if d['active'] else 'não'}",
                            "small"))
        lay.addWidget(body_label(popm.describe(d), "small"))
        lay.addWidget(label("TRAÇOS (ESCALA DE DESIGN 0–100, NÃO É DIAGNÓSTICO)", "section"))
        for k, v in sorted(d["traits"].items()):
            lay.addWidget(Meter(v / 100, f"{popm.TRAIT_LABELS.get(k, k)} {v}", height=5))
        lay.addWidget(label("MEMÓRIA (COM A ORIGEM)", "section"))
        for mm in s.q("SELECT * FROM reader_memories WHERE reader_uid = ? ORDER BY sim_time DESC LIMIT 30", (uid,)):
            lay.addWidget(body_label(f"{when(mm['sim_time'])} · {mm['kind']} · {mm['importance']:.1f} — {mm['text']}",
                                     "small"))
        lay.addStretch(1)
        self.open_drawer(w, "Inspetor técnico", "inspetor")

    def page_leitores(self, s) -> None:
        total = s.val("SELECT COUNT(*) FROM readers", (), 0)
        self.pg.set_max_width(1180)
        self.head("Leitores", f"{total} perfis fictícios. Cada um lê no próprio ritmo e lembra só do que leu.",
                  "users")
        if not total:
            self.empty("users", "Nenhum perfil cadastrado", "", "Cadastrar leitores", lambda: self.go("config"))
            return
        order = self.filters.get("leitores", "ativos")
        seg = Segmented([("ativos", "Mais ativos"), ("novos", "Novos"), ("todos", "Todos")], order)
        seg.changed.connect(lambda k: (self.filters.__setitem__("leitores", k), self.refresh()))
        self.pg.add(seg)
        sql = ("SELECT r.*, (SELECT COUNT(*) FROM reader_progress rp WHERE rp.reader_uid = r.uid AND rp.status = "
               "'concluido') AS lidos, (SELECT COUNT(*) FROM comments c WHERE c.reader_uid = r.uid) + (SELECT COUNT(*) "
               "FROM posts p WHERE p.reader_uid = r.uid) AS coms FROM readers r")
        sql += {"ativos": " ORDER BY coms DESC, lidos DESC, r.handle", "novos": " ORDER BY r.joined_sim DESC",
                "todos": " ORDER BY r.handle"}[order]
        rows = s.q(sql + " LIMIT ?", (self.limit,))
        host = QWidget()
        flow = FlowLayout(host, spacing=12)
        for r in rows:
            d = popm.decode(r)
            p = self.P("leitor", d["uid"], d["handle"], d["name"], d["avatar"])
            card = Card("tile", clickable=True, margins=(14, 14, 14, 12), spacing=4)
            card.setFixedWidth(250)
            card.clicked.connect(lambda u=d["uid"]: self.go("leitor", u))
            top = QHBoxLayout()
            top.addWidget(avatar_for(p, 44))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(d["name"], "title"))
            col.addWidget(label(f"@{d['handle']}", "small"))
            top.addLayout(col, 1)
            card.lay.addLayout(top)
            card.lay.addWidget(label(" · ".join(interests_of(d)[:3]), "small", wrap=True))
            card.lay.addWidget(label(f"{r['lidos']} leituras · {r['coms']} publicações", "small"))
            flow.addWidget(card)
        self.pg.add(host)
        self.more_button(len(rows))

    def page_autor(self, s) -> None:
        me = author_profile(s)
        self.pg.set_max_width(1000)
        self.profile_hero(me, f"@{me['handle']} · autor das obras desta comunidade", me["bio"] or
                          "Escreva uma biografia curta para os leitores.", ["Autor"],
                          [("Editar perfil", "soft", "pencil", self.edit_author_profile)])
        row = QHBoxLayout()
        for text, icon_name, target in (("Comunicado", "megaphone", "comunicado"), ("Novo tópico", "message-square",
                                                                                     "novo_topico"),
                                        ("Entrevista", "mic", "nova_entrevista"), ("Enquete", "vote", "nova_enquete")):
            row.addWidget(pbutton(text, "ghost", icon_name, lambda t=target: self.go(t), env=ENV))
        row.addStretch(1)
        self.pg.add_layout(row)
        self.note("Como autor, você participa como membro. Suas opiniões ficam marcadas como opinião; declarações e "
                  "confirmações, como declarações autorais; só o texto publicado é cânone.")
        tab = self.filters.get("autor", "participacoes")
        seg = Segmented([("participacoes", "Participações"), ("comunicados", "Comunicados"),
                         ("declaracoes", "Declarações"), ("peticoes", "Respostas a petições")], tab)
        seg.changed.connect(lambda k: (self.filters.__setitem__("autor", k), self.refresh(keep_scroll=True)))
        self.pg.add(seg)
        if tab == "comunicados":
            rows = s.q("SELECT * FROM threads WHERE author_kind = 'autor' AND category = 'anuncios' ORDER BY "
                       "created_sim DESC")
            if not rows:
                self.note("Nenhum comunicado. Use “Comunicado” para anunciar obras e novidades.")
            for t in rows:
                self.pg.add(PostCard(self, me, when_text=self.ago(t["created_sim"]), title=t["title"], body=t["body"],
                                     voice="declaracao", on_open=lambda u=t["uid"]: self.go("topico", u)))
        elif tab == "declaracoes":
            rows = s.q("SELECT l.*, t.title FROM theory_status_log l JOIN theories t ON t.uid = l.theory_uid WHERE "
                       "l.by_kind = 'autor' ORDER BY l.sim_time DESC")
            if not rows:
                self.note("Nenhuma declaração sobre teorias ainda.")
            for lg in rows:
                self.pg.add(PostCard(self, me, when_text=self.ago(lg["sim_time"]),
                                     title=f"{th.STATUSES.get(lg['status'], '')}: {lg['title']}", body=lg["reason"],
                                     voice="revelado" if lg["status"] in th.AUTHOR_ONLY else "declaracao",
                                     on_open=lambda u=lg["theory_uid"]: self.go("teoria", u)))
        elif tab == "peticoes":
            rows = s.q("SELECT r.*, p.title FROM petition_responses r JOIN petitions p ON p.uid = r.petition_uid ORDER "
                       "BY r.sim_time DESC")
            if not rows:
                self.note("Nenhuma resposta a petições ainda.")
            for r in rows:
                self.pg.add(PostCard(self, me, when_text=self.ago(r["sim_time"]), title=r["title"],
                                     body=f"{pet.POSITIONS.get(r['position'], '')}. {r['text']}",
                                     category="Resposta oficial" if r["public"] else "Rascunho privado",
                                     voice="declaracao", on_open=lambda u=r["petition_uid"]: self.go("peticao", u)))
        else:
            coms = s.q("SELECT c.*, p.title FROM comments c JOIN publications p ON p.uid = c.publication_uid WHERE "
                       "c.author_kind = 'autor' ORDER BY c.sim_time DESC LIMIT 15")
            posts = s.q("SELECT po.*, t.title FROM posts po JOIN threads t ON t.uid = po.thread_uid WHERE "
                        "po.author_kind = 'autor' ORDER BY po.sim_time DESC LIMIT 15")
            items = [(c["sim_time"], PostCard(self, me, when_text=self.ago(c["sim_time"]), body=c["body"],
                                              quote=c["anchor_excerpt"] or "", category=f"Comentário em {c['title']}",
                                              voice="opiniao", target_uid=c["uid"],
                                              on_open=lambda c=dict(c): self.open_comment(c))) for c in coms]
            items += [(po["sim_time"], PostCard(self, me, when_text=self.ago(po["sim_time"]), body=po["body"],
                                                category=f"Fórum · {po['title']}", voice="opiniao",
                                                target_uid=po["uid"],
                                                on_open=lambda u=po["thread_uid"]: self.go("topico", u)))
                      for po in posts]
            if not items:
                self.note("Você ainda não participou. Comente um trecho na leitura ou abra um tópico.")
            for _t, w in sorted(items, key=lambda x: -x[0]):
                self.pg.add(w)

    def edit_author_profile(self) -> None:
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout
        s = self.ensure_store()
        me = author_profile(s)
        d = QDialog(self)
        d.setWindowTitle("Perfil de autor na comunidade")
        form = QFormLayout(d)
        name = QLineEdit(s.meta("autor_nome", ""))
        name.setPlaceholderText("Você")
        handle = QLineEdit(me["handle"])
        bio = QPlainTextEdit(me["bio"])
        bio.setMaximumHeight(90)
        img = {"path": s.meta("autor_avatar", "")}
        pick = pbutton("Escolher imagem…", None, "image", None, env=ENV)
        clear_b = pbutton("Usar avatar gerado", "ghost", None, None, env=ENV)

        def choose():
            f, _ = QFileDialog.getOpenFileName(d, "Imagem do avatar", str(Path.home()), "Imagens (*.png *.jpg *.jpeg "
                                                                                          "*.webp)")
            if f:
                img["path"] = f
                pick.setText(os.path.basename(f))
        pick.clicked.connect(choose)
        clear_b.clicked.connect(lambda: (img.__setitem__("path", ""), pick.setText("Escolher imagem…")))
        form.addRow("Nome exibido:", name)
        form.addRow("Usuário:", handle)
        form.addRow("Biografia:", bio)
        row = QHBoxLayout()
        row.addWidget(pick)
        row.addWidget(clear_b)
        form.addRow("Avatar:", row)
        form.addRow("", label("A imagem é copiada para a pasta da comunidade (fica só neste computador).", "hint",
                              wrap=True))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        form.addRow(bb)
        if d.exec() != QDialog.DialogCode.Accepted:
            return
        s.set_meta("autor_nome", name.text().strip())
        s.set_meta("autor_handle", "".join(ch for ch in handle.text().strip().lower() if ch.isalnum() or ch in "._")
                   or "autor")
        s.set_meta("autor_bio", bio.toPlainText().strip())
        path = img["path"]
        if path and path != s.meta("autor_avatar", ""):
            from PySide6.QtGui import QImage
            im = QImage(path)
            if not im.isNull():
                dest = Path(s.path).parent / "avatar-autor.png"
                im.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                          Qt.TransformationMode.SmoothTransformation).save(str(dest))
                path = str(dest)
        s.set_meta("autor_avatar", path)
        self.refresh()

    # ---- Mensagens ---------------------------------------------------------------------------------------
    def page_mensagens(self, s) -> None:
        self.head("Mensagens", "Conversas privadas com leitores: só vocês dois veem. O leitor responde com o que leu.",
                  "mail")
        convs = culture.conversations(s)
        box = QLineEdit()
        box.setProperty("kind", "search")
        box.setPlaceholderText("Nova conversa: digite o @usuário de um leitor e Enter")

        def start():
            h = box.text().strip().lstrip("@")
            uid = s.val("SELECT uid FROM readers WHERE handle = ?", (h,))
            if uid:
                self.go("conversa", uid)
            else:
                self.toast("Leitor não encontrado.")
        box.returnPressed.connect(start)
        self.pg.add(box)
        if not convs:
            self.empty("mail", "Nenhuma conversa", "Abra o perfil de um leitor e use “Mensagem”.")
            return
        for c in convs:
            p = self.P("leitor", c["reader_uid"], c["handle"], c["name"])
            card = Card("social", clickable=True, margins=(12, 10, 12, 10), spacing=0)
            card.clicked.connect(lambda u=c["reader_uid"]: self.go("conversa", u))
            r = QHBoxLayout()
            r.addWidget(avatar_for(p, 38))
            col = QVBoxLayout()
            col.addWidget(label(c["name"], "title"))
            last = s.one("SELECT body, from_author FROM messages WHERE reader_uid = ? ORDER BY id DESC LIMIT 1",
                         (c["reader_uid"],))
            col.addWidget(label(("Você: " if last["from_author"] else "") + last["body"][:80], "small"))
            r.addLayout(col, 1)
            r.addWidget(label(self.ago(c["last"]), "small"))
            card.lay.addLayout(r)
            self.pg.add(card)

    def page_conversa(self, s) -> None:
        d = popm.reader(s, self.arg)
        if not d:
            self.empty("mail", "Leitor não encontrado")
            return
        p = self.P("leitor", d["uid"], d["handle"], d["name"], d["avatar"])
        self.head(d["name"], f"@{d['handle']} · conversa privada", "mail", fav="mensagens")
        pal = self._pal()
        msgs = culture.conversation(s, d["uid"])
        if not msgs:
            self.note("Ainda não há mensagens. A resposta chega quando você avançar o tempo e gerar textos (IA local).")
        for m in msgs:
            row = QHBoxLayout()
            bubble = label(m["body"], "body", wrap=True, selectable=True)
            bubble.setMaximumWidth(520)
            mine = bool(m["from_author"])
            bubble.setStyleSheet(f"background: {pal['accent_soft2'] if mine else pal['bg3']}; border-radius: 12px; "
                                 f"padding: 8px 12px;")
            if mine:
                row.addStretch(1)
                row.addWidget(bubble)
            else:
                row.addWidget(avatar_for(p, 28), 0, Qt.AlignmentFlag.AlignBottom)
                row.addWidget(bubble)
                if m["generator"] == "modelo":
                    row.addWidget(chip("IA local", "neutral"), 0, Qt.AlignmentFlag.AlignBottom)
                row.addStretch(1)
            self.pg.add_layout(row)
            t = label(self.ago(m["sim_time"]), "small")
            t.setAlignment(Qt.AlignmentFlag.AlignRight if mine else Qt.AlignmentFlag.AlignLeft)
            self.pg.add(t)

        def send(text):
            try:
                culture.send_message(s, d["uid"], text)
            except ValueError:
                return
            self.refresh()
        self.composer("Mensagem privada", "Escreva para este leitor…", send)

    # ---- Notificações e painel do autor ------------------------------------------------------------------
    def page_notificacoes(self, s) -> None:
        self.head("Notificações", "Respostas, menções, petições, entrevistas e discussões que você segue.", "bell",
                  [("Marcar tudo como visto", "ghost", "check", self._mark_seen)])
        silent = s.meta("notif_silencio", "0") == "1"
        if silent:
            self.pg.add(chip("Modo silencioso ligado: sem avisos nem contador (Configurações)", "warning"))
        items = self.notifications(s, since=0, limit=self.limit)
        seen = float(s.meta("notif_visto", "0") or 0)
        if not items:
            self.empty("bell", "Nada por enquanto", "Nenhuma cobrança: a comunidade espera o seu ritmo.")
            return
        for n in items:
            card = Card("social", clickable=True, margins=(12, 10, 12, 10), spacing=0)
            if float(n["t"] or 0) > seen:
                card.setProperty("card", "accent")
            target = n["go"]
            card.clicked.connect(lambda tg=target, b=n.get("blk"): self._open_notification(tg, b))
            r = QHBoxLayout()
            r.setSpacing(10)
            if n["who"]:
                r.addWidget(avatar_for(self.P("leitor", n["who"]), 32))
            else:
                from .common import icon_pix
                r.addWidget(icon_pix(n["icon"], 22, "accent"))
            col = QVBoxLayout()
            col.addWidget(body_label(n["text"]))
            col.addWidget(label(f"{self.NOTIF_KINDS.get(n['kind'], '')} · {self.ago(n['t'])}", "small"))
            r.addLayout(col, 1)
            card.lay.addLayout(r)
            self.pg.add(card)

    def _open_notification(self, target, blk=None) -> None:
        self.go(target[0], target[1]) if target[1] else self.go(target[0])
        if blk:
            self.open_block(blk)

    def _mark_seen(self) -> None:
        s = self.ensure_store()
        s.set_meta("notif_visto", self.now())
        self.session_notes.clear()
        self.refresh()

    def pending_for_author(self, s) -> list[tuple[str, tuple]]:
        out = []
        for p in s.q("SELECT uid, title FROM petitions WHERE author_position = 'sem_resposta' AND status IN ('aberta', "
                     "'meta_atingida') ORDER BY updated_sim DESC LIMIT 5"):
            out.append((f"Petição sem resposta: {p['title']}", ("peticao", p["uid"])))
        for q in s.q("SELECT q.uid, q.interview_uid, q.text FROM interview_questions q LEFT JOIN interview_answers a ON "
                     "a.question_uid = q.uid WHERE a.question_uid IS NULL AND q.status = 'pendente' LIMIT 5"):
            out.append((f"Pergunta para você: {q['text'][:60]}", ("entrevista", q["interview_uid"])))
        for c in s.q("SELECT c.uid, c.body, c.publication_uid, c.version_uid FROM comments c JOIN comments pa ON pa.uid = "
                     "c.parent_uid WHERE pa.author_kind = 'autor' AND c.sim_time > ? ORDER BY c.sim_time DESC LIMIT 3",
                     (self.now() - 7 * 86400,)):
            out.append((f"Responderam você: {c['body'][:60]}", ("leitura", f"{c['publication_uid']}|{c['version_uid']}")))
        for w in s.q("SELECT p.uid, p.title FROM wiki_pages p JOIN wiki_revisions r ON r.page_uid = p.uid WHERE "
                     "r.approved = 0 GROUP BY p.uid LIMIT 3"):
            out.append((f"Verbete para revisar: {w['title']}", ("wiki_pagina", w["uid"])))
        return out

    def page_painel(self, s) -> None:
        self.head("Painel do autor", "O que espera a sua resposta. Sem pressa e sem cobrança: nada some se você não "
                  "responder.", "layout-dashboard")
        stats = QHBoxLayout()
        c = s.counts()
        for v, t, i in ((c["publications"], "publicações", "book-open"), (c["comments"], "comentários",
                                                                          "message-circle"),
                        (s.val("SELECT COUNT(*) FROM threads", (), 0), "tópicos", "message-square"),
                        (s.val("SELECT COUNT(*) FROM theories", (), 0), "teorias", "lightbulb"),
                        (s.val("SELECT COUNT(*) FROM petitions", (), 0), "petições", "flag")):
            stats.addWidget(StatTile(str(v), t, i, ENV), 1)
        self.pg.add_layout(stats)
        pend = self.pending_for_author(s)
        self.section("Esperando você", icon_name="circle-dot")
        if not pend:
            self.note("Nada pendente.")
        for text, target in pend:
            self.pg.add(ClickRow("circle-dot", text, "", lambda tg=target: self.go(*tg), ENV))
        hot = [t for t in th.listing(s, status="aberta")]
        hot.sort(key=lambda t: -sum(t["stances"].values()))
        if hot:
            self.section("Teorias mais discutidas em aberto", "Confirme ou refute só quando quiser, apontando a "
                         "publicação.", icon_name="lightbulb")
            for t in hot[:4]:
                self.pg.add(self.theory_card(s, t, compact=True))
        mys = s.q("SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = f.reader_uid "
                  "WHERE f.kind = 'misterio' AND f.resolved_by IS NULL ORDER BY f.sim_time DESC LIMIT 3")
        if mys:
            self.section("Mistérios em aberto", icon_name="mountain")
            for f in mys:
                self.pg.add(self.creation_card(s, dict(f), compact=True))

    # ---- Simulação ----------------------------------------------------------------------------------------
    def page_simulacao(self, s) -> None:
        from ...services import local_ai
        c = s.clock()
        self.head("Simulação", "Os bastidores da comunidade: relógio, ritmo, população, IA e fila. Nada disso precisa "
                  "ser entendido para usar a comunidade.", "gauge")
        top = Card("hero", margins=(18, 14, 18, 14), spacing=8)
        r = QHBoxLayout()
        col = QVBoxLayout()
        col.addWidget(label("RELÓGIO DA COMUNIDADE", "section"))
        col.addWidget(label(when(c["sim_time"]), "display"))
        col.addWidget(label("pausada" if c["paused"] else "ativa", "muted"))
        r.addLayout(col, 1)
        btns = QVBoxLayout()
        adv = QHBoxLayout()
        for text, h in (("+1 h", 1), ("+6 h", 6), ("+1 dia", 24), ("+3 dias", 72), ("+1 semana", 168)):
            b = pbutton(text, "ghost", None, lambda h=h: self.advance(h), env=ENV)
            b.setEnabled(not c["paused"])
            adv.addWidget(b)
        btns.addLayout(adv)
        btns.addWidget(pbutton("Retomar" if c["paused"] else "Pausar tudo", "soft", "play" if c["paused"] else "pause",
                               self.toggle_pause, env=ENV), 0, Qt.AlignmentFlag.AlignRight)
        r.addLayout(btns)
        top.lay.addLayout(r)
        rhythm = sim.setting(s, "ritmo")
        seg = Segmented([("real", "Tempo real"), ("manual", "Só quando eu avançar"),
                         ("natural", "Rápido (1 h/min)"), ("acelerado", "Muito rápido (6 h/min)")], rhythm)
        seg.changed.connect(lambda k: (s.set_meta("ritmo", k), self._stamp_now(s), self._update_rhythm(),
                                       self.refresh(keep_scroll=True)))
        top.lay.addWidget(seg)
        top.lay.addWidget(label({
            "real": "Tempo real: a comunidade anda junto com o relógio de verdade, em qualquer tela do NÓRIA. Com o "
                    "programa fechado nada roda escondido no computador: ao abrir, ela alcança o tempo que passou "
                    "(dias fora viram dias de leitura e conversa). Pausar congela tudo; o tempo pausado não conta.",
            "manual": "O tempo só anda quando você clica em Avançar.",
            "natural": "Rápido: 1 hora da comunidade por minuto, só com a comunidade aberta na tela.",
            "acelerado": "Muito rápido: 6 horas da comunidade por minuto, só com a comunidade aberta na tela."}.get(
                rhythm, ""), "hint", wrap=True))
        self.pg.add(top)
        total = s.val("SELECT COUNT(*) FROM readers", (), 0)
        active7 = s.val("SELECT COUNT(DISTINCT reader_uid) FROM activity_log WHERE reader_uid IS NOT NULL AND sim_time "
                        "> ?", (self.now() - 7 * 86400,), 0)
        reading = s.val("SELECT COUNT(DISTINCT reader_uid) FROM reader_progress WHERE status = 'lendo'", (), 0)
        generated = s.val("SELECT (SELECT COUNT(*) FROM comments WHERE generator = 'modelo') + (SELECT COUNT(*) FROM "
                          "posts WHERE generator = 'modelo') + (SELECT COUNT(*) FROM fan_works)", (), 0)
        stats = QHBoxLayout()
        for v, t, i in ((total, "perfis cadastrados", "users"), (active7, "ativos (7 dias)", "activity"),
                        (reading, "lendo agora", "book-open"), (generated, "textos gerados", "feather")):
            stats.addWidget(StatTile(f"{v:,}".replace(",", "."), t, i, ENV), 1)
        self.pg.add_layout(stats)
        self.note("Cadastrados não são leitores ativos; ativos não são textos escritos. Cada número é contado à parte.")
        tiers = {r_[0]: r_[1] for r_ in s.q("SELECT tier, COUNT(*) FROM readers GROUP BY tier")}
        grow = Card("social", margins=(14, 12, 14, 12), spacing=6)
        grow.lay.addWidget(label("POPULAÇÃO E CRESCIMENTO", "section"))
        grow.lay.addWidget(label(" · ".join(f"{popm.TIER_LABELS[k]}: {tiers.get(k, 0)}" for k in ("A", "B", "C", "S")),
                                 "small", wrap=True))
        days = s.q("SELECT CAST(joined_sim / 86400 AS INTEGER) AS d, COUNT(*) FROM readers GROUP BY d ORDER BY d")
        if len(days) > 1:
            grow.lay.addWidget(label(f"Entradas em {len(days)} dias diferentes da simulação.", "small"))
        grow.lay.addWidget(pbutton("Mudar a população", "link", None, lambda: self.go("config"), env=ENV), 0,
                           Qt.AlignmentFlag.AlignLeft)
        self.pg.add(grow)
        ai = Card("social", margins=(14, 12, 14, 12), spacing=6)
        ai.lay.addWidget(label("INTELIGÊNCIA ARTIFICIAL LOCAL", "section"))
        on = sim.setting(s, "ia_ativa") == "1"
        st = local_ai.load_state() if hasattr(local_ai, "load_state") else {}
        state = ("Ligada agora" if local_ai.running() else "Pronta (liga sozinha quando precisar)") if \
            local_ai.ready() else ("Servidor próprio configurado" if s.meta("ia_url") else "Não instalada")
        ai.lay.addWidget(label(f"{state} · escrita dos leitores {'ativada' if on else 'desativada'}", "body"))
        if st.get("model"):
            ai.lay.addWidget(label(f"Modelo: {Path(st['model']).name}", "small"))
        jobs = {r_[0]: r_[1] for r_ in s.q("SELECT status, COUNT(*) FROM generation_jobs GROUP BY status")}
        ai.lay.addWidget(label(f"Fila: {jobs.get('pendente', 0)} pendentes · {jobs.get('concluido', 0)} concluídos · "
                               f"{jobs.get('falhou', 0)} recusados ou com falha", "small"))
        row = QHBoxLayout()
        b = pbutton("Parar" if self.worker else f"Gerar textos agora ({jobs.get('pendente', 0)})", "primary", "feather",
                    self.toggle_generation, env=ENV)
        b.setEnabled(bool(self.worker) or (jobs.get("pendente", 0) > 0 and not c["paused"]))
        row.addWidget(b)
        row.addWidget(pbutton("Cancelar a fila", "ghost", "x", self._cancel_jobs, env=ENV))
        row.addWidget(pbutton("IA local…", "ghost", "cpu", self._open_local_ai, env=ENV))
        row.addStretch(1)
        ai.lay.addLayout(row)
        self.pg.add(ai)
        res = Card("social", margins=(14, 12, 14, 12), spacing=4)
        res.lay.addWidget(label("CONSUMO DE RECURSOS", "section"))
        try:
            db_mb = Path(s.path).stat().st_size / 1e6
        except OSError:
            db_mb = 0
        res.lay.addWidget(label(f"Banco da comunidade: {db_mb:.1f} MB · {s.path}", "small", wrap=True))
        if st.get("model") and Path(st["model"]).exists():
            res.lay.addWidget(label(f"Modelo no disco: {Path(st['model']).stat().st_size / 1e9:.1f} GB · usa cerca de "
                                    "7 GB de memória enquanto ligado; desliga sozinho após 10 min parado.", "small",
                                    wrap=True))
        rss = _server_rss_mb()
        if rss:
            res.lay.addWidget(label(f"Memória do servidor da IA agora: {rss:.0f} MB", "small"))
        self.pg.add(res)
        self.section("Histórico de atividade", "Cada avanço de tempo e o que ele produziu.", icon_name="history")
        for a in s.q("SELECT * FROM activity_log WHERE kind = 'avanco' ORDER BY sim_time DESC LIMIT 12"):
            self.pg.add(ClickRow("fast-forward", when(a["sim_time"]), a["detail"], None, ENV))


def _server_rss_mb() -> float:
    try:
        from ...services import local_ai
        proc = getattr(local_ai, "_proc", None)
        pid = proc.pid if proc is not None and proc.poll() is None else None
        if not pid:
            return 0.0
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    except Exception:  # noqa: BLE001
        return 0.0
    return 0.0


__all__ = ["PeopleMixin", "shutil"]


class CultureMoreMixin:
    """Fanarts e rankings."""

    def page_fanarts(self, s) -> None:
        self.head("Fanarts", "Ilustrações desenhadas por regras a partir dos elementos que cada leitor tirou de um "
                  "trecho. Não usam imagens de fora e não são canônicas.", "palette")
        rows = s.q("SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = f.reader_uid "
                   "WHERE f.kind = 'fanart' AND f.status = 'visivel'" + self.work_filter_sql("f.work_uid")[0] +
                   " ORDER BY f.sim_time DESC LIMIT ?", self.work_filter_sql("f.work_uid")[1] + [self.limit])
        if not rows:
            self.empty("palette", "Nenhuma fanart ainda", "Surgem de leitores com esse perfil (com a IA local ligada), "
                       "ou num concurso de fanarts em Eventos.")
            return
        host = QWidget()
        flow = FlowLayout(host, spacing=12)
        for f in rows:
            c = self.creation_card(s, dict(f), compact=True)
            c.setFixedWidth(372)
            flow.addWidget(c)
        self.pg.add(host)
        self.more_button(len(rows))

    def page_rankings(self, s) -> None:
        from ...community import events as evm
        self.pg.set_max_width(980)
        cat = self.filters.get("ranking", "capitulos")
        per = self.filters.get("ranking_periodo", "tudo")
        self.head("Rankings", "Calculados dos registros, por período. As setas comparam com o dia anterior da "
                  "simulação.", "medal")
        seg = Segmented(list(evm.RANKINGS.items()), cat)
        seg.changed.connect(lambda k: (self.filters.__setitem__("ranking", k), self.refresh(keep_scroll=True)))
        self.pg.add(seg)
        seg2 = Segmented(list(evm.PERIODS.items()), per)
        seg2.changed.connect(lambda k: (self.filters.__setitem__("ranking_periodo", k),
                                        self.refresh(keep_scroll=True)))
        self.pg.add(seg2)
        rows = evm.ranking(s, cat, per, self.current_work())
        mv = evm.movements(s, cat, rows) if per == "tudo" and not self.current_work() else {}
        if not rows:
            self.empty("medal", "Nada para classificar neste período", "Avance o tempo para os leitores lerem, "
                       "apoiarem, assinarem e curtirem.")
            return
        for r in rows:
            card = Card("social", clickable=r["go"] is not None, margins=(14, 8, 14, 8), spacing=0)
            if r["go"]:
                card.clicked.connect(lambda g=r["go"]: self.go(g[0], g[1]) if g[1] else self.go(g[0]))
            row = QHBoxLayout()
            row.setSpacing(12)
            num = label(str(r["rank"]), "stat")
            num.setFixedWidth(42)
            row.addWidget(num)
            m = mv.get(r["uid"])
            if m:
                row.addWidget(chip(m, "success" if m.startswith("▲") or m == "novo" else
                                   ("danger" if m.startswith("▼") else "neutral")))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(r["label"], "title", wrap=True))
            col.addWidget(label(r["detail"], "small"))
            row.addLayout(col, 1)
            unit = "%" if cat == "powerscaling" else ""
            row.addWidget(label(f"{r['value']:g}{unit}", "h3"))
            card.lay.addLayout(row)
            self.pg.add(card)
        if cat == "powerscaling":
            self.note("Power Scaling: porcentagem média de votos de cada personagem nos confrontos. Opinião dos "
                      "leitores, não fato da história.")
