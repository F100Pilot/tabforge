# ADR-0019 — Separação com banda: "só a guitarra" ou "guitarra e outros instrumentos", à escolha e medida

- **Estado:** Aceite
- **Data:** 2026-12-10

## Contexto

- Com banda, a maior perda está na separação: no BabySlakh a F1 é 0,60 só com as guitarras e 0,21 depois do Demucs (M3-notes). Em 8 de 20 músicas, o Demucs `htdemucs_6s` pôs a guitarra nas pistas "other" e "piano".
- Transcrever a soma das pistas guitar + other + piano subiu a F1 de 0,215 para 0,253 no BabySlakh (recall 0,266 → 0,459, precisão 0,223 → 0,211). Não foi aplicado: as guitarras do BabySlakh são sintetizadas, e em rock real a pista "other" pode trazer teclados e sintetizadores, ou seja, mais notas a mais.
- Desde o ADR-0018, o utilizador pode transcrever outra vez uma música e ver na página Resultados a diferença para a transcrição anterior, medida com a tab certa.

## Decisão

- **Duas separações** para gravações "Guitarra com banda":
  - `guitar`: só a pista guitar do Demucs (por omissão, como até agora);
  - `guitar_other_piano`: soma das pistas guitar, other e piano (o Demucs já as calcula; sem custo extra).
- **Escolha:** em "Transcrever outra vez" (`POST /v1/tabs/{id}/retranscribe {separation}`), só para gravações com banda (422 `separation_needs_band` em "só a guitarra"). Os carregamentos novos usam `guitar`.
- **Registo:** o job (`jobs.separation`) e a revisão `ai` que ele grava (`tab_revisions.separation`) guardam a separação usada. A página Resultados mostra-a em cada linha (última e anterior), e tem os dois botões de transcrever outra vez, para comparar as duas na mesma música.
- **Depois:** com músicas suficientes do utilizador nos Resultados, decide-se num ADR novo se `guitar_other_piano` passa a ser a separação por omissão.

## Consequências

- (+) A decisão sobre a separação vai ser tomada com as músicas e as tabs certas do utilizador, não com dados sintetizados.
- (+) Sem custo de CPU/GPU: o Demucs já separa as seis pistas.
- (−) Até haver dados, as transcrições novas com banda continuam com a separação atual.
- (−) Com `guitar_other_piano`, teclados e sintetizadores podem entrar na tab como notas a mais; a página Resultados mostra-o.
