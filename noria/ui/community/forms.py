"""Formulários da comunidade (tópico, comunicado, consulta, resposta, enquete, entrevista, debate, leitura coletiva)
e Configurações (população, IA local, criações dos fãs, notificações)."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

from ...community import culture, forum, generation as gen, interviews as iv, petitions as pet
from ...community import population as popm, simulation as sim, theories as th
from ...services import community_link as cl
from ..kit import Card, Page, label, pbutton
from ..widgets import confirm, error, info
from .common import ENV, author_profile, avatar_for

TITLES = {"novo_topico": "Novo tópico", "nova_peticao": "Consulta do autor", "responder": "Responder",
          "status_teoria": "Situação da teoria", "nova_enquete": "Nova enquete", "nova_entrevista": "Abrir entrevista",
          "responder_pergunta": "Responder pergunta (fica privada até você publicar)",
          "comunicado": "Comunicado do autor", "novo_debate": "Novo debate", "nova_sessao": "Nova leitura coletiva",
          "novo_evento": "Novo evento"}
HINTS = {"comunicado": "Anuncie obras, capítulos e novidades. Aparece em Notícias como declaração autoral.",
         "status_teoria": "Confirmar e refutar exigem apontar a publicação que esclarece. O texto da teoria nunca é "
                          "alterado.",
         "novo_debate": "Power Scaling: dois personagens e as condições do confronto. Debate: duas interpretações. Só "
                        "quem leu até o limite argumenta.",
         "nova_sessao": "Quem acompanha a obra pode entrar. Entrar não marca nada como lido.",
         "novo_evento": "Leitores que acompanham a obra decidem entrar. Cada tipo tem um efeito concreto e "
                        "registrado (veja abaixo do tipo). Textos só surgem com a IA local, dentro do orçamento. "
                        "Começo e fim seguem o relógio da comunidade.",
         "responder_pergunta": "Sua resposta fica como rascunho privado até você publicar a entrevista."}


class FormsMixin:
    # ---- composição -----------------------------------------------------------------------------------------
    def _build_compose(self) -> None:
        self.compose = Page(max_width=760)
        card = Card("social", margins=(22, 18, 22, 18), spacing=10)
        top = QHBoxLayout()
        self.c_avatar_box = QHBoxLayout()
        top.addLayout(self.c_avatar_box)
        self.c_title = label("", "h2")
        top.addWidget(self.c_title, 1)
        card.lay.addLayout(top)
        self.c_hint = label("Comunidade simulada · offline. O que você escreve aqui é a sua voz de autor; não altera o "
                            "manuscrito nem vira fato canônico.", "hint", wrap=True)
        card.lay.addWidget(self.c_hint)
        form = QFormLayout()
        form.setSpacing(10)
        self.c_work = QComboBox()
        self.c_limit = QComboBox()
        self.c_cat = QComboBox()
        self.c_kind = QComboBox()
        self.c_kind.addItem("Power Scaling (confronto)", "confronto")
        self.c_kind.addItem("Debate de interpretação", "interpretacao")
        self.c_subject = QLineEdit()
        self.c_side_a = QLineEdit()
        self.c_side_b = QLineEdit()
        self.c_cond = QLineEdit()
        self.c_cond.setPlaceholderText("Ex.: sem ajuda de aliados; só o que foi mostrado até o capítulo")
        self.c_first = QSpinBox()
        self.c_last = QSpinBox()
        for sp in (self.c_first, self.c_last):
            sp.setRange(1, 999)
        self.c_reread = QCheckBox("Releitura (referências posteriores permitidas)")
        self.c_evkind = QComboBox()
        from ...community import events as evm
        for k, v in evm.EVENT_KINDS.items():
            self.c_evkind.addItem(v["label"], k)
        self.c_ckind = QComboBox()
        for k, v in culture.CREATION_TYPES.items():
            if k != "misterio":
                self.c_ckind.addItem(v["label"], k)
        self.c_launch = QComboBox()
        self.c_launch.setToolTip("O capítulo que o lançamento divulga")
        self.c_evinfo = QLabel("")
        self.c_evinfo.setWordWrap(True)
        self.c_evinfo.setProperty("role", "small")
        self.c_start = QSpinBox()
        self.c_start.setRange(0, 30)
        self.c_start.setSuffix(" dia(s) a partir de agora")
        self.c_days = QSpinBox()
        self.c_days.setRange(1, 30)
        self.c_days.setValue(3)
        self.c_days.setSuffix(" dia(s)")
        self.c_evkind.currentIndexChanged.connect(self._event_kind_changed)
        self.c_pos = QComboBox()
        self.c_public = QCheckBox("Publicar agora (desmarcado = rascunho privado)")
        self.c_public.setChecked(True)
        self.c_body = QPlainTextEdit()
        self.c_body.setProperty("kind", "composer")
        self.c_body.setMinimumHeight(160)
        rows = [("Obra:", self.c_work), ("Tipo:", self.c_kind), ("Evento:", self.c_evkind), ("", self.c_evinfo),
                ("Criação do concurso:", self.c_ckind), ("Capítulo lançado:", self.c_launch),
                ("Começa em:", self.c_start), ("Duração:", self.c_days),
                ("Limite de spoiler:", self.c_limit),
                ("Categoria:", self.c_cat), ("Título:", self.c_subject), ("Lado A:", self.c_side_a),
                ("Lado B:", self.c_side_b), ("Condições:", self.c_cond), ("Do capítulo:", self.c_first),
                ("Até o capítulo:", self.c_last), ("", self.c_reread), ("Posição:", self.c_pos), ("", self.c_public),
                ("Texto:", self.c_body)]
        for text, w in rows:
            form.addRow(text, w)
        card.lay.addLayout(form)
        self.c_labels = {w: form.labelForField(w) for _t, w in rows}
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(pbutton("Cancelar", "ghost", None, self.ws.back, env=ENV))
        self.c_send = pbutton("Publicar", "primary", "send", self._compose_send, env=ENV)
        row.addWidget(self.c_send)
        card.lay.addLayout(row)
        self.compose.add(card)
        self.compose.finish()
        self.c_work.currentIndexChanged.connect(self._fill_limits)
        self.stack.addWidget(self.compose)

    def _event_kind_changed(self) -> None:
        from ...community import events as evm
        ev = self.page == "novo_evento"
        kind = self.c_evkind.currentData()
        for w, on in ((self.c_ckind, ev and kind == "concurso"), (self.c_launch, ev and kind == "lancamento"),
                      (self.c_evinfo, ev)):
            w.setVisible(on)
            if self.c_labels.get(w):
                self.c_labels[w].setVisible(on)
        self.c_evinfo.setText(evm.EVENT_KINDS.get(kind, {}).get("effect", ""))

    def _fill_limits(self) -> None:
        s = self.ensure_store()
        self.c_limit.clear()
        self.c_limit.addItem("Sem limite (quem segue a obra)", None)
        pubs = s.publications(self.c_work.currentData())
        for p in pubs:
            self.c_limit.addItem(f"Quem leu até: {p['title']}", p["uid"])
        if self.c_limit.count() > 1:
            self.c_limit.setCurrentIndex(self.c_limit.count() - 1)
        self.c_launch.clear()
        for p in reversed(pubs):
            self.c_launch.addItem(p["title"], p["uid"])
        n = max(1, len(pubs))
        self.c_first.setMaximum(n)
        self.c_last.setMaximum(n)
        self.c_last.setValue(n)

    def fill_compose(self) -> None:
        s = self.ensure_store()
        mode = self.page
        while self.c_avatar_box.count():
            it = self.c_avatar_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.c_avatar_box.addWidget(avatar_for(author_profile(s), 36))
        self.c_work.blockSignals(True)
        self.c_work.clear()
        for w in s.works():
            self.c_work.addItem(w["title"], w["uid"])
        cur = self.current_work()
        if cur:
            self.c_work.setCurrentIndex(max(0, self.c_work.findData(cur)))
        self.c_work.blockSignals(False)
        self._fill_limits()
        self.c_cat.clear()
        cats = forum.CATEGORIES if mode in ("novo_topico", "comunicado") else pet.CATEGORIES
        for k, v in cats.items():
            self.c_cat.addItem(v, k)
        if mode == "comunicado":
            self.c_cat.setCurrentIndex(max(0, self.c_cat.findData("anuncios")))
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
        if mode == "novo_debate":
            self.c_kind.setCurrentIndex(max(0, self.c_kind.findData(self.arg or "confronto")))
        respond_pet = mode == "responder" and str(self.arg or "").startswith("peticao:")
        free = mode in ("novo_topico", "nova_peticao", "nova_enquete", "nova_entrevista", "comunicado", "novo_debate",
                        "nova_sessao", "novo_evento")
        ev = mode == "novo_evento"
        vis = {self.c_work: free, self.c_limit: (free and mode not in ("comunicado", "nova_sessao", "novo_evento")) or
               mode == "status_teoria", self.c_cat: mode in ("novo_topico", "nova_peticao"),
               self.c_evkind: ev, self.c_ckind: ev and self.c_evkind.currentData() == "concurso",
               self.c_launch: ev and self.c_evkind.currentData() == "lancamento", self.c_evinfo: ev,
               self.c_start: ev, self.c_days: ev,
               self.c_subject: free, self.c_pos: respond_pet or mode in ("status_teoria", "responder_pergunta"),
               self.c_kind: mode == "novo_debate", self.c_side_a: mode == "novo_debate",
               self.c_side_b: mode == "novo_debate", self.c_cond: mode == "novo_debate",
               self.c_first: mode == "nova_sessao", self.c_last: mode == "nova_sessao",
               self.c_reread: mode == "nova_sessao", self.c_public: respond_pet,
               self.c_body: mode not in ("novo_debate", "nova_sessao")}
        for w, on in vis.items():
            w.setVisible(on)
            if self.c_labels.get(w):
                self.c_labels[w].setVisible(on)
        if ev:
            self._event_kind_changed()
        self.c_title.setText(TITLES[mode])
        self.c_hint.setText(HINTS.get(mode, "Comunidade simulada · offline. O que você escreve aqui é a sua voz de "
                                            "autor; não altera o manuscrito nem vira fato canônico."))
        self.c_subject.setPlaceholderText({"nova_enquete": "A pergunta da enquete", "novo_debate": "A pergunta do "
                                           "debate (ex.: Quem venceria?)", "nova_sessao": "Nome da sessão",
                                           "novo_evento": "Nome do evento (ex.: Maratona de dezembro)"}
                                          .get(mode, "Título"))
        self.c_body.setPlaceholderText("Uma opção por linha. Opcional: “Opção | tema” (tema: misterio, romance, "
                                       "batalhas, emocao, universo…)" if mode == "nova_enquete" else
                                       "Motivo (aparece como declaração do autor)" if mode == "status_teoria" else
                                       "1ª linha: temas permitidos (opcional) · 2ª linha: temas proibidos, separados "
                                       "por vírgula" if mode == "nova_entrevista" else "")
        self.c_send.setText("Salvar" if mode in ("responder_pergunta", "status_teoria") else "Publicar")
        for w in (self.c_subject, self.c_side_a, self.c_side_b, self.c_cond):
            w.clear()
        self.c_body.clear()
        self.c_reread.setChecked(False)

    def _compose_send(self) -> None:
        s = self.ensure_store()
        body = self.c_body.toPlainText().strip()
        try:
            if self.page in ("novo_topico", "comunicado"):
                uid = forum.create_thread(s, self.c_work.currentData(), self.c_subject.text(), body,
                                          category="anuncios" if self.page == "comunicado" else self.c_cat.currentData(),
                                          publication_uid=None if self.page == "comunicado" else
                                          self.c_limit.currentData())
                self.go("topico", uid)
            elif self.page == "nova_peticao":
                uid = pet.create(s, self.c_work.currentData(), self.c_subject.text(), body,
                                 category=self.c_cat.currentData(), publication_uid=self.c_limit.currentData(),
                                 origin_kind="autor")
                self.go("peticao", uid)
            elif self.page == "status_teoria":
                th.set_status(s, self.arg, self.c_pos.currentData(), body, "autor", self.c_limit.currentData())
                self.go("teoria", self.arg)
            elif self.page == "nova_entrevista":
                lines = body.splitlines() + ["", ""]
                uid = iv.create_interview(s, self.c_work.currentData(), self.c_subject.text(),
                                          publication_uid=self.c_limit.currentData(), allowed=lines[0],
                                          forbidden=lines[1])
                self.go("entrevista", uid)
            elif self.page == "responder_pergunta":
                q = s.one("SELECT interview_uid FROM interview_questions WHERE uid = ?", (self.arg,))
                iv.answer(s, self.arg, body, self.c_pos.currentData())
                self.go("entrevista", q["interview_uid"])
            elif self.page == "nova_enquete":
                opts = []
                for line in body.splitlines():
                    text, _, tema = line.partition("|")
                    if text.strip():
                        opts.append((text.strip(), tema.strip().lower()))
                th.create_poll(s, self.c_work.currentData(), self.c_subject.text(), opts,
                               publication_uid=self.c_limit.currentData())
                self.go("enquetes")
            elif self.page == "novo_debate":
                uid = culture.create_debate(s, self.c_work.currentData(), self.c_subject.text(), self.c_side_a.text(),
                                            self.c_side_b.text(), kind=self.c_kind.currentData(),
                                            publication_uid=self.c_limit.currentData(), conditions=self.c_cond.text())
                self.go("debate", uid)
            elif self.page == "novo_evento":
                from ...community import events as evm
                uid = evm.create_event(s, self.c_work.currentData(), self.c_evkind.currentData(),
                                       self.c_subject.text(), body, starts_in_days=self.c_start.value(),
                                       days=self.c_days.value(), creation_kind=self.c_ckind.currentData()
                                       if self.c_evkind.currentData() == "concurso" else None,
                                       publication_uid=self.c_launch.currentData()
                                       if self.c_evkind.currentData() == "lancamento" else None)
                self.go("evento", uid)
            elif self.page == "nova_sessao":
                a, b = sorted((self.c_first.value(), self.c_last.value()))
                culture.create_session(s, self.c_work.currentData(), self.c_subject.text() or "Leitura coletiva",
                                       a, b, self.c_reread.isChecked())
                self.go("leitura_coletiva")
            elif self.page == "responder":
                kind, _, uid = str(self.arg).partition(":")
                if kind == "peticao":
                    pet.respond(s, uid, self.c_pos.currentData(), body, self.c_public.isChecked())
                    self.go("peticao", uid)
                else:
                    forum.add_post(s, self.arg, body)
                    self.go("topico", self.arg)
        except ValueError as exc:
            error(self, "Não foi possível publicar", str(exc).capitalize() + ".")

    # ---- configurações -----------------------------------------------------------------------------------
    def _build_config(self) -> None:
        self.config_page = Page(max_width=860)
        pg = self.config_page
        title = label("Configurações da comunidade", "h1")
        pg.add(title)
        self.cfg_info = label("", "hint", wrap=True, selectable=True)
        pg.add(self.cfg_info)
        # população
        c1 = Card("social", margins=(18, 14, 18, 14), spacing=8)
        c1.lay.addWidget(label("Leitores", "h3"))
        c1.lay.addWidget(label("Perfis fictícios com personalidade, memória e ritmo próprios. Nunca são apagados para "
                               "diminuir a população.", "small", wrap=True))
        f1 = QFormLayout()
        self.cfg_pop = QComboBox()
        for n in (50, 300, 1000, 5000):
            self.cfg_pop.addItem(f"{n} perfis" + (" (experimental: medir antes)" if n > 1000 else ""), n)
        prow = QHBoxLayout()
        prow.addWidget(self.cfg_pop, 1)
        prow.addWidget(pbutton("Cadastrar / completar", None, "users", self._create_population, env=ENV))
        f1.addRow("População:", prow)
        self.cfg_budget = QSpinBox()
        self.cfg_budget.setRange(0, 200)
        self.cfg_depth = QSpinBox()
        self.cfg_depth.setRange(0, 6)
        f1.addRow("Textos por avanço (orçamento):", self.cfg_budget)
        f1.addRow("Profundidade máxima de respostas:", self.cfg_depth)
        c1.lay.addLayout(f1)
        pg.add(c1)
        # IA
        c2 = Card("social", margins=(18, 14, 18, 14), spacing=8)
        c2.lay.addWidget(label("IA local", "h3"))
        self.cfg_ai = QCheckBox("Leitores escrevem comentários, mensagens, teorias e criações com a IA local")
        c2.lay.addWidget(self.cfg_ai)
        self.cfg_autogen = QCheckBox("Escrever sozinho, sem precisar clicar em “Gerar textos” (um texto por vez, em "
                                     "segundo plano)")
        c2.lay.addWidget(self.cfg_autogen)
        airow = QHBoxLayout()
        self.cfg_ai_status = label("", "small", wrap=True)
        airow.addWidget(self.cfg_ai_status, 1)
        airow.addWidget(pbutton("Baixar e ligar a IA local (um clique)…", "primary", "download", self._open_local_ai,
                                env=ENV))
        c2.lay.addLayout(airow)
        self.cfg_managed = QCheckBox("Usar a IA local instalada pelo NÓRIA (recomendado)")
        c2.lay.addWidget(self.cfg_managed)
        f2 = QFormLayout()
        self.cfg_url = QLineEdit()
        self.cfg_model = QLineEdit()
        self.cfg_model.setPlaceholderText("opcional (o servidor usa o modelo carregado)")
        self.cfg_ctx = QSpinBox()
        self.cfg_ctx.setRange(2000, 60000)
        self.cfg_ctx.setSingleStep(1000)
        self.cfg_temp = QDoubleSpinBox()
        self.cfg_temp.setRange(0.0, 1.5)
        self.cfg_temp.setSingleStep(0.1)
        f2.addRow("Outro servidor local:", self.cfg_url)
        f2.addRow("Modelo:", self.cfg_model)
        f2.addRow("Texto da obra por pedido (caracteres):", self.cfg_ctx)
        f2.addRow("Temperatura:", self.cfg_temp)
        c2.lay.addLayout(f2)
        trow = QHBoxLayout()
        trow.addWidget(pbutton("Testar conexão", None, "refresh-cw", self._test_ai, env=ENV))
        self.cfg_test = label("", "small", wrap=True)
        trow.addWidget(self.cfg_test, 1)
        c2.lay.addLayout(trow)
        c2.lay.addWidget(label("Só endereços deste computador são aceitos. Sem IA, os leitores leem, reagem, seguem "
                               "obras e assinam petições por regras — mas não escrevem textos (nada é inventado no "
                               "lugar).", "hint", wrap=True))
        pg.add(c2)
        # criações
        c3 = Card("social", margins=(18, 14, 18, 14), spacing=6)
        c3.lay.addWidget(label("Criações dos fãs", "h3"))
        c3.lay.addWidget(label("Sempre rotuladas (opinião, humor, não canônico). Desligue o que não quiser ver.",
                               "small", wrap=True))
        self.cfg_types: dict[str, QCheckBox] = {}
        for k, t in culture.CREATION_TYPES.items():
            cb = QCheckBox(f"{t['label']} — {t['tag']}")
            self.cfg_types[k] = cb
            c3.lay.addWidget(cb)
        pg.add(c3)
        # notificações
        c4 = Card("social", margins=(18, 14, 18, 14), spacing=6)
        c4.lay.addWidget(label("Notificações", "h3"))
        c4.lay.addWidget(label("Avisos discretos, nunca cobranças: sem punição por ausência, sem perda de progresso.",
                               "small", wrap=True))
        self.cfg_notif: dict[str, QCheckBox] = {}
        grid = QHBoxLayout()
        cols = [QVBoxLayout(), QVBoxLayout()]
        for i, (k, t) in enumerate(self.NOTIF_KINDS.items()):
            cb = QCheckBox(t)
            self.cfg_notif[k] = cb
            cols[i % 2].addWidget(cb)
        for c in cols:
            grid.addLayout(c, 1)
        c4.lay.addLayout(grid)
        self.cfg_silent = QCheckBox("Modo silencioso (sem avisos na tela nem contador)")
        c4.lay.addWidget(self.cfg_silent)
        pg.add(c4)
        row = QHBoxLayout()
        row.addWidget(pbutton("Salvar configurações", "primary", "check", self._save_config, env=ENV))
        row.addWidget(pbutton("Backup da comunidade", None, "shield-check", self._backup, env=ENV))
        row.addWidget(pbutton("Restaurar um backup…", None, "archive-restore", self._restore, env=ENV))
        row.addWidget(pbutton("Cancelar textos na fila", "ghost", "x", self._cancel_jobs, env=ENV))
        row.addStretch(1)
        pg.add_layout(row)
        pg.finish()
        self.stack.addWidget(self.config_page)

    def fill_config(self) -> None:
        s = self.ensure_store()
        n = s.val("SELECT COUNT(*) FROM readers", (), 0)
        self.cfg_info.setText(f"Comunidade simulada e local: nenhuma pessoa real, nada na internet. {n} perfis "
                              f"cadastrados · semente {s.clock()['seed']}.\nArquivo: {s.path}")
        self.cfg_budget.setValue(int(sim.setting(s, "orcamento_por_avanco") or 12))
        self.cfg_depth.setValue(int(sim.setting(s, "profundidade_respostas") or 2))
        self.cfg_ai.setChecked(sim.setting(s, "ia_ativa") == "1")
        self.cfg_autogen.setChecked(sim.setting(s, "gerar_sozinho") == "1")
        from ...services import local_ai
        st = local_ai.load_state()
        self.cfg_ai_status.setText(
            (f"Pronta: {Path(st['model']).name} ({st.get('server_kind', 'cpu')})" +
             (" · ligada agora" if local_ai.running() else " · liga sozinha quando precisar"))
            if local_ai.ready() else "Não instalada. Um clique baixa o programa e o modelo (cerca de 5 GB).")
        self.cfg_managed.setChecked(bool(self.ws.config.get("ia_local_gerenciada")) or not s.meta("ia_url"))
        self.cfg_managed.setEnabled(local_ai.ready())
        self.cfg_url.setText(s.meta("ia_url", "http://127.0.0.1:8080"))
        self.cfg_model.setText(s.meta("ia_modelo", ""))
        self.cfg_ctx.setValue(int(s.meta("ia_contexto_chars", str(gen.CONTEXT_CHARS)) or gen.CONTEXT_CHARS))
        self.cfg_temp.setValue(float(s.meta("ia_temperatura", "0.8") or 0.8))
        idx = self.cfg_pop.findData(max(50, n) if n in (50, 300, 1000, 5000) else 300)
        self.cfg_pop.setCurrentIndex(max(0, idx))
        on = culture.enabled_types(s)
        for k, cb in self.cfg_types.items():
            cb.setChecked(k in on)
        prefs = self.notif_prefs(s)
        for k, cb in self.cfg_notif.items():
            cb.setChecked(prefs.get(k, True))
        self.cfg_silent.setChecked(s.meta("notif_silencio", "0") == "1")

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
            sim.set_setting(s, "gerar_sozinho", "1" if self.cfg_autogen.isChecked() else "0")
            s.set_meta("ia_url", url)
            s.set_meta("ia_modelo", self.cfg_model.text().strip())
            s.set_meta("ia_contexto_chars", self.cfg_ctx.value())
            s.set_meta("ia_temperatura", f"{self.cfg_temp.value():.2f}")
            s.set_meta("criacoes", ",".join(k for k, cb in self.cfg_types.items() if cb.isChecked()) or "nenhuma")
            s.set_meta("notif_prefs", json.dumps({k: cb.isChecked() for k, cb in self.cfg_notif.items()}))
            s.set_meta("notif_silencio", "1" if self.cfg_silent.isChecked() else "0")
            s.set_meta("notif_processamento", "1" if self.cfg_notif["processamento"].isChecked() else "0")
        self.ws.config.set("ia_local_gerenciada", self.cfg_managed.isChecked())
        self.nav.rebuild()
        self.toast("Configurações da comunidade salvas.")
        self.refresh()

    def _open_local_ai(self) -> None:
        self.ws.main.local_ai()
        from ...services import local_ai
        if local_ai.ready():
            s = self.ensure_store()
            sim.set_setting(s, "ia_ativa", "1")  # o autor acabou de pedir a IA: liga a escrita dos leitores
            self.ws.config.set("ia_local_gerenciada", True)
        if self.page == "config":
            self.fill_config()
        else:
            self.refresh(keep_scroll=True)

    def _test_ai(self) -> None:
        from ...community.provider import LocalProvider, ProviderConfig, ProviderError
        from ...services import local_ai
        if self.cfg_managed.isChecked() and local_ai.ready():
            self.ws.main.local_ai()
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
        self.toast(f"Backup da comunidade: {path}", 9000)

    def _restore(self) -> None:
        """Escolher uma cópia e voltar a ela. A comunidade atual é guardada antes; o manuscrito nunca é tocado."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QListWidget, QListWidgetItem
        from datetime import datetime
        if self.worker is not None or self._adv_worker is not None:
            info(self, "Restaurar", "Espere a geração de textos ou o avanço do tempo terminar (ou pare a geração).")
            return
        items = cl.list_backups(self.ws.config)
        if not items:
            info(self, "Restaurar", "Ainda não há cópias da comunidade. Elas são feitas ao sair do NÓRIA e pelo botão "
                                    "“Backup da comunidade”.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Restaurar a comunidade")
        lay = QVBoxLayout(dlg)
        lay.addWidget(label("Escolha a cópia. A comunidade de agora é guardada antes, então dá para voltar atrás. "
                            "Seus textos e publicações no projeto não mudam.", "small", wrap=True))
        lst = QListWidget()
        for it in items:
            when_ = datetime.fromtimestamp(it["mtime"]).strftime("%d/%m/%Y %H:%M")
            kind = ("antes de restaurar" if it["name"].startswith("seguranca-") else
                    "antes de atualizar" if "antes-da-v" in it["name"] else "cópia")
            txt = (f"{when_} · {kind} · {it['readers']} perfis · {it['size'] / 1e6:.1f} MB" if it["ok"]
                   else f"{when_} · {it['name']} · não abre (danificada?)")
            row = QListWidgetItem(txt)
            row.setData(Qt.ItemDataRole.UserRole, str(it["path"]))
            if not it["ok"]:
                row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            lst.addItem(row)
        lst.setCurrentRow(0)
        lay.addWidget(lst)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Restaurar esta cópia")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(560, 380)
        if dlg.exec() != QDialog.DialogCode.Accepted or lst.currentItem() is None:
            return
        chosen = lst.currentItem().data(Qt.ItemDataRole.UserRole)
        self.restore_backup(chosen)

    def restore_backup(self, path: str) -> None:
        self._rhythm.stop()
        if self.store is not None:
            self.store.close()
            self.store = None
        try:
            safety = cl.restore(self.ws.config, Path(path))
        except (ValueError, OSError) as exc:
            error(self, "Restaurar", f"Não foi possível restaurar: {exc}. A comunidade atual continua como estava.")
            self.ensure_store()
            self.refresh()
            return
        from .shell import PAGE_SIZE
        self.ensure_store()
        self.limit = PAGE_SIZE
        self.refresh()
        self.ws.sync_community()  # o que foi publicado depois da cópia volta a ser entregue (idempotente)
        self.toast(f"Comunidade restaurada. A de antes ficou guardada em {safety.name}.", 9000)

    def _cancel_jobs(self) -> None:
        n = gen.cancel_all(self.ensure_store())
        self.toast(f"{n} textos removidos da fila (nada foi publicado).")
        self.refresh(keep_scroll=True)


__all__ = ["FormsMixin", "QLabel", "QVBoxLayout", "QWidget", "Qt"]
