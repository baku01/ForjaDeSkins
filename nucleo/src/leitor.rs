//! Cursor little-endian com erro em vez de pânico quando o arquivo acaba.
use crate::Res;

pub struct Leitor<'a> {
    pub d: &'a [u8],
    pub o: usize,
}

macro_rules! num {
    ($($f:ident $t:ty),*) => {$(pub fn $f(&mut self) -> Res<$t> {
        Ok(<$t>::from_le_bytes(self.bytes(std::mem::size_of::<$t>())?.try_into().unwrap()))
    })*};
}

impl<'a> Leitor<'a> {
    pub fn novo(d: &'a [u8]) -> Self {
        Self { d, o: 0 }
    }
    pub fn em(d: &'a [u8], o: usize) -> Self {
        Self { d, o }
    }
    pub fn bytes(&mut self, n: usize) -> Res<&'a [u8]> {
        let f = self.o.checked_add(n).filter(|f| *f <= self.d.len())
            .ok_or_else(|| format!("fim do arquivo em {:#x} (+{n})", self.o))?;
        let r = &self.d[self.o..f];
        self.o = f;
        Ok(r)
    }
    num!(u8 u8, i8 i8, u16 u16, i16 i16, u32 u32, i32 i32, u64 u64, i64 i64, f32 f32);
    pub fn vec<const N: usize>(&mut self) -> Res<[f32; N]> {
        let mut r = [0.; N];
        for x in &mut r {
            *x = self.f32()?;
        }
        Ok(r)
    }
    pub fn cstr(&mut self) -> Res<String> {
        let mut v = vec![];
        loop {
            match self.u8()? {
                0 => return Ok(String::from_utf8_lossy(&v).into_owned()),
                b => v.push(b),
            }
        }
    }
}

pub fn f32s(d: &[u8]) -> Vec<f32> {
    d.chunks_exact(4).map(|c| f32::from_le_bytes(c.try_into().unwrap())).collect()
}
pub fn i32s(d: &[u8]) -> Vec<i32> {
    d.chunks_exact(4).map(|c| i32::from_le_bytes(c.try_into().unwrap())).collect()
}
pub fn u32s(d: &[u8]) -> Vec<u32> {
    d.chunks_exact(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect()
}
pub fn em_bytes(v: &[f32]) -> Vec<u8> {
    v.iter().flat_map(|x| x.to_le_bytes()).collect()
}
/// Escreve `v` por cima de `b` a partir de `o`.
pub fn por(b: &mut [u8], o: usize, v: &[u8]) {
    b[o..o + v.len()].copy_from_slice(v);
}
