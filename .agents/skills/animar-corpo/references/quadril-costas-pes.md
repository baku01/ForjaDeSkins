# Quadril, costas e pés

Abra para "o corpo todo gira", "gira sem transição", "mexe no lombo", "arco dorsal", pé que patina.

> Números desta página vieram de réguas antigas (`./f ritmo --contra`, `./f estudo`, `./f qualidade`). Servem de pista. O valor atual está em `base/` (índice em `base/README.md`); se discordar, vale a base.

## Giro, pés e esticão (medido no Zed, E e ataques)
- **Quem gira é o quadril.** Pé cravado, bacia na frente, peito 1 a 2 quadros atrás, e no fim os ombros PASSAM do quadril. `c.fincar(rumo, R=(q, solta, alcança))`: até `solta` o pé fica no mundo. Escreva as posições dele no mundo
  (gire por −rumo[0]); no ar, traga os dois pés para perto do eixo, senão desenham uma volta larga. O quadril vai para CIMA do pé de apoio.
- **Pé no ar também é animação:** a sola vai de chapada a ponta sem voltar atrás, a altura sobe e cai em arco. Duas chaves iguais = pendurado num fio. Confira com `./f arcos NOME clipe --pes x.png`.
- **Troca de peso em emote:** `c.balancar(k, rola)` amplia o vaivém do quadril já escrito; `c.dosar` tira a reverência do tronco. Pés que pisam e tropeçam valem mais que tronco que dobra.
- **As costas têm CURVA, não só inclinação.** Bacia e peito são duas curvas: no golpe do Zed a bacia já avança com o peito ainda a −30 (passiva: −52) graus para trás, e em 1 ou 2 quadros o peito passa a +40 (+97).
  `./f dorso NOME clipe --quadros` mostra as duas; `c.dorsar((quadro, bacia, peito), ..., solta=(a, b))` as escreve e devolve parte ao pescoço para o olhar ficar no alvo. Com o peito a 97 graus o referencial das mãos deitou:
  +z é para a FRENTE e −y é para o chão. Confira com `./f chao`; `contato.levantar_maos` sobe a garra que passou.
- **Onde começa e onde acaba:** `./f trajeto`. `c.guiar((quadro, x, y, z), ...)` escreve o caminho do quadril em quadros finais; amplitude igual com pés trocados no fim passa em toda medida de amplitude.
- **Esticar de propósito:** `deforma.esticar` com uma tabela por clipe, a última coisa antes de gravar (alisar depois apaga). Pico no quadro da batida, 1 a 3 quadros, 1,15 a 1,5. Perna, só no ar: no chão o pé sai do lugar.
  Meça antes com `./f deforma NOME` (coluna da Riot) e olhe a pele de perto no quadro do pico.
- `c.virar(graus_por_quadro, L=((13, 16), (18, 21)), R=((15, 18), (21, 25)))`: gira o corpo com o pé CRAVADO; ele só acompanha nos passos dados. `corpo_todo` com os pés plantados patina (7 % da altura por quadro no Q virado, contra 1,5 da Riot).
