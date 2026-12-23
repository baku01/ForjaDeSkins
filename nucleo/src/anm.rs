//! Animação (ANM): lê v3, v4, v5 e comprimida; grava v5.
use crate::{hash::elf, leitor::{por, Leitor}, Res};
use std::collections::HashMap;

pub struct Denso {
    pub quadros: usize,
    pub fps: f32,
    pub t: Vec<f32>, // quadros*ossos*3
    pub r: Vec<f32>, // *4 (x y z w)
    pub s: Vec<f32>,
    pub tem: Vec<bool>,
}

type Chaves<const N: usize> = Vec<(f32, [f32; N])>;
#[derive(Default, Clone)]
struct Trilha {
    t: Chaves<3>,
    r: Chaves<4>,
    s: Chaves<3>,
}

fn quat(b: &[u8]) -> [f32; 4] {
    let mut x = [0u8; 8];
    x[..6].copy_from_slice(b);
    let bits = u64::from_le_bytes(x);
    let m = ((bits >> 45) & 3) as usize;
    let c = |s: u32| ((bits >> s) & 32767) as f64 * (std::f64::consts::SQRT_2 / 32767.) - std::f64::consts::FRAC_1_SQRT_2;
    let v = [c(30), c(15), c(0)];
    let d = (1. - v.iter().map(|a| a * a).sum::<f64>()).max(0.).sqrt();
    let (mut q, mut k) = ([0f32; 4], 0);
    for (i, a) in q.iter_mut().enumerate() {
        *a = if i == m { d as f32 } else { k += 1; v[k - 1] as f32 };
    }
    q
}

fn comprimir(q: [f32; 4]) -> [u8; 6] {
    let n = q.iter().map(|a| (*a as f64).powi(2)).sum::<f64>().sqrt().max(1e-12);
    // empate vai para x, y, z, w nessa ordem
    let mut m = 0;
    for i in 1..4 {
        if q[i].abs() > q[m].abs() {
            m = i;
        }
    }
    let sinal = if q[m] < 0. { -1. } else { 1. } / n;
    let (mut bits, mut k) = ((m as u64) << 45, 0);
    for (i, a) in q.iter().enumerate() {
        if i != m {
            let v = (16383.5 * (std::f64::consts::SQRT_2 * *a as f64 * sinal + 1.)).round().clamp(0., 32767.) as u64;
            bits |= v << (30 - 15 * k);
            k += 1;
        }
    }
    bits.to_le_bytes()[..6].try_into().unwrap()
}

/// Como o jogo liga duas chaves: reta (clipe denso) ou Catmull-Rom (comprimido), com tangente uniforme ou pesada pelo espaço entre as chaves.
#[derive(Clone, Copy, PartialEq)]
pub enum Curva { Reta, Uniforme, Pesada }

/// Pesos das quatro chaves em volta de `u` (0..1), como em LeagueToolkit (CurveSampler)
fn pesos(u: f32, e: f32, s: f32) -> [f32; 4] {
    [((2. - u) * u - 1.) * (u * e), ((2. - s) * u + (s - 3.)) * (u * u) + 1., ((3. - 2. * e + (e - 2.) * u) * u + e) * u, (u - 1.) * u * (u * s)]
}

fn amostrar<const N: usize>(ch: &mut Chaves<N>, n: usize, gira: bool, curva: Curva, mut por: impl FnMut(usize, [f32; N])) {
    ch.sort_by(|a, b| a.0.total_cmp(&b.0));
    if gira {
        for i in 1..ch.len() {
            if (0..N).map(|k| ch[i].1[k] * ch[i - 1].1[k]).sum::<f32>() < 0. {
                ch[i].1.iter_mut().for_each(|x| *x = -*x);
            }
        }
    }
    let (mut j, fim) = (0, ch.len() - 1);
    for f in 0..n {
        let t = f as f32;
        while j < fim && ch[j + 1].0 <= t + 1e-4 {
            j += 1;
        }
        let (a, b) = (ch[j], ch[(j + 1).min(fim)]);
        let u = if b.0 > a.0 { ((t - a.0) / (b.0 - a.0)).clamp(0., 1.) } else { 0. };
        if curva == Curva::Reta || u == 0. {
            por(f, std::array::from_fn(|k| a.1[k] + (b.1[k] - a.1[k]) * u));
            continue;
        }
        let (z, c) = (ch[j.saturating_sub(1)], ch[(j + 2).min(fim)]);
        let d = b.0 - a.0;
        let (e, s) = if curva == Curva::Pesada { (d / (b.0 - z.0).max(1e-6), d / (c.0 - a.0).max(1e-6)) } else { (0.5, 0.5) };
        let m = pesos(u, e, s);
        por(f, std::array::from_fn(|k| m[0] * z.1[k] + m[1] * a.1[k] + m[2] * b.1[k] + m[3] * c.1[k]));
    }
}

