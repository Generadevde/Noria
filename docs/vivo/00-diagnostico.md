# NÓRIA VIVO · 00 · Diagnóstico do repositório (Etapa 0)

Auditoria feita em 07/12/2026 sobre o código real, não sobre o README.

## Estado encontrado

| Item | Situação real |
|---|---|
| Repositório | `github.com/Generadevde/Noria`, branch `main`, HEAD `7271bb9` (26/11/2026), 5 commits, sem alterações locais |
| Versão | 1.0.0 (`pyproject.toml`), Python 3.10+, única dependência `PySide6-Essentials>=6.5` |
| Esquema | `projeto.noria` (SQLite), `PRAGMA user_version = 1`, WAL + `synchronous=FULL`, transações com savepoints |
| Testes | **41 testes, todos aprovados** (o README dizia 35). Rodados em Python 3.13 + PySide6 6.12 com `QT_QPA_PLATFORM=offscreen` |
| Código | ~19.400 linhas de Python; `core/` não importa a interface; `export/` usa QtGui; `ui/` em PySide6 |
| Medição de referência | `docs/vivo/medicoes/baseline-1.0.0.json` (300 mil palavras, 200 fichas, 150 eventos) |

Medição de referência nesta máquina de nuvem (Xeon 2,3 GHz, 2 núcleos — **não** é o notebook do autor):
abertura do núcleo 1 ms, abertura pela interface 0,27 s, pesquisa global mediana 3,2 ms (p95 7,2 ms), PDF de um livro
de 100 mil palavras 0,6 s, memória com a interface ~96 MB. Os números do relatório anterior (~200 MB, 0,4 s,
15 ms) eram de outra máquina; compare sempre na mesma máquina com `scripts/bench.py`.

## Compatibilidade dos módulos com a expansão

| Módulo | Reaproveitado para | Observação |
|---|---|---|
| `core/manuscript.py` | escrita livre (rascunho com `props.livre`), destino do texto, composição da publicação | hierarquia e regras mantidas; nenhum campo novo |
| `core/project.py` | caixa de entrada (projeto comum com `meta.kind = inbox`), UUID do projeto em `meta.uuid` | configurações novas: `desk_pos`, `reading_pos`, `vivo` |
| `core/revisions.py` | versões antes de dividir/juntar; cópia do histórico ao levar texto a outro projeto | 60 versões rotativas **não** são usadas para guardar publicações |
| `core/backup.py` | backup automático antes de criar as tabelas de publicação | backup da comunidade é separado |
| `export/builders.html_to_blocks` | texto publicado em blocos (sem `[[ ]]`) | exportação literária intocada |
| `ui/workspace.py` | ambientes (Escrivaninha, Universos, Publicações, Comunidade, Painel do autor) | atalhos antigos preservados; Ctrl+8/Ctrl+9 novos |
| `ui/editor`, `ui/views/document_view.py` | barra curta Salvar · Organizar · Ler · Publicar; cursor/rolagem lembrados | ações viram só ícone abaixo de 900 px |

## Riscos e conflitos identificados

1. **Formato do projeto.** Subir o `user_version` faria o NÓRIA 1.0.0 recusar projetos (“versão mais nova”).
   → Resolvido com tabelas **aditivas** versionadas em `meta['ext.publicacao']`; o 1.0.0 continua abrindo (teste T01).
2. **Testes escreviam na pasta pessoal.** Ações novas (caixa de entrada) criariam pastas em `~/Documentos`.
   → `tests/conftest.py` agora isola `HOME` em diretório temporário.
3. **IA local não pode ser medida aqui.** O ambiente de desenvolvimento não baixa modelos.
   → Provedor implementado e testado com provedor falso de QA; **qualidade em PT-BR com modelo real ainda não foi
   avaliada** (pendência explícita, ver 03-plano.md).
4. **Escala.** Milhares de leitores não podem virar milhares de chamadas de modelo.
   → Leitura, reações, descobertas e assinaturas são procedurais e determinísticas; só textos usam a fila de
   geração com orçamento por avanço.
5. **Banco da comunidade separado.** Integridade entre arquivos não é garantida pelo SQLite.
   → Outbox idempotente + reconciliação ao abrir o projeto e após cada publicação (teste T08).
