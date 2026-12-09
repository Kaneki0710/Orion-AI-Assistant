//! Painel do monitor do sistema (abre ao clicar no "CPU / Memória / GPU / Disco" da barra):
//! cartões com gráfico dos últimos 60 s, rede e temperaturas (do MSI Afterburner, se estiver aberto).
//! Atualiza a cada 1 s enquanto aberto; fechado, não gasta nada.

use crate::monitor::{self, Detalhe};
use crate::tela::{self, Tela};
use crate::{abrir, misturar, w};
use std::cell::RefCell;
use std::sync::atomic::Ordering;
use std::time::Instant;
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::Graphics::Gdi::*;
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::UI::Input::KeyboardAndMouse::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

pub struct Cores {
    pub fundo: u32,
    pub destaque: u32,
    pub texto: u32,
}

#[derive(Clone, Copy, PartialEq)]
enum Item {
    Config,
    Gerenciador,
}

struct Painel {
    hwnd: HWND,
    esc: f32,
    cores: Cores,
    fonte: HFONT,
    fonte_peq: HFONT,
    fonte_num: HFONT,
    fonte_titulo: HFONT,
    icones: HFONT,
    abriu: Instant,
    pos: (i32, i32),
    tam: (i32, i32),
    em_cima: bool,
    hover: Option<Item>,
    areas: Vec<(Item, RECT)>,
    base: Vec<u32>,
    tela: Option<Tela>,
    vidro: crate::desenho::Vidro,
    animando: bool,
}

thread_local! {
    static PAINEL: RefCell<Option<Painel>> = const { RefCell::new(None) };
    static FECHOU: RefCell<Option<Instant>> = const { RefCell::new(None) };
}

const SOMBRA: i32 = 16;
const T_ATUALIZA: usize = 2;

fn com<R>(f: impl FnOnce(&mut Painel) -> R) -> Option<R> {
    PAINEL.with(|p| p.try_borrow_mut().ok().and_then(|mut g| g.as_mut().map(f)))
}

pub fn aberto() -> bool {
    PAINEL.with(|p| p.borrow().is_some())
}

fn suave(k: f32) -> f32 {
    1.0 - (1.0 - k.clamp(0.0, 1.0)).powi(3)
}