/// Chaves cruas de um clipe comprimido: (versão, marcas, duração em s, fps, erros tolerados de rotação, translação e escala, hash dos ossos, [(osso, tipo 0=R 1=T 2=S, tempo em s)]). None no clipe denso.
#[allow(clippy::type_complexity)]
pub fn chaves(d: &[u8]) -> Res<Option<(u32, u32, f32, f32, [f32; 6], Vec<u32>, Vec<(u16, u8, f32)>)>> {
    let mut r = Leitor::novo(d);
    let sig = r.bytes(8)?;
    let ver = r.u32()?;
    if sig != b"r3d2canm" {
        return Ok(None);
    }
    r.bytes(8)?;
    let marcas = r.u32()?;
    let (nt, nq) = (r.u32()? as usize, r.u32()?);
    r.u32()?;
    let (tmax, fps, erros) = (r.f32()?, r.f32()?, r.vec::<6>()?);
    r.bytes(48)?;
    let (fo, _, ho) = (r.u32()? as usize, r.u32()?, r.u32()? as usize);
    let mut h = Leitor::em(d, ho + 12);
    let hs: Vec<u32> = (0..nt).map(|_| h.u32()).collect::<Res<_>>()?;
    let (mut q, mut v) = (Leitor::em(d, fo + 12), Vec::with_capacity(nq as usize));
    for _ in 0..nq {
        let (tc, b) = (q.u16()?, q.u16()?);
        q.bytes(6)?;
        v.push((b & 16383, (b >> 14) as u8, tc as f32 / 65535. * tmax));
    }
    Ok(Some((ver, marcas, tmax, fps, erros, hs, v)))
}

/// `ossos`: (hash, local t3 s3 q4) na ordem do SKL; osso sem trilha fica no local. `reta`: liga as chaves do comprimido por reta, como a ferramenta fazia (só para medir o erro).
pub fn ler(d: &[u8], ossos: &[(u32, [f32; 10])], reta: bool) -> Res<Denso> {
    let mut curva = Curva::Reta;
    let mut r = Leitor::novo(d);
    let sig = r.bytes(8)?;
    let ver = r.u32()?;
    let mut tr: HashMap<u32, Trilha> = HashMap::new();
    let (n, fps);
    if sig == b"r3d2canm" {
        r.bytes(8)?;
        let marcas = r.u32()?;
        if !reta { curva = if marcas & 4 != 0 { Curva::Pesada } else { Curva::Uniforme }; }
        let (nt, nq) = (r.u32()? as usize, r.u32()?);
        r.u32()?;
        let tmax = r.f32()?;
        fps = r.f32()?;
        r.bytes(24)?;
        let (t0, t1, s0, s1): ([f32; 3], [f32; 3], [f32; 3], [f32; 3]) = (r.vec()?, r.vec()?, r.vec()?, r.vec()?);
        let (fo, _, ho) = (r.u32()? as usize, r.u32()?, r.u32()? as usize);
        n = (tmax * fps).round() as usize + 1;
        let mut h = Leitor::em(d, ho + 12);
        let hs: Vec<u32> = (0..nt).map(|_| h.u32()).collect::<Res<_>>()?;
        hs.iter().for_each(|h| { tr.insert(*h, Trilha::default()); });
        let mut q = Leitor::em(d, fo + 12);
        for _ in 0..nq {
            let (tc, b) = (q.u16()?, q.u16()?);
            let x = q.bytes(6)?;
            let t = tc as f32 / 65535. * tmax * fps;
            let Some(k) = hs.get((b & 16383) as usize).and_then(|h| tr.get_mut(h)) else { continue };
            let v = |a: [f32; 3], z: [f32; 3]| std::array::from_fn(|i| (z[i] - a[i]) / 65535. * u16::from_le_bytes([x[2 * i], x[2 * i + 1]]) as f32 + a[i]);
            match b >> 14 {
                0 => k.r.push((t, quat(x))),
                1 => k.t.push((t, v(t0, t1))),
                2 => k.s.push((t, v(s0, s1))),
                _ => return Err("transformação comprimida desconhecida".into()),
            }
        }
    } else if sig == b"r3d2anmd" && (ver == 4 || ver == 5) {
        r.bytes(16)?;
        let nt = r.u32()? as usize;
        n = r.u32()? as usize;
        fps = 1. / r.f32()?;
        let o: Vec<usize> = (0..6).map(|_| Ok(r.u32()? as usize)).collect::<Res<_>>()?;
        let v3 = |i: u16| Leitor::em(d, o[3] + 12 + 12 * i as usize).vec::<3>();
        let mut h = Leitor::em(d, o[0] + 12);
        let hs: Vec<u32> = if ver == 5 { (0..nt).map(|_| h.u32()).collect::<Res<_>>()? } else { vec![] };
        let mut q = Leitor::em(d, o[5] + 12);
        for f in 0..n {
            for t in 0..nt {
                let h = if ver == 5 { hs[t] } else { q.u32()? };
                let (it, is, ir) = (q.u16()?, q.u16()?, q.u16()?);
                let rot = if ver == 5 { quat(Leitor::em(d, o[4] + 12 + 6 * ir as usize).bytes(6)?) } else {
                    q.u16()?;
                    Leitor::em(d, o[4] + 12 + 16 * ir as usize).vec::<4>()?
                };
                let k = tr.entry(h).or_default();
                k.t.push((f as f32, v3(it)?));
                k.s.push((f as f32, v3(is)?));
                k.r.push((f as f32, rot));
            }
        }
    } else if sig == b"r3d2anmd" && ver == 3 {
        r.u32()?;
        let nt = r.u32()?;
        n = r.u32()? as usize;
        fps = r.u32()? as f32;
        for _ in 0..nt {
            let nome = Leitor::novo(&[r.bytes(32)?, &[0]].concat()).cstr()?;
            r.u32()?;
            let k = tr.entry(elf(&nome)).or_default();
            for f in 0..n {
                k.r.push((f as f32, r.vec()?));
                k.t.push((f as f32, r.vec()?));
            }
        }
    } else {
        return Err(format!("ANM {} v{ver} não suportado", String::from_utf8_lossy(sig)));
    }
    let j = ossos.len();
    let mut a = Denso { quadros: n, fps, t: vec![0.; n * j * 3], r: vec![0.; n * j * 4], s: vec![0.; n * j * 3], tem: vec![false; j] };
    for (i, (h, l)) in ossos.iter().enumerate() {
        let mut k = tr.remove(h).inspect(|_| a.tem[i] = true).unwrap_or_default();
        if k.t.is_empty() { k.t.push((0., [l[0], l[1], l[2]])); }
        if k.s.is_empty() { k.s.push((0., [l[3], l[4], l[5]])); }
        if k.r.is_empty() { k.r.push((0., [l[6], l[7], l[8], l[9]])); }
        amostrar(&mut k.t, n, false, curva, |f, v| a.t[(f * j + i) * 3..][..3].copy_from_slice(&v));
        amostrar(&mut k.s, n, false, curva, |f, v| a.s[(f * j + i) * 3..][..3].copy_from_slice(&v));
        amostrar(&mut k.r, n, true, curva, |f, v| {
            let m = v.iter().map(|x| x * x).sum::<f32>().sqrt().max(1e-9);
            a.r[(f * j + i) * 4..][..4].copy_from_slice(&v.map(|x| x / m));
        });
    }
    Ok(a)
}

