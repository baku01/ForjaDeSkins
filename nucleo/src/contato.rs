//! Quanto cada ponto entrou num corpo dado por vértices e normais (já posados).
use rayon::prelude::*;
const CELULA: f32 = 0.04;

/// p: F*K*3, c e n: F*M*3. -> F*K*4: normal da superfície mais próxima (xyz) e profundidade em metros (0 = fora).
/// Ponto a mais de `alcance` de qualquer vértice conta como fora.
pub fn contato(p: &[f32], c: &[f32], n: &[f32], k: usize, m: usize, alcance: f32) -> Vec<f32> {
    let mut r = vec![0f32; p.len() / 3 * 4];
    if k == 0 || m == 0 { return r; }
    r.par_chunks_mut(k * 4).enumerate().for_each(|(f, r)| {
        let (p, c, n) = (&p[f * k * 3..][..k * 3], &c[f * m * 3..][..m * 3], &n[f * m * 3..][..m * 3]);
        // grade densa sobre o corpo: procura em anéis de células e para quando nenhum anel seguinte pode ser mais perto
        let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
        for y in c.chunks_exact(3) { for a in 0..3 { lo[a] = lo[a].min(y[a]); hi[a] = hi[a].max(y[a]); } }
        let lado = CELULA.max((0..3).map(|a| hi[a] - lo[a]).fold(0., f32::max) / 96.);
        let t: [i32; 3] = std::array::from_fn(|a| ((hi[a] - lo[a]) / lado) as i32 + 1);
        let cel = |y: &[f32]| -> [i32; 3] { std::array::from_fn(|a| ((y[a] - lo[a]) / lado).floor() as i32) };
        let id = |q: [i32; 3]| (q[0] + t[0] * (q[1] + t[1] * q[2])) as usize;
        let mut ini = vec![0u32; (t[0] * t[1] * t[2]) as usize + 1];
        for y in c.chunks_exact(3) { ini[id(cel(y)) + 1] += 1; }
        for i in 1..ini.len() { ini[i] += ini[i - 1]; }
        let (mut pos, mut quem) = (ini.clone(), vec![0u32; m]);
        for (i, y) in c.chunks_exact(3).enumerate() { let q = id(cel(y)); quem[pos[q] as usize] = i as u32; pos[q] += 1; }
        let aneis = (alcance / lado).ceil() as i32;
        // blocos do tamanho do alcance: ponto sem nenhum bloco ocupado em volta é descartado sem varrer os anéis
        let g: [i32; 3] = std::array::from_fn(|a| (t[a] - 1) / aneis + 1);
        let mut cheio = vec![false; (g[0] * g[1] * g[2]) as usize];
        for y in c.chunks_exact(3) { let q = cel(y); cheio[(q[0] / aneis + g[0] * (q[1] / aneis + g[1] * (q[2] / aneis))) as usize] = true; }
        for (x, r) in p.chunks_exact(3).zip(r.chunks_exact_mut(4)) {
            if (0..3).any(|a| !(x[a] >= lo[a] - alcance && x[a] <= hi[a] + alcance)) { continue; }
            let (o, mut d, mut j) = (cel(x), alcance * alcance, m);
            let faixa: [_; 3] = std::array::from_fn(|a| ((o[a] - aneis).max(0) / aneis)..=((o[a] + aneis).min(t[a] - 1).max(0) / aneis));
            if !faixa[2].clone().any(|z| faixa[1].clone().any(|y| faixa[0].clone().any(|x| cheio[(x + g[0] * (y + g[1] * z)) as usize]))) { continue; }
            for e in 0..=aneis {
                if e > 0 && d <= ((e - 1) as f32 * lado).powi(2) { break; }
                for z in (o[2] - e).max(0)..=(o[2] + e).min(t[2] - 1) { for y in (o[1] - e).max(0)..=(o[1] + e).min(t[1] - 1) {
                    let casca = (z - o[2]).abs() == e || (y - o[1]).abs() == e;
                    let mut u = o[0] - e;
                    while u <= o[0] + e {
                        if u >= 0 && u < t[0] {
                            let q = id([u, y, z]);
                            for &i in &quem[ini[q] as usize..ini[q + 1] as usize] {
                                let v = &c[i as usize * 3..][..3];
                                let w = (x[0] - v[0]).powi(2) + (x[1] - v[1]).powi(2) + (x[2] - v[2]).powi(2);
                                if w < d { d = w; j = i as usize; }
                            }
                        }
                        u += if casca || e == 0 { 1 } else { 2 * e };
                    }
                } }
            }
            if j < m {
                let (y, v) = (&c[j * 3..][..3], &n[j * 3..][..3]);
                let s = (x[0] - y[0]) * v[0] + (x[1] - y[1]) * v[1] + (x[2] - y[2]) * v[2];
                r[..3].copy_from_slice(v);
                r[3] = (-s).max(0.);
            }
        }
    });
    r
}

#[test]
fn dentro_e_fora() {
    let c = [0., 0., 1., 0., 0., -1.]; // topo e base de uma esfera de raio 1
    let r = contato(&[0., 0., 0.8, 0., 0., 1.2], &c, &c, 2, 2, 1.);
    assert!((r[3] - 0.2).abs() < 1e-6 && r[7] == 0.);
}

#[test]
fn grade_igual_a_forca_bruta() {
    let g = |i: usize, k: f32| ((i as f32 * k).sin() * 43758.547).fract();
    let c: Vec<f32> = (0..900).map(|i| g(i, 12.9898)).collect();
    let p: Vec<f32> = (0..300).map(|i| g(i, 78.233) * 1.2).collect();
    let n: Vec<f32> = (0..300).flat_map(|i| [i as f32, 0., 0.]).collect(); // a "normal" diz qual vértice foi achado
    let r = contato(&p, &c, &n, 100, 300, 0.5);
    for (x, q) in p.chunks_exact(3).zip(r.chunks_exact(4)) {
        let d = |y: &[f32]| (0..3).map(|a| (x[a] - y[a]).powi(2)).sum::<f32>();
        let menor = c.chunks_exact(3).map(d).fold(f32::MAX, f32::min);
        if menor < 0.25 { assert_eq!(d(&c[q[0] as usize * 3..][..3]), menor); }
    }
}
