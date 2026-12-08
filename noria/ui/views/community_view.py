"""Comunidade simulada · offline: feed, obras, leitura social, fórum, petições, leitores e configuração.

Tudo o que aparece aqui vem de registros do banco da comunidade (nada de números de enfeite). Cada página
diz que a comunidade é simulada. Links internos (``leitor:``, ``pub:``, ``topico:``, ``peticao:``…) abrem o mesmo
objeto por qualquer caminho e entram no histórico de navegação (Voltar/Avançar).
"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QProgressBar,
                               QSpinBox, QSplitter, QStackedWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from ...community import forum, generation as gen, petitions as pet, population as popm, simulation as sim
from ...community import interviews as iv
from ...community import theories as th
from ...services import community_link as cl
from ..theme import theme
from ..widgets import button, confirm, error, info

PAGES = [  # (grupo, chave, rótulo, ícone)
    ("DESCOBRIR", "inicio", "Início", "house"),
    ("DESCOBRIR", "obras", "Obras e leitura", "book-open"),
    ("CONVERSAR", "forum", "Fórum", "notebook-pen"),
    ("CONVERSAR", "entrevistas", "Entrevistas", "quote"),
    ("INVESTIGAR", "teorias", "Teorias", "lightbulb"),
    ("INVESTIGAR", "capsulas", "Cápsulas do tempo", "hourglass"),
    ("PARTICIPAR", "peticoes", "Petições", "flag"),
    ("PARTICIPAR", "enquetes", "Enquetes", "list-checks"),
    ("PARTICIPAR", "grupos", "Fã-clubes", "heart"),
    ("IDENTIDADE", "leitores", "Leitores", "users"),
    ("IDENTIDADE", "config", "Configurações", "sliders-horizontal"),
]
PAGE_SIZE = 40


def when(t: float | None) -> str:
    if not t:
        return ""
    return datetime.fromtimestamp(float(t)).strftime("%d/%m/%Y %H:%M")


def esc(s) -> str:
    return html.escape(str(s or ""))


def avatar(name: str, seed: int, size: int = 26) -> str:
    hues = ["#d9a35b", "#5fb3a6", "#8fb36a", "#c9806b", "#a98bd6", "#6f9fd8", "#d98bb0", "#b8a05a"]
    initials = "".join(w[0] for w in (name or "?").split()[:2]).upper()
    return (f'<table cellspacing="0" cellpadding="0"><tr><td width="{size}" height="{size}" align="center" '
            f'style="background-color:{hues[int(seed or 0) % len(hues)]}; color:#16130e; font-weight:600; '
            f'font-size:8pt">{esc(initials)}</td></tr></table>')


class Html(QTextBrowser):
    """Página em HTML com links internos tratados pela vista."""

    def __init__(self, view: "CommunityView") -> None:
        super().__init__()
        self.view = view
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.anchorClicked.connect(lambda url: view.link(url.toString()))

    def show_html(self, body: str, keep_scroll: bool = False) -> None:
        v = self.verticalScrollBar().value()
        css = (f"<style>a {{ color: {theme['link']}; text-decoration: none; }} .muted {{ color: {theme['muted']}; }} "
               f".chip {{ color: {theme['accent']}; }} h2 {{ font-family: 'Literata'; font-weight: normal; }} "
               f"td {{ vertical-align: top; }}</style>")
        self.setHtml(css + body)
        if keep_scroll:
            self.verticalScrollBar().setValue(v)


class CommunityView(QWidget):
    def __init__(self, ws) -> None:
        super().__init__(ws)
        self.ws = ws
        self.p = ws.project
        self.store = None
        self.worker = None
        self.page = "inicio"
        self.arg = None
        self.limit = PAGE_SIZE
        self.selected_block = None
        self.setProperty("panel", "center")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        # barra superior: rótulo de simulação sempre visível, relógio, avanço e fila
        top = QWidget()
        top.setObjectName("Header")
        top.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 6, 10, 6)
        tl.setSpacing(8)
        t = QLabel("Comunidade")
        t.setProperty("role", "h3")
        tl.addWidget(t)
        chip = QLabel("Comunidade simulada · Offline")
        chip.setProperty("role", "chip")
        chip.setToolTip("Leitores fictícios, gerados e simulados neste computador. Não são pessoas reais e nada vai "
                        "para a internet.")
        tl.addWidget(chip)
        self.clock = QLabel("")
        self.clock.setProperty("role", "muted")
        tl.addWidget(self.clock, 1)
        self.adv = QToolButton()
        self.adv.setText("Avançar o tempo")
        self.adv.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        m = QMenu(self.adv)
        for label, hours in (("1 hora", 1), ("6 horas", 6), ("1 dia", 24), ("3 dias", 72), ("1 semana", 168)):
            m.addAction(label, lambda h=hours: self.advance(h))
        self.adv.setMenu(m)
        tl.addWidget(self.adv)
        self.gen_btn = button("Gerar textos", None, "feather", self.toggle_generation,
                              "Escreve os comentários e mensagens que estão na fila, um de cada vez, com a IA local")
        tl.addWidget(self.gen_btn)
        self.pause_btn = button("Pausar", "ghost", "circle", self.toggle_pause)
        tl.addWidget(self.pause_btn)
        lay.addWidget(top)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(3)
        self.bar.setTextVisible(False)
        self.bar.hide()
        lay.addWidget(self.bar)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setHandleWidth(1)
        lay.addWidget(split, 1)
        self.nav = QListWidget()
        self.nav.setProperty("panel", "side")
        self.nav.setMaximumWidth(200)
        self.nav.setMinimumWidth(150)
        self.nav.setIconSize(QSize(15, 15))
        from .. import icons
        group = None
        for g, key, label, icon_name in PAGES:
            if g != group:
                head = QListWidgetItem(g)
                head.setFlags(Qt.ItemFlag.NoItemFlags)
                f = head.font()
                f.setPointSizeF(max(7.0, f.pointSizeF() - 2))
                f.setBold(True)
                head.setFont(f)
                self.nav.addItem(head)
                group = g
            it = QListWidgetItem(icons.icon(icon_name), label)
            it.setData(Qt.ItemDataRole.UserRole, key)
            self.nav.addItem(it)
        self.nav.itemClicked.connect(lambda it: it.data(Qt.ItemDataRole.UserRole) and
                                     self.ws.open(("community", it.data(Qt.ItemDataRole.UserRole))))
        split.addWidget(self.nav)
        self.stack = QStackedWidget()
        split.addWidget(self.stack)
        split.setStretchFactor(1, 1)
        split.setSizes([170, 900])
        self.html = Html(self)
        self.stack.addWidget(self.html)
        self._build_reading()
        self._build_config()
        self._build_compose()

    # ---- ciclo de vida --------------------------------------------------------------
    def ensure_store(self):
        if self.store is None:
            self.store = cl.open_store(self.ws.config)
            gen.recover_jobs(self.store)
        return self.store

    def shutdown(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(15000)
        if getattr(self, "_adv_worker", None) is not None:
            self._adv_worker.wait(30000)
        if self.store is not None:
            try:
                cl.backup(self.store, self.ws.config)
            except Exception:  # noqa: BLE001
                pass
            self.store.close()
            self.store = None

    def load(self, ref, **_kw) -> None:
        self.ensure_store()
        self.ws.sync_community()
        page = ref[1] if len(ref) > 1 else "inicio"
        arg = ref[2] if len(ref) > 2 else None
        if (page, arg) != (self.page, self.arg):
            self.limit = PAGE_SIZE
        self.page, self.arg = page, arg
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            if it.data(Qt.ItemDataRole.UserRole) == page or (page in ("leitura",) and it.data(Qt.ItemDataRole.UserRole) == "obras") \
                    or (page in ("topico",) and it.data(Qt.ItemDataRole.UserRole) == "forum") \
                    or (page in ("peticao",) and it.data(Qt.ItemDataRole.UserRole) == "peticoes") \
                    or (page in ("leitor",) and it.data(Qt.ItemDataRole.UserRole) == "leitores") \
                    or (page in ("teoria", "status_teoria") and it.data(Qt.ItemDataRole.UserRole) == "teorias") \
                    or (page in ("capsula",) and it.data(Qt.ItemDataRole.UserRole) == "capsulas") \
                    or (page in ("nova_enquete",) and it.data(Qt.ItemDataRole.UserRole) == "enquetes") \
                    or (page in ("entrevista", "nova_entrevista", "responder_pergunta") and
                        it.data(Qt.ItemDataRole.UserRole) == "entrevistas"):
                self.nav.setCurrentItem(it)
        self.refresh()

    def refresh(self) -> None:
        s = self.ensure_store()
        c = s.clock()
        counts = s.counts()
        self.clock.setText(f"Tempo da comunidade: {when(c['sim_time'])} · {'pausada' if c['paused'] else 'ativa'} · "
                           f"{counts['readers']} perfis")
        self.pause_btn.setText("Retomar" if c["paused"] else "Pausar")
        self.adv.setEnabled(not c["paused"])
        n_jobs = len(gen.pending(s))
        busy = self.worker is not None
        self.gen_btn.setText("Parar" if busy else f"Gerar textos ({n_jobs})")
        self.gen_btn.setEnabled(busy or (n_jobs > 0 and not c["paused"]))
        fn = getattr(self, f"page_{self.page}", None)
        if self.page == "leitura":
            self.stack.setCurrentWidget(self.reading)
            self.show_reading()
        elif self.page == "config":
            self.stack.setCurrentWidget(self.config_page)
            self.fill_config()
        elif self.page in ("novo_topico", "nova_peticao", "responder", "status_teoria", "nova_enquete",
                           "nova_entrevista", "responder_pergunta"):
            self.stack.setCurrentWidget(self.compose)
            self.fill_compose()
        elif fn:
            self.stack.setCurrentWidget(self.html)
            self.html.show_html(fn(s), keep_scroll=True)

    # ---- links internos ---------------------------------------------------------------
    def link(self, url: str) -> None:
        kind, _, val = url.partition(":")
        s = self.ensure_store()
        if kind == "mais":
            self.limit += PAGE_SIZE
            self.refresh()
        elif kind in ("leitor", "pub", "topico", "peticao", "teoria", "capsula", "entrevista"):
            page = {"leitor": "leitor", "pub": "leitura", "topico": "topico", "peticao": "peticao", "teoria": "teoria",
                    "capsula": "capsula", "entrevista": "entrevista"}[kind]
            self.ws.open(("community", page, val))
        elif kind == "blk":
            self.selected_block = val
            self.show_reading(keep=True)
        elif kind == "assinaturas":
            self.limit += PAGE_SIZE
            self.refresh()
        elif kind == "acao":
            self.action(val)
        elif kind == "ler":
            v = s.version(val)
            if v:
                self.ws.open(("community", "leitura", f"{v['publication_uid']}|{val}"))

    def action(self, what: str) -> None:
        s = self.ensure_store()
        cmd, _, arg = what.partition("|")
        try:
            if cmd == "arquivar_topico":
                forum.set_thread_status(s, arg, "arquivado")
            elif cmd == "fixar_topico":
                forum.set_thread_status(s, arg, "fixado")
            elif cmd in ("encerrar", "arquivar_peticao", "reabrir"):
                st = {"encerrar": "encerrada", "arquivar_peticao": "arquivada", "reabrir": "aberta"}[cmd]
                if cmd == "reabrir" and not confirm(self, "Reabrir petição", "A reabertura fica registrada no "
                                                                             "histórico.", "Reabrir"):
                    return
                pet.set_status(s, arg, st)
            elif cmd == "ocultar_comentario":
                gen.hide_comment(s, arg, True)
            elif cmd == "mostrar_comentario":
                gen.hide_comment(s, arg, False)
            elif cmd == "config":
                self.ws.open(("community", "config"))
                return
            elif cmd == "capsula":
                uid = th.capture(s, f"Cápsula manual · {when(s.sim_time())}", "guardada pelo autor")
                self.ws.open(("community", "capsula", uid))
                return
            elif cmd == "publicar_entrevista":
                n = iv.publish(s, arg)
                self.ws.bottom.show_message(f"{n} resposta(s) publicadas no fio da entrevista.")
            elif cmd == "fechar_perguntas":
                s.x("UPDATE interviews SET status = 'respondida' WHERE uid = ?", (arg,))
            elif cmd == "fechar_enquete":
                s.x("UPDATE polls SET status = 'encerrada' WHERE uid = ?", (arg,))
            elif cmd in ("novo_topico", "nova_peticao", "responder", "status_teoria", "nova_enquete",
                         "nova_entrevista", "responder_pergunta"):
                self.ws.open(("community", cmd, arg or None))
                return
        except ValueError as exc:
            error(self, "Não foi possível", str(exc).capitalize() + ".")
        self.refresh()

    # ---- tempo e geração -----------------------------------------------------------
    def advance(self, hours: float) -> None:
        s = self.ensure_store()
        self.ws.sync_community()
        if not s.val("SELECT COUNT(*) FROM readers"):
            info(self, "Comunidade sem leitores", "Cadastre os perfis primeiro, em Configurações.")
            self.ws.open(("community", "config"))
            return
        if getattr(self, "_adv_worker", None) is not None:
            return
        if s.val("SELECT COUNT(*) FROM readers") <= 1500:
            self._advanced(sim.advance(s, hours))
            return
        # populações grandes: o avanço roda em outra thread; a escrita continua livre
        from ..community_worker import AdvanceWorker
        self._adv_worker = AdvanceWorker(s.path, hours, self)
        self._adv_worker.done.connect(self._advanced)
        self.adv.setEnabled(False)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.ws.bottom.show_message("Comunidade: avançando o tempo…", 60000)
        self._adv_worker.start()

    def _advanced(self, rep) -> None:
        w = getattr(self, "_adv_worker", None)
        if w is not None:
            w.wait(5000)
            w.deleteLater()
            self._adv_worker = None
            self.bar.hide()
        if isinstance(rep, Exception):
            self.ws.bottom.show_message(f"Comunidade: não foi possível avançar ({rep}).", 12000)
        else:
            msg = rep.summary() + (" " + " ".join(rep.notes) if rep.notes else "")
            self.ws.bottom.show_message(f"Comunidade: {msg}", 12000)
        if self.isVisible():
            self.refresh()

    def toggle_pause(self) -> None:
        s = self.ensure_store()
        paused = bool(s.clock()["paused"])
        s.set_paused(not paused)
        if not paused and self.worker is not None:
            self.worker.stop()
        self.refresh()

    def toggle_generation(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.gen_btn.setEnabled(False)
            return
        s = self.ensure_store()
        if sim.setting(s, "ia_ativa") != "1":
            info(self, "IA local desligada", "Ative a IA local em Configurações. Sem ela, os leitores leem, reagem e "
                                             "assinam petições por regras, mas não escrevem textos.")
            return
        from ..community_worker import GenerationWorker
        from ...services import local_ai
        managed = bool(self.ws.config.get("ia_local_gerenciada")) and local_ai.ready()
        if not managed and not self.ws.config.get("ia_local_gerenciada") and not s.meta("ia_url"):
            info(self, "IA local", "Ainda não há IA local. Use Configurações › “Baixar e ligar a IA local”.")
            return
        self.worker = GenerationWorker(s.path, int(sim.setting(s, "orcamento_por_avanco") or 12), self, managed)
        self.worker.progress.connect(self._gen_progress)
        self.worker.done.connect(self._gen_done)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.worker.start()
        self.refresh()

    def _gen_progress(self, i: int, n: int, msg: str) -> None:
        self.bar.setRange(0, max(1, n))
        self.bar.setValue(i)
        if msg:
            self.ws.bottom.show_message(f"Comunidade: {msg} ({i + 1}/{n})", 60000)

    def _gen_done(self, res: dict) -> None:
        w = self.worker
        self.worker = None
        if w is not None:
            w.wait(2000)
            w.deleteLater()
        self.bar.hide()
        text = f"Comunidade: {res.get('done', 0)} textos escritos"
        if res.get("rejected"):
            text += f", {res['rejected']} recusados pela verificação (nada publicado no lugar)"
        if res.get("error"):
            text += f". Problema: {res['error']}"
        self.ws.bottom.show_message(text, 15000)
        if self.isVisible():
            self.refresh()

    # ---- páginas em HTML -----------------------------------------------------------
    def _header(self, title: str, sub: str = "") -> str:
        return (f"<h2>{esc(title)}</h2><p class='chip'>Comunidade simulada · offline · leitores fictícios</p>"
                + (f"<p class='muted'>{sub}</p>" if sub else ""))

    def _who(self, kind: str, handle: str | None, name: str | None, seed, reader_uid: str | None) -> str:
        if kind == "autor":
            return "<b>Você</b> <span class='chip'>(autor)</span>"
        return f"<a href='leitor:{reader_uid}'><b>@{esc(handle)}</b></a> <span class='muted'>{esc(name)}</span>"

    def page_inicio(self, s) -> str:
        c = s.counts()
        if not c["readers"]:
            return self._header("Início") + ("<p>Ainda não há leitores. Vá em <a href='acao:config'>Configurações</a> "
                                             "para cadastrar a população (por exemplo, 300 perfis para começar).</p>"
                                             "<p class='muted'>Nada aparece aqui até existir atividade de verdade.</p>")
        if not c["publications"]:
            return self._header("Início") + ("<p>Nenhuma edição publicada chegou à comunidade ainda. Publique um "
                                             "capítulo (botão “Publicar…” no topo do texto) e avance o tempo.</p>")
        head = self._header("Início", f"{c['readers']} perfis cadastrados · {c['publications']} publicações · "
                                      f"{c['comments']} comentários · {c['reactions']} reações · "
                                      f"{c['pending_jobs']} textos na fila")
        rows = s.q("SELECT * FROM activity_log WHERE kind NOT IN ('avanco') ORDER BY sim_time DESC, id DESC LIMIT ?",
                   (self.limit,))
        if not rows:
            return head + "<p class='muted'>Ainda não aconteceu nada. Use “Avançar o tempo”.</p>"
        handles = {}
        out = [head, "<table width='100%' cellspacing='0' cellpadding='5'>"]
        for r in rows:
            who = ""
            if r["reader_uid"]:
                if r["reader_uid"] not in handles:
                    rr = s.one("SELECT handle FROM readers WHERE uid = ?", (r["reader_uid"],))
                    handles[r["reader_uid"]] = rr["handle"] if rr else "?"
                who = f"<a href='leitor:{r['reader_uid']}'>@{esc(handles[r['reader_uid']])}</a> "
            out.append(f"<tr><td class='muted' width='120'>{when(r['sim_time'])}</td><td>{who}"
                       f"{self._activity_text(s, r)}</td></tr>")
        out.append("</table>")
        if len(rows) >= self.limit:
            out.append("<p><a href='mais:'>Carregar mais</a></p>")
        return "".join(out)

    def _activity_text(self, s, r) -> str:
        k, t, d = r["kind"], r["target_uid"], esc(r["detail"])
        pubt = lambda u: esc((s.publication(u) or {}).get("title", ""))  # noqa: E731
        texts = {
            "publicacao": f"📖 nova publicação: <a href='pub:{t}'>{d}</a>",
            "descobriu": f"descobriu a obra <b>{esc(s.val('SELECT title FROM works_public WHERE uid = ?', (t,), ''))}</b>",
            "concluiu": f"terminou de ler <a href='pub:{t}'>{pubt(t)}</a>",
            "abandonou": f"parou de ler <a href='pub:{t}'>{pubt(t)}</a>",
            "comentou": f"comentou em <a href='pub:{t}'>{pubt(t)}</a>: “{d}”",
            "autor_comentou": f"<b>Você</b> comentou em <a href='pub:{t}'>{pubt(t)}</a>: “{d}”",
            "topico": f"abriu o tópico <a href='topico:{t}'>{d}</a>",
            "postou": f"respondeu no <a href='topico:{t}'>fórum</a>: “{d}”",
            "autor_postou": f"<b>Você</b> escreveu no <a href='topico:{t}'>fórum</a>: “{d}”",
            "peticao": f"criou a petição <a href='peticao:{t}'>{d}</a>",
            "assinou": f"assinou uma <a href='peticao:{t}'>petição</a> <span class='muted'>({d})</span>",
            "retirou_assinatura": f"retirou a assinatura de uma <a href='peticao:{t}'>petição</a>",
            "meta_atingida": f"uma <a href='peticao:{t}'>petição</a> atingiu a meta (isso não obriga nada)",
            "autor_respondeu_peticao": f"<b>Você</b> respondeu a uma <a href='peticao:{t}'>petição</a>: {d}",
            "populacao": f"👥 {d}",
            "teoria": f"propôs a teoria <a href='teoria:{t}'>{d}</a>",
            "teoria_estado": f"<b>Você</b> mudou o estado de uma <a href='teoria:{t}'>teoria</a>: {d}",
            "enquete": f"nova enquete: {d}",
            "entrevista": f"<b>Você</b> abriu a <a href='entrevista:{t}'>entrevista</a> “{d}”",
            "perguntou": f"mandou uma pergunta para a <a href='entrevista:{t}'>entrevista</a>: “{d}”",
            "entrevista_publicada": f"<b>Você</b> publicou respostas de uma <a href='entrevista:{t}'>entrevista</a>",
            "grupo": f"fundou o fã-clube <b>{d}</b>",
            "entrou_grupo": f"entrou no fã-clube <b>{d}</b>",
        }
        return texts.get(k, f"{esc(k)} {d}")

    def page_obras(self, s) -> str:
        works = s.works()
        if not works:
            return self._header("Obras e leitura") + "<p>Nenhuma obra publicada chegou à comunidade ainda.</p>"
        out = [self._header("Obras e leitura", "Números calculados a partir dos registros de leitura de cada perfil.")]
        for w in works:
            out.append(f"<h3>{esc(w['title'])}</h3>")
            if w["synopsis"]:
                out.append(f"<p class='muted'>{esc(w['synopsis'])}</p>")
            followers = s.val("SELECT COUNT(*) FROM social_edges WHERE kind = 'segue_obra' AND b_uid = ?", (w["uid"],), 0)
            out.append(f"<p class='muted'>{followers} perfis acompanham esta obra.</p>")
            out.append("<table cellspacing='0' cellpadding='4' width='100%'><tr class='muted'><td>Publicação</td>"
                       "<td>lendo</td><td>terminaram</td><td>abandonaram</td><td>comentários</td><td>reações</td></tr>")
            for p in s.publications(w["uid"], visible_only=False):
                st = sim.reader_stats(s, p["uid"])
                flag = "" if p["status"] == "publicada" else f" <span class='muted'>({esc(p['status'])})</span>"
                out.append(f"<tr><td><a href='pub:{p['uid']}'>{esc(p['title'])}</a>{flag}</td><td>{st['lendo']}</td>"
                           f"<td>{st['concluiram']}</td><td>{st['abandonaram']}</td><td>{st['comentarios']}</td>"
                           f"<td>{st['reacoes']}</td></tr>")
            out.append("</table>")
        return "".join(out)

    def page_forum(self, s) -> str:
        out = [self._header("Fórum", "Tópicos por obra. Só participa quem leu até o limite de spoiler do tópico."),
               "<p><a href='acao:novo_topico'>+ Novo tópico como autor</a></p>"]
        ths = forum.threads(s, limit=self.limit)
        if not ths:
            out.append("<p class='muted'>Nenhum tópico ainda.</p>")
        for t in ths:
            who = "Você (autor)" if t["author_kind"] == "autor" else f"@{esc(t['handle'])}"
            pin = "📌 " if t["status"] == "fixado" else ("🗄 " if t["status"] == "arquivado" else "")
            out.append(f"<p>{pin}<a href='topico:{t['uid']}'><b>{esc(t['title'])}</b></a><br><span class='muted'>"
                       f"{esc(forum.CATEGORIES.get(t['category'], t['category']))} · por {who} · {t['n']} mensagens · "
                       f"{when(t['last_sim'])}</span></p>")
        if len(ths) >= self.limit:
            out.append("<p><a href='mais:'>Carregar mais</a></p>")
        return "".join(out)

    def page_topico(self, s) -> str:
        t = forum.thread(s, self.arg)
        if not t:
            return self._header("Tópico") + "<p>Tópico não encontrado.</p>"
        limit = esc((s.publication(t["publication_uid"]) or {}).get("title", "")) if t["publication_uid"] else ""
        out = [self._header(t["title"], f"{esc(forum.CATEGORIES.get(t['category'], ''))}"
                                        + (f" · limite de spoiler: até “{limit}”" if limit else "")),
               f"<p>{esc(t['body'])}</p>"]
        if t["origin_kind"] == "peticao":
            out.append(f"<p>Discussão da <a href='peticao:{t['origin_uid']}'>petição</a>.</p>")
        for p in forum.posts(s, t["uid"]):
            if p["status"] != "visivel":
                continue
            tag = " <span class='muted'>· texto gerado por IA local</span>" if p["generator"] == "modelo" else ""
            out.append(f"<table width='100%' cellpadding='4'><tr><td width='30'>"
                       f"{avatar(p['name'] or 'Você', p['avatar'] or 0) if p['author_kind'] != 'autor' else avatar('Você', 3)}"
                       f"</td><td>{self._who(p['author_kind'], p['handle'], p['name'], p['avatar'], p['reader_uid'])} "
                       f"<span class='muted'>{when(p['sim_time'])}</span>{tag}<br>{esc(p['body'])}</td></tr></table>")
        out.append(f"<p><a href='acao:responder|{t['uid']}'>Responder como autor</a> · "
                   f"<a href='acao:fixar_topico|{t['uid']}'>Fixar</a> · "
                   f"<a href='acao:arquivar_topico|{t['uid']}'>Arquivar</a></p>")
        return "".join(out)

    def page_peticoes(self, s) -> str:
        items = pet.listing(s)
        out = [self._header("Petições", "Pedidos coletivos dos fãs. São sugestões: nada muda na sua história "
                                        "sem você. Assinaturas contadas uma a uma, só de quem leu."),
               "<p><a href='acao:nova_peticao'>+ Abrir uma consulta como autor</a></p>"]
        if not items:
            out.append("<p class='muted'>Nenhuma petição ainda. Elas surgem de leitores que acompanham a obra e já "
                       "demonstraram interesse — nunca para encher a tela.</p>")
        for p in items:
            who = "Você (autor)" if p["creator_kind"] == "autor" else \
                f"@{esc(s.val('SELECT handle FROM readers WHERE uid = ?', (p['creator_uid'],), '?'))}"
            goal = f" / meta {p['goal']}" if p["goal"] else ""
            out.append(f"<p><a href='peticao:{p['uid']}'><b>{esc(p['title'])}</b></a><br>{esc(p['request'])}<br>"
                       f"<span class='muted'>por {who} · {p['signatures']} assinaturas{goal} (de {p['eligible']} "
                       f"elegíveis) · {esc(pet.STATUSES.get(p['status'], p['status']))} · posição do autor: "
                       f"{esc(pet.POSITIONS.get(p['author_position'], ''))}</span></p>")
        return "".join(out)

    def page_peticao(self, s) -> str:
        p = pet.get(s, self.arg)
        if not p:
            return self._header("Petição") + "<p>Petição não encontrada.</p>"
        creator = "Você (autor)" if p["creator_kind"] == "autor" else \
            f"<a href='leitor:{p['creator_uid']}'>@{esc(s.val('SELECT handle FROM readers WHERE uid = ?', (p['creator_uid'],), '?'))}</a>"
        out = [self._header(p["title"], f"{esc(pet.CATEGORIES.get(p['category'], ''))} · criada por {creator} em "
                                        f"{when(p['created_sim'])} · revisão {p['revision']}"),
               f"<p><b>Pedido:</b> {esc(p['request'])}</p>"]
        if p["justification"]:
            out.append(f"<p><b>Justificativa:</b> {esc(p['justification'])}</p>")
        for ev in __import__("json").loads(p["evidence"] or "[]"):
            b = s.block(ev["version_uid"], ev["block_uid"])
            if b:
                out.append(f"<p class='muted'>Referência pública: “{esc(b['text'][:200])}” "
                           f"(<a href='ler:{ev['version_uid']}'>abrir edição</a>)</p>")
        goal = f" de {p['goal']} (meta)" if p["goal"] else ""
        out.append(f"<p><b>{p['signatures']}</b> assinaturas válidas{goal} · {p['eligible']} perfis elegíveis · "
                   f"campanha: <b>{esc(pet.STATUSES.get(p['status'], ''))}</b> · posição do autor: "
                   f"<b>{esc(pet.POSITIONS.get(p['author_position'], ''))}</b></p>")
        out.append(f"<p><a href='acao:responder|peticao:{p['uid']}'>Responder</a> · "
                   f"<a href='acao:encerrar|{p['uid']}'>Encerrar campanha</a> · "
                   f"<a href='acao:arquivar_peticao|{p['uid']}'>Arquivar</a>"
                   + (f" · <a href='acao:reabrir|{p['uid']}'>Reabrir</a>" if p["status"] in ("encerrada", "arquivada")
                      else "") + f" · <a href='topico:{p['thread_uid']}'>Discussão</a></p>")
        for ln in pet.links(s, p["uid"]):
            other = ln["a_uid"] if ln["b_uid"] == p["uid"] else ln["b_uid"]
            o = pet.get(s, other)
            if o:
                rel = "Contrapetição" if ln["b_uid"] == p["uid"] else "É contrapetição de"
                out.append(f"<p>{rel}: <a href='peticao:{o['uid']}'>{esc(o['title'])}</a> ({o['signatures']} "
                           f"assinaturas)</p>")
        resp = pet.responses(s, p["uid"])
        if resp:
            out.append("<h3>Respostas do autor</h3>")
            for r in resp:
                vis = "" if r["public"] else " <span class='muted'>(rascunho privado)</span>"
                out.append(f"<p><b>{esc(pet.POSITIONS.get(r['position'], ''))}</b>{vis} · {when(r['sim_time'])}<br>"
                           f"{esc(r['text'])}</p>")
        out.append("<h3>Apoiadores</h3>")
        sigs = pet.signatures(s, p["uid"], self.limit)
        if not sigs:
            out.append("<p class='muted'>Ninguém assinou ainda.</p>")
        for g in sigs:
            gone = " <span class='muted'>(retirou)</span>" if g["withdrawn_sim"] else ""
            out.append(f"<a href='leitor:{g['reader_uid']}'>@{esc(g['handle'])}</a> <span class='muted'>"
                       f"{when(g['signed_sim'])} · via {esc(g['discovered_via'])}</span>{gone}<br>")
        if len(sigs) >= self.limit:
            out.append("<p><a href='assinaturas:'>Carregar mais</a></p>")
        revs = pet.revisions(s, p["uid"])
        out.append("<h3>Histórico</h3>")
        for r in revs:
            out.append(f"<p class='muted'>Revisão {r['revision']} · {when(r['sim_time'])} · "
                       f"{'substancial' if r['substantial'] else 'cosmética'} · {esc(r['note'])}</p>")
        return "".join(out)

    def page_teorias(self, s) -> str:
        out = [self._header("Teorias", "Hipóteses dos leitores, com a data e o que estava publicado quando surgiram. "
                                       "Concordância não confirma nada; só você confirma ou refuta, apontando a "
                                       "publicação."),
               "<p><a href='acao:capsula'>Guardar uma cápsula do tempo agora</a></p>"]
        items = th.listing(s)
        if not items:
            out.append("<p class='muted'>Nenhuma teoria ainda. Elas surgem de leitores de mistério depois de lerem — "
                       "com IA local ligada.</p>")
        for t in reversed(items):
            who = "Você (autor)" if t["creator_kind"] == "autor" else \
                f"@{esc(s.val('SELECT handle FROM readers WHERE uid = ?', (t['creator_uid'],), '?'))}"
            known = t["known_versions"][-1]["title"] if t["known_versions"] else "—"
            st = " · ".join(f"{th.STANCES[k]} {v}" for k, v in t["stances"].items())
            out.append(f"<p><a href='teoria:{t['uid']}'><b>{esc(t['title'])}</b></a> <span class='chip'>"
                       f"{esc(th.STATUSES.get(t['status'], ''))}</span><br>{esc(t['hypothesis'])}<br><span "
                       f"class='muted'>por {who} em {when(t['created_sim'])} · publicado até então: “{esc(known)}” · "
                       f"{st}</span></p>")
        return "".join(out)

    def page_teoria(self, s) -> str:
        t = th.get(s, self.arg)
        if not t:
            return self._header("Teoria") + "<p>Teoria não encontrada.</p>"
        who = "Você (autor)" if t["creator_kind"] == "autor" else \
            f"<a href='leitor:{t['creator_uid']}'>@{esc(s.val('SELECT handle FROM readers WHERE uid = ?', (t['creator_uid'],), '?'))}</a>"
        out = [self._header(t["title"], f"{esc(th.STATUSES.get(t['status'], ''))} · proposta por {who} em "
                                        f"{when(t['created_sim'])}" + (f" · confiança declarada {t['confidence']}"
                                                                       if t["confidence"] is not None else "")),
               f"<p><b>Hipótese (texto original, nunca reescrito):</b> {esc(t['hypothesis'])}</p>",
               "<p class='muted'>Quando surgiu, estavam publicados: "
               + ", ".join(f"“{esc(k['title'])}”" for k in t["known_versions"]) + "</p>"]
        for ev in t["evidence"]:
            out.append(f"<p class='muted'>Pista citada: “{esc(ev.get('excerpt', ''))}” "
                       f"(<a href='ler:{ev['version_uid']}'>abrir edição</a>)</p>")
        if t["status_reason"]:
            out.append(f"<p><b>Declaração do autor:</b> {esc(t['status_reason'])}</p>")
        out.append(f"<p><a href='acao:status_teoria|{t['uid']}'>Mudar estado (confirmar, refutar, inconclusiva…)</a></p>")
        out.append("<h3>Posições</h3><p>" + " · ".join(f"{th.STANCES[k]}: {v}" for k, v in t["stances"].items())
                   + "</p>")
        for h in th.stance_history(s, t["uid"], self.limit):
            tag = " · IA local" if h["generator"] == "modelo" else ""
            out.append(f"<span class='muted'>{when(h['sim_time'])}{tag}</span> <a href='leitor:{h['reader_uid']}'>"
                       f"@{esc(h['handle'])}</a>: {esc(th.STANCES.get(h['stance'], ''))}"
                       + (f" — {esc(h['reason'])}" if h["reason"] else "") + "<br>")
        out.append("<h3>Histórico de estado</h3>")
        for lg in th.status_log(s, t["uid"]):
            out.append(f"<p class='muted'>{when(lg['sim_time'])} · {esc(th.STATUSES.get(lg['status'], ''))} · "
                       f"{esc(lg['by_kind'])} · {esc(lg['reason'])}</p>")
        return "".join(out)

    def page_capsulas(self, s) -> str:
        out = [self._header("Cápsulas do tempo", "Fotografias das teorias e posições. Uma é guardada sozinha antes "
                                                 "de cada edição nova chegar aos leitores."),
               "<p><a href='acao:capsula'>Guardar uma cápsula agora</a></p>"]
        caps = th.capsules(s)
        if not caps:
            out.append("<p class='muted'>Nenhuma cápsula ainda (elas só existem quando há teorias para guardar).</p>")
        for c in caps:
            out.append(f"<p><a href='capsula:{c['uid']}'><b>{esc(c['title'])}</b></a><br><span class='muted'>"
                       f"{when(c['sim_time'])} · {esc(c['reason'])}</span></p>")
        return "".join(out)

    def page_capsula(self, s) -> str:
        c = s.one("SELECT * FROM time_capsules WHERE uid = ?", (self.arg,))
        if not c:
            return self._header("Cápsula") + "<p>Cápsula não encontrada.</p>"
        out = [self._header(c["title"], f"guardada em {when(c['sim_time'])} · antes × agora"),
               "<table width='100%' cellpadding='5'><tr class='muted'><td>Teoria</td><td>Antes</td><td>Agora</td></tr>"]
        for r in th.compare(s, c["uid"]):
            bs = ", ".join(f"{th.STANCES[k]} {v}" for k, v in r["before_stances"].items())
            ns = ", ".join(f"{th.STANCES[k]} {v}" for k, v in r["now_stances"].items())
            out.append(f"<tr><td><a href='teoria:{r['uid']}'>{esc(r['title'])}</a><br><span class='muted'>"
                       f"{esc(r['hypothesis'])}</span></td><td>{esc(th.STATUSES.get(r['before_status'], ''))}<br>"
                       f"<span class='muted'>{bs}</span></td><td>{esc(th.STATUSES.get(r['now_status'], ''))}<br>"
                       f"<span class='muted'>{ns}</span></td></tr>")
        out.append("</table>")
        return "".join(out)

    def page_enquetes(self, s) -> str:
        out = [self._header("Enquetes", "Votos de leitores que leram até o limite da enquete, um por pessoa. "
                                        "Resultado não obriga decisão nenhuma."),
               "<p><a href='acao:nova_enquete'>+ Nova enquete do autor</a></p>"]
        ps = th.polls(s)
        if not ps:
            out.append("<p class='muted'>Nenhuma enquete ainda.</p>")
        for p in ps:
            out.append(f"<p><b>{esc(p['question'])}</b> <span class='muted'>· {p['voters']} votantes · "
                       f"{esc(p['status'])}</span>"
                       + (f" · <a href='acao:fechar_enquete|{p['uid']}'>encerrar</a>" if p["status"] == "aberta" else "")
                       + "</p><table cellpadding='2'>")
            for o in p["options"]:
                bar = "█" * int(o["pct"] / 4)
                out.append(f"<tr><td>{esc(o['label'])}</td><td class='chip'>{bar}</td><td class='muted'>{o['n']} "
                           f"({o['pct']:.0f}%)</td></tr>")
            out.append("</table>")
        return "".join(out)

    def page_entrevistas(self, s) -> str:
        out = [self._header("Entrevistas", "Você abre a sessão; leitores que leram mandam perguntas; você responde "
                                           "quando quiser. Nada é publicado sem você publicar."),
               "<p><a href='acao:nova_entrevista'>+ Abrir uma entrevista</a></p>"]
        items = iv.listing(s)
        if not items:
            out.append("<p class='muted'>Nenhuma entrevista ainda.</p>")
        for e in items:
            answered = sum(1 for q in e["questions"] if q["answer"] is not None)
            out.append(f"<p><a href='entrevista:{e['uid']}'><b>{esc(e['title'])}</b></a><br><span class='muted'>"
                       f"{len(e['questions'])}/{e['max_questions']} perguntas · {answered} respondidas · "
                       f"{esc(e['status'])}</span></p>")
        return "".join(out)

    def page_entrevista(self, s) -> str:
        e = iv.get(s, self.arg)
        if not e:
            return self._header("Entrevista") + "<p>Entrevista não encontrada.</p>"
        sub = (f"{esc(e['status'])} · até {e['max_questions']} perguntas"
               + (f" · temas: {esc(e['allowed'])}" if e["allowed"] else "")
               + (f" · proibidos: {esc(e['forbidden'])}" if e["forbidden"] else ""))
        out = [self._header(e["title"], sub),
               f"<p><a href='acao:publicar_entrevista|{e['uid']}'>Publicar as respostas escritas</a> · "
               f"<a href='acao:fechar_perguntas|{e['uid']}'>Parar de receber perguntas</a>"
               + (f" · <a href='topico:{e['thread_uid']}'>Fio público</a>" if e["thread_uid"] else "") + "</p>"]
        if not e["questions"]:
            out.append("<p class='muted'>Sem perguntas ainda. Com a IA local ligada, avance o tempo e gere textos.</p>")
        for q in e["questions"]:
            tag = " <span class='muted'>· IA local</span>" if q["generator"] == "modelo" else ""
            out.append(f"<p><a href='leitor:{q['reader_uid']}'>@{esc(q['handle'])}</a>{tag}: <b>{esc(q['text'])}</b>"
                       f"<br>")
            if q["answer"] is not None:
                vis = "publicada" if q["public"] else "rascunho privado"
                out.append(f"<span class='chip'>{esc(iv.ANSWER_KINDS.get(q['answer_kind'], ''))} · {vis}</span> "
                           f"{esc(q['answer'])}<br>")
            else:
                out.append(f"<span class='muted'>{esc(iv.Q_STATUS.get(q['status'], ''))}</span> ")
            out.append(f"<a href='acao:responder_pergunta|{q['uid']}'>responder / pular</a></p>")
        return "".join(out)

    def page_grupos(self, s) -> str:
        out = [self._header("Fã-clubes", "Surgem quando vários leitores mostram interesse persistente numa obra; cada "
                                         "um decide entrar ou sair. Nunca são criados vazios.")]
        gs = iv.groups(s)
        if not gs:
            out.append("<p class='muted'>Nenhum fã-clube ainda.</p>")
        for g in gs:
            founder = s.val("SELECT handle FROM readers WHERE uid = ?", (g["founder_uid"],), "?")
            ms = iv.members(s, g["uid"])
            out.append(f"<p><b>{esc(g['name'])}</b><br><span class='muted'>{esc(g['description'])} · fundado por "
                       f"@{esc(founder)} em {when(g['created_sim'])} · {g['members']} membros</span><br>"
                       + ", ".join(f"<a href='leitor:{m['reader_uid']}'>@{esc(m['handle'])}</a>" for m in ms[:30])
                       + ("…" if len(ms) > 30 else "") + "</p>")
        return "".join(out)

    def page_leitores(self, s) -> str:
        total = s.val("SELECT COUNT(*) FROM readers", (), 0)
        if not total:
            return self._header("Leitores") + "<p>Nenhum perfil cadastrado. Veja Configurações.</p>"
        tiers = {r[0]: r[1] for r in s.q("SELECT tier, COUNT(*) FROM readers GROUP BY tier")}
        sub = " · ".join(f"{popm.TIER_LABELS[k]}: {tiers.get(k, 0)}" for k in ("A", "B", "C", "S"))
        out = [self._header("Leitores", f"{total} perfis fictícios. Camadas mudam com o tempo; ninguém perde o "
                                        f"histórico. {sub}"),
               "<table width='100%' cellspacing='0' cellpadding='4'>"]
        rows = s.q("SELECT r.*, (SELECT COUNT(*) FROM reader_progress rp WHERE rp.reader_uid = r.uid AND rp.status = "
                   "'concluido') AS lidos, (SELECT COUNT(*) FROM comments c WHERE c.reader_uid = r.uid) AS coms "
                   "FROM readers r ORDER BY CASE r.tier WHEN 'A' THEN 0 WHEN 'B' THEN 1 WHEN 'C' THEN 2 ELSE 3 END, "
                   "coms DESC, lidos DESC, r.handle LIMIT ?", (self.limit,))
        for r in rows:
            d = popm.decode(r)
            archs = ", ".join(a.replace("_", " ") for a in d["archetypes"])
            out.append(f"<tr><td width='30'>{avatar(d['name'], d['avatar'])}</td><td><a href='leitor:{d['uid']}'>"
                       f"<b>@{esc(d['handle'])}</b></a> {esc(d['name'])}<br><span class='muted'>{archs}</span></td>"
                       f"<td class='muted'>{popm.TIER_LABELS.get(d['tier'], '')}</td><td class='muted'>{r['lidos']} "
                       f"leituras · {r['coms']} comentários</td></tr>")
        out.append("</table>")
        if len(rows) >= self.limit:
            out.append("<p><a href='mais:'>Carregar mais</a></p>")
        return "".join(out)

    def page_leitor(self, s) -> str:
        d = popm.reader(s, self.arg)
        if not d:
            return self._header("Leitor") + "<p>Perfil não encontrado.</p>"
        out = [f"<table cellpadding='6'><tr><td>{avatar(d['name'], d['avatar'], 48)}</td><td>",
               self._header(f"@{d['handle']}", f"{esc(d['name'])} · {popm.TIER_LABELS.get(d['tier'], '')} · na "
                                               f"comunidade desde {when(d['joined_sim'])}"), "</td></tr></table>",
               f"<p>{esc(d['bio'])}</p><p class='muted'>{esc(popm.describe(d))}</p>", "<h3>Leituras</h3>"]
        for r in s.q("SELECT rp.*, p.title FROM reader_progress rp JOIN publications p ON p.uid = rp.publication_uid "
                     "WHERE rp.reader_uid = ? ORDER BY rp.started_sim", (d["uid"],)):
            pct = 100 if r["status"] == "concluido" else int(100 * r["read_upto"] / max(1, r["total"]))
            out.append(f"<a href='pub:{r['publication_uid']}'>{esc(r['title'])}</a> <span class='muted'>"
                       f"{esc(r['status'])} · {pct}%</span><br>")
        coms = s.q("SELECT c.*, p.title FROM comments c JOIN publications p ON p.uid = c.publication_uid WHERE "
                   "c.reader_uid = ? AND c.status = 'visivel' ORDER BY c.sim_time DESC LIMIT 20", (d["uid"],))
        out.append("<h3>Comentários</h3>" + ("" if coms else "<p class='muted'>Nenhum ainda.</p>"))
        for c in coms:
            out.append(f"<p><span class='muted'>{when(c['sim_time'])} em <a href='pub:{c['publication_uid']}'>"
                       f"{esc(c['title'])}</a></span><br>{esc(c['body'])}</p>")
        mems = s.q("SELECT * FROM reader_memories WHERE reader_uid = ? ORDER BY sim_time DESC LIMIT 30", (d["uid"],))
        out.append("<h3>Inspetor técnico (só para você)</h3><p class='muted'>O que este perfil guarda na memória, "
                   "com a origem. Não aparece para outros leitores.</p>")
        for mm in mems:
            out.append(f"<span class='muted'>{when(mm['sim_time'])} · {esc(mm['kind'])} · importância "
                       f"{mm['importance']:.1f}</span> — {esc(mm['text'])}<br>")
        tr = ", ".join(f"{popm.TRAIT_LABELS.get(k, k)} {v}" for k, v in sorted(d["traits"].items()))
        out.append(f"<p class='muted'>Traços (escala de design 0–100, não é diagnóstico): {esc(tr)}</p>")
        return "".join(out)

    # ---- leitura social -----------------------------------------------------------------
    def _build_reading(self) -> None:
        self.reading = QWidget()
        lay = QVBoxLayout(self.reading)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.setContentsMargins(12, 6, 12, 2)
        self.r_title = QLabel("")
        self.r_title.setProperty("role", "h3")
        row.addWidget(self.r_title, 1)
        self.r_marks = QCheckBox("Marcadores de comentário")
        self.r_marks.setChecked(True)
        self.r_marks.toggled.connect(lambda _b: self.show_reading(keep=True))
        row.addWidget(self.r_marks)
        self.r_edition = QComboBox()
        self.r_edition.activated.connect(self._edition_changed)
        row.addWidget(self.r_edition)
        lay.addLayout(row)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.r_text = Html(self)
        split.addWidget(self.r_text)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 6, 6)
        self.r_comments = Html(self)
        rl.addWidget(self.r_comments, 1)
        self.r_box = QPlainTextEdit()
        self.r_box.setPlaceholderText("Comentar como autor (é a sua opinião; não vira fato da história)")
        self.r_box.setMaximumHeight(80)
        rl.addWidget(self.r_box)
        brow = QHBoxLayout()
        self.r_send = button("Comentar", "primary", "pen-line", self._author_comment)
        brow.addStretch(1)
        brow.addWidget(self.r_send)
        rl.addLayout(brow)
        split.addWidget(right)
        split.setSizes([620, 340])
        lay.addWidget(split, 1)
        self.stack.addWidget(self.reading)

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
            self.ws.open(("community", "leitura", f"{p['uid']}|{self.r_edition.currentData()}"))

    def show_reading(self, keep: bool = False) -> None:
        s = self.ensure_store()
        p, vuid = self._current_pub()
        if not p:
            self.r_title.setText("Publicação não encontrada")
            return
        v = s.version(vuid)
        self.r_title.setText(f"{p['title']} · edição {v['number']}")
        self.r_edition.blockSignals(True)
        self.r_edition.clear()
        for e in s.versions(p["uid"]):
            self.r_edition.addItem(f"Edição {e['number']}", e["uid"])
        self.r_edition.setCurrentIndex(max(0, self.r_edition.findData(vuid)))
        self.r_edition.blockSignals(False)
        counts = {r[0]: r[1] for r in s.q("SELECT anchor_block, COUNT(*) FROM comments WHERE version_uid = ? AND "
                                         "status = 'visivel' AND anchor_block IS NOT NULL GROUP BY anchor_block",
                                         (vuid,))}
        st = self.ws.editor_style()
        out = [f"<p class='chip'>Edição publicada e congelada · {v['words']} palavras"
               f"{' · ' + esc(p['author_note']) if p['author_note'] else ''}</p>",
               f"<div style=\"font-family: '{esc(st.font)}'; font-size: {st.size:.0f}pt\">"]
        for b in s.blocks(vuid):
            n = counts.get(b["uid"], 0)
            mark = f" <a href='blk:{b['uid']}'>💬 {n}</a>" if (n and self.r_marks.isChecked()) else \
                (f" <a href='blk:{b['uid']}'>＋</a>" if self.r_marks.isChecked() else "")
            sel = f" style='background-color:{theme['accent_soft']}'" if b["uid"] == self.selected_block else ""
            if b["kind"] == "break":
                out.append(f"<p align='center'>{b['html']}</p>")
            elif b["kind"] == "h":
                out.append(f"<h3{sel}>{b['html']}{mark}</h3>")
            else:
                out.append(f"<p{sel}>{b['html']}{mark}</p>")
        out.append("</div>")
        self.r_text.show_html("".join(out), keep_scroll=keep)
        self._show_comments(s, p, vuid)

    def _show_comments(self, s, p, vuid) -> None:
        blk = self.selected_block
        out = []
        if blk:
            b = s.block(vuid, blk)
            out.append(f"<p class='muted'>Trecho selecionado: “{esc((b or {}).get('text', '')[:160])}” · "
                       f"<a href='blk:'>ver todos</a></p>")
            rows = s.q("SELECT c.*, r.handle, r.name, r.avatar FROM comments c LEFT JOIN readers r ON r.uid = c.reader_uid "
                       "WHERE c.version_uid = ? AND (c.anchor_block = ? OR c.parent_uid IN (SELECT uid FROM comments "
                       "WHERE anchor_block = ?)) ORDER BY c.sim_time", (vuid, blk, blk))
        else:
            rows = s.q("SELECT c.*, r.handle, r.name, r.avatar FROM comments c LEFT JOIN readers r ON r.uid = c.reader_uid "
                       "WHERE c.publication_uid = ? ORDER BY c.sim_time", (p["uid"],))
        st = sim.reader_stats(s, p["uid"])
        reac = sim.reaction_counts(s, p["uid"])
        rtxt = " · ".join(f"{sim.REACTIONS.get(k, k)} {n}" for k, n in reac.items())
        out.insert(0, f"<p class='muted'>{st['concluiram']} terminaram · {st['lendo']} lendo · {st['comentarios']} "
                      f"comentários{(' · ' + rtxt) if rtxt else ''}</p>")
        if not rows:
            out.append("<p class='muted'>Sem comentários aqui ainda. Isso pode ser fila pendente, leitores que ainda "
                       "não chegaram neste trecho ou simplesmente falta de interesse — nada é inventado para "
                       "preencher.</p>")
        for c in rows:
            if c["status"] != "visivel":
                out.append(f"<p class='muted'>[comentário oculto] <a href='acao:mostrar_comentario|{c['uid']}'>"
                           f"mostrar</a></p>")
                continue
            other_ed = "" if c["version_uid"] == vuid else " <span class='muted'>(sobre outra edição)</span>"
            indent = " style='margin-left:18px'" if c["parent_uid"] else ""
            tag = " <span class='muted'>· IA local</span>" if c["generator"] == "modelo" else ""
            quote = f"<br><span class='muted'>“{esc(c['anchor_excerpt'][:140])}”</span>" if c["anchor_excerpt"] and \
                c["anchor_start"] is not None else ""
            out.append(f"<p{indent}>{self._who(c['author_kind'], c['handle'], c['name'], c['avatar'], c['reader_uid'])}"
                       f" <span class='muted'>{when(c['sim_time'])}</span>{tag}{other_ed}{quote}<br>{esc(c['body'])}"
                       f"<br><span class='muted'><a href='acao:ocultar_comentario|{c['uid']}'>ocultar</a></span></p>")
        self.r_comments.show_html("".join(out))
        self.r_send.setText("Comentar neste trecho" if blk else "Comentário geral")

    def _author_comment(self) -> None:
        s = self.ensure_store()
        p, vuid = self._current_pub()
        text = self.r_box.toPlainText().strip()
        if not p or not text:
            return
        gen.author_comment(s, p["uid"], vuid, text, self.selected_block or None)
        self.r_box.clear()
        self.ws.bottom.show_message("Comentário publicado na comunidade. Leitores que leram este trecho podem "
                                    "responder quando você avançar o tempo.", 10000)
        self.show_reading(keep=True)

    # ---- composição: tópico, consulta, resposta -----------------------------------------------
    def _build_compose(self) -> None:
        self.compose = QWidget()
        lay = QVBoxLayout(self.compose)
        lay.setContentsMargins(24, 16, 24, 16)
        self.c_title = QLabel("")
        self.c_title.setProperty("role", "h2")
        lay.addWidget(self.c_title)
        hint = QLabel("Comunidade simulada · offline. O que você escreve aqui é a sua voz de autor; não altera o "
                      "manuscrito nem vira fato canônico.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        form = QFormLayout()
        self.c_work = QComboBox()
        self.c_limit = QComboBox()
        self.c_cat = QComboBox()
        self.c_subject = QLineEdit()
        self.c_pos = QComboBox()
        for k, v in pet.POSITIONS.items():
            if k != "sem_resposta":
                self.c_pos.addItem(v, k)
        self.c_public = QCheckBox("Publicar agora (desmarcado = rascunho privado)")
        self.c_public.setChecked(True)
        self.c_body = QPlainTextEdit()
        form.addRow("Obra:", self.c_work)
        form.addRow("Limite de spoiler:", self.c_limit)
        form.addRow("Categoria:", self.c_cat)
        form.addRow("Título:", self.c_subject)
        form.addRow("Posição:", self.c_pos)
        form.addRow("", self.c_public)
        form.addRow("Texto:", self.c_body)
        lay.addLayout(form, 1)
        self.c_labels = {w: form.labelForField(w) for w in (self.c_work, self.c_limit, self.c_cat, self.c_subject,
                                                            self.c_pos)}
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Cancelar", None, slot=self.ws.back))
        row.addWidget(button("Publicar", "primary", "check", self._compose_send))
        lay.addLayout(row)
        self.c_work.currentIndexChanged.connect(self._fill_limits)
        self.stack.addWidget(self.compose)

    def _fill_limits(self) -> None:
        s = self.ensure_store()
        self.c_limit.clear()
        self.c_limit.addItem("Sem limite (só quem segue a obra)", None)
        for p in s.publications(self.c_work.currentData()):
            self.c_limit.addItem(f"Quem leu até: {p['title']}", p["uid"])
        if self.c_limit.count() > 1:
            self.c_limit.setCurrentIndex(self.c_limit.count() - 1)

    def fill_compose(self) -> None:
        s = self.ensure_store()
        mode = self.page
        self.c_work.blockSignals(True)
        self.c_work.clear()
        for w in s.works():
            self.c_work.addItem(w["title"], w["uid"])
        self.c_work.blockSignals(False)
        self._fill_limits()
        self.c_cat.clear()
        cats = forum.CATEGORIES if mode == "novo_topico" else pet.CATEGORIES
        for k, v in cats.items():
            self.c_cat.addItem(v, k)
        self.c_pos.clear()
        if mode == "responder_pergunta":
            for k, v in iv.ANSWER_KINDS.items():
                self.c_pos.addItem(v, k)
            self.c_pos.addItem("Pular esta pergunta", "pulada")
        elif mode == "status_teoria":
            for k, v in th.STATUSES.items():
                self.c_pos.addItem(v, k)
            self.c_limit.clear()
            self.c_limit.addItem("Sem publicação de referência", None)
            for p in s.publications():
                self.c_limit.addItem(f"Esclarecido em: {p['title']}", p["uid"])
        else:
            for k, v in pet.POSITIONS.items():
                if k != "sem_resposta":
                    self.c_pos.addItem(v, k)
        respond_pet = mode == "responder" and str(self.arg or "").startswith("peticao:")
        free = mode in ("novo_topico", "nova_peticao", "nova_enquete", "nova_entrevista")
        vis = {self.c_work: free, self.c_limit: free or mode == "status_teoria",
               self.c_cat: mode in ("novo_topico", "nova_peticao"), self.c_subject: free,
               self.c_pos: respond_pet or mode in ("status_teoria", "responder_pergunta")}
        for w, on in vis.items():
            w.setVisible(on)
            if self.c_labels.get(w):
                self.c_labels[w].setVisible(on)
        self.c_public.setVisible(respond_pet)
        self.c_title.setText({"novo_topico": "Novo tópico", "nova_peticao": "Consulta do autor",
                              "responder": "Responder", "status_teoria": "Estado da teoria",
                              "nova_enquete": "Nova enquete", "nova_entrevista": "Abrir entrevista",
                              "responder_pergunta": "Responder pergunta (fica privada até você publicar)"}[mode])
        self.c_body.setPlaceholderText("Uma opção por linha. Opcional: “Opção | tema” (tema: misterio, romance, "
                                       "batalhas, emocao, universo…)" if mode == "nova_enquete" else
                                       "Motivo (aparece como declaração do autor)" if mode == "status_teoria" else
                                       "1ª linha: temas permitidos (opcional) · 2ª linha: temas proibidos, separados "
                                       "por vírgula" if mode == "nova_entrevista" else "")
        self.c_subject.clear()
        self.c_body.clear()

    def _compose_send(self) -> None:
        s = self.ensure_store()
        body = self.c_body.toPlainText().strip()
        try:
            if self.page == "novo_topico":
                uid = forum.create_thread(s, self.c_work.currentData(), self.c_subject.text(), body,
                                          category=self.c_cat.currentData(), publication_uid=self.c_limit.currentData())
                self.ws.open(("community", "topico", uid))
            elif self.page == "nova_peticao":
                uid = pet.create(s, self.c_work.currentData(), self.c_subject.text(), body, category=self.c_cat.currentData(),
                                 publication_uid=self.c_limit.currentData(), origin_kind="autor")
                self.ws.open(("community", "peticao", uid))
            elif self.page == "status_teoria":
                th.set_status(s, self.arg, self.c_pos.currentData(), body, "autor", self.c_limit.currentData())
                self.ws.open(("community", "teoria", self.arg))
            elif self.page == "nova_entrevista":
                lines = body.splitlines() + ["", ""]
                uid = iv.create_interview(s, self.c_work.currentData(), self.c_subject.text(),
                                          publication_uid=self.c_limit.currentData(), allowed=lines[0], forbidden=lines[1])
                self.ws.open(("community", "entrevista", uid))
            elif self.page == "responder_pergunta":
                q = s.one("SELECT interview_uid FROM interview_questions WHERE uid = ?", (self.arg,))
                iv.answer(s, self.arg, body, self.c_pos.currentData())
                self.ws.open(("community", "entrevista", q["interview_uid"]))
            elif self.page == "nova_enquete":
                opts = []
                for line in body.splitlines():
                    label, _, theme = line.partition("|")
                    if label.strip():
                        opts.append((label.strip(), theme.strip().lower()))
                th.create_poll(s, self.c_work.currentData(), self.c_subject.text(), opts,
                               publication_uid=self.c_limit.currentData())
                self.ws.open(("community", "enquetes"))
            elif self.page == "responder":
                kind, _, uid = str(self.arg).partition(":")
                if kind == "peticao":
                    pet.respond(s, uid, self.c_pos.currentData(), body, self.c_public.isChecked())
                    self.ws.open(("community", "peticao", uid))
                else:
                    forum.add_post(s, self.arg, body)
                    self.ws.open(("community", "topico", self.arg))
        except ValueError as exc:
            error(self, "Não foi possível publicar", str(exc).capitalize() + ".")

    # ---- configuração -------------------------------------------------------------------
    def _build_config(self) -> None:
        self.config_page = QWidget()
        lay = QVBoxLayout(self.config_page)
        lay.setContentsMargins(24, 16, 24, 16)
        t = QLabel("Configurações da comunidade")
        t.setProperty("role", "h2")
        lay.addWidget(t)
        self.cfg_info = QLabel("")
        self.cfg_info.setWordWrap(True)
        self.cfg_info.setProperty("role", "hint")
        lay.addWidget(self.cfg_info)
        form = QFormLayout()
        self.cfg_pop = QComboBox()
        for n in (50, 300, 1000, 5000):
            self.cfg_pop.addItem(f"{n} perfis" + (" (experimental: medir antes)" if n > 1000 else ""), n)
        prow = QHBoxLayout()
        prow.addWidget(self.cfg_pop)
        prow.addWidget(button("Cadastrar / completar", None, "users", self._create_population))
        form.addRow("População:", prow)
        self.cfg_budget = QSpinBox()
        self.cfg_budget.setRange(0, 200)
        self.cfg_depth = QSpinBox()
        self.cfg_depth.setRange(0, 6)
        form.addRow("Textos por avanço (orçamento):", self.cfg_budget)
        form.addRow("Profundidade máxima de respostas:", self.cfg_depth)
        self.cfg_ai = QCheckBox("Escrever comentários, mensagens e petições com IA local")
        form.addRow("", self.cfg_ai)
        airow = QHBoxLayout()
        self.cfg_ai_status = QLabel("")
        self.cfg_ai_status.setWordWrap(True)
        airow.addWidget(self.cfg_ai_status, 1)
        airow.addWidget(button("Baixar e ligar a IA local (um clique)…", "primary", "download", self._open_local_ai))
        form.addRow("IA do NÓRIA:", airow)
        self.cfg_managed = QCheckBox("Usar a IA local instalada pelo NÓRIA (recomendado)")
        form.addRow("", self.cfg_managed)
        self.cfg_url = QLineEdit()
        self.cfg_model = QLineEdit()
        self.cfg_model.setPlaceholderText("opcional (o servidor usa o modelo carregado)")
        self.cfg_ctx = QSpinBox()
        self.cfg_ctx.setRange(2000, 60000)
        self.cfg_ctx.setSingleStep(1000)
        self.cfg_temp = QDoubleSpinBox()
        self.cfg_temp.setRange(0.0, 1.5)
        self.cfg_temp.setSingleStep(0.1)
        form.addRow("Outro servidor local:", self.cfg_url)
        form.addRow("Modelo:", self.cfg_model)
        form.addRow("Texto da obra por pedido (caracteres):", self.cfg_ctx)
        form.addRow("Temperatura:", self.cfg_temp)
        trow = QHBoxLayout()
        trow.addWidget(button("Testar conexão", None, "refresh-cw", self._test_ai))
        self.cfg_test = QLabel("")
        self.cfg_test.setWordWrap(True)
        trow.addWidget(self.cfg_test, 1)
        form.addRow("", trow)
        lay.addLayout(form)
        help_ = QLabel("Como ligar a IA local (opcional): instale o llama.cpp e rode, por exemplo,\n"
                       "llama-server -m seu-modelo.gguf --port 8080 -c 8192\n"
                       "Só endereços deste computador são aceitos. Sem IA, os leitores leem, reagem, seguem obras e "
                       "assinam petições por regras — mas não escrevem textos (nada é inventado no lugar).")
        help_.setProperty("role", "hint")
        help_.setWordWrap(True)
        help_.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(help_)
        row = QHBoxLayout()
        row.addWidget(button("Salvar configurações", "primary", "check", self._save_config))
        row.addWidget(button("Fazer backup da comunidade", None, "shield-check", self._backup))
        row.addWidget(button("Cancelar textos na fila", "ghost", "x", self._cancel_jobs))
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        self.stack.addWidget(self.config_page)

    def fill_config(self) -> None:
        s = self.ensure_store()
        n = s.val("SELECT COUNT(*) FROM readers", (), 0)
        self.cfg_info.setText(f"Arquivo: {s.path}\n{n} perfis cadastrados · semente {s.clock()['seed']}. "
                              "Comunidade simulada e local: nenhuma pessoa real, nada na internet.")
        self.cfg_budget.setValue(int(sim.setting(s, "orcamento_por_avanco") or 12))
        self.cfg_depth.setValue(int(sim.setting(s, "profundidade_respostas") or 2))
        self.cfg_ai.setChecked(sim.setting(s, "ia_ativa") == "1")
        from ...services import local_ai
        st = local_ai.load_state()
        self.cfg_ai_status.setText(
            (f"Pronta: {Path(st['model']).name} ({st.get('server_kind', 'cpu')})" + (" · ligada agora" if
                                                                                     local_ai.running() else
                                                                                     " · liga sozinha quando precisar"))
            if local_ai.ready() else "Não instalada. Um clique baixa o programa e o modelo (cerca de 5 GB).")
        self.cfg_managed.setChecked(bool(self.ws.config.get("ia_local_gerenciada")) or not s.meta("ia_url"))
        self.cfg_managed.setEnabled(local_ai.ready())
        self.cfg_url.setText(s.meta("ia_url", "http://127.0.0.1:8080"))
        self.cfg_model.setText(s.meta("ia_modelo", ""))
        self.cfg_ctx.setValue(int(s.meta("ia_contexto_chars", str(gen.CONTEXT_CHARS)) or gen.CONTEXT_CHARS))
        self.cfg_temp.setValue(float(s.meta("ia_temperatura", "0.8") or 0.8))
        idx = self.cfg_pop.findData(max(50, n) if n in (50, 300, 1000, 5000) else 300)
        self.cfg_pop.setCurrentIndex(max(0, idx))

    def _save_config(self) -> None:
        s = self.ensure_store()
        from ...community.provider import ProviderError, check_loopback
        try:
            url = check_loopback(self.cfg_url.text() or "http://127.0.0.1:8080")
        except ProviderError as exc:
            error(self, "Endereço não aceito", str(exc))
            return
        with s.tx():
            sim.set_setting(s, "orcamento_por_avanco", self.cfg_budget.value())
            sim.set_setting(s, "profundidade_respostas", self.cfg_depth.value())
            sim.set_setting(s, "ia_ativa", "1" if self.cfg_ai.isChecked() else "0")
            s.set_meta("ia_url", url)
            s.set_meta("ia_modelo", self.cfg_model.text().strip())
            s.set_meta("ia_contexto_chars", self.cfg_ctx.value())
            s.set_meta("ia_temperatura", f"{self.cfg_temp.value():.2f}")
        self.ws.config.set("ia_local_gerenciada", self.cfg_managed.isChecked())
        self.ws.bottom.show_message("Configurações da comunidade salvas.")
        self.refresh()

    def _open_local_ai(self) -> None:
        self.ws.main.local_ai()
        from ...services import local_ai
        if local_ai.ready():
            s = self.ensure_store()
            sim.set_setting(s, "ia_ativa", "1")  # o autor acabou de pedir a IA: liga a escrita dos leitores
            self.ws.config.set("ia_local_gerenciada", True)
        self.fill_config()

    def _test_ai(self) -> None:
        from ...community.provider import LocalProvider, ProviderConfig, ProviderError
        from ...services import local_ai
        if self.cfg_managed.isChecked() and local_ai.ready():
            self.ws.main.local_ai()  # o diálogo da IA tem o teste completo (liga, pergunta e mede)
            return
        try:
            prov = LocalProvider(ProviderConfig(url=self.cfg_url.text(), model=self.cfg_model.text()))
            self.cfg_test.setText(prov.test())
        except ProviderError as exc:
            self.cfg_test.setText(f"Sem conexão: {exc}")

    def _create_population(self) -> None:
        s = self.ensure_store()
        n = int(self.cfg_pop.currentData())
        have = s.val("SELECT COUNT(*) FROM readers", (), 0)
        if n <= have:
            info(self, "População", f"Já existem {have} perfis. Perfis nunca são apagados para diminuir a população.")
            return
        if n > 1000 and not confirm(self, "Escala experimental", "Acima de 1.000 perfis o desempenho ainda não foi "
                                                                  "medido no seu notebook. Continuar?", "Continuar"):
            return
        added = popm.create_population(s, n)
        info(self, "População", f"{added} perfis fictícios cadastrados (total {n}). Eles começam a descobrir as obras "
                                "conforme você avança o tempo.")
        self.refresh()

    def _backup(self) -> None:
        path = cl.backup(self.ensure_store(), self.ws.config)
        self.ws.bottom.show_message(f"Backup da comunidade: {path}", 10000)

    def _cancel_jobs(self) -> None:
        n = gen.cancel_all(self.ensure_store())
        self.ws.bottom.show_message(f"{n} textos removidos da fila (nada foi publicado).")
        self.refresh()

    def on_project_event(self, topic: str, data: dict) -> None:
        if topic == "publications" and self.isVisible():
            QTimer.singleShot(0, self, self.refresh)
