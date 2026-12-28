/* Motor do Visor: skinning de 4 influências, projeção ortográfica e triângulos com profundidade, em WebAssembly sem biblioteca.
 *
 * Quem aloca e confere os dados é visor_web/modelo.js. Aqui não há malloc nem conferência: índice inválido leria memória alheia do próprio módulo.
 * As regras são as de forja/base/cor.py: só a face virada para a câmera, alfa cortado em 0,3, UV repetindo com bilinear, mipmap por grupo e,
 * em profundidade igual, a última face. Parado, o desenho é feito no dobro do tamanho e reduzido por média; tocando, vai direto no tamanho final.
 * As duas formas trabalham em faixas, para a memória não crescer com a área.
 */
#include <wasm_simd128.h>

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define FORA __attribute__((visibility("default")))
#define FINO 2                  /* amostras por pixel em cada eixo, com o desenho parado; tocando é 1 */
#define FAIXA 128               /* linhas finas por faixa */
#define LINHA_A_CADA 4          /* casas entre duas linhas coloridas da grade */
#define TRACO (1 / 420.)        /* largura delas, em fração da imagem: a mesma parado, tocando e em tela de alta densidade */
#define AMOSTRAS 2048           /* vértices usados na mediana */

enum { TEXTURA, MALHA, GRADE, CALOR, AREA, FORMA };

typedef struct {
    u32 inicio, n;              /* triângulos do grupo na lista de faces */
    const u32 *tex;             /* RGBA do mipmap escolhido, 0 sem textura */
    u32 larg, alt, corte, visivel;
    float cu, cv;               /* casas da grade por volta da UV: vêm da textura original, não do mipmap */
} Grupo;

typedef struct {
    const float *rep, *pos, *uv;        /* repouso, pose e UV */
    float *tela;                /* x e y em pixels finos, z para a câmera */
    const u32 *faces;
    const Grupo *grupos;
    const u8 *fora;             /* 1: vértice tirado de cena */
    u32 *cor;                   /* faixa: (px * fino) x FAIXA */
    float *prof;
    u32 *saida;                 /* px x px RGBA, alfa não multiplicado */
    u32 n, ngrupos, px, modo, fino;
    const float *medida;        /* pose amostrada: a única que o calor mede, mesmo com `pos` entre dois quadros */
    const u32 *solda;           /* vértice que representa cada um: os do mesmo lugar e mesmo lado dividem a luz */
    float *luz;                 /* (n, 4): normal somada e claridade */
    struct Vez *lista;          /* lugar para uma entrada por triângulo */
    u32 nada;
    int antes[4], agora[4];     /* x0, y0, x1, y1 da figura em `saida`, fim fora: a do desenho anterior, que quem chama devolve, e a deste */
    double m[8];                /* projeção 2x4 em fração da imagem, com o deslocamento do quadro somado */
} Quadro;

/* Face que vai à tela, na ordem do desenho, com as linhas finas que ocupa. */
typedef struct Vez { u32 grupo, face; int l0, l1; } Vez;

FORA u32 versao(void) { return 5; }
FORA u32 tamanhos(void) { return sizeof(Quadro) << 16 | sizeof(Grupo); }      /* o JS confere que escreve nos lugares certos */

static inline double raiz(double x) { return __builtin_sqrt(x); }
static inline double mod(double x) { return __builtin_fabs(x); }

/* matrizes: (ossos, 3, 4) = global @ inversa do repouso */
FORA void posar(u32 n, const float *rep, const u16 *osso, const float *peso, const float *mat, float *pos) {
    for (u32 i = 0; i < n; i++, rep += 3, osso += 4, peso += 4, pos += 3) {
        v128_t a = wasm_f32x4_const_splat(0), b = a, c = a;
        for (u32 k = 0; k < 4; k++) {
            if (peso[k] == 0) continue;
            const float *M = mat + 12 * osso[k];
            const v128_t w = wasm_f32x4_splat(peso[k]);
            a = wasm_f32x4_add(a, wasm_f32x4_mul(w, wasm_v128_load(M)));
            b = wasm_f32x4_add(b, wasm_f32x4_mul(w, wasm_v128_load(M + 4)));
            c = wasm_f32x4_add(c, wasm_f32x4_mul(w, wasm_v128_load(M + 8)));
        }
        const float x = rep[0], y = rep[1], z = rep[2];
        pos[0] = wasm_f32x4_extract_lane(a, 0) * x + wasm_f32x4_extract_lane(a, 1) * y + wasm_f32x4_extract_lane(a, 2) * z + wasm_f32x4_extract_lane(a, 3);
        pos[1] = wasm_f32x4_extract_lane(b, 0) * x + wasm_f32x4_extract_lane(b, 1) * y + wasm_f32x4_extract_lane(b, 2) * z + wasm_f32x4_extract_lane(b, 3);
        pos[2] = wasm_f32x4_extract_lane(c, 0) * x + wasm_f32x4_extract_lane(c, 1) * y + wasm_f32x4_extract_lane(c, 2) * z + wasm_f32x4_extract_lane(c, 3);
    }
}

/* ------------------------------------------------------------------ entre dois quadros
 * Cada osso gira pelo arco e o centro da pele dele anda em linha reta. Misturar os vértices ou as matrizes encolheria o membro que gira. */
enum { ARCO, RETA, PARADO };
typedef struct { double q0[4], q1[4], s0[9], s1[9], c0[3], c1[3]; u32 tipo, nada; } Par;

