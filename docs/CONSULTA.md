# Como investigar uma parte do movimento

A consulta termina na evidência. Uma diferença pode ser intencional. O exemplo foi medido no projeto local zed_simbionte_v16 1.6.0, slot 13, sem alterar o projeto. Use o nome do projeto que estiver investigando. Se estiver fora de skins, defina FORJA_SKINS com o diretório que contém os projetos.

```sh
export FORJA_SEM_REDE=1
./f base recursos
./f decidir consultar zed_simbionte_v16 --pedido "O braço esquerdo parece rígido no meio do apoio do pé direito durante a corrida." --json
./f decidir consultar zed_simbionte_v16 --acao run --clipe Run --regiao bracos --lado esquerdo --fase apoio_direito --janela 0.35:0.65 --top 3 --json
./f decidir consultar zed_simbionte_v16 --acao run --clipe Run --regiao bracos --lado esquerdo --fase apoio_direito --janela 0.35:0.65 --curva d00173d99b996bde --json
./f decidir consultar zed_simbionte_v16 --acao idle --clipe Idle1 --regiao bracos --lado esquerdo --fase clipe --janela 0.4:0.6 --json
```

Em Python, use `from forja.decisao import consultar` e `consultar(nome, clipe="Run", regiao="bracos", lado="esquerdo", fase="apoio_direito", janela=(.35,.65))`. Sem janela, mede o evento inteiro. A palavra “meio” no apoio ativa a convenção de 35% a 65% e registra a interpretação. Os argumentos explícitos têm precedência. Se faltar uma variante, peça o nome lógico. Run_Fast, Run, Idle1, Idle2 e Idle3 são distintos. A folha pode ter sufixo _Base. Clipe aditivo ou mascarado exige composição.

## O que o agente lê

1. A CLI em decisao/comandos entrega a fala a local.consultar. intencao identifica região e hipóteses. O resolvedor de escopo separa o lado do braço do lado do apoio. Projeto em leitura conserva a pasta intacta. base/relatorio.Fonte resolve o grafo e as camadas do pacote, original e WAD. Registra SHA-256 do ANM e do rig usado. A última aprovação recuperável usa a marca da construção. Um veredito isolado ou uma imagem não recupera o ANM de outra versão.
2. corrida._fases usa marcha sobre a sola ou tornozelo. Cada janela é arredondada ao quadro mais próximo entre o primeiro e último instantes da ocorrência, inclusive. A lista preserva a volta ao zero e o relógio do clipe. Um pico de velocidade aponta para o fim do intervalo. Atraso positivo indica mão depois da perna. Sem pico, o instante é nulo. Use `--quadros 19:22` ou `--ms 633:733` para um recorte absoluto, com índice inicial zero. Em ritmos diferentes, prefira janelas relativas ao evento.
3. sinais.medir_sinais mede a mão em relação ao ombro no referencial do peito. Amplitude é a norma das excursões nos três eixos, em comprimentos de braço. Flexão fica em graus. A média bilateral global segue a escala de sinais.resumo. Canal ausente, pose constante e amostra curta são estados distintos. O resumo usa a mediana das amplitudes entre apoios.
4. referencias.escolher seleciona pela variante, locomoção conhecida, proporções, duração e contexto das pernas e pelve. A escala robusta usa representantes externos, um por campeão. sinais.por_id lê só curvas selecionadas. Elimina sinais equivalentes nos 28 canais com mesmo ciclo e FPS, arredondados a cinco casas e três casas respectivamente. Reamostragens ou diferenças de rig ainda podem distinguir sinais parecidos. A seleção separa outras skins do campeão. Até 24 campeões externos, um clipe cada. referencias.faixa exige cinco para P10/P50/P90 ponderados. O limite de exemplos é independente.
5. Os canais do catálogo não armazenam a sola. O proxy agrupa trechos baixos do tornozelo relativo à coxa, até 35% da excursão vertical acima do mínimo, com pelo menos três instantes e excursão de 0,03 perna. Este limiar é independente da janela. A incerteza inclui o viés da pose e do rig além de um quadro de resolução. A comparação externa usa amplitude_proxy nos dois lados. Confira a curva com os mesmos argumentos e `--curva atual`, `--curva original` ou `--curva ID`. Uma troca de modelo ou base exige nova consulta. Não use a faixa geral de base/consulta para inferir uma pausa.
6. Só se houver pedido de edição, guarde a saída JSON fora da skin e passe `--consulta arquivo.json` a diagnosticar. Siga [controle, validação e reversão](CONTROLE.md). A memória mantém diagnóstico, doses, rejeições e versão. A comparação cega é separada da aprovação. Veja a [prova fora da amostra](PROVA.md) e a [preparação offline](RECURSOS.md).

