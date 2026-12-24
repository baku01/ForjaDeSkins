//! Quanto cada ponto entrou num corpo dado por vértices e normais (já posados).
use rayon::prelude::*;
const CELULA: f32 = 0.04;

/// Grade densa sobre os vértices de um quadro do corpo, montada uma vez e consultada muitas.
struct Quadro {
    lo: [f32; 3],
    hi: [f32; 3],
    lado: f32,
    t: [i32; 3],
    g: [i32; 3],
    ini: Vec<u32>,
    quem: Vec<u32>,
    cheio: Vec<bool>,
}

fn id(t: &[i32; 3], q: [i32; 3]) -> usize {
    (q[0] + t[0] * (q[1] + t[1] * q[2])) as usize
}

impl Quadro {
    fn cel(&self, y: &[f32]) -> [i32; 3] {
        std::array::from_fn(|a| ((y[a] - self.lo[a]) / self.lado).floor() as i32)
    }

    fn novo(c: &[f32], alcance: f32, limite: usize) -> Option<Quadro> {
        let m = c.len() / 3;
        let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
        for y in c.chunks_exact(3) { for a in 0..3 { lo[a] = lo[a].min(y[a]); hi[a] = hi[a].max(y[a]); } }
        let lado = CELULA.max((0..3).map(|a| hi[a] - lo[a]).fold(0., f32::max) / 96.);
        let t: [i32; 3] = std::array::from_fn(|a| ((hi[a] - lo[a]) / lado) as i32 + 1);
        let aneis = (alcance / lado).ceil() as i32;
        // blocos do tamanho do alcance: ponto sem nenhum bloco ocupado em volta é descartado sem varrer os anéis
        let g: [i32; 3] = std::array::from_fn(|a| (t[a] - 1) / aneis + 1);
        let celulas = (t[0] * t[1] * t[2]) as usize + 1;
        let blocos = (g[0] * g[1] * g[2]) as usize;
        if (celulas + m) * 4 + blocos > limite { return None; }
        let mut q = Quadro { lo, hi, lado, t, g, ini: vec![0u32; celulas], quem: vec![0u32; m], cheio: vec![false; blocos] };
        for y in c.chunks_exact(3) { let i = id(&t, q.cel(y)); q.ini[i + 1] += 1; }
        for i in 1..q.ini.len() { q.ini[i] += q.ini[i - 1]; }
        let mut pos = q.ini.clone();
        for (i, y) in c.chunks_exact(3).enumerate() { let k = id(&t, q.cel(y)); q.quem[pos[k] as usize] = i as u32; pos[k] += 1; }
        for y in c.chunks_exact(3) { let k = q.cel(y); q.cheio[id(&g, [k[0] / aneis, k[1] / aneis, k[2] / aneis])] = true; }
        Some(q)
    }

