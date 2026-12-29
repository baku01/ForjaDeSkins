//! Ponte para Python. Vetores trafegam como bytes (`np.frombuffer`), sem cópia por elemento.
use crate::{anm, bin, bin::Valor, contato, fisica, hash, leitor::*, malha, pintura, pose, skl, skn, tex, wad};
use pyo3::{exceptions::PyValueError, prelude::*, types::{PyBytes, PyList}};

fn er(e: String) -> PyErr { PyValueError::new_err(e) }

/// Nó de BIN. `tipo` é o código do formato; `dado` depende dele (veja docs/FORMATOS.md).
#[pyclass(module = "forja", get_all, set_all)]
struct Campo { hash: u32, tipo: u8, classe: u32, chave: u8, item: u8, dado: Py<PyAny> }

#[pymethods]
impl Campo {
    #[new]
    #[pyo3(signature = (hash, tipo, dado, classe=0, chave=0, item=0))]
    fn novo(hash: u32, tipo: u8, dado: Py<PyAny>, classe: u32, chave: u8, item: u8) -> Self { Self { hash, tipo, classe, chave, item, dado } }
    fn __repr__(&self, py: Python) -> String { format!("<Campo {:08x} tipo={} classe={:08x} {}>", self.hash, self.tipo, self.classe, self.dado.bind(py)) }
    /// Cópia independente de toda a subárvore.
    fn copiar(&self, py: Python) -> PyResult<Self> { let v = de_campo(py, self)?; campo(py, self.hash, &v) }
}

fn no(py: Python, hash: u32, tipo: u8, dado: Py<PyAny>, classe: u32, chave: u8, item: u8) -> PyResult<Campo> { let _ = py; Ok(Campo { hash, tipo, classe, chave, item, dado }) }
fn campo(py: Python, h: u32, v: &Valor) -> PyResult<Campo> {
    let t = bin::tipo(v);
    match v {
        Valor::Lista(_, i, x) => no(py, h, t, lista(py, x.iter().map(|v| solto(py, v)))?, 0, 0, *i),
        Valor::Classe(_, c, x) => no(py, h, t, lista(py, x.iter().map(|c| Ok(Py::new(py, campo(py, c.hash, &c.v)?)?.into_any())))?, *c, 0, 0),
        Valor::Opcao(i, x) => no(py, h, t, match x { Some(x) => solto(py, x)?, None => py.None() }, 0, 0, *i),
        Valor::Mapa(k, i, x) => no(py, h, t, lista(py, x.iter().map(|(a, b)| Ok((solto(py, a)?, solto(py, b)?).into_pyobject(py)?.into_any().unbind())))?, 0, *k, *i),
        _ => no(py, h, t, solto(py, v)?, 0, 0, 0),
    }
}
fn lista(py: Python, it: impl Iterator<Item = PyResult<Py<PyAny>>>) -> PyResult<Py<PyAny>> {
    Ok(PyList::new(py, it.collect::<PyResult<Vec<_>>>()?)?.into_any().unbind())
}
fn solto(py: Python, v: &Valor) -> PyResult<Py<PyAny>> {
    Ok(match v {
        Valor::Vazio => py.None(),
        Valor::Bool(b) => b.into_pyobject(py)?.to_owned().into_any().unbind(),
        Valor::Int(_, x) => x.into_pyobject(py)?.into_any().unbind(),
        Valor::F32(x) => x.into_pyobject(py)?.into_any().unbind(),
        Valor::Vetor(_, x) => x.into_pyobject(py)?.into_any().unbind(),
        Valor::Rgba(x) => x.map(|a| a as u32).to_vec().into_pyobject(py)?.into_any().unbind(),
        Valor::Texto(x) => x.into_pyobject(py)?.into_any().unbind(),
        Valor::Hash(_, x) => x.into_pyobject(py)?.into_any().unbind(),
        Valor::HashLongo(x) => (*x, true).into_pyobject(py)?.into_any().unbind(),
        _ => Py::new(py, campo(py, 0, v)?)?.into_any(),
    })
}
fn de(t: u8, d: &Bound<PyAny>) -> PyResult<Valor> {
    Ok(match t {
        0 => Valor::Vazio,
        1 => Valor::Bool(d.extract()?),
        2..=9 | 18 | 135 => Valor::Int(t, d.extract()?),
        10 => Valor::F32(d.extract()?),
        11..=14 => {
            let v: Vec<f32> = d.extract()?;
            if v.len() != [2, 3, 4, 16][t as usize - 11] { return Err(er(format!("vetor de {} no tipo {t}", v.len()))); }
            Valor::Vetor(t, v)
        }
        15 => Valor::Rgba(d.extract::<Vec<u8>>()?.try_into().map_err(|_| er("RGBA precisa de 4".into()))?),
        16 => Valor::Texto(d.extract()?),
        17 => match d.extract::<(u64, bool)>() { Ok((x, _)) => Valor::HashLongo(x), _ => Valor::Hash(t, d.extract()?) },
        132 => Valor::Hash(t, d.extract()?),
        _ => { let c = d.cast::<Campo>().map_err(|_| er(format!("tipo {t} pede um Campo")))?.borrow(); de_campo(d.py(), &c)? }
    })
}
fn de_campo(py: Python, c: &Campo) -> PyResult<Valor> {
    let d = c.dado.bind(py);
    Ok(match c.tipo {
        128 | 129 => Valor::Lista(c.tipo, c.item, d.try_iter()?.map(|x| de(c.item, &x?)).collect::<PyResult<_>>()?),
        130 | 131 => Valor::Classe(c.tipo, c.classe, if c.classe == 0 { vec![] } else { campos(d)? }),
        133 => Valor::Opcao(c.item, if d.is_none() { None } else { Some(Box::new(de(c.item, d)?)) }),
        134 => Valor::Mapa(c.chave, c.item, d.try_iter()?.map(|x| {
            let x = x?;
            Ok((de(c.chave, &x.get_item(0)?)?, de(c.item, &x.get_item(1)?)?))
        }).collect::<PyResult<_>>()?),
        t => de(t, d)?,
    })
}
fn campos(d: &Bound<PyAny>) -> PyResult<Vec<bin::Campo>> {
    d.try_iter()?.map(|x| {
        let x = x?;
        let c = x.cast::<Campo>().map_err(|_| er("esperava Campo".into()))?.borrow();
        Ok(bin::Campo { hash: c.hash, v: de_campo(d.py(), &c)? })
    }).collect()
}
type Entradas = Vec<(u32, u32, Py<PyAny>)>;
#[pyfunction]
fn bin_ler(py: Python, d: &[u8]) -> PyResult<(u32, Vec<String>, Entradas, Py<PyBytes>)> {
    let b = bin::ler(d).map_err(er)?;
    let e = b.entradas.iter().map(|e| Ok((e.hash, e.classe, lista(py, e.campos.iter().map(|c| Ok(Py::new(py, campo(py, c.hash, &c.v)?)?.into_any())))?))).collect::<PyResult<_>>()?;
    Ok((b.versao, b.links, e, PyBytes::new(py, &b.cauda).unbind()))
}
#[pyfunction]
fn bin_gravar(py: Python, versao: u32, links: Vec<String>, e: Entradas, cauda: &[u8]) -> PyResult<Py<PyBytes>> {
    let entradas = e.iter().map(|(hash, classe, c)| Ok(bin::Entrada { hash: *hash, classe: *classe, campos: campos(c.bind(py))? })).collect::<PyResult<_>>()?;
    let b = bin::Bin { versao, links, entradas, cauda: cauda.to_vec() };
    let d = bin::gravar(&b).map_err(er)?;
    if bin::ler(&d).map_err(er)?.entradas.len() != b.entradas.len() { return Err(er("BIN regravado não confere".into())); }
    Ok(PyBytes::new(py, &d).unbind())
}