/// Abre encostado na barra, alinhado à direita do botão do monitor (ou fecha, se já estiver aberto).
pub fn alternar(barra: &RECT, direita: i32, esc: f32, cores: Cores, face_icones: &str) {
    if aberto() {
        if let Some(h) = com(|p| p.hwnd) {
            unsafe { DestroyWindow(h) };
        }
        return;
    }
    if FECHOU.with(|f| f.borrow().map(|t| t.elapsed().as_millis() < 250).unwrap_or(false)) {
        return;
    }
    monitor::RAPIDO.store(true, Ordering::SeqCst);
    unsafe {
        let inst = GetModuleHandleW(std::ptr::null());
        let classe = w("OrionMonitor");
        let wc = WNDCLASSW {
            style: 0,
            lpfnWndProc: Some(proc_mon),
            cbClsExtra: 0,
            cbWndExtra: 0,
            hInstance: inst,
            hIcon: 0,
            hCursor: LoadCursorW(0, IDC_ARROW),
            hbrBackground: 0,
            lpszMenuName: std::ptr::null(),
            lpszClassName: classe.as_ptr(),
        };
        RegisterClassW(&wc);
        let larg = (404.0 * esc) as i32 + 2 * SOMBRA;
        let alt = (548.0 * esc) as i32 + 2 * SOMBRA;
        let margem = (10.0 * esc) as i32;
        let mut mi: MONITORINFO = std::mem::zeroed();
        mi.cbSize = std::mem::size_of::<MONITORINFO>() as u32;
        GetMonitorInfoW(MonitorFromPoint(POINT { x: direita - 1, y: barra.top }, MONITOR_DEFAULTTONEAREST), &mut mi);
        let x = (direita - larg + SOMBRA).clamp(mi.rcMonitor.left - SOMBRA + margem, mi.rcMonitor.right - larg + SOMBRA - margem);
        let em_cima = barra.top <= mi.rcMonitor.top + 4 && barra.bottom < mi.rcMonitor.top + 200;
        let y = if em_cima { barra.bottom + margem - SOMBRA } else { barra.top - alt - margem + SOMBRA };
        let hwnd = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_LAYERED, classe.as_ptr(), w("Desempenho").as_ptr(),
                                   WS_POPUP, x, y, larg, alt, 0, 0, inst, std::ptr::null());
        if hwnd == 0 {
            return;
        }
        let face = w(face_icones);
        let ui = w(&crate::desenho::fonte_ui());
        let semi = w(&crate::desenho::fonte_ui());
        let q = ANTIALIASED_QUALITY as u32;
        let px = |v: f32| (v * esc) as i32;
        let p = Painel {
            hwnd,
            esc,
            cores,
            fonte: CreateFontW(-px(12.5), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, q, 0, ui.as_ptr()),
            fonte_peq: CreateFontW(-px(11.0), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, q, 0, ui.as_ptr()),
            fonte_num: CreateFontW(-px(20.0), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, q, 0, semi.as_ptr()),
            fonte_titulo: CreateFontW(-px(14.0), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, q, 0, semi.as_ptr()),
            icones: CreateFontW(-px(15.0), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, q, 0, face.as_ptr()),
            abriu: Instant::now(),
            pos: (x, y),
            tam: (larg, alt),
            em_cima,
            hover: None,
            areas: vec![],
            base: vec![],
            tela: None,
            vidro: Default::default(),
            animando: false,
        };
        PAINEL.with(|c| *c.borrow_mut() = Some(p));
        com(|p| p.desenhar());
        ShowWindow(hwnd, SW_SHOW);
        SetForegroundWindow(hwnd);
        animar(hwnd);
        SetTimer(hwnd, T_ATUALIZA, 1000, None);
    }
}

/// "1,2 MB/s", "830 KB/s"
fn velocidade(b: f64) -> String {
    if b >= 1_048_576.0 { format!("{:.1} MB/s", b / 1_048_576.0).replace('.', ",") }
    else { format!("{:.0} KB/s", b / 1024.0) }
}

fn sensor(d: &Detalhe, nome: &str) -> Option<f32> {
    d.sensores.iter().find(|(n, _, _)| n == nome).map(|(_, v, _)| *v)
}

impl Painel {
    fn px(&self, v: f32) -> i32 {
        (v * self.esc).round() as i32
    }

    fn janela_animada(&self) -> (i32, u8) {
        let k = suave(self.abriu.elapsed().as_secs_f32() / 0.18);
        (((1.0 - k) * self.px(14.0) as f32) as i32 * if self.em_cima { -1 } else { 1 }, (k * 255.0) as u8)
    }

    /// Cor da temperatura: fria = cor normal, morna = amarelo, quente = vermelho (BGR).
    fn cor_temp(&self, c: f32) -> u32 {
        if c >= 80.0 { 0x5b5bff } else if c >= 65.0 { 0x3cc8ff } else { self.cores.texto }
    }

    /// Gráfico de área do histórico (valores 0..=max), da esquerda (antigo) para a direita (agora).
    fn grafico(&self, t: &mut Tela, r: RECT, valores: &[f32], max: f32, cor: u32) {
        let n = monitor::HIST;
        let larg = (r.right - r.left) as f32;
        let alt = (r.bottom - r.top) as f32;
        let passo = larg / n as f32;
        // linhas de grade bem fracas
        for k in 1..4 {
            let y = r.top as f32 + alt * k as f32 / 4.0;
            t.caixa(r.left as f32, y, r.right as f32, y + 1.0, 0.0, 0xffffff, 0.035);
        }
        let ini = n.saturating_sub(valores.len());
        for (i, v) in valores.iter().enumerate() {
            let k = (v / max.max(0.001)).clamp(0.0, 1.0);
            let x0 = r.left as f32 + (ini + i) as f32 * passo;
            let y = r.bottom as f32 - alt * k;
            t.caixa(x0, y, x0 + passo + 0.5, r.bottom as f32, 0.0, cor, 0.22);
            t.caixa(x0, y - 1.0, x0 + passo + 0.5, y + 1.0, 0.0, cor, 0.95);
        }
    }

