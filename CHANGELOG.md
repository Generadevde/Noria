# Registro de mudanças

## NÓRIA VIVO — em desenvolvimento (branch `noria-vivo`, 07/12/2026)

Expansão opcional sobre o NÓRIA 1.0.0. Projetos continuam abrindo na 1.0.0 (o esquema principal não mudou).
Detalhes e o que ainda falta: [docs/vivo/](docs/vivo/README.md).

### Tempo real e textos sozinhos (08/12/2026, a pedido do autor)
- A comunidade vive em **tempo real** por padrão: anda com o relógio de verdade em qualquer tela do NÓRIA e, ao abrir
  o programa, alcança o tempo em que ele ficou fechado (dia a dia no primeiro mês, semana a semana depois; nada roda
  escondido com o programa fechado). Pausar congela tudo e o tempo pausado não conta. Os ritmos antigos continuam em
  Simulação (“Só quando eu avançar”, rápido, muito rápido).
- Com a IA local ligada, os leitores **escrevem sozinhos**, sem aprovação, um texto por vez em segundo plano; se a IA
  falhar, tenta de novo depois de uma hora, sem encher a tela de avisos. Desligável em Configurações da comunidade.
- Download da IA: a barra nunca mostra mais baixado do que o total.

### Mais eventos, fã-clubes com líderes, reputação e restauração (08/12/2026)
- Eventos novos: **semana de releitura** (sessão de releitura; só capítulos já terminados; releituras registradas),
  **retrospectiva** e **aniversário da obra** (tópico com números dos registros), **lançamento** de capítulo (mais
  descobertas, cada uma marcada com a origem). O formulário mostra o efeito de cada tipo. Comunidade na versão 7
  (aditiva, com cópia antes de atualizar).
- **Líderes nos fã-clubes**, escolhidos pela reputação na obra, estáveis e com histórico.
- **Reputação dos leitores** por obra e área, contada nos registros (aba “Reputação” no perfil).
- **Restaurar a comunidade** pela tela, guardando a atual antes e reenviando o que foi publicado depois da cópia.

### O que faltava (08/12/2026)
- **Eventos**: maratona de leitura (leitura 1,6× mais rápida para quem entra), semana de teorias, concurso de
  criações (termina com premiação) e perguntas ao autor (abre entrevista); criar e cancelar; entrada pelo perfil.
- **Premiações** com indicados tirados dos registros (mínimo de dois por categoria), voto único por categoria e só de
  quem conhece o indicado; **rankings** por período com variação diária; **fanarts** procedurais a partir de
  elementos conferidos no trecho lido. Comunidade na versão 6 (aditiva), com cópia de segurança antes de atualizar.
- **Corretor ortográfico** com o Hunspell do sistema: sublinhado, sugestões, dicionário pessoal, ignorar na sessão,
  nomes do universo aceitos; dicionário pt-BR (VERO) com um clique numa versão fixa conferida por SHA-256; F7.
- **Teste da IA com os seus capítulos**: ~11 textos pelo caminho real numa cópia descartável, com tempos, motivos de
  recusa e relatório com campos de nota.
- Mensagens longas na barra inferior terminam em “…” (texto inteiro na dica); o botão do quadro de cenas virou
  “Cenas” (com o número só quando há cenas).
- Janelas pequenas ou pela metade da tela (até 1024×600): cabeçalho do editor e da comunidade se compactam (Publicar,
  ← Escrivaninha e “Simulada · offline” nunca somem), ações da Escrivaninha descem para baixo do cartão, sem rolagem
  lateral; porcentagem de leitura não fica mais cortada.
- Escala das letras (até 140%) respeitada também em títulos de seções, tela inicial, notas, pesquisa e “Sobre”; os
  limites de compactação e a largura inicial dos painéis acompanham a escala.

### Reformulação visual e de navegação (07/12/2026)
- **Temas centralizados**: Literário, Nebulosa, Biblioteca clássica, Noturno, Luz, Sépia e Personalizado; um tema
  para a escrita, outro para a comunidade e outro para a página de leitura; fontes, escala das letras e densidade.
  Contraste conferido por teste. *Ver › Aparência e temas…*
- **Barra geral com nomes** (recolhível; recolhe sozinha em telas pequenas) e Configurações num menu.
- **Escrivaninha** como porta de entrada (reabre o último projeto nela): continuar escrevendo com o trecho onde
  parou, ações rápidas, obras com capa e progresso, recentes, rascunhos livres; metas e backups recolhíveis.
- **Editor**: botão Publicar sempre à vista, capítulo anterior/próximo (Ctrl+PgUp/PgDown), indicação de salvamento.
- **Publicar** em um passo com prévia em página de livro e numeração; tipos prólogo, epílogo e texto livre.
- **Modo leitura** em página de papel/sépia/noturno/claro, imersivo.
- **Comunidade** reconstruída como plataforma social: cabeçalho próprio, navegação agrupada com favoritos, feed em
  cartões com filtros, biblioteca e página da obra, leitura de livro com gaveta de discussão por trecho e
  comentários gerais, fórum com fixados/populares/citações/moderação, perfis com avatares procedurais (inspetor
  técnico separado), perfil do autor editável, notificações configuráveis com modo silencioso, painel do autor,
  área de Simulação (ritmo natural/acelerado, população, IA, fila, consumo) e todos os módulos com apresentação
  própria. Detalhes: [docs/vivo/05-reformulacao-visual.md](docs/vivo/05-reformulacao-visual.md).