#[pyfunction]
fn wad_indice(d: &[u8]) -> PyResult<Vec<(u64, usize, usize, usize, u8)>> {
    Ok(wad::indice(d).map_err(er)?.iter().map(|b| (b.hash, b.pos, b.comprimido, b.tamanho, b.tipo)).collect())
}
#[pyfunction]
fn wad_abrir<'p>(py: Python<'p>, b: (u64, usize, usize, usize, u8), raw: &[u8]) -> PyResult<Bound<'p, PyBytes>> {
    let b = wad::Bloco { hash: b.0, pos: b.1, comprimido: b.2, tamanho: b.3, tipo: b.4 };
    Ok(PyBytes::new(py, &wad::abrir(&b, raw).map_err(er)?))
}
#[pyfunction]
fn wad_descomprimir<'p>(py: Python<'p>, tipo: u8, raw: &[u8], tamanho: u32) -> PyResult<Bound<'p, PyBytes>> {
    Ok(PyBytes::new(py, &wad::descomprimir(tipo, raw, tamanho as usize).map_err(er)?))
}
#[pyfunction]
fn wad_montar<'p>(py: Python<'p>, itens: Vec<(u64, Vec<u8>)>) -> PyResult<Bound<'p, PyBytes>> { Ok(PyBytes::new(py, &wad::montar(itens).map_err(er)?)) }

