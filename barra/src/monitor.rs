//! Uso do sistema (CPU, memória, GPU e disco) para a barra de cima do estilo Dock.
//! Tudo é lido numa thread própria a cada 2 s; a interface só pega o último valor (`uso`).
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::Duration;
use windows_sys::Win32::Foundation::FILETIME;
use windows_sys::Win32::Storage::FileSystem::GetDiskFreeSpaceExW;
use windows_sys::Win32::System::Performance::*;
use windows_sys::Win32::System::SystemInformation::{GlobalMemoryStatusEx, MEMORYSTATUSEX};
use windows_sys::Win32::System::Threading::GetSystemTimes;

#[derive(Clone, Copy, Default, PartialEq)]
pub struct Uso {
    pub cpu: Option<u8>,
    pub memoria: Option<u8>,
    pub gpu: Option<u8>,
    pub disco: Option<u8>,
}

static ULTIMO: Mutex<Uso> = Mutex::new(Uso { cpu: None, memoria: None, gpu: None, disco: None });
static DETALHE: Mutex<Option<Detalhe>> = Mutex::new(None);
/// Painel do monitor aberto: lê a cada 1 s (fechado, a cada 2 s).
pub static RAPIDO: AtomicBool = AtomicBool::new(false);

pub const HIST: usize = 60;

/// Tudo o que o painel do monitor mostra (o histórico alimenta os gráficos).
#[derive(Clone, Default)]
pub struct Detalhe {
    pub hist: [Vec<u8>; 4],            // cpu, memória, gpu, disco (do mais antigo ao mais novo)
    pub mem_gb: (f32, f32),            // usado, total
    pub disco_gb: (f32, f32),          // livre, total
    pub rede: (f64, f64),              // bytes/s: recebendo, enviando
    pub hist_rede: Vec<f64>,           // recebendo + enviando
    pub sensores: Vec<(String, f32, String)>, // do MSI Afterburner: nome, valor, unidade
    pub afterburner: bool,
}

pub fn detalhe() -> Detalhe {
    DETALHE.lock().ok().and_then(|d| d.clone()).unwrap_or_default()
}
static LIGADO: AtomicBool = AtomicBool::new(false);
static THREAD: AtomicBool = AtomicBool::new(false);

pub fn uso() -> Uso {
    ULTIMO.lock().map(|u| *u).unwrap_or_default()
}

/// Liga ou desliga a leitura (desligada, a thread termina e não gasta nada).
pub fn ligar(sim: bool) {
    LIGADO.store(sim, Ordering::SeqCst);
    if sim && !THREAD.swap(true, Ordering::SeqCst) {
        std::thread::spawn(|| {
            let _ = std::panic::catch_unwind(laco);
            THREAD.store(false, Ordering::SeqCst);
            if LIGADO.load(Ordering::SeqCst) {
                ligar(true); // religaram enquanto esta thread terminava
            }
        });
    }
}

fn laco() {
    let mut cpu_antes: Option<(u64, u64)> = None;
    let mut gpu = Gpu::abrir();
    let mut d = Detalhe::default();
    let mut rede_antes: Option<(u64, u64, std::time::Instant)> = None;
    while LIGADO.load(Ordering::SeqCst) {
        let mut u = Uso::default();
        let agora = tempos_cpu();
        if let (Some((i0, t0)), Some((i1, t1))) = (cpu_antes, agora) {
            if t1 > t0 {
                u.cpu = Some((100 - (i1 - i0) * 100 / (t1 - t0)).min(100) as u8);
            }
        }
        cpu_antes = agora;
        u.memoria = memoria();
        u.disco = disco();
        u.gpu = gpu.as_mut().and_then(|g| g.ler());
        if let Ok(mut m) = ULTIMO.lock() {
            *m = u;
        }
        // painel: histórico, GB, rede e sensores
        for (h, v) in d.hist.iter_mut().zip([u.cpu, u.memoria, u.gpu, u.disco]) {
            h.push(v.unwrap_or(0));
            if h.len() > HIST {
                h.remove(0);
            }
        }
        d.mem_gb = memoria_gb();
        d.disco_gb = disco_gb();
        if let Some((rx, tx)) = bytes_rede() {
            let agora = std::time::Instant::now();
            if let Some((rx0, tx0, t0)) = rede_antes {
                let s = agora.duration_since(t0).as_secs_f64().max(0.1);
                d.rede = (rx.saturating_sub(rx0) as f64 / s, tx.saturating_sub(tx0) as f64 / s);
            }
            rede_antes = Some((rx, tx, agora));
        }
        d.hist_rede.push(d.rede.0 + d.rede.1);
        if d.hist_rede.len() > HIST {
            d.hist_rede.remove(0);
        }
        d.sensores = afterburner().unwrap_or_default();
        d.afterburner = !d.sensores.is_empty();
        if let Ok(mut m) = DETALHE.lock() {
            *m = Some(d.clone());
        }
        let espera = if RAPIDO.load(Ordering::SeqCst) { 1000 } else { 2000 };
        // acorda antes se o painel abrir (não espera 2 s para o primeiro ponto)
        let mut t = 0;
        while t < espera && !(RAPIDO.load(Ordering::SeqCst) && t >= 1000) {
            std::thread::sleep(Duration::from_millis(100));
            t += 100;
        }
    }
}

