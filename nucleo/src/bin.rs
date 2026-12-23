//! BIN (PROP): árvore editável que regrava byte a byte o que leu.
use crate::{leitor::Leitor, Res};

pub const NAME: u32 = 0x8d39bde6; // fnv1a("name")

#[derive(Clone, Debug, PartialEq)]
pub enum Valor {
    Vazio,
    Bool(bool),
    Int(u8, i128),           // tipo 2–9, 18 e 135
    F32(f32),
    Vetor(u8, Vec<f32>),     // tipos 11–14
    Rgba([u8; 4]),
    Texto(String),
    Hash(u8, u32),           // 17 Hash, 132 Link
    HashLongo(u64),          // 17 com 8 bytes: `name` de materiais desde o patch 16.24
    Lista(u8, u8, Vec<Valor>),       // tipo 128/129, tipo do item
    Classe(u8, u32, Vec<Campo>),     // 130 Pointer, 131 Embed
    Opcao(u8, Option<Box<Valor>>),
    Mapa(u8, u8, Vec<(Valor, Valor)>),
}
#[derive(Clone, Debug, PartialEq)]
pub struct Campo {
    pub hash: u32,
    pub v: Valor,
}
#[derive(Clone, Debug, PartialEq)]
pub struct Entrada {
    pub hash: u32,
    pub classe: u32,
    pub campos: Vec<Campo>,
}
#[derive(Clone, Debug, PartialEq)]
pub struct Bin {
    pub versao: u32,
    pub links: Vec<String>,
    pub entradas: Vec<Entrada>,
    pub cauda: Vec<u8>,
}

struct L<'a> { r: Leitor<'a>, longo: bool }

impl L<'_> {
    fn texto(&mut self) -> Res<String> {
        let n = self.r.u16()? as usize;
        String::from_utf8(self.r.bytes(n)?.to_vec()).map_err(|e| e.to_string())
    }
    fn valor(&mut self, t: u8) -> Res<Valor> {
        let r = &mut self.r;
        Ok(match t {
            0 => Valor::Vazio,
            1 => Valor::Bool(r.u8()? != 0),
            2 => Valor::Int(t, r.i8()? as i128),
            3 | 135 => Valor::Int(t, r.u8()? as i128),
            4 => Valor::Int(t, r.i16()? as i128),
            5 => Valor::Int(t, r.u16()? as i128),
            6 => Valor::Int(t, r.i32()? as i128),
            7 => Valor::Int(t, r.u32()? as i128),
            8 => Valor::Int(t, r.i64()? as i128),
            9 | 18 => Valor::Int(t, r.u64()? as i128),
            10 => Valor::F32(r.f32()?),
            11..=14 => Valor::Vetor(t, (0..[2, 3, 4, 16][t as usize - 11]).map(|_| r.f32()).collect::<Res<_>>()?),
            15 => Valor::Rgba(r.bytes(4)?.try_into().unwrap()),
            16 => Valor::Texto(self.texto()?),
            17 | 132 => Valor::Hash(t, r.u32()?),
            128 | 129 => {
                let i = r.u8()?;
                r.u32()?;
                let n = r.u32()?;
                Valor::Lista(t, i, (0..n).map(|_| self.valor(i)).collect::<Res<_>>()?)
            }
            130 | 131 => {
                let c = r.u32()?;
                if c == 0 { return Ok(Valor::Classe(t, 0, vec![])); }
                r.u32()?;
                let n = r.u16()?;
                Valor::Classe(t, c, (0..n).map(|_| self.campo()).collect::<Res<_>>()?)
            }
            133 => {
                let i = r.u8()?;
                Valor::Opcao(i, if r.u8()? != 0 { Some(Box::new(self.valor(i)?)) } else { None })
            }
            134 => {
                let (k, i) = (r.u8()?, r.u8()?);
                r.u32()?;
                let n = r.u32()?;
                Valor::Mapa(k, i, (0..n).map(|_| Ok((self.valor(k)?, self.valor(i)?))).collect::<Res<_>>()?)
            }
            _ => return Err(format!("tipo {t} desconhecido em {:#x}", r.o)),
        })
    }
    fn campo(&mut self) -> Res<Campo> {
        let (hash, t) = (self.r.u32()?, self.r.u8()?);
        let v = if self.longo && hash == NAME && t == 17 { Valor::HashLongo(self.r.u64()?) } else { self.valor(t)? };
        Ok(Campo { hash, v })
    }
    fn entrada(&mut self, classe: u32) -> Res<Entrada> {
        let hash = self.r.u32()?;
        let n = self.r.u16()?;
        Ok(Entrada { hash, classe, campos: (0..n).map(|_| self.campo()).collect::<Res<_>>()? })
    }
}

pub fn ler(d: &[u8]) -> Res<Bin> {
    let mut l = L { r: Leitor::novo(d), longo: false };
    if l.r.bytes(4)? != b"PROP" { return Err("BIN sem PROP".into()); }
    let versao = l.r.u32()?;
    let nl = if versao >= 2 { l.r.u32()? } else { 0 };
    let links = (0..nl).map(|_| l.texto()).collect::<Res<_>>()?;
    let n = l.r.u32()?;
    let classes: Vec<u32> = (0..n).map(|_| l.r.u32()).collect::<Res<_>>()?;
    let mut entradas = vec![];
    for c in classes {
        let tam = l.r.u32()? as usize;
        let ini = l.r.o;
        let mut erro = String::new();
        let mut ok = None;
        for longo in [false, true] {
            l.r.o = ini;
            l.longo = longo;
            match l.entrada(c) {
                Ok(e) if l.r.o == ini + tam => { ok = Some(e); break; }
                Ok(_) => erro = "tamanho não bate".into(),
                Err(e) => erro = e,
            }
        }
        entradas.push(ok.ok_or_else(|| format!("entrada de classe {c:08x} em {ini:#x}: {erro}"))?);
    }
    Ok(Bin { versao, links, entradas, cauda: d[l.r.o..].to_vec() })
}