type SubPy = (String, u32, u32, u32, u32);
#[pyfunction]
fn skn_ler<'p>(py: Python<'p>, d: &[u8]) -> PyResult<(Vec<SubPy>, u32, u32, usize, Bound<'p, PyBytes>, Bound<'p, PyBytes>, Bound<'p, PyBytes>)> {
    let s = skn::ler(d).map_err(er)?;
    let b = |x: &[u8]| PyBytes::new(py, x);
    Ok((s.subs.iter().map(|s| (s.nome.clone(), s.faixa[0], s.faixa[1], s.faixa[2], s.faixa[3])).collect(), s.flags, s.tipo, s.tam, b(&s.idx), b(&s.v), b(&s.cauda)))
}
#[pyfunction]
fn skn_gravar<'p>(py: Python<'p>, subs: Vec<SubPy>, flags: u32, tipo: u32, tam: usize, idx: &[u8], v: &[u8], cauda: &[u8]) -> PyResult<Bound<'p, PyBytes>> {
    let subs = subs.into_iter().map(|s| skn::Sub { nome: s.0, faixa: [s.1, s.2, s.3, s.4] }).collect();
    Ok(PyBytes::new(py, &skn::gravar(&skn::Skn { subs, flags, tipo, tam, idx: idx.to_vec(), v: v.to_vec(), cauda: cauda.to_vec() }).map_err(er)?))
}
type OssoPy = (String, i16, u32, [f32; 10], [f32; 10]);
#[pyfunction]
fn skl_ler(d: &[u8]) -> PyResult<(Vec<OssoPy>, Vec<u16>)> {
    let s = skl::ler(d).map_err(er)?;
    Ok((s.ossos.into_iter().map(|o| (o.nome, o.pai, o.hash, o.local, o.inversa)).collect(), s.influencias))
}
#[pyfunction]
fn skl_acrescentar<'p>(py: Python<'p>, d: &[u8], novos: Vec<(String, i16, [f32; 10], [f32; 10])>, liberar: Vec<u16>) -> PyResult<Bound<'p, PyBytes>> {
    Ok(PyBytes::new(py, &skl::acrescentar(d, &novos, &liberar).map_err(er)?))
}
#[pyfunction]
#[pyo3(signature = (d, ossos, reta=false))]
fn anm_ler<'p>(py: Python<'p>, d: &[u8], ossos: Vec<(u32, [f32; 10])>, reta: bool) -> PyResult<(usize, f32, Bound<'p, PyBytes>, Bound<'p, PyBytes>, Bound<'p, PyBytes>, Vec<bool>)> {
    let a = anm::ler(d, &ossos, reta).map_err(er)?;
    let b = |x: &[f32]| PyBytes::new(py, &em_bytes(x));
    Ok((a.quadros, a.fps, b(&a.t), b(&a.r), b(&a.s), a.tem))
}
#[pyfunction]
#[allow(clippy::type_complexity)]
fn anm_chaves(d: &[u8]) -> PyResult<Option<(u32, u32, f32, f32, Vec<f32>, Vec<u32>, Vec<u16>, Vec<u8>, Vec<f32>)>> {
    Ok(anm::chaves(d).map_err(er)?.map(|(v, m, t, f, e, h, k)| {
        (v, m, t, f, e.to_vec(), h, k.iter().map(|x| x.0).collect(), k.iter().map(|x| x.1).collect(), k.iter().map(|x| x.2).collect())
    }))
}
#[pyfunction]
fn anm_gravar<'p>(py: Python<'p>, n: usize, fps: f32, hashes: Vec<u32>, t: &[u8], r: &[u8], s: &[u8]) -> PyResult<Bound<'p, PyBytes>> {
    Ok(PyBytes::new(py, &anm::gravar(n, fps, &hashes, &f32s(t), &f32s(r), &f32s(s)).map_err(er)?))
}
#[pyfunction]
fn tex_ler<'p>(py: Python<'p>, d: &[u8]) -> PyResult<(usize, usize, u8, Bound<'p, PyBytes>)> {
    let (w, h, x) = tex::ler(d).map_err(er)?;
    Ok((w, h, d[9], PyBytes::new(py, &x)))
}
#[pyfunction]
fn tex_gravar<'p>(py: Python<'p>, rgba: &[u8], w: usize, h: usize, modelo: &[u8]) -> PyResult<Bound<'p, PyBytes>> {
    Ok(PyBytes::new(py, &tex::gravar(rgba, w, h, modelo).map_err(er)?))
}
#[pyfunction]
fn deformar<'p>(py: Python<'p>, pos: &[u8], ossos: &[u8], pesos: &[u8], m: &[u8], j: usize) -> Bound<'p, PyBytes> {
    PyBytes::new(py, &em_bytes(&pose::deformar(&f32s(pos), &i32s(ossos), &f32s(pesos), &f32s(m), j)))
}
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn simular<'p>(py: Python<'p>, alvo: &[u8], np: usize, cadeias: Vec<(usize, usize)>, mola: Vec<f32>, freio: Vec<f32>, raio: Vec<f32>, caps: &[u8], rc: Vec<f32>,
               eixo: &[u8], vento: &[u8], fps: f32, passos: usize, gravidade: [f32; 3], elasticidade: f32, ciclo: bool, aquecimento: usize, giro: f32) -> PyResult<Bound<'p, PyBytes>> {
    let q = fisica::Param { fps, passos, gravidade, elasticidade, ciclo, aquecimento, giro };
    Ok(PyBytes::new(py, &em_bytes(&fisica::simular(&f32s(alvo), np, &cadeias, &mola, &freio, &raio, &f32s(caps), &rc, &f32s(eixo), &f32s(vento), &q).map_err(er)?)))
}
#[pyfunction]
fn penetrar<'p>(py: Python<'p>, p: &[u8], c: &[u8], n: &[u8], k: usize, m: usize, alcance: f32) -> Bound<'p, PyBytes> {
    PyBytes::new(py, &em_bytes(&contato::contato(&f32s(p), &f32s(c), &f32s(n), k, m, alcance)))
}
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn simplificar<'p>(py: Python<'p>, p: &[u8], tri: &[u8], attr: &[u8], k: usize, trava: &[u8], alvo: usize, erro: f64) -> Bound<'p, PyBytes> {
    let r = malha::simplificar(&f32s(p), &i32s(tri), &f32s(attr), k, trava, alvo, erro);
    PyBytes::new(py, &r.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>())
}
#[pyfunction]
fn ruido<'p>(py: Python<'p>, p: &[u8], escala: f64, oitavas: usize, semente: i64, cristas: bool) -> Bound<'p, PyBytes> {
    PyBytes::new(py, &em_bytes(&pintura::ruido(&f32s(p), escala, oitavas, semente, cristas)))
}
#[pyfunction]
fn rasterizar<'p>(py: Python<'p>, uv: &[u8], tri: &[u8], a: &[u8], k: usize, tam: usize, borda: f64) -> PyResult<(Bound<'p, PyBytes>, Bound<'p, PyBytes>)> {
    let (uv, tri, a) = (f32s(uv), i32s(tri), f32s(a));
    if tri.iter().any(|t| *t < 0 || *t as usize * 2 + 1 >= uv.len() || (*t as usize + 1) * k > a.len()) { return Err(er("triângulo fora da malha".into())); }
    let (i, d) = pintura::rasterizar(&uv, &tri, &a, k, tam, borda);
    Ok((PyBytes::new(py, &em_bytes(&i)), PyBytes::new(py, &d.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>())))
}
#[pyfunction]
fn desfocar<'p>(py: Python<'p>, a: &[u8], w: usize, c: usize, s: f64) -> Bound<'p, PyBytes> { PyBytes::new(py, &em_bytes(&pintura::desfocar(&f32s(a), w, c, s))) }
#[pyfunction]
fn fnv1a(s: &str) -> u32 { hash::fnv1a(s) }
#[pyfunction]
fn elf(s: &str) -> u32 { hash::elf(s) }
#[pyfunction]
fn hash_caminho(s: &str) -> u64 { hash::caminho(s) }

