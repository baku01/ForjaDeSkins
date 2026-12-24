//! Malha (SKN). Vértices ficam como bytes: 52 B (básico), 56 B (cor) ou 72 B (cor + tangente).
use crate::{leitor::Leitor, Res};

#[derive(Clone, Debug, PartialEq)]
pub struct Sub {
    pub nome: String,
    pub faixa: [u32; 4], // v0, nv, i0, ni
}
pub struct Skn {
    pub subs: Vec<Sub>,
    pub flags: u32,
    pub tipo: u32,
    pub tam: usize,
    pub idx: Vec<u8>,
    pub v: Vec<u8>,
    pub cauda: Vec<u8>,
}

pub fn ler(d: &[u8]) -> Res<Skn> {
    let mut r = Leitor::novo(d);
    if r.u32()? != 0x112233 {
        return Err("não é SKN".into());
    }
    let (maior, menor) = (r.u16()?, r.u16()?);
    if !matches!((maior, menor), (0 | 1, 1) | (2 | 4, _)) {
        return Err(format!("SKN {maior}.{menor} não suportado"));
    }
    // 0.1 começa pelas contagens de índices e vértices, sem tabela de materiais.
    let n = if maior == 0 { 0 } else { r.u32()? };
    let mut subs = vec![];
    for _ in 0..n {
        let nome = Leitor::novo(&[r.bytes(64)?, &[0]].concat()).cstr()?;
        subs.push(Sub { nome, faixa: [r.u32()?, r.u32()?, r.u32()?, r.u32()?] });
    }
    let flags = if maior == 4 { r.u32()? } else { 0 };
    let (ni, nv) = (r.u32()? as usize, r.u32()? as usize);
    let (mut tam, mut tipo) = (52, 0);
    if maior == 4 {
        tam = r.u32()? as usize;
        tipo = r.u32()?;
        r.bytes(40)?;
    }
    let (idx, v) = (r.bytes(ni * 2)?.to_vec(), r.bytes(nv * tam)?.to_vec());
    if maior < 2 {
        if maior == 0 {
            subs.push(Sub { nome: String::new(), faixa: [0, nv as u32, 0, ni as u32] });
        }
        for sub in &subs {
            let [v0, qtd_v, i0, qtd_i] = sub.faixa.map(u64::from);
            if v0 + qtd_v > nv as u64 || i0 + qtd_i > ni as u64 || qtd_i % 3 != 0 {
                return Err(format!("faixa inválida na submalha {}", sub.nome));
            }
        }
        if ni % 3 != 0 || idx.chunks_exact(2).any(|par| u16::from_le_bytes([par[0], par[1]]) as usize >= nv) {
            return Err("triângulos incompletos ou com vértice inexistente".into());
        }
        // Estes formatos acabam no último vértice: sobra é contagem errada, e ela desloca a malha.
        let sobra = d.len() - r.o;
        if sobra != 0 {
            return Err(format!("SKN {maior}.{menor}: {sobra} bytes além dos {ni} índices e {nv} vértices declarados"));
        }
    }
    Ok(Skn { subs, flags, tipo, tam, idx, v, cauda: d[r.o..].to_vec() })
}

pub fn gravar(s: &Skn) -> Res<Vec<u8>> {
    let nv = s.v.len() / s.tam;
    if nv > 65535 {
        return Err(format!("{nv} vértices: o índice do SKN é u16"));
    }
    if s.idx.chunks_exact(2).any(|c| u16::from_le_bytes([c[0], c[1]]) as usize >= nv) {
        return Err("triângulo aponta para vértice inexistente".into());
    }
    let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
    let ps: Vec<[f32; 3]> = s.v.chunks_exact(s.tam).map(|v| Leitor::novo(v).vec::<3>()).collect::<Res<_>>()?;
    for p in &ps {
        for k in 0..3 {
            if !p[k].is_finite() {
                return Err("posição não finita".into());
            }
            lo[k] = lo[k].min(p[k]);
            hi[k] = hi[k].max(p[k]);
        }
    }
    let c: Vec<f32> = (0..3).map(|k| (lo[k] + hi[k]) / 2.).collect();
    let raio = ps.iter().map(|p| (0..3).map(|k| (p[k] - c[k]).powi(2)).sum::<f32>().sqrt()).fold(0., f32::max);
    let mut b = vec![];
    b.extend(0x112233u32.to_le_bytes());
    b.extend([4, 0, 1, 0]);
    b.extend((s.subs.len() as u32).to_le_bytes());
    for x in &s.subs {
        let mut n = x.nome.as_bytes().to_vec();
        if n.len() > 63 {
            return Err(format!("nome de submesh longo demais: {}", x.nome));
        }
        n.resize(64, 0);
        b.extend(n);
        x.faixa.iter().for_each(|f| b.extend(f.to_le_bytes()));
    }
    for x in [s.flags, (s.idx.len() / 2) as u32, nv as u32, s.tam as u32, s.tipo] {
        b.extend(x.to_le_bytes());
    }
    lo.iter().chain(&hi).chain(&c).chain([&raio]).for_each(|f| b.extend(f.to_le_bytes()));
    b.extend(&s.idx);
    b.extend(&s.v);
    b.extend(&s.cauda);
    Ok(b)
}