/* A = R S com R rotação, pela média de X com a inversa transposta. -> sinal do determinante, 0 se A não tem volume (escala zero) */
static int polar(const float *M, double *q, double *S) {
    double A[9], X[9], lado = 0;
    for (u32 i = 0; i < 9; i++) A[i] = X[i] = M[i / 3 * 4 + i % 3], lado += A[i] * A[i];
    int sinal = 0;
    for (u32 volta = 0; volta < 24; volta++) {
        const double C[9] = {X[4] * X[8] - X[5] * X[7], X[5] * X[6] - X[3] * X[8], X[3] * X[7] - X[4] * X[6], X[2] * X[7] - X[1] * X[8], X[0] * X[8] - X[2] * X[6],
                             X[1] * X[6] - X[0] * X[7], X[1] * X[5] - X[2] * X[4], X[2] * X[3] - X[0] * X[5], X[0] * X[4] - X[1] * X[3]};
        const double det = X[0] * C[0] + X[1] * C[1] + X[2] * C[2];
        if (!volta) {
            if (!(mod(det) > 1e-6 * lado * raiz(lado)) || !(lado < 1e30)) return 0;
            sinal = det > 0 ? 1 : -1;
        }
        double muda = 0;
        for (u32 i = 0; i < 9; i++) { const double n = (X[i] + C[i] / det) / 2; muda += mod(n - X[i]), X[i] = n; }
        if (muda < 1e-13) break;
    }
    for (u32 i = 0; i < 9; i++) X[i] *= sinal;
    for (u32 i = 0; i < 3; i++) for (u32 j = 0; j < 3; j++) S[3 * i + j] = X[i] * A[j] + X[3 + i] * A[3 + j] + X[6 + i] * A[6 + j];
    const double t = X[0] + X[4] + X[8];
    if (t > 0) { const double r = raiz(t + 1) * 2; q[0] = r / 4, q[1] = (X[7] - X[5]) / r, q[2] = (X[2] - X[6]) / r, q[3] = (X[3] - X[1]) / r; }
    else {
        const u32 i = X[0] >= X[4] && X[0] >= X[8] ? 0 : X[4] >= X[8] ? 1 : 2, j = (i + 1) % 3, k = (i + 2) % 3;
        const double r = raiz(1 + X[4 * i] - X[4 * j] - X[4 * k]) * 2;
        q[0] = (X[3 * k + j] - X[3 * j + k]) / r, q[1 + i] = r / 4, q[1 + j] = (X[3 * j + i] + X[3 * i + j]) / r, q[1 + k] = (X[3 * k + i] + X[3 * i + k]) / r;
    }
    return sinal;
}

static float amostra_[AMOSTRAS];

static float mediana(u32 n) {
    int e = 0, d = (int)n - 1, k = (int)n / 2;
    while (e < d) {
        const float p = amostra_[(e + d) / 2];
        int i = e, j = d;
        while (i <= j) {
            while (amostra_[i] < p) i++;
            while (amostra_[j] > p) j--;
            if (i <= j) { const float t = amostra_[i]; amostra_[i++] = amostra_[j]; amostra_[j--] = t; }
        }
        if (k <= j) d = j; else if (k >= i) e = i; else break;
    }
    return amostra_[k];
}

FORA u32 tamanho_do_par(void) { return sizeof(Par); }

/* M0 e M1: matrizes de dois quadros vizinhos. centro: (ossos, 3), o meio da pele no repouso. Osso que salta mais que `salto` além do corpo não passeia: fica no quadro de antes. */
FORA void parear(u32 n, const float *M0, const float *M1, const float *centro, double salto, Par *P) {
    double corpo[3];
    for (u32 b = 0; b < n; b++) {
        Par *p = P + b;
        const float *c = centro + 3 * b, *m0 = M0 + 12 * b, *m1 = M1 + 12 * b;
        for (u32 k = 0; k < 3; k++, m0 += 4, m1 += 4) {
            p->c0[k] = (double)m0[0] * c[0] + (double)m0[1] * c[1] + (double)m0[2] * c[2] + m0[3];
            p->c1[k] = (double)m1[0] * c[0] + (double)m1[1] * c[1] + (double)m1[2] * c[2] + m1[3];
        }
        const int a = polar(M0 + 12 * b, p->q0, p->s0), d = polar(M1 + 12 * b, p->q1, p->s1);
        p->tipo = a && a == d ? ARCO : RETA;
    }
    for (u32 k = 0; k < 3; k++) {
        for (u32 b = 0; b < n; b++) amostra_[b] = (float)(P[b].c1[k] - P[b].c0[k]);
        corpo[k] = mediana(n);
    }
    for (u32 b = 0; b < n; b++) {
        double d = 0;
        for (u32 k = 0; k < 3; k++) { const double x = P[b].c1[k] - P[b].c0[k] - corpo[k]; d += x * x; }
        if (!(d <= salto * salto)) P[b].tipo = PARADO;
    }
}

FORA void interpolar(u32 n, const Par *P, const float *M0, const float *M1, const float *centro, double t, float *M) {
    for (u32 b = 0; b < n; b++, P++, M0 += 12, M1 += 12, M += 12, centro += 3) {
        double A[9];
        if (P->tipo == PARADO) { for (u32 i = 0; i < 12; i++) M[i] = M0[i]; continue; }
        if (P->tipo == RETA) for (u32 i = 0; i < 9; i++) A[i] = M0[i / 3 * 4 + i % 3] * (1 - t) + M1[i / 3 * 4 + i % 3] * t;
        else {
            /* mistura normalizada com o tempo corrigido (A. Kapoulkine): a velocidade do giro fica constante sem seno nem arco */
            double d = P->q0[0] * P->q1[0] + P->q0[1] * P->q1[1] + P->q0[2] * P->q1[2] + P->q0[3] * P->q1[3];
            const double lado = d < 0 ? -1 : 1, m = t - .5;
            d = mod(d);
            const double k = (1.0904 + d * (-3.2452 + d * (3.55645 - d * 1.43519))) * m * m + .848013 + d * (-1.06021 + d * .215638), u = t + t * m * (t - 1) * k;
            double q[4], g = 0, S[9];
            for (u32 i = 0; i < 4; i++) q[i] = P->q0[i] * (1 - u) + P->q1[i] * lado * u, g += q[i] * q[i];
            g = 1 / raiz(g);
            const double w = q[0] * g, x = q[1] * g, y = q[2] * g, z = q[3] * g;
            const double R[9] = {1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y), 2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x), 2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)};
            for (u32 i = 0; i < 9; i++) S[i] = P->s0[i] * (1 - t) + P->s1[i] * t;
            for (u32 i = 0; i < 3; i++) for (u32 j = 0; j < 3; j++) A[3 * i + j] = R[3 * i] * S[j] + R[3 * i + 1] * S[3 + j] + R[3 * i + 2] * S[6 + j];
        }
        for (u32 i = 0; i < 3; i++) {
            for (u32 j = 0; j < 3; j++) M[4 * i + j] = (float)A[3 * i + j];
            M[4 * i + 3] = (float)(P->c0[i] * (1 - t) + P->c1[i] * t - A[3 * i] * centro[0] - A[3 * i + 1] * centro[1] - A[3 * i + 2] * centro[2]);
        }
    }
}

