//! Executável sem Python: listar/extrair WAD, mostrar BIN e provar que a regravação é idêntica.
use forja_nucleo::{bin, hash, leitor::em_bytes, skl, skn, tex, wad, Res};
use std::{collections::HashMap, fs, io::{BufRead, BufReader, Read, Seek, SeekFrom}, path::Path};

fn e<T, E: std::fmt::Display>(r: Result<T, E>) -> Res<T> { r.map_err(|x| x.to_string()) }

fn indice(p: &str) -> Res<(fs::File, Vec<wad::Bloco>)> {
    let mut f = e(fs::File::open(p))?;
    let mut cab = vec![0; 272];
    e(f.read_exact(&mut cab))?;
    let n = u32::from_le_bytes(cab[268..272].try_into().unwrap()) as usize;
    cab.resize(272 + 32 * n, 0);
    e(f.read_exact(&mut cab[272..]))?;
    Ok((f, wad::indice(&cab)?))
}
fn nomes(p: &str, w: &[wad::Bloco]) -> Res<HashMap<u64, String>> {
    let quer: std::collections::HashSet<u64> = w.iter().map(|b| b.hash).collect();
    let mut r = HashMap::new();
    for l in BufReader::new(e(fs::File::open(p))?).lines() {
        let l = e(l)?;
        if let Some((h, n)) = l.split_once(' ') {
            if let Ok(h) = u64::from_str_radix(h, 16) {
                if quer.contains(&h) { r.insert(h, n.to_string()); }
            }
        }
    }
    Ok(r)
}
fn roda(a: &[&str]) -> Res<()> {
    match a {
        ["listar", w, h] => {
            let (_, b) = indice(w)?;
            let n = nomes(h, &b)?;
            for b in b { println!("{:016x} {:>10} {}", b.hash, b.tamanho, n.get(&b.hash).map_or("?", |s| s)); }
        }
        ["extrair", w, h, filtro, saida] => {
            let (mut f, b) = indice(w)?;
            let n = nomes(h, &b)?;
            let mut c = 0;
            for b in &b {
                let Some(nome) = n.get(&b.hash).filter(|x| x.contains(&filtro.to_lowercase())) else { continue };
                if nome.split('/').any(|p| p == "..") || nome.starts_with('/') { return Err(format!("caminho suspeito: {nome}")); }
                let mut raw = vec![0; b.comprimido];
                e(f.seek(SeekFrom::Start(b.pos as u64)))?;
                e(f.read_exact(&mut raw))?;
                let p = Path::new(saida).join(nome);
                e(fs::create_dir_all(p.parent().unwrap()))?;
                e(fs::write(p, wad::abrir(b, &raw)?))?;
                c += 1;
            }
            println!("{c} arquivos em {saida}");
        }
        ["bin", p] => {
            let b = bin::ler(&e(fs::read(p))?)?;
            println!("{b:#?}");
        }
        ["hash", s] => println!("fnv1a {:08x}  elf {:08x}  xxh64 {:016x}", hash::fnv1a(s), hash::elf(s), hash::caminho(s)),
        ["provar", arqs @ ..] => {
            for p in arqs {
                let d = e(fs::read(p))?;
                let ok = match Path::new(p).extension().and_then(|x| x.to_str()) {
                    Some("bin") => bin::gravar(&bin::ler(&d)?)? == d,
                    Some("skn") => skn::gravar(&skn::ler(&d)?).map(|n| n.len() == d.len() && n[200..220] == d[200..220])?,
                    Some("skl") => { let s = skl::ler(&d)?; let z = skl::acrescentar(&d, &[], &[])?; em_bytes(&s.ossos[0].local).len() == 40 && z.len() == d.len().next_multiple_of(4) }
                    Some("tex") => tex::ler(&d).is_ok(),
                    _ => return Err(format!("sem prova para {p}")),
                };
                println!("{} {p}", if ok { "ok  " } else { "FALHA" });
            }
        }
        _ => return Err("uso: forja-nucleo listar <wad> <hashes> | extrair <wad> <hashes> <trecho> <saída> | bin <arq> | hash <texto> | provar <arqs>".into()),
    }
    Ok(())
}
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    if let Err(e) = roda(&a.iter().map(String::as_str).collect::<Vec<_>>()) {
        eprintln!("erro: {e}");
        std::process::exit(1);
    }
}
