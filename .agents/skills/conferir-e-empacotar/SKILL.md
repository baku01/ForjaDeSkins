---
name: conferir-e-empacotar
description: "Valida a skin e gera o pacote .fantome para testar no jogo. Use quando pedirem o fantome, o pacote ou a versão para instalar, perguntarem se está pronto ou se já dá para jogar, ou para a skin funcionar em quem não tem a original."
---

# Conferir e empacotar

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

**Um comando pesado por vez.** A máquina trava com vários.

1. Confira a investigação e a reconstrução em `docs/VALIDACAO.md`.
2. `./f conferir N`, `./f colisao N run idle1 attack1 --passo 5`, `./f esticamento N --passo 12`, `./f folha …`.
3. `./f revisar N --fotos 12`, sem `DEFEITO` nem `NÃO VISTO`, que travam o `validar`. `./f ritmo N`, `./f estilo N --pose idle1:0` (skills `achar-defeitos-nos-clipes`, `animar-corpo`, `escolher-cores-estilo-lol`).
4. `./f empacotar N` e `./f validar N`. Registre as provas, a passagem cega (`./f estado cega N`) e a informada (`rodada` e `critica`). Finalize com `./f estado pode N`. O que já vinha da partida e o inconclusivo bloqueiam, conforme `docs/VALIDACAO.md`.

- `conferir` e `empacotar` param sem registro de catálogo. Plano de versão anterior do registro pede nova investigação.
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

**Retomada obrigatória** ([guia](../../../docs/RETOMADA.md)). No início, ao retomar e antes de editar, validar ou entregar, rode `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` com a ação e a região do pedido. Evidência vencida se refaz antes de validar. A Forja confere as assinaturas sozinha, sem hash manual. A/B não aprova.