    /// p: K*3, c e n do mesmo quadro (M*3) -> r: K*4.
    fn consultar(&self, p: &[f32], c: &[f32], n: &[f32], alcance: f32, r: &mut [f32]) {
        let (lo, hi, lado, t, g, m) = (self.lo, self.hi, self.lado, self.t, self.g, c.len() / 3);
        let aneis = (alcance / lado).ceil() as i32;
        for (x, r) in p.chunks_exact(3).zip(r.chunks_exact_mut(4)) {
            if (0..3).any(|a| !(x[a] >= lo[a] - alcance && x[a] <= hi[a] + alcance)) { continue; }
            let (o, mut d, mut j) = (self.cel(x), alcance * alcance, m);
            let faixa: [_; 3] = std::array::from_fn(|a| ((o[a] - aneis).max(0) / aneis)..=((o[a] + aneis).min(t[a] - 1).max(0) / aneis));
            if !faixa[2].clone().any(|z| faixa[1].clone().any(|y| faixa[0].clone().any(|x| self.cheio[id(&g, [x, y, z])]))) { continue; }
            for e in 0..=aneis {
                if e > 0 && d <= ((e - 1) as f32 * lado).powi(2) { break; }
                for z in (o[2] - e).max(0)..=(o[2] + e).min(t[2] - 1) { for y in (o[1] - e).max(0)..=(o[1] + e).min(t[1] - 1) {
                    let casca = (z - o[2]).abs() == e || (y - o[1]).abs() == e;
                    let mut u = o[0] - e;
                    while u <= o[0] + e {
                        if u >= 0 && u < t[0] {
                            let q = id(&t, [u, y, z]);
                            for &i in &self.quem[self.ini[q] as usize..self.ini[q + 1] as usize] {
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
    }
}

/// Um corpo posado (c e n: F*M*3) pronto para várias consultas com o mesmo `alcance`.
pub struct Grade {
    c: Vec<f32>,
    n: Vec<f32>,
    m: usize,
    alcance: f32,
    quadros: Vec<Option<Quadro>>,
}

impl Grade {
    pub fn nova(c: Vec<f32>, n: Vec<f32>, quadros: usize, m: usize, alcance: f32) -> Grade {
        Self::limitada(c, n, quadros, m, alcance, 16 << 20)
    }

    pub fn limitada(c: Vec<f32>, n: Vec<f32>, quadros: usize, m: usize, alcance: f32, limite: usize) -> Grade {
        let por_quadro = limite / quadros.max(1);
        let quadros = if m == 0 { Vec::new() } else { c[..quadros * m * 3].par_chunks(m * 3).map(|c| Quadro::novo(c, alcance, por_quadro)).collect() };
        Grade { c, n, m, alcance, quadros }
    }

    /// p: F*K*3 -> F*K*4: normal da superfície mais próxima (xyz) e profundidade em metros (0 = fora).
    /// Ponto a mais de `alcance` de qualquer vértice conta como fora.
    pub fn consultar(&self, p: &[f32], k: usize) -> Vec<f32> {
        medir(p, &self.c, &self.n, k, self.m, self.alcance, &self.quadros)
    }
}

/// Consulta única: p: F*K*3, c e n: F*M*3.
pub fn contato(p: &[f32], c: &[f32], n: &[f32], k: usize, m: usize, alcance: f32) -> Vec<f32> {
    medir(p, c, n, k, m, alcance, &[])
}

fn medir(p: &[f32], c: &[f32], n: &[f32], k: usize, m: usize, alcance: f32, prontos: &[Option<Quadro>]) -> Vec<f32> {
    let mut r = vec![0f32; p.len() / 3 * 4];
    if k == 0 || m == 0 { return r; }
    r.par_chunks_mut(k * 4).enumerate().for_each(|(f, r)| {
        let c = &c[f * m * 3..][..m * 3];
        let temporario;
        let q = match prontos.get(f) {
            Some(Some(q)) => q,
            _ => {
                temporario = Quadro::novo(c, alcance, usize::MAX).unwrap();
                &temporario
            }
        };
        q.consultar(&p[f * k * 3..][..k * 3], c, &n[f * m * 3..][..m * 3], alcance, r);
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

#[test]
fn grade_reusada_em_varios_quadros() {
    // dois quadros: a mesma parede em alturas diferentes; a resposta de cada um é conhecida
    let c = [0., 0., 1., 0., 0., 2.];
    let n = [0., 0., 1., 0., 0., 1.];
    let g = Grade::nova(c.to_vec(), n.to_vec(), 2, 1, 0.5);
    let p = [0., 0., 0.9, 0., 0., 1.9];
    let a = g.consultar(&p, 1);
    assert!((a[3] - 0.1).abs() < 1e-6 && (a[7] - 0.1).abs() < 1e-6);
    assert_eq!(a, g.consultar(&p, 1));
    assert_eq!(a, contato(&p, &c, &n, 1, 1, 0.5));
    let pequena = Grade::limitada(c.to_vec(), n.to_vec(), 2, 1, 0.5, 0);
    assert!(pequena.quadros.iter().all(Option::is_none));
    assert_eq!(a, pequena.consultar(&p, 1));
}
