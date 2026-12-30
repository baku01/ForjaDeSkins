---
name: conferir-e-empacotar
description: "Valida a skin e gera o pacote .fantome para testar no jogo. Use quando pedirem o fantome, o pacote ou a versão para instalar, perguntarem se está pronto ou se já dá para jogar, ou para a skin funcionar em quem não tem a original."
---

# Conferir e empacotar

**Um comando pesado por vez.** A máquina trava com vários.

1. `./f construir NOME`, inteiro. No fim ele diz os defeitos dos clipes que você mexeu.
2. Conserte só o que bloqueia (lista no `AGENTS.md`), numa rodada.
3. `./f empacotar NOME` e `./f video NOME CLIPE`, em velocidade real.

"Está pronto?" quer dizer pronto para testar. Quem aprova é o dono, no jogo: registre a fala com `./f estado veredito`.

## Quando algo pede medida
- `conferir` e `empacotar` param sem registro de catálogo. O banco volta com `./f base restaurar`.
- **conferir:** 0 erros é obrigatório. Aviso de giro: abra os quadros vizinhos e decida; golpe rápido é legítimo.
- **colisao:** leia "média de pares". Menos de ~10 é roçar; dezenas em muitos quadros é defeito. Configure os pares em `[colisao]`.
- **folha:** todas as famílias de clipe, a sombra ou clone, e `--vistas jogo`.
- **video:** original × novo. Tremor e pé escorregando só aparecem em movimento.

`./f empacotar N` põe só o que mudou, reabre o pacote e compara byte a byte. Recusa pacote em que o grafo cita `.anm` que não existe no jogo nem no pacote. Animação da skin base e efeito dividido com outras skins vão com nome próprio, sem mudar as outras skins do campeão. `entrega/capa.png`, se existir, vira a imagem do mod.

**Quem não tem a skin:** `tambem_em = [0]` no topo do `skin.toml` leva a mesma ficha à skin padrão (campeão e sombra); outros números servem para outras skins.
Antes, confira se a tabela de efeitos (`…/Resources`) da skin usada tem todas as chaves da de destino: chave que falta = efeito invisível.

**Diga ao entregar:** qual skin precisa estar equipada, se chromas funcionam (UV nova = não), o que não foi testado no jogo
(partículas, materiais, física nas curvas).

No jogo, na ferramenta de treino: parado 20 s, correr em círculos e zigue-zague, cada habilidade nos 4 lados, sombra, morte, recall, risada e dança.
