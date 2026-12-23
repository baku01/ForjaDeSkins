//! Textura (TEX) com BC1, BC3 e BGRA8, codificadas em paralelo.
use crate::{leitor::Leitor, Res};
use rayon::prelude::*;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Formato { Bc1, Bc3, Bgra }

pub struct Cab { pub w: usize, pub h: usize, pub cod: u8, pub desc: [u8; 2], pub mips: bool }

pub fn cabecalho(d: &[u8]) -> Res<Cab> {
    let mut r = Leitor::novo(d);
    if r.bytes(4)? != b"TEX\0" {
        return Err("não é TEX".into());
    }
    let (w, h) = (r.u16()? as usize, r.u16()? as usize);
    let (a, cod, c, m) = (r.u8()?, r.u8()?, r.u8()?, r.u8()?);
    Ok(Cab { w, h, cod, desc: [a, c], mips: m & 1 != 0 })
}
pub fn formato(cod: u8) -> Res<Formato> {
    match cod {
        10 | 11 => Ok(Formato::Bc1),
        12 => Ok(Formato::Bc3),
        20 => Ok(Formato::Bgra),
        x => Err(format!("formato de TEX {x} não suportado")),
    }
}
fn bytes(f: Formato, w: usize, h: usize) -> usize {
    match f {
        Formato::Bgra => w * h * 4,
        _ => w.div_ceil(4) * h.div_ceil(4) * if f == Formato::Bc1 { 8 } else { 16 },
    }
}

