# ADR-0022 — Onde começa o compasso: escolhido pelas notas graves e pelas mudanças de acorde

- **Estado:** Aceite
- **Data:** 2026-12-10
- **Altera:** a regra "o compasso 1 começa na batida da primeira nota" de `arrange/quantize.py` (M2); o compasso continua 4/4

## Contexto

- O worker não deteta o 1.º tempo do compasso: o compasso 1 começava na batida da primeira nota. Quando a guitarra entra noutro tempo, ou a primeira nota detetada é um ruído, as barras de compasso ficam todas no sítio errado.
- Não há detetor de 1.º tempo nas dependências (o librosa só dá batidas). Juntar um modelo novo (madmom, por exemplo) traria dependências pesadas e por verificar com Python 3.13 / numpy 2.
- O GuitarSet anota a posição de cada batida no compasso (todos os 360 excertos em 4/4).

## Medição

`eval/eval_downbeat.py` ([M3-downbeat](../eval/M3-downbeat.md)): Basic Pitch + limpeza e batidas do librosa, como no worker. Pesos escolhidos nos guitarristas 00–02, medidos nos 03–05:

| Fase certa (03–05) | Regra anterior | Nova |
|---|---|---|
| Como gravado | 0,363 | 0,461 |
| Guitarra a entrar noutro tempo (cortes) | 0,213 | 0,470 |

- Fica de fora a medida onde o librosa contou um andamento errado (136 de 360 gravações). Aí as barras não ficam certas com nenhuma fase; é o que a aprendizagem do ritmo (ADR-0021) trata.

## Decisão

- **Regra** (`arrange/downbeat.py`): para cada uma das 4 fases, a média, nas suas batidas, de duas medidas com pesos iguais, cada uma normalizada pela sua média:
  - quanto mudam as classes de altura que soam face à batida anterior (distância de Jaccard);
  - a velocidade dos ataques graves (quarto mais grave das alturas) em cima da batida.
  Ganha a melhor fase; num empate ou sem dados, a fase 0 (a regra anterior).
- **Aplicação:** `quantize(downbeat=fase)` põe pausas antes de uma anacruse, para o 1.º tempo detetado abrir o compasso 2. Lead e Rhythm usam a mesma fase, calculada com todas as notas.

## Consequências

- (+) As barras de compasso ficam certas em cerca de mais 10 a 25 pontos percentuais dos casos, sem dependências novas nem custo de CPU apreciável.
- (−) Ainda erra em mais de metade dos casos. Um detetor treinado (rede neuronal) faria melhor; fica para reavaliar se os Resultados do utilizador mostrarem que os compassos são o problema principal.
- (−) A comparação com a tab certa alinha a introdução (`shift`), por isso o "Ritmo certo" não mede esta mudança; mede-se com o GuitarSet.
