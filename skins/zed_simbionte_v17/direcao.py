"""A DIREÇÃO do movimento: o que muda entre as versões A, B e C. Escolha com FORJA_VARIANTE=A|B|C (padrão: A).

Por que existe: medido na tela (`forja/percepcao.py`), até a 1.5.0 os quatro braços das costas (3 m cada, num corpo de 2 m) ocupavam 73 a 80 % da área
visível, tapavam até 44 % do corpo e faziam 80 % do movimento. Nenhum campeão da Riot com apêndice passa de 58 %, 25 % e 72 %. Afinar curva não resolve isso.
Agora o simbionte RECOLHE o que não está usando: o braço encolhe para dentro das costas, deita para trás e só brota inteiro na hora de agir.

  A  corpo primeiro: corrida de caçador, braços bombeando; os das costas curtos, arrastados atrás
  B  aranha: os quatro das costas pisam e carregam o corpo, que vai pendurado e responde a cada passo deles
  C  fera: galope de quatro, garras no chão; os das costas viram uma crina curta sobre a espinha
"""
import os
import numpy as np

VAR = os.environ.get('FORJA_VARIANTE', 'A').upper()
assert VAR in 'ABC', VAR
# por estado: (tamanho do par de cima, do de baixo, graus para trás do de cima, do de baixo)
ESTADO = {'A': dict(parado=(.58, .50, 34, 14), corre=(.60, .50, 30, 8), rapido=(.56, .46, 38, 14)),
          'B': dict(parado=(.74, .74, 0, 0), corre=(.86, .86, 0, 0), rapido=(.86, .86, 0, 0)),
          'C': dict(parado=(.54, .46, 50, 28), corre=(.54, .46, 60, 34), rapido=(.52, .44, 66, 40))}[VAR]
QUIETO, AGE = .42, 1.02                    # no golpe: quem não bate se recolhe; quem bate brota inteiro
VOLTAS = {} if VAR == 'A' else {'run': 2, 'run_fast': 2, 'run_homeguard': 2, 'haste': 2}          # voltas de passada por clipe: quatro passos dão para uma FRASE (procura, procura, arma, rasga); com dois, um passo era o espelho do outro e lia mecânico
CICLO = {'idle1': 'parado', 'idle2': 'parado', 'idle3': 'parado', 'run': 'corre', 'run_fast': 'rapido', 'run_homeguard': 'rapido', 'haste': 'rapido'}
INTEIRO = ('taunt', 'joke', 'dance', 'laugh', 'recall', 'respawn', 'spell4_leadin')          # cenas em que os quatro são atores: entram e saem pelo tamanho do estado


def _liso(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def pontas(c):
    """De que estado o clipe sai e em que estado acaba."""
    if c in CICLO:
        return CICLO[c], CICLO[c]
    fim = 'rapido' if c.endswith(('runfast', 'run_fast', 'run_fast_in', 'haste_in', 'homeguard_runin')) else 'corre' if c.endswith(('_run', '_torun', 'run_in', 'cast_move')) else 'parado'
    ini = 'rapido' if c in ('idle_enter_fast', 'haste_toidle') or c.startswith('run_homeguard_') and c != 'run_homeguard_runin' else 'corre' if c == 'idle_enter' else 'parado'
    return ini, fim


def patas(n):
    """Dança: na queda do Aranha (97) os quatro brotam e cravam no chão como patas; no resto vão curtos, levados pelo corpo."""
    t = np.arange(n, dtype=float)
    return _liso((t - 83) / 11.) * (1 - _liso((t - 103) / 11.))


def _entre(c, nome, n, k):
    a, b = (ESTADO[x][k + (nome[5] == 'B')] for x in pontas(c))
    t = np.arange(n, dtype=float)
    return a + (b - a) * _liso((t - 2) / max(6., min(16., n * .55)))


def recuo(c, nome, n):
    """Graus para trás da raiz (o arco do repouso passa por cima da cabeça: deitado, ele sai de cima do corpo)."""
    return np.zeros(n) if c.startswith('spell3') and '_to' not in c else _entre(c, nome, n, 2) * (1 - (patas(n) if c == 'dance' else 0))


def tamanho(c, nome, n, golpe=None, familia=None):
    """Quanto do braço das costas está para fora, por quadro. golpe: (arma, bate, solta, volta) de quem bate. familia: o golpe de onde a passagem sai."""
    t, base = np.arange(n, dtype=float), _entre(c, nome, n, 0)
    if c == 'spell3':
        return np.ones(n)
    if c == 'dance':
        return base + (.94 - base) * patas(n)
    if c.startswith(('spell3_', 'recall_winddown')) or c.startswith('attackpassive'):              # começa inteiro e recolhe
        return 1 + (base - 1) * _liso((t - 4) / 12.)
    if c.startswith('attack') and '_to' in c:                                                       # sai do meio do golpe: já recolhendo
        return base + (QUIETO - base) * _liso(1 - t / 8.)
    if golpe and not c.startswith(INTEIRO):
        arma, bate, solta, volta = golpe                                                            # BROTA: encolhe um nada, estoura até a batida, escorre de volta
        sobe = _liso((t - arma * .4) / max(1., bate - 2 - arma * .4))
        desce = _liso((t - solta) / max(3., volta - solta + 3))
        passa = .10 * np.exp(-((t - bate) / 2.) ** 2)
        return base + (AGE - base) * sobe * (1 - desce) + passa
    if c.startswith('attack') and not c.startswith('attackpass'):
        return base + (QUIETO - base) * _liso(t / 4.) * (1 - _liso((t - n * .55) / (n * .35)))
    if c.startswith(INTEIRO):
        fora = _liso(t / 10.) * (1 - _liso((t - n + 13) / 12.)) if c not in ('recall', 'spell4_leadin') else _liso(t / 10.)
        return base + ((.70 if c in ('taunt', 'joke', 'joke_windup', 'laugh') else 1.) - base) * fora          # inteiros, tapavam a atuação: quem conta a piada é o corpo
    if c.startswith('spell2') or c.startswith('spell1'):                                             # os de cima agem; os de baixo ficam fora do caminho
        if nome[5] == 'B':
            return base
        if '_to' in c:
            return .85 + (base - .85) * _liso(t / 14.)
        return .85 + 0 * t if c.startswith('spell1') else base + (.92 - base) * _liso(t / 5.) * (1 - _liso((t - n + 11) / 10.))
    return base
