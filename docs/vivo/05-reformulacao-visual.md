# NÓRIA VIVO — Reformulação visual, navegação e experiência

Este documento registra o que foi feito a partir do pedido “Reformulação visual, navegação e experiência do
usuário”, como cada item foi atendido, o que foi verificado e o que ficou de fora (com o motivo). Nenhum núcleo
foi reconstruído: manuscritos, publicações congeladas, leitores, memórias e bancos continuam os mesmos.

## 1. Auditoria (antes)

- A comunidade tinha **três colunas permanentes** (barra geral do NÓRIA, menu interno e painel direito), páginas em
  HTML simples, fonte pequena e aparência de formulário administrativo (veja as capturas antigas no histórico do
  git, commit `7fee20f`).
- Um único tema (escuro/claro) para tudo, com cores espalhadas em algumas telas.
- A barra geral só tinha ícones; a Escrivaninha era uma lista com pouco aproveitamento do centro.
- A leitura social parecia um documento sendo editado, com o painel de comentários sempre aberto.

## 2. O que mudou

### Sistema central de temas (`noria/ui/theme.py`)
- Sete temas: **Literário** (carvão e bronze), **Nebulosa** (azul profundo e violeta), **Biblioteca clássica**,
  **Noturno**, **Luz**, **Sépia** e **Personalizado** (fundo, superfícies, destaque e texto escolhidos pelo autor).
- **Ambientes**: um tema para a escrita (o programa todo), outro para a comunidade (aplicado só na árvore da
  comunidade) e um tema de **página de leitura** (papel, sépia, noturno, claro).
- Fonte da interface, fonte dos títulos, fonte/tamanho/largura da leitura, **escala** das letras (85–140%) e
  **densidade** (compacta, confortável, espaçosa). Tudo em *Ver › Aparência e temas…* (ou Configurações), com
  prévia na hora; “Cancelar” devolve o que era; salvo em `config.json` (`aparencia`).
- Nomes antigos (`dark`/`light`) continuam aceitos. Teste automático confere o **contraste** (texto principal ≥ 7:1,
  secundário ≥ 3:1, texto do botão ≥ 3:1) em todos os temas.

### Componentes reutilizáveis (`noria/ui/kit.py`)
Cartões (social, destaque, mosaico, linha clicável), **avatares procedurais** (gradiente + sete padrões + iniciais,
diferentes por semente), **capas tipográficas** geradas do título público, barras de progresso e de votação,
estados vazios, cabeçalhos de seção, seletor segmentado (filtros), grade que quebra linha, página rolável com
coluna de largura máxima e avisos discretos (“toast”). Ícones novos da Lucide (licença ISC), coloridos pelo
ambiente.

### Navegação principal
- Barra geral **com nomes**: Escrivaninha, Manuscritos, Enciclopédia, Cronologia, Notas, Galeria, Publicações,
  Comunidade, Pesquisa e Configurações (menu com Aparência, Preferências, Projeto, Painel do projeto, Backups e
  Lixeira). Todos os itens têm dica explicativa.
- Recolhe só para ícones com um clique (a escolha é lembrada) e **sozinha** quando o espaço aperta (1366×768 com os
  dois painéis abertos).
- A Escrivaninha, o modo leitura e a comunidade ocupam a tela toda: os painéis do projeto saem e **voltam como
  estavam** ao sair.
- Na comunidade a barra geral sai de cena; o botão **“← Escrivaninha”** fica sempre no cabeçalho.

### Escrivaninha (porta de entrada)
- Ao abrir o programa, o último projeto é reaberto **direto na Escrivaninha** (pode desligar em Preferências).
- “Continuar escrevendo” com o fim do texto onde você parou, e ações: Escrita livre, Novo capítulo, Nova história,
  Continuar um rascunho, Preparar publicação.
- Obras com capa, capítulos, palavras e quanto já foi publicado; Textos recentes; Rascunhos livres (com
  “Organizar”). Metas, backups e dados do projeto ficam numa área **recolhível**.

