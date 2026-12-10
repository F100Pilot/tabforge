# M3 — Onde começa o compasso

- **Data:** 2026-12-10
- **Código:** `services/worker/src/tabforge_worker/arrange/downbeat.py`; `services/worker/eval/eval_downbeat.py` (`uv run --extra ml --extra eval python eval/eval_downbeat.py`); decisão no [ADR-0022](../adr/0022-inicio-do-compasso.md)
- Dados: GuitarSet, áudio de microfone (360 excertos, todos em 4/4, com a posição de cada batida no compasso anotada).
- Como no worker: notas do Basic Pitch (limiares do ADR-0017) com a limpeza, batidas do librosa. A grelha começa na batida da primeira nota, como no `quantize`.
- Fase certa: a da primeira batida da grelha a menos de ¼ de batida de um 1.º tempo anotado.

## Resultado

| Guitarristas | Caso | Regra anterior (fase 0) | Regra nova | Casos |
|---|---|---|---|---|
| 00–02 (escolha) | como gravado | 0,423 | 0,529 | 104 |
| 00–02 | guitarra a entrar noutro tempo | 0,270 | 0,523 | 304 |
| **03–05 (teste)** | como gravado | **0,363** | **0,461** | 102 |
| **03–05** | guitarra a entrar noutro tempo | **0,213** | **0,470** | 300 |

- "Guitarra a entrar noutro tempo": 3 cortes por excerto a começar numa batida anotada ao acaso (1.ª a 12.ª), com as notas e as batidas daí em diante.
- Com as notas anotadas em vez das do Basic Pitch, a regra anterior acerta 0,667 nos excertos como gravados (03–05). Com notas reais desce para 0,363, porque a primeira nota detetada nem sempre é a primeira tocada.

## O que se escolheu

- Estudados três indícios por batida: ataques, ataques graves e mudança das classes de altura que soam. Os pesos e uma preferência pela fase 0 foram escolhidos numa grelha, nos guitarristas 00–02.
- Ganhou: graves 0,5 + mudança 0,5, sem preferência pela fase 0. Sozinha, a mudança de acorde é o indício mais forte; os ataques sem altura não ajudam.

## Limites

- 136 das 360 gravações ficaram de fora: o librosa contou um andamento errado (dobro, metade, outro) ou o excerto é curto demais. Nesses casos nenhuma fase dá as barras certas.
- O GuitarSet tem guitarra sozinha (bossa nova, jazz, funk, rock, cantautor). Com banda, a pista de guitarra do Demucs tem menos graves e mais ruído; o efeito pode ser outro.