fn com_tamanho(o: &mut Vec<u8>, f: impl FnOnce(&mut Vec<u8>) -> Res<()>) -> Res<()> {
    let p = o.len();
    o.extend([0; 4]);
    f(o)?;
    let n = (o.len() - p - 4) as u32;
    o[p..p + 4].copy_from_slice(&n.to_le_bytes());
    Ok(())
}
fn texto(o: &mut Vec<u8>, s: &str) -> Res<()> {
    o.extend(u16::try_from(s.len()).map_err(|_| "texto longo demais")?.to_le_bytes());
    o.extend(s.as_bytes());
    Ok(())
}
pub fn tipo(v: &Valor) -> u8 {
    match v {
        Valor::Vazio => 0,
        Valor::Bool(_) => 1,
        Valor::F32(_) => 10,
        Valor::Rgba(_) => 15,
        Valor::Texto(_) => 16,
        Valor::HashLongo(_) => 17,
        Valor::Opcao(..) => 133,
        Valor::Mapa(..) => 134,
        Valor::Int(t, _) | Valor::Vetor(t, _) | Valor::Hash(t, _) | Valor::Lista(t, ..) | Valor::Classe(t, ..) => *t,
    }
}
fn valor(o: &mut Vec<u8>, v: &Valor, esperado: Option<u8>) -> Res<()> {
    if let Some(t) = esperado {
        if t != tipo(v) { return Err(format!("item do tipo {} em lista do tipo {t}", tipo(v))); }
    }
    match v {
        Valor::Vazio => {}
        Valor::Bool(b) => o.push(*b as u8),
        Valor::Int(t, x) => {
            let n = match t { 2 | 3 | 135 => 1, 4 | 5 => 2, 6 | 7 => 4, _ => 8 };
            let (min, max) = if matches!(t, 2 | 4 | 6 | 8) { (-(1i128 << (8 * n - 1)), (1i128 << (8 * n - 1)) - 1) } else { (0, (1i128 << (8 * n)) - 1) };
            if *x < min || *x > max { return Err(format!("{x} não cabe no tipo {t}")); }
            o.extend(&x.to_le_bytes()[..n]);
        }
        Valor::F32(x) => o.extend(x.to_le_bytes()),
        Valor::Vetor(_, x) => x.iter().for_each(|x| o.extend(x.to_le_bytes())),
        Valor::Rgba(x) => o.extend(x),
        Valor::Texto(s) => texto(o, s)?,
        Valor::Hash(_, h) => o.extend(h.to_le_bytes()),
        Valor::HashLongo(h) => o.extend(h.to_le_bytes()),
        Valor::Lista(_, i, x) => {
            o.push(*i);
            com_tamanho(o, |o| {
                o.extend((x.len() as u32).to_le_bytes());
                x.iter().try_for_each(|v| valor(o, v, Some(*i)))
            })?;
        }
        Valor::Classe(_, c, x) => {
            o.extend(c.to_le_bytes());
            if *c != 0 {
                com_tamanho(o, |o| {
                    o.extend((x.len() as u16).to_le_bytes());
                    x.iter().try_for_each(|c| campo(o, c))
                })?;
            }
        }
        Valor::Opcao(i, x) => {
            o.extend([*i, x.is_some() as u8]);
            if let Some(x) = x { valor(o, x, Some(*i))?; }
        }
        Valor::Mapa(k, i, x) => {
            o.extend([*k, *i]);
            com_tamanho(o, |o| {
                o.extend((x.len() as u32).to_le_bytes());
                x.iter().try_for_each(|(a, b)| { valor(o, a, Some(*k))?; valor(o, b, Some(*i)) })
            })?;
        }
    }
    Ok(())
}
fn campo(o: &mut Vec<u8>, c: &Campo) -> Res<()> {
    o.extend(c.hash.to_le_bytes());
    o.push(tipo(&c.v));
    valor(o, &c.v, None)
}
pub fn gravar(b: &Bin) -> Res<Vec<u8>> {
    let mut o = b"PROP".to_vec();
    o.extend(b.versao.to_le_bytes());
    if b.versao >= 2 {
        o.extend((b.links.len() as u32).to_le_bytes());
        b.links.iter().try_for_each(|l| texto(&mut o, l))?;
    }
    o.extend((b.entradas.len() as u32).to_le_bytes());
    b.entradas.iter().for_each(|e| o.extend(e.classe.to_le_bytes()));
    for e in &b.entradas {
        com_tamanho(&mut o, |o| {
            o.extend(e.hash.to_le_bytes());
            o.extend((e.campos.len() as u16).to_le_bytes());
            e.campos.iter().try_for_each(|c| campo(o, c))
        })?;
    }
    o.extend(&b.cauda);
    Ok(o)
}