/* c: a mediana da pele, eixo a eixo. usados: 1 se alguma face usa o vértice. */
FORA void centrar(u32 n, const float *pos, const u8 *usados, u32 nusados, double *c) {
    const u32 passo = nusados / AMOSTRAS + 1;
    for (u32 e = 0; e < 3; e++) {
        u32 q = 0, visto = 0;
        for (u32 i = 0; i < n; i++)
            if (usados[i] && visto++ % passo == 0 && q < AMOSTRAS && pos[3 * i + e] == pos[3 * i + e]) amostra_[q++] = pos[3 * i + e];
        c[e] = q ? mediana(q) : 0;
    }
}

/* A Riot esconde peça levando o osso a quilômetros. Vértice a mais de `limite` do meio do corpo sai de cena, e não finito também. */
static inline u8 longe(const float *p, const double *c, double limite) {
    const double x = p[0] - c[0], y = p[1] - c[1], z = p[2] - c[2];
    return !(x * x + y * y + z * z <= limite * limite);
}

FORA void afastar(u32 n, const float *pos, const double *c, double limite, u8 *fora) {
    for (u32 i = 0; i < n; i++) fora[i] = longe(pos + 3 * i, c, limite);
}

static inline u32 rgb(double r, double g, double b) {
    return (u32)(r + .5) | (u32)(g + .5) << 8 | (u32)(b + .5) << 16 | 0xff000000u;
}

/* Escalas principais do repouso para a pose, como em deformacoes/superficie.py: saem dos produtos das arestas, então giro e translação não contam.
 * s: s1 >= s2. -> 0 quando o triângulo é degenerado no repouso ou não tem medida. */
FORA u32 escalas(const float *rep, const float *pos, u32 a, u32 b, u32 c, double *s) {
    double L[3];
    const u32 V[5] = {a, b, c, a, b};
    for (u32 k = 0; k < 3; k++) {
        const float *p = rep + 3 * V[k], *q = rep + 3 * V[k + 1];
        const double x = (double)q[0] - p[0], y = (double)q[1] - p[1], z = (double)q[2] - p[2];
        L[k] = x * x + y * y + z * z;
    }
    const u32 k = L[0] >= L[1] && L[0] >= L[2] ? 0 : L[1] >= L[2] ? 1 : 2;       /* a aresta mais longa é a base mais firme */
    double e[2][2][3];
    for (u32 t = 0; t < 2; t++) {
        const float *P = t ? pos : rep, *o = P + 3 * V[k], *u = P + 3 * V[k + 1], *v = P + 3 * V[k + 2];
        for (u32 j = 0; j < 3; j++) e[t][0][j] = (double)u[j] - o[j], e[t][1][j] = (double)v[j] - o[j];
    }
#define PONTO(p, q) ((p)[0] * (q)[0] + (p)[1] * (q)[1] + (p)[2] * (q)[2])
#define VETOR(p, q, r) double r[3] = {(p)[1] * (q)[2] - (p)[2] * (q)[1], (p)[2] * (q)[0] - (p)[0] * (q)[2], (p)[0] * (q)[1] - (p)[1] * (q)[0]}
    const double *r1 = e[0][0], *r2 = e[0][1], base = raiz(PONTO(r1, r1));
    VETOR(r1, r2, n0);
    const double alto = raiz(PONTO(n0, n0)) / base;
    if (!(alto > 1e-6)) return 0;                                               /* ALTURA: só arredondamento de float32 */
    const double kk = PONTO(r1, r2) / (base * base);
    double p[3], q[3];
    for (u32 j = 0; j < 3; j++) p[j] = e[1][0][j] / base, q[j] = (e[1][1][j] - e[1][0][j] * kk) / alto;
    const double pp = PONTO(p, p), qq = PONTO(q, q), pq = PONTO(p, q);
    VETOR(p, q, n1);
    const double area = raiz(PONTO(n1, n1)), s1 = raiz((pp + qq + raiz((pp - qq) * (pp - qq) + 4 * pq * pq)) / 2), s2 = s1 > 0 ? area / s1 : 0;
    if (!(s1 < 1e30)) return 0;
    s[0] = s1, s[1] = s2;
    return 1;
}

/* O número que o mapa pinta. Menor que -1 = sem medida: escala nunca é negativa.
 * calor: o desvio de 1 que for maior em módulo, com sinal; no empate vale s1. área: s1 s2 - 1. forma: s1 / s2 - 1, que não existe no triângulo colapsado (COLAPSO de superficie.py). */
static double desvio(const float *rep, const float *pos, const u32 *f, u32 modo) {
    double s[2];
    if (!escalas(rep, pos, f[0], f[1], f[2], s)) return -2;
    if (modo == AREA) return s[0] * s[1] - 1;
    if (modo == FORMA) return s[1] < 1e-3 ? -2 : s[0] / s[1] - 1;
    return mod(s[0] - 1) >= mod(s[1] - 1) ? s[0] - 1 : s[1] - 1;
}

/* A rampa de deformacoes/prancha.py, aqui linear: até 25% para cada lado, ou de 0 a 50% só na metade quente para a forma. */
static u32 cor_do_mapa(double d, u32 modo) {
    static const double R[5][3] = {{25, 60, 200}, {120, 175, 240}, {240, 240, 235}, {245, 165, 90}, {200, 25, 20}};
    if (d < -1.5) return rgb(120, 120, 120);
    double x = modo == FORMA ? 2 + d / .25 : (d / .25 + 1) * 2;
    x = x < 0 ? 0 : x > 4 ? 4 : x;
    const int i = x >= 4 ? 3 : (int)x;
    const double f = x - i;
    return rgb(R[i][0] + (R[i + 1][0] - R[i][0]) * f, R[i][1] + (R[i + 1][1] - R[i][1]) * f, R[i][2] + (R[i + 1][2] - R[i][2]) * f);
}

