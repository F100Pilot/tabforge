# ADR-0018 — "Transcrever outra vez" e página de resultados com as músicas do utilizador

- **Estado:** Aceite
- **Data:** 2026-12-10

## Contexto

- As medições até agora (M0–M3) usam o GuitarSet e o BabySlakh, que o Basic Pitch viu no treino; não dizem quanto cada mudança melhora as músicas do utilizador.
- O utilizador já guarda, por música, o áudio (no desktop não expira, ADR-0008), a transcrição da IA e a tab certa (ADR-0009). É o conjunto de medida que falta, mas hoje uma tab só é transcrita uma vez: para ver o efeito de uma versão nova é preciso carregar o ficheiro outra vez, o que cria uma tab nova sem a tab certa.

## Decisão

- **Transcrever outra vez** (`POST /v1/tabs/{id}/retranscribe`): cria um job para o mesmo áudio, ligado à tab (`jobs.tab_id` desde o início). O worker grava o resultado como uma revisão `ai` nova da **mesma** tab, que passa a ser a atual; o título, as tabs certas e o histórico ficam. Se a tab for apagada entretanto, faz uma tab nova.
  - Recusado (409) se o áudio já não existe (expirou ou foi rejeitado) ou se a tab já está a ser transcrita.
  - Online conta para a quota diária de transcrições (jobs nas últimas 24 h); no desktop não há quota.
- **Resultados** (`GET /v1/results`): para cada pista com tab certa, a comparação da **última revisão `ai`** e da anterior (se houver), mais os totais por tipo de gravação ("Só a guitarra" / "Guitarra com banda"): notas encontradas (recall), notas a mais (1 − precisão), F1 e posições certas. Mede-se só o que a IA produziu; as revisões editadas, corrigidas pela tab certa ou `learned` não contam.

## Consequências

- (+) Cada mudança da TabForge mede-se nas músicas do utilizador: `git pull`, "Transcrever outra vez" e ver a página Resultados.
- (+) O conjunto de medida cresce sozinho com cada tab certa importada.
- (−) Transcrever outra vez substitui a revisão atual: edições feitas à mão ficam no histórico, não na pauta mostrada.
- (−) Os totais misturam músicas diferentes; com poucas músicas, uma só pesa muito.
