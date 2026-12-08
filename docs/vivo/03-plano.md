# NÓRIA VIVO · 03 · Plano, estado de cada etapa e matriz do anexo

Legenda: **validado** (testes automatizados passando + uso pela interface) · **implementado sem teste com IA real** ·
**parcial** · **ausente** (planejado, nada feito).

## Roadmap mestre

| Etapa | Estado | O que existe | O que falta |
|---|---|---|---|
| 0. Auditoria | validado | diagnóstico, benchmark reproduzível, baseline, testes isolados de `HOME` | — |
| 1. Escrivaninha | validado | escrita livre (com ou sem projeto), caixa de entrada, Continuar (cursor, seleção e rolagem entre sessões), Nova história (só título + destino), Novo capítulo pela ordem, Organizar (rascunho, capítulo, cena, dividir, juntar, levar/copiar para outro projeto com histórico), modo leitura com sumário e posição, barra curta Salvar · Organizar · Ler · Publicar, ambientes na barra lateral, **comparação de versões por palavra**, **substituição em todo o projeto com prévia** | corretor ortográfico, anotações ancoradas no modo leitura |
| 2. Publicações | validado | preparar/publicar em dois passos com prévia, composição explícita (capítulo + cenas + separadores), publicar seleção, fila (reordenar, cancelar), errata e nova edição (UID de parágrafo preservado), arquivar/retirar/voltar a circular, outbox idempotente, tela Publicações, leitura de cada edição | publicação agendada (opcional), página de obra com capa, exportação da biblioteca publicada |
| 3. Primeiros leitores | implementado sem teste com IA real | perfis persistentes por semente, leitura simulada por blocos e por edição, reações procedurais, fila de geração com orçamento, contexto restrito ao lido, validação de citações/spoiler/duplicata, comentários ancorados em parágrafos, respostas encadeadas com limite, autor comenta e recebe respostas, memória individual, provedor local, geração em thread, inspetor técnico | **avaliação humana com modelo real no notebook** (qualidade em PT-BR, latência), índice de fatos/alegações por capítulo, análise de capítulos maiores que o contexto em várias passagens |
| 4. Comunidade social | implementado | feed em cartões com filtros, fórum (categorias, fixados, populares, citações, moderação, seguir), teorias, enquetes, **pesquisa comunitária**, **mensagens privadas**, notificações configuráveis, curtidas, perfil do autor | avaliação com IA real |
| 5. Identidade do fandom | implementado sem teste com IA real | petições, cápsulas do tempo, entrevistas, fã-clubes, **debates e Power Scaling**, **Wiki pública com citações**, **resenhas, dossiês, memes, “E se?”, iceberg**, leituras coletivas, indicações | eventos, premiações, rankings, papéis em grupos |
| 6. Integração 1.0 | parcial | adesão por projeto, backups da comunidade, tutoriais, benchmark até 5.000 perfis, **reformulação visual** (temas por ambiente, navegação, Escrivaninha, leitura de livro, comunidade social) | comunidades isoladas por universo, moderação por nível de linguagem |
| 7. Expansões | parcial | conselho editorial privado; **ficção de fã opcional** (rotulada) | fanarts, mapas, relações em grafo, corretor ortográfico |
| 8. Distribuição | ausente | — | atualizador, instalador Windows |

## Reformulação visual

Concluída nesta etapa; detalhes, validação item a item e o que ficou de fora em
[05-reformulacao-visual.md](05-reformulacao-visual.md).

## Próximo passo recomendado

1. **Testar a IA local no notebook** (Ryzen 7 7735HS, 24 GB): rodar `llama-server` com um modelo pequeno em PT-BR
   (por exemplo Qwen 2.5/3.x de 3B–8B quantizado), ligar em Configurações › IA local, publicar 3 capítulos reais de
   teste, avançar 3–5 dias e gerar. Avaliar: os comentários soam como leitores diferentes? Citam certo? Lembram do
   capítulo anterior? Quanto tempo leva cada texto? Ajustar orçamento/contexto pelo que for medido.
2. Avaliar com a IA real as criações (resenhas, dossiês, “E se?”), os debates e a Wiki: tom, citações, variedade.
3. Eventos, premiações e rankings (ficam ocultos na navegação até existirem).

## Matriz do anexo de expansão comunitária

| Requisito do anexo | Implementação encontrada | Evidência | Estado |
|---|---|---|---|
| 02 Interface agrupada (Descobrir/Conversar/Participar/Cultura/Identidade), 1366×768 | navegação própria recolhível com favoritos; a barra geral sai na comunidade | `ui/community/shell.py`, `test_ui_redesign.py`, capturas `img/07…21` | validado |
| 03 Petições: campos, origem, escopo, meta proporcional | `community/petitions.py` | `test_vivo_petitions.py` | validado |
| 03.2 Ciclo de vida separado da posição do autor; revisões | estados + posições + `petition_revisions` | E06, E07, E08 | validado |
| 03.3 Assinatura única, elegibilidade, retirada, placar real | UNIQUE + `_eligible` + `campaign_step` | E03, E04, E05 | validado |
| 03.4 Tela de petições, resposta pública ou rascunho | páginas Petições/Petição/Responder | `test_community_screens_end_to_end` | validado |
| Contrapetições | `petition_links` + geração com origem | E09 | implementado sem teste com IA real |
| 04 Debates organizados e Power Scaling | `culture.py` (debates, rodadas, votos) + páginas | `test_debate_rounds_sources_and_votes` | implementado sem teste com IA real |
| 05 Iceberg de mistérios | mistérios como criação de fã, nível por obscuridade, esclarecidos só pelo autor | `test_fan_creations_cited_labeled_and_optional` | implementado sem teste com IA real |
| 06 Documentários/dossiês | dossiês com seções e fonte por seção | idem | implementado sem teste com IA real |
| 07 Recomendações e crescimento orgânico | indicações entre quem conversa, registradas com origem e resultado | `test_sessions_recommendations_and_private_messages` | validado |
| 08 Lendas e história cultural | `activity_log` (base), fã-clubes | — | parcial |
| 09 Universos alternativos “E se?” | criação rotulada “não canônica” (divergência, premissas, resultado) | `test_fan_creations…` | implementado sem teste com IA real |
| 10 Leituras coletivas | sessões com tópico próprio; entrar não marca leitura | `test_sessions…` | validado |
| 11 Previsões | teorias com edições conhecidas no momento + cápsula automática antes de cada edição | `test_theory_before_revelation_and_capsule` | parcial (sem entidade “previsão” separada) |
| 12 Participação autoral | comentário, tópico, resposta, consulta, resposta a petição; ações persistem | E11 | validado |
| 13 Eventos interligados com limite de cadeia | profundidade de respostas, máximo de mensagens por tópico, orçamento por avanço | E25 | validado |
| 14 Arquitetura extensível | pacotes separados, banco com migração versionada (v1→v2), ambientes só aparecem quando existem | `store.py` | parcial (sem “contrato de recurso” formal) |
| 15 Desempenho medido | `scripts/bench_comunidade.py`, `medicoes/` | 50/300/1.000/5.000 perfis | validado (sem IA) |
