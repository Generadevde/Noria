# NÓRIA VIVO · 04 · Testes de aceitação

Suíte completa: **80 testes aprovados** (41 originais + 39 novos), Python 3.13, PySide6 6.12, `QT_QPA_PLATFORM=offscreen`.

```bash
QT_QPA_PLATFORM=offscreen python -m pytest            # tudo
QT_QPA_PLATFORM=offscreen python -m pytest tests/test_vivo_*.py
```

Os testes que usam “IA” rodam com `tests/fake_provider.py` (provedor determinístico **só de QA**). Eles provam regras
(escopo, citações, privacidade, idempotência), **não** a qualidade dos textos. Avaliação com modelo real: não executada.

## Documento mestre

| ID | Resultado | Onde |
|---|---|---|
| T01 projeto 1.0.0 | aprovado | `test_old_version_still_opens_project` + 41 testes originais |
| T02 escrita livre sem projeto | aprovado | `test_free_writing_without_project_and_continue` |
| T03 converter rascunho | aprovado | `test_free_text_and_place`, `test_split_merge_nodes`, `test_move_between_projects` |
| T04 capítulo com cenas | aprovado | `test_compose_chapter_with_scenes_order_and_separators` |
| T05 publicar seleção | aprovado | `test_publish_selection_only` |
| T06 rascunho muda depois | aprovado | `test_edition_is_frozen_and_errata_keeps_anchors` |
| T07 errata e nova edição | aprovado (parcial: remapeamento de âncora por UID de parágrafo) | idem |
| T08 queda entre outbox e projeção | aprovado | `test_outbox_crash_recovery_is_idempotent` |
| T09 segredo privado | aprovado | `test_private_material_never_reaches_community`, `test_reader_never_sees_unread_or_private` |
| T10 instrução maliciosa no texto | aprovado (estrutural) | `test_reader_never_sees_unread_or_private` |
| T11 capítulo longo, pista no final | não executado (janela contínua implementada; análise em várias passagens não) | — |
| T12 leitor só leu caps. 1–2 | aprovado | `test_reader_never_sees_unread_or_private` |
| T13 gostos divergentes | não executado com modelo real | — |
| T14 fechar/reabrir | aprovado | `test_comment_generation_with_sources`, `test_goal_does_not_accept_or_close_and_response_persists` |
| T15 citação inexistente | aprovado | `test_invented_quote_is_rejected` |
| T16 comentário em edição antiga | parcial (comentário guarda a edição; tela troca de edição e marca “sobre outra edição”) | interface |
| T17 tópico e resposta encadeada | aprovado | `test_author_forum_topic_gets_replies`, `test_author_comment_gets_contextual_replies` |
| T18 teorias antes da revelação | aprovado (com provedor de QA) | `test_theory_before_revelation_and_capsule` |
| T19 cápsula antes/depois | aprovado | idem |
| T20–T21 Power Scaling / nomes iguais | parcial: Power Scaling por rodadas, com fontes e votos, aprovado (provedor de QA); personagens homônimos em universos diferentes não testados (IDs por universo existem na projeção) | `test_debate_rounds_sources_and_votes` |
| T22 fã-clube | aprovado: formação por interesse, adesão e líderes pela reputação na obra (estáveis, com histórico) | `test_interview_private_until_published_and_groups`, `test_fan_club_leaders_follow_reputation` |
| T23 entrevista | aprovado | idem |
| T24 enquete | aprovado | `test_polls_unique_and_consistent` |
| T25 resenha de livro incompleto | parcial: a resenha só usa o que o leitor terminou e cita trechos reais (provedor de QA); não exibe “até o capítulo X” | `test_creation_context_only_finished_publications` |
| T26 Wiki | aprovado (provedor de QA): só entram afirmações com fonte publicada, fato × interpretação | `test_wiki_claims_need_sources` |
| T27 conselho editorial | aprovado (estrutural: nada vai para a comunidade; trechos conferidos) | `test_editorial_council_only_keeps_real_excerpts` |
| T28–T29 comunidade compartilhada/isolada | parcial (adesão por projeto; isolamento por universo não implementado) | — |
| T30 avançar e pausar | aprovado | `test_reading_is_consistent_and_paused_means_paused` |
| T31 autor ausente | aprovado: tempo real alcança os dias fora ao abrir; nenhuma perda de leitores por ausência; pausa não conta | `test_real_time_catches_up_what_passed_while_closed`, `test_paused_time_does_not_count` |
| T32 provedor ausente/erro | aprovado | `test_failures_keep_queue_and_are_idempotent`, `test_provider_only_loopback` |
| T33 fila interrompida | aprovado | `test_failures_keep_queue_and_are_idempotent` |
| T34 1.000 perfis | aprovado (sem IA) | `medicoes/comunidade-1000.json` |
| T35 5.000 perfis | medido (sem IA): 0,6 s por dia simulado, em thread | `medicoes/comunidade-5000.json` |
| T36 exportação | aprovado | `test_export_has_no_community_content` |
| T37 backup/restauração | aprovado: restauração pela tela, com cópia de segurança, conferência de integridade e reenvio do que foi publicado depois | `test_restore_community_keeps_safety_copy_and_redelivers` |
| T38 despublicar/arquivar | aprovado | `test_queue_reorder_cancel_and_status` |
| T39 1366×768 e 1280×720 | aprovado (capturas reais em `img/`) | — |
| T40 comunidade desligada | aprovado (sem adesão, nada é projetado nem gerado; abas ocultas) | testes de publicação |
| T41 conteúdo ofensivo | parcial (regras no prompt, ocultar comentário; sem filtro de linguagem configurável) | — |
| T42 atualização/rollback | não executado (atualizador ausente) | — |
| T43 ZIP/HTML malicioso | herdado da 1.0.0 (importação segura de ZIP); saídas do modelo são texto escapado | — |
| T44 recalcular métricas | aprovado (contadores sempre por consulta aos registros) | `test_reading_is_consistent…` |
| T45 fanfic/meme | aprovado (provedor de QA): memes rotulados; ficção de fã desligada por padrão | `test_fan_creations_cited_labeled_and_optional` |
| T46 leitura sem comunidade | aprovado | `test_new_story_and_reader` |
| T47 notificações desligadas | aprovado: tipos configuráveis e modo silencioso (sem avisos nem contador) | `test_community_pages_with_data` |
| T48 projeto movido | parcial (UUID do projeto na projeção; sem catálogo de caminhos) | — |

