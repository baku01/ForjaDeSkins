//! Simplificação por colapso de aresta com quádricas. O vértice que sobra é sempre um dos dois originais:
//! UV, pesos e normal continuam exatos, nada é interpolado. Vértice travado (borda, costura) não sai do lugar.
use std::cmp::Ordering;
use std::collections::BinaryHeap;

type V3 = [f64; 3];
type Q = [f64; 10];

fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn cruz(a: V3, b: V3) -> V3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn dot(a: V3, b: V3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn plano(n: V3, d: f64) -> Q {
    [n[0] * n[0], n[0] * n[1], n[0] * n[2], n[0] * d, n[1] * n[1], n[1] * n[2], n[1] * d, n[2] * n[2], n[2] * d, d * d]
}
fn avalia(q: &Q, p: V3) -> f64 {
    let [x, y, z] = p;
    q[0] * x * x + 2. * q[1] * x * y + 2. * q[2] * x * z + 2. * q[3] * x + q[4] * y * y + 2. * q[5] * y * z + 2. * q[6] * y + q[7] * z * z + 2. * q[8] * z + q[9]
}

struct Item(f64, u32, u32, u32, u32);
impl PartialEq for Item {
    fn eq(&self, o: &Self) -> bool {
        self.0 == o.0
    }
}
impl Eq for Item {}
impl PartialOrd for Item {
    fn partial_cmp(&self, o: &Self) -> Option<Ordering> {
        Some(self.cmp(o))
    }
}
impl Ord for Item {
    fn cmp(&self, o: &Self) -> Ordering {
        o.0.total_cmp(&self.0).then(o.1.cmp(&self.1)).then(o.2.cmp(&self.2))
    }
}

/// `p` 3 por vértice; `tri`; `attr` k por vértice (UV, pesos, já em metros equivalentes); `trava` por vértice.
/// Para quando sobram `alvo` triângulos ou quando o próximo colapso erra mais que `erro` metros. -> triângulos novos.
pub fn simplificar(p: &[f32], tri: &[i32], attr: &[f32], k: usize, trava: &[u8], alvo: usize, erro: f64) -> Vec<i32> {
    let n = p.len() / 3;
    let pos: Vec<V3> = p.chunks_exact(3).map(|c| [c[0] as f64, c[1] as f64, c[2] as f64]).collect();
    let mut t: Vec<[usize; 3]> = tri.chunks_exact(3).map(|c| [c[0] as usize, c[1] as usize, c[2] as usize]).collect();
    let (mut vivo, mut quem) = (vec![true; t.len()], vec![Vec::<usize>::new(); n]);
    let (mut q, mut area) = (vec![[0f64; 10]; n], vec![0f64; n]);
    for (i, f) in t.iter().enumerate() {
        let c = cruz(sub(pos[f[1]], pos[f[0]]), sub(pos[f[2]], pos[f[0]]));
        let a = dot(c, c).sqrt();
        for &v in f {
            quem[v].push(i);
        }
        if a > 1e-14 {
            let m = [c[0] / a, c[1] / a, c[2] / a];
            let pl = plano(m, -dot(m, pos[f[0]]));
            for &v in f {
                area[v] += a;
                for j in 0..10 {
                    q[v][j] += pl[j] * a;
                }
            }
        }
    }
    let dif = |a: usize, b: usize| -> f64 { (0..k).map(|j| (attr[a * k + j] - attr[b * k + j]) as f64).map(|x| x * x).sum() };
    // custo de `a` sumir em `b`: distância² média aos planos dos dois + diferença de atributos
    let custo = |q: &[Q], area: &[f64], a: usize, b: usize| -> f64 {
        let s = (area[a] + area[b]).max(1e-14);
        (avalia(&q[a], pos[b]) + avalia(&q[b], pos[b])).max(0.) / s + dif(a, b)
    };
    let mut versao = vec![0u32; n];
    let mut h = BinaryHeap::new();
    let empurra = |h: &mut BinaryHeap<Item>, q: &[Q], area: &[f64], ver: &[u32], a: usize, b: usize| {
        for (x, y) in [(a, b), (b, a)] {
            if trava[x] == 0 {
                h.push(Item(custo(q, area, x, y), x as u32, y as u32, ver[x], ver[y]));
            }
        }
    };
    for f in &t {
        for (a, b) in [(f[0], f[1]), (f[1], f[2]), (f[2], f[0])] {
            if a < b {
                empurra(&mut h, &q, &area, &versao, a, b);
            }
        }
    }
    let (mut resta, lim) = (t.len(), erro * erro);
    while resta > alvo {
        let Some(Item(c, a, b, va, vb)) = h.pop() else { break };
        if c > lim {
            break;
        }
        let (a, b) = (a as usize, b as usize);
        if versao[a] != va || versao[b] != vb {
            continue;
        }
        let viz = |v: usize, t: &[[usize; 3]], vivo: &[bool]| -> Vec<usize> {
            let mut r: Vec<usize> = quem[v].iter().filter(|&&i| vivo[i]).flat_map(|&i| t[i]).filter(|&x| x != v).collect();
            r.sort_unstable();
            r.dedup();
            r
        };
        let (na, nb) = (viz(a, &t, &vivo), viz(b, &t, &vivo));
        if !na.contains(&b) || na.iter().filter(|x| nb.binary_search(x).is_ok()).count() != 2 {
            continue; // colar aqui juntaria duas folhas da malha
        }
        let vira = quem[a].iter().filter(|&&i| vivo[i] && !t[i].contains(&b)).any(|&i| {
            let f = t[i];
            let g = f.map(|x| if x == a { b } else { x });
            let u = cruz(sub(pos[f[1]], pos[f[0]]), sub(pos[f[2]], pos[f[0]]));
            let w = cruz(sub(pos[g[1]], pos[g[0]]), sub(pos[g[2]], pos[g[0]]));
            let (lu, lw) = (dot(u, u).sqrt(), dot(w, w).sqrt());
            let maior = (0..3).map(|j| sub(pos[g[j]], pos[g[(j + 1) % 3]])).map(|e| dot(e, e)).fold(0., f64::max);
            dot(u, w) < 0.5 * lu * lw || lw < 0.08 * maior // dobra ou vira lasca
        });
        if vira {
            continue;
        }
        for i in std::mem::take(&mut quem[a]) {
            if !vivo[i] {
                continue;
            }
            if t[i].contains(&b) {
                vivo[i] = false;
                resta -= 1;
            } else {
                t[i] = t[i].map(|x| if x == a { b } else { x });
                quem[b].push(i);
            }
        }
        for j in 0..10 {
            q[b][j] += q[a][j];
        }
        area[b] += area[a];
        versao[a] += 1;
        versao[b] += 1;
        let mut v: Vec<usize> = quem[b].iter().filter(|&&i| vivo[i]).flat_map(|&i| t[i]).filter(|&x| x != b).collect();
        v.sort_unstable();
        v.dedup();
        for x in v {
            empurra(&mut h, &q, &area, &versao, b, x);
        }
    }
    t.iter().zip(&vivo).filter(|(_, v)| **v).flat_map(|(f, _)| f.map(|x| x as i32)).collect()
}