#define F(x) wasm_f32x4_splat((float)(x))
#define MAIS wasm_f32x4_add
#define VEZES wasm_f32x4_mul
#define MISTURA(p, q, k) MAIS(p, VEZES(wasm_f32x4_sub(q, p), k))

/* Bilinear com a textura repetindo, em quatro pixels e canal a canal. Serve também para pixel fora do triângulo: o endereço volta sempre para dentro da textura.
 * Sem desvio por pixel, que na borda dos triângulos o processador erraria quase sempre. alfa: 0 se não interessa. -> RGBA com alfa cheio */
static inline v128_t bilinear(const Grupo *g, v128_t u, v128_t v, v128_t *alfa) {
    const v128_t meio = F(.5f), um = wasm_i32x4_const_splat(1), zero = wasm_i32x4_const_splat(0), w = wasm_i32x4_splat((int)g->larg), h = wasm_i32x4_splat((int)g->alt);
    const v128_t x = wasm_f32x4_sub(VEZES(wasm_f32x4_sub(u, wasm_f32x4_floor(u)), F(g->larg)), meio), y = wasm_f32x4_sub(VEZES(wasm_f32x4_sub(v, wasm_f32x4_floor(v)), F(g->alt)), meio);
    const v128_t fx = wasm_f32x4_floor(x), fy = wasm_f32x4_floor(y), s = wasm_f32x4_sub(x, fx), t = wasm_f32x4_sub(y, fy);
    v128_t i = wasm_i32x4_trunc_sat_f32x4(fx), j = wasm_i32x4_trunc_sat_f32x4(fy);
    i = wasm_i32x4_min(wasm_v128_bitselect(wasm_i32x4_sub(w, um), i, wasm_i32x4_lt(i, zero)), wasm_i32x4_sub(w, um));
    j = wasm_i32x4_min(wasm_v128_bitselect(wasm_i32x4_sub(h, um), j, wasm_i32x4_lt(j, zero)), wasm_i32x4_sub(h, um));
    const v128_t i1 = wasm_i32x4_add(i, um), j1 = wasm_i32x4_add(j, um), k = wasm_v128_andnot(i1, wasm_i32x4_eq(i1, w));
    const v128_t a = wasm_i32x4_mul(j, w), b = wasm_i32x4_mul(wasm_v128_andnot(j1, wasm_i32x4_eq(j1, h)), w), byte = wasm_i32x4_const_splat(255);
#define TEXEL(o, n) g->tex[wasm_i32x4_extract_lane(o, n)]
#define JUNTO(n, o) const v128_t o_##n = o, n = wasm_u32x4_make(TEXEL(o_##n, 0), TEXEL(o_##n, 1), TEXEL(o_##n, 2), TEXEL(o_##n, 3))
    JUNTO(p00, wasm_i32x4_add(a, i)); JUNTO(p01, wasm_i32x4_add(a, k)); JUNTO(p10, wasm_i32x4_add(b, i)); JUNTO(p11, wasm_i32x4_add(b, k));
    v128_t r = wasm_i32x4_const_splat((int)0xff000000u);
#define CANAL(p, n) wasm_f32x4_convert_i32x4(wasm_v128_and(wasm_u32x4_shr(p, n), byte))
#define MEDIA(n) MISTURA(MISTURA(CANAL(p00, n), CANAL(p01, n), s), MISTURA(CANAL(p10, n), CANAL(p11, n), s), t)
#define POE(n) r = wasm_v128_or(r, wasm_i32x4_shl(wasm_i32x4_trunc_sat_f32x4(MAIS(MEDIA(n), F(.5f))), n));
    POE(0) POE(8) POE(16)
    if (alfa) *alfa = MEDIA(24);
    return r;
}

/* Integral de um trem de faixas de largura h a cada P, centradas nos múltiplos de P. */
static inline v128_t faixas(v128_t x, v128_t P, v128_t h) {
    const v128_t y = wasm_f32x4_div(MAIS(x, VEZES(h, F(.5f))), P), n = wasm_f32x4_floor(y);
    return MAIS(VEZES(n, h), wasm_f32x4_pmin(VEZES(wasm_f32x4_sub(y, n), P), h));
}
static inline v128_t cobertura(v128_t x, float passo, float h) {
    const v128_t m = F(passo * .5f), P = F(LINHA_A_CADA), H = F(h);
    return wasm_f32x4_div(wasm_f32x4_sub(faixas(MAIS(x, m), P, H), faixas(wasm_f32x4_sub(x, m), P, H)), F(passo));
}
/* -1 a 1: a média da onda quadrada de período 2 casas no trecho que o pixel cobre */
static inline v128_t onda(v128_t x, float passo) {
    const v128_t m = F(passo * .5f), a = VEZES(wasm_f32x4_sub(x, m), F(.5f)), b = VEZES(MAIS(x, m), F(.5f));
    const v128_t t = wasm_f32x4_abs(wasm_f32x4_sub(wasm_f32x4_sub(a, wasm_f32x4_floor(a)), F(.5f))), v = wasm_f32x4_abs(wasm_f32x4_sub(wasm_f32x4_sub(b, wasm_f32x4_floor(b)), F(.5f)));
    return wasm_f32x4_div(VEZES(wasm_f32x4_sub(t, v), F(2)), F(passo));
}

/* O que a grade precisa de cada triângulo, em casas: quanto um pixel cobre em cada eixo e a largura da linha, que é fixa na tela. */
typedef struct { float cu, cv, pu, pv, hu, hv; } Casas;

static inline float curta(double x) { return (float)(x < 1e-4 ? 1e-4 : x > 1e4 ? 1e4 : x); }