## Anexo de expansão

| ID | Resultado | Onde |
|---|---|---|
| E01 projeto antigo | aprovado | T01 |
| E02 petição espontânea | aprovado (com provedor de QA) | `test_spontaneous_petition_counter_and_single_object` |
| E03 assinatura única | aprovado | `test_signature_unique_eligible_and_withdraw` |
| E04 elegibilidade | aprovado | idem |
| E05 retirada | aprovado | idem |
| E06 alteração material | aprovado | `test_substantial_revision_does_not_inherit_support` |
| E07 meta | aprovado | `test_goal_does_not_accept_or_close_and_response_persists` |
| E08 resposta persiste | aprovado | idem |
| E09 contrapetição | aprovado quando a população tem um cético elegível | `test_spontaneous_petition_counter_and_single_object` |
| E10 debate | aprovado (provedor de QA): rodadas, réplicas, fontes e “evidência insuficiente” | `test_debate_rounds_sources_and_votes` |
| E11 autor no fórum | aprovado | `test_author_forum_topic_gets_replies` |
| E12 declaração autoral | parcial (voz do autor marcada; sem “esclarecimento canônico”) | — |
| E21 previsão não retroativa | aprovado (teorias guardam as edições conhecidas e o texto original) | `test_theory_before_revelation_and_capsule` |
| E22 revisão de teoria | aprovado | idem |
| E13 iceberg | parcial (provedor de QA): mistério nasce de trecho publicado, nível por obscuridade, só o autor esclarece; evolução após revelação não testada | `test_fan_creations_cited_labeled_and_optional` |
| E14 dossiê | aprovado (provedor de QA): cada seção aponta trecho existente da edição publicada | idem |
| E17 reputação por contexto | aprovado: contada nos registros, separada por obra e área | `test_reputation_comes_from_records_and_varies_by_context` |
| E18 hipótese não contamina | parcial: “E se?” rotulado não canônico; a Wiki só aceita afirmações com fonte publicada | `test_wiki_claims_need_sources` |
| E19 sessão | aprovado: entrar na sessão não marca leitura | `test_sessions_recommendations_and_private_messages` |
| E20 releitura | parcial: sessões de releitura existem com limite de spoiler declarado; sem teste do veterano | — |
| E15 recomendações | aprovado: indicação registrada com origem e resultado; não conta como leitura | `test_sessions_recommendations_and_private_messages` |
| E16 crescimento | aprovado | `test_population_identity_and_growth` |
| E23 segredo-canário | aprovado | `test_reader_never_sees_unread_or_private` |
| E24 injeção | aprovado (estrutural) | idem |
| E25 causalidade/limite | aprovado | `test_spontaneous_petition_counter_and_single_object` |
| E26 pausa | aprovado | T30 |
| E27 queda durante assinatura | aprovado | `test_crash_mid_signature_keeps_integrity` |
| E28 sem modelo | aprovado | `test_without_model_only_procedural` |
| E29 desabilitar recurso | parcial (comunidade desligada não gera nada; sem chave por recurso) | — |
| E30 interface | aprovado | `test_ui_redesign.py` (todas as áreas com e sem dados, 1366×768 e 1920×1080) e capturas em `img/` |
| E31 desempenho | aprovado (sem IA) | `medicoes/` |
| E32 backup | aprovado | T37 |

