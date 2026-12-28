# Ensaio localizado do cotovelo

Durante a investigação, pare após `consultar`. Uma pausa pode ser intencional. Guarde o JSON fora da pasta do projeto para reutilizar a evidência. Os comandos seguintes exigem um pedido de edição e uma meta escolhida em graus de excursão do cotovelo. Neste exemplo, a meta é 4°.

```sh
./f decidir consultar NOME --acao run --clipe Run --regiao bracos --lado esquerdo --quadros 24:36 --json > consulta.json
./f decidir diagnosticar NOME --pedido 'Ensaiar maior flexão do cotovelo esquerdo' --consulta consulta.json --json
./f decidir orientar NOME --diagnostico ID_DIAGNOSTICO --meta 4 --orcamento 2 --json
./f decidir testar NOME --plano ID_PLANO --json
./f decidir validar NOME --diagnostico ID_DIAGNOSTICO --ensaio ID_ENSAIO --json
./f decidir reverter NOME --ensaio ID_ENSAIO --json
```

A consulta também pode vir de um apoio. O ensaio usa os índices exatos de cada ocorrência. Recalcula a amplitude da mão, a velocidade, os picos e a flexão com `local.medir`. O controle usa a mediana das excursões angulares por ocorrência. Os hashes do ANM e do SKL, o projeto, a amplitude da mão e a versão do diagnóstico precisam coincidir. A própria ferramenta confere, sem `shasum` nem passo manual. Repita a investigação se ela apontar mudança.

## Limites do controle

O projeto precisa de uma única etapa 03 que reproduza o ANM, com clipe e arquivo de mesmo nome. O perfil local `decisao.json` deve fornecer altura positiva e um mapa `corpo` com peito, quadril, coxas, joelhos, pés, ombro, cotovelo e mão. Use sufixos `_l` e `_r` nos membros. Declare a função da mão e o eixo local unitário de flexão após verificar o rig. Por exemplo, a simulação usa `"mao_l":"livre"` e `"eixo_cotovelo_l":[1,0,0]`. O eixo depende do esqueleto.

A operação fica bloqueada se a mão tem função desconhecida, está ocupada ou possui descendentes, se o cotovelo não liga diretamente o ombro à mão, se há poses ou arquivos protegidos, ou se a janela contém menos de sete quadros, cruza o fechamento ou sobrepõe outra ocorrência. O diagnóstico registra o motivo em `limite`. Para um arquivo disponível apenas no WAD, permanece a evidência da consulta.

Cada cópia recebe uma rotação local com envelope senoidal ao quadrado. O aumento solicitado pode chegar a 6°. A grade testa a dose solicitada, metade e três quartos, limitada pelo orçamento. A reexportação preserva os dois primeiros e os dois últimos quadros da janela, o restante do clipe, a âncora do cotovelo, a escala, as translações locais, a taxa de quadros e todas as outras cadeias. A validação compara as transformações dos pés como proteção do contato, exige que o pico da perna oposta permaneça no mesmo quadro e admite até um quadro de deslocamento de um pico preexistente da mão. Tolera até um comprimento de braço por segundo de aumento na velocidade máxima e 0,05° de erro na dose máxima por quantização. O ganho até a meta precisa superar 0,1°.

Essas verificações cobrem os ossos no ANM. Colisões da malha, contato físico no cliente e vínculos de objetos fora do rig exigem revisão própria. O ensaio do braço não gera prévia visual automática. A memória privada em `.decisoes` registra a consulta, os candidatos, rejeições e caminhos dos arquivos. A validação não aprova a skin. A reversão grava `restaurado.anm` ao lado da cópia inicial e compara os bytes por SHA-256. A origem permanece intacta.

## Reprodução em cópia sintética

Na raiz do repositório preparado, execute os testes independentes.

```sh
.venv/bin/python - <<'PY'
from testes.teste_controle_local import teste_controle_local, teste_bloqueios_controle, teste_regressoes_exportacao
teste_controle_local()
teste_bloqueios_controle()
teste_regressoes_exportacao()
PY
```

A simulação usa um rig original com braços e pernas, a 30 Hz. A entrada mínima de diagnóstico identifica os quadros 24 a 36, entre 800 e 1200 ms. Para a meta de 4°, a excursão foi de 0° a 4,001° e a amplitude da mão passou de 0 a 0,035629 comprimento de braço. A perna oposta estava parada e, portanto, não havia atraso mensurável entre picos. Não houve voto humano. Os testes também injetam alterações no pé, na borda e na dose e confirmam a rejeição.

| ANM | SHA-256 observado |
| --- | --- |
| Origem antes e depois, e restaurado | `023cc444cfe67babba7c34f7cec2d1530dc23b5de7a61bbfe4904aa9d29552fb` |
| Alternativa validada na cópia | `ee39c250adcf45b85305b231cf228030c1a82e6cfed5e4e4db06773b74af0368` |
