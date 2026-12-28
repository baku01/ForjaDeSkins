# Preparar curvas para a consulta

```sh
FORJA_SEM_REDE=1 ./f base restaurar
FORJA_SEM_REDE=1 ./f base recursos
FORJA_SEM_REDE=1 .venv/bin/python -m testes.puros
```

O preparo chama a restauração offline. Ela descompacta as partes numeradas em ordem, confere tamanho, SHA-256 e integridade SQLite e só cria arquivos ausentes em `base/dados`. Se já houver uma base local, confira a compatibilidade antes de combinar versões. O [manifesto](../base/metricas/manifesto.json) lista tabelas, contagens, canais e unidades. O catálogo inclui clipes, transições, cadeias e medidas. As curvas registram sinais normalizados por quadro, FPS e ciclo. O patch do catálogo é conhecido e o das curvas legadas continua desconhecido. Esses dados não contêm os modelos ou os arquivos de animação necessários ao render.

Para gerar outro conjunto em pasta vazia após a extração, use `.venv/bin/python -c "from forja.base.pacote import exportar; exportar('.cache/novas-metricas')"`. Revise a procedência e a cobertura antes de substituir o conjunto versionado.

A verificação abre o catálogo e as curvas locais em leitura. Em cópia limpa sem SQLite devolve banco_ausente e instruções de preparação. Os testes puros usam bases temporárias para as asserções de sola e locomoção. A consulta localizada não tenta baixar curvas. A URL configurada da release dados-16.24 retornou HTTP 404 na verificação desta entrega. Não conte com ela para instalar o catálogo.

## Extração com o jogo instalado

```sh
./f base tudo
./f base curvas --processos 4
./f base recursos
```

Se as medidas já existem no patch do jogo, comece por curvas. A operação inclui os resumos temporais em tempos e as proporções em corpos de lol.sqlite. Os sinais por quadro ficam no arquivo curvas.sqlite já usado por sinais.py. A retomada verifica a presença dos resumos e corpos. Uma execução de `./f base tudo --completa` inclui curvas, cor, VFX e a régua da varredura e pode levar horas. Não distribua arquivos do cliente ou pacotes de skins.

`./f base varredura` refaz só essa régua, em uns 15 minutos. Ela mede a skin base e outra de malha diferente de cada campeão com o código de `forja/varredura.py` e grava em `base/dados/varredura.json` até onde vão 50, 75, 95 e 99% dos clipes da Riot, por categoria. É a faixa que a [varredura](VALIDACAO.md#varredura) põe ao lado de cada achado. Refaça depois de um patch ou de mudar uma conta da varredura, e sem nomes de campeão: a faixa sairia só deles.

Se o esquema estiver antigo, guarde os arquivos antigos separadamente com o SQLite fechado e reconstrua localmente. Não misture patches nem reatribua um patch desconhecido. A consulta rejeita patches divergentes e avisa quando falta um deles. Por conteúdo, verifica versão dos canais, rig, campeão, skin, ação, FPS e ciclo. Sem catálogo ou série compatível, ainda é possível medir um projeto com os recursos locais necessários. Uma curva ausente não vira um zero. Ossos sem correspondência impedem medir aquele membro. Sem cinco campeões válidos, a consulta mantém exemplos individuais e omite percentis.

## Verificação da base preparada

O catálogo local informou 16.24.8469498+branch.releases-16-24.content.release. O arquivo de curvas antigo não tinha metadado de patch. Foram encontradas 27.482 linhas em tempos, 2.048 em corpos e 27.746 curvas na versão 3. Das 27.483 medidas elegíveis, 27.482 tinham pares compatíveis. O total de curvas inclui clipes curtos. A consulta por ID não lê todos os conteúdos da categoria.

Para reproduzir as falhas de contrato, use `.venv/bin/python -m unittest testes.teste_recursos`. A fixture testa ausência, versão, cobertura, esquema, troca de patch e rig, despacho e retomada. O conjunto real e a base mínima são exercícios separados, descritos em [consulta](CONSULTA.md).

## Cliente e consulta independente

Por padrão a referência usa os arquivos do cliente e os dicionários locais para medir o clipe. Para estudar uma curva já medida sem ler o cliente, use o modo explícito abaixo. Exige o mesmo slot e um clipe de corpo inteiro catalogado. O contato estimado pelo tornozelo tem confiança baixa. A consulta offline não confirma o contato da sola, a empunhadura ou a aparência.

```sh
FORJA_SEM_REDE=1 ./f decidir consultar --somente-base --referencia zed/13 --clipe Run --regiao bracos --lado esquerdo --fase apoio_direito --janela 0.35:0.65 --curva atual --json
```

Retire `--somente-base` para medir no cliente. O teste de instalação usa o ambiente Python e o núcleo já compilados. Depois de restaurar, execute `FORJA_SEM_REDE=1 .venv/bin/python -m testes.curvas_offline`.
