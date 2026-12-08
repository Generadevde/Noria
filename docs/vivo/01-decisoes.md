# NÓRIA VIVO · 01 · Decisões (todas reversíveis salvo indicação)

| # | Decisão | Por quê | Como desfazer |
|---|---|---|---|
| D1 | Trabalho na branch `noria-vivo`; `main` intocada | preservar a versão estável | apagar a branch |
| D2 | Tabelas `pub_*` **aditivas** no `projeto.noria`, versão em `meta['ext.publicacao']`; `user_version` continua 1 | o NÓRIA 1.0.0 segue abrindo os projetos | as tabelas podem ser ignoradas; há backup `antes-da-publicacao` |
| D3 | Gatilhos SQL impedem UPDATE/DELETE em edições e blocos publicados | “edição imutável” garantida pelo banco, não só pelo código | — (é a regra do produto) |
| D4 | Caixa de entrada = um projeto NÓRIA comum (`meta.kind = inbox`) em `Documentos/NÓRIA/Caixa de entrada` | reaproveita autosave, versões, backups, pesquisa e lixeira | é uma pasta comum; dá para abrir e mover |
| D5 | Texto livre = `draft` com `props.livre`; nome padrão “Texto livre N”; data ou primeiras palavras só se o autor escolher | o documento pede nome automático só com autorização | preferência `free_text_naming` |
| D6 | Comunidade em banco separado `comunidade.noria` (pasta `Documentos/NÓRIA/Comunidade NÓRIA/`), uma comunidade pessoal com **adesão explícita** por projeto | o worker nunca abre o banco privado; isolamento por arquitetura | sair da comunidade no projeto; o arquivo pode ser apagado |
| D7 | Projeção via **outbox** na mesma transação da publicação; chave idempotente; reconciliação ao abrir | não há transação distribuída entre dois SQLite | — |
| D8 | O payload público contém só blocos do texto publicado, títulos e a nota do autor. Nada de ids de rascunho, sinopse, notas, fichas, caminhos | segredo nunca chega à comunidade (teste T09/E23 com segredo-canário) | — |
| D9 | IA por servidor **local** compatível com OpenAI (`llama-server` do llama.cpp, Ollama…), via `urllib`, **só loopback**, sem proxy | nenhuma dependência nova; nada sai da máquina | desligar “IA local” nas configurações |
| D10 | Saída do modelo é proposta não confiável: o backend escolhe autor, destino e âncora; citações conferidas literalmente; recusa = nada publicado | evita citação inventada e “comentário de reserva” | — |
| D11 | Sem modelo: leitura, reações, descobertas e assinaturas procedurais; **nenhum texto** gerado por regra | o documento proíbe fingir compreensão | — |
| D12 | ~~Relógio só anda por ação do autor~~ → **revisto pelo autor em 08/12/2026**: tempo real por padrão (anda em qualquer tela; ao abrir, alcança o tempo em que o NÓRIA ficou fechado, dia a dia no primeiro mês e semana a semana depois; só os dois últimos trechos agendam textos). Continua sem processo escondido com o app fechado; pausa congela e o tempo pausado não conta. Textos da fila são escritos sozinhos com a IA local, sem aprovação (desligável) | sem pressão nem execução escondida | — |
| D13 | Camadas de leitores A/B/C/S (núcleo, frequente, ocasional, silencioso) por semente; perfis nunca são apagados | identidade persistente e escala | — |
| D14 | Petições: assinatura única por leitor **por revisão**; revisão substancial não herda apoio; meta não aceita nada | regras do anexo (03.2/03.3) | — |
| D15 | Serviços que mexem em texto rico ficam em `noria/services/` (QtGui sem widgets); `noria/community/` não usa Qt | `core` continua sem interface; a comunidade roda em threads | — |
| D16 | Push para o GitHub só com autorização (anexo, seção 00) | pedido explícito do autor | — |

**Pendentes de autorização do autor:** nenhuma mudança irreversível de formato foi feita. Antes de publicar uma
release, decidir: nome final (NÓRIA VIVO é provisório), modelo de IA recomendado após teste no notebook, e se a
comunidade deve ser global (padrão atual) ou isolada por projeto.
