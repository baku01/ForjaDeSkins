//! Partes pesadas da pintura: ruído fractal 3D e rasterização de atributos na UV.
use rayon::prelude::*;

pub fn sorteio(i: [i64; 3], sem: i64) -> f64 {
    let m = 0xffff_ffffi64;
    let n = i[0].wrapping_mul(374761393).wrapping_add(i[1].wrapping_mul(668265263)).wrapping_add(i[2].wrapping_mul(2147483647))
        .wrapping_add(sem.wrapping_mul(1274126177)) & m;
    let n = (n ^ (n >> 13)).wrapping_mul(1274126177) & m;
    ((n ^ (n >> 16)) & 0xffffff) as f64 / 0xffffff as f64
}

/// p: N*3 -> N valores 0..1. `cristas` = 1-|2v-1| (veias).
pub fn ruido(p: &[f32], escala: f64, oitavas: usize, semente: i64, cristas: bool) -> Vec<f32> {
    p.par_chunks(3).map(|q| {
        let mut q: [f64; 3] = std::array::from_fn(|k| q[k] as f64 * escala);
        let (mut r, mut amp, mut tot) = (0., 1., 0.);
        for o in 0..oitavas {
            let i = q.map(|x| x.floor() as i64);
            let f: [f64; 3] = std::array::from_fn(|k| { let f = q[k] - i[k] as f64; f * f * (3. - 2. * f) });
            let mut v = 0.;
            for c in 0..8usize {
                let d = [c & 1, c >> 1 & 1, c >> 2 & 1];
                let w: f64 = (0..3).map(|k| if d[k] == 1 { f[k] } else { 1. - f[k] }).product();
                v += w * sorteio(std::array::from_fn(|k| i[k] + d[k] as i64), semente + o as i64);
            }
            r += amp * if cristas { 1. - (2. * v - 1.).abs() } else { v };
            tot += amp;
            amp *= 0.5;
            q = q.map(|x| x * 2.03);
        }
        (r / tot) as f32
    }).collect()
}

/// uv: N*2, tri: T*3, a: N*k. -> (tam*tam*k valores, dono por pixel ou -1). O último triângulo vence.
pub fn rasterizar(uv: &[f32], tri: &[i32], a: &[f32], k: usize, tam: usize, borda: f64) -> (Vec<f32>, Vec<i32>) {
    let (mut img, mut dono) = (vec![0f32; tam * tam * k], vec![-1i32; tam * tam]);
    img.par_chunks_mut(tam * k).zip(dono.par_chunks_mut(tam)).enumerate().for_each(|(y, (li, ld))| {
        let y = y as f64;
        for (t, q) in tri.chunks_exact(3).enumerate() {
            let p: [[f64; 2]; 3] = std::array::from_fn(|i| std::array::from_fn(|c| uv[q[i] as usize * 2 + c] as f64 * tam as f64 - 0.5));
            let (lo, hi) = (p[0][1].min(p[1][1]).min(p[2][1]), p[0][1].max(p[1][1]).max(p[2][1]));
            if y < lo - borda - 1. || y > hi + borda + 1. { continue; }
            let d = (p[1][0] - p[0][0]) * (p[2][1] - p[0][1]) - (p[2][0] - p[0][0]) * (p[1][1] - p[0][1]);
            if d.abs() < 1e-9 { continue; }
            let e = -1e-3 - borda / d.abs().sqrt().max(4.);
            let x0 = (p[0][0].min(p[1][0]).min(p[2][0]) - borda).floor().max(0.) as usize;
            let x1 = ((p[0][0].max(p[1][0]).max(p[2][0]) + borda).ceil() + 1.).clamp(0., tam as f64) as usize;
            for x in x0..x1 {
                let xf = x as f64;
                let b = ((xf - p[0][0]) * (p[2][1] - p[0][1]) - (p[2][0] - p[0][0]) * (y - p[0][1])) / d;
                let c = ((p[1][0] - p[0][0]) * (y - p[0][1]) - (xf - p[0][0]) * (p[1][1] - p[0][1])) / d;
                let w = [1. - b - c, b, c];
                if w.iter().all(|w| *w >= e) {
                    ld[x] = t as i32;
                    for m in 0..k {
                        li[x * k + m] = (0..3).map(|i| w[i] * a[q[i] as usize * k + m] as f64).sum::<f64>() as f32;
                    }
                }
            }
        }
    });
    (img, dono)
}

/// Gaussiana separável; borda repetida. img: h*w*c.
pub fn desfocar(a: &[f32], w: usize, c: usize, s: f64) -> Vec<f32> {
    let n = (2.5 * s).ceil() as i64;
    let mut k: Vec<f32> = (-n..=n).map(|i| (-0.5 * (i as f64 / s).powi(2)).exp() as f32).collect();
    let t: f32 = k.iter().sum();
    k.iter_mut().for_each(|x| *x /= t);
    let h = a.len() / (w * c);
    let mut b = vec![0f32; a.len()];
    b.par_chunks_mut(w * c).enumerate().for_each(|(y, l)| for (i, q) in k.iter().enumerate() {
        let yy = (y as i64 + i as i64 - n).clamp(0, h as i64 - 1) as usize;
        l.iter_mut().zip(&a[yy * w * c..]).for_each(|(o, v)| *o += q * v);
    });
    let mut r = vec![0f32; a.len()];
    r.par_chunks_mut(w * c).zip(b.par_chunks(w * c)).for_each(|(o, l)| for x in 0..w { for (i, q) in k.iter().enumerate() {
        let xx = (x as i64 + i as i64 - n).clamp(0, w as i64 - 1) as usize;
        for m in 0..c { o[x * c + m] += q * l[xx * c + m]; }
    }});
    r
}