    /// Cartão: nome, valor grande, linha de detalhe e o gráfico embaixo.
    #[allow(clippy::too_many_arguments)]
    fn cartao(&self, t: &mut Tela, r: RECT, fundo: u32, nome: &str, valor: &str, detalhe: &str, hist: &[f32], max: f32, cor: u32) {
        let raio = self.px(8.0) as f32;
        t.caixa(r.left as f32, r.top as f32, r.right as f32, r.bottom as f32, raio, misturar(fundo, 0xffffff, 0.055), 1.0);
        t.contorno(r.left as f32, r.top as f32, r.right as f32, r.bottom as f32, raio, 0xffffff, 0.05);
        let m = self.px(12.0);
        // bolinha da cor do gráfico + nome
        let cy = (r.top + m + self.px(9.0)) as f32;
        let rb = self.px(4.0) as f32;
        t.caixa(r.left as f32 + m as f32, cy - rb, r.left as f32 + m as f32 + 2.0 * rb, cy + rb, rb, cor, 1.0);
        t.texto(nome, self.fonte, RECT { left: r.left + m + self.px(14.0), top: r.top + m, right: r.right - m, bottom: r.top + m + self.px(18.0) },
                0, misturar(self.cores.texto, fundo, 0.15), 1.0);
        t.texto(valor, self.fonte_num, RECT { left: r.left + m, top: r.top + m + self.px(18.0), right: r.right - m, bottom: r.top + m + self.px(46.0) },
                0, self.cores.texto, 1.0);
        t.texto(detalhe, self.fonte_peq, RECT { left: r.left + m, top: r.top + m + self.px(46.0), right: r.right - m, bottom: r.top + m + self.px(62.0) },
                0, misturar(self.cores.texto, fundo, 0.4), 1.0);
        let g = RECT { left: r.left + m, top: r.bottom - m - self.px(30.0), right: r.right - m, bottom: r.bottom - m };
        self.grafico(t, g, hist, max, cor);
    }