/* Quadriculado neutro com linhas finas: laranja onde U é constante, azul onde V é constante. Tudo filtrado pela área do pixel,
 * então casa menor que o pixel vira o cinza médio em vez de cintilar. A conta só usa a UV e o tamanho na tela: em aresta de UV contínua os dois lados concordam. */
static inline v128_t quadricular(const Casas *k, v128_t u, v128_t v, v128_t luz) {
    const v128_t x = VEZES(u, F(k->cu)), y = VEZES(v, F(k->cv)), claro = MAIS(F(150), VEZES(F(-34), VEZES(onda(x, k->pu), onda(y, k->pv))));
    const v128_t lu = cobertura(x, k->pu, k->hu), lv = cobertura(y, k->pv, k->hv), tinta = MAIS(F(.35f), VEZES(luz, F(.65f)));
    const float U[3] = {255, 146, 38}, V[3] = {64, 150, 255};
    v128_t c[3];
    for (u32 i = 0; i < 3; i++) {
        c[i] = MISTURA(VEZES(claro, luz), VEZES(F(U[i]), tinta), lu);
        c[i] = MISTURA(c[i], VEZES(F(V[i]), tinta), lv);
        c[i] = wasm_i32x4_trunc_sat_f32x4(MAIS(wasm_f32x4_pmin(wasm_f32x4_pmax(c[i], F(0)), F(255)), F(.5f)));
    }
    return wasm_v128_or(wasm_v128_or(c[0], wasm_i32x4_shl(c[1], 8)), wasm_v128_or(wasm_i32x4_shl(c[2], 16), wasm_i32x4_splat((int)0xff000000u)));
}

static void projetar(const Quadro *Q, double *para) {
    const double e = Q->px * Q->fino, *m = Q->m;
    /* Direita é a linha 0 e baixo é a linha 1. Para a câmera = baixo x direita: com a câmera em -Y dá -Y, como o z de cor.py. */
    double z[3] = {m[5] * m[2] - m[6] * m[1], m[6] * m[0] - m[4] * m[2], m[4] * m[1] - m[5] * m[0]};
    const double t = raiz(z[0] * z[0] + z[1] * z[1] + z[2] * z[2]);
    for (u32 k = 0; k < 3; k++) para[k] = z[k] /= t;
    for (u32 i = 0; i < Q->n; i++) {
        const float *p = Q->pos + 3 * i;
        float *o = Q->tela + 3 * i;
        if (Q->fora[i]) { o[0] = o[1] = o[2] = 0; continue; }
        o[0] = (float)((p[0] * m[0] + p[1] * m[1] + p[2] * m[2] + m[3]) * e);
        o[1] = (float)((p[0] * m[4] + p[1] * m[5] + p[2] * m[6] + m[7]) * e);
        o[2] = (float)(p[0] * z[0] + p[1] * z[1] + p[2] * z[2]);
    }
}

static inline double menor(double a, double b) { return a < b ? a : b; }
static inline double maior(double a, double b) { return a > b ? a : b; }

/* Um triângulo de frente para a câmera, pronto para varrer. */
typedef struct { const float *A; double ymin, ymax, xmin, xmax, D, ux, uy, vx, vy; float dx1, dx2, dz1, dz2, du1, dv1, du2, dv2; const float *ta; } Tri;

static inline int armar(const Quadro *Q, const u32 *f, double y0, double y1, Tri *t) {
    const float *A = Q->tela + 3 * f[0], *B = Q->tela + 3 * f[1], *C = Q->tela + 3 * f[2];
    t->ymin = menor(A[1], menor(B[1], C[1])), t->ymax = maior(A[1], maior(B[1], C[1]));
    if (t->ymax < y0 || t->ymin > y1) return 0;
    if (Q->fora[f[0]] | Q->fora[f[1]] | Q->fora[f[2]]) return 0;
    t->ux = (double)B[0] - A[0], t->uy = (double)B[1] - A[1], t->vx = (double)C[0] - A[0], t->vy = (double)C[1] - A[1];
    t->D = t->ux * t->vy - t->vx * t->uy;
    if (!(t->D < -1e-6)) return 0;                                              /* y para baixo: de frente é sentido horário */
    t->xmin = menor(A[0], menor(B[0], C[0])), t->xmax = maior(A[0], maior(B[0], C[0]));
    t->A = A, t->dx1 = (float)(t->vy / t->D), t->dx2 = (float)(-t->uy / t->D);
    t->dz1 = B[2] - A[2], t->dz2 = C[2] - A[2];
    const float *ta = t->ta = Q->uv + 2 * f[0], *tb = Q->uv + 2 * f[1], *tc = Q->uv + 2 * f[2];
    t->du1 = tb[0] - ta[0], t->dv1 = tb[1] - ta[1], t->du2 = tc[0] - ta[0], t->dv2 = tc[1] - ta[1];
    return 1;
}

/* Quatro pixels a partir de x, na linha de base (r1, r2). -> bits dos que estão no triângulo, até `fim`, e não atrás de `prof` */
static inline u32 cobre(const Tri *t, int x, int fim, float r1, float r2, v128_t prof, v128_t *b1, v128_t *b2, v128_t *z) {
    const v128_t xs = wasm_i32x4_add(wasm_i32x4_splat(x), wasm_i32x4_const(0, 1, 2, 3)), fx = wasm_f32x4_sub(MAIS(wasm_f32x4_convert_i32x4(xs), F(.5f)), F(t->A[0])), zero = F(0);
    *b1 = MAIS(VEZES(fx, F(t->dx1)), F(r1)), *b2 = MAIS(VEZES(fx, F(t->dx2)), F(r2));
    *z = MAIS(F(t->A[2]), MAIS(VEZES(*b1, F(t->dz1)), VEZES(*b2, F(t->dz2))));
    v128_t m = wasm_v128_and(wasm_f32x4_ge(*b1, zero), wasm_f32x4_ge(*b2, zero));
    m = wasm_v128_and(m, wasm_v128_and(wasm_f32x4_le(MAIS(*b1, *b2), F(1)), wasm_i32x4_le(xs, wasm_i32x4_splat(fim))));
    return wasm_i32x4_bitmask(wasm_v128_and(m, wasm_f32x4_ge(*z, prof)));
}
#define UV_DE(t, k, b1, b2) MAIS(F((t)->ta[k]), MAIS(VEZES(b1, F((k) ? (t)->dv1 : (t)->du1)), VEZES(b2, F((k) ? (t)->dv2 : (t)->du2))))
#define BASE(t, y, r1, r2) const double fy = (y) + .5 - (t)->A[1]; const v128_t rr = wasm_f64x2_div(wasm_f64x2_mul(wasm_f64x2_make(-(t)->vx, (t)->ux), wasm_f64x2_splat(fy)), wasm_f64x2_splat((t)->D)); const float r1 = (float)wasm_f64x2_extract_lane(rr, 0), r2 = (float)wasm_f64x2_extract_lane(rr, 1)