fn p565(c: [f32; 3]) -> u16 {
    let q = |x: f32, m: f32| (x.clamp(0., 255.) * m / 255.).round() as u16;
    q(c[0], 31.) << 11 | q(c[1], 63.) << 5 | q(c[2], 31.)
}
fn d565(v: u16) -> [f32; 3] {
    let (r, g, b) = (v >> 11 & 31, v >> 5 & 63, v & 31);
    [(r << 3 | r >> 2) as f32, (g << 2 | g >> 4) as f32, (b << 3 | b >> 2) as f32]
}
fn paleta(a: u16, b: u16, quatro: bool) -> [[f32; 3]; 4] {
    let (x, y) = (d565(a), d565(b));
    let m = |p: f32, q: f32| std::array::from_fn(|k| x[k] * p + y[k] * q);
    if quatro { [x, y, m(2. / 3., 1. / 3.), m(1. / 3., 2. / 3.)] } else { [x, y, m(0.5, 0.5), [0.; 3]] }
}
fn escolher(px: &[[f32; 4]; 16], p: &[[f32; 3]; 4]) -> ([u8; 16], f32) {
    let (mut idx, mut e) = ([0; 16], 0.);
    for (i, x) in px.iter().enumerate() {
        let mut m = f32::MAX;
        for (k, c) in p.iter().enumerate() {
            let d = (0..3).map(|q| (x[q] - c[q]).powi(2)).sum::<f32>();
            if d < m { m = d; idx[i] = k as u8; }
        }
        e += m;
    }
    (idx, e)
}
/// PCA para os extremos + mínimos quadrados nos índices escolhidos.
fn cor(px: &[[f32; 4]; 16]) -> [u8; 8] {
    let m: [f32; 3] = std::array::from_fn(|k| px.iter().map(|x| x[k]).sum::<f32>() / 16.);
    let mut c = [[0f32; 3]; 3];
    for x in px { for i in 0..3 { for j in 0..3 { c[i][j] += (x[i] - m[i]) * (x[j] - m[j]); } } }
    let mut v = [0.577f32; 3];
    for _ in 0..8 {
        let w: [f32; 3] = std::array::from_fn(|i| (0..3).map(|j| c[i][j] * v[j]).sum());
        let n = w.iter().map(|x| x * x).sum::<f32>().sqrt();
        if n < 1e-6 { break; }
        v = w.map(|x| x / n);
    }
    let (mut t0, mut t1) = (f32::MAX, f32::MIN);
    for x in px {
        let t = (0..3).map(|k| (x[k] - m[k]) * v[k]).sum::<f32>();
        t0 = t0.min(t);
        t1 = t1.max(t);
    }
    let (mut a, mut b) = (p565(std::array::from_fn(|k| m[k] + v[k] * t1)), p565(std::array::from_fn(|k| m[k] + v[k] * t0)));
    let (mut idx, mut erro) = escolher(px, &paleta(a, b, true));
    for _ in 0..3 {
        let (mut aa, mut bb, mut ab, mut ax, mut bx) = (0., 0., 0., [0f32; 3], [0f32; 3]);
        for (x, i) in px.iter().zip(idx) {
            let p = [1., 0., 2. / 3., 1. / 3.][i as usize];
            let q = 1. - p;
            aa += p * p; bb += q * q; ab += p * q;
            for k in 0..3 { ax[k] += p * x[k]; bx[k] += q * x[k]; }
        }
        let det: f32 = aa * bb - ab * ab;
        if det.abs() < 1e-6 { break; }
        let na = p565(std::array::from_fn(|k| (ax[k] * bb - bx[k] * ab) / det));
        let nb = p565(std::array::from_fn(|k| (bx[k] * aa - ax[k] * ab) / det));
        let (ni, ne) = escolher(px, &paleta(na, nb, true));
        if ne >= erro { break; }
        (a, b, idx, erro) = (na, nb, ni, ne);
    }
    if a < b { // a > b é o modo de quatro cores, sem alfa
        std::mem::swap(&mut a, &mut b);
        idx = idx.map(|i| i ^ 1);
    } else if a == b { idx = [0; 16]; }
    let bits = idx.iter().enumerate().fold(0u32, |s, (i, x)| s | (*x as u32) << (2 * i));
    let mut o = [0; 8];
    o[..2].copy_from_slice(&a.to_le_bytes());
    o[2..4].copy_from_slice(&b.to_le_bytes());
    o[4..].copy_from_slice(&bits.to_le_bytes());
    o
}
fn alfas(a: f32, b: f32) -> [f32; 8] {
    std::array::from_fn(|i| match i {
        0 => a,
        1 => b,
        i if a > b => ((8 - i) as f32 * a + (i - 1) as f32 * b) / 7.,
        6 => 0.,
        7 => 255.,
        i => ((6 - i) as f32 * a + (i - 1) as f32 * b) / 5.,
    })
}
fn alfa(px: &[[f32; 4]; 16]) -> [u8; 8] {
    let (hi, lo) = px.iter().fold((0f32, 255f32), |m, x| (m.0.max(x[3].round()), m.1.min(x[3].round())));
    let mut v = hi as u64 | (lo as u64) << 8;
    if hi > lo {
        let p = alfas(hi, lo);
        for (i, x) in px.iter().enumerate() {
            let k = (0..8).min_by(|a, b| (p[*a] - x[3]).abs().total_cmp(&(p[*b] - x[3]).abs())).unwrap();
            v |= (k as u64) << (16 + 3 * i);
        }
    }
    v.to_le_bytes()
}

/// RGBA f32 (0–255) -> bytes de um nível.
fn nivel(img: &[f32], w: usize, h: usize, f: Formato) -> Vec<u8> {
    if f == Formato::Bgra {
        return img.chunks_exact(4).flat_map(|p| [p[2], p[1], p[0], p[3]].map(|x| x.round().clamp(0., 255.) as u8)).collect();
    }
    (0..h.div_ceil(4)).into_par_iter().flat_map_iter(|by| {
        (0..w.div_ceil(4)).flat_map(move |bx| {
            let px = std::array::from_fn(|i| {
                let (x, y) = ((bx * 4 + i % 4).min(w - 1), (by * 4 + i / 4).min(h - 1));
                img[(y * w + x) * 4..][..4].try_into().unwrap()
            });
            let mut o = if f == Formato::Bc3 { alfa(&px).to_vec() } else { vec![] };
            o.extend(cor(&px));
            o
        })
    }).collect()
}

