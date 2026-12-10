# ADR-0020 — Medir o ritmo nas músicas do utilizador e guardar o que cada transcrição quantizou

- **Estado:** Aceite
- **Data:** 2026-12-10

## Contexto

- O utilizador pediu para a TabForge aprender o ritmo (andamento, tercinas, colocação das notas na grelha) com as tabs certas.
- A quantização (`arrange/quantize.py`) depende das batidas do librosa (sem deteção do primeiro tempo do compasso, sempre 4/4) e de uma regra para as tercinas (`TRIPLET_ADVANTAGE`). Os parâmetros que se podem aprender são estes: andamento ×2 ou ÷2 face às batidas detetadas e quando usar tercinas.
- Para aprender é preciso quantizar outra vez a mesma música com outros parâmetros e comparar com a tab certa. Hoje só se guarda a pauta já quantizada: as notas em segundos e as batidas perdem-se no fim do job, e repetir o Demucs e o Basic Pitch por cada combinação seria caro.
- A comparação (`compare`) já alinha a transcrição a andamento igual, ao dobro ou a metade (`scale`), mas a página Resultados (ADR-0018) não mostrava o ritmo.

## Decisão

- **Medir o ritmo nos Resultados:**
  - `timing_ok`: notas encontradas cujo ataque fica a menos de 1/8 de semínima (uma fusa) da tab certa, depois do alinhamento; "Ritmo certo" = `timing_ok / matched`.
  - `tempo_ratio`: andamento da transcrição sobre o da tab certa (1/`scale`). Vale 2 se a IA contou o dobro das batidas e 0,5 se contou metade; os totais contam as pistas fora do andamento (`off_tempo`).
- **Guardar o que se quantizou:** cada revisão `ai` nova guarda numa tabela própria (`revision_features`, apagada com a revisão) as notas limpas em segundos (ataque, fim, altura, velocidade), as batidas e, com banda, as razões estéreo da divisão Lead/Rhythm. São cerca de 50 a 100 KB por música.
- **A aprendizagem do ritmo vem a seguir**, sobre estes dados: escolher por utilizador o andamento (×½, ×1, ×2) e a regra das tercinas, aceites só se melhorarem o "Ritmo certo" em músicas que não serviram para os escolher (como no ADR-0016). O que se afina primeiro decide-se pelo que os Resultados mostrarem que mais falha: andamento ou colocação na grelha.

## Consequências

- (+) O ritmo passa a ser medido nas músicas do utilizador, com as mesmas regras de alinhamento das notas encontradas.
- (+) Afinar o ritmo vai custar milissegundos por combinação (quantizar + comparar), sem GPU.
- (−) Só as transcrições feitas a partir de agora (incluindo "Transcrever outra vez") têm os dados; as anteriores precisam de ser transcritas outra vez.
- (−) Mais espaço na base de dados por transcrição.