fn ft(f: &FILETIME) -> u64 {
    ((f.dwHighDateTime as u64) << 32) | f.dwLowDateTime as u64
}

/// (tempo ocioso, tempo total) de todos os núcleos.
fn tempos_cpu() -> Option<(u64, u64)> {
    let z = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
    let (mut ocioso, mut nucleo, mut usuario) = (z, z, z);
    // o tempo de "núcleo" já inclui o ocioso
    (unsafe { GetSystemTimes(&mut ocioso, &mut nucleo, &mut usuario) } != 0).then(|| (ft(&ocioso), ft(&nucleo) + ft(&usuario)))
}

fn memoria() -> Option<u8> {
    let mut m: MEMORYSTATUSEX = unsafe { std::mem::zeroed() };
    m.dwLength = std::mem::size_of::<MEMORYSTATUSEX>() as u32;
    (unsafe { GlobalMemoryStatusEx(&mut m) } != 0).then_some(m.dwMemoryLoad.min(100) as u8)
}

fn memoria_gb() -> (f32, f32) {
    let mut m: MEMORYSTATUSEX = unsafe { std::mem::zeroed() };
    m.dwLength = std::mem::size_of::<MEMORYSTATUSEX>() as u32;
    if unsafe { GlobalMemoryStatusEx(&mut m) } == 0 {
        return (0.0, 0.0);
    }
    let gb = |b: u64| b as f32 / 1_073_741_824.0;
    (gb(m.ullTotalPhys - m.ullAvailPhys), gb(m.ullTotalPhys))
}

fn disco_gb() -> (f32, f32) {
    let raiz = std::env::var("SystemDrive").unwrap_or_else(|_| "C:".into()) + "\\";
    let r: Vec<u16> = raiz.encode_utf16().chain(std::iter::once(0)).collect();
    let (mut livre, mut total, mut livre_total) = (0u64, 0u64, 0u64);
    unsafe { GetDiskFreeSpaceExW(r.as_ptr(), &mut livre, &mut total, &mut livre_total) };
    let gb = |b: u64| b as f32 / 1_073_741_824.0;
    (gb(livre_total), gb(total))
}

/// Bytes recebidos e enviados por todas as placas de rede ligadas (sem as virtuais de loopback).
fn bytes_rede() -> Option<(u64, u64)> {
    use windows_sys::Win32::NetworkManagement::IpHelper::{FreeMibTable, GetIfTable2, MIB_IF_TABLE2};
    unsafe {
        let mut t: *mut MIB_IF_TABLE2 = std::ptr::null_mut();
        if GetIfTable2(&mut t) != 0 || t.is_null() {
            return None;
        }
        let n = (*t).NumEntries as usize;
        let linhas = std::slice::from_raw_parts((*t).Table.as_ptr(), n);
        let (mut rx, mut tx) = (0u64, 0u64);
        for l in linhas {
            // só placas de verdade e ligadas (o Windows lista cada uma várias vezes, com filtros)
            let real = l.InterfaceAndOperStatusFlags._bitfield & 1 != 0; // HardwareInterface
            if real && l.OperStatus == 1 && l.Type != 24 {
                rx += l.InOctets;
                tx += l.OutOctets;
            }
        }
        FreeMibTable(t as _);
        Some((rx, tx))
    }
}