/// Regrava com o cabeçalho do `modelo` (formato, flags e mipmaps iguais ao original).
pub fn gravar(rgba: &[u8], w: usize, h: usize, modelo: &[u8]) -> Res<Vec<u8>> {
    let c = cabecalho(modelo)?;
    let f = formato(c.cod)?;
    if rgba.len() != w * h * 4 || w % 4 != 0 || h % 4 != 0 {
        return Err("imagem precisa ser RGBA com lados múltiplos de 4".into());
    }
    let mut b = modelo[..12].to_vec();
    b[4..6].copy_from_slice(&(w as u16).to_le_bytes());
    b[6..8].copy_from_slice(&(h as u16).to_le_bytes());
    let (mut img, mut w, mut h): (Vec<f32>, _, _) = (rgba.iter().map(|x| *x as f32).collect(), w, h);
    let mut niveis = vec![nivel(&img, w, h, f)];
    while c.mips && w.max(h) > 1 {
        let (nw, nh) = ((w / 2).max(1), (h / 2).max(1));
        img = (0..nw * nh * 4).map(|i| {
            let (x, y, k) = (i / 4 % nw, i / 4 / nw, i % 4);
            let p = |dx: usize, dy: usize| img[(((y * h / nh) + dy).min(h - 1) * w + ((x * w / nw) + dx).min(w - 1)) * 4 + k];
            (p(0, 0) + p(1, 0) + p(0, 1) + p(1, 1)) / 4.
        }).collect();
        (w, h) = (nw, nh);
        niveis.push(nivel(&img, w, h, f));
    }
    niveis.iter().rev().for_each(|n| b.extend(n)); // o menor nível vem primeiro
    Ok(b)
}

/// Maior nível em RGBA8.
pub fn ler(d: &[u8]) -> Res<(usize, usize, Vec<u8>)> {
    let c = cabecalho(d)?;
    let f = formato(c.cod)?;
    let n = bytes(f, c.w, c.h);
    if d.len() < 12 + n {
        return Err("TEX truncado".into());
    }
    let x = &d[d.len() - n..];
    if f == Formato::Bgra {
        return Ok((c.w, c.h, x.chunks_exact(4).flat_map(|p| [p[2], p[1], p[0], p[3]]).collect()));
    }
    let (tam, lb) = (if f == Formato::Bc1 { 8 } else { 16 }, c.w.div_ceil(4));
    let mut o = vec![255u8; c.w * c.h * 4];
    for (i, b) in x.chunks_exact(tam).enumerate() {
        let q = &b[tam - 8..];
        let (a, z) = (u16::from_le_bytes([q[0], q[1]]), u16::from_le_bytes([q[2], q[3]]));
        let quatro = a > z || f == Formato::Bc3;
        let (p, idx) = (paleta(a, z, quatro), u32::from_le_bytes(q[4..].try_into().unwrap()));
        let al = u64::from_le_bytes(b[..8].try_into().unwrap());
        let pa = alfas(b[0] as f32, b[1] as f32);
        for k in 0..16 {
            let (px, py) = (i % lb * 4 + k % 4, i / lb * 4 + k / 4);
            if px < c.w && py < c.h {
                let e = &mut o[(py * c.w + px) * 4..][..4];
                let j = (idx >> (2 * k) & 3) as usize;
                (0..3).for_each(|m| e[m] = p[j][m].round() as u8);
                e[3] = if f == Formato::Bc3 { pa[(al >> (16 + 3 * k) & 7) as usize].round() as u8 } else if !quatro && j == 3 { 0 } else { 255 };
            }
        }
    }
    Ok((c.w, c.h, o))
}
