//! Esqueleto (SKL v0). Escrita só por acréscimo no fim: as máscaras da Riot são posicionais.
use crate::{hash::elf, leitor::{por, Leitor}, Res};

#[derive(Clone, Debug)]
pub struct Osso {
    pub nome: String,
    pub pai: i16,
    pub hash: u32,
    pub local: [f32; 10], // t3 s3 q4
    pub inversa: [f32; 10],
}
pub struct Skl {
    pub ossos: Vec<Osso>,
    pub influencias: Vec<u16>,
}

fn cab(d: &[u8]) -> Res<[usize; 8]> {
    let mut r = Leitor::em(d, 4);
    if r.u32()? != 0x22FD4FC3 {
        return Err("SKL antigo (r3d2sklt) ou inválido".into());
    }
    r.u32()?;
    r.u16()?;
    let mut c = [r.u16()? as usize, 0, 0, 0, 0, 0, 0, 0];
    for x in &mut c[1..] {
        *x = r.u32()? as usize;
    }
    Ok(c) // n, ninf, ossos, tabela, influências, título, asset, nomes
}

pub fn ler(d: &[u8]) -> Res<Skl> {
    let c = cab(d)?;
    let mut ossos = vec![];
    for i in 0..c[0] {
        let mut r = Leitor::em(d, c[2] + 100 * i);
        r.u16()?;
        r.i16()?;
        let pai = r.i16()?;
        r.u16()?;
        let hash = r.u32()?;
        r.f32()?;
        let (local, inversa) = (r.vec()?, r.vec()?);
        let aqui = r.o;
        let nome = Leitor::em(d, aqui + r.u32()? as usize).cstr()?;
        ossos.push(Osso { nome, pai, hash, local, inversa });
    }
    let mut r = Leitor::em(d, c[4]);
    Ok(Skl { ossos, influencias: (0..c[1]).map(|_| r.u16()).collect::<Res<_>>()? })
}

/// Acrescenta `novos` (nome, pai, local, inversa) sem mexer nos ossos existentes.
/// `liberar`: ossos já existentes que a malha passa a poder usar (entram na lista de influências).
pub fn acrescentar(d: &[u8], novos: &[(String, i16, [f32; 10], [f32; 10])], liberar: &[u16]) -> Res<Vec<u8>> {
    let [n, ninf, jo, tab, io, titulo, asset, nomes] = cab(d)?;
    let k = novos.len();
    if jo != 64 || tab != 64 + 100 * n || titulo < io + 2 * ninf {
        return Err("layout de SKL inesperado".into());
    }
    let ja = ler(d)?.influencias;
    let libera: Vec<u16> = liberar.iter().copied().filter(|x| !ja.contains(x) && (*x as usize) < n).collect();
    let extra = k + libera.len();
    if ninf + extra > 256 {
        return Err(format!("{} influências: o índice no vértice é u8", ninf + extra));
    }
    // 100 do registro + 8 da referência + 2 por influência, alinhado em 4
    let des = 108 * k + (2 * extra).next_multiple_of(4);
    let mut b = d[..tab].to_vec();
    for i in 0..n {
        let o = jo + 100 * i + 96;
        let v = Leitor::em(d, o).u32()? + des as u32;
        por(&mut b, o, &v.to_le_bytes());
    }
    let mut cauda = d[titulo..].to_vec();
    cauda.resize(cauda.len().next_multiple_of(4), 0);
    let mut refs: Vec<(u32, u32)> = vec![];
    let mut r = Leitor::em(d, tab);
    for _ in 0..n {
        let id = r.u32()?;
        refs.push((r.u32()?, id));
    }
    for (i, (nome, pai, local, inv)) in novos.iter().enumerate() {
        let id = n + i;
        if *pai < 0 || *pai as usize >= id {
            return Err(format!("osso {nome}: o pai precisa vir antes"));
        }
        let molde = jo + 100 * (*pai as usize).min(n - 1);
        let mut x = d[molde..molde + 100].to_vec();
        por(&mut x, 2, &(id as i16).to_le_bytes());
        por(&mut x, 4, &pai.to_le_bytes());
        por(&mut x, 8, &elf(nome).to_le_bytes());
        local.iter().chain(inv).enumerate().for_each(|(q, f)| por(&mut x, 16 + 4 * q, &f.to_le_bytes()));
        let rel = titulo + des + cauda.len() - (jo + id * 100 + 96);
        por(&mut x, 96, &(rel as u32).to_le_bytes());
        cauda.extend(nome.as_bytes());
        cauda.push(0);
        cauda.resize(cauda.len().next_multiple_of(4), 0);
        b.extend(x);
        refs.push((elf(nome), id as u32));
    }
    refs.sort();
    if refs.windows(2).any(|w| w[0].0 == w[1].0) {
        return Err("dois ossos com o mesmo hash".into());
    }
    refs.iter().for_each(|(h, id)| { b.extend(id.to_le_bytes()); b.extend(h.to_le_bytes()); });
    b.extend(&d[io..io + 2 * ninf]);
    (n..n + k).map(|i| i as u16).chain(libera).for_each(|i| b.extend(i.to_le_bytes()));
    b.resize(b.len() + (2 * extra).next_multiple_of(4) - 2 * extra, 0);
    b.extend(&d[io + 2 * ninf..titulo]);
    b.extend(cauda);
    por(&mut b, 14, &((n + k) as u16).to_le_bytes());
    for (i, x) in [ninf + extra, jo, tab + 100 * k, io + 108 * k, titulo + des, asset + des, nomes + des].iter().enumerate() {
        por(&mut b, 16 + 4 * i, &(*x as u32).to_le_bytes());
    }
    let t = b.len() as u32;
    por(&mut b, 0, &t.to_le_bytes());
    let conf = ler(&b)?;
    if conf.ossos.len() != n + k || conf.ossos[n..].iter().zip(novos).any(|(a, b)| a.nome != b.0) {
        return Err("SKL regravado não confere".into());
    }
    Ok(b)
}