## Reformulação visual e cultura do fandom (dezembro/2026)

| Verificação | Estado | Evidência |
|---|---|---|
| Contraste legível em todos os temas e páginas de leitura | aprovado | `test_themes_are_legible_and_complete` |
| Temas por ambiente, escala, personalizado, nomes antigos aceitos | aprovado | `test_environments_and_preferences` |
| Aparência: prévia na hora, cancelar desfaz, salvar persiste | aprovado | `test_appearance_dialog_saves_and_cancel_restores` |
| Barra geral com nomes/dicas, recolher, Escrivaninha cheia, editor com Publicar e anterior/próximo, leitura imersiva | aprovado | `test_navigation_desk_and_editor` |
| Publicar em um passo, numeração, tipos novos | aprovado | `test_publish_dialog_one_step` |
| Comunidade: todas as áreas com dados (1366×768 e 1920×1080), favoritos, grupos recolhíveis, curtidas, notificações e silêncio, gaveta de trecho e comentários gerais, tela cheia, mensagens, pesquisa, volta à Escrivaninha | aprovado | `test_community_pages_with_data` |
| Comunidade vazia: nada quebra, nada é inventado | aprovado | `test_community_empty_states` |
| Criações citadas, rotuladas e opcionais; citação inventada recusada | aprovado (provedor de QA) | `test_vivo_culture.py` |
| Debates por rodadas com fontes e votos | aprovado (provedor de QA) | `test_debate_rounds_sources_and_votes` |
| Wiki só com afirmações que têm fonte | aprovado (provedor de QA) | `test_wiki_claims_need_sources` |
| Sessões, indicações e mensagens privadas | aprovado (provedor de QA) | `test_sessions_recommendations_and_private_messages` |
| Contexto das criações só com o que o leitor terminou | aprovado | `test_creation_context_only_finished_publications` |
| Maratona acelera só quem participa | aprovado | `test_marathon_speeds_up_participants_only` |
| Concurso termina em premiação com participações reais | aprovado (provedor de QA) | `test_contest_ends_in_award_with_real_entries` |
| Semana de teorias e perguntas ao autor | aprovado (provedor de QA) | `test_theory_week_and_questions_session` |
| Premiação: categorias com ≥ 2 indicados, voto único, só quem conhece | aprovado | `test_readers_award_categories_and_knowledge` |
| Rankings por período e histórico diário | aprovado | `test_rankings_periods_and_history` |
| Atualização para a versão 6 guarda cópia antes | aprovado | `test_schema_upgrade_makes_backup` |
| Fanart só com elementos que estão no trecho | aprovado (provedor de QA) | `test_fanart_requires_elements_from_passage` |
| Eventos, premiação, rankings e fanarts na interface | aprovado | `test_community_pages_with_data` |
| Corretor: regras (hífen, siglas, nomes do projeto, pessoal, ignorar) | aprovado (dicionário mínimo de teste) | `test_checker_rules` |
| Corretor carrega em segundo plano, sem travar | aprovado | `test_background_load_and_status` |
| Dicionário baixado é conferido (tamanho e SHA-256) | aprovado | `test_dictionary_download_is_verified` |
| Sublinhado no editor sem alterar o texto | aprovado | `test_editor_underlines_without_changing_text` |
| Teste da IA: caminho real numa cópia, comunidade intacta, relatório | aprovado (provedor de QA) | `test_ai_eval.py` (4 testes) |
| Janela pequena (1024×600) e escala de 125–140%: sem rolagem lateral, Publicar/Escrivaninha/selo inteiros | aprovado | `test_small_window_keeps_essentials_without_side_scroll` + varredura de todas as telas em 4 tamanhos e 7 temas, sem avisos do Qt |
| Semana de releitura só volta ao que foi terminado; sessão e registros | aprovado | `test_rereading_week_only_revisits_finished_chapters` |
| Retrospectiva e aniversário só com números dos registros | aprovado | `test_retrospective_and_anniversary_count_only_records` |
| Lançamento traz descobertas marcadas com a origem | aprovado | `test_launch_brings_discoveries_with_origin` |
| Novos eventos, reputação, líderes e restauração na interface | aprovado | `test_new_events_reputation_leaders_and_restore_in_ui` |
| Leitores escrevem sozinhos (sem aprovar), desligável | aprovado (provedor de QA) | `test_readers_write_by_themselves_without_approval` |
| Abrir um projeto que participa liga o tempo real, em qualquer tela | aprovado | `test_opening_a_participating_project_starts_real_time` |
| Qualidade real dos textos com o Qwen3 8B | não executado | a ferramenta está pronta; depende de rodar no notebook do autor |

