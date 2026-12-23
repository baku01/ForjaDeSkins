# Achar referência no banco

## Achar uma referência para um movimento
Não procure pela média, procure pelo caso. Exemplo: ataque com recuo grande (`antecipa`, % da altura) e golpe curto (`golpe_ms`, duração do golpe; a hora da batida é `bate_ms`), em quem anda com os dois pés:

    ./f base sql "SELECT m.ch, m.skin, MIN(c.clipe) clipe, m.anm, m.antecipa, m.golpe_ms, m.bate_ms FROM medidas m JOIN campeoes k ON k.ch=m.ch JOIN anms a ON a.conteudo=m.conteudo JOIN clipes c ON c.anm=a.anm WHERE m.categoria='ataque' AND m.antecipa>40 AND m.golpe_ms<=134 AND m.corpo_ok=1 AND k.papel='campeao' AND k.locomocao='dois pés' GROUP BY m.conteudo ORDER BY m.antecipa DESC LIMIT 12"

- `medidas` tem uma linha por **conteúdo** distinto; o nome do clipe sai de `anms` (por `conteudo`) e `clipes` (por `anm`), como acima.
- **Quem anda como:** `campeoes.locomocao` = `dois pés`, `quatro patas ou mais`, `montado ou veículo` ou `voa, desliza ou rasteja` (separado à mão, olhando a corrida padrão; onze clipes são galope, em oito campeões, como Volibear, Warwick e Gnar: tire com `m.galope=0`; quem voa numa variante não tem `passada`). Não use `morfologia`: sai do esqueleto e erra (Aurelion Sol consta como bípede).
- **Pesado, leve, ágil:** `campeoes.subclasse` (`TANK`, `BRAWLER`, `ATTACKER`, `MAGE`, `SUPPORT`…) e `campeoes.classe`; `medidas.raio_giro` diz quanto a massa se espalha.
- **Leia o sentido da medida** em `./f base medida NOME`. `liso` é negativo: **mais perto de zero é mais liso**.
- O mesmo arquivo pode ter vários nomes de clipe (`Run2` e `Run3`): a consulta mostra um, o `ver` pode mostrar outro. O hash em `anm` é o que identifica.

Outro exemplo, corrida lisa de campeão pesado com dois pés:

    ./f base sql "SELECT m.ch, m.skin, m.anm, m.liso, m.cadencia, m.s FROM medidas m JOIN campeoes k ON k.ch=m.ch WHERE m.categoria='corre' AND k.papel='campeao' AND k.subclasse='TANK' AND k.locomocao='dois pés' AND m.passada IS NOT NULL AND m.galope=0 AND m.corpo_ok=1 AND m.aditivo=0 ORDER BY m.liso DESC LIMIT 10"

**Depois olhe**, com o hash da coluna `anm`, sem criar projeto:

    ./f base ver HASH                               8 quadros, câmera do jogo e lado; diz também quem mais toca esse arquivo
    ./f base ver ivern/0 Attack1:0,4,8 --vistas jogo,frente,lado,costas,diagonal
    ./f base ver HASH --saida skins/NOME/trabalho/ref.png    sem --saida, grava em base/exemplos/
    ./f base quadros HASH                           cada quadro e osso em CSV
