"""Páginas da comunidade montadas com componentes (cartões, avatares, barras), não com tabelas de formulário.

Cada página é um método ``page_<chave>(store)`` que preenche ``self.pg`` (uma coluna rolável). Números vêm sempre
dos registros; estados vazios explicam com honestidade por que estão vazios.
"""
from __future__ import annotations

import json
import math
from typing import Any, Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ...community import culture, forum, interviews as iv, petitions as pet
from ...community import simulation as sim, theories as th
from ..kit import (Avatar, Bars, Card, ClickRow, Cover, EmptyState, FlowLayout, Meter, SectionHeader, Segmented,
                   action, chip, label, pbutton, seed_of)
from .common import (ENV, PostCard, ago, author_profile, avatar_for, body_label, creation_tag, evidence_of, ic,
                     person, stance_meter_text)

WEEK = 7 * 86400


class PagesMixin:
    # ---- peças de página ------------------------------------------------------------------------------
    def head(self, title: str, subtitle: str = "", icon_name: str = "", actions: list | None = None,
             fav: str | None = None) -> None:
        row = QHBoxLayout()
        row.setSpacing(12)
        if icon_name:
            box = QLabel()
            box.setFixedSize(44, 44)
            box.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box.setPixmap(ic(icon_name, "accent").pixmap(QSize(22, 22)))
            pal = self._pal()
            box.setStyleSheet(f"background: {pal['accent_soft']}; border-radius: 12px;")
            row.addWidget(box, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(title, "h1", wrap=True))
        if subtitle:
            col.addWidget(label(subtitle, "muted", wrap=True))
        row.addLayout(col, 1)
        key = fav or self.page
        from .shell import AREA
        if key in AREA:
            favs = self.ws.config.get("comunidade_favoritos", [])
            star = action("", "star", lambda k=key, on=key not in favs: self.set_favorite(k, on),
                          "Remover dos favoritos" if key in favs else "Favoritar esta área", ENV,
                          checked=key in favs)
            row.addWidget(star, 0, Qt.AlignmentFlag.AlignTop)
        for a in actions or []:
            text, kind, icon_name2, slot = a
            row.addWidget(pbutton(text, kind, icon_name2, slot, env=ENV), 0, Qt.AlignmentFlag.AlignTop)
        self.pg.add_layout(row)

    def _pal(self) -> dict:
        from ..theme import theme
        return theme.env(ENV)

    def empty(self, icon_name: str, title: str, text: str = "", action_label: str = "", slot: Callable | None = None):
        card = Card("social", margins=(10, 6, 10, 6))
        card.lay.addWidget(EmptyState(icon_name, title, text, action_label, slot, env=ENV))
        self.pg.add(card)

    def section(self, title: str, subtitle: str = "", action_label: str = "", slot: Callable | None = None,
                icon_name: str = "") -> None:
        self.pg.add(SectionHeader(title, subtitle, action_label, slot, icon_name, ENV))

    def note(self, text: str) -> None:
        self.pg.add(label(text, "hint", wrap=True))

    def P(self, kind: str, reader_uid: str | None, handle=None, name=None, seed=None) -> dict:  # noqa: N802
        return person(self.store, kind, reader_uid, handle, name, seed)

    def now(self) -> float:
        return float(self.store.sim_time())

    def ago(self, t) -> str:
        return ago(t, self.now())

    def work_filter_sql(self, col: str = "work_uid") -> tuple[str, list]:
        w = self.current_work()
        return (f" AND {col} = ?", [w]) if w else ("", [])

    def wide(self) -> bool:
        return self.width() - (self.nav.width() if self.nav.isVisible() else 0) > 1060

    def two_columns(self, rail: bool = True):
        """Coluna principal + coluna lateral (só em telas largas). Devolve (principal, lateral|None)."""
        host = QWidget()
        lay = QHBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)
        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(12)
        lay.addWidget(main, 1)
        side = None
        self._built_wide = self.wide()
        if rail and self._built_wide:
            side = QWidget()
            side.setFixedWidth(290)
            sl = QVBoxLayout(side)
            sl.setContentsMargins(0, 0, 0, 0)
            sl.setSpacing(12)
            lay.addWidget(side, 0)
        self.pg.add(host)
        return ml, (side.layout() if side else None)

    # ---- notificações ----------------------------------------------------------------------------------
    NOTIF_KINDS = {"respostas": "Respostas a você", "mencoes": "Menções", "topicos": "Novos tópicos",
                   "entrevistas": "Entrevistas", "peticoes": "Petições", "seguidas": "Discussões que você segue",
                   "teorias": "Novas teorias", "grupos": "Fã-clubes", "eventos": "Eventos e premiações",
                   "processamento": "Processamento concluído"}

    def notif_prefs(self, s) -> dict[str, bool]:
        try:
            raw = json.loads(s.meta("notif_prefs", "{}") or "{}")
        except ValueError:
            raw = {}
        return {k: bool(raw.get(k, True)) for k in self.NOTIF_KINDS}

    def notifications(self, s, since: float | None = None, limit: int = 80) -> list[dict[str, Any]]:
        since = float(s.meta("notif_visto", "0") or 0) if since is None else since
        prefs = self.notif_prefs(s)
        me = author_profile(s)
        out: list[dict[str, Any]] = []
        if prefs["respostas"]:
            for c in s.q("SELECT c.*, r.handle FROM comments c JOIN comments pa ON pa.uid = c.parent_uid LEFT JOIN "
                         "readers r ON r.uid = c.reader_uid WHERE pa.author_kind = 'autor' AND c.author_kind = 'leitor' "
                         "AND c.status = 'visivel' AND c.sim_time > ? ORDER BY c.sim_time DESC LIMIT 30", (since,)):
                out.append({"kind": "respostas", "icon": "reply", "t": c["sim_time"], "who": c["reader_uid"],
                            "text": f"@{c['handle']} respondeu ao seu comentário: “{c['body'][:110]}”",
                            "go": ("leitura", f"{c['publication_uid']}|{c['version_uid']}"), "blk": c["anchor_block"]})
            for p in s.q("SELECT p.*, r.handle, t.title FROM posts p JOIN threads t ON t.uid = p.thread_uid LEFT JOIN "
                         "readers r ON r.uid = p.reader_uid WHERE p.author_kind = 'leitor' AND p.sim_time > ? AND "
                         "(t.author_kind = 'autor' OR EXISTS (SELECT 1 FROM posts a WHERE a.thread_uid = t.uid AND "
                         "a.author_kind = 'autor')) ORDER BY p.sim_time DESC LIMIT 30", (since,)):
                out.append({"kind": "respostas", "icon": "message-circle", "t": p["sim_time"], "who": p["reader_uid"],
                            "text": f"@{p['handle']} respondeu em “{p['title']}”: “{p['body'][:100]}”",
                            "go": ("topico", p["thread_uid"])})
        if prefs["mencoes"]:
            tag = f"@{me['handle']}"
            for p in s.q("SELECT p.*, r.handle FROM posts p LEFT JOIN readers r ON r.uid = p.reader_uid WHERE "
                         "p.author_kind = 'leitor' AND p.sim_time > ? AND p.body LIKE ? LIMIT 20", (since, f"%{tag}%")):
                out.append({"kind": "mencoes", "icon": "at-sign", "t": p["sim_time"], "who": p["reader_uid"],
                            "text": f"@{p['handle']} mencionou você", "go": ("topico", p["thread_uid"])})
        if prefs["topicos"]:
            for t in s.q("SELECT t.*, r.handle FROM threads t LEFT JOIN readers r ON r.uid = t.reader_uid WHERE "
                         "t.author_kind = 'leitor' AND t.created_sim > ? ORDER BY t.created_sim DESC LIMIT 20", (since,)):
                out.append({"kind": "topicos", "icon": "message-square", "t": t["created_sim"], "who": t["reader_uid"],
                            "text": f"@{t['handle']} abriu o tópico “{t['title']}”", "go": ("topico", t["uid"])})
        if prefs["entrevistas"]:
            for q in s.q("SELECT q.*, r.handle FROM interview_questions q JOIN readers r ON r.uid = q.reader_uid "
                         "WHERE q.sim_time > ? ORDER BY q.sim_time DESC LIMIT 20", (since,)):
                out.append({"kind": "entrevistas", "icon": "mic", "t": q["sim_time"], "who": q["reader_uid"],
                            "text": f"@{q['handle']} mandou uma pergunta: “{q['text'][:100]}”",
                            "go": ("entrevista", q["interview_uid"])})
        if prefs["peticoes"]:
            for a in s.q("SELECT * FROM activity_log WHERE kind IN ('peticao', 'meta_atingida') AND sim_time > ? "
                         "ORDER BY sim_time DESC LIMIT 20", (since,)):
                h = s.val("SELECT handle FROM readers WHERE uid = ?", (a["reader_uid"],), "") if a["reader_uid"] else ""
                txt = (f"@{h} criou a petição “{a['detail']}”" if a["kind"] == "peticao" else
                       "Uma petição atingiu a meta (isso não obriga nada)")
                out.append({"kind": "peticoes", "icon": "flag", "t": a["sim_time"], "who": a["reader_uid"], "text": txt,
                            "go": ("peticao", a["target_uid"])})
        if prefs["seguidas"]:
            fol = self.followed_threads()
            if fol:
                marks = ",".join("?" * len(fol))
                for p in s.q(f"SELECT p.*, r.handle, t.title FROM posts p JOIN threads t ON t.uid = p.thread_uid LEFT "
                             f"JOIN readers r ON r.uid = p.reader_uid WHERE p.thread_uid IN ({marks}) AND "
                             f"p.author_kind = 'leitor' AND p.sim_time > ? ORDER BY p.sim_time DESC LIMIT 30",
                             list(fol) + [since]):
                    out.append({"kind": "seguidas", "icon": "bookmark", "t": p["sim_time"], "who": p["reader_uid"],
                                "text": f"Nova mensagem em “{p['title']}” (@{p['handle']})",
                                "go": ("topico", p["thread_uid"])})
        if prefs["teorias"]:
            for t in s.q("SELECT t.*, r.handle FROM theories t LEFT JOIN readers r ON r.uid = t.creator_uid WHERE "
                         "t.created_sim > ? ORDER BY t.created_sim DESC LIMIT 20", (since,)):
                out.append({"kind": "teorias", "icon": "lightbulb", "t": t["created_sim"], "who": t["creator_uid"],
                            "text": f"@{t['handle']} propôs a teoria “{t['title']}”", "go": ("teoria", t["uid"])})
        if prefs["grupos"]:
            for a in s.q("SELECT * FROM activity_log WHERE kind = 'grupo' AND sim_time > ? ORDER BY sim_time DESC "
                         "LIMIT 10", (since,)):
                out.append({"kind": "grupos", "icon": "heart-handshake", "t": a["sim_time"], "who": a["reader_uid"],
                            "text": f"Novo fã-clube: {a['detail']}", "go": ("grupos", None)})
        if prefs["eventos"]:
            texts = {"evento_comecou": ("calendar-days", "Começou o evento “{d}”", "evento"),
                     "evento_encerrou": ("calendar-days", "Terminou o evento “{d}”", "evento"),
                     "premiacao_resultado": ("trophy", "Saiu o resultado: {d}", "premiacao")}
            for a in s.q("SELECT * FROM activity_log WHERE kind IN ('evento_comecou', 'evento_encerrou', "
                         "'premiacao_resultado') AND sim_time > ? ORDER BY sim_time DESC LIMIT 20", (since,)):
                icon_name, tpl, page = texts[a["kind"]]
                out.append({"kind": "eventos", "icon": icon_name, "t": a["sim_time"], "who": None,
                            "text": tpl.format(d=a["detail"]), "go": (page, a["target_uid"])})
        if prefs["processamento"]:
            for kind, text in self.session_notes[-5:]:
                out.append({"kind": "processamento", "icon": "feather", "t": self.now(), "who": None,
                            "text": f"Geração concluída: {text}", "go": ("simulacao", None)})
        out.sort(key=lambda n: -float(n["t"] or 0))
        return out[:limit]

    def notification_count(self, s) -> int:
        if s.meta("notif_silencio", "0") == "1":
            return 0
        try:
            return len(self.notifications(s))
        except Exception:  # noqa: BLE001
            return 0

    # ---- Início: feed social -----------------------------------------------------------------------------
    FEED_FILTERS = [("tudo", "Tudo"), ("leituras", "Leituras"), ("conversas", "Conversas"), ("teorias", "Teorias"),
                    ("peticoes", "Petições"), ("cultura", "Cultura")]

    def page_inicio(self, s) -> None:
        c = s.counts()
        if not c["readers"]:
            self.head("Comunidade", "Uma plataforma literária em torno dos seus universos — simulada e offline.",
                      "house")
            self.empty("users", "Ainda não há leitores", "Cadastre a população em Configurações (por exemplo, 300 "
                       "perfis para começar). Nada aparece aqui até existir atividade de verdade.",
                       "Cadastrar leitores", lambda: self.go("config"))
            return
        if not c["publications"]:
            self.head("Comunidade", "Leitores cadastrados, esperando a primeira publicação.", "house")
            self.empty("book-open", "Nenhuma edição publicada chegou aqui", "Publique um capítulo pelo botão "
                       "“Publicar” do editor e avance o tempo: os leitores descobrem, leem e reagem.",
                       "Voltar à Escrivaninha", lambda: self.ws.open(("desk",)))
            return
        self.pg.set_max_width(1180)
        self.head("Início", "O que está acontecendo nos seus universos.", "house")
        filt = self.filters.get("feed", "tudo")
        order = self.filters.get("feed_ordem", "recentes")
        bar = QHBoxLayout()
        seg = Segmented(self.FEED_FILTERS, filt)
        seg.changed.connect(lambda k: (self.filters.__setitem__("feed", k), self.refresh()))
        bar.addWidget(seg, 1)
        seg2 = Segmented([("recentes", "Recentes"), ("relevantes", "Relevantes")], order)
        seg2.changed.connect(lambda k: (self.filters.__setitem__("feed_ordem", k), self.refresh()))
        bar.addWidget(seg2)
        self.pg.add_layout(bar)
        main, side = self.two_columns()
        items = self.feed_items(s, filt)
        if order == "relevantes":
            now = self.now()
            items.sort(key=lambda it: -(it["score"] + 6 * math.exp(-(now - float(it["t"] or 0)) / 86400 / 2)))
        else:
            items.sort(key=lambda it: -float(it["t"] or 0))
        shown = items[: self.limit]
        if not shown:
            main.addWidget(EmptyState("sparkles", "Nada por aqui ainda", "Avance o tempo para os leitores lerem e "
                                      "reagirem. Com a IA local ligada, eles também escrevem.", env=ENV))
        for it in shown:
            main.addWidget(it["make"]())
        if len(items) > self.limit:
            b = pbutton("Carregar mais", "ghost", None, lambda: self.link("mais:"), env=ENV)
            main.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        main.addStretch(1)
        if side is not None:
            self.rail(s, side)

    def rail(self, s, side) -> None:
        box = Card("social", margins=(14, 12, 14, 12), spacing=6)
        box.lay.addWidget(label("SUA COMUNIDADE", "section"))
        total = s.val("SELECT COUNT(*) FROM readers", (), 0)
        active = s.val("SELECT COUNT(DISTINCT reader_uid) FROM activity_log WHERE reader_uid IS NOT NULL AND "
                       "sim_time > ?", (self.now() - WEEK,), 0)
        gen_n = s.val("SELECT (SELECT COUNT(*) FROM comments WHERE generator = 'modelo') + (SELECT COUNT(*) FROM "
                      "posts WHERE generator = 'modelo')", (), 0)
        done = s.val("SELECT COUNT(*) FROM reader_progress WHERE status = 'concluido'", (), 0)
        for v, t in ((total, "perfis cadastrados"), (active, "ativos nos últimos 7 dias"),
                     (done, "leituras concluídas"), (gen_n, "textos escritos pela IA local")):
            r = QHBoxLayout()
            r.addWidget(label(f"{v:,}".replace(",", "."), "title"))
            r.addWidget(label(t, "small"), 1)
            box.lay.addLayout(r)
        box.lay.addWidget(label("Números contados nos registros. Perfis cadastrados não são leitores ativos.",
                                "hint", wrap=True))
        side.addWidget(box)
        hot = s.q("SELECT t.uid, t.title, COUNT(p.uid) AS n FROM threads t JOIN posts p ON p.thread_uid = t.uid WHERE "
                  "p.sim_time > ? AND p.status = 'visivel' GROUP BY t.uid ORDER BY n DESC LIMIT 4",
                  (self.now() - WEEK,))
        if hot:
            box2 = Card("social", margins=(14, 12, 14, 12), spacing=2)
            box2.lay.addWidget(label("EM ALTA NO FÓRUM", "section"))
            for h in hot:
                box2.lay.addWidget(ClickRow("message-square", h["title"], f"{h['n']} mensagens na semana",
                                            lambda u=h["uid"]: self.go("topico", u), ENV))
            side.addWidget(box2)
        pend = self.pending_for_author(s)
        if pend:
            box3 = Card("accent", margins=(14, 12, 14, 12), spacing=4)
            box3.lay.addWidget(label("ESPERANDO VOCÊ", "section"))
            for text, target in pend[:4]:
                box3.lay.addWidget(ClickRow("circle-dot", text, "", lambda t=target: self.go(*t), ENV))
            side.addWidget(box3)
        side.addStretch(1)

    def feed_items(self, s, filt: str) -> list[dict[str, Any]]:
        lim = self.limit + 10
        wsql, wp = self.work_filter_sql("p.work_uid")
        items: list[dict[str, Any]] = []
        me = author_profile(s)

        def add(t, score, make, group):
            if filt in ("tudo", group):
                items.append({"t": t, "score": score, "make": make})
        # publicações (cânone)
        for p in s.q("SELECT p.*, w.title AS wtitle FROM publications p JOIN works_public w ON w.uid = p.work_uid "
                     "WHERE p.status = 'publicada'" + wsql + " ORDER BY p.first_sim DESC LIMIT ?", wp + [lim]):
            def mk(p=p):
                first = s.blocks(p["current_version"])
                ex = next((b["text"] for b in first if b["kind"] == "p"), "")
                st = sim.reader_stats(s, p["uid"])
                return PostCard(self, me, when_text=self.ago(p["first_sim"]), title=p["title"],
                                body=p["author_note"] or ex, limit=260, category=f"Publicado · {p['wtitle']}",
                                tone="info", voice="canone", on_open=lambda u=p["uid"]: self.go("leitura", u),
                                kicker="", extra_actions=[action(f"{st['concluiram']} leram", "book-open",
                                                                 lambda u=p["uid"]: self.go("leitura", u), "", ENV)])
            add(p["first_sim"], 8, mk, "leituras")
        # comentários dos leitores (com curtidas e respostas)
        wsql2, wp2 = self.work_filter_sql("pb.work_uid")
        for c in s.q("SELECT c.*, r.handle, r.name, r.avatar, pb.title AS ptitle, (SELECT COUNT(*) FROM reactions x "
                     "WHERE x.target_uid = c.uid AND x.kind = 'curtir') AS likes, (SELECT COUNT(*) FROM comments y "
                     "WHERE y.parent_uid = c.uid AND y.status = 'visivel') AS replies FROM comments c JOIN publications "
                     "pb ON pb.uid = c.publication_uid LEFT JOIN readers r ON r.uid = c.reader_uid WHERE c.status = "
                     "'visivel' AND c.parent_uid IS NULL" + wsql2 + " ORDER BY c.sim_time DESC LIMIT ?", wp2 + [lim]):
            def mk(c=c):
                return PostCard(self, self.P(c["author_kind"], c["reader_uid"], c["handle"], c["name"], c["avatar"]),
                                when_text=self.ago(c["sim_time"]), body=c["body"], limit=420,
                                quote=c["anchor_excerpt"] or "", category=f"Comentário · {c['ptitle']}",
                                generated=c["generator"] == "modelo", target_uid=c["uid"], replies=c["replies"],
                                voice="opiniao", on_open=lambda c=c: self.open_comment(c))
            add(c["sim_time"], c["likes"] * 2 + c["replies"] * 3, mk, "leituras")
        # tópicos do fórum
        wsql3, wp3 = self.work_filter_sql("t.work_uid")
        for t in s.q("SELECT t.*, r.handle, r.name, r.avatar, (SELECT COUNT(*) FROM posts x WHERE x.thread_uid = t.uid "
                     "AND x.status = 'visivel') AS n FROM threads t LEFT JOIN readers r ON r.uid = t.reader_uid WHERE "
                     "t.status != 'arquivado' AND t.origin_kind NOT IN ('peticao', 'entrevista')" + wsql3 +
                     " ORDER BY t.last_sim DESC LIMIT ?", wp3 + [lim]):
            def mk(t=t):
                return PostCard(self, self.P(t["author_kind"], t["reader_uid"], t["handle"], t["name"], t["avatar"]),
                                when_text=self.ago(t["last_sim"]), title=t["title"], body=t["body"], limit=240,
                                category=forum.CATEGORIES.get(t["category"], "Fórum"), tone="neutral",
                                replies=t["n"], voice="opiniao", on_open=lambda u=t["uid"]: self.go("topico", u))
            add(t["last_sim"], t["n"] * 2, mk, "conversas")
        # teorias
        for t in s.q("SELECT uid, created_sim FROM theories WHERE 1 = 1" + self.work_filter_sql()[0] +
                     " ORDER BY created_sim DESC LIMIT ?", self.work_filter_sql()[1] + [lim]):
            def mk(uid=t["uid"]):
                return self.theory_card(s, th.get(s, uid))
            add(t["created_sim"], sum(th.current_stances(s, t["uid"]).values()), mk, "teorias")
        # petições
        for p in s.q("SELECT uid, created_sim FROM petitions WHERE status != 'rascunho'" + self.work_filter_sql()[0] +
                     " ORDER BY created_sim DESC LIMIT ?", self.work_filter_sql()[1] + [lim]):
            def mk(uid=p["uid"]):
                return self.petition_card(s, pet.get(s, uid))
            add(p["created_sim"], pet.count(s, p["uid"]) / 2, mk, "peticoes")
        # debates
        for d in s.q("SELECT uid, created_sim FROM debates WHERE 1 = 1" + self.work_filter_sql()[0] +
                     " ORDER BY created_sim DESC LIMIT ?", self.work_filter_sql()[1] + [lim]):
            def mk(uid=d["uid"]):
                return self.debate_card(s, culture.debate(s, uid))
            add(d["created_sim"], 4, mk, "conversas")
        # criações
        for f in s.q("SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = "
                     "f.reader_uid WHERE f.status = 'visivel'" + self.work_filter_sql("f.work_uid")[0] +
                     " ORDER BY f.sim_time DESC LIMIT ?", self.work_filter_sql("f.work_uid")[1] + [lim]):
            def mk(f=dict(f)):
                return self.creation_card(s, f, compact=True)
            add(f["sim_time"], culture.likes(s, f["uid"])[0] * 2 + 2, mk, "cultura")
        # fã-clubes, enquetes e entrevistas
        for g in s.q("SELECT * FROM groups ORDER BY created_sim DESC LIMIT 10"):
            def mk(g=dict(g)):
                return self.group_card(s, g)
            add(g["created_sim"], 3, mk, "conversas")
        for p in s.q("SELECT uid, created_sim FROM polls ORDER BY created_sim DESC LIMIT 10"):
            def mk(uid=p["uid"]):
                return self.poll_card(s, th.poll_results(s, uid))
            add(p["created_sim"], 3, mk, "conversas")
        for e in s.q("SELECT uid, created_sim, title FROM interviews ORDER BY created_sim DESC LIMIT 10"):
            def mk(e=dict(e)):
                return PostCard(self, me, when_text=self.ago(e["created_sim"]), title=e["title"],
                                body="Leitores que leram podem mandar perguntas. As respostas só aparecem quando você "
                                     "publicar.", category="Entrevista", tone="accent", voice="declaracao",
                                on_open=lambda u=e["uid"]: self.go("entrevista", u))
            add(e["created_sim"], 3, mk, "conversas")
        # eventos e premiações
        from ...community import events as evm
        for e in s.q("SELECT uid, start_sim FROM events WHERE status != 'cancelado' ORDER BY start_sim DESC LIMIT 10"):
            def mk(uid=e["uid"]):
                return self.event_card(s, evm.event(s, uid))
            add(e["start_sim"], 4, mk, "conversas")
        for a in s.q("SELECT uid, created_sim FROM awards ORDER BY created_sim DESC LIMIT 6"):
            def mk(uid=a["uid"]):
                return self.award_card(s, evm.award(s, uid))
            add(a["created_sim"], 5, mk, "cultura")
        # indicações entre leitores
        for r in s.q("SELECT rc.*, a.handle AS ha, b.handle AS hb, w.title FROM recommendations rc JOIN readers a ON "
                     "a.uid = rc.from_uid JOIN readers b ON b.uid = rc.to_uid JOIN works_public w ON w.uid = rc.work_uid "
                     "WHERE rc.outcome = 'aceitou' ORDER BY rc.sim_time DESC LIMIT 6"):
            def mk(r=dict(r)):
                return PostCard(self, self.P("leitor", r["from_uid"]), when_text=self.ago(r["sim_time"]),
                                body=f"Indicou “{r['title']}” para @{r['hb']}, que começou a acompanhar a obra.",
                                category="Recomendação", tone="success", compact=True,
                                on_open=lambda u=r["to_uid"]: self.go("leitor", u))
            add(r["sim_time"], 1, mk, "leituras")
        return items

    def open_comment(self, c: dict) -> None:
        self.go("leitura", f"{c['publication_uid']}|{c['version_uid']}")
        if c.get("anchor_block"):
            self.open_block(c["anchor_block"])
        else:
            self.open_general()

    # ---- cartões por tipo ---------------------------------------------------------------------------------
    def theory_card(self, s, t: dict, compact: bool = False) -> Card:
        p = self.P(t["creator_kind"], t["creator_uid"])
        frac, txt = stance_meter_text(t["stances"])
        tone = {"confirmada": "success", "refutada": "danger", "aberta": "accent"}.get(t["status"], "neutral")
        known = t["known_versions"][-1]["title"] if t["known_versions"] else ""
        card = PostCard(self, p, when_text=self.ago(t["created_sim"]), title=t["title"], body=t["hypothesis"],
                        limit=320, category=f"Teoria · {th.STATUSES.get(t['status'], '')}", tone=tone,
                        generated=t.get("generator") == "modelo", target_uid=t["uid"], compact=compact,
                        quote=(t["evidence"][0].get("excerpt", "") if t["evidence"] else ""),
                        on_open=lambda u=t["uid"]: self.go("teoria", u))
        card.lay.addWidget(Meter(frac, txt + (f" · escrita até “{known}”" if known else ""), "success", 6))
        return card

    def petition_card(self, s, p: dict) -> Card:
        who = self.P(p["creator_kind"], p["creator_uid"])
        goal = p["goal"] or max(10, p["eligible"])
        tone = {"meta_atingida": "success", "encerrada": "neutral", "arquivada": "neutral"}.get(p["status"], "accent")
        card = PostCard(self, who, when_text=self.ago(p["created_sim"]), title=p["title"], body=p["request"],
                        limit=260, category=f"Petição · {pet.STATUSES.get(p['status'], '')}", tone=tone,
                        on_open=lambda u=p["uid"]: self.go("peticao", u), target_uid=p["uid"],
                        generated=p.get("generator") == "modelo")
        card.lay.addWidget(Meter(p["signatures"] / max(1, goal), f"{p['signatures']} de {goal} assinaturas", "accent",
                                 7))
        if p["author_position"] != "sem_resposta":
            card.lay.addWidget(chip(f"Resposta do autor: {pet.POSITIONS.get(p['author_position'], '')}", "success"))
        return card

    def debate_card(self, s, d: dict) -> Card:
        card = Card("social", clickable=True, margins=(16, 14, 16, 12), spacing=8)
        card.clicked.connect(lambda u=d["uid"]: self.go("debate", u))
        kind = "Power Scaling" if d["kind"] == "confronto" else "Debate"
        top = QHBoxLayout()
        top.addWidget(chip(kind, "warning" if d["kind"] == "confronto" else "info"))
        top.addWidget(label(self.ago(d["created_sim"]), "small"))
        top.addStretch(1)
        top.addWidget(chip("Aberto" if d["status"] == "aberto" else "Encerrado", "neutral"))
        card.lay.addLayout(top)
        card.lay.addWidget(label(d["question"], "title", wrap=True))
        vs = QHBoxLayout()
        vs.setSpacing(10)
        for side, name in (("a", d["side_a"]), ("b", d["side_b"])):
            box = Card("tile", margins=(10, 8, 10, 8), spacing=2)
            box.lay.addWidget(label(name, "title", wrap=True))
            n = sum(1 for a in d["arguments"] if a["side"] == side)
            box.lay.addWidget(label(f"{n} argumento(s) · {d['votes'].get(side, 0)} votos", "small"))
            vs.addWidget(box, 1)
            if side == "a":
                vs_lab = label("VS", "h3")
                vs_lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
                vs.addWidget(vs_lab)
        card.lay.addLayout(vs)
        if d["conditions"]:
            card.lay.addWidget(label(f"Condições: {d['conditions']}", "small", wrap=True))
        return card

    def creation_card(self, s, f: dict, compact: bool = False) -> Card:
        p = self.P("leitor", f["reader_uid"], f.get("handle"), f.get("name"), f.get("avatar"))
        tag, tone = creation_tag(f["kind"])
        label_ = culture.CREATION_TYPES.get(f["kind"], {}).get("label", f["kind"])
        body = f["body"]
        if f["kind"] == "resenha" and f.get("rating"):
            body = "★" * int(f["rating"]) + "☆" * (5 - int(f["rating"])) + "\n" + body
        if f["kind"] == "misterio":
            body = f"Nível {f['level'] or '?'} do iceberg · {culture.ICEBERG.get(f['level'] or 4, '')}\n{body}"
        card = PostCard(self, p, when_text=self.ago(f["sim_time"]), title=f["title"], body=body,
                        limit=300 if compact else 0, category=f"{label_} · {tag}", tone=tone, generated=True,
                        target_uid=f["uid"], compact=compact, on_open=lambda u=f["uid"]: self.go("criacao", u),
                        quote=(evidence_of(f)[0]["excerpt"] if evidence_of(f) and f["kind"] in ("meme", "misterio")
                               else ""), body_role="meme" if f["kind"] == "meme" else "body")
        if f["kind"] == "fanart":
            from ..kit import Fanart
            try:
                art = json.loads(f.get("art") or "{}")
            except ValueError:
                art = {}
            if art.get("elements"):
                img = Fanart(seed_of(f["uid"]), art["elements"], art.get("mood", "calmo"), 340 if compact else 520)
                card.lay.insertWidget(card.lay.count() - 1, img)
                card.lay.insertWidget(card.lay.count() - 1, label("Elementos do trecho: " + ", ".join(art["elements"]),
                                                                  "small", wrap=True))
        if f.get("resolved_by"):
            pub_t = (s.publication(f["resolved_by"]) or {}).get("title", "")
            card.lay.addWidget(chip(f"Revelado oficialmente em “{pub_t}”", "success"))
        return card

    def group_card(self, s, g: dict) -> Card:
        card = Card("social", clickable=True, margins=(0, 0, 0, 12), spacing=8)
        card.clicked.connect(lambda u=g["uid"]: self.go("grupo", u))
        banner = QLabel()
        banner.setFixedHeight(54)
        from ..theme import HUES
        h1, h2 = HUES[seed_of(g["uid"]) % len(HUES)], HUES[(seed_of(g["name"]) + 3) % len(HUES)]
        banner.setStyleSheet(f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {h1}, stop:1 {h2}); "
                             f"border-top-left-radius: 14px; border-top-right-radius: 14px;")
        card.lay.addWidget(banner)
        inner = QVBoxLayout()
        inner.setContentsMargins(16, 0, 16, 0)
        inner.setSpacing(4)
        top = QHBoxLayout()
        top.addWidget(Avatar(g["name"], seed_of(g["uid"]), 40))
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(g["name"], "title", wrap=True))
        n = g.get("members") if g.get("members") is not None else s.val(
            "SELECT COUNT(*) FROM group_members WHERE group_uid = ? AND left_sim IS NULL", (g["uid"],), 0)
        founder = s.val("SELECT handle FROM readers WHERE uid = ?", (g["founder_uid"],), "?")
        leaders = [r[0] for r in s.q("SELECT r.handle FROM group_members m JOIN readers r ON r.uid = m.reader_uid WHERE "
                                     "m.group_uid = ? AND m.role = 'lider' AND m.left_sim IS NULL ORDER BY r.handle",
                                     (g["uid"],))]
        col.addWidget(label(f"Fã-clube · {n} membros · fundado por @{founder}" +
                            (f" · líderes: {', '.join('@' + h for h in leaders)}" if leaders else ""), "small",
                            wrap=True))
        top.addLayout(col, 1)
        inner.addLayout(top)
        if g["description"]:
            inner.addWidget(body_label(g["description"]))
        card.lay.addLayout(inner)
        return card

    def poll_card(self, s, p: dict) -> Card:
        card = PostCard(self, author_profile(s), when_text=self.ago(p["created_sim"]), title=p["question"],
                        category=f"Enquete · {p['voters']} votantes", tone="info", voice="opiniao")
        best = max(range(len(p["options"])), key=lambda i: p["options"][i]["n"]) if p["options"] else None
        card.lay.addWidget(Bars([(o["label"], o["n"], o["pct"]) for o in p["options"]], best))
        if p["status"] == "aberta":
            card.lay.addWidget(pbutton("Encerrar enquete", "ghost", "x",
                                       lambda u=p["uid"]: self.action(f"fechar_enquete|{u}"), env=ENV), 0,
                               Qt.AlignmentFlag.AlignLeft)
        else:
            card.lay.addWidget(label("Encerrada. O resultado não obriga decisão nenhuma.", "small"))
        return card

    # ---- Biblioteca e página da obra -----------------------------------------------------------------------
    def page_obras(self, s) -> None:
        self.pg.set_max_width(1180)
        works = [w for w in s.works() if not self.current_work() or w["uid"] == self.current_work()]
        view = self.filters.get("obras_vista", "cartoes")
        self.head("Biblioteca", "Obras publicadas. Entre numa obra e escolha o capítulo.", "library-big")
        if not works:
            self.empty("library-big", "Nenhuma obra publicada ainda", "Publique um capítulo e ele aparece aqui, com "
                       "capa gerada a partir do título (nenhuma imagem privada é usada).")
            return
        seg = Segmented([("cartoes", "Cartões"), ("lista", "Lista")], view)
        seg.changed.connect(lambda k: (self.filters.__setitem__("obras_vista", k), self.refresh()))
        self.pg.add(seg)
        if view == "cartoes":
            host = QWidget()
            flow = FlowLayout(host, spacing=16)
            for w in works:
                pubs = s.publications(w["uid"])
                followers = s.val("SELECT COUNT(*) FROM social_edges WHERE kind = 'segue_obra' AND b_uid = ?",
                                  (w["uid"],), 0)
                card = Card("tile", clickable=True, margins=(14, 14, 14, 14), spacing=6)
                card.setFixedWidth(250)
                card.clicked.connect(lambda u=w["uid"]: self.go("obra", u))
                cov = Cover(w["title"], w.get("project_name", ""), seed_of(w["uid"]), 150)
                cov.clicked.connect(lambda u=w["uid"]: self.go("obra", u))
                card.lay.addWidget(cov, 0, Qt.AlignmentFlag.AlignHCenter)
                card.lay.addWidget(label(w["title"], "title", wrap=True))
                card.lay.addWidget(label(f"{len(pubs)} capítulo(s) · {followers} acompanham", "small"))
                if w["synopsis"]:
                    card.lay.addWidget(body_label(w["synopsis"], "small", 140))
                flow.addWidget(card)
            self.pg.add(host)
        else:
            for w in works:
                pubs = s.publications(w["uid"])
                followers = s.val("SELECT COUNT(*) FROM social_edges WHERE kind = 'segue_obra' AND b_uid = ?",
                                  (w["uid"],), 0)
                self.pg.add(ClickRow("book", w["title"], f"{len(pubs)} capítulo(s) · {followers} acompanham · "
                                     f"{w.get('project_name', '')}", lambda u=w["uid"]: self.go("obra", u), ENV))

    def page_obra(self, s) -> None:
        w = s.one("SELECT w.*, p.name AS project_name FROM works_public w JOIN projects_public p ON p.uid = "
                  "w.project_uid WHERE w.uid = ?", (self.arg,))
        if not w:
            self.empty("book", "Obra não encontrada")
            return
        self.pg.set_max_width(1100)
        hero = Card("hero", margins=(20, 20, 20, 20), spacing=10)
        row = QHBoxLayout()
        row.setSpacing(20)
        row.addWidget(Cover(w["title"], w["project_name"], seed_of(w["uid"]), 150), 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(6)
        col.addWidget(label(w["project_name"].upper(), "section"))
        col.addWidget(label(w["title"], "display", wrap=True))
        me = author_profile(s)
        col.addWidget(label(f"por {me['name'] if me['name'] != 'Você' else 'você'} · obra publicada no NÓRIA",
                            "muted"))
        pubs = s.publications(w["uid"])
        followers = s.val("SELECT COUNT(*) FROM social_edges WHERE kind = 'segue_obra' AND b_uid = ?", (w["uid"],), 0)
        reading = s.val("SELECT COUNT(DISTINCT rp.reader_uid) FROM reader_progress rp JOIN publications p ON p.uid = "
                        "rp.publication_uid WHERE p.work_uid = ?", (w["uid"],), 0)
        chips = QHBoxLayout()
        for t in (f"{len(pubs)} capítulos", f"{followers} acompanham", f"{reading} leitores"):
            chips.addWidget(chip(t, "neutral"))
        chips.addStretch(1)
        col.addLayout(chips)
        if w["synopsis"]:
            col.addWidget(body_label(w["synopsis"]))
        else:
            col.addWidget(label("Sem sinopse pública. (A sinopse privada do projeto nunca é usada aqui.)", "hint",
                                wrap=True))
        btns = QHBoxLayout()
        if pubs:
            btns.addWidget(pbutton("Ler do começo", "primary", "book-open", lambda: self.go("leitura", pubs[0]["uid"]),
                                   env=ENV))
        btns.addWidget(pbutton("Discussões", "ghost", "message-square", lambda: self.go("forum"), env=ENV))
        btns.addStretch(1)
        col.addLayout(btns)
        col.addStretch(1)
        row.addLayout(col, 1)
        hero.lay.addLayout(row)
        self.pg.add(hero)
        main, side = self.two_columns()
        main.addWidget(SectionHeader("Capítulos publicados", "Edições congeladas: o que os leitores conhecem.",
                                     icon_name="list", env=ENV))
        for p in pubs:
            st = sim.reader_stats(s, p["uid"])
            v = s.version(p["current_version"]) or {}
            main.addWidget(ClickRow("file-text", f"{int(p['ordinal'])}. {p['title']}",
                                    f"{v.get('words', 0)} palavras · {st['concluiram']} leram · {st['comentarios']} "
                                    f"comentários · edição {v.get('number', 1)}",
                                    lambda u=p["uid"]: self.go("leitura", u), ENV))
        revs = s.q("SELECT f.*, r.handle, r.name, r.avatar FROM fan_works f LEFT JOIN readers r ON r.uid = f.reader_uid "
                   "WHERE f.work_uid = ? AND f.kind = 'resenha' ORDER BY f.sim_time DESC LIMIT 3", (w["uid"],))
        main.addWidget(SectionHeader("Resenhas", icon_name="star", env=ENV))
        if not revs:
            main.addWidget(label("Nenhuma resenha ainda.", "muted"))
        for r in revs:
            main.addWidget(self.creation_card(s, dict(r), compact=True))
        coms = s.q("SELECT c.*, r.handle, r.name, r.avatar FROM comments c JOIN publications p ON p.uid = "
                   "c.publication_uid LEFT JOIN readers r ON r.uid = c.reader_uid WHERE p.work_uid = ? AND "
                   "c.status = 'visivel' ORDER BY c.sim_time DESC LIMIT 4", (w["uid"],))
        main.addWidget(SectionHeader("Comentários recentes", icon_name="message-circle", env=ENV))
        if not coms:
            main.addWidget(label("Nenhum comentário ainda.", "muted"))
        for c in coms:
            main.addWidget(PostCard(self, self.P(c["author_kind"], c["reader_uid"], c["handle"], c["name"],
                                                 c["avatar"]), when_text=self.ago(c["sim_time"]), body=c["body"],
                                    quote=c["anchor_excerpt"] or "", generated=c["generator"] == "modelo",
                                    compact=True, on_open=lambda c=dict(c): self.open_comment(c)))
        main.addStretch(1)
        target = side if side is not None else main
        threads = forum.threads(s, w["uid"], limit=5)
        box = Card("social", margins=(14, 12, 14, 12), spacing=2)
        box.lay.addWidget(label("DISCUSSÕES", "section"))
        for t in threads:
            box.lay.addWidget(ClickRow("message-square", t["title"], f"{t['n']} mensagens",
                                       lambda u=t["uid"]: self.go("topico", u), ENV))
        if not threads:
            box.lay.addWidget(label("Nenhum tópico ainda.", "small"))
        target.addWidget(box)
        gs = [g for g in iv.groups(s) if g["work_uid"] == w["uid"]]
        if gs:
            box2 = Card("social", margins=(14, 12, 14, 12), spacing=2)
            box2.lay.addWidget(label("FÃ-CLUBES", "section"))
            for g in gs:
                box2.lay.addWidget(ClickRow("heart-handshake", g["name"], f"{g['members']} membros",
                                            lambda u=g["uid"]: self.go("grupo", u), ENV))
            target.addWidget(box2)
        top = s.q("SELECT r.uid, r.handle, r.name, r.avatar, COUNT(c.uid) AS n FROM comments c JOIN readers r ON r.uid = "
                  "c.reader_uid JOIN publications p ON p.uid = c.publication_uid WHERE p.work_uid = ? GROUP BY r.uid "
                  "ORDER BY n DESC LIMIT 6", (w["uid"],))
        if top:
            box3 = Card("social", margins=(14, 12, 14, 12), spacing=4)
            box3.lay.addWidget(label("LEITORES MAIS PRESENTES", "section"))
            for r in top:
                rr = QHBoxLayout()
                p = self.P("leitor", r["uid"], r["handle"], r["name"], r["avatar"])
                rr.addWidget(avatar_for(p, 26, lambda u=r["uid"]: self.go("leitor", u)))
                rr.addWidget(label(f"@{r['handle']}", "body"), 1)
                rr.addWidget(label(f"{r['n']} coment.", "small"))
                box3.lay.addLayout(rr)
            target.addWidget(box3)
        if side is not None:
            side.addStretch(1)

    # ---- Tendências, notícias e pesquisa ------------------------------------------------------------------
    def page_tendencias(self, s) -> None:
        self.head("Tendências", "Os últimos 7 dias da comunidade, contados nos registros.", "trending-up")
        since = self.now() - WEEK
        hot = s.q("SELECT t.uid, t.title, t.category, COUNT(p.uid) AS n FROM threads t JOIN posts p ON p.thread_uid = "
                  "t.uid WHERE p.sim_time > ? GROUP BY t.uid ORDER BY n DESC LIMIT 5", (since,))
        passages = s.q("SELECT c.anchor_block, c.version_uid, c.publication_uid, c.anchor_excerpt, pb.title, "
                       "COUNT(*) AS n FROM comments c JOIN publications pb ON pb.uid = c.publication_uid WHERE "
                       "c.sim_time > ? AND c.anchor_block IS NOT NULL AND c.status = 'visivel' GROUP BY c.anchor_block "
                       "ORDER BY n DESC LIMIT 5", (since,))
        rising = s.q("SELECT t.uid, t.title, COUNT(*) AS n FROM theory_stances st JOIN theories t ON t.uid = "
                     "st.theory_uid WHERE st.sim_time > ? GROUP BY t.uid ORDER BY n DESC LIMIT 5", (since,))
        pets = s.q("SELECT p.uid, p.title, COUNT(*) AS n FROM petition_signatures g JOIN petitions p ON p.uid = "
                   "g.petition_uid WHERE g.signed_sim > ? GROUP BY p.uid ORDER BY n DESC LIMIT 5", (since,))
        if not any((hot, passages, rising, pets)):
            self.empty("trending-up", "Sem movimento nos últimos 7 dias", "Avance o tempo para a comunidade se mexer.")
            return
        grid = QGridLayout()
        grid.setSpacing(14)
        blocks = [("Tópicos mais movimentados", "message-square", [(h["title"], f"{h['n']} mensagens",
                                                                     ("topico", h["uid"])) for h in hot]),
                  ("Trechos mais comentados", "quote", [(f"“{(h['anchor_excerpt'] or '')[:70]}…”",
                                                         f"{h['n']} comentários · {h['title']}",
                                                         ("leitura", f"{h['publication_uid']}|{h['version_uid']}"))
                                                        for h in passages]),
                  ("Teorias em alta", "lightbulb", [(h["title"], f"{h['n']} posições novas", ("teoria", h["uid"]))
                                                    for h in rising]),
                  ("Petições ganhando força", "flag", [(h["title"], f"+{h['n']} assinaturas", ("peticao", h["uid"]))
                                                       for h in pets])]
        for i, (title, icon_name, rows) in enumerate(blocks):
            box = Card("social", margins=(14, 12, 14, 12), spacing=2)
            box.lay.addWidget(SectionHeader(title, icon_name=icon_name, env=ENV))
            if not rows:
                box.lay.addWidget(label("Nada nesta semana.", "small"))
            for n, (t, sub, target) in enumerate(rows, 1):
                box.lay.addWidget(ClickRow("circle-dot", f"{n}. {t}", sub, lambda tg=target: self.go(*tg), ENV))
            box.lay.addStretch(1)
            grid.addWidget(box, i // 2, i % 2)
        host = QWidget()
        host.setLayout(grid)
        self.pg.add(host)

    def page_noticias(self, s) -> None:
        self.head("Notícias", "O que é oficial: publicações, comunicados e declarações do autor.", "newspaper")
        me = author_profile(s)
        items = []
        for p in s.publications():
            items.append((p["first_sim"], lambda p=p: PostCard(
                self, me, when_text=self.ago(p["first_sim"]), title=f"Nova publicação: {p['title']}",
                body=p["author_note"], category="Publicado · canônico", tone="info", voice="canone",
                on_open=lambda u=p["uid"]: self.go("leitura", u))))
        for t in s.q("SELECT * FROM threads WHERE author_kind = 'autor' AND category = 'anuncios' ORDER BY created_sim "
                     "DESC LIMIT 20"):
            items.append((t["created_sim"], lambda t=t: PostCard(
                self, me, when_text=self.ago(t["created_sim"]), title=t["title"], body=t["body"], limit=400,
                category="Comunicado do autor", tone="accent", voice="declaracao",
                on_open=lambda u=t["uid"]: self.go("topico", u))))
        for lg in s.q("SELECT l.*, t.title FROM theory_status_log l JOIN theories t ON t.uid = l.theory_uid WHERE "
                      "l.by_kind = 'autor' ORDER BY l.sim_time DESC LIMIT 20"):
            items.append((lg["sim_time"], lambda lg=lg: PostCard(
                self, me, when_text=self.ago(lg["sim_time"]), title=f"Teoria “{lg['title']}”: "
                f"{th.STATUSES.get(lg['status'], '')}", body=lg["reason"], category="Declaração autoral",
                tone="success" if lg["status"] == "confirmada" else "accent", voice="declaracao",
                on_open=lambda u=lg["theory_uid"]: self.go("teoria", u))))
        for f in s.q("SELECT * FROM fan_works WHERE kind = 'misterio' AND resolved_by IS NOT NULL ORDER BY sim_time "
                     "DESC LIMIT 10"):
            items.append((f["sim_time"], lambda f=f: PostCard(
                self, me, title=f"Mistério esclarecido: {f['title']}", body=f["resolved_note"],
                category="Revelado oficialmente", tone="success", voice="revelado",
                on_open=lambda u=f["uid"]: self.go("criacao", u))))
        for r in s.q("SELECT r.*, p.title FROM petition_responses r JOIN petitions p ON p.uid = r.petition_uid WHERE "
                     "r.public = 1 ORDER BY r.sim_time DESC LIMIT 10"):
            items.append((r["sim_time"], lambda r=r: PostCard(
                self, me, when_text=self.ago(r["sim_time"]), title=f"Resposta à petição “{r['title']}”",
                body=f"{pet.POSITIONS.get(r['position'], '')}. {r['text']}", category="Resposta oficial do autor",
                tone="success", voice="declaracao", on_open=lambda u=r["petition_uid"]: self.go("peticao", u))))
        if not items:
            self.empty("newspaper", "Nenhuma notícia ainda", "Publicações e comunicados aparecem aqui.",
                       "Publicar um comunicado", lambda: self.go("comunicado"))
            return
        self.pg.add(pbutton("Publicar um comunicado", "soft", "megaphone", lambda: self.go("comunicado"), env=ENV), 0,
                    Qt.AlignmentFlag.AlignLeft)
        items.sort(key=lambda x: -float(x[0] or 0))
        for _t, mk in items[: self.limit]:
            self.pg.add(mk())
        self.more_button(len(items[: self.limit]))

    def page_busca(self, s) -> None:
        q = (self.arg or "").strip()
        self.head("Pesquisa na comunidade", "Tópicos, mensagens, teorias, petições, Wiki e leitores.", "search")
        box = QLineEdit(q)
        box.setProperty("kind", "search")
        box.setPlaceholderText("O que você procura?")
        box.returnPressed.connect(lambda: self.go("busca", box.text().strip() or None))
        self.pg.add(box)
        if len(q) < 2:
            self.note("Digite pelo menos duas letras. A pesquisa olha só a comunidade (nada do manuscrito privado).")
            return
        like = f"%{q}%"
        groups = [
            ("Tópicos", "message-square", [(r["title"], r["body"][:90], ("topico", r["uid"])) for r in s.q(
                "SELECT uid, title, body FROM threads WHERE title LIKE ? OR body LIKE ? LIMIT 8", (like, like))]),
            ("Mensagens", "message-circle", [(r["body"][:90], "no fórum", ("topico", r["thread_uid"])) for r in s.q(
                "SELECT thread_uid, body FROM posts WHERE body LIKE ? AND status = 'visivel' LIMIT 8", (like,))]),
            ("Teorias", "lightbulb", [(r["title"], r["hypothesis"][:90], ("teoria", r["uid"])) for r in s.q(
                "SELECT uid, title, hypothesis FROM theories WHERE title LIKE ? OR hypothesis LIKE ? LIMIT 8",
                (like, like))]),
            ("Petições", "flag", [(r["title"], r["request"][:90], ("peticao", r["uid"])) for r in s.q(
                "SELECT uid, title, request FROM petitions WHERE title LIKE ? OR request LIKE ? LIMIT 8", (like, like))]),
            ("Wiki", "book-marked", [(r["title"], "verbete", ("wiki_pagina", r["uid"])) for r in s.q(
                "SELECT uid, title FROM wiki_pages WHERE title LIKE ? LIMIT 8", (like,))]),
            ("Criações", "sparkles", [(r["title"], culture.CREATION_TYPES.get(r["kind"], {}).get("label", ""),
                                       ("criacao", r["uid"])) for r in s.q(
                "SELECT uid, title, kind FROM fan_works WHERE title LIKE ? OR body LIKE ? LIMIT 8", (like, like))]),
            ("Leitores", "users", [(f"@{r['handle']}", r["name"], ("leitor", r["uid"])) for r in s.q(
                "SELECT uid, handle, name FROM readers WHERE handle LIKE ? OR name LIKE ? LIMIT 8", (like, like))]),
        ]
        found = False
        for title, icon_name, rows in groups:
            if not rows:
                continue
            found = True
            box2 = Card("social", margins=(14, 10, 14, 10), spacing=2)
            box2.lay.addWidget(SectionHeader(f"{title} · {len(rows)}", icon_name=icon_name, env=ENV))
            for t, sub, target in rows:
                box2.lay.addWidget(ClickRow(icon_name, t, sub, lambda tg=target: self.go(*tg), ENV))
            self.pg.add(box2)
        if not found:
            self.empty("search", f"Nada encontrado para “{q}”")