    fn desenhar(&mut self) {
        let (larg, alt) = self.tam;
        let mut t = match self.tela.take() {
            Some(t) if t.w == larg && t.h == alt => t,
            _ => Tela::nova(larg, alt),
        };
        let (desloc, alfa) = self.janela_animada();
        let fundo = misturar(self.cores.fundo, 0x202020, 0.6);
        let raio = self.px(10.0) as f32;
        let (x0, y0, x1, y1) = (SOMBRA as f32, SOMBRA as f32, (larg - SOMBRA) as f32, (alt - SOMBRA) as f32);
        if self.base.is_empty() {
            for s in (1..=SOMBRA).rev() {
                let a = 0.1 * (1.0 - s as f32 / SOMBRA as f32).powi(2);
                t.caixa(x0 - s as f32 * 0.5, y0 - s as f32 * 0.2, x1 + s as f32 * 0.5, y1 + s as f32 * 0.8, raio + s as f32, 0, a);
            }
            t.caixa(x0, y0, x1, y1, raio, fundo, crate::desenho::opac_paineis());
            t.contorno(x0, y0, x1, y1, raio, misturar(fundo, 0xffffff, 0.13), 1.0);
            self.base = t.pixels().to_vec();
        } else {
            t.copiar_de(&self.base);
        }
        self.areas.clear();
        let d = monitor::detalhe();
        let u = monitor::uso();
        let b = RECT { left: SOMBRA, top: SOMBRA, right: larg - SOMBRA, bottom: alt - SOMBRA };
        let m = self.px(14.0);
        let txt = self.cores.texto;
        let apagado = misturar(txt, fundo, 0.4);
        // cabeçalho: título e botões
        t.texto("Desempenho", self.fonte_titulo, RECT { left: b.left + m, top: b.top + m, right: b.right - m, bottom: b.top + m + self.px(22.0) }, 0, txt, 1.0);
        let fonte_dados = if d.afterburner { "ao vivo · temperaturas do MSI Afterburner" } else { "ao vivo · atualiza a cada 1 s" };
        t.texto(fonte_dados, self.fonte_peq, RECT { left: b.left + m, top: b.top + m + self.px(20.0), right: b.right - m - self.px(80.0), bottom: b.top + m + self.px(36.0) }, 0, apagado, 1.0);
        let lado = self.px(30.0);
        for (k, (item, glifo)) in [(Item::Config, "\u{E713}"), (Item::Gerenciador, "\u{E9D9}")].iter().enumerate() {
            let r = RECT { left: b.right - m - lado * (k as i32 + 1) - self.px(4.0) * k as i32, top: b.top + m, right: 0, bottom: b.top + m + lado };
            let r = RECT { right: r.left + lado, ..r };
            if self.hover == Some(*item) {
                t.caixa(r.left as f32, r.top as f32, r.right as f32, r.bottom as f32, self.px(6.0) as f32, misturar(fundo, 0xffffff, 0.09), 1.0);
            }
            t.texto(glifo, self.icones, r, 1, txt, 1.0);
            self.areas.push((*item, r));
        }
        // cores dos gráficos: a de destaque e três "vizinhas" dela
        let cores = [self.cores.destaque, tela::girar_tom(self.cores.destaque, 90.0), tela::girar_tom(self.cores.destaque, 200.0), tela::girar_tom(self.cores.destaque, 290.0)];
        let gap = self.px(10.0);
        let topo = b.top + m + self.px(46.0);
        let cw = (b.right - b.left - 2 * m - gap) / 2;
        let ch = self.px(118.0);
        let pct = |v: Option<u8>| v.map(|v| format!("{v}%")).unwrap_or_else(|| "–".into());
        let hist = |i: usize| d.hist[i].iter().map(|&v| v as f32).collect::<Vec<f32>>();
        let ghz = sensor(&d, "CPU clock").map(|c| format!(" · {:.2} GHz", c / 1000.0).replace('.', ",")).unwrap_or_default();
        let det_cpu = match sensor(&d, "CPU temperature") { Some(c) => format!("{c:.0} °C{ghz}"), None => format!("{} núcleos lógicos", std::thread::available_parallelism().map(|n| n.get()).unwrap_or(0)) };
        let vram = sensor(&d, "Memory usage").map(|mb| format!(" · VRAM {:.1} GB", mb / 1024.0).replace('.', ",")).unwrap_or_default();
        let det_gpu = match sensor(&d, "GPU temperature") { Some(c) => format!("{c:.0} °C{vram}"), None => "uso dos motores 3D".into() };
        let det_mem = format!("{:.1} de {:.1} GB", d.mem_gb.0, d.mem_gb.1).replace('.', ",");
        let det_disco = format!("{:.0} GB livres de {:.0} GB", d.disco_gb.0, d.disco_gb.1);
        let cartoes = [
            ("Processador", pct(u.cpu), det_cpu, 0usize),
            ("Placa de vídeo", pct(u.gpu), det_gpu, 2),
            ("Memória", pct(u.memoria), det_mem, 1),
            ("Disco (sistema)", pct(u.disco), det_disco, 3),
        ];
        for (i, (nome, valor, det, h)) in cartoes.iter().enumerate() {
            let (col, lin) = ((i % 2) as i32, (i / 2) as i32);
            let x = b.left + m + col * (cw + gap);
            let y = topo + lin * (ch + gap);
            self.cartao(&mut t, RECT { left: x, top: y, right: x + cw, bottom: y + ch }, fundo, nome, valor, det, &hist(*h), 100.0, cores[i]);
        }
        // rede: largura toda, escala pelo maior valor recente
        let ry = topo + 2 * (ch + gap);
        let rr = RECT { left: b.left + m, top: ry, right: b.right - m, bottom: ry + self.px(84.0) };
        let max_rede = d.hist_rede.iter().cloned().fold(65_536.0, f64::max) as f32;
        let hr: Vec<f32> = d.hist_rede.iter().map(|&v| v as f32).collect();
        let raio_c = self.px(8.0) as f32;
        t.caixa(rr.left as f32, rr.top as f32, rr.right as f32, rr.bottom as f32, raio_c, misturar(fundo, 0xffffff, 0.055), 1.0);
        t.contorno(rr.left as f32, rr.top as f32, rr.right as f32, rr.bottom as f32, raio_c, 0xffffff, 0.05);
        let mc = self.px(12.0);
        t.texto("Rede", self.fonte, RECT { left: rr.left + mc, top: rr.top + mc, right: rr.left + mc + self.px(60.0), bottom: rr.top + mc + self.px(18.0) },
                0, misturar(txt, fundo, 0.15), 1.0);
        let vel = format!("↓ {}    ↑ {}", velocidade(d.rede.0), velocidade(d.rede.1));
        t.texto(&vel, self.fonte, RECT { left: rr.left + mc + self.px(60.0), top: rr.top + mc, right: rr.right - mc, bottom: rr.top + mc + self.px(18.0) }, 2, txt, 1.0);
        let g = RECT { left: rr.left + mc, top: rr.top + mc + self.px(26.0), right: rr.right - mc, bottom: rr.bottom - mc };
        self.grafico(&mut t, g, &hr, max_rede, tela::girar_tom(self.cores.destaque, 150.0));
        // sensores
        let sy = rr.bottom + self.px(14.0);
        t.texto("Temperaturas e sensores", self.fonte_titulo, RECT { left: b.left + m, top: sy, right: b.right - m, bottom: sy + self.px(20.0) }, 0, txt, 1.0);
        let ly = sy + self.px(26.0);
        if !d.afterburner {
            t.texto("Abra o MSI Afterburner para ver as temperaturas,", self.fonte_peq,
                    RECT { left: b.left + m, top: ly, right: b.right - m, bottom: ly + self.px(16.0) }, 0, apagado, 1.0);
            t.texto("a ventoinha e o consumo (o Windows não mostra sem ele).", self.fonte_peq,
                    RECT { left: b.left + m, top: ly + self.px(16.0), right: b.right - m, bottom: ly + self.px(32.0) }, 0, apagado, 1.0);
        } else {
            let lista: [(&str, &str, &str); 8] = [
                ("Temp. da CPU", "CPU temperature", "°C"), ("Temp. da GPU", "GPU temperature", "°C"),
                ("Consumo da CPU", "CPU power", "W"), ("Consumo da GPU", "Power", "W"),
                ("Ventoinha da GPU", "Fan speed", "%"), ("Clock da GPU", "Core clock", "MHz"),
                ("Clock da memória", "Memory clock", "MHz"), ("FPS", "Framerate", ""),
            ];
            let tem: Vec<_> = lista.iter().filter_map(|(r, n, un)| sensor(&d, n).map(|v| (*r, v, *un))).collect();
            let lw = (b.right - b.left - 2 * m - gap) / 2;
            let lh = self.px(26.0);
            for (i, (rot, v, un)) in tem.iter().take(8).enumerate() {
                let (col, lin) = ((i % 2) as i32, (i / 2) as i32);
                let x = b.left + m + col * (lw + gap);
                let y = ly + lin * lh;
                t.texto(rot, self.fonte_peq, RECT { left: x, top: y, right: x + lw, bottom: y + lh }, 0, apagado, 1.0);
                let valor = if *un == "W" { format!("{v:.0} W") } else if un.is_empty() { format!("{v:.0}") } else { format!("{v:.0} {un}") };
                let cor = if *un == "°C" { self.cor_temp(*v) } else { txt };
                t.texto(&valor, self.fonte, RECT { left: x, top: y, right: x + lw - self.px(6.0), bottom: y + lh }, 2, cor, 1.0);
            }
        }
        self.vidro.painel(self.hwnd, self.pos.0 + SOMBRA, self.pos.1 + desloc + SOMBRA, self.tam.0 - 2 * SOMBRA,
                          self.tam.1 - 2 * SOMBRA, raio as i32);
        t.mostrar(self.hwnd, self.pos.0, self.pos.1 + desloc, alfa);
        self.tela = Some(t);
    }

