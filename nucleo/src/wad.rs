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

// Quadros Zstd concatenados, às vezes precedidos de dados crus. None indica um bloco todo cru.
fn inicio_zstd(raw: &[u8], tamanho: usize) -> Res<Option<usize>> {
    const ZSTD: [u8; 4] = [0x28, 0xb5, 0x2f, 0xfd];
    if raw.starts_with(&ZSTD) {
        Ok(Some(0))
    } else if raw.len() == tamanho {
        Ok(None)
    } else {
        let i = raw.windows(4).position(|w| w == ZSTD).ok_or("bloco Zstd sem quadro")?;
        Ok(Some(i))
    }
}

/// No WAD instalado, o tamanho declarado só ajuda a distinguir dados crus de quadros Zstd.
pub fn abrir(b: &Bloco, raw: &[u8]) -> Res<Vec<u8>> {
    let e = |x: std::io::Error| format!("bloco {:016x}: {x}", b.hash);
    match b.tipo {
        0 => Ok(raw.to_vec()),
        1 => {
            let mut v = vec![];
            flate2::read::GzDecoder::new(raw).read_to_end(&mut v).map_err(e)?;
            Ok(v)
        }
        3 | 4 => match inicio_zstd(raw, b.tamanho)? {
            Some(0) => zstd::stream::decode_all(raw).map_err(e),
            None => Ok(raw.to_vec()),
            Some(i) => {
                let mut v = raw[..i].to_vec();
                v.extend(zstd::stream::decode_all(&raw[i..]).map_err(e)?);
                Ok(v)
            }
        },
        t => Err(format!("bloco {:016x}: compressão {t} não suportada", b.hash)),
    }
}

const TAMANHO: &str = "tamanho diferente do declarado";

// Um único limite para o prefixo e todos os quadros. O byte a mais distingue fim exato de excesso.
fn limitado(prefixo: &[u8], leitor: impl Read, tamanho: usize) -> Res<Vec<u8>> {
    let falta = tamanho.checked_sub(prefixo.len()).ok_or(TAMANHO)?;
    let mut v = prefixo.to_vec();
    leitor.take((falta as u64).saturating_add(1)).read_to_end(&mut v).map_err(|e| e.to_string())?;
    if v.len() != tamanho { return Err(TAMANHO.into()); }
    Ok(v)
}

/// Na importação, a saída tem de caber no tamanho declarado e preenchê-lo por inteiro.
pub fn descomprimir(tipo: u8, raw: &[u8], tamanho: usize) -> Res<Vec<u8>> {
    match tipo {
        0 if raw.len() == tamanho => Ok(raw.to_vec()),
        0 => Err(TAMANHO.into()),
        1 => limitado(&[], flate2::read::GzDecoder::new(raw), tamanho),
        3 | 4 => {
            let Some(i) = inicio_zstd(raw, tamanho)? else { return Ok(raw.to_vec()); };
            let z = zstd::stream::read::Decoder::with_buffer(&raw[i..]).map_err(|e| e.to_string())?;
            limitado(&raw[..i], z, tamanho)
        }
        t => Err(format!("compressão {t} não suportada")),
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

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn para_no_primeiro_byte_excedente() {
        let mut leitor = std::io::repeat(0).take(64 << 20);
        assert_eq!(limitado(b"abc", &mut leitor, 1000).unwrap_err(), TAMANHO);
        assert_eq!((64 << 20) - leitor.limit(), 1001 - 3);
        assert_eq!(limitado(b"abc", &mut leitor, 2).unwrap_err(), TAMANHO);
        assert_eq!((64 << 20) - leitor.limit(), 1001 - 3);
    }

    #[test]
    fn quadros_concatenados_com_prefixo() {
        let z = zstd::bulk::compress(b"xyz", 1).unwrap();
        let d = [b"abc".as_slice(), &z, &z].concat();
        for tipo in [3, 4] {
            assert_eq!(descomprimir(tipo, &d, 9).unwrap(), b"abcxyzxyz");
            for tamanho in [2, 3, 6, 8, 10] {
                assert_eq!(descomprimir(tipo, &d, tamanho).unwrap_err(), TAMANHO);
            }
            assert!(descomprimir(tipo, &d[..d.len() - 1], 9).is_err());
            // Com limite curto, o erro de tamanho precisa vir antes de ler o próximo quadro inválido.
            let corrompido = [&z[..], b"lixo"].concat();
            assert_eq!(descomprimir(tipo, &corrompido, 1).unwrap_err(), TAMANHO);
            assert_ne!(descomprimir(tipo, &corrompido, 3).unwrap_err(), TAMANHO);
            assert_eq!(descomprimir(tipo, b"cru", 3).unwrap(), b"cru");
        }
    }
}
