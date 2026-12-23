//! WAD v1–3 (leitura) e v3.3 (escrita). O arquivo do jogo só é aberto para leitura.
use crate::{hash, leitor::Leitor, Res};
use std::io::Read;

#[derive(Clone, Debug)]
pub struct Bloco {
    pub hash: u64,
    pub pos: usize,
    pub comprimido: usize,
    pub tamanho: usize,
    pub tipo: u8,
}

/// Lê só o índice; `cab` precisa conter cabeçalho + tabela.
pub fn indice(cab: &[u8]) -> Res<Vec<Bloco>> {
    let mut r = Leitor::novo(cab);
    if r.bytes(2)? != b"RW" {
        return Err("não é WAD".into());
    }
    let maior = r.u8()?;
    r.u8()?;
    match maior {
        1 => {}
        2 => { r.bytes(84)?; r.u64()?; }
        3 => { r.bytes(256)?; r.u64()?; }
        v => return Err(format!("WAD v{v} não suportado")),
    }
    if maior < 3 {
        r.u32()?;
    }
    let n = r.u32()?;
    (0..n).map(|_| {
        let b = Bloco { hash: r.u64()?, pos: r.u32()? as usize, comprimido: r.u32()? as usize, tamanho: r.u32()? as usize, tipo: r.u8()? & 15 };
        r.bytes(if maior >= 2 { 11 } else { 3 })?;
        Ok(b)
    }).collect()
}

pub fn abrir(b: &Bloco, raw: &[u8]) -> Res<Vec<u8>> {
    let e = |x: std::io::Error| format!("bloco {:016x}: {x}", b.hash);
    match b.tipo {
        0 => Ok(raw.to_vec()),
        1 => {
            let mut v = vec![];
            flate2::read::GzDecoder::new(raw).read_to_end(&mut v).map_err(e)?;
            Ok(v)
        }
        3 | 4 => {
            // subblocos: quadros Zstd concatenados, às vezes precedidos de dados crus
            if raw.starts_with(&[0x28, 0xb5, 0x2f, 0xfd]) {
                zstd::stream::decode_all(raw).map_err(e)
            } else if raw.len() == b.tamanho {
                Ok(raw.to_vec())
            } else {
                let i = raw.windows(4).position(|w| w == [0x28, 0xb5, 0x2f, 0xfd]).ok_or("bloco Zstd sem quadro")?;
                let mut v = raw[..i].to_vec();
                v.extend(zstd::stream::decode_all(&raw[i..]).map_err(e)?);
                Ok(v)
            }
        }
        t => Err(format!("bloco {:016x}: compressão {t} não suportada", b.hash)),
    }
}

/// (hash do caminho, dados) -> WAD 3.3 completo.
pub fn montar(mut itens: Vec<(u64, Vec<u8>)>) -> Res<Vec<u8>> {
    itens.sort_by_key(|x| x.0);
    let mut cab = b"RW\x03\x03".to_vec();
    cab.resize(268, 0);
    cab.extend((itens.len() as u32).to_le_bytes());
    let mut pos = 272 + 32 * itens.len();
    let mut corpo = vec![];
    for (h, d) in &itens {
        // áudio fica sem compressão, como nos arquivos da Riot
        let cru = d.starts_with(b"BKHD");
        let z = if cru { d.clone() } else { zstd::bulk::compress(d, 9).map_err(|e| e.to_string())? };
        cab.extend(h.to_le_bytes());
        for x in [pos, z.len(), d.len()] {
            cab.extend(u32::try_from(x).map_err(|_| "WAD acima de 4 GB")?.to_le_bytes());
        }
        cab.extend([if cru { 0 } else { 3 }, 0, 0, 0]);
        cab.extend(hash::soma(&z).to_le_bytes());
        pos += z.len();
        corpo.extend(z);
    }
    cab.extend(corpo);
    Ok(cab)
}