### Editor
- Botão **Publicar** sempre visível (primário), capítulo **anterior/próximo** (também Ctrl+PgUp/PgDown), indicação
  de salvamento ao lado do contador, botão “Universo” que abre/fecha personagens e fatos ligados ao texto. Todos os
  recursos anteriores preservados (modo foco, quadro de cenas, formatação, localizar…).

### Publicação
- Um passo só: título, obra, tipo e **numeração** já preenchidos a partir do manuscrito; **prévia em página de
  livro** ao lado; “Publicar agora” ou “Guardar na fila”. Tipos novos: prólogo, epílogo e texto livre (além de
  capítulo, conto, extra, parte, livro completo). Edições continuam congeladas.

### Comunidade como plataforma social (`noria/ui/community/`)
- **Cabeçalho próprio**: voltar à Escrivaninha, selo “Simulada · offline”, seletor de obra (quando há mais de uma),
  pesquisa, relógio da simulação, avançar, gerar textos, pausar, **sino de notificações** e o **seu avatar**.
- **Navegação interna** em grupos recolhíveis (Descobrir, Conversar, Participar, Cultura da comunidade,
  Identidade), **favoritos** (clique direito ou estrela no topo da página) e modo só-ícones. Áreas novas entram por
  registro (`AREAS` + `page_<chave>`), sem refazer a navegação.
- **Início**: feed em cartões (publicações, comentários, tópicos, teorias, petições, debates, criações,
  fã-clubes, enquetes, entrevistas, indicações) com filtros por assunto, por obra e por **recentes/relevantes**;
  coluna lateral com números honestos (cadastrados × ativos × textos gerados) e “Esperando você”.
- **Biblioteca** em cartões ou lista; **página da obra** com capa, capítulos, resenhas, comentários, discussões,
  fã-clubes e leitores mais presentes (sinopse privada nunca é usada).
- **Leitura social com cara de livro**: título da obra, número e título do capítulo, coluna central com tipografia
  literária, separadores de cena, capítulo anterior/seguinte, barra de progresso, tema de leitura próprio, letra e
  largura ajustáveis e **tela cheia** (Esc sai). Trechos comentados têm um **marcador discreto**; clicar num
  parágrafo abre a **gaveta de discussão** daquele trecho (comentários, respostas aninhadas, curtidas, responder
  como autor); “Comentários do capítulo” fica separado. A gaveta pode ser redimensionada (lembrada), fechada (a
  leitura recupera o espaço) ou **destacada** numa janela.
- **Fórum** com categorias, fixados, populares da semana, recentes, respostas encadeadas com citação, seguir
  tópico, fixar/arquivar e **moderação** (ocultar/mostrar mensagens). O autor responde no próprio tópico.
- **Perfis de leitor** com faixa, avatar, biografia, interesses em palavras (não números), estatísticas, abas
  (atividade, comentários, teorias, contribuições, leituras). Traços, memória e parâmetros ficam no **Inspetor
  técnico**, separado.
- **Perfil do autor** editável (nome, usuário, biografia, avatar gerado ou imagem sua copiada para a pasta da
  comunidade), comunicados, participações, declarações e respostas a petições. Selos diferenciam **opinião do
  autor**, **declaração autoral**, **revelado oficialmente** e **publicado · canônico**.
- Módulos com apresentação própria: Power Scaling e debates (lados A × B, rodadas, fontes, votação com “evidência
  insuficiente”), petições (meta, progresso, organizador, apoiadores, contrapetições, resposta oficial), teorias
  (pistas citadas, apoio, histórico), iceberg em camadas, fã-clubes com identidade visual, entrevistas em perguntas
  e respostas, Wiki enciclopédica com referências e histórico, memes, resenhas com estrelas, dossiês por seção,
  “E se?”, cápsulas antes × agora, leitura coletiva, mensagens privadas em conversa.
- **Notificações** configuráveis (respostas, menções, tópicos, entrevistas, petições, discussões seguidas,
  teorias, fã-clubes, processamento concluído), **modo silencioso** e “marcar tudo como visto”. Nenhuma cobrança:
  sem punição por ausência e sem perda de progresso.