### Cultura do fandom (anexo)
- Resenhas, dossiês com fontes por seção, memes, cenários “E se?” e mistérios (iceberg por obscuridade); ficção de
  fã opcional. Sempre rotulados como não canônicos; citações conferidas no texto publicado; contexto limitado ao
  que cada leitor terminou de ler.
- Debates organizados e Power Scaling por rodadas, com votos (incluindo “evidência insuficiente”).
- Wiki pública com afirmações citadas (fato × interpretação) e “até o capítulo X”.
- Leituras coletivas, indicações entre leitores (descoberta registrada com origem), mensagens privadas e curtidas.

### Escrivaninha
- Escrita livre com salvamento imediato, sem escolher universo/livro/capítulo; **Caixa de entrada** quando não há
  projeto aberto (é um projeto comum, com versões, backups e lixeira).
- **Continuar escrevendo** retoma o último texto com cursor, seleção e rolagem, também depois de fechar o programa.
- **Nova história**: só título e destino (universo existente, novo ou história independente).
- **Novo capítulo** entra logo depois do capítulo atual, com nome pela ordem.
- **Organizar**: transformar em rascunho/capítulo/cena mantendo a identidade, dividir por títulos ou separadores,
  juntar textos, levar ou copiar para outro projeto (com o histórico de versões), sempre com prévia.
- **Modo leitura** (F5) com sumário, letra ajustável e posição guardada.
- Barra curta no topo do texto: Salvar · Organizar · Ler · Publicar (só ícones em telas estreitas).
- Barra lateral em ambientes: Escrivaninha, Universo, Publicações, Comunidade, Painel do autor. Atalhos antigos
  mantidos; Ctrl+8 Publicações, Ctrl+9 Comunidade.

### Publicações
- Preparar e publicar em dois passos, com prévia exata (texto do capítulo + cenas + separadores) ou só a seleção.
- Edições congeladas (o banco impede alterar), parágrafos com identidade estável entre erratas, fila de lançamentos,
  errata/nova edição, arquivar, retirar de circulação, voltar a circular, cancelar itens da fila.
- Saída para a comunidade por outbox idempotente, reconciliada ao abrir o projeto.

### Comunidade simulada (offline)
- Banco separado; adesão explícita por projeto; rótulo “Comunidade simulada · Offline” em todas as telas.
- Perfis fictícios persistentes por semente (50 a 5.000), com camadas, arquétipos, traços e estilo.
- Leitura simulada por parágrafo e por edição, descoberta, reações, relógio que só anda quando o autor manda, pausa.
- IA local opcional (servidor compatível com OpenAI, só no próprio computador), em thread separada, com orçamento,
  contexto restrito ao que cada leitor leu, citações conferidas e nada inventado quando a verificação recusa.
- Leitura social com comentários ancorados em parágrafos; o autor comenta e recebe respostas.
- Fórum com limite de spoiler; **petições** com revisões, assinaturas únicas e elegíveis, meta proporcional,
  contrapetições e resposta do autor separada do estado da campanha.
- Inspetor técnico do leitor (memórias e traços), backup da comunidade, benchmarks.

### Investigar e participar
- **Teorias** como entidades: hipótese original nunca reescrita, edições que existiam quando surgiram, pista citada
  conferida, posições dos leitores com histórico, revisão pelo autor da teoria depois de capítulos novos.
  Confirmar ou refutar só o autor, apontando a publicação.
- **Cápsulas do tempo** automáticas antes de cada edição chegar aos leitores (e manuais), com comparação antes × agora.
- **Enquetes** com voto único por leitor elegível; percentuais sempre calculados dos votos.
- **Entrevistas**: o autor abre (temas permitidos/proibidos, limite de spoiler), leitores perguntam, respostas ficam
  privadas até publicar; quem perguntou lembra da resposta.
- **Fã-clubes** que surgem de interesse persistente numa obra, com adesão decidida por cada perfil.

### Ferramentas de escrita
- Substituir em todo o projeto com prévia e escolha de cada ocorrência (Ctrl+Shift+H); versão guardada antes.
- Histórico de versões: “Comparar com o texto atual” (diferenças por palavra) e “Copiar seleção”.
- Conselho editorial privado (Ferramentas): IA local analisa só o texto escolhido; observações com trecho exato.

### Outros
- Testes não escrevem mais na pasta pessoal; 39 testes novos (80 no total).
- Scripts: `bench.py`, `bench_comunidade.py`, `capturas.py`. Três tutoriais novos (F1).

## 1.0.0 — 26/11/2026
Primeira versão: manuscrito, enciclopédia, relações, cronologia, notas, galeria, pesquisa, versões, backups,
exportação DOCX/PDF/EPUB/TXT/MD e tutoriais.