/* Claridade por vértice, pela normal média das faces em volta. Por face, a mesma casa mudaria de tom em cada aresta e a grade pareceria quebrada. */
static void clarear(const Quadro *Q, const double *para) {
    float *N = Q->luz;
    for (u32 i = 0; i < Q->n; i++) wasm_v128_store(N + 4 * i, wasm_f32x4_const_splat(0));
    for (u32 ig = 0; ig < Q->ngrupos; ig++) {
        const Grupo *g = Q->grupos + ig;
        if (!g->visivel) continue;
        const u32 *f = Q->faces + 3 * g->inicio;
        for (u32 t = 0; t < g->n; t++, f += 3) {
            if (Q->fora[f[0]] | Q->fora[f[1]] | Q->fora[f[2]]) continue;
            const float *a = Q->pos + 3 * f[0], *b = Q->pos + 3 * f[1], *c = Q->pos + 3 * f[2];
            const float p[3] = {b[0] - a[0], b[1] - a[1], b[2] - a[2]}, q[3] = {c[0] - a[0], c[1] - a[1], c[2] - a[2]};
            const v128_t n = wasm_f32x4_make(p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0], 0);
            for (u32 k = 0; k < 3; k++) { float *o = N + 4 * Q->solda[f[k]]; wasm_v128_store(o, MAIS(wasm_v128_load(o), n)); }
        }
    }
    for (u32 i = 0; i < Q->n; i++) {
        float *o = N + 4 * i;
        const double t = raiz(PONTO(o, o)), d = t > 0 ? PONTO(o, para) / t : 1;
        o[3] = (float)(.34 + .66 * (d > 0 ? d : 0));                            /* a de frente é a clara; a silhueta escurece e segura o volume */
    }
}

static inline v128_t mascara(u32 b) {
    return wasm_i32x4_ne(wasm_v128_and(wasm_i32x4_splat((int)b), wasm_i32x4_const(1, 2, 4, 8)), wasm_i32x4_const_splat(0));
}

static inline u32 recortar(v128_t alfa, u32 quais) {
    return quais & ~wasm_i32x4_bitmask(wasm_f32x4_lt(alfa, F(.3f * 255)));
}

/* Separa uma vez por quadro as faces que aparecem, e mede a figura. -> quantas */
static u32 listar(const Quadro *Q, int *cx) {
    const int larg = (int)(Q->px * Q->fino);
    u32 n = 0;
    cx[0] = cx[1] = larg, cx[2] = cx[3] = 0;
    for (u32 ig = 0; ig < Q->ngrupos; ig++) {
        const Grupo *g = Q->grupos + ig;
        if (!g->visivel || (Q->modo == TEXTURA && !g->tex)) continue;            /* sem textura: não tapa nem pinta */
        const u32 *f = Q->faces + 3 * g->inicio;
        for (u32 it = 0; it < g->n; it++, f += 3) {
            Tri t;
            if (!armar(Q, f, .5, larg - .5, &t) || t.xmax < .5 || t.xmin > larg - .5) continue;
            const int x0 = (int)__builtin_ceil(maior(t.xmin - .5, 0)), x1 = (int)__builtin_floor(menor(t.xmax - .5, larg - 1));
            const int l0 = (int)__builtin_ceil(maior(t.ymin - .5, 0)), l1 = (int)__builtin_floor(menor(t.ymax - .5, larg - 1));
            if (x0 > x1 || l0 > l1) continue;
            Q->lista[n++] = (Vez){ig, g->inicio + it, l0, l1};
            cx[0] = x0 < cx[0] ? x0 : cx[0], cx[1] = l0 < cx[1] ? l0 : cx[1], cx[2] = x1 >= cx[2] ? x1 + 1 : cx[2], cx[3] = l1 >= cx[3] ? l1 + 1 : cx[3];
        }
    }
    return n;
}

