//! Cadeias com massa (cabelo, tecido, tentáculos) seguindo uma pose-alvo.
//!
//! Aprendido na prática: a pose da animação manda, a física só atrasa e corrige; colisão é
//! resolvida dentro do passo; e giro rápido do corpo precisa levar a cadeia junto, senão
//! ela varre a frente do personagem.
use crate::Res;

type V = [f32; 3];
fn ad(a: V, b: V, k: f32) -> V { std::array::from_fn(|i| a[i] + b[i] * k) }
fn sub(a: V, b: V) -> V { ad(a, b, -1.) }
fn dot(a: V, b: V) -> f32 { a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
fn mix(a: V, b: V, u: f32) -> V { std::array::from_fn(|i| a[i] + (b[i] - a[i]) * u) }

pub struct Param {
    pub fps: f32,
    pub passos: usize,
    pub gravidade: V,
    pub elasticidade: f32, // folga do comprimento: 0.03 = 3 %
    pub ciclo: bool,
    pub aquecimento: usize, // quadros parados antes de clipe sem ciclo
    pub giro: f32,          // 0..1: quanto a cadeia acompanha o giro do corpo
}

/// alvo: F*P*3; `cadeias`: [início, fim) em P, raiz primeiro; mola e freio por ponto;
/// raio por ponto; capsulas: F*C*6 com raio por cápsula; eixo: F*4 (centro xyz, guinada rad).
#[allow(clippy::too_many_arguments)]
pub fn simular(alvo: &[f32], np: usize, cadeias: &[(usize, usize)], mola: &[f32], freio: &[f32], raio: &[f32],
               caps: &[f32], rc: &[f32], eixo: &[f32], vento: &[f32], q: &Param) -> Res<Vec<f32>> {
    let nf = alvo.len() / (np * 3);
    let nc = rc.len();
    if nf == 0 || mola.len() != np || freio.len() != np || raio.len() != np || caps.len() != nf * nc * 6
        || eixo.len() != nf * 4 || vento.len() != alvo.len() || cadeias.iter().any(|c| c.0 >= c.1 || c.1 > np) {
        return Err("tamanhos incompatíveis na simulação".into());
    }
    let at = |v: &[f32], i: usize| -> V { v[i * 3..i * 3 + 3].try_into().unwrap() };
    // ciclo: três voltas, guarda a última. Sem ciclo: assenta no primeiro quadro.
    let (seq, ini): (Vec<usize>, usize) = if q.ciclo && nf > 2 {
        ((0..3 * (nf - 1)).map(|i| i % (nf - 1)).chain([0]).collect(), 2 * (nf - 1))
    } else {
        (std::iter::repeat_n(0, q.aquecimento).chain(0..nf).collect(), q.aquecimento)
    };
    let mut p: Vec<V> = (0..np).map(|i| at(alvo, i)).collect();
    let mut v = vec![[0f32; 3]; np];
    let mut saida = vec![0f32; alvo.len()];
    let h = 1. / q.fps / q.passos as f32;
    let mut ant = seq[0];
    for (it, &f) in seq.iter().enumerate() {
        let g = { // diferença de guinada pelo caminho curto
            let d = eixo[f * 4 + 3] - eixo[ant * 4 + 3];
            d.sin().atan2(d.cos()) * q.giro / q.passos as f32
        };
        for s in 0..q.passos {
            let u = (s + 1) as f32 / q.passos as f32;
            let o = mix(eixo[ant * 4..][..3].try_into().unwrap(), eixo[f * 4..][..3].try_into().unwrap(), u);
            let (sn, cs) = g.sin_cos();
            let rot = |a: V| [cs * a[0] - sn * a[1], sn * a[0] + cs * a[1], a[2]];
            for &(a, b) in cadeias {
                for i in a..b {
                    let t = mix(at(alvo, ant * np + i), at(alvo, f * np + i), u);
                    if i == a { p[i] = t; v[i] = [0.; 3]; continue; }
                    let ve = mix(at(vento, ant * np + i), at(vento, f * np + i), u);
                    p[i] = ad(rot(sub(p[i], o)), o, 1.);
                    v[i] = rot(v[i]);
                    let antes = p[i];
                    let ac: V = std::array::from_fn(|k| mola[i] * (t[k] - p[i][k]) - freio[i] * v[i][k] + q.gravidade[k] + ve[k]);
                    v[i] = ad(v[i], ac, h);
                    p[i] = ad(p[i], v[i], h);
                    for _ in 0..3 {
                        let lt = dot(sub(t, mix(at(alvo, ant * np + i - 1), at(alvo, f * np + i - 1), u)), sub(t, mix(at(alvo, ant * np + i - 1), at(alvo, f * np + i - 1), u))).sqrt();
                        let d = sub(p[i], p[i - 1]);
                        let l = dot(d, d).sqrt().max(1e-6);
                        p[i] = ad(p[i - 1], d, l.clamp(lt * (1. - q.elasticidade), lt * (1. + q.elasticidade)) / l);
                        for c in 0..nc {
                            let e = |x: usize, k: usize| -> V { caps[(x * nc + c) * 6 + k..][..3].try_into().unwrap() };
                            let (a0, b0) = (mix(e(ant, 0), e(f, 0), u), mix(e(ant, 3), e(f, 3), u));
                            let ab = sub(b0, a0);
                            let k = (dot(sub(p[i], a0), ab) / dot(ab, ab).max(1e-9)).clamp(0., 1.);
                            let q0 = ad(a0, ab, k);
                            let d = sub(p[i], q0);
                            let l = dot(d, d).sqrt();
                            let r = rc[c] + raio[i];
                            // alvo já dentro da cápsula: respeita a distância do próprio alvo
                            let dt = sub(t, ad(a0, ab, (dot(sub(t, a0), ab) / dot(ab, ab).max(1e-9)).clamp(0., 1.)));
                            let r = r.min(dot(dt, dt).sqrt().max(rc[c] * 0.5));
                            if l < r && l > 1e-6 { p[i] = ad(q0, d, r / l); }
                        }
                    }
                    v[i] = std::array::from_fn(|k| ((p[i][k] - antes[k]) / h).clamp(-12., 12.));
                }
            }
        }
        ant = f;
        if it >= ini {
            p.iter().enumerate().for_each(|(i, x)| saida[((it - ini) * np + i) * 3..][..3].copy_from_slice(x));
        }
    }
    if q.ciclo && nf > 2 {
        // fecha o ciclo espalhando a diferença residual
        for i in 0..np * 3 {
            let d = saida[i] - saida[(nf - 1) * np * 3 + i];
            for f in 0..nf { saida[f * np * 3 + i] += d * (f as f32 / (nf - 1) as f32 - 0.5); }
        }
    }
    Ok(saida)
}
