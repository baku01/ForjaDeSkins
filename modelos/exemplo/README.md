# Exemplo que roda: Annie, skin 0

Uma peça nova com osso próprio, uma textura, um clipe de ataque escrito à mão e um efeito. Use para ver a API funcionando, não como estilo a copiar.

```sh
./f iniciar minha_annie --campeao annie && ./f extrair minha_annie
cp -R modelos/exemplo/*.py modelos/exemplo/clipes skins/minha_annie/ && cat modelos/exemplo/colisao.toml >> skins/minha_annie/skin.toml
./f construir minha_annie
./f ver minha_annie attack1 --rascunhos      # três arremessos numa folha; --fica 1B escolhe
./f ver minha_annie attack1                  # depois de editar clipes/attack1.py
./f empacotar minha_annie
```

O clipe está em `clipes/attack1.py`, com a API de `Cena` no topo: leia antes de escrever um disparo. Golpe corpo a corpo: `cena-e-contato.md`, na skill `animar-corpo`.

## O que deu errado ao fazer este, e nenhum número acusou
- A Annie não tem `RootUpper`: a bacia é `Root`. Leia `./f inspecionar --ossos` antes de escrever pose.
- O urso é osso solto, não filho da mão: a mão andou e ele ficou no ar.
- Peito inclinado leva `mD` "à frente" para o chão: peça também para cima.
- A cabeça atrasada perdia o alvo no quadro do golpe; a mão batia um quadro antes do dano.
- A regra de cor pegava a pele junto com a roupa.

Continua pior que o original: a perna cruza a saia em mais quadros que no da Riot. Não foi testado no jogo.