- **Simulação**: relógio em **tempo real** (padrão, decisão do autor em 08/12/2026: anda em qualquer tela e alcança
  o tempo em que o NÓRIA ficou fechado), avanço manual, ritmos rápidos (1 h e 6 h por minuto, com a comunidade na
  tela), pausa, população por camada, ativos × cadastrados × textos gerados, estado da
  IA, fila, consumo (banco, modelo e memória do servidor da IA quando ligado) e histórico de avanços.
- **Painel do autor**: petições sem resposta, perguntas de entrevista, respostas recentes a você, verbetes para
  revisar, teorias mais discutidas e mistérios em aberto.

## 3. Validação (seção 24 do pedido)

| Pergunta | Resposta e evidência |
|---|---|
| Escrever e publicar sem vários menus? | Sim: “Publicar” no topo do editor → prévia → confirmar (`test_publish_dialog_one_step`, `test_navigation_desk_and_editor`). |
| A comunidade parece uma plataforma social independente? | Cabeçalho, navegação e tema próprios; feed em cartões (capturas 07–27). |
| Está claro como voltar à Escrivaninha? | Botão “← Escrivaninha” sempre visível; testado. |
| Painéis laterais recolhíveis? | Barra geral, painéis do projeto, menu da comunidade e gaveta de discussão (testados). |
| A leitura parece um livro? | Página de papel, tipografia literária, capítulos, progresso, tela cheia (captura 10). |
| Comentários por trecho funcionam? | Sim, com marcador e gaveta; comentário geral separado (testes de leitura). |
| O autor participa das discussões? | Comenta, responde, cita, curte, cria tópicos/comunicados, responde petições e entrevistas (testes). |
| Perfis com identidade visual própria? | Avatares e faixas procedurais por semente, interesses em palavras (captura 17). |
| Temas consistentes? | Um gerador de folha de estilos para todos; contraste testado em todos os temas. |
| Legível em telas menores? | Testes e capturas em 1366×768; a barra geral se recolhe; colunas laterais só em telas largas; nomes que quebram linha em colunas estreitas. |
| Dados anteriores preservados? | Nenhuma migração no projeto; comunidade só ganhou tabelas novas (versões 5 e 6, aditivas, com cópia de segurança antes de atualizar). |
| Testes anteriores passam? | Sim: **126 testes** passando (os de interface foram atualizados para a nova tela, mantendo o que verificam). |
| Projetos vazios e grandes? | Todas as áreas abrem sem leitores (`test_community_empty_states`) e com dados; medição com 5.000 perfis: 0,58 s por dia simulado, fora da tela. |
| A geração congela o editor? | Não: geração e avanço de populações grandes rodam em threads próprias. |
| Leitores acessam informação privada? | Não: a comunidade só recebe blocos publicados; criações e verbetes usam só o que cada leitor terminou de ler (testes de privacidade). |

## 4. Concluído depois (08/12/2026) e o que ainda depende de você

Feito nesta etapa (antes listado como “não feito”):

- **Eventos** (área própria em *Participar*): maratona de leitura (leitores participantes leem 1,6× mais rápido),
  semana de teorias, concurso de criações (de um tipo escolhido, encerra com premiação automática) e perguntas ao
  autor (abre uma entrevista). Você cria e pode cancelar; os leitores decidem entrar segundo o perfil. Capturas 23–24.
  Depois da revisão vieram mais quatro: **semana de releitura** (abre uma leitura coletiva de releitura; quem
  participa volta só a capítulos que já terminou, e cada releitura fica registrada), **retrospectiva** e
  **aniversário da obra** (abrem um tópico com números contados nos registros — sem registro, a linha não aparece) e
  **lançamento** de um capítulo (mais leitores descobrem a obra; cada descoberta causada pelo evento fica marcada com
  a origem). Capturas 30–31.
- **Cargos nos fã-clubes**: com 6 membros ou mais o clube ganha líderes (um a cada 12 membros, até 3), escolhidos
  pela reputação na obra; quem já lidera só sai se cair para fora da folga, e cada troca fica no histórico. Captura 32.
