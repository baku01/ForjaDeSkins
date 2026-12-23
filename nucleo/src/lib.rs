//! Núcleo da Forja de Skins: controle de cada byte dos formatos do LoL.
pub mod anm;
pub mod bin;
pub mod contato;
pub mod fisica;
pub mod hash;
pub mod leitor;
pub mod malha;
pub mod pintura;
pub mod pose;
pub mod skl;
pub mod skn;
pub mod tex;
pub mod wad;
#[cfg(feature = "python")]
mod py;

pub type Res<T> = Result<T, String>;
