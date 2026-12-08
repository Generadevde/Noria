# NÓRIA VIVO · 03 · Plano, estado de cada etapa e matriz do anexo

Legenda: **validado** (testes automatizados passando + uso pela interface) · **implementado sem teste com IA real** ·
**parcial** · **ausente** (planejado, nada feito).

## Roadmap mestre

| Etapa | Estado | O que existe | O que falta |
|---|---|---|---|
| 0. Auditoria | validado | diagnóstico, benchmark reproduzível, baseline, testes isolados de `HOME` | — |
| 1. Escrivaninha | validado | escrita livre (com ou sem projeto), caixa de entrada, Continuar (cursor, seleção e rolagem entre sessões), Nova história (só título + destino), Novo capítulo pela ordem, Organizar (rascunho, capítulo, cena, dividir, juntar, levar/copiar para outro projeto com histórico), modo leitura com sumário e posição, barra curta Salvar · Organizar · Ler · Publicar, ambientes na barra lateral, **comparação de versões por palavra**, **substituição em todo o projeto com prévia**, **corretor ortográfico** (Hunspell + pt-BR com um clique) | anotações ancoradas no modo leitura |
| 2. Publicações | validado | preparar/publicar em dois passos com prévia, composição explícita (capítulo + cenas + separadores), publicar seleção, fila (reordenar, cancelar), errata e nova edição (UID de parágrafo preservado), arquivar/retirar/voltar a circular, outbox idempotente, tela Publicações, leitura de cada edição | publicação agendada (opcional), página de obra com capa, exportação da biblioteca publicada |
| 3. Primeiros leitores | implementado sem teste com IA real | perfis persistentes por semente, leitura simulada por blocos e por edição, reações procedurais, fila de geração com orçamento, contexto restrito ao lido, validação de citações/spoiler/duplicata, comentários ancorados em parágrafos, respostas encadeadas com limite, autor comenta e recebe respostas, memória individual, provedor local, geração em thread, inspetor técnico | **avaliação humana com modelo real no notebook** (a ferramenta existe: *IA local › Testar com meus capítulos*; falta rodar e dar nota), índice de fatos/alegações por capítulo, análise de capítulos maiores que o contexto em várias passagens |
| 4. Comunidade social | implementado | feed em cartões com filtros, fórum (categorias, fixados, populares, citações, moderação, seguir), teorias, enquetes, **pesquisa comunitária**, **mensagens privadas**, notificações configuráveis, curtidas, perfil do autor | avaliação com IA real |
| 5. Identidade do fandom | implementado sem teste com IA real | petições, cápsulas do tempo, entrevistas, fã-clubes, **debates e Power Scaling**, **Wiki pública com citações**, **resenhas, dossiês, memes, “E se?”, iceberg**, leituras coletivas, indicações, **eventos, premiações, rankings, fanarts**, **líderes de fã-clubes e reputação por contexto** | — |
| 6. Integração 1.0 | parcial | adesão por projeto, backups da comunidade, tutoriais, benchmark até 5.000 perfis, **reformulação visual** (temas por ambiente, navegação, Escrivaninha, leitura de livro, comunidade social) | comunidades isoladas por universo, moderação por nível de linguagem |
| 7. Expansões | parcial | conselho editorial privado; **ficção de fã opcional** (rotulada); **fanarts procedurais**; **corretor ortográfico**; **teste da IA pelos capítulos** | mapas, relações em grafo |
| 8. Distribuição | ausente | — | atualizador, instalador Windows |

## Reformulação visual

Concluída nesta etapa; detalhes, validação item a item e o que ficou de fora em
[05-reformulacao-visual.md](05-reformulacao-visual.md).

## Próximo passo recomendado

1. **Testar a IA local no notebook**: *Ferramentas › IA local…* → “Baixar e ligar” (Qwen3 8B) → publique 2–3
   capítulos reais, avance 3–5 dias na comunidade → “Testar com meus capítulos”. O relatório (Documentos › NÓRIA ›
   Relatórios) mostra cada texto, o tempo, o que a verificação recusou e tem campos de nota. Avaliar: os leitores
   soam diferentes? Citam certo? Algum spoiler? Português natural? Tempo aceitável? Ajustar orçamento/contexto.
2. Com o relatório em mãos, ajustar os prompts dos tipos com nota baixa (o caminho de geração é o mesmo da
   comunidade, então a melhora vale para os dois).
3. Moderação por nível de linguagem e controles de bem-estar (ocultar números, silenciar perfis), tutoriais novos, mapas e relações em grafo.

## Matriz do anexo de expansão comunitária

| Requisito do anexo | Implementação encontrada | Evidência | Estado |
|---|---|---|---|
| 02 Interface agrupada (Descobrir/Conversar/Participar/Cultura/Identidade), 1366×768 | navegação própria recolhível com favoritos; a barra geral sai na comunidade | `ui/community/shell.py`, `test_ui_redesign.py`, capturas `img/07…27` | validado |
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