/// Corpo posado com a grade de busca pronta (`contato::Grade`).
#[pyclass]
struct Grade(contato::Grade);

#[pymethods]
impl Grade {
    #[new]
    #[pyo3(signature = (c, n, quadros, m, alcance, limite=None))]
    fn new(c: &[u8], n: &[u8], quadros: usize, m: usize, alcance: f32, limite: Option<usize>) -> Self {
        let (c, n) = (f32s(c), f32s(n));
        Grade(match limite {
            Some(bytes) => contato::Grade::limitada(c, n, quadros, m, alcance, bytes),
            None => contato::Grade::nova(c, n, quadros, m, alcance),
        })
    }

    fn penetrar<'p>(&self, py: Python<'p>, p: &[u8], k: usize) -> Bound<'p, PyBytes> {
        PyBytes::new(py, &em_bytes(&self.0.consultar(&f32s(p), k)))
    }
}

#[pymodule]
fn forja_nucleo(m: &Bound<PyModule>) -> PyResult<()> {
    m.add_class::<Campo>()?;
    m.add_class::<Grade>()?;
    macro_rules! f { ($($x:ident),*) => { $(m.add_function(wrap_pyfunction!($x, m)?)?;)* } }
    f!(bin_ler, bin_gravar, wad_indice, wad_abrir, wad_descomprimir, wad_montar, skn_ler, skn_gravar, skl_ler, skl_acrescentar, anm_ler, anm_chaves, anm_gravar,
       tex_ler, tex_gravar, ruido, rasterizar, desfocar, deformar, simular, penetrar, simplificar, fnv1a, elf, hash_caminho);
    Ok(())
}
