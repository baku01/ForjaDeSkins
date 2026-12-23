//! Skinning linear em paralelo.
use rayon::prelude::*;

/// pos (N*3), ossos (N*4), pesos (N*4), m (F*J*16, por linhas) -> F*N*3.
pub fn deformar(pos: &[f32], ossos: &[i32], pesos: &[f32], m: &[f32], j: usize) -> Vec<f32> {
    let n = pos.len() / 3;
    let mut o = vec![0f32; m.len() / (j * 16) * n * 3];
    o.par_chunks_mut((n * 3).max(1)).zip(m.par_chunks(j * 16)).for_each(|(o, m)| {
        for i in 0..n {
            let p = &pos[i * 3..i * 3 + 3];
            for k in 0..4 {
                let w = pesos[i * 4 + k];
                if w > 0. {
                    let b = &m[ossos[i * 4 + k] as usize * 16..][..12];
                    for a in 0..3 {
                        o[i * 3 + a] += w * (b[a * 4] * p[0] + b[a * 4 + 1] * p[1] + b[a * 4 + 2] * p[2] + b[a * 4 + 3]);
                    }
                }
            }
        }
    });
    o
}
