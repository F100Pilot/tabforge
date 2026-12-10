# ADR-0021 — Aprender o ritmo por utilizador: andamento e tercinas

- **Estado:** Aceite
- **Data:** 2026-12-10

## Contexto

- O ADR-0020 passou a medir o "Ritmo certo" nos Resultados e a guardar, por transcrição, as notas em segundos e as batidas.
- A quantização tem dois parâmetros que dependem de quem toca e do que toca:
  - o **andamento**: o librosa pode contar o dobro ou metade das batidas, e a pauta fica com figuras a metade ou ao dobro;
  - as **tercinas**: um tempo passa a tercinas quando estas encaixam os ataques com menos de metade do erro das semicolcheias (`TRIPLET_ADVANTAGE` = 0,5).
- O utilizador pediu para aprender o ritmo já, sem esperar por mais dados das suas músicas.

## Decisão

- **O que se aprende:** `Rhythm(tempo_factor, triplet_ratio)`.
  - `tempo_factor` ∈ {½, 1, 2}: as batidas detetadas sem as alternadas, tal como estão, ou com os pontos médios acrescentados.
  - `triplet_ratio` ∈ {0, ¼, ½, ¾, 1}: 0 nunca usa tercinas; ½ é a regra de antes.
  - São 15 combinações.
- **Dados:** por tab com tab certa, a revisão `ai` mais recente com `revision_features`, até 30 músicas (as mais recentes).
- **Medida:** notas da tab certa encontradas a tempo (`timing_ok`) quando a comparação alinha a transcrição ao andamento da própria tab certa (`scale` 1); com outro andamento não conta nenhuma.
- **Aceitação:** pelo menos 2 músicas e 200 notas. Cada música fica de fora à vez e é quantizada com a combinação melhor nas outras; a combinação só fica em uso se essa medida for melhor que a da regra de origem. Por música não se usa a divisão em metades (ADR-0016), porque o andamento é o mesmo nas duas metades de uma música.
- **Quando:** com o perfil de corda/traste (`fretting_profiles`, colunas `rhythm*`), pelo worker. O perfil passa a "por atualizar" também quando uma tab com tab certa recebe uma transcrição nova com dados.
- **Uso:** nas transcrições novas e em "Transcrever outra vez" do utilizador; o cartão "Aprendizagem" mostra o "Ritmo certo" antes → depois e o que está em uso.

## Consequências

- (+) Afinar custa milissegundos por combinação; não precisa do Demucs, do Basic Pitch nem de GPU.
- (+) Só muda o ritmo se melhorar em músicas que não serviram para o escolher.
- (−) Só conta com as músicas transcritas desde o ADR-0020; as antigas precisam de "Transcrever outra vez".
- (−) Se as músicas do utilizador tiverem andamentos muito diferentes, a escolha de um andamento para todas pode não melhorar e fica a regra de origem.
- Não se aprende o primeiro tempo do compasso nem o compasso (fica 4/4): dependem da música, não de quem toca.