static void faixa(const Quadro *Q, const double *para, u32 *cores, u32 nl, int y0, int y1) {
    const int larg = (int)(Q->px * Q->fino);
    for (const Vez *z = Q->lista, *ultima = z + nl; z < ultima; z++) {
        if (z->l1 < y0 || z->l0 >= y1) continue;
        const Grupo *g = Q->grupos + z->grupo;
        const u32 *f = Q->faces + 3 * z->face;
        const int recorta = g->tex && g->corte && Q->modo != MALHA, le = recorta || Q->modo == TEXTURA;
        Tri T, *t = &T;
        armar(Q, f, -1e300, 1e300, t);
        const int x0 = (int)__builtin_ceil(maior(t->xmin - .5, 0)), x1 = (int)__builtin_floor(menor(t->xmax - .5, larg - 1));
        const int l0 = z->l0 > y0 ? z->l0 : y0, l1 = z->l1 < y1 ? z->l1 : y1 - 1;
        double luz = 1, h0 = 0, h1 = 0, h2 = 0, traco = 0;
        u32 chapa = 0, linha = 0;
        if (Q->modo >= CALOR) chapa = cor_do_mapa(desvio(Q->rep, Q->medida, f, Q->modo), Q->modo);
        else if (Q->modo == MALHA) {
            const float *a = Q->pos + 3 * f[0], *b = Q->pos + 3 * f[1], *c = Q->pos + 3 * f[2];
            const double p[3] = {(double)b[0] - a[0], (double)b[1] - a[1], (double)b[2] - a[2]}, q[3] = {(double)c[0] - a[0], (double)c[1] - a[1], (double)c[2] - a[2]};
            VETOR(p, q, n);
            const double s = raiz(PONTO(n, n));
            luz = .5 + .5 * (s > 0 ? mod(PONTO(n, para)) / s : 1);
        }
        Casas K = {g->cu, g->cv, 0, 0, 0, 0};
        float c0 = 0, c1 = 0, c2 = 0;
        if (Q->modo == GRADE) {
            const float *N = Q->luz;
            c0 = N[4 * Q->solda[f[0]] + 3], c1 = N[4 * Q->solda[f[1]] + 3] - c0, c2 = N[4 * Q->solda[f[2]] + 3] - c0;
            traco = maior(TRACO * Q->px, 1.2) * Q->fino;
            const double ey1 = -t->vx / t->D, ey2 = t->ux / t->D;
            const double ux = g->cu * (t->dx1 * t->du1 + t->dx2 * t->du2), uy = g->cu * (ey1 * t->du1 + ey2 * t->du2), vx = g->cv * (t->dx1 * t->dv1 + t->dx2 * t->dv2), vy = g->cv * (ey1 * t->dv1 + ey2 * t->dv2);
            K.pu = curta(mod(ux) + mod(uy)), K.pv = curta(mod(vx) + mod(vy));
            K.hu = curta(menor(traco * raiz(ux * ux + uy * uy), .2)), K.hv = curta(menor(traco * raiz(vx * vx + vy * vy), .2));      /* nunca mais que um quinto da casa */
        }
        if (Q->modo == MALHA) {
            /* Distância à aresta = coordenada baricêntrica x altura. Em triângulo miúdo o traço afina, para a malha densa não virar mancha. */
            const double wx = t->vx - t->ux, wy = t->vy - t->uy, d = -t->D;
            h0 = d / raiz(wx * wx + wy * wy), h1 = d / raiz(t->vx * t->vx + t->vy * t->vy), h2 = d / raiz(t->ux * t->ux + t->uy * t->uy);
            traco = menor(.7 * Q->fino, .12 * menor(h0, menor(h1, h2)));
            chapa = rgb(38 * luz, 50 * luz, 60 * luz), linha = rgb(60 + 80 * luz, 120 + 120 * luz, 120 + 115 * luz);
        }
        /* Só diz onde a linha começa e acaba, com folga: pode ser inverso multiplicado. */
        const double s[3] = {t->dx1, t->dx2, -(double)t->dx1 - t->dx2}, is[3] = {s[0] ? 1 / s[0] : 0, s[1] ? 1 / s[1] : 0, s[2] ? 1 / s[2] : 0};
        for (int y = l0; y <= l1; y++) {
            BASE(t, y, r1, r2);
            u32 *cor = cores + (y - y0) * larg;
            float *prof = Q->prof + (y - y0) * larg;
            /* Trecho da linha dentro das três arestas, com folga de um décimo de pixel, mil vezes o erro de float32; quem decide é `cobre`. */
            double e = x0, d = x1;
            const double r[3] = {r1, r2, 1 - (double)r1 - r2};
            for (u32 k = 0; k < 3; k++) {
                if (s[k] > 0) e = maior(e, t->A[0] - .5 - r[k] * is[k] - .1);
                else if (s[k] < 0) d = menor(d, t->A[0] - .5 - r[k] * is[k] + .1);
            }
            for (int x = (int)__builtin_ceil(menor(e, larg)), fim = d < 0 ? -1 : (int)d; x <= fim; x += 4) {      /* pode ler e devolver iguais até 3 vizinhos: há sobra no fim dos buffers */
                v128_t b1, b2, z, alfa, novo;
                const v128_t antes = wasm_v128_load(prof + x);
                u32 quais = cobre(t, x, fim, r1, r2, antes, &b1, &b2, &z);
                if (!quais) continue;
                novo = wasm_i32x4_splat((int)chapa);
                if (le || Q->modo == GRADE) {
                    const v128_t u = UV_DE(t, 0, b1, b2), v = UV_DE(t, 1, b1, b2);
                    if (le) {
                        const v128_t c = bilinear(g, u, v, recorta ? &alfa : 0);
                        if (recorta && !(quais = recortar(alfa, quais))) continue;
                        if (Q->modo == TEXTURA) novo = c;
                    }
                    if (Q->modo == GRADE) novo = quadricular(&K, u, v, MAIS(F(c0), MAIS(VEZES(b1, F(c1)), VEZES(b2, F(c2)))));
                } else if (Q->modo == MALHA) {
                    const v128_t b0 = wasm_f32x4_sub(wasm_f32x4_sub(F(1), b1), b2), perto = wasm_f32x4_pmin(VEZES(b0, F(h0)), wasm_f32x4_pmin(VEZES(b1, F(h1)), VEZES(b2, F(h2))));
                    novo = wasm_v128_bitselect(wasm_i32x4_splat((int)linha), novo, wasm_f32x4_lt(perto, F(traco)));
                }
                const v128_t m = mascara(quais);
                wasm_v128_store(prof + x, wasm_v128_bitselect(z, antes, m));
                wasm_v128_store(cor + x, wasm_v128_bitselect(novo, wasm_v128_load(cor + x), m));
            }
        }
    }
}

static inline void limpar(u32 *p, int n, v128_t v) {
    int i = 0;
    for (; i + 4 <= n; i += 4) wasm_v128_store(p + i, v);
    for (; i < n; i++) p[i] = wasm_u32x4_extract_lane(v, 0);
}

