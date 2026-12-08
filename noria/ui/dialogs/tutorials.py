"""Tutoriais rápidos dentro do programa: tours guiados que destacam cada parte da tela."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from .. import icons
from ..theme import theme
from ..widgets import button


@dataclass
class Step:
    title: str
    text: str
    target: Callable | None = None      # (main) -> QWidget | None
    prepare: Callable | None = None     # (main) -> None


@dataclass
class Tutorial:
    key: str
    title: str
    icon: str
    summary: str
    steps: list[Step] = field(default_factory=list)


# ---- auxiliares para achar partes da tela ----------------------------------------------
def _ws(m):
    return m.ws


def _view(m, name):
    return m.ws.views.get(name) if m.ws else None


def _first_doc(m):
    p = m.project
    for info in p.manuscript.flat("manuscript"):
        if info.kind in ("chapter", "scene"):
            return info.id
    for info in p.manuscript.flat("drafts"):
        if info.kind in ("draft", "text"):
            return info.id
    return None


def _open_doc(m):
    nid = _first_doc(m)
    m.ws.show_panel("manuscript")
    if nid:
        m.ws.open(("node", nid))


def _open_book(m):
    books = m.project.manuscript.books()
    m.ws.show_panel("manuscript")
    if books:
        m.ws.open(("node", books[0]["id"]))


def _open_chapter(m):
    for info in m.project.manuscript.flat("manuscript"):
        if info.kind == "chapter":
            m.ws.show_panel("manuscript")
            m.ws.open(("node", info.id))
            return


def _open_entry(m):
    m.ws.show_panel("encyclopedia")
    entries = m.project.encyclopedia.entries()
    if entries:
        m.ws.open(("entry", entries[0]["id"]))
    else:
        cats = m.project.encyclopedia.categories()
        if cats:
            m.ws.open(("category", cats[0]["id"]))


def _doc_attr(m, attr):
    v = _view(m, "document")
    return getattr(v, attr, None) if v is not None and m.ws.current_view() is v else None


TUTORIALS: list[Tutorial] = [
    Tutorial("primeiros", "Primeiros passos", "house", "Conheça a tela do NÓRIA em 1 minuto.", [
        Step("Bem-vindo ao NÓRIA",
             "Este tour rápido mostra onde fica cada coisa. Use <b>Próximo</b> (ou a seta →) para avançar e "
             "<b>Esc</b> para sair a qualquer momento. Todos os tutoriais ficam em <b>Ajuda › Tutoriais</b> (F1)."),
        Step("Barra geral",
             "Aqui você troca de área: <b>Escrivaninha</b>, <b>Manuscritos</b>, <b>Enciclopédia</b>, <b>Cronologia</b>, "
             "<b>Notas</b>, <b>Galeria</b>, <b>Publicações</b>, <b>Comunidade</b> (quando ativada) e <b>Pesquisa</b>. "
             "Em <b>Configurações</b>, no rodapé, ficam a aparência e os temas, as preferências, o painel do projeto, "
             "os backups e a lixeira. <b>Recolher</b> deixa só os ícones.",
             lambda m: m.ws.activity),
        Step("Painel de navegação",
             "Mostra a lista da área escolhida: livros e capítulos, fichas, notas… Clique para abrir. "
             "<b>F9</b> esconde e mostra este painel.", lambda m: m.ws.left, lambda m: m.ws.show_panel("manuscript")),
        Step("Área de trabalho",
             "O centro é onde você escreve e edita. As setas no topo voltam e avançam entre os itens abertos "
             "(<b>Alt+←</b> e <b>Alt+→</b>).", lambda m: m.ws.center),
        Step("Painel de propriedades",
             "Mostra os detalhes do item aberto: sinopse, estado, metas, relações, notas vinculadas e o histórico de "
             "versões. <b>F10</b> esconde e mostra.", lambda m: m.ws.inspector),
        Step("Barra inferior",
             "A bolinha verde confirma que <b>tudo está salvo</b> — o NÓRIA salva sozinho a cada pausa na digitação. "
             "Aqui também aparecem as palavras do texto, a sua meta do dia e o zoom.", lambda m: m.ws.bottom),
        Step("Menus e atalhos",
             "Tudo também está nos menus. O atalho mais útil: <b>Ctrl+K</b> abre qualquer capítulo, personagem, "
             "nota ou evento digitando parte do nome. A lista completa está em <b>Ajuda › Atalhos de teclado</b>.",
             lambda m: m.menuBar()),
    ]),
    Tutorial("escrita", "Escrevendo", "pen-line", "Editor, formatação, modo foco, metas e histórico.", [
        Step("O editor", "Escreva aqui. O texto é salvo automaticamente. Digite <b>--</b> para um travessão (—) "
             "nos diálogos; as aspas viram tipográficas sozinhas.", lambda m: _doc_attr(m, "editor"), _open_doc),
        Step("Título", "O título do capítulo ou da cena fica no topo da página. Ele também aparece na árvore e no "
             "sumário das exportações.", lambda m: _doc_attr(m, "title_row")),
        Step("Formatação", "Negrito, itálico, títulos, citações, listas, alinhamento, recuo e o <b>separador de "
             "cena</b> (Ctrl+Shift+Enter). Se a tela for estreita, o botão ⋯ mostra o restante.",
             lambda m: _doc_attr(m, "format_bar")),
        Step("Contagem e metas", "As palavras do texto aparecem aqui. Defina uma meta para o capítulo no painel "
             "da direita (Propriedades › Meta) e a porcentagem aparece junto.", lambda m: _doc_attr(m, "words")),
        Step("Modo foco", "Este botão (ou <b>F11</b>) esconde tudo e deixa só o texto em tela cheia. <b>Esc</b> "
             "volta. Em <b>Ver</b> você liga a rolagem de máquina de escrever.",
             lambda m: _doc_attr(m, "header")),
        Step("Histórico de versões", "O NÓRIA guarda versões do texto enquanto você escreve e ao fechar. Se apagar "
             "muito texto de uma vez, a versão anterior é guardada antes. <b>Ctrl+S</b> guarda uma versão na hora. "
             "Abra a seção “Histórico de versões” aqui para ver e restaurar.", lambda m: m.ws.inspector),
        Step("Aparência do editor", "Fonte, tamanho, cores, entrelinha, recuo, margens e largura da página ficam em "
             "<b>Arquivo › Configurações do projeto › Editor</b>, com prévia ao vivo.", lambda m: m.menuBar()),
    ]),
    Tutorial("manuscrito", "Organizando o manuscrito", "book-open",
             "Livros, partes, capítulos, cenas, rascunhos e o quadro de cartões.", [
        Step("A árvore do manuscrito", "Um universo pode ter vários <b>livros</b>; livros têm <b>partes</b> e "
             "<b>capítulos</b>; capítulos têm <b>cenas</b>. <b>Arraste</b> para reorganizar. O número à direita é a "
             "contagem de palavras (livros somam tudo o que têm dentro).",
             lambda m: m.ws.panels.get("manuscript"), lambda m: m.ws.show_panel("manuscript")),
        Step("Criar e organizar", "O botão <b>+</b> cria livros, partes, capítulos, cenas, rascunhos e pastas. "
             "Clique com o botão direito num item para renomear (F2), duplicar, mudar o estado, dar uma etiqueta de "
             "cor, converter (ex.: rascunho em capítulo) ou mover para a lixeira.",
             lambda m: m.ws.panels.get("manuscript")),
        Step("Página do livro", "Ao abrir um livro você vê autor, subtítulo, estatísticas, sinopse e os capítulos "
             "como <b>cartões</b>. Arraste os cartões para mudar a ordem.", lambda m: m.ws.center, _open_book),
        Step("Quadro de cenas", "Num capítulo com cenas, o botão <b>Cenas</b> mostra as cenas como cartões "
             "com sinopse — ótimo para planejar.", lambda m: _doc_attr(m, "header"), _open_chapter),
        Step("Propriedades", "Sinopse, estado (ideia, rascunho, revisão…), etiqueta de cor, meta de palavras e se o "
             "item entra na exportação.", lambda m: m.ws.inspector),
        Step("Trazer textos de fora", "Já tem capítulos em Word, LibreOffice, TXT ou Markdown? Use <b>Arquivo › "
             "Importar texto</b>: dá para dividir um arquivo grande pelos títulos.", lambda m: m.menuBar()),
    ]),
    Tutorial("enciclopedia", "Enciclopédia e personagens", "library",
             "Fichas, categorias personalizadas, livros em que cada um aparece.", [
        Step("Categorias", "Personagens, locais, raças, organizações, objetos e sistemas já vêm prontos. "
             "Crie as suas (ex.: Navios, Deuses, Idiomas) com o botão <b>+</b> e escolha os campos da ficha.",
             lambda m: m.ws.panels.get("encyclopedia"), lambda m: m.ws.show_panel("encyclopedia")),
        Step("Filtrar por livro", "Num universo com vários livros, escolha um livro aqui para ver só quem aparece "
             "nele. Personagens principais aparecem com estrela.", lambda m: m.ws.panels.get("encyclopedia")),
        Step("A ficha", "Nome, apelidos, descrição curta, imagem principal, campos da categoria, imagens e anotações "
             "livres. Em <b>Aparece em</b> você marca os livros onde o registro aparece — um personagem pode estar "
             "em vários.", lambda m: m.ws.center, _open_entry),
        Step("Relações e notas", "Ligue este registro a outros: “mora em”, “pertence a”, “é inimigo de”… "
             "Também mostra as notas vinculadas e onde ele é citado.", lambda m: m.ws.inspector),
    ]),
    Tutorial("relacoes", "Relações e referências", "network", "Ligue qualquer coisa a qualquer coisa.", [
        Step("Relações manuais", "No painel da direita, a seção <b>Relações e referências</b> tem um <b>+</b>. "
             "Escolha a relação (ou escreva a sua) e o outro item: personagem, local, capítulo, evento ou nota. "
             "A relação aparece nos dois lados.", lambda m: m.ws.inspector, _open_entry),
        Step("Referências no texto", "Em qualquer texto, escreva <b>[[Nome]]</b> para citar um registro. Ao digitar "
             "[[ aparece a lista de nomes. <b>Ctrl+clique</b> abre o registro; se ele não existir, o NÓRIA oferece "
             "criá-lo.", lambda m: _doc_attr(m, "editor"), _open_doc),
        Step("Citados e mencionado em", "O capítulo mostra quem é citado nele (<b>Citados no texto</b>) e a ficha "
             "mostra onde o registro é citado (<b>Mencionado em</b>).", lambda m: m.ws.inspector),
    ]),
    Tutorial("cronologia", "Cronologia", "calendar-range", "Linhas temporais do universo e de cada livro, eras e "
                                                         "acontecimentos.", [
        Step("Escopo", "Veja a cronologia geral do <b>universo</b> ou só a de um <b>livro</b>. Filtre por categoria.",
             lambda m: m.ws.panels.get("timeline"),
             lambda m: (m.ws.show_panel("timeline"), m.ws.open(("timeline",)))),
        Step("Linhas e eras", "Crie várias linhas temporais (o império, a corrupção, cada livro…) e marque quais "
             "aparecem. <b>Eras</b> agrupam períodos (ex.: anos 0 a 1200).", lambda m: m.ws.panels.get("timeline")),
        Step("A linha do tempo", "Cada coluna é uma linha temporal; o tempo corre para baixo. Clique num "
             "acontecimento para ver detalhes; <b>duplo clique</b> edita; duplo clique numa área vazia cria um novo.",
             lambda m: m.ws.center),
        Step("Acontecimentos", "Cada acontecimento tem data (até negativa), data por extenso, categoria, descrição, "
             "personagens, locais e os livros a que pertence.", lambda m: m.ws.center),
    ]),
    Tutorial("notas", "Notas e pesquisa", "sticky-note", "Ideias, pesquisas, tarefas e a busca global.", [
        Step("Notas", "Anotações, ideias, pesquisas, referências, inspirações, rascunhos e listas de tarefas. "
             "Organize em pastas, fixe as importantes e vincule notas a capítulos e fichas.",
             lambda m: m.ws.panels.get("notes"), lambda m: m.ws.show_panel("notes")),
        Step("Pesquisa global", "Procura em tudo: textos, fichas, notas, eventos e imagens. Não diferencia acentos "
             "nem maiúsculas; use aspas para frases exatas. Clique num resultado para abrir já no trecho.",
             lambda m: m.ws.panels.get("search"), lambda m: m.ws.show_panel("search")),
        Step("Ir para…", "<b>Ctrl+K</b> abre qualquer item só digitando parte do nome. <b>Ctrl+F</b> localiza e "
             "substitui dentro do texto aberto.", lambda m: m.menuBar()),
    ]),
    Tutorial("galeria", "Galeria de imagens", "images", "Retratos, mapas, capas e documentos de referência.", [
        Step("Importar", "Importe imagens e documentos (ou arraste arquivos para a galeria). Uma imagem igual nunca "
             "é copiada duas vezes.", lambda m: m.ws.center,
             lambda m: (m.ws.show_panel("gallery"), m.ws.open(("gallery",)))),
        Step("Categorias", "Organize por categoria e veja o que ainda não está associado a nada.",
             lambda m: m.ws.panels.get("gallery")),
        Step("Associar", "Clique numa imagem: no painel da direita dá para dar título, descrição, categoria, "
             "associar a personagens, locais ou capítulos e usar como capa do projeto.", lambda m: m.ws.inspector),
    ]),
    Tutorial("seguranca", "Segurança dos seus textos", "shield-check", "Salvamento, backups, lixeira e "
                                                                     "recuperação.", [
        Step("Salvamento automático", "Tudo é gravado sozinho, a cada pausa na digitação, num banco de dados "
             "protegido contra quedas de energia. A bolinha verde confirma.", lambda m: m.ws.bottom),
        Step("Backups automáticos", "O NÓRIA faz backups ao abrir, durante o trabalho e ao fechar. Em <b>Arquivo › "
             "Backups e restauração</b> você restaura qualquer um. Em <b>Ferramentas › Preferências</b> dá para "
             "mandar cópias completas para um pendrive ou pasta na nuvem.", lambda m: m.menuBar()),
        Step("Lixeira", "Nada é apagado de verdade sem você pedir: itens excluídos vão para a lixeira e podem ser "
             "restaurados. Ela fica em <b>Configurações</b>, no rodapé da barra.", lambda m: m.ws.activity.buttons.get("trash")),
        Step("Se o computador desligar", "Se o programa fechar de repente, na próxima abertura o NÓRIA verifica o "
             "projeto, faz um backup de segurança e avisa. Em <b>Ferramentas › Verificar integridade</b> você "
             "confere tudo quando quiser.", lambda m: m.ws.bottom),
        Step("Levar para outro computador", "<b>Arquivo › Exportar projeto completo</b> gera um .zip com tudo; "
             "<b>Importar projeto</b> abre em outro lugar.", lambda m: m.menuBar()),
    ]),
    Tutorial("exportacao", "Exportação", "file-down", "DOCX, PDF, EPUB, TXT e Markdown.", [
        Step("Exportar", "<b>Arquivo › Exportar</b> (Ctrl+Shift+E) ou o botão <b>Exportar…</b> na página do livro. "
             "Exporte um capítulo, um livro, o projeto inteiro, fichas, a enciclopédia ou a cronologia.",
             lambda m: m.ws.center, _open_book),
        Step("Formatos e modelos", "Word (DOCX), PDF, EPUB, TXT e Markdown. Os <b>modelos rápidos</b> configuram "
             "tudo de uma vez: livro impresso 14×21, manuscrito para editora, leitura em tela…",
             lambda m: m.menuBar()),
        Step("Opções", "Tamanho da página, margens (inclusive espelhadas), fonte, entrelinha, recuo, folha de rosto, "
             "sumário com números de página, capítulos em página nova e numeração.", lambda m: m.menuBar()),
    ]),
]


def _open_desk(m):
    m.ws.open(("desk",))


def _open_pubs(m):
    if m.ws.feature_ready("publications"):
        m.ws.open(("publications",))


def _open_comm(m):
    if m.ws.feature_ready("community"):
        m.ws.open(("community", "inicio"))


TUTORIALS += [
    Tutorial("escrita_livre", "Escrita livre e Escrivaninha", "feather",
             "Escrever sem escolher livro, continuar de onde parou e dar destino ao texto.", [
                 Step("Escrivaninha", "O ponto de partida: <b>Continuar</b> volta ao último texto no mesmo ponto do "
                      "cursor; <b>Escrita livre</b> abre uma página em branco que salva sozinha (Ctrl+Alt+L), sem "
                      "pedir universo, livro ou capítulo.", lambda m: m.ws.center, _open_desk),
                 Step("Caixa de entrada", "Sem projeto aberto, a escrita livre vai para a <b>Caixa de entrada</b>: um "
                      "lugar seguro para textos soltos. Ela aparece na tela inicial enquanto houver textos.",
                      lambda m: m.ws.center),
                 Step("Organizar", "No topo de qualquer texto, <b>Organizar</b> transforma em capítulo ou cena, divide "
                      "pelos títulos ou separadores, junta a outro texto ou leva para outro projeto — sempre com "
                      "prévia, sem perder versões.", lambda m: m.ws.center),
                 Step("Ler como livro", "<b>F5</b> abre o modo leitura do texto ou do livro inteiro, com sumário e a "
                      "posição guardada. F5 de novo volta a escrever.", lambda m: m.ws.center),
             ]),
    Tutorial("publicar", "Publicar", "file-up", "Edições locais e congeladas, fila e erratas.", [
        Step("Publicar", "No topo do capítulo, <b>Publicar</b> abre a prévia em página de livro com título, obra, tipo "
             "e número já preenchidos. Confira e confirme. Nada sai do computador.", lambda m: m.ws.center, _open_doc),
        Step("Publicações", "Aqui ficam as obras, a fila (o que foi preparado e ainda não saiu), as edições e as "
             "erratas. Uma edição publicada fica congelada: mexer no rascunho não muda o que foi lido.",
             lambda m: m.ws.center, _open_pubs),
        Step("Comunidade", "Em Publicações você decide se o projeto participa da comunidade simulada. Só as edições "
             "publicadas chegam até ela — nunca rascunhos, notas ou fichas.", lambda m: m.ws.center),
    ]),
    Tutorial("comunidade", "Comunidade simulada", "users", "Leitores fictícios, leitura social, fórum e petições.", [
        Step("Simulada e local", "Todos os perfis são fictícios e tudo roda neste computador. O selo "
             "<b>Simulada · offline</b> fica sempre no cabeçalho, ao lado do botão <b>← Escrivaninha</b>, que volta "
             "para a escrita.", lambda m: m.ws.center, _open_comm),
        Step("Navegação própria", "O menu da esquerda agrupa tudo em Descobrir, Conversar, Participar, Cultura e "
             "Identidade. Clique no nome do grupo para recolher; clique direito numa área para favoritar.",
             lambda m: m.ws.center),
        Step("Leitura social", "Na Biblioteca, abra uma obra e um capítulo. Clique num parágrafo para ver e responder "
             "a discussão daquele trecho; “Comentários do capítulo” mostra os gerais.", lambda m: m.ws.center),
        Step("O tempo passa de verdade", "A comunidade vive em tempo real, em qualquer tela; ao abrir o NÓRIA, ela "
             "alcança o tempo em que ele ficou fechado. <b>Avançar</b> adianta, <b>Pausar</b> congela tudo (o tempo "
             "pausado não conta). Ficar sem escrever não tira leitores de ninguém.", lambda m: m.ws.center),
        Step("Textos com IA local", "Com a IA local (Ferramentas › IA local, um clique) ligada, <b>Gerar textos</b> "
             "escreve os comentários da fila, um por vez, sem travar o editor. Citações são conferidas com o texto "
             "publicado; o que não passa é descartado.", lambda m: m.ws.center),
        Step("Petições", "Fãs que já demonstraram interesse podem pedir histórias, extras ou entrevistas. Assinar é "
             "uma vez por pessoa; meta atingida não obriga nada. Sua resposta fica registrada — e o livro só muda "
             "se você mudar.", lambda m: m.ws.center),
    ]),
]


class TourOverlay(QWidget):
    """Escurece a janela e destaca uma área, com um balão explicativo."""

    def __init__(self, main, tutorial: Tutorial, on_done: Callable | None = None) -> None:
        super().__init__(main)
        self.main = main
        self.tutorial = tutorial
        self.on_done = on_done
        self.index = 0
        self._finished = False
        self.hole: QRect | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.bubble = QFrame(self)
        self.bubble.setObjectName("TourBubble")
        self.bubble.setFixedWidth(360)
        bl = QVBoxLayout(self.bubble)
        bl.setContentsMargins(18, 14, 18, 14)
        bl.setSpacing(8)
        self.counter = QLabel("")
        self.counter.setProperty("role", "section")
        bl.addWidget(self.counter)
        self.title = QLabel("")
        self.title.setProperty("role", "h3")
        self.title.setWordWrap(True)
        bl.addWidget(self.title)
        self.text = QLabel("")
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.TextFormat.RichText)
        bl.addWidget(self.text)
        row = QHBoxLayout()
        self.skip = button("Sair", "ghost", slot=self.finish)
        row.addWidget(self.skip)
        row.addStretch(1)
        self.prev_btn = button("Anterior", "ghost", slot=self.prev)
        self.next_btn = button("Próximo", "primary", slot=self.next)
        row.addWidget(self.prev_btn)
        row.addWidget(self.next_btn)
        bl.addLayout(row)
        self._style()
        theme.changed.connect(self._style)
        main.installEventFilter(self)

    def _style(self) -> None:
        self.bubble.setStyleSheet(f"QFrame#TourBubble {{ background: {theme['bg3']}; border: 1px solid "
                                  f"{theme['accent']}; border-radius: 12px; }}")

    def start(self) -> None:
        self.setGeometry(self.main.rect())
        self.show()
        self.raise_()
        self._show_step()

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        if obj is self.main and ev.type() == QEvent.Type.Resize:
            self.setGeometry(self.main.rect())
            QTimer.singleShot(0, self, self._place)
        return False

    def _show_step(self) -> None:
        steps = self.tutorial.steps
        step = steps[self.index]
        if step.prepare and self.main.ws is not None:
            try:
                step.prepare(self.main)
            except Exception:
                pass
        self.counter.setText(f"{self.tutorial.title.upper()} · {self.index + 1} DE {len(steps)}")
        self.title.setText(step.title)
        self.text.setText(step.text)
        self.prev_btn.setEnabled(self.index > 0)
        self.next_btn.setText("Concluir" if self.index == len(steps) - 1 else "Próximo")
        QTimer.singleShot(60, self, self._place)
        self.setFocus()

    def _target_rect(self) -> QRect | None:
        step = self.tutorial.steps[self.index]
        if not step.target or self.main.ws is None:
            return None
        try:
            w = step.target(self.main)
        except Exception:
            return None
        if w is None or not w.isVisible():
            return None
        top_left = w.mapTo(self.main, QPoint(0, 0))
        return QRect(top_left, w.size()).adjusted(-6, -6, 6, 6).intersected(self.rect().adjusted(2, 2, -2, -2))

    def _place(self) -> None:
        self.hole = self._target_rect()
        self.bubble.adjustSize()
        bw, bh = self.bubble.width(), self.bubble.height()
        W, H = self.width(), self.height()
        if self.hole is None:
            x, y = (W - bw) // 2, (H - bh) // 2
        else:
            r = self.hole
            if r.right() + 18 + bw < W:
                x, y = r.right() + 18, r.top() + 10
            elif r.left() - 18 - bw > 0:
                x, y = r.left() - 18 - bw, r.top() + 10
            elif r.bottom() + 18 + bh < H:
                x, y = r.left() + 20, r.bottom() + 18
            elif r.top() - 18 - bh > 0:
                x, y = r.left() + 20, r.top() - 18 - bh
            else:
                x, y = r.center().x() - bw // 2, r.center().y() - bh // 2
            x = max(12, min(W - bw - 12, x))
            y = max(12, min(H - bh - 12, y))
        self.bubble.move(x, y)
        self.update()

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRect(QRectF(self.rect()))
        if self.hole is not None:
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(self.hole), 10, 10)
            path = path.subtracted(hole)
        p.fillPath(path, QColor(0, 0, 0, 150))
        if self.hole is not None:
            p.setPen(QPen(theme.color("accent"), 2))
            p.drawRoundedRect(QRectF(self.hole), 10, 10)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        e.accept()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() == Qt.Key.Key_Escape:
            self.finish()
        elif e.key() in (Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.next()
        elif e.key() == Qt.Key.Key_Left:
            self.prev()

    def next(self) -> None:
        if self._finished:
            return
        if self.index >= len(self.tutorial.steps) - 1:
            self.finish(done=True)
            return
        self.index += 1
        self._show_step()

    def prev(self) -> None:
        if self.index > 0:
            self.index -= 1
            self._show_step()

    def finish(self, done: bool = False) -> None:
        if self._finished:
            return
        self._finished = True
        self.main.removeEventFilter(self)
        self.hide()
        self.deleteLater()
        if self.on_done:
            self.on_done(self.tutorial.key, done)


def start_tour(main, key: str) -> None:
    tut = next((t for t in TUTORIALS if t.key == key), None)
    if tut is None or main.ws is None:
        return

    def done(k: str, completed: bool) -> None:
        seen = dict(main.config.get("tutorials_done", {}) or {})
        seen[k] = True
        main.config.set("tutorials_done", seen)

    if main.ws.focus_mode:
        main.ws.exit_focus()
    TourOverlay(main, tut, done).start()


class TutorialsDialog(QDialog):
    def __init__(self, parent, main) -> None:
        super().__init__(parent)
        self.main = main
        self.setWindowTitle("Tutoriais")
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        h = QLabel("Tutoriais rápidos")
        h.setProperty("role", "h2")
        lay.addWidget(h)
        has_project = main.project is not None
        sub = QLabel("Cada tutorial é um tour guiado de 1 a 2 minutos que destaca as partes da tela."
                     if has_project else
                     "Abra ou crie um projeto para fazer os tours guiados. Enquanto isso, você pode ler cada tutorial.")
        sub.setProperty("role", "muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        grid = QGridLayout()
        grid.setSpacing(10)
        done = main.config.get("tutorials_done", {}) or {}
        for i, t in enumerate(TUTORIALS):
            card = QPushButton()
            card.setProperty("kind", "big")
            card.setIcon(icons.icon(t.icon, "accent"))
            card.setIconSize(QSize(22, 22))
            mark = "  ✓" if done.get(t.key) else ""
            card.setText(f"{t.title}{mark}\n{t.summary}")
            card.setMinimumHeight(64)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.clicked.connect(lambda _=False, tt=t: self._open(tt))
            grid.addWidget(card, i // 2, i % 2)
        lay.addLayout(grid)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.addWidget(button("Atalhos de teclado", "link", slot=self._shortcuts))
        row.addStretch(1)
        row.addWidget(button("Fechar", "ghost", slot=self.reject))
        lay.addLayout(row)

    def _shortcuts(self) -> None:
        from .about import show_shortcuts
        show_shortcuts(self)

    def _open(self, t: Tutorial) -> None:
        if self.main.project is not None:
            self.accept()
            QTimer.singleShot(50, self.main, lambda: start_tour(self.main, t.key))
            return
        html = [f"<h2>{t.title}</h2>"]
        for i, s in enumerate(t.steps, start=1):
            html.append(f"<h3>{i}. {s.title}</h3><p>{s.text}</p>")
        from .simple import text_dialog
        text_dialog(self, t.title, "".join(html))
