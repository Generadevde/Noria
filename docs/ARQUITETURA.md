# Arquitetura do NÓRIA

## Escolhas de tecnologia

| Necessidade | Escolha | Por quê |
|---|---|---|
| Aplicativo de desktop, Linux Mint primeiro, Windows depois | **Qt 6 via PySide6** | Biblioteca madura (30 anos), nativa nos dois sistemas, com um editor de texto rico completo (`QTextDocument`), impressão em PDF, SVG e tudo de que um programa de escrita precisa. |
| Linguagem | **Python 3.10+** | Fácil de manter e de modificar; já vem no Linux Mint 21/22. |
| Armazenamento | **SQLite** (módulo padrão do Python) | Banco local num único arquivo, transacional e resistente a quedas de energia; o formato de arquivo mais usado do mundo. |
| Exportação | Geradores próprios de DOCX, EPUB, TXT e Markdown; PDF via `QPdfWriter` | Zero dependências extras e controle total de margens, sumário e numeração. |

Alternativas consideradas: Electron (bonito, mas pesado em memória), Tauri (leve, mas exige Rust e WebKitGTK para
compilar), GTK (bom no Linux, fraco no Windows), Godot (feito para jogos, não para edição de texto longo).

Consumo medido com um projeto de ~300 mil palavras, 200 fichas e 150 eventos: ~200 MB de memória, abertura em 0,4 s,
pesquisa global em ~15 ms, PDF de um livro de 100 mil palavras em menos de 1 s.

## Organização do código

```
noria/
├── core/              núcleo, sem interface gráfica (testável isoladamente)
│   ├── db.py          conexão SQLite (WAL + synchronous=FULL), transações aninhadas, esquema e migrações
│   ├── project.py     projeto = pasta; trava contra abertura dupla; metadados; configurações; avisos (eventos)
│   ├── manuscript.py  livros, partes, capítulos, cenas, rascunhos; regras de hierarquia; lixeira
│   ├── revisions.py   histórico de versões (periódico, ao fechar, antes de grandes remoções)
│   ├── encyclopedia.py categorias (padrão e personalizadas) e registros; livros em que aparecem
│   ├── relations.py   relações manuais entre quaisquer itens
│   ├── notes.py       notas e pastas
│   ├── timeline.py    linhas temporais (universo ou livro), eras, acontecimentos
│   ├── media.py       imagens e documentos guardados por SHA-256 (sem duplicação), miniaturas
│   ├── search.py      índice próprio com texto “dobrado” (sem acentos), trechos e destaques, [[menções]]
│   ├── stats.py       registro diário de palavras
│   ├── backup.py      backups automáticos, cópia completa (.zip), importação segura, restauração
│   └── integrity.py   verificação e reparo
├── export/            modelo intermediário (blocos) → DOCX, PDF, EPUB, TXT, Markdown
└── ui/                interface (PySide6)
    ├── theme.py       paletas escura/clara e folha de estilos
    ├── icons.py       ícones Lucide coloridos pelo tema, desenhados sob demanda
    ├── workspace.py   barra de atividades, painéis, área central, inspetor, navegação
    ├── editor/        editor rico, formatação, localizar/substituir, regras de estilo
    ├── panels/        painéis esquerdos (manuscrito, enciclopédia, notas, cronologia, galeria, pesquisa)
    ├── views/         telas centrais (visão geral, documento, livro, ficha, nota, cronologia, galeria, lixeira)
    ├── inspector/     painel direito (propriedades, relações, notas, histórico, menções)
    └── dialogs/       diálogos (novo projeto, configurações, exportação, backups, tutoriais…)
```

O núcleo nunca importa a interface. A interface ouve os avisos do núcleo (`project.notify`) por um sinal Qt
(`ProjectBridge`) e atualiza só o que mudou.

## Formato do projeto

Uma pasta com `projeto.noria` (SQLite), `midia/` (arquivos por hash) e `backups/`. Tabelas principais:
`nodes` (manuscrito), `revisions`, `categories`, `entries`, `relations`, `notes`, `timelines`, `eras`, `events`,
`media`, `media_links`, `search_index`, `writing_log`, `meta`. A versão do esquema fica em `PRAGMA user_version`;
migrações futuras entram em `Database.migrate()`.

O texto é guardado como HTML do Qt sem as informações de tela (fonte padrão, margens), então mudar a aparência do
editor não altera os textos. Itens excluídos recebem `trashed_at` e só somem ao esvaziar a lixeira.

## Garantias de segurança

1. Cada gravação é uma transação SQLite com `synchronous=FULL`: ou grava inteira, ou não grava.
2. Salvamento automático ~1 s após a última tecla, ao trocar de item, ao fechar e quando o sistema pede para encerrar.
3. Arquivo de trava detecta fechamento inesperado → backup de recuperação + verificação na abertura seguinte.
4. Versões do texto (inclusive antes de grandes remoções) e lixeira para tudo.
5. Backups automáticos do banco e cópias completas opcionais numa pasta externa.
6. Mídia gravada em arquivo temporário + `fsync` + renomeação atômica; exportações também.

## Testes

`tests/test_core.py` (núcleo), `tests/test_export.py` (cada formato, inclusive conferência do sumário do PDF) e
`tests/test_ui_universe.py` (universo completo criado pela interface real, digitação, fechar/reabrir, backup,
restauração, lixeira e exportação). Rodam em Python 3.10 a 3.13 com `QT_QPA_PLATFORM=offscreen`.