/* Escreve em `saida` só onde a figura está ou estava. -> 0 se nada apareceu */
FORA u32 desenhar(Quadro *Q) {
    const int fino = (int)Q->fino, px = (int)Q->px, larg = px * fino;
    double para[3];
    int cx[4];
    projetar(Q, para);
    if (Q->modo == GRADE) clarear(Q, para);
    const u32 nl = listar(Q, cx);
    for (int y = Q->antes[1]; y < Q->antes[3]; y++) limpar(Q->saida + y * px + Q->antes[0], Q->antes[2] - Q->antes[0], wasm_i32x4_const_splat(0));
    if (!nl) { for (u32 k = 0; k < 4; k++) Q->agora[k] = 0; return 0; }
    const int a0 = Q->agora[0] = cx[0] / fino, b0 = Q->agora[1] = cx[1] / fino, a1 = Q->agora[2] = (cx[2] + fino - 1) / fino, b1 = Q->agora[3] = (cx[3] + fino - 1) / fino;
    const int x0 = a0 * fino, n = (a1 - a0) * fino;
    for (int y0 = b0 * fino; y0 < b1 * fino; y0 += FAIXA) {
        const int y1 = y0 + FAIXA < b1 * fino ? y0 + FAIXA : b1 * fino;
        u32 *s = Q->saida + (y0 / fino) * px, *cor = fino == 1 ? s : Q->cor;
        for (int y = 0; y < y1 - y0; y++) {
            limpar(cor + y * larg + x0, n, wasm_i32x4_const_splat(0));
            limpar((u32 *)Q->prof + y * larg + x0, n, wasm_f32x4_const_splat(-__builtin_inff()));
        }
        faixa(Q, para, cor, nl, y0, y1);
        if (fino == 1) continue;                                                /* tocando: a faixa já é a imagem */
        for (int y = 0; y < y1 - y0; y += FINO, s += px) {
            const u32 *a = Q->cor + y * larg + x0, *b = a + larg;
            for (int x = a0; x < a1; x++, a += FINO, b += FINO) {
                const u32 c[4] = {a[0], a[1], b[0], b[1]};
                if (!(c[0] | c[1] | c[2] | c[3])) { s[x] = 0; continue; }
                u32 r = 0, g = 0, az = 0, k = 0;
                for (u32 i = 0; i < 4; i++) if (c[i]) r += c[i] & 255, g += c[i] >> 8 & 255, az += c[i] >> 16 & 255, k++;
                s[x] = (r + k / 2) / k | (g + k / 2) / k << 8 | (az + k / 2) / k << 16 | (k * 255 + 2) / 4 << 24;
            }
        }
    }
    return nl;
}

/* O menor alfa de uma textura: de 77 para cima o recorte em 0,3 nunca tira nada, e nem precisa ser lido. */
FORA u32 menor_alfa(const u32 *t, u32 n) {
    u32 m = 255;
    for (u32 i = 0; i < n; i++) if (t[i] >> 24 < m) m = t[i] >> 24;
    return m;
}

typedef struct { u32 grupo, triangulo, medida, nada; double s[2]; } Achado;

/* A face que `desenhar` deixou à frente na amostra fina (x, y), com a mesma conta de cobertura, profundidade e recorte. -> 0 no vazio */
FORA u32 pegar(const Quadro *Q, int x, int y, Achado *r) {
    double para[3];
    float prof = -__builtin_inff();
    u32 achou = 0;
    const u32 *face = 0;
    projetar(Q, para);
    for (u32 ig = 0; ig < Q->ngrupos; ig++) {
        const Grupo *g = Q->grupos + ig;
        if (!g->visivel || (Q->modo == TEXTURA && !g->tex)) continue;
        const u32 *f = Q->faces + 3 * g->inicio;
        Tri T, *t = &T;
        for (u32 it = 0; it < g->n; it++, f += 3) {
            if (!armar(Q, f, y + .5, y + .5, t) || t->xmax < x + .5 || t->xmin > x + .5) continue;
            BASE(t, y, r1, r2);
            v128_t b1, b2, z, alfa;
            if (!cobre(t, x, x, r1, r2, F(prof), &b1, &b2, &z)) continue;
            if (g->tex && g->corte && Q->modo != MALHA) {
                bilinear(g, UV_DE(t, 0, b1, b2), UV_DE(t, 1, b1, b2), &alfa);
                if (!recortar(alfa, 1)) continue;
            }
            prof = wasm_f32x4_extract_lane(z, 0), face = f, r->grupo = ig, r->triangulo = it, achou = 1;
        }
    }
    if (achou) r->medida = escalas(Q->rep, Q->medida, face[0], face[1], face[2], r->s);
    return achou;
}

/* As escalas de uma face em cada quadro amostrado, posando só os três cantos. centros: saída de `centrar` por quadro. -> s (quadros, 2), com -1 onde não há medida ou a peça saiu de cena */
FORA void seguir(u32 nq, u32 ossos, const float *rep, const u16 *osso, const float *peso, const float *mat, const u32 *f, const double *centros, double limite, double *s) {
    float r[9], w[12], p[9];
    u16 o[12];
    for (u32 k = 0; k < 3; k++) {
        for (u32 j = 0; j < 3; j++) r[3 * k + j] = rep[3 * f[k] + j];
        for (u32 j = 0; j < 4; j++) o[4 * k + j] = osso[4 * f[k] + j], w[4 * k + j] = peso[4 * f[k] + j];
    }
    for (u32 q = 0; q < nq; q++, mat += 12 * ossos, centros += 3, s += 2) {
        posar(3, r, o, w, mat, p);
        if (longe(p, centros, limite) | longe(p + 3, centros, limite) | longe(p + 6, centros, limite) || !escalas(r, p, 0, 1, 2, s)) s[0] = s[1] = -1;
    }
}

/* Média de blocos 2x2, como cor._reduz: a sobra ímpar fica de fora. */
FORA void reduzir(const u32 *de, u32 larg, u32 alt, u32 *para) {
    for (u32 y = 0; y + 1 < alt; y += 2)
        for (u32 x = 0; x + 1 < larg; x += 2) {
            const u32 *a = de + y * larg + x, *b = a + larg, c[4] = {a[0], a[1], b[0], b[1]};
            u32 r = 0;
            for (u32 k = 0; k < 32; k += 8) r |= (((c[0] >> k & 255) + (c[1] >> k & 255) + (c[2] >> k & 255) + (c[3] >> k & 255) + 2) / 4) << k;
            *para++ = r;
        }
}