## Evidência obtida

Resumo numérico do JSON de Run, 4.599 bytes na saída completa com três exemplos.

```json
{"atual":{"amplitude":0.243224,"amplitude_proxy":0.119488,"janelas":[{"frames":[19,20,21,22],"cotovelo_graus":[76.383,89.562],"velocidade_max":2.636691,"atraso_ms":0}]},"original":{"amplitude":0.063610,"amplitude_proxy":0.008182,"janelas":[{"frames":[17,18,19,20,21],"cotovelo_graus":[81.033,84.352],"velocidade_max":0.559178,"atraso_ms":33.33}]},"aprovado":null,"amostra":{"campeoes":23,"mesmo_campeao":1,"mediana_proprios":0.117274,"faixa":{"p10":0.035104,"p50":0.118753,"p90":0.215908}}}
```

O apoio estimado pela sola vai de 15 a 25 na construção e de 13 a 25 na origem, a 30 Hz. A janela atual vai de 633,33 a 733,33 ms. A mão se desloca mais, a flexão varia mais e a velocidade máxima é maior. Isso contradiz pouca excursão como explicação. O pico da mão coincide com o da perna oposta no quadro 20. A diferença para a origem é de um quadro e merece inspeção visual se o problema for sincronismo. A função da mão é desconhecida. A amostra curta não determina intenção artística. Sem autorização, sem alteração. Mesmo com pedido, quatro quadros são insuficientes para este controle.

A curva d00173d99b996bde (Jhin 5) devolveu os quadros 24, 25, 26, 27, 0, 1 com amplitude 0,189168. Na outra skin de Zed, ID d65edd9edc0e8ce0, foram 0,117274. Idle1 usou 40% a 60% do clipe, amplitude 0,126510 contra 0,067730 na origem, P50 0,077105 em 24 campeões. Nenhuma fase de marcha foi atribuída ao repouso.

|Objeto|SHA-256|
|---|---|
|ANM atual|e50cb61abf56bbfe110ac32d7a47f6df0d3581fc3cb242c70cb76b706dfef209|
|ANM original|50049b50ee93f29d05831b48756ca839b254edd251723b1f858b9eab1f23e6d6|
|Pasta antes e depois|29833989ee2b61cfa56c916e363cc681858f09d867f3002895ea24d3938d0f46|

Para reproduzir a assinatura, rode antes e depois da consulta com o diretório correto em FORJA_SKINS.

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
import hashlib, os
p = Path(os.environ['FORJA_SKINS']) / 'zed_simbionte_v16'
assert (p/'skin.toml').exists()
h = hashlib.sha256()
for f in sorted(p.rglob('*')):
    if f.is_file():
        h.update(str(f.relative_to(p)).encode()+b'\0'+hashlib.sha256(f.read_bytes()).digest())
print(h.hexdigest())
PY
```

## Base mínima e outros recortes

```sh
FORJA_SEM_REDE=1 .venv/bin/python -m testes.teste_local
FORJA_SEM_REDE=1 .venv/bin/python -m testes.fluxo_local
./f decidir consultar zed_simbionte_v16 --dominio soltas --clipe Run --cadeia Tent_AE_1 --segmento ponta --json
./f decidir consultar zed_simbionte_v16 --dominio troca --clipe Idle1 --para Run --json
./f decidir consultar zed_simbionte_v16 --dominio virada --angulo -90 --json
./f decidir consultar NOME --dominio cor --material '*' --mascara rosto.png --json
```

O primeiro teste usa duas bases SQLite descartáveis com os esquemas de catálogo e curvas, um projeto sintético e o núcleo local. Resumo de 4.609 bytes com detalhe da curva recuperada por ID.

```json
{"atual":{"amplitude":0.0},"amostra":{"campeoes":1,"faixa":null},"exemplos":[{"id":"run-minimo","amplitude":0.162695,"trechos":[[13,14,15,16,17]]}]}
```

O segundo executa as seis operações pela CLI na cópia sintética. A prova de cor usa o material e a máscara da arraia. Não há máscaras externas correspondentes no catálogo. O recorte de apêndices mede raiz, meio ou ponta por ação e função, com deriva da âncora e penetração nas cápsulas de dez cadeias no projeto real. A troca Idle1 → Run tem passagem por Run_In, logo não recebe uma faixa de pares diretos. A mistura é simulada. A virada filtra o valor assinado de TurnAngle e a cabeça no clipe aditivo em 49 campeões. A orientação após clique só pode ser verificada no cliente.
