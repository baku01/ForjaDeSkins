---
name: entender-arquivos-do-campeao
description: "Lê os arquivos de um campeão: malha, submesh, ossos, clipes, eventos, materiais, BIN e WAD. Use antes de mexer em campeão novo, quando uma arma ou peça sumiu ou sobrou e é preciso achar onde ela mora, ou para ver no arquivo como a Riot montou um mecanismo."
---

# Arquivos do campeão

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

Use `./f catalogo detalhar ID --acao run` para rastrear ossos, pais, pesos, submalhas e curvas. Confira a procedência em `docs/CATALOGO.md`. Um nome com VFX pode identificar um osso de geometria ponderada.

`./f inspecionar NOME --ossos --eventos --uv` antes de qualquer mudança. Anote: submeshes e quais começam escondidas, texturas por submesh, cadeias de ossos
que já existem (cabelo e capa da Riot são reaproveitáveis), clipes e seus quadros, outras malhas (sombra, invocação).

Vai mexer num osso, numa submalha ou num clipe? `./f inspecionar NOME --impacto L_Hand Body_MAT run` diz antes o que cada um alcança: a pele que segue o osso, a divisa onde a malha estica, o osso do outro lado com pai diferente, os clipes, os eventos, a sombra e as skins que usam o mesmo arquivo.

**Aprenda com a Riot.** Quer um comportamento? Procure o campeão que já tem. Foi assim que achamos a física nas curvas: varremos os BINs base por
`ConformToPathRigPoseModifierData` (167 usos) e copiamos os valores da Bel'Veth e da Evelynn.
```python
w = fm.Wad(pj.pasta_do_jogo() / 'DATA/FINAL/Champions/Evelynn.wad.client')
tmp.write_bytes(w.ler('data/characters/evelynn/skins/skin0.bin')); b = fm.ler_bin(tmp)
for e in b.entradas:
    for f in fm.percorrer(e): ...          # f.hash, f.tipo, f.classe, f.dado; compare com fm.H('nomeDoCampo')
```
`inspecao.nomes_bin(hash)` traduz hash em nome. Peça por peça, sem extrair o WAD inteiro: disco.

**Algo não aparece ou aparece sobrando?** 1) submesh em `ocultar`; 2) evento de visibilidade do clipe; 3) escala do osso (a Riot encolhe arma a .01);
4) normal invertida; 5) textura da submesh errada.

Nunca grave na pasta do jogo.

**Antes de inventar onde um campo mora, conte onde a Riot o põe.** Física gravada na raiz da ficha foi ignorada pelo jogo, em silêncio.
Formatos byte a byte: `docs/FORMATOS.md`.
