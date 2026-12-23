# De onde o efeito nasce e para onde vai

Abra para míssil, rastro, sistema que a Riot não tem e evento no clipe.

```python
c = vfx.criar(b, 'Zed_Skin13_Q_Forma', emissores, 'Characters/Zed/Skins/Skin13/Particles')   # sistema que a Riot não tem, no mesmo BIN dos irmãos
vfx.chave(b_da_skin, 'Zed_Q_Forma', c)                                 # nome que os eventos chamam: em CADA modelo que usa (skin e sombra)
grafo.soltar_efeito(b_anim, 'Spell1', 'Zed_Q_Forma', 'R_Shuriken', 0)   # evento no clipe; no paramétrico dispara uma vez só
```
- **Míssil nasce no osso do chão** (`Buffbone_Glb_Ground_Loc`), por regra do jogo: os primeiros instantes dele são pequenos, rastro e filho com `espera`, e a forma cheia só depois de passar da mão. Rapidez, largura e alcance não mudam.
- Um osso que a skin não usa serve de **âncora**: leve-o à palma e vire-o para onde o tiro vai.
- `corpo_todo(..., efeitos=False)` ao virar um clipe refeito: os `Buffbone_*` já estão na direção da Riot, e girá-los de novo punha o míssil até 1,9 m atrás.
- Clipe-pai (paramétrico, seletor, paralelo) também esconde submesh e solta efeito: `grafo.eventos_dos_pais`. A prévia já os lê.
- `./f vfx` aceita sistema que a Riot não tem: a linha do original sai com o chão vazio e a leitura 0.