    fn item_em(&self, x: i32, y: i32) -> Option<Item> {
        self.areas.iter().find(|(_, r)| x >= r.left && x < r.right && y >= r.top && y < r.bottom).map(|(i, _)| *i)
    }
}

fn animar(hwnd: HWND) {
    let novo = com(|p| {
        let n = !p.animando;
        p.animando = true;
        n
    }).unwrap_or(false);
    if novo {
        tela::quadros_ligar(hwnd);
    }
}

unsafe extern "system" fn proc_mon(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| proc_dentro(hwnd, msg, wp, lp))) {
        Ok(r) => r,
        Err(_) => DefWindowProcW(hwnd, msg, wp, lp),
    }
}

unsafe fn proc_dentro(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if msg == tela::WM_QUADRO {
        tela::quadro_recebido(hwnd);
        // entrada: só desliza e clareia a janela (o desenho fica pronto)
        let seguir = com(|p| {
            let falta = p.abriu.elapsed().as_secs_f32() < 0.2;
            let (d, a) = p.janela_animada();
            Tela::mover(p.hwnd, p.pos.0, p.pos.1 + d, a);
            if !falta {
                p.animando = false;
            }
            falta
        }).unwrap_or(false);
        if !seguir {
            tela::quadros_desligar(hwnd);
        }
        return 0;
    }
    let xy = || ((lp & 0xffff) as i16 as i32, ((lp >> 16) & 0xffff) as i16 as i32);
    match msg {
        WM_TIMER if wp == T_ATUALIZA => {
            com(|p| p.desenhar());
            0
        }
        WM_MOUSEMOVE => {
            let (x, y) = xy();
            com(|p| {
                let novo = p.item_em(x, y);
                if novo != p.hover {
                    p.hover = novo;
                    let mut t = TRACKMOUSEEVENT { cbSize: std::mem::size_of::<TRACKMOUSEEVENT>() as u32, dwFlags: TME_LEAVE, hwndTrack: hwnd, dwHoverTime: 0 };
                    TrackMouseEvent(&mut t);
                    p.desenhar();
                }
            });
            0
        }
        0x02A3 => {
            com(|p| {
                p.hover = None;
                p.desenhar();
            });
            0
        }
        WM_LBUTTONUP => {
            let (x, y) = xy();
            match com(|p| p.item_em(x, y)).flatten() {
                Some(Item::Config) => {
                    DestroyWindow(hwnd);
                    crate::menu_monitor_config();
                }
                Some(Item::Gerenciador) => {
                    DestroyWindow(hwnd);
                    abrir("taskmgr.exe");
                }
                None => {}
            }
            0
        }
        WM_KEYDOWN => {
            if wp as u16 == VK_ESCAPE {
                DestroyWindow(hwnd);
            }
            0
        }
        WM_ACTIVATE => {
            if (wp & 0xffff) == 0 {
                DestroyWindow(hwnd); // clicou fora: fecha
            }
            0
        }
        WM_DESTROY => {
            tela::quadros_desligar(hwnd);
            monitor::RAPIDO.store(false, Ordering::SeqCst);
            PAINEL.with(|c| {
                let Ok(mut g) = c.try_borrow_mut() else { return };
                if let Some(p) = g.take() {
                    for f in [p.fonte, p.fonte_peq, p.fonte_num, p.fonte_titulo, p.icones] {
                        DeleteObject(f);
                    }
                }
            });
            FECHOU.with(|f| *f.borrow_mut() = Some(Instant::now()));
            0
        }
        _ => DefWindowProcW(hwnd, msg, wp, lp),
    }
}
