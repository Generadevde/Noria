<p align="center">
  <img src="noria/resources/logo/noria.svg" width="96" alt="NÓRIA">
</p>

<h1 align="center">NÓRIA</h1>
<p align="center"><b>Estúdio de escrita e criação literária</b><br>
Escreva livros e organize universos ficcionais inteiros — num programa simples, elegante e que nunca perde o seu texto.</p>

![O editor do NÓRIA](docs/img/editor.png)

A nória é a roda d'água que eleva a água balde a balde, sem parar. O NÓRIA quer ser isso para a sua escrita:
constante, confiável e silencioso. Sem inteligência artificial, sem geração automática, sem simulações —
**você tem controle absoluto sobre a sua criação**.

## O que ele faz

**Escrita**
- Editor rico e confortável: negrito, itálico, sublinhado, tachado, títulos, citações, listas (inclusive de tarefas),
  alinhamento, recuos, separador de cenas, fonte e tamanho por trecho, cor e realce.
- Travessão automático (`--` vira `—`) e aspas tipográficas, ótimos para diálogos em português.
- Contagem de palavras e caracteres (do texto e da seleção), metas por capítulo/livro/projeto e meta diária,
  com gráfico dos últimos 14 dias, sequência de dias e cálculo de palavras por dia até o prazo.
- **Modo foco** em tela cheia (F11), com rolagem de máquina de escrever opcional.
- Localizar e substituir, desfazer/refazer, zoom, colar sem formatação.
- **Histórico de versões**: o texto é guardado periodicamente; se você apagar muito texto de uma vez, a versão anterior
  é preservada antes. Qualquer versão pode ser vista e restaurada.
- Aparência do editor totalmente personalizável **por projeto**: fonte, tamanho, cores do texto e do fundo, entrelinha,
  recuo, espaço entre parágrafos, margens, alinhamento, largura da página e modo “folha de papel”, com prévia ao vivo
  e modelos prontos (clássico, livro antigo em sépia, máquina de escrever…).

**Organização**
- Um universo com **vários livros**; livros com **partes**, **capítulos** e **cenas**; além de **rascunhos** e
  **textos independentes** em pastas. Arraste para reorganizar.
- Quadro de cartões (estilo cortiça) para livros, partes e capítulos.
- Sinopse, estado (ideia, rascunho, em revisão…), etiqueta de cor, meta e “incluir na exportação” em cada item.
- Importação de textos existentes (.docx, .odt, .md, .txt, .html), com divisão automática pelos títulos.

![Visão geral do projeto](docs/img/visao-geral.png)

**Enciclopédia do universo**
- Categorias prontas: Personagens, Locais, Raças e espécies, Organizações, Objetos e artefatos, Sistemas e conceitos
  (magia, tecnologia, religiões, política, economia…) — e **categorias personalizadas** com os campos que você quiser.
- Personagens **principais, secundários e figurantes**; cada registro marca **em quais livros aparece**
  (personagens compartilhados entre livros) e a enciclopédia pode ser filtrada por livro.
- Imagens, descrição, anotações livres e **relações manuais** entre quaisquer registros
  (“mora em”, “pertence a”, “é inimigo de”…), que aparecem dos dois lados.
- **Referências cruzadas** no texto: escreva `[[Nome]]` em qualquer capítulo ou nota; Ctrl+clique abre o registro e
  a ficha mostra onde ele é citado.

![Ficha de personagem](docs/img/ficha-personagem.png)

**Cronologia**
- Várias linhas temporais lado a lado: a **cronologia geral do universo** e **cronologias de cada livro**.
- Eras, acontecimentos com data (anos negativos inclusive), data por extenso, categoria, descrição, personagens,
  locais e os livros a que pertencem.

![Cronologia](docs/img/cronologia.png)

**Notas, pesquisa e galeria**
- Notas, ideias, pesquisas, referências, inspirações, rascunhos e listas de tarefas, em pastas, fixáveis e vinculáveis.
- **Pesquisa global** em tudo (textos, fichas, notas, eventos, imagens), sem diferenciar acentos e maiúsculas;
  `Ctrl+K` abre qualquer item pelo nome.
- Galeria de imagens e documentos por categoria, sem duplicar arquivos, associáveis a qualquer registro.

**Segurança**
- Salvamento automático a cada pausa na digitação, num banco SQLite local protegido contra quedas de energia.
- Backups automáticos (ao abrir, durante o trabalho e ao fechar) e restauração com um clique;
  cópias completas opcionais num pendrive ou pasta da nuvem.
- Recuperação após fechamento inesperado, verificação de integridade com reparo, **lixeira** para tudo.
- Exportação e importação do projeto completo (.zip) para levar a outro computador.

**Exportação**
- **DOCX, PDF, EPUB, TXT e Markdown** — de um capítulo, um livro, o projeto inteiro, fichas, a enciclopédia ou a
  cronologia.
- Tamanho da página, margens (inclusive espelhadas), fonte, entrelinha, recuo, folha de rosto, **sumário com
  números de página**, capítulos em página nova, numeração de capítulos e de páginas; modelos rápidos como
  “Livro impresso 14×21” e “Manuscrito para editora”.

