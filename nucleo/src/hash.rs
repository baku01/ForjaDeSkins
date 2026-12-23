//! Hashes que o jogo usa para nomes.
use xxhash_rust::{xxh3::xxh3_64, xxh64::xxh64};

/// Campos, classes, submeshes e clipes de BIN.
pub fn fnv1a(s: &str) -> u32 {
    s.to_lowercase().bytes().fold(0x811c9dc5, |h, b| (h ^ b as u32).wrapping_mul(0x01000193))
}
/// Ossos em SKL/ANM.
pub fn elf(s: &str) -> u32 {
    let mut h: u32 = 0;
    for b in s.to_lowercase().bytes() {
        h = (h << 4).wrapping_add(b as u32);
        let t = h & 0xF000_0000;
        if t != 0 {
            h ^= t >> 24;
        }
        h &= !t;
    }
    h
}
/// Caminhos dentro do WAD e campos File de BIN.
pub fn caminho(s: &str) -> u64 {
    xxh64(s.to_lowercase().as_bytes(), 0)
}
pub fn soma(d: &[u8]) -> u64 {
    xxh3_64(d)
}