/// Grava v5: tabela de vetores e quaternions únicos, um índice u16 por valor.
/// Clipe longo demais para u16 é arredondado (até 0,01 unidade do jogo = 0,1 mm).
pub fn gravar(n: usize, fps: f32, hashes: &[u32], t: &[f32], r: &[f32], s: &[f32]) -> Res<Vec<u8>> {
    let j = hashes.len();
    if t.len() != n * j * 3 || s.len() != t.len() || r.len() != n * j * 4 {
        return Err("tamanho de T/R/S não bate com quadros x ossos".into());
    }
    if t.iter().chain(r).chain(s).any(|x| !x.is_finite()) {
        return Err("animação com valor não finito".into());
    }
    for passo in [0f32, 1e-4, 1e-3, 1e-2] {
        let ar = |x: f32| if passo > 0. { (x / passo).round() * passo } else { x } + 0.;
        let (mut mv, mut mq): (HashMap<Vec<u8>, usize>, HashMap<[u8; 6], usize>) = Default::default();
        let (mut bv, mut bq, mut ch): (Vec<u8>, Vec<u8>, Vec<usize>) = Default::default();
        for i in 0..n * j {
            for v in [&t[i * 3..][..3], &s[i * 3..][..3]] {
                let k: Vec<u8> = v.iter().flat_map(|x| ar(*x).to_le_bytes()).collect();
                let p = mv.len();
                ch.push(*mv.entry(k.clone()).or_insert_with(|| { bv.extend(&k); p }));
            }
            let k = comprimir(r[i * 4..][..4].try_into().unwrap());
            let p = mq.len();
            ch.push(*mq.entry(k).or_insert_with(|| { bq.extend(k); p }));
        }
        if mv.len() > 65535 || mq.len() > 65535 {
            continue;
        }
        if bq.len() % 4 != 0 {
            let f = bq[bq.len() - 6..].to_vec();
            bq.extend(f);
        }
        let mut b = vec![0u8; 76];
        por(&mut b, 0, b"r3d2anmd");
        for (o, x) in [(8, 5u32), (28, j as u32), (32, n as u32)] {
            por(&mut b, o, &x.to_le_bytes());
        }
        por(&mut b, 36, &(1. / fps).to_le_bytes());
        let h = 64 + bv.len() + bq.len();
        for (i, x) in [h, 0, 0, 64, 64 + bv.len(), h + 4 * j].iter().enumerate() {
            por(&mut b, 40 + 4 * i, &(*x as u32).to_le_bytes());
        }
        b.extend(bv);
        b.extend(bq);
        hashes.iter().for_each(|h| b.extend(h.to_le_bytes()));
        ch.iter().for_each(|c| b.extend((*c as u16).to_le_bytes()));
        let tam = b.len() as u32;
        por(&mut b, 12, &tam.to_le_bytes());
        return Ok(b);
    }
    Err("clipe com valores únicos demais para ANM v5: reduza quadros ou ossos animados".into())
}