/// Sensores do MSI Afterburner (memória compartilhada "MAHMSharedMemory"): temperaturas, ventoinha, clocks...
/// Só funciona com o Afterburner aberto; sem ele, a lista vem vazia.
fn afterburner() -> Option<Vec<(String, f32, String)>> {
    use windows_sys::Win32::Foundation::CloseHandle;
    use windows_sys::Win32::System::Memory::{MapViewOfFile, OpenFileMappingW, UnmapViewOfFile, FILE_MAP_READ};
    let nome: Vec<u16> = "MAHMSharedMemory".encode_utf16().chain(std::iter::once(0)).collect();
    unsafe {
        let h = OpenFileMappingW(FILE_MAP_READ, 0, nome.as_ptr());
        if h == 0 {
            return None;
        }
        let v = MapViewOfFile(h, FILE_MAP_READ, 0, 0, 0);
        if v.Value.is_null() {
            CloseHandle(h);
            return None;
        }
        let base = v.Value as *const u8;
        let u32_em = |o: usize| std::ptr::read_unaligned(base.add(o) as *const u32);
        let mut out = vec![];
        // cabeçalho: assinatura 'MAHM', versão, tamanho do cabeçalho, nº de entradas, tamanho de cada entrada
        if u32_em(0) == 0x4D41_484D {
            let (cab, n, tam) = (u32_em(8) as usize, u32_em(12) as usize, u32_em(16) as usize);
            let texto = |o: usize| {
                let b = std::slice::from_raw_parts(base.add(o), 260);
                let fim = b.iter().position(|&c| c == 0).unwrap_or(260);
                b[..fim].iter().map(|&c| c as char).collect::<String>() // texto do Windows (Latin-1: "°C")
            };
            for i in 0..n.min(128) {
                let e = cab + i * tam;
                let valor = std::ptr::read_unaligned(base.add(e + 260 * 5) as *const f32);
                if !valor.is_finite() || valor >= f32::MAX / 2.0 {
                    continue; // sensor sem leitura
                }
                out.push((texto(e), valor, texto(e + 260)));
            }
        }
        UnmapViewOfFile(v);
        CloseHandle(h);
        Some(out)
    }
}

/// Quanto do disco do Windows já está ocupado.
fn disco() -> Option<u8> {
    let raiz = std::env::var("SystemDrive").unwrap_or_else(|_| "C:".into()) + "\\";
    let r: Vec<u16> = raiz.encode_utf16().chain(std::iter::once(0)).collect();
    let (mut livre, mut total, mut livre_total) = (0u64, 0u64, 0u64);
    let ok = unsafe { GetDiskFreeSpaceExW(r.as_ptr(), &mut livre, &mut total, &mut livre_total) } != 0;
    (ok && total > 0).then(|| ((total - livre_total.min(total)) * 100 / total) as u8)
}

/// GPU: o mesmo contador do Gerenciador de Tarefas (motores 3D de todos os processos somados).
struct Gpu {
    consulta: isize,
    contador: isize,
    buf: Vec<u64>,
}

impl Gpu {
    fn abrir() -> Option<Gpu> {
        let caminho: Vec<u16> = "\\GPU Engine(*engtype_3D)\\Utilization Percentage".encode_utf16().chain(std::iter::once(0)).collect();
        let (mut consulta, mut contador) = (0isize, 0isize);
        unsafe {
            if PdhOpenQueryW(std::ptr::null(), 0, &mut consulta) != 0 {
                return None;
            }
            if PdhAddEnglishCounterW(consulta, caminho.as_ptr(), 0, &mut contador) != 0 {
                PdhCloseQuery(consulta);
                return None;
            }
            PdhCollectQueryData(consulta);
        }
        Some(Gpu { consulta, contador, buf: vec![] })
    }

    fn ler(&mut self) -> Option<u8> {
        unsafe {
            if PdhCollectQueryData(self.consulta) != 0 {
                return None;
            }
            let (mut tam, mut n) = (0u32, 0u32);
            let r = PdhGetFormattedCounterArrayW(self.contador, PDH_FMT_DOUBLE, &mut tam, &mut n, std::ptr::null_mut());
            if r != PDH_MORE_DATA || tam == 0 {
                return Some(0); // nenhum programa usando a GPU agora
            }
            self.buf.resize((tam as usize).div_ceil(8), 0);
            let itens = self.buf.as_mut_ptr() as *mut PDH_FMT_COUNTERVALUE_ITEM_W;
            if PdhGetFormattedCounterArrayW(self.contador, PDH_FMT_DOUBLE, &mut tam, &mut n, itens) != 0 {
                return None;
            }
            let soma: f64 = std::slice::from_raw_parts(itens, n as usize).iter()
                .filter(|i| i.FmtValue.CStatus == 0)
                .map(|i| i.FmtValue.Anonymous.doubleValue)
                .sum();
            Some(soma.clamp(0.0, 100.0).round() as u8)
        }
    }
}

impl Drop for Gpu {
    fn drop(&mut self) {
        unsafe { PdhCloseQuery(self.consulta) };
    }
}

#[cfg(test)]
mod testes {
    #[test]
    fn le_o_uso() {
        let mut g = super::Gpu::abrir().expect("contador da GPU");
        let a = super::tempos_cpu().unwrap();
        std::thread::sleep(std::time::Duration::from_millis(500));
        let b = super::tempos_cpu().unwrap();
        assert!(b.1 > a.1);
        let (m, d, gpu) = (super::memoria(), super::disco(), g.ler());
        println!("memoria {m:?} disco {d:?} gpu {gpu:?}");
        assert!(m.is_some() && d.is_some() && gpu.is_some());
        println!("rede {:?} sensores {:?}", super::bytes_rede(), super::afterburner());
    }
}
