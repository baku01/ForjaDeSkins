# Arquitetura da Forja

Monólito modular em camadas, com interface para agentes por cima. Python orquestra e calcula; Rust (`nucleo/`) lê formatos e faz as contas pesadas. Decidida em 24/12/2026. A migração está em andamento (ver "Ordem da migração").

## Camadas

Cada camada só importa as de baixo.

| Camada | O que fica | O que não pode |
|---|---|---|
| `interface/` | linha de comando, texto e JSON de resposta | calcular |
| `casos/` | construir, investigar, validar, catálogo: um fluxo por módulo | montar texto de tela |
| `adaptadores/` | cliente do jogo, SQLite, cache, Blender, `.fantome` | decidir o que medir |
| `dominio/` | pose, movimento, malha, cor, estatística | ler arquivo, abrir banco, `print`, `sys.exit` |
| `nucleo/` | formatos binários e laços pesados | conhecer projeto ou pedido |

## Regras

- O domínio recebe dados e devolve dados. Falha é exceção, e só a interface encerra o processo.
- Toda medida tem um teste com resposta conhecida.
- Cache é identificado pelo conteúdo das entradas e do código que calcula.
- Resposta de comando: resumo curto, avisos, próximo passo e caminho do resultado completo.
- Leitores dos formatos são nossos. Biblioteca externa só em teste, para conferência.

## Passagem para Rust

1. Só depois de a fórmula em Python estar corrigida e conferida.
2. Escolha pelo perfil de tempo, não por impressão.
3. Portar sem mudar o algoritmo. Melhoria de método é outra mudança, com seus testes.
4. A versão Python vira gabarito: mesmas peças reais, mesma resposta dentro de tolerância declarada, mesmos rankings.
5. Sem ganho medido no comando inteiro, a mudança não entra.

Perfil inicial (12 extrações do catálogo, 2,3 s): `_movimento` 49%, `_geometria` 16%, `nomes_bin` 15% (já resolvido), `componentes` 11%.

Construção do `zed_simbiose` (24/12/2026): a etapa de animação é quase todo o tempo (textura 5 s; animação cerca de 115 s com a máquina carregada), e nela o que pesa é a correção de atravessamentos. O desperdício saiu sem mudar o método: a grade de busca do corpo é montada uma vez por corpo (`contato::Grade`), e determinante e pose só são calculados para os ossos usados. Alternando antes e depois na mesma máquina: 118 e 114 s contra 74 e 76 s, com os 180 `.anm` idênticos byte a byte. Falta perfilar `validar` e `revisar`. Próximos candidatos: `pintura.dilatar` (1,6 s dos 5 s da textura) e o que sobrou em `contato.afastar` e `medir`.

## Ordem da migração

1. **Feito:** nomes dos hashes em índice SQLite (`forja/nomes.py`): de 0,2 s para 0,04 s por processo, com a mesma resposta nas 443 mil chaves. As respostas do catálogo foram medidas (4 a 9 KB) e ficaram como estão: cortar mais tiraria evidência.
2. **Feito:** contrato em `testes/teste_arquitetura.py`, sem dependência nova, com as violações atuais em `testes/arquitetura_excecoes.json`. A lista só pode encolher. A camada de cada módulo é declarada no próprio teste enquanto ele não muda de pasta.
3. **Feito:** o ciclo de 13 módulos saiu. As contas puras foram para `forja/anatomia.py` (quem é cada osso) e `forja/medidas.py` (qualidade, cadeias, esticamento), sem mudar fórmula: 565.787 valores iguais em clipes reais de seis campeões. Os nomes antigos continuam válidos.
4. **Falta:** mover para as pastas novas. As etapas de cada skin importam `forja.<módulo>`, então o caminho antigo precisa continuar valendo. Fazer depois de um commit, em passos pequenos.
5. **Começou:** portar os cálculos pesados. Feita a busca de atravessamentos (ver o perfil acima).

Restam 8 grupos de importação circular, 13 importações que sobem de camada e 15 ocorrências de efeitos de fora no domínio, distribuídas pelos 8 pares de módulo e tipo já conhecidos. Cada repetição ocupa uma linha de exceção. Com lista existente, `--gravar` recusa qualquer acréscimo, mesmo quando outra exceção desaparece.

## Compatibilidade

- `estudo.nomes_bin()` oferece um `Mapping` somente para leitura. A consulta por chave é indexada. Iterar ou contar percorre as linhas. Sem permissão de escrita e sem índice válido, a tabela fica em memória.
- Um comando mantém a primeira leitura dos dicionários até o processo terminar. Depois de trocar arquivos, abra outro processo. Na abertura, a assinatura verifica tamanho, data de modificação, data de mudança de metadados e inode. Isso detecta substituições locais mesmo com tamanho e data de modificação preservados. Evitamos reler todos os textos a cada comando. Sistemas que preservem todos esses atributos podem exigir a remoção do índice.
- `estudo.folhas` e `estudo.arquivo_do` continuam disponíveis por importação. Para substituir o leitor dentro de `folhas` em testes, aplique o patch em `forja.grafo.arquivo_do`, onde a função procura o nome.
- A cinemática usa o mesmo reconhecimento de ossos de `medidas.qualidade`. A versão 5 passou a medir os oito clipes de Vel’Koz do gabarito. A versão 6 calcula o arco também a partir de 260 quadros e registra em `nao_medidos` as trilhas aditivas sem base, as poses com ossos coincidentes e os deslocamentos da raiz acima de uma altura corporal por quadro. O corte é uma heurística para evitar que teletransportes entrem nas medidas. Padrões novos guardam a versão e a contagem de extrações por versão. Dados antigos continuam legíveis com aviso.
- O corpo reserva até 32 MiB para os buffers de vértices, normais e células em cache, divididos pelos volumes. Quadros que excedem a cota usam uma grade temporária por consulta. Ler ou substituir `Corpo.g` desativa o cache desse corpo porque a lista e seus arrays podem mudar.
