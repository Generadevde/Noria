# NÓRIA VIVO (expansão em desenvolvimento)

Branch `noria-vivo`. Escrever primeiro, publicar quando quiser, descobrir interpretações — com leitores **fictícios**,
simulados neste computador, sem internet. O NÓRIA continua completo sem nada disso ligado.

| Documento | Conteúdo |
|---|---|
| [00 · Diagnóstico](00-diagnostico.md) | estado real do repositório, compatibilidade, riscos |
| [01 · Decisões](01-decisoes.md) | o que foi escolhido, por quê e como desfazer |
| [02 · Arquitetura](02-arquitetura.md) | módulos, bancos, fluxo publicação → comunidade, barreiras de privacidade |
| [03 · Plano](03-plano.md) | estado de cada etapa, o que falta, matriz do anexo |
| [04 · Testes](04-testes.md) | T01–T48 e E01–E32: aprovado, parcial ou não executado |
| [05 · Reformulação visual](05-reformulacao-visual.md) | temas por ambiente, navegação, Escrivaninha, leitura de livro, comunidade social; validação |
| [medicoes/](medicoes/) | benchmarks (antes/depois, comunidade com 50/300/1.000/5.000 perfis) |
| [img/](img/) | capturas reais da interface em 1366×768 (algumas também em 1920×1080) |

## Como usar (resumo)

0. **Escrivaninha:** ao abrir, o último projeto volta direto nela, com Continuar escrevendo, Escrita livre, Novo
   capítulo, Nova história, rascunhos e Preparar publicação. **Ver › Aparência e temas…** escolhe as atmosferas.
1. **Escrever sem burocracia:** **Escrita livre** (ou Ctrl+Alt+L). Sem projeto aberto, o texto vai para
   a **Caixa de entrada**. **Continuar escrevendo** volta ao último texto no mesmo ponto.
2. **Dar destino:** no topo do texto, **Organizar** → capítulo, cena, dividir, juntar ou levar para outro projeto.
3. **Ler como livro:** **F5** (de novo para voltar).
4. **Publicar:** no topo do capítulo, **Publicar** → confira a prévia → **Publicar agora** (ou **Guardar na fila**).
   Tudo fica em **Publicações** (Ctrl+8): edições, erratas, fila, arquivar.
5. **Comunidade (opcional):** em Publicações, **Participar da comunidade…**. Depois, **Comunidade** (Ctrl+9) ›
   Configurações › cadastrar perfis (ex.: 300). Use **Avançar** (no cabeçalho) para os leitores lerem. A comunidade tem
   navegação própria; **← Escrivaninha** volta para a escrita. IA local: **Ferramentas › IA local (baixar e ligar com
   um clique)…** ou Comunidade › Configurações.
6. **Investigar e participar:** Teorias (com o que estava publicado quando surgiram), Cápsulas do tempo (guardadas
   sozinhas antes de cada edição), Enquetes, Entrevistas (respostas privadas até você publicar), Fã-clubes e Petições.
7. **Ferramentas de escrita:** Editar › Substituir em todo o projeto (Ctrl+Shift+H, com prévia); histórico de versões
   com “Comparar com o texto atual”; Ferramentas › Conselho editorial privado (IA local, só o texto escolhido).
8. **IA local (opcional):** rode um servidor local, por exemplo
   `llama-server -m modelo.gguf --port 8080 -c 8192`, marque “Escrever … com IA local” em Configurações e clique em
   **Gerar textos**. Sem IA, os leitores leem, reagem, seguem obras e assinam petições — mas não escrevem.

## Ferramentas de desenvolvimento

```bash
QT_QPA_PLATFORM=offscreen python -m pytest                     # 80 testes
QT_QPA_PLATFORM=offscreen python scripts/bench.py              # núcleo (comparar antes/depois na mesma máquina)
python scripts/bench_comunidade.py --leitores 1000             # comunidade sem IA
QT_QPA_PLATFORM=offscreen python scripts/capturas.py --out /tmp/capturas --size 1366x768
```