**Tutoriais**: tours guiados de 1 a 2 minutos dentro do programa (Ajuda › Tutoriais, ou **F1**) mostram cada
funcionalidade destacando a parte da tela correspondente.

## Instalação (Linux Mint / Ubuntu)

Requer Linux Mint 21 ou mais novo (Python 3.10+).

1. Baixe o programa: botão verde **Code › Download ZIP** nesta página (e descompacte), ou pelo terminal:
   ```bash
   git clone https://github.com/Generadevde/Noria.git
   ```
2. Abra um terminal **dentro da pasta** baixada e rode:
   ```bash
   ./scripts/instalar.sh
   ```
   O script instala o que faltar no sistema (pode pedir sua senha), prepara tudo e cria o atalho **NÓRIA** no menu,
   em *Escritório*. Também dá para abrir digitando `noria` no terminal.

**Atualizar:** baixe a versão nova e rode `./scripts/instalar.sh` de novo. **Remover:** `./scripts/desinstalar.sh`
(seus projetos nunca são apagados).

> Windows: o código é compatível (Python + Qt). Por enquanto, instale o Python 3.10+, rode
> `pip install -r requirements.txt` e depois `python -m noria` dentro da pasta.

## Onde ficam os seus projetos

Cada projeto é uma pasta comum (por padrão em `Documentos/NÓRIA/`):

```
As Sete Esferas/
├── projeto.noria     ← banco de dados (textos, fichas, notas, cronologia)
├── midia/            ← imagens e documentos importados
└── backups/          ← backups automáticos (.zip)
```

Para fazer uma cópia manual, basta copiar a pasta inteira com o programa fechado — ou usar
**Arquivo › Exportar projeto completo**.

## Atalhos mais usados

| Atalho | Ação |
|---|---|
| `Ctrl+K` | Ir para qualquer item pelo nome |
| `Ctrl+Shift+F` | Pesquisar em todo o projeto |
| `Ctrl+N` / `Ctrl+Alt+N` | Novo capítulo / nova cena |
| `Ctrl+S` | Salvar agora e guardar uma versão no histórico |
| `F11` | Modo foco · `F9` / `F10` esconde os painéis |
| `Ctrl+Shift+Enter` | Separador de cena |
| `Ctrl+Shift+E` | Exportar |
| `F1` | Tutoriais |

A lista completa está em **Ajuda › Atalhos de teclado**.

## NÓRIA VIVO (em desenvolvimento)

Na branch `noria-vivo`: Escrivaninha como porta de entrada, escrita livre, publicação local em edições congeladas
(um botão “Publicar” no editor, prévia e confirmar) e uma comunidade de leitores **fictícios**, simulada e
offline (opcional), com cara de rede social literária: feed, biblioteca, leitura de livro com comentários por
trecho, fórum, perfis, teorias, petições, debates e Power Scaling, Wiki dos fãs, criações rotuladas, fanarts
procedurais, eventos, premiações, rankings, mensagens e notificações. **Dois ambientes, duas atmosferas**: temas separados para escrever, para a comunidade e para a página
de leitura (*Ver › Aparência e temas…*).

IA local **com um clique**: *Ferramentas › IA local (baixar e ligar com um clique)…* baixa o llama.cpp oficial e o
Qwen3 8B (cerca de 5 GB, licença Apache 2.0), confere o arquivo e liga só quando precisa, só neste computador.
“Testar com meus capítulos” mede a qualidade e o tempo com os seus textos, numa cópia descartável da comunidade.

**Corretor ortográfico** (F7) com o Hunspell do sistema e o dicionário pt-BR do LibreOffice, baixado com um clique.

![Escrivaninha](docs/vivo/img/02-escrivaninha.png)
![Comunidade](docs/vivo/img/07-comunidade-inicio.png)

Veja [docs/vivo](docs/vivo/README.md), a [reformulação visual](docs/vivo/05-reformulacao-visual.md) e o
[registro de mudanças](CHANGELOG.md).

## Documentação

- [Manual de uso](docs/MANUAL.md)
- [Arquitetura e decisões técnicas](docs/ARQUITETURA.md)

## Para desenvolvedores

```bash
./scripts/executar.sh                        # roda a partir do código (cria .venv na primeira vez)
python -m pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python -m pytest   # 112 testes: núcleo, exportação, interface e a expansão NÓRIA VIVO
```

Tecnologia: Python 3.10+, Qt 6 (PySide6), SQLite. Sem outras dependências.

## Créditos

Fontes [Literata](https://github.com/googlefonts/literata), [EB Garamond](https://github.com/octaviopardo/EBGaramond12),
[Courier Prime](https://quoteunquoteapps.com/courierprime/) e [Inter](https://rsms.me/inter/) — SIL Open Font License.
Ícones [Lucide](https://lucide.dev) — licença ISC. Interface feita com [Qt for Python](https://www.qt.io/qt-for-python) (LGPL).
Ortografia: [Hunspell](https://hunspell.github.io) do sistema (LGPL/MPL) e o dicionário pt-BR
[VERO](https://github.com/LibreOffice/dictionaries/tree/master/pt_BR) do LibreOffice (LGPLv3/MPL), baixado à parte
pelo usuário — não vem dentro do NÓRIA.
