# Registro de mudanças

## NÓRIA VIVO — em desenvolvimento (branch `noria-vivo`, 07/12/2026)

Expansão opcional sobre o NÓRIA 1.0.0. Projetos continuam abrindo na 1.0.0 (o esquema principal não mudou).
Detalhes e o que ainda falta: [docs/vivo/](docs/vivo/README.md).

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

### Outros
- Testes não escrevem mais na pasta pessoal; 33 testes novos (74 no total).
- Scripts: `bench.py`, `bench_comunidade.py`, `capturas.py`. Três tutoriais novos (F1).

## 1.0.0 — 26/11/2026
Primeira versão: manuscrito, enciclopédia, relações, cronologia, notas, galeria, pesquisa, versões, backups,
exportação DOCX/PDF/EPUB/TXT/MD e tutoriais.
