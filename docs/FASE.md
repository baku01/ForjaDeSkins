# Comparar o movimento de uma referência escolhida

Uma escolha estética e uma amostra estatística respondem a perguntas diferentes. O identificador da busca seleciona um clipe do WAD para exame direto. O grupo de vizinhos continua separado. Uma curva ausente não vira uma pose imóvel.

## Sem projeto

Em Python, use o ID canônico da busca. A função devolve as ocorrências na ordem do clipe com índices e milissegundos de origem, inclusive uma ocorrência que atravessa a volta ao quadro zero.

```python
from forja.decisao.fase_visual import eventos

r = eventos('zed/13', 'Run', 'apoio_direito', janela=(.35, .65),
            lado='esquerdo', detalhe=True)
for w in r['janelas']:
    print(r['folha'], r['anm'], r['fps'], w['frames'], w['ms'])
    print(w['canais'], w['curva'])
```

Confira a folha, o hash do caminho ANM e o SHA-256 do arquivo usado no render. Use a mesma versão do rig. A fase `clipe` recorta o movimento pela duração total. A fase `apoio_direito` usa a duração de cada apoio. Sem janela, a consulta abrange a ocorrência inteira. O detector usa o contato estimado pela sola ou pelo tornozelo. Se o evento não for detectável no ANM, a referência fica sem janela confirmada. Os vizinhos estatísticos calculados pelos canais de tornozelo continuam identificados como estimativas.

### Incerteza do apoio

Em `medir.marcha`, apoio é a fração média por pé em que pelo menos um ponto está baixo e acompanha a esteira estimada. O mesmo ponto precisa passar nos dois testes. A altura deve ficar abaixo do mínimo mais 15% da excursão vertical média do pé (35% com um ponto), com tolerância mínima de 1% da altura do personagem. A diferença de velocidade horizontal deve ser menor que 35% da velocidade da esteira. Posição e velocidade usam alisamento gaussiano de 33 ms e a velocidade usa diferença central.

Perto da troca de apoio, o filtro mistura chão e balanço. Uma transição brusca pode encurtar o apoio e uma saída suave pode prolongá-lo. Isso altera o duplo apoio e o voo. As faixas da base descrevem esse detector. Mesmo com a mesma taxa e o mesmo detector, o erro pode mudar entre versões.

Em `apoio_direito` e `apoio_esquerdo`, a janela de 35% a 65% usa índices arredondados sobre cada trecho contínuo, incluindo as duas pontas. Um quadro perdido no meio divide a ocorrência. Recortes com menos de dois quadros são descartados. Confira os limites do evento e os quadros usados antes de atribuir uma mudança de amplitude ou de pico ao braço.

## Com projeto, somente leitura

```sh
export FORJA_SEM_REDE=1
./f decidir consultar zed_simbionte_v16 --referencia zed/13 --clipe Run --regiao bracos --lado esquerdo --fase apoio_direito --janela 0.35:0.65 --json
./f decidir consultar zed_simbionte_v16 --referencia 238013 --clipe Run --regiao bracos --lado esquerdo --fase apoio_direito --curva referencia --json
```

A primeira consulta compara o meio do apoio. A segunda usa o mesmo ID em formato numérico e inclui todos os quadros do apoio e seus sete canais. Troque `--curva referencia` por `--curva atual` ou `--curva original` para ver os números correspondentes dessas fontes. O campo `mesmo_arquivo_e_rig` identifica coincidências nos hashes de animação e esqueleto. O slot escolhido fica fora da distribuição de vizinhos independentes. A consulta rejeita deltas entre detectores ou ações diferentes, entre taxas diferentes para uma seleção por índice absoluto ou, em apoios de campeões distintos, sem locomoção equivalente. A comparação pode permanecer útil para estudar a silhueta.

O detector de arma procura ossos com peso de malha abaixo da mão e do cotovelo. Um vínculo no antebraço não confirma que a mão segura o objeto. A ausência desses nomes não prova mão livre. Confira visualmente os dedos, a arma e eventuais objetos externos antes de considerar uma edição.

## Verificação local

O catálogo do patch 16.24.8469498+branch.releases-16-24.content.release resolveu Zed Dizimador de Galáxias em `zed/13`. O clipe Run resolveu a folha Run_Base, hash de caminho `6dd132e1340c8773`. O ANM e o rig foram idênticos aos da origem de zed_simbionte_v16. A consulta pelo WAD não depende de uma curva estatística para a referência escolhida. A base preexistente das curvas de vizinhos não informava o patch.

|Medida no intervalo de 35% a 65% do apoio direito|Versão 1.6.0|Referência|
|---|---:|---:|
|Apoio estimado pela sola a 30 Hz|15–25|13–25|
|Quadros usados|19–22|17–21|
|Mão esquerda em comprimentos de braço|0,243224|0,063610|
|Mão oposta em comprimentos de braço|0,158794|0,066533|
|Excursão do peito contra a pelve|12,057°|13,874°|
|Flexão do cotovelo esquerdo|76,383–89,562°|81,033–84,352°|
|Velocidade máxima da mão em braços/s|2,636691|0,559178|
|Atraso do pico de velocidade em relação à perna oposta|0 ms|33,33 ms|

A excursão maior contradiz a hipótese de pouca amplitude na versão atual. A diferença temporal é de apenas um quadro. Nos dois rigs há geometria associada a L_Weapon0 no ramo do cotovelo. A empunhadura e a intenção artística exigem inspeção adicional. A assinatura da pasta do projeto antes e depois das duas consultas foi `29833989ee2b61cfa56c916e363cc681858f09d867f3002895ea24d3938d0f46`, medida pelo procedimento de [consulta](CONSULTA.md).

Para provas sem arquivos do jogo, execute `FORJA_SEM_REDE=1 .venv/bin/python -m testes.teste_fase_visual` e `FORJA_SEM_REDE=1 .venv/bin/python -m testes.teste_local` com o núcleo local instalado. A primeira verifica vínculos, ocorrências, volta do ciclo, canais ausentes, indisponibilidade e separação do ID selecionado. A segunda exercita também assimetria, pausas a 30 e 60 Hz e duplicatas.
