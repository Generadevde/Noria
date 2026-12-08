"""Sobre, atalhos de teclado e guia rápido."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from ... import __version__
from .. import icons
from ..theme import theme
from ..widgets import button
from .simple import text_dialog
from ..widgets.common import exec_dialog

SHORTCUTS = [
    ("Projeto", [("Ctrl+Shift+N", "Novo projeto"), ("Ctrl+O", "Abrir projeto"), ("Ctrl+W", "Fechar projeto"),
                 ("Ctrl+S", "Salvar agora e guardar versão no histórico"), ("Ctrl+Shift+E", "Exportar"),
                 ("Ctrl+,", "Configurações do projeto")]),
    ("Navegação", [("Ctrl+K", "Ir para… (abre qualquer item pelo nome)"), ("Ctrl+Shift+F", "Pesquisar no projeto"),
                   ("Alt+← / Alt+→", "Voltar / avançar"), ("Alt+Home", "Escrivaninha"),
                   ("Ctrl+1 … Ctrl+7", "Painel do projeto, Manuscritos, Enciclopédia, Notas, Cronologia, Galeria, "
                                       "Lixeira"),
                   ("Ctrl+PgUp / Ctrl+PgDown", "Capítulo anterior / próximo (no editor)"),
                   ("F9 / F10", "Mostrar/ocultar painel esquerdo / direito"), ("F11", "Modo foco (sem distrações)"),
                   ("Shift+F11", "Tela cheia"), ("Esc", "Sair do modo foco / fechar a busca")]),
    ("NÓRIA VIVO", [("Ctrl+Alt+L", "Escrita livre (sem escolher livro ou capítulo)"),
                    ("F5", "Modo leitura (de novo para voltar a escrever)"), ("Ctrl+8", "Publicações"),
                    ("Ctrl+9", "Comunidade simulada")]),
    ("Criar", [("Ctrl+N", "Novo capítulo"), ("Ctrl+Alt+N", "Nova cena"), ("Ctrl+Alt+T", "Nova nota"),
               ("Ctrl+Alt+R", "Novo registro na enciclopédia")]),
    ("Escrever", [("Ctrl+B / I / U", "Negrito / itálico / sublinhado"), ("Ctrl+Shift+X", "Tachado"),
                  ("Ctrl+Alt+0", "Parágrafo normal"), ("Ctrl+Alt+1 / 2 / 3", "Títulos"),
                  ("Ctrl+Alt+Q", "Citação"), ("Ctrl+L / E / R / J", "Alinhar: esquerda, centro, direita, justificado"),
                  ("Ctrl+Shift+8 / 7 / 9", "Lista com marcadores / numerada / de tarefas"),
                  ("Tab / Shift+Tab", "Recuo em listas"), ("Ctrl+Shift+Enter", "Separador de cena"),
                  ("Ctrl+F / Ctrl+H", "Localizar / substituir"), ("Ctrl+Shift+V", "Colar sem formatação"),
                  ("Ctrl+Z / Ctrl+Shift+Z", "Desfazer / refazer"), ("Ctrl+= / Ctrl+- / Ctrl+0", "Zoom do editor"),
                  ("[[Nome]]", "Referência a um registro (Ctrl+clique abre)"), ("--", "Vira travessão (—)")]),
    ("Manuscrito", [("F2", "Renomear item"), ("Del", "Mover para a lixeira"), ("Ctrl+↑ / Ctrl+↓", "Mover item"),
                    ("Arrastar", "Reorganizar livros, partes, capítulos e cenas")]),
]


def show_shortcuts(parent) -> None:
    rows = []
    for group, items in SHORTCUTS:
        rows.append(f"<h3 style='margin-top:14px'>{group}</h3><table cellspacing='0' cellpadding='4'>")
        for keys, desc in items:
            rows.append(f"<tr><td style='padding-right:18px'><b>{keys}</b></td><td>{desc}</td></tr>")
        rows.append("</table>")
    text_dialog(parent, "Atalhos de teclado", "".join(rows))


def show_guide(parent) -> None:
    from .tutorials import TutorialsDialog
    exec_dialog(TutorialsDialog(parent, parent))


def show_about(parent) -> None:
    d = QDialog(parent)
    d.setWindowTitle("Sobre o NÓRIA")
    d.setMinimumWidth(480)
    lay = QVBoxLayout(d)
    top = QHBoxLayout()
    logo = QLabel()
    logo.setPixmap(icons.logo_pixmap(84, d.devicePixelRatioF()))
    top.addWidget(logo)
    col = QVBoxLayout()
    t = QLabel("NÓRIA")
    t.setStyleSheet(f"font-family: 'Literata'; font-size: {24 * theme.scale():.1f}pt; letter-spacing: 4px;")
    col.addWidget(t)
    v = QLabel(f"Estúdio de escrita e criação literária · versão {__version__}")
    v.setProperty("role", "muted")
    col.addWidget(v)
    top.addLayout(col, 1)
    lay.addLayout(top)
    text = QLabel(
        "<p>A nória é a roda d'água que eleva a água, balde a balde, sem parar. Este programa quer ser isso para a "
        "sua escrita: constante, confiável e silencioso.</p>"
        "<p>Seus projetos ficam no seu computador, em pastas comuns, num banco de dados SQLite aberto. "
        "Nenhum dado sai da sua máquina.</p>"
        "<p style='color:gray'>Feito com Python e Qt (PySide6, LGPL). Fontes Literata, EB Garamond, Courier Prime e "
        "Inter sob a licença SIL Open Font License. Ícones Lucide (licença ISC).</p>")
    text.setWordWrap(True)
    text.setTextFormat(Qt.TextFormat.RichText)
    lay.addWidget(text)
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(button("Fechar", "primary", slot=d.accept))
    lay.addLayout(row)
    exec_dialog(d)
