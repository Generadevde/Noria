# NÓRIA VIVO · 02 · Arquitetura

```
noria/
├── core/            (inalterado na essência) banco privado do projeto, manuscrito, fichas, versões, backups
├── export/          (inalterado) DOCX, PDF, EPUB, TXT, Markdown — nunca inclui nada da comunidade
├── services/        NOVO · camada entre núcleo e interface (QtGui sim, widgets não)
│   ├── richtext.py         dividir, juntar, extrair trechos do HTML do editor
│   ├── desk.py             escrita livre, caixa de entrada, posição do cursor, destino do texto, levar entre projetos
│   ├── publication.py      tabelas pub_*, compor, preparar, publicar edições imutáveis, errata, fila, outbox
│   ├── community_link.py   adesão do projeto, caminho do banco da comunidade, sincronização, backup
│   ├── replace.py          substituição global com prévia
│   ├── textdiff.py         comparação de versões por palavra
│   └── editorial.py        conselho editorial privado (isolado da comunidade)
├── community/       NOVO · comunidade simulada, sem Qt (roda em threads com conexão própria)
│   ├── store.py            comunidade.noria: projeção pública + dados sociais (PublicCorpusRepository)
│   ├── population.py       perfis por semente: nome, @, bio, arquétipos, traços 0–100, estilo, camada
│   ├── simulation.py       relógio, descoberta, leitura por blocos, reações, agendamento com orçamento
│   ├── generation.py       fila idempotente, contexto restrito, prompt, validação, persistência, respostas
│   ├── provider.py         cliente do servidor local (loopback) compatível com OpenAI
│   ├── forum.py            tópicos e mensagens, limite de spoiler por tópico
│   ├── petitions.py        petições, revisões, assinaturas, respostas do autor, contrapetições, campanha
│   ├── theories.py         teorias, posições, cápsulas do tempo, enquetes
│   └── interviews.py       entrevistas com o autor e fã-clubes
└── ui/
    ├── views/desk_view.py, reader_view.py              Escrivaninha e modo leitura
    ├── views/publications_view.py                      Publicações e leitura de edições
    ├── views/community_view.py, community_worker.py    Comunidade (páginas, leitura social) e threads
    └── dialogs/organize.py, new_story.py, prepare_publication.py
```

## Fluxo de dados

```
manuscrito (privado) ──compor──▶ edição imutável (pub_versions + pub_blocks)  ── mesma transação ──▶ pub_outbox
                                                                                                        │
                                        reconciliação idempotente (ao publicar e ao abrir o projeto)     ▼
comunidade.noria ◀────────────────────────────────────────────────────────────────── projeção pública
   │  leitores (A/B/C/S) ── avanço do relógio ──▶ descoberta · leitura por blocos · reações · assinaturas  (procedural)
   │                                          └─▶ generation_jobs (orçamento)  ──thread──▶ servidor local (loopback)
   │                                                     ▲ contexto = só blocos lidos + memórias + conversa visível
   └─ comentários ancorados · fórum · petições ◀── validação (citações literais, spoiler, duplicata, voz)
```

## Banco privado: tabelas aditivas (`ext.publicacao = 1`)

`pub_works` (obra publicada, ligada ao livro) · `pub_items` (publicação com UID estável, tipo, ordem, estado, seleção
de origem) · `pub_versions` (edição: número, tipo de mudança, hash do conteúdo) · `pub_blocks` (parágrafos com UID,
hash e offset; UID mantido quando o parágrafo não muda entre edições) · `pub_outbox` (mensagens para a comunidade).
Gatilhos impedem alterar ou apagar edições e blocos.

## Banco da comunidade (`comunidade.noria`, `user_version = 4`)

Projeção: `projects_public`, `works_public`, `publications`, `publication_versions`, `public_blocks`,
`projection_log` (idempotência). Simulação: `clock`, `readers`, `reader_progress` (leitura por prefixo de blocos:
`read_upto`), `indirect_exposures` (reservado), `comments` (âncora: edição + bloco + intervalo + trecho + hash),
`reactions` (únicas por leitor/tipo), `reader_memories`, `social_edges` (segue obra, conversou), `generation_jobs`
(chave idempotente), `activity_log`. Versão 2: `threads`, `posts`, `petitions`, `petition_revisions`,
`petition_signatures` (UNIQUE petição+revisão+leitor), `petition_responses`, `petition_links`. Versão 3: `theories`,
`theory_stances`, `theory_status_log`, `time_capsules`, `polls`, `poll_options`, `poll_votes` (UNIQUE). Versão 4:
`interviews`, `interview_questions`, `interview_answers`, `groups`, `group_members`. Cada versão migra a anterior.

## Barreiras de privacidade (por arquitetura, não por prompt)

1. O payload da outbox é montado a partir dos blocos publicados; não carrega ids do manuscrito.
2. O pacote `community` não importa `noria.core` e não recebe `Project`.
3. O contexto de um leitor usa `reader_progress.read_upto` da **edição que ele leu**; capítulos não lidos e trechos
   além do ponto de leitura não entram. Títulos de publicações não lidas fazem o comentário ser recusado.
4. Texto literário vai entre `<<< >>>` e é declarado “dado, não instrução”; o modelo não tem ferramentas.
5. O provedor só aceita `127.0.0.1`/`localhost`/`::1` e ignora proxies.

## Desempenho (medido, ver `medicoes/`)

Núcleo sem regressão (abertura, pesquisa e PDF iguais à 1.0.0). Comunidade sem IA, 20 capítulos, 14 dias simulados:
avanço de 1 dia ≈ 0,005 s (50 perfis), 0,03 s (300), 0,1 s (1.000), 0,64 s (5.000, roda em thread). Banco: 16 MB
com 1.000 perfis, 79 MB com 5.000. Consultas de página < 1 ms. A geração de texto não foi medida com modelo real.