- **Reputação dos leitores**: não é atributo do perfil — é contada nos registros (teorias confirmadas e apoiadas,
  curtidas e respostas recebidas, criações premiadas, argumentos com fonte, petições que bateram a meta, verbetes
  aprovados), separada por obra e por área, com nível (iniciante, em ascensão, reconhecido, referência). Aba
  “Reputação” no perfil. Captura 33.
- **Restaurar a comunidade** (Configurações da comunidade › Restaurar um backup…): lista as cópias com data e número
  de perfis, confere a integridade, guarda a comunidade atual antes de trocar e, depois, reenvia o que você publicou
  depois da cópia (sem duplicar). O manuscrito nunca é tocado.
- **Premiações** (*Cultura*): indicados tirados dos registros (capítulos mais lidos, teorias, criações, comentários,
  leitores, personagem mais citado), mínimo de dois por categoria, um voto por leitor e categoria, e só vota quem
  conhece o indicado. Resultado com barras e vencedor. Captura 25.
- **Rankings** (*Descobrir*): capítulos, teorias, petições, criações, comentários, leitores mais ativos e Power
  Scaling, em 7 dias, 30 dias ou desde o início, com setas comparando com o dia anterior. Captura 26.
- **Fanarts** (*Cultura*): ilustração desenhada por regras (sem imagens de fora) a partir de elementos que o leitor
  tirou de um trecho que leu — a verificação recusa elemento que não está no trecho. Rótulo “não canônica”. Captura 27.
- **Corretor ortográfico** (F7 liga e desliga): sublinhado ondulado no editor, sugestões no botão direito, “Adicionar
  ao dicionário” (pessoal) e “Ignorar nesta sessão”; nomes da enciclopédia, títulos e o nome do projeto contam como
  palavras certas. Usa o Hunspell do sistema (o Linux Mint já traz), ~7 µs por palavra. O dicionário pt-BR (VERO,
  do LibreOffice, LGPL/MPL) baixa com um clique em *Ferramentas › Ortografia e dicionários…*, numa versão fixa conferida por
  SHA-256. Captura 28.
- **Teste da IA com os seus capítulos** (*Ferramentas › IA local… › Testar com meus capítulos*): pede ~11 textos
  pelo caminho real (comentários, teoria, resenha, dossiê, fanart, mistério, Wiki, debate e mensagem privada) numa
  **cópia descartável** da comunidade, mede o tempo de cada um, registra o que a verificação recusou e por quê, e
  grava um relatório em *Documentos › NÓRIA › Relatórios* com espaço para você dar nota. Captura 29.

Continua dependendo de você:

- **A qualidade real do Qwen3 8B não foi medida aqui.** O ambiente de desenvolvimento não pode executar o modelo
  baixado; o teste acima existe para você rodar no notebook (5–20 minutos) e julgar com os seus capítulos. As
  capturas com textos usam o **provedor de QA** dos testes (frases fixas como “Estudo 893665234”), só para mostrar a
  interface preenchida — por isso aparecem títulos repetitivos.
- Não há rolagem horizontal infinita nem animações pesadas, de propósito (legibilidade e desempenho).
- Grafo de relações, atualizador e instalador para Windows continuam no backlog ([03-plano.md](03-plano.md)).

## 5. Capturas

Todas em `docs/vivo/img/` (1366×768; algumas também em 1920×1080), geradas por
`python scripts/capturas.py --out pasta --size 1366x768 --qa-texts [--dic pasta-do-pt_BR]` num diretório temporário:
01 início · 02 Escrivaninha · 03 editor · 04 modo leitura · 05 publicar · 06 publicações · 07 feed da comunidade ·
08 biblioteca · 09 obra · 10 leitura social · 11 gaveta do trecho · 12 fórum · 13 tópico · 14 petição · 15 debate ·
16 leitores · 17 perfil de leitor · 18 perfil do autor · 19 notificações · 20 simulação · 21 configurações ·
22 aparência e temas · 23 eventos · 24 concurso de fanarts · 25 premiação · 26 rankings · 27 fanarts ·
28 corretor ortográfico · 29 IA local (com o teste pelos capítulos) · 30 semana de releitura ·
31 tópico da retrospectiva · 32 fã-clube com líderes · 33 reputação no perfil.
