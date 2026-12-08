//! Barra de tarefas do Orion — leve, customizável, estilo Windows 10 (com preset Windows 11).
//! Opcional: só roda quando ligada nas Configurações do Orion. Se "substituir" estiver ligado,
//! esconde a barra do Windows enquanto estiver aberta e devolve ao fechar.
//!
//! Desenho em GDI com buffer duplo; só redesenha quando algo muda. A bolinha do Orion só anima
//! enquanto ele está ativo (o resto do tempo a barra fica parada, sem gastar CPU).
#![windows_subsystem = "windows"]

mod bandeja;
mod calendario;
mod contexto;
mod menu;
mod painel;
mod shell;
mod sistema;
mod tela;
mod traynotify;

use serde::{Deserialize, Serialize};
use std::cell::RefCell;
use std::sync::atomic::{AtomicBool, AtomicIsize, Ordering};
use std::collections::HashMap;
use std::ffi::c_void;
use std::path::PathBuf;
use std::time::{Instant, SystemTime};
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::Graphics::Dwm::*;
use windows_sys::Win32::Graphics::Gdi::*;
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::System::SystemInformation::GetLocalTime;
use windows_sys::Win32::System::Threading::*;
use windows_sys::Win32::UI::Accessibility::*;
use windows_sys::Win32::UI::HiDpi::*;
use windows_sys::Win32::UI::Input::KeyboardAndMouse::*;
use windows_sys::Win32::UI::Shell::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

const CLASSE: &str = "OrionBarra";
const CLASSE_TOPO: &str = "OrionBarraTopo";
const T_OCULTAR: usize = 10;
/// Esta é a barra de cima do estilo Mac (o mesmo programa, aberto com --topo pelo dock).
static TOPO: AtomicBool = AtomicBool::new(false);

fn topo() -> bool {
    TOPO.load(Ordering::Relaxed)
}
const WM_ORION_ESTADO: u32 = WM_APP + 1; // wParam = modo (0 dormindo, 1 ouvindo, 2 pensando, 3 falando), lParam = nível 0-100
const WM_ORION_FECHAR: u32 = WM_APP + 2;
const WM_APPBAR: u32 = WM_APP + 3;
const WM_SAIU_MOUSE: u32 = 0x02A3; // WM_MOUSELEAVE
const T_RELOGIO: usize = 1;
const T_JANELAS: usize = 3;
const T_CONFIG: usize = 4;
const T_UI: usize = 5;
const T_TELA: usize = 6;
const T_ORB: usize = 7;
const T_REPOSICIONAR: usize = 8;
const T_AREA: usize = 9;
const WM_REDESENHAR: u32 = WM_APP + 5;
const WM_ABRIR_MENU: u32 = WM_APP + 4;

// ---------------------------------------------------------------- configuração
#[derive(Serialize, Deserialize, Clone)]
#[serde(default)]
pub struct Config {
    estilo: String,            // "win10" ou "win11" (preset)
    posicao: String,           // "baixo" ou "cima"
    altura: i32,               // em pixels a 100% de escala
    alinhamento: String,       // "esquerda" ou "centro"
    mostrar_rotulos: bool,     // nome da janela ao lado do ícone (estilo Win 10 clássico)
    largura_botao: i32,        // largura dos botões com rótulo
    tamanho_icone: i32,
    cantos: i32,               // arredondamento dos botões (0 = reto)
    cor_fundo: String,
    cor_botao_hover: String,
    cor_botao_ativo: String,
    cor_destaque: String,
    cor_texto: String,
    opacidade: u8,             // 0-255: só o fundo da barra (ícones e textos continuam sólidos)
    botao_iniciar: bool,
    orion_na_barra: bool,
    mostrar_relogio: bool,
    mostrar_data: bool,
    mostrar_segundos: bool,
    mostrar_area_de_trabalho: bool,
    substituir_barra_windows: bool,
    atalho_orion: String,      // mesmo atalho de chamar o Orion (o clique na bolinha usa ele)
    fixados: Vec<String>,      // caminhos de programas fixados
    mostrar_bandeja: bool,     // ícones de internet, som e bateria (abrem as configurações rápidas)
    animacoes: bool,
    menu_ativo: bool,          // o botão Iniciar abre o menu do Orion (senão abre o do Windows)
    menu_tecla_windows: bool,  // a tecla Windows sozinha abre o menu do Orion
    menu_posicao: String,      // "barra" (em cima do botão) ou "centro"
    menu_largura: i32,
    menu_altura: i32,
    menu_colunas: i32,
    menu_mostrar_todos: bool,
    menu_fixados: Vec<String>,
    usar_destaque_windows: bool, // cor de destaque = a do Windows
    efeito_vidro: bool,        // desfoca o que está atrás da barra (fica bonito com transparência)
    flutuante: bool,           // barra solta das bordas, com cantos arredondados
    margem: i32,
    cantos_barra: i32,
    linha_topo: bool,          // linha fininha de borda
    indicador: String,         // "linha" ou "ponto" (app aberto)
    mostrar_setinha: bool,     // setinha dos apps em segundo plano
    velocidade_animacao: f32,  // 0.5 = devagar, 2 = rápido
    orb_tamanho: i32,
    orb_respirar: bool,        // a bolinha "respira" mesmo com o Orion quieto
    ocultos: Vec<String>,      // programas que não aparecem na barra (ex.: Raycast, que fica em segundo plano)
    bandeja_fixos: Vec<String>, // ícones de apps em segundo plano que ficam direto na barra
    clique_meio_fecha: bool,   // botão do meio (rodinha) numa janela da barra fecha ela
    relogio_12h: bool,         // 3:45 PM em vez de 15:45
    mostrar_dia_semana: bool,  // "ter., 08/12/2026"
    ocultar_tela_cheia: bool,  // some quando um vídeo/jogo fica em tela cheia
    rodinha_troca_janela: bool, // rodinha em cima dos apps da barra troca de janela
    menu_cantos: i32,          // arredondamento do Iniciar
    menu_opacidade: u8,        // 0-255: fundo do Iniciar
    menu_pesquisa_web: bool,   // "Pesquisar na web" no fim da pesquisa do Iniciar
    mac_ampliar: bool,         // estilo Mac: os ícones do dock crescem embaixo do mouse
    mac_ampliacao: f32,        // quanto crescem (1.2 a 2.2)
    dock_ocultar: bool,        // estilo Mac: o dock some e volta quando o mouse encosta embaixo
    topo_altura: i32,          // estilo Mac: altura da barra de cima
    topo_mostrar_app: bool,    // estilo Mac: nome do app em foco na barra de cima
}

impl Default for Config {
    fn default() -> Self {
        Config {
            estilo: "win10".into(),
            posicao: "baixo".into(),
            altura: 40,
            alinhamento: "esquerda".into(),
            mostrar_rotulos: false,
            largura_botao: 170,
            tamanho_icone: 24,
            cantos: 0,
            cor_fundo: "#101010".into(),
            cor_botao_hover: "#2b2b2b".into(),
            cor_botao_ativo: "#333333".into(),
            cor_destaque: "#60cdff".into(),
            cor_texto: "#ffffff".into(),
            opacidade: 255,
            botao_iniciar: true,
            orion_na_barra: true,
            mostrar_relogio: true,
            mostrar_data: true,
            mostrar_segundos: false,
            mostrar_area_de_trabalho: true,
            substituir_barra_windows: true,
            atalho_orion: "ctrl+alt+o".into(),
            fixados: vec![],
            mostrar_bandeja: true,
            animacoes: true,
            menu_ativo: true,
            menu_tecla_windows: true,
            menu_posicao: "barra".into(),
            menu_largura: 640,
            menu_altura: 700,
            menu_colunas: 6,
            menu_mostrar_todos: true,
            menu_fixados: vec![],
            usar_destaque_windows: false,
            efeito_vidro: false,
            flutuante: false,
            margem: 8,
            cantos_barra: 10,
            linha_topo: true,
            indicador: "linha".into(),
            mostrar_setinha: true,
            velocidade_animacao: 1.0,
            orb_tamanho: 30,
            orb_respirar: true,
            ocultos: vec![],
            bandeja_fixos: vec![],
            clique_meio_fecha: true,
            relogio_12h: false,
            mostrar_dia_semana: false,
            ocultar_tela_cheia: true,
            rodinha_troca_janela: false,
            menu_cantos: 10,
            menu_opacidade: 251,
            menu_pesquisa_web: true,
            mac_ampliar: true,
            mac_ampliacao: 1.6,
            dock_ocultar: false,
            topo_altura: 28,
            topo_mostrar_app: true,
        }
    }
}

fn cor(hex: &str, padrao: u32) -> u32 {
    let h = hex.trim_start_matches('#');
    if h.len() != 6 {
        return padrao;
    }
    match u32::from_str_radix(h, 16) {
        Ok(v) => ((v >> 16) & 0xff) | (v & 0xff00) | ((v & 0xff) << 16), // RRGGBB -> COLORREF (BGR)
        Err(_) => padrao,
    }
}

fn rgb(c: u32) -> (f32, f32, f32) {
    ((c & 0xff) as f32, ((c >> 8) & 0xff) as f32, ((c >> 16) & 0xff) as f32)
}

/// "15:45|08/12/2026" (a barra separa hora e data pelo "|"), com as opções de 12 h, segundos e dia da semana.
fn texto_do_relogio(st: &SYSTEMTIME, segundos: bool, doze: bool, dia_semana: bool) -> String {
    let (h, sufixo) = if doze {
        let h12 = if st.wHour % 12 == 0 { 12 } else { st.wHour % 12 };
        (format!("{h12}"), if st.wHour < 12 { " AM" } else { " PM" })
    } else {
        (format!("{:02}", st.wHour), "")
    };
    let hora = if segundos { format!("{h}:{:02}:{:02}{sufixo}", st.wMinute, st.wSecond) } else { format!("{h}:{:02}{sufixo}", st.wMinute) };
    let mut data = format!("{:02}/{:02}/{}", st.wDay, st.wMonth, st.wYear);
    if dia_semana {
        const DIAS: [&str; 7] = ["dom.", "seg.", "ter.", "qua.", "qui.", "sex.", "sáb."];
        let d = calendario::dia_da_semana(st.wYear as i32, st.wMonth as i32, st.wDay as i32);
        data = format!("{} {data}", DIAS[d as usize]);
    }
    format!("{hora}|{data}")
}

// ---------------------------------------------------------------- estado
#[derive(Clone, Copy, PartialEq)]
enum Alvo {
    Iniciar,
    Orion,
    Janela(isize),
    Fixado(usize),
    Relogio,
    AreaDeTrabalho,
    Bandeja,
    Setinha,
    Tray(usize), // ícone de app em segundo plano fixado direto na barra
    Titulo,      // barra de cima do estilo Mac: nome do app em foco
}

/// Estado das animações de cada botão (a posição desliza, o fundo acende aos poucos...).
#[derive(Clone, Copy)]
struct Anim {
    x: f32,
    larg: f32,
    hover: f32,
    ativo: f32,
    aparecer: f32,
    press: f32,
    zoom: f32, // dock do estilo Mac: 1 = normal
}

struct Arrasto {
    chave: String,
    ofs: i32,
    inicio: i32,
    x: i32,
    ativo: bool,
}

struct Botao {
    chave: String,
    alvo: Alvo,
    rc: RECT,
    icone: HICON,
    rotulo: String,
    ativo: bool,     // janela em primeiro plano
    aberto: bool,    // programa aberto (fixado que está rodando)
}

struct Janela {
    hwnd: HWND,
    titulo: String,
    exe: String,
}

struct App {
    hwnd: HWND,
    cfg: Config,
    cfg_caminho: PathBuf,
    cfg_mtime: Option<SystemTime>,
    escala: f32,
    janelas: Vec<Janela>,
    botoes: Vec<Botao>,
    hover: Option<Alvo>,
    rastreando_mouse: bool,
    icones: HashMap<isize, HICON>,
    icones_exe: HashMap<String, HICON>,
    orion_modo: u32,
    orion_nivel: f32,
    orion_suave: f32,
    inicio: Instant,
    fonte: HFONT,
    fonte_peq: HFONT,
    escondeu_windows: bool,
    escondida_tela_cheia: bool,
    estado_windows_autohide: Option<usize>,
    appbar: bool,
    ultimo_relogio: String,
    anim: HashMap<String, Anim>,
    ordem: Vec<String>,
    arrasto: Option<Arrasto>,
    pressionado: Option<String>,
    animando: bool,
    vol: (f32, bool),
    rede: sistema::Rede,
    bat: Option<(u8, bool)>,
    ciclo: u32,
    fonte_icones: HFONT,
    face_icones: String,
    tela: Option<tela::Tela>,
    fonte_peq_ic: HFONT,
    ultimo_quadro: Instant,
    arrasto_fora: bool,
    ultimo_appbar: Option<(i32, i32, i32, i32)>,
    area_antes: Option<(i32, i32, i32, i32)>,
    tentativas_area: u32,
    ultima_janela: Option<(i32, i32, i32, i32)>,
    ultimo_vidro: Option<(bool, bool, i32, i32, i32)>,
    orb_fundo: Option<(RECT, Vec<u32>, f32, f32)>, // área, o que tem atrás, centro y, tamanho
    destaque_win: u32,
    pos_janela: (i32, i32),
    cru: Config,                  // como está no arquivo (sem os ajustes do estilo Mac)
    extra: i32,                   // dock: faixa transparente em cima, para os ícones crescerem
    margem_dock: i32,             // dock: espaço livre embaixo dele (fica dentro da janela)
    mouse_x: Option<i32>,
    dock_mostrar: bool,
    descida: f32,                 // dock escondido: 0 = à vista, 1 = fora da tela
    titulo_app: String,
    nomes_apps: HashMap<String, String>,
    fonte_titulo: HFONT,
    filho: Option<std::process::Child>, // a barra de cima (só no dock do estilo Mac)
    filho_vezes: u32,
    dock_livre: bool,             // nenhuma janela em cima do dock: com "ocultar", ele fica à vista
}

thread_local! {
    static APP: RefCell<Option<App>> = const { RefCell::new(None) };
}

fn w(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

fn texto_janela(hwnd: HWND) -> String {
    let mut buf = [0u16; 256];
    let n = unsafe { GetWindowTextW(hwnd, buf.as_mut_ptr(), 256) };
    String::from_utf16_lossy(&buf[..n.max(0) as usize])
}

fn classe_janela(hwnd: HWND) -> String {
    let mut buf = [0u16; 128];
    let n = unsafe { GetClassNameW(hwnd, buf.as_mut_ptr(), 128) };
    String::from_utf16_lossy(&buf[..n.max(0) as usize])
}

pub fn exe_da_janela(hwnd: HWND) -> String {
    unsafe {
        let mut pid = 0u32;
        GetWindowThreadProcessId(hwnd, &mut pid);
        let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if h == 0 {
            return String::new();
        }
        let mut buf = [0u16; 1024];
        let mut n = 1024u32;
        let ok = QueryFullProcessImageNameW(h, PROCESS_NAME_WIN32, buf.as_mut_ptr(), &mut n);
        CloseHandle(h);
        if ok == 0 {
            return String::new();
        }
        String::from_utf16_lossy(&buf[..n as usize])
    }
}

// Mesma regra que a barra do Windows usa para decidir quem aparece
fn aparece_na_barra(hwnd: HWND, propria: HWND) -> bool {
    unsafe {
        if hwnd == propria || IsWindowVisible(hwnd) == 0 {
            return false;
        }
        let ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE) as u32;
        let dono = GetWindow(hwnd, GW_OWNER);
        if ex & WS_EX_TOOLWINDOW != 0 && ex & WS_EX_APPWINDOW == 0 {
            return false;
        }
        if dono != 0 && ex & WS_EX_APPWINDOW == 0 {
            return false;
        }
        let mut cloaked: u32 = 0;
        DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED as u32, &mut cloaked as *mut u32 as *mut c_void, 4);
        if cloaked != 0 {
            return false;
        }
        if GetWindowTextLengthW(hwnd) == 0 {
            return false;
        }
        // janelas "fantasma" de apps de segundo plano (ex.: lançadores tipo Raycast): 100% transparentes,
        // sem tamanho ou fora de todas as telas
        if ex & WS_EX_LAYERED != 0 {
            let mut alfa: u8 = 255;
            let mut flags: u32 = 0;
            if GetLayeredWindowAttributes(hwnd, std::ptr::null_mut(), &mut alfa, &mut flags) != 0 && flags & LWA_ALPHA != 0 && alfa == 0 {
                return false;
            }
        }
        if ex & WS_EX_NOACTIVATE != 0 && ex & WS_EX_APPWINDOW == 0 {
            return false;
        }
        if IsIconic(hwnd) == 0 {
            let mut r: RECT = std::mem::zeroed();
            GetWindowRect(hwnd, &mut r);
            if r.right - r.left <= 1 || r.bottom - r.top <= 1 || MonitorFromRect(&r, MONITOR_DEFAULTTONULL) == 0 {
                return false;
            }
        }
        let classe = classe_janela(hwnd);
        !matches!(classe.as_str(), "Progman" | "WorkerW" | "Shell_TrayWnd" | "Shell_SecondaryTrayWnd")
    }
}

unsafe extern "system" fn enum_cb(hwnd: HWND, lp: LPARAM) -> BOOL {
    let lista = &mut *(lp as *mut Vec<HWND>);
    lista.push(hwnd);
    1
}

fn listar_janelas(propria: HWND) -> Vec<Janela> {
    let mut todas: Vec<HWND> = Vec::new();
    unsafe { EnumWindows(Some(enum_cb), &mut todas as *mut Vec<HWND> as LPARAM) };
    let mut v: Vec<Janela> = todas
        .into_iter()
        .filter(|&h| aparece_na_barra(h, propria))
        .map(|h| Janela { hwnd: h, titulo: texto_janela(h), exe: exe_da_janela(h).to_lowercase() })
        .collect();
    v.reverse(); // só a ordem de chegada dos apps novos; depois cada um fica no seu lugar
    v
}

fn icone_da_janela(hwnd: HWND) -> HICON {
    unsafe {
        let mut r: usize = 0;
        for tipo in [ICON_BIG as usize, ICON_SMALL2 as usize, ICON_SMALL as usize] {
            if SendMessageTimeoutW(hwnd, WM_GETICON, tipo, 0, SMTO_ABORTIFHUNG, 50, &mut r) != 0 && r != 0 {
                return r as HICON;
            }
        }
        let h = GetClassLongPtrW(hwnd, GCLP_HICON);
        if h != 0 {
            return h as HICON;
        }
        let h = GetClassLongPtrW(hwnd, GCLP_HICONSM);
        h as HICON
    }
}

fn tamanho_icone(h: HICON) -> i32 {
    unsafe {
        let mut ii: ICONINFO = std::mem::zeroed();
        if GetIconInfo(h, &mut ii) == 0 {
            return 0;
        }
        let bmp = if ii.hbmColor != 0 { ii.hbmColor } else { ii.hbmMask };
        let mut b: BITMAP = std::mem::zeroed();
        GetObjectW(bmp, std::mem::size_of::<BITMAP>() as i32, &mut b as *mut _ as *mut c_void);
        if ii.hbmColor != 0 {
            DeleteObject(ii.hbmColor);
        }
        if ii.hbmMask != 0 {
            DeleteObject(ii.hbmMask);
        }
        b.bmWidth
    }
}

fn icone_do_exe(caminho: &str) -> HICON {
    unsafe {
        // pega a imagem grande (64 px) de dentro do programa: reduzida fica lisa
        // apps da Store, atalhos e outros: o ícone de verdade, pelo Explorer
        if caminho.to_lowercase().starts_with("shell:") || caminho.to_lowercase().ends_with(".lnk") {
            let h = shell::icone(caminho, 64);
            if h != 0 {
                return h;
            }
        }
        if caminho.to_lowercase().ends_with(".exe") {
            let p = w(caminho);
            let mut ic: HICON = 0;
            let mut id: u32 = 0;
            let n = PrivateExtractIconsW(p.as_ptr(), 0, 64, 64, &mut ic, &mut id, 1, 0);
            if n >= 1 && ic != 0 {
                return ic;
            }
        }
        let mut info: SHFILEINFOW = std::mem::zeroed();
        let p = w(caminho);
        SHGetFileInfoW(p.as_ptr(), 0, &mut info, std::mem::size_of::<SHFILEINFOW>() as u32, SHGFI_ICON | SHGFI_LARGEICON);
        info.hIcon
    }
}

/// "Google Chrome", "Visual Studio Code"... (a descrição que vem dentro do .exe)
fn descricao_do_exe(caminho: &str) -> Option<String> {
    use windows_sys::Win32::Storage::FileSystem::{GetFileVersionInfoSizeW, GetFileVersionInfoW, VerQueryValueW};
    unsafe {
        let c = w(caminho);
        let n = GetFileVersionInfoSizeW(c.as_ptr(), std::ptr::null_mut());
        if n == 0 {
            return None;
        }
        let mut buf = vec![0u8; n as usize];
        if GetFileVersionInfoW(c.as_ptr(), 0, n, buf.as_mut_ptr() as *mut c_void) == 0 {
            return None;
        }
        let mut p: *mut c_void = std::ptr::null_mut();
        let mut len = 0u32;
        let mut idiomas = vec![];
        if VerQueryValueW(buf.as_ptr() as *const c_void, w("\\VarFileInfo\\Translation").as_ptr(), &mut p, &mut len) != 0 && len >= 4 {
            let par = std::slice::from_raw_parts(p as *const u16, (len / 2) as usize);
            idiomas.push(format!("{:04x}{:04x}", par[0], par[1]));
        }
        idiomas.extend(["041604b0", "040904b0", "040904e4"].map(String::from));
        for idioma in idiomas {
            let chave = w(&format!("\\StringFileInfo\\{idioma}\\FileDescription"));
            if VerQueryValueW(buf.as_ptr() as *const c_void, chave.as_ptr(), &mut p, &mut len) != 0 && len > 1 {
                let s = String::from_utf16_lossy(std::slice::from_raw_parts(p as *const u16, len as usize - 1));
                let s = s.trim().trim_end_matches(".exe").to_string();
                if !s.is_empty() && s.chars().count() <= 40 {
                    return Some(s);
                }
            }
        }
        None
    }
}

fn nome_do_exe(caminho: &str) -> String {
    let base = caminho.rsplit(['\\', '/']).next().unwrap_or(caminho);
    let base = base.strip_suffix(".exe").or_else(|| base.strip_suffix(".lnk")).unwrap_or(base);
    let mut c = base.chars();
    match c.next() {
        Some(p) => p.to_uppercase().collect::<String>() + c.as_str(),
        None => String::new(),
    }
}

// ---------------------------------------------------------------- teclado (Iniciar, Win+D, atalho do Orion)
fn tecla(vk: u16, soltar: bool) -> INPUT {
    INPUT {
        r#type: INPUT_KEYBOARD,
        Anonymous: INPUT_0 {
            ki: KEYBDINPUT { wVk: vk, wScan: 0, dwFlags: if soltar { KEYEVENTF_KEYUP } else { 0 }, time: 0, dwExtraInfo: 0 },
        },
    }
}

fn apertar(teclas: &[u16]) {
    let mut v: Vec<INPUT> = teclas.iter().map(|&k| tecla(k, false)).collect();
    v.extend(teclas.iter().rev().map(|&k| tecla(k, true)));
    unsafe { SendInput(v.len() as u32, v.as_ptr(), std::mem::size_of::<INPUT>() as i32) };
}

fn atalho(texto: &str) -> Vec<u16> {
    let mut v = vec![];
    for parte in texto.to_lowercase().split('+') {
        let p = parte.trim();
        let k = match p {
            "ctrl" | "control" => VK_CONTROL,
            "alt" => VK_MENU,
            "shift" => VK_SHIFT,
            "win" => VK_LWIN,
            "space" | "espaco" => VK_SPACE,
            s if s.len() == 1 => s.to_ascii_uppercase().as_bytes()[0] as u16,
            s if s.starts_with('f') && s[1..].parse::<u16>().is_ok() => VK_F1 + s[1..].parse::<u16>().unwrap() - 1,
            _ => continue,
        };
        v.push(k);
    }
    v
}

// ---------------------------------------------------------------- barra do Windows (esconder/devolver)
fn barras_windows() -> Vec<HWND> {
    let mut v = vec![];
    unsafe {
        let eu = GetCurrentProcessId();
        // a barra de cima do estilo Mac também tem uma "Shell_TrayWnd" (a bandeja falsa): essa não é do Windows
        let mut explorer = 0;
        GetWindowThreadProcessId(GetShellWindow(), &mut explorer);
        let mut p = FindWindowExW(0, 0, w("Shell_TrayWnd").as_ptr(), std::ptr::null());
        while p != 0 {
            let mut pid = 0;
            GetWindowThreadProcessId(p, &mut pid);
            if pid != eu && (explorer == 0 || pid == explorer) {
                v.push(p);
            }
            p = FindWindowExW(0, p, w("Shell_TrayWnd").as_ptr(), std::ptr::null());
        }
        let mut s = FindWindowExW(0, 0, w("Shell_SecondaryTrayWnd").as_ptr(), std::ptr::null());
        while s != 0 {
            v.push(s);
            s = FindWindowExW(0, s, w("Shell_SecondaryTrayWnd").as_ptr(), std::ptr::null());
        }
    }
    v
}

fn estado_appbar_windows(novo: Option<usize>) -> usize {
    unsafe {
        let mut d: APPBARDATA = std::mem::zeroed();
        d.cbSize = std::mem::size_of::<APPBARDATA>() as u32;
        d.hWnd = barras_windows().first().copied().unwrap_or(0);
        let atual = SHAppBarMessage(ABM_GETSTATE, &mut d);
        if let Some(n) = novo {
            d.lParam = n as LPARAM;
            SHAppBarMessage(ABM_SETSTATE, &mut d);
        }
        atual
    }
}

impl App {
    fn arquivo_estado(&self) -> PathBuf {
        self.cfg_caminho.with_file_name("barra_windows_antes.txt")
    }

    fn esconder_windows(&mut self) {
        if !self.escondeu_windows {
            // a barra do Windows vira "ocultar automaticamente" para liberar o espaço dela na tela;
            // o jeito que ela estava fica anotado num arquivo, para voltar igual mesmo se algo travar
            let arq = self.arquivo_estado();
            let antes = std::fs::read_to_string(&arq).ok().and_then(|t| t.trim().parse::<usize>().ok())
                .unwrap_or_else(|| estado_appbar_windows(None));
            let _ = std::fs::write(&arq, antes.to_string());
            self.estado_windows_autohide = Some(antes);
            estado_appbar_windows(Some(antes | ABS_AUTOHIDE as usize));
            self.escondeu_windows = true;
        }
        for b in barras_windows() {
            unsafe { ShowWindow(b, SW_HIDE) };
        }
    }

    fn devolver_windows(&mut self) {
        if self.escondeu_windows {
            if let Some(antes) = self.estado_windows_autohide.take() {
                estado_appbar_windows(Some(antes));
            }
            let _ = std::fs::remove_file(self.arquivo_estado());
            for b in barras_windows() {
                unsafe {
                    ShowWindow(b, SW_SHOWNA);
                    SetWindowPos(b, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
                }
            }
            self.escondeu_windows = false;
        }
    }

    fn px(&self, v: i32) -> i32 {
        (v as f32 * self.escala).round() as i32
    }

    /// Some quando um app entra em tela cheia e volta quando sai (igual à barra do Windows).
    fn conferir_tela_cheia(&mut self) {
        let cheia = self.cfg.ocultar_tela_cheia && tela_cheia_na_frente(self.hwnd);
        // compara com o estado DE VERDADE da janela (reposicionar ou abrir a barra pode ter mostrado ela de novo)
        let visivel = unsafe { IsWindowVisible(self.hwnd) != 0 };
        if cheia != self.escondida_tela_cheia || cheia == visivel {
            self.escondida_tela_cheia = cheia;
            unsafe {
                if cheia {
                    ShowWindow(self.hwnd, SW_HIDE);
                } else {
                    ShowWindow(self.hwnd, SW_SHOWNOACTIVATE);
                    SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
                    self.renderizar();
                }
            }
        }
    }

    fn destaque(&self) -> u32 {
        if self.cfg.usar_destaque_windows { self.destaque_win } else { cor(&self.cfg.cor_destaque, 0xffcd60) }
    }

    fn rect_tela(&self) -> RECT {
        let mut r: RECT = unsafe { std::mem::zeroed() };
        unsafe { GetWindowRect(self.hwnd, &mut r) };
        r
    }

    fn cores_painel(&self) -> painel::Cores {
        painel::Cores { fundo: cor(&self.cfg.cor_fundo, 0x101010), destaque: self.destaque(),
                        texto: cor(&self.cfg.cor_texto, 0xffffff), cantos: self.cfg.cantos }
    }

    fn opcoes_menu(&self) -> menu::Opcoes {
        menu::Opcoes { fundo: cor(&self.cfg.cor_fundo, 0x101010), destaque: self.destaque(),
                       texto: cor(&self.cfg.cor_texto, 0xffffff), largura: self.cfg.menu_largura,
                       altura: self.cfg.menu_altura, colunas: self.cfg.menu_colunas,
                       centro: self.cfg.menu_posicao == "centro" || (self.cfg.menu_posicao.is_empty() && self.cfg.alinhamento == "centro"),
                       fixados: self.cfg.menu_fixados.clone(), mostrar_todos: self.cfg.menu_mostrar_todos,
                       cantos_menu: self.cfg.menu_cantos, opacidade: self.cfg.menu_opacidade, pesquisa_web: self.cfg.menu_pesquisa_web }
    }

    fn salvar_ordem_fixados(&mut self) {
        // a ordem dos fixados segue a ordem que você arrastou
        let mut novos: Vec<String> = vec![];
        for k in &self.ordem {
            if let Some(p) = k.strip_prefix("f:") {
                if let Some(orig) = self.cfg.fixados.iter().find(|f| f.to_lowercase() == p) {
                    novos.push(orig.clone());
                }
            }
        }
        if novos.len() == self.cfg.fixados.len() && novos != self.cfg.fixados {
            self.cfg.fixados = novos;
            self.salvar_config();
        }
    }

    fn altura(&self) -> i32 {
        self.px(self.cfg.altura.clamp(28, 72))
    }

    fn posicionar(&mut self) {
        unsafe {
            let sw = GetSystemMetrics(SM_CXSCREEN);
            let sh = GetSystemMetrics(SM_CYSCREEN);
            let h = self.altura();
            let m = if self.cfg.flutuante { self.px(self.cfg.margem.clamp(0, 40)) } else { 0 };
            let dock = self.dock();
            // dock: faixa transparente em cima, para os ícones crescerem embaixo do mouse
            self.extra = if dock && self.cfg.mac_ampliar {
                (self.px(self.cfg.tamanho_icone.clamp(16, 48)) as f32 * (self.cfg.mac_ampliacao.clamp(1.0, 2.2) - 1.0)).ceil() as i32 + self.px(4)
            } else {
                0
            };
            self.margem_dock = if dock { m } else { 0 };
            // dock que se esconde não reserva espaço (as janelas maximizadas vão até embaixo)
            let reserva = if dock && self.cfg.dock_ocultar { 0 } else { h + m };
            let em_cima = self.cfg.posicao == "cima";
            let mut d: APPBARDATA = std::mem::zeroed();
            d.cbSize = std::mem::size_of::<APPBARDATA>() as u32;
            d.hWnd = self.hwnd;
            d.uCallbackMessage = WM_APPBAR;
            d.rc = RECT { left: 0, top: 0, right: sw, bottom: sh };
            if reserva == 0 {
                if self.appbar {
                    bandeja::com_explorer_na_frente(|| {
                        SHAppBarMessage(ABM_REMOVE, &mut d);
                    });
                    self.appbar = false;
                    self.ultimo_appbar = None;
                    let a = area_de_trabalho(self.hwnd);
                    let livre = (a.0, a.1, a.2, a.3.max(sh));
                    self.area_antes = Some(livre);
                    encaixar_maximizadas(self.hwnd, livre);
                    self.tentativas_area = 0;
                    SetTimer(self.hwnd, T_AREA, 400, None);
                }
                d.rc = RECT { left: 0, top: 0, right: sw, bottom: sh };
            } else {
            if !self.appbar {
                SHAppBarMessage(ABM_NEW, &mut d);
                self.appbar = true;
            }
            // reserva o espaço: janelas maximizadas não ficam por baixo da barra
            d.uEdge = if em_cima { ABE_TOP } else { ABE_BOTTOM };
            d.rc = RECT { left: 0, top: if em_cima { 0 } else { sh - reserva }, right: sw, bottom: if em_cima { reserva } else { sh } };
            SHAppBarMessage(ABM_QUERYPOS, &mut d);
            if em_cima {
                d.rc.bottom = d.rc.top + reserva;
            } else {
                d.rc.top = d.rc.bottom - reserva;
            }
            let alvo = (d.rc.left, d.rc.top, d.rc.right, d.rc.bottom);
            if self.ultimo_appbar != Some(alvo) {
                // só avisa o Windows quando muda de verdade (senão a barra e o YASB ficam se empurrando)
                bandeja::com_explorer_na_frente(|| {
                    SHAppBarMessage(ABM_SETPOS, &mut d);
                });
                self.ultimo_appbar = Some(alvo);
                // janelas maximizadas: encaixa no espaço novo (agora e de novo daqui a pouco, quando o Windows terminar)
                let a = area_de_trabalho(self.hwnd);
                let livre = if em_cima { (a.0, d.rc.bottom, a.2, a.3) } else { (a.0, a.1, a.2, d.rc.top) };
                self.area_antes = Some(livre);
                encaixar_maximizadas(self.hwnd, livre);
                self.tentativas_area = 0;
                SetTimer(self.hwnd, T_AREA, 400, None);
            }
            }
            // o dock ocupa a largura toda (transparente fora dele) para poder crescer para os lados;
            // a margem de baixo fica dentro da janela, assim a beirada da tela ainda chama o dock escondido
            let (x, larg) = if dock { (d.rc.left, d.rc.right - d.rc.left) } else { (d.rc.left + m, d.rc.right - d.rc.left - 2 * m) };
            if dock && self.cfg.dock_ocultar && self.dock_mostrar && self.mouse_x.is_none() {
                // acabou de ligar "ocultar" (ou a barra abriu agora) sem o mouse em cima: some daqui a pouco
                SetTimer(self.hwnd, T_OCULTAR, 1200, None);
            }
            let alt_janela = h + self.extra + self.margem_dock;
            let y = if em_cima { d.rc.top + m } else if dock { d.rc.bottom - alt_janela } else { d.rc.bottom - m - h };
            let janela = (x, y, larg, alt_janela);
            if self.ultima_janela != Some(janela) {
                self.pos_janela = (x, y);
                // escondida por causa de tela cheia: só move, não mostra
                let mostrar = if self.escondida_tela_cheia { 0 } else { SWP_SHOWWINDOW };
                SetWindowPos(self.hwnd, HWND_TOPMOST, x, y, larg, alt_janela, SWP_NOACTIVATE | mostrar);
                self.ultima_janela = Some(janela);
                self.tela = None;
            }
            // efeito vidro (desfoque do que está atrás): só quando a opção muda
            let vid = (self.cfg.efeito_vidro, self.cfg.flutuante, self.cfg.cantos_barra, larg, h);
            if self.ultimo_vidro != Some(vid) {
                vidro(self.hwnd, self.cfg.efeito_vidro);
                if self.cfg.efeito_vidro && self.cfg.flutuante {
                    let r = self.px(self.cfg.cantos_barra.clamp(0, 24)) * 2;
                    SetWindowRgn(self.hwnd, CreateRoundRectRgn(0, 0, larg + 1, h + 1, r, r), 1);
                } else {
                    SetWindowRgn(self.hwnd, 0, 1);
                }
                self.ultimo_vidro = Some(vid);
            }
        }
    }

    /// Os mesmos estilos prontos das Configurações do Orion.
    fn usar_preset(&mut self, nome: &str) {
        let c = &mut self.cfg;
        match nome {
            "win11" => {
                c.estilo = "win11".into(); c.alinhamento = "centro".into(); c.altura = 48; c.mostrar_rotulos = false;
                c.cantos = 4; c.tamanho_icone = 24; c.cor_fundo = "#1c1c1c".into(); c.cor_botao_hover = "#2d2d2d".into();
                c.cor_botao_ativo = "#2d2d2d".into(); c.menu_posicao = "centro".into();
            }
            "mac" => {
                c.estilo = "mac".into(); c.altura = 58; c.tamanho_icone = 40; c.cantos = 8; c.cantos_barra = 18;
                c.margem = 6; c.cor_fundo = "#1e1f26".into(); c.cor_botao_hover = "#2e2f38".into();
                c.cor_botao_ativo = "#2e2f38".into(); c.opacidade = 210; c.indicador = "ponto".into(); c.linha_topo = true;
                c.mac_ampliar = true;
            }
            "classico" => {
                c.estilo = "win10".into(); c.alinhamento = "esquerda".into(); c.altura = 40; c.mostrar_rotulos = true;
                c.cantos = 0; c.tamanho_icone = 20; c.cor_fundo = "#101010".into(); c.cor_botao_hover = "#2b2b2b".into();
                c.cor_botao_ativo = "#383838".into(); c.menu_posicao = "barra".into();
            }
            _ => {
                c.estilo = "win10".into(); c.alinhamento = "esquerda".into(); c.altura = 40; c.mostrar_rotulos = false;
                c.cantos = 0; c.tamanho_icone = 24; c.cor_fundo = "#101010".into(); c.cor_botao_hover = "#2b2b2b".into();
                c.cor_botao_ativo = "#333333".into(); c.menu_posicao = "barra".into();
            }
        }
    }

    fn aplicar_preset(&mut self) {
        // o preset só preenche o que não foi mudado à mão (o Orion grava o preset escolhido com tudo junto)
        if self.cfg.estilo == "win11" && self.cfg.alinhamento.is_empty() {
            self.cfg.alinhamento = "centro".into();
        }
    }

    fn mac(&self) -> bool {
        self.cfg.estilo == "mac"
    }

    /// Dock do estilo Mac (a barra de baixo, só com os apps).
    fn dock(&self) -> bool {
        self.mac() && !topo()
    }

    /// Estilo Mac: cada metade (dock embaixo e barra em cima) fica só com o que é dela.
    /// Isso vale só na memória: no arquivo continua o que você escolheu (ver `salvar_config`).
    fn ajustar_modo(&mut self) {
        let c = &mut self.cfg;
        if topo() {
            c.posicao = "cima".into(); c.flutuante = false; c.altura = c.topo_altura.clamp(24, 40);
            c.orion_na_barra = false; c.botao_iniciar = true; c.alinhamento = "esquerda".into();
            c.mostrar_rotulos = false; c.substituir_barra_windows = false; c.mostrar_area_de_trabalho = false;
            c.menu_posicao = "barra".into();
        } else if c.estilo == "mac" {
            c.posicao = "baixo".into(); c.flutuante = true; c.alinhamento = "centro".into(); c.mostrar_rotulos = false;
            c.mostrar_relogio = false; c.mostrar_bandeja = false; c.mostrar_setinha = false;
            c.mostrar_area_de_trabalho = false; c.menu_tecla_windows = false; c.efeito_vidro = false;
            c.menu_posicao = "centro".into();
        }
    }

    /// Volta para o que está no arquivo e aplica o modo de novo (depois de salvar uma mudança).
    fn recarregar_memoria(&mut self) {
        self.cfg = self.cru.clone();
        self.aplicar_preset();
        self.ajustar_modo();
    }

    /// Estilo Mac: o dock abre a barra de cima (o mesmo programa com --topo) e fecha ela quando o estilo muda.
    fn cuidar_topo(&mut self) {
        if topo() {
            return;
        }
        let quer = self.mac();
        if let Some(f) = self.filho.as_mut() {
            let morreu = !matches!(f.try_wait(), Ok(None));
            if !quer || morreu {
                let _ = f.kill();
                let _ = f.wait();
                self.filho = None;
            }
        }
        if quer && self.filho.is_none() && self.filho_vezes < 5 {
            use std::os::windows::process::CommandExt;
            if let Ok(exe) = std::env::current_exe() {
                let pid = unsafe { GetCurrentProcessId() };
                let r = std::process::Command::new(exe).arg(&self.cfg_caminho).arg("--topo").arg("--pai").arg(pid.to_string())
                    .creation_flags(0x0800_0000).spawn();
                if let Ok(f) = r {
                    self.filho = Some(f);
                    self.filho_vezes += 1;
                }
            }
        }
    }

    fn ler_config(&mut self) -> bool {
        let mt = std::fs::metadata(&self.cfg_caminho).and_then(|m| m.modified()).ok();
        if mt.is_some() && mt == self.cfg_mtime {
            return false;
        }
        self.cfg_mtime = mt;
        if let Ok(txt) = std::fs::read_to_string(&self.cfg_caminho) {
            if let Ok(c) = serde_json::from_str::<Config>(&txt) {
                self.cru = c.clone();
                self.cfg = c;
                self.aplicar_preset();
                self.ajustar_modo();
                return true;
            }
        }
        false
    }

    /// Aplica tudo depois de mudar a configuração (pelo arquivo ou pelo menu do botão direito).
    fn aplicar_config(&mut self) {
        atualizar_gancho(self.cfg.menu_ativo && self.cfg.menu_tecla_windows);
        self.cuidar_topo();
        if !self.dock_mostrar && !self.cfg.dock_ocultar {
            self.dock_mostrar = true;
        }
        if self.cfg.mostrar_setinha { bandeja::iniciar(redesenhar_barra) } else { bandeja::parar() }
        unsafe { SetTimer(self.hwnd, T_ORB, 50, None) };
        if self.cfg.substituir_barra_windows {
            self.esconder_windows();
        } else {
            self.devolver_windows();
        }
        self.criar_fontes();
        self.posicionar();
        self.atualizar_janelas();
        self.montar();
    }

    /// Mudança feita pelo menu: salva, aplica e redesenha.
    fn mudar(&mut self, f: impl FnOnce(&mut Config)) {
        f(&mut self.cfg);
        self.salvar_config();
        self.recarregar_memoria();
        self.aplicar_config();
    }

    fn estilo_menu(&self) -> contexto::Estilo {
        contexto::Estilo { fundo: cor(&self.cfg.cor_fundo, 0x101010), destaque: self.destaque(), texto: cor(&self.cfg.cor_texto, 0xffffff), esc: self.escala }
    }

    fn salvar_config(&mut self) {
        // o que o estilo Mac troca só vale enquanto ele está ligado: no arquivo fica o que você escolheu
        let mut c = self.cfg.clone();
        let r = &self.cru;
        if topo() {
            c.posicao = r.posicao.clone(); c.flutuante = r.flutuante; c.altura = r.altura; c.orion_na_barra = r.orion_na_barra;
            c.botao_iniciar = r.botao_iniciar; c.alinhamento = r.alinhamento.clone(); c.mostrar_rotulos = r.mostrar_rotulos;
            c.substituir_barra_windows = r.substituir_barra_windows; c.mostrar_area_de_trabalho = r.mostrar_area_de_trabalho;
            c.menu_posicao = r.menu_posicao.clone();
        } else if c.estilo == "mac" && r.estilo == "mac" {
            c.posicao = r.posicao.clone(); c.flutuante = r.flutuante; c.alinhamento = r.alinhamento.clone();
            c.mostrar_rotulos = r.mostrar_rotulos; c.mostrar_relogio = r.mostrar_relogio; c.mostrar_bandeja = r.mostrar_bandeja;
            c.mostrar_setinha = r.mostrar_setinha; c.mostrar_area_de_trabalho = r.mostrar_area_de_trabalho;
            c.menu_tecla_windows = r.menu_tecla_windows; c.efeito_vidro = r.efeito_vidro; c.menu_posicao = r.menu_posicao.clone();
        }
        if let Ok(txt) = serde_json::to_string_pretty(&c) {
            let _ = std::fs::write(&self.cfg_caminho, txt);
            self.cfg_mtime = std::fs::metadata(&self.cfg_caminho).and_then(|m| m.modified()).ok();
        }
        self.cru = c;
    }

    fn criar_fontes(&mut self) {
        unsafe {
            if self.fonte != 0 {
                DeleteObject(self.fonte);
                DeleteObject(self.fonte_peq);
            }
            let nome = w("Segoe UI");
            self.fonte = CreateFontW(-self.px(12), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, ANTIALIASED_QUALITY as u32, 0, nome.as_ptr());
            self.fonte_peq = CreateFontW(-self.px(11), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, ANTIALIASED_QUALITY as u32, 0, nome.as_ptr());
            if self.fonte_icones != 0 {
                DeleteObject(self.fonte_icones);
            }
            self.face_icones = face_icones();
            let f = w(&self.face_icones);
            if self.fonte_peq_ic != 0 {
                DeleteObject(self.fonte_peq_ic);
            }
            self.fonte_peq_ic = CreateFontW(-self.px(11), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, ANTIALIASED_QUALITY as u32, 0, f.as_ptr());
            self.fonte_icones = CreateFontW(-self.px(15), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, ANTIALIASED_QUALITY as u32, 0, f.as_ptr());
            if self.fonte_titulo != 0 {
                DeleteObject(self.fonte_titulo);
            }
            self.fonte_titulo = CreateFontW(-self.px(12), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, ANTIALIASED_QUALITY as u32, 0, nome.as_ptr());
            tela::limpar_textos();
        }
    }

    // ---- monta a lista de botões e onde cada um fica
    // A ordem é fixa: cada app fica onde apareceu (e onde você arrastar), igual à barra do Windows.
    fn montar(&mut self) {
        let mut rc: RECT = unsafe { std::mem::zeroed() };
        unsafe { GetClientRect(self.hwnd, &mut rc) };
        let h = self.altura();
        let win11 = self.cfg.estilo == "win11";
        let larg_icone = if self.dock() {
            self.px(self.cfg.tamanho_icone.clamp(16, 48) + 14)
        } else if topo() {
            self.px(40)
        } else {
            self.px(if win11 { 44 } else { 48 })
        };
        let larg_rot = self.px(self.cfg.largura_botao.clamp(90, 320));
        let fg = unsafe { GetForegroundWindow() };
        let novo = |chave: String, alvo, icone, rotulo: String, ativo, aberto| Botao { chave, alvo, rc: RECT { left: 0, top: 0, right: 0, bottom: h }, icone, rotulo, ativo, aberto };
        let mut fixos: Vec<Botao> = vec![];
        if self.cfg.botao_iniciar {
            fixos.push(novo("iniciar".into(), Alvo::Iniciar, 0, String::new(), menu::aberto(), false));
        }
        if self.cfg.orion_na_barra {
            fixos.push(novo("orion".into(), Alvo::Orion, 0, "Orion".into(), self.orion_modo != 0, false));
        }
        // apps: fixados (que viram o botão da janela quando o programa abre) + janelas abertas
        let mut apps: Vec<Botao> = vec![];
        let mut usados: Vec<isize> = vec![];
        // a barra de cima não mostra apps (eles ficam no dock)
        let fixados = if topo() { vec![] } else { self.cfg.fixados.clone() };
        for (i, caminho) in fixados.iter().enumerate() {
            let alvo_exe = caminho.to_lowercase();
            let chave = format!("f:{alvo_exe}");
            let achada = self.janelas.iter().find(|j| !j.exe.is_empty() && j.exe == alvo_exe).map(|j| (j.hwnd, j.exe.clone(), j.titulo.clone()));
            if let Some((jh, jexe, jtit)) = achada {
                let ic = self.icone(jh, &jexe);
                usados.push(jh);
                apps.push(novo(chave, Alvo::Janela(jh), ic, jtit, jh == fg, true));
            } else {
                let ic = self.icone_exe(caminho);
                apps.push(novo(chave, Alvo::Fixado(i), ic, nome_do_exe(caminho), false, false));
            }
        }
        let janelas: Vec<(HWND, String, String)> = self.janelas.iter().filter(|j| !topo() && !usados.contains(&j.hwnd)).map(|j| (j.hwnd, j.titulo.clone(), j.exe.clone())).collect();
        for (hw, titulo, exe) in janelas {
            let ic = self.icone(hw, &exe);
            apps.push(novo(format!("j:{hw}"), Alvo::Janela(hw), ic, titulo, hw == fg, true));
        }
        let presentes: Vec<String> = apps.iter().map(|b| b.chave.clone()).collect();
        self.ordem.retain(|k| presentes.contains(k));
        for k in &presentes {
            if !self.ordem.contains(k) {
                self.ordem.push(k.clone()); // app novo entra no fim (não "pula" para a frente)
            }
        }
        let pos = |k: &str, ordem: &Vec<String>| ordem.iter().position(|o| o == k).unwrap_or(usize::MAX);
        apps.sort_by_key(|b| pos(&b.chave, &self.ordem));
        let mut esquerda = fixos;
        esquerda.extend(apps);
        if topo() && self.cfg.topo_mostrar_app {
            self.atualizar_titulo(fg);
            let (lt, _) = tela::medir(&self.titulo_app, self.fonte_titulo);
            let mut b = novo("titulo".into(), Alvo::Titulo, 0, self.titulo_app.clone(), false, false);
            b.rc.right = lt + self.px(20);
            esquerda.push(b);
        }
        let mut total = 0;
        for b in esquerda.iter_mut() {
            let larg = match b.alvo {
                Alvo::Titulo => b.rc.right,
                Alvo::Iniciar | Alvo::Orion => larg_icone,
                Alvo::Janela(_) if self.cfg.mostrar_rotulos => larg_rot,
                _ => larg_icone,
            };
            b.rc.right = larg;
            total += larg;
        }
        // lado direito: ícones de internet/som/bateria, relógio e "mostrar área de trabalho"
        let mut direita: Vec<Botao> = vec![];
        let larg_area = if self.cfg.mostrar_area_de_trabalho { self.px(if win11 { 12 } else { 8 }) } else { 0 };
        let larg_relogio = if !self.cfg.mostrar_relogio {
            0
        } else if topo() {
            tela::medir(&self.texto_relogio_linha(), self.fonte).0 + self.px(20)
        } else {
            self.px(if self.cfg.mostrar_segundos { 92 } else { 80 })
        };
        let n_band = if self.bat.is_some() { 3 } else { 2 };
        let larg_band = if self.cfg.mostrar_bandeja { self.px(24 * n_band + 16) } else { 0 };
        let mut x = rc.right - larg_area;
        let caixa = |chave: &str, alvo, l, r| Botao { chave: chave.into(), alvo, rc: RECT { left: l, top: 0, right: r, bottom: h }, icone: 0, rotulo: String::new(), ativo: false, aberto: false };
        if larg_area > 0 {
            direita.push(caixa("area", Alvo::AreaDeTrabalho, x, rc.right));
        }
        if larg_relogio > 0 {
            let mut b = caixa("relogio", Alvo::Relogio, x - larg_relogio, x);
            b.ativo = calendario::aberto();
            direita.push(b);
            x -= larg_relogio;
        }
        if larg_band > 0 {
            let mut b = caixa("bandeja", Alvo::Bandeja, x - larg_band, x);
            b.ativo = painel::aberto();
            direita.push(b);
            x -= larg_band;
        }
        if self.cfg.mostrar_setinha && bandeja::ativa() {
            // ícones que você arrastou da setinha para a barra
            let l = self.px(if win11 { 26 } else { 24 });
            let fixos = self.cfg.bandeja_fixos.clone();
            for (i, k) in fixos.iter().enumerate().rev() {
                if let Some((h, dica)) = bandeja::icone_de(k) {
                    let mut b = caixa(&format!("t:{k}"), Alvo::Tray(i), x - l, x);
                    b.icone = h;
                    b.rotulo = dica;
                    direita.push(b);
                    x -= l;
                }
            }
            let l = self.px(if win11 { 28 } else { 24 });
            let mut b = caixa("setinha", Alvo::Setinha, x - l, x);
            b.ativo = bandeja::aberto();
            direita.push(b);
            x -= l;
        }
        let limite = x - self.px(8);
        let mut inicio = if self.cfg.alinhamento == "centro" { ((rc.right - total) / 2).max(0) } else { 0 };
        if inicio + total > limite {
            inicio = 0;
        }
        let mut cx = inicio;
        for b in esquerda.iter_mut() {
            let larg = b.rc.right;
            let larg = if cx + larg > limite { (limite - cx).max(0) } else { larg };
            b.rc.left = cx;
            b.rc.right = cx + larg;
            cx += larg;
        }
        esquerda.retain(|b| b.rc.right > b.rc.left + self.px(10));
        esquerda.extend(direita);
        // animações: quem é novo aparece subindo; quem mudou de lugar desliza até lá
        let primeira = self.anim.is_empty();
        let chaves: Vec<String> = esquerda.iter().map(|b| b.chave.clone()).collect();
        self.anim.retain(|k, _| chaves.contains(k));
        for b in &esquerda {
            let app = matches!(b.alvo, Alvo::Janela(_) | Alvo::Fixado(_));
            self.anim.entry(b.chave.clone()).or_insert(Anim {
                x: b.rc.left as f32,
                larg: (b.rc.right - b.rc.left) as f32,
                hover: 0.0,
                ativo: if b.ativo { 1.0 } else { 0.0 },
                aparecer: if primeira || !app || !self.cfg.animacoes { 1.0 } else { 0.0 },
                press: 0.0,
                zoom: 1.0,
            });
        }
        self.botoes = esquerda;
        self.conferir_dock_livre();
        self.pedir_animacao();
    }

    fn pedir_animacao(&mut self) {
        if !self.animando {
            self.animando = true;
            self.ultimo_quadro = Instant::now();
            tela::quadros_ligar(self.hwnd);
        }
    }

    /// Um passo de animação (60 por segundo, só enquanto algo está se mexendo). Devolve true se ainda falta.
    fn passo_animacao(&mut self) -> bool {
        let rapido = !self.cfg.animacoes;
        // anda conforme o tempo que passou de verdade (mesma velocidade mesmo se um quadro atrasar)
        let dt = self.ultimo_quadro.elapsed().as_secs_f32().clamp(0.001, 0.05);
        self.ultimo_quadro = Instant::now();
        let vel = self.cfg.velocidade_animacao.clamp(0.3, 3.0) * dt / 0.0156;
        let mut falta = false;
        let arrastando = self.arrasto.as_ref().filter(|a| a.ativo).map(|a| a.chave.clone());
        let dock = self.dock();
        let amp = if dock && self.cfg.mac_ampliar { self.cfg.mac_ampliacao.clamp(1.0, 2.2) } else { 1.0 };
        let raio_zoom = self.px(self.cfg.tamanho_icone.clamp(16, 48) + 14) as f32 * 1.7;
        let mx = if arrastando.is_some() { None } else { self.mouse_x };
        let mut aproxima = |v: &mut f32, alvo: f32, k: f32, tol: f32| {
            if rapido {
                *v = alvo;
                return;
            }
            let d = alvo - *v;
            if d.abs() < tol {
                *v = alvo;
            } else {
                *v += d * (1.0 - (1.0 - k).powf(vel));
                falta = true;
            }
        };
        for b in &self.botoes {
            if let Some(a) = self.anim.get_mut(&b.chave) {
                if arrastando.as_deref() != Some(b.chave.as_str()) {
                    aproxima(&mut a.x, b.rc.left as f32, 0.3, 0.5);
                }
                aproxima(&mut a.larg, (b.rc.right - b.rc.left) as f32, 0.3, 0.5);
                aproxima(&mut a.hover, if self.hover == Some(b.alvo) { 1.0 } else { 0.0 }, 0.25, 0.02);
                aproxima(&mut a.ativo, if b.ativo { 1.0 } else { 0.0 }, 0.22, 0.02);
                aproxima(&mut a.aparecer, 1.0, 0.16, 0.02);
                aproxima(&mut a.press, if self.pressionado.as_deref() == Some(b.chave.as_str()) { 1.0 } else { 0.0 }, 0.35, 0.02);
                // dock: cresce conforme a distância do mouse (curva suave, os vizinhos crescem um pouco também)
                let alvo_zoom = match mx {
                    Some(m) if amp > 1.0 => {
                        let d = (m as f32 - (b.rc.left + b.rc.right) as f32 / 2.0) / raio_zoom;
                        1.0 + (amp - 1.0) * (-d * d).exp()
                    }
                    _ => 1.0,
                };
                aproxima(&mut a.zoom, alvo_zoom, 0.38, 0.003);
            }
        }
        let alvo_desc = if dock && self.cfg.dock_ocultar && !self.dock_mostrar && !self.dock_livre { 1.0 } else { 0.0 };
        aproxima(&mut self.descida, alvo_desc, 0.22, 0.004);
        falta || arrastando.is_some()
    }

    fn icone(&mut self, hwnd: HWND, exe: &str) -> HICON {
        if let Some(&i) = self.icones.get(&hwnd) {
            return i;
        }
        let mut ic = icone_da_janela(hwnd);
        // ícone da janela pequeno (16/32 px) e o do programa é o mesmo app: o do programa é maior e fica mais liso
        let pequeno = ic == 0 || tamanho_icone(ic) < self.px(self.cfg.tamanho_icone.clamp(16, 40));
        if pequeno && !exe.is_empty() && !exe.ends_with("applicationframehost.exe") {
            let e = self.icone_exe(exe);
            if e != 0 {
                ic = e;
            }
        }
        self.icones.insert(hwnd, ic);
        ic
    }

    fn icone_exe(&mut self, caminho: &str) -> HICON {
        let k = caminho.to_lowercase();
        if let Some(&i) = self.icones_exe.get(&k) {
            return i;
        }
        let ic = icone_do_exe(caminho);
        self.icones_exe.insert(k, ic);
        ic
    }

    fn atualizar_janelas(&mut self) -> bool {
        let mut novas = listar_janelas(self.hwnd);
        if !self.cfg.ocultos.is_empty() {
            let ocultos: Vec<String> = self.cfg.ocultos.iter().map(|o| o.to_lowercase()).collect();
            novas.retain(|j| !ocultos.contains(&j.exe));
        }
        let mut a: Vec<(isize, &str)> = novas.iter().map(|j| (j.hwnd, j.titulo.as_str())).collect();
        let mut b: Vec<(isize, &str)> = self.janelas.iter().map(|j| (j.hwnd, j.titulo.as_str())).collect();
        a.sort();
        b.sort();
        let mudou = a != b;
        let vivas: Vec<isize> = novas.iter().map(|j| j.hwnd).collect();
        self.icones.retain(|k, _| vivas.contains(k));
        self.janelas = novas;
        mudou
    }

    fn texto_relogio(&self) -> String {
        let mut st: SYSTEMTIME = unsafe { std::mem::zeroed() };
        unsafe { GetLocalTime(&mut st) };
        texto_do_relogio(&st, self.cfg.mostrar_segundos, self.cfg.relogio_12h, self.cfg.mostrar_dia_semana)
    }

    /// Barra de cima: data e hora numa linha só ("ter. 08/12/2026   15:45").
    fn texto_relogio_linha(&self) -> String {
        let rel = self.texto_relogio();
        let (hora, data) = rel.split_once('|').unwrap_or((rel.as_str(), ""));
        if self.cfg.mostrar_data { format!("{data}   {hora}") } else { hora.to_string() }
    }

    /// Nome do app em foco para a barra de cima (o nome de verdade do programa, ex.: "Google Chrome").
    fn atualizar_titulo(&mut self, fg: HWND) {
        if fg != 0 && fg != self.hwnd {
            let achada = self.janelas.iter().find(|j| j.hwnd == fg).map(|j| (j.exe.clone(), j.titulo.clone()));
            if let Some((exe, titulo)) = achada {
                self.titulo_app = if exe.is_empty() {
                    titulo
                } else {
                    self.nomes_apps.entry(exe.clone()).or_insert_with(|| descricao_do_exe(&exe).unwrap_or_else(|| nome_do_exe(&exe))).clone()
                };
            } else {
                let c = classe_janela(fg);
                if c == "Progman" || c == "WorkerW" {
                    self.titulo_app = "Área de trabalho".into();
                }
            }
        }
        if self.titulo_app.is_empty() {
            self.titulo_app = "Área de trabalho".into();
        }
    }

    /// Dock com "ocultar": confere se alguma janela aberta cobre o lugar dele (área de trabalho limpa = dock à vista).
    fn conferir_dock_livre(&mut self) {
        if !(self.dock() && self.cfg.dock_ocultar) {
            return;
        }
        let lay = self.layout_dock();
        let (Some(a), Some(b)) = (lay.first(), lay.last()) else { return };
        let (ox, oy) = self.pos_janela;
        let alt = self.altura();
        let area = RECT { left: ox + a.0 as i32, top: oy + self.extra, right: ox + b.1 as i32, bottom: oy + self.extra + alt + self.margem_dock };
        let livre = !self.janelas.iter().any(|j| unsafe {
            let mut r: RECT = std::mem::zeroed();
            IsIconic(j.hwnd) == 0 && IsWindowVisible(j.hwnd) != 0 && GetWindowRect(j.hwnd, &mut r) != 0
                && r.left < area.right && r.right > area.left && r.top < area.bottom && r.bottom > area.top
        });
        if livre != self.dock_livre {
            self.dock_livre = livre;
            self.pedir_animacao();
        }
    }

    /// Dock: onde cada ícone está agora (centralizado; os vizinhos abrem espaço para quem cresceu).
    fn layout_dock(&self) -> Vec<(f32, f32, f32)> {
        let mut v: Vec<(f32, f32, f32)> = Vec::with_capacity(self.botoes.len());
        let mut total = 0.0;
        for b in &self.botoes {
            let (larg, z) = self.anim.get(&b.chave).map(|a| (a.larg, a.zoom)).unwrap_or(((b.rc.right - b.rc.left) as f32, 1.0));
            v.push((total, total + larg * z, z));
            total += larg * z;
        }
        let mut rc: RECT = unsafe { std::mem::zeroed() };
        unsafe { GetClientRect(self.hwnd, &mut rc) };
        let ini = ((rc.right as f32 - total) / 2.0).round();
        for p in v.iter_mut() {
            p.0 += ini;
            p.1 += ini;
        }
        v
    }

    // ---------------------------------------------------------------- desenho
    /// Desenha a barra inteira (tudo suavizado) e entrega para a janela.
    fn renderizar(&mut self) {
        if self.escondida_tela_cheia {
            return;
        }
        if self.dock() {
            self.renderizar_dock();
            return;
        }
        let mut rc: RECT = unsafe { std::mem::zeroed() };
        unsafe { GetClientRect(self.hwnd, &mut rc) };
        let (larg, alt) = (rc.right.max(1), rc.bottom.max(1));
        let mut t = match self.tela.take() {
            Some(t) if t.w == larg && t.h == alt => t,
            _ => tela::Tela::nova(larg, alt),
        };
        t.limpar();
        let fundo = cor(&self.cfg.cor_fundo, 0x101010);
        let destaque = self.destaque();
        let texto = cor(&self.cfg.cor_texto, 0xffffff);
        let hover_c = cor(&self.cfg.cor_botao_hover, 0x2b2b2b);
        let ativo_c = cor(&self.cfg.cor_botao_ativo, 0x333333);
        let win11 = self.cfg.estilo == "win11";
        let em_cima = self.cfg.posicao == "cima";
        let opac = (self.cfg.opacidade as f32 / 255.0).max(0.004); // nunca 0: senão o clique "atravessa"
        let raio_barra = if self.cfg.flutuante { self.px(self.cfg.cantos_barra.clamp(0, 24)) as f32 } else { 0.0 };
        let (lf, af) = (larg as f32, alt as f32);
        // fundo: só ele fica transparente
        t.caixa(0.0, 0.0, lf, af, raio_barra, fundo, opac);
        if self.cfg.linha_topo {
            let borda = misturar(fundo, 0xffffff, 0.16);
            if self.cfg.flutuante {
                t.contorno(0.0, 0.0, lf, af, raio_barra, borda, 0.8);
            } else {
                let y = if em_cima { af - 1.0 } else { 0.0 };
                t.caixa(0.0, y, lf, y + 1.0, 0.0, borda, 0.7);
            }
        }
        let cantos = self.px(self.cfg.cantos.clamp(0, 16).max(if win11 { 4 } else { 0 })) as f32;
        let tam_base = self.px(self.cfg.tamanho_icone.clamp(16, 40));
        let arrastado = self.arrasto.as_ref().filter(|a| a.ativo).map(|a| (a.chave.clone(), a.x - a.ofs));
        let ordem: Vec<usize> = {
            let mut o: Vec<usize> = (0..self.botoes.len()).collect();
            if let Some((k, _)) = &arrastado {
                o.sort_by_key(|&i| (self.botoes[i].chave == *k) as u8);
            }
            o
        };
        self.orb_fundo = None;
        for i in ordem {
            let (chave, alvo, br, icone, ativo, aberto) = {
                let b = &self.botoes[i];
                (b.chave.clone(), b.alvo, b.rc, b.icone, b.ativo, b.aberto)
            };
            let a = self.anim.get(&chave).copied().unwrap_or(Anim { x: br.left as f32, larg: (br.right - br.left) as f32, hover: 0.0, ativo: 0.0, aparecer: 1.0, press: 0.0, zoom: 1.0 });
            let sendo_arrastado = arrastado.as_ref().map(|(k, _)| *k == chave).unwrap_or(false);
            let x0 = if sendo_arrastado { arrastado.as_ref().unwrap().1 as f32 } else { a.x };
            let x1 = x0 + a.larg;
            let sobe = (1.0 - a.aparecer) * af * 0.7;
            let some = a.aparecer.clamp(0.0, 1.0); // app novo aparece (sobe + fade)
            let margem = if win11 { self.px(4) as f32 } else { self.px(1) as f32 };
            let (cx0, cy0, cx1, cy1) = (x0 + margem, margem + sobe, x1 - margem, af - margem + sobe);
            let fundo_botao = |t: &mut tela::Tela| {
                let mut c = fundo;
                let mut forca: f32 = 0.0;
                if a.ativo > 0.0 {
                    c = ativo_c;
                    forca = a.ativo * 0.9;
                }
                if a.hover > 0.0 {
                    c = misturar(c, hover_c, if forca > 0.0 { a.hover } else { 1.0 });
                    forca = forca.max(a.hover * 0.9);
                }
                if forca > 0.01 {
                    t.caixa(cx0, cy0, cx1, cy1, cantos, c, forca);
                    if win11 {
                        // brilho fininho na borda de cima (como o Windows 11)
                        t.contorno(cx0, cy0, cx1, cy1, cantos, 0xffffff, 0.05 * forca);
                    }
                }
            };
            let encolhe = 1.0 - 0.12 * a.press;
            match alvo {
                Alvo::Iniciar => {
                    fundo_botao(&mut t);
                    let tam = self.px(if win11 { 18 } else { 16 }) as f32 * encolhe;
                    let (mx, my) = ((x0 + x1) / 2.0, af / 2.0 + sobe);
                    let q = (tam - self.px(2) as f32) / 2.0;
                    let gap = self.px(2) as f32;
                    let c = if win11 { misturar(destaque, 0xffffff, 0.15) } else { misturar(texto, destaque, a.hover) };
                    for (dx, dy) in [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)] {
                        let px0 = mx - tam / 2.0 + dx * (q + gap);
                        let py0 = my - tam / 2.0 + dy * (q + gap);
                        // Win 11: cada quadradinho com um degradê leve (de cima pra baixo)
                        let c2 = if win11 { misturar(c, destaque, dy * 0.5) } else { c };
                        t.caixa(px0, py0, px0 + q, py0 + q, if win11 { self.px(1) as f32 } else { 0.0 }, c2, 1.0);
                    }
                }
                Alvo::Orion => {
                    // guarda o que tem atrás da bolinha: nos quadros seguintes só ela é redesenhada
                    let lado = self.px(self.cfg.orb_tamanho.clamp(18, 44)).min(alt) + self.px(8);
                    let r = RECT { left: ((x0 + x1) / 2.0) as i32 - lado / 2, top: (alt - lado) / 2, right: ((x0 + x1) / 2.0) as i32 + lado / 2, bottom: (alt + lado) / 2 };
                    let copia = copiar_area(&mut t, &r);
                    let tam_orb = self.px(self.cfg.orb_tamanho.clamp(18, 44)).min(t.h) as f32;
                    self.orb_fundo = Some((r, copia, af / 2.0, tam_orb));
                    self.pintar_orb(&mut t, (x0 + x1) / 2.0, af / 2.0, a.hover);
                }
                Alvo::Janela(_) | Alvo::Fixado(_) => {
                    if sendo_arrastado {
                        // sombra embaixo de quem está sendo arrastado
                        t.caixa(cx0 + 1.0, cy0 + 3.0, cx1 + 1.0, cy1 + 3.0, cantos + 2.0, 0x000000, 0.25);
                        t.caixa(cx0, cy0, cx1, cy1, cantos, misturar(hover_c, 0xffffff, 0.08), 1.0);
                    } else {
                        fundo_botao(&mut t);
                    }
                    let com_rotulo = self.cfg.mostrar_rotulos && matches!(alvo, Alvo::Janela(_));
                    let tam = ((tam_base as f32) * encolhe).round() as i32;
                    let ix = if com_rotulo { x0 as i32 + self.px(10) } else { ((x0 + x1) as i32 - tam) / 2 };
                    let iy = (alt - tam) / 2 + sobe as i32;
                    match tela::icone(icone, tam) {
                        Some(img) => t.imagem(&img, tam, tam, ix, iy, some),
                        None => t.caixa(ix as f32, iy as f32, (ix + tam) as f32, (iy + tam) as f32, self.px(4) as f32, misturar(fundo, texto, 0.25), some),
                    }
                    if com_rotulo {
                        let rr = RECT { left: ix + tam + self.px(8), top: sobe as i32, right: x1 as i32 - self.px(8), bottom: alt + sobe as i32 };
                        t.texto(&self.botoes[i].rotulo, self.fonte, rr, 0, texto, some);
                    }
                    // marquinha de app aberto: cresce quando o app está em foco
                    if aberto && !sendo_arrastado {
                        let lh = self.px(if win11 { 3 } else { 2 }) as f32;
                        let ponto = self.cfg.indicador == "ponto";
                        let (pequeno, grande) = if ponto { (lh * 1.6, lh * 1.6 + self.px(8) as f32) }
                                                else if win11 { (self.px(6) as f32, self.px(16) as f32) }
                                                else { let l = x1 - x0 - if com_rotulo { 0.0 } else { self.px(10) as f32 }; (l * 0.55, l) };
                        let lw = pequeno + (grande - pequeno) * a.ativo.max(a.hover * 0.4);
                        let altura_ind = if ponto { lh * 1.6 } else { lh };
                        let lx = (x0 + x1 - lw) / 2.0;
                        let folga = if win11 || ponto { self.px(2) as f32 } else { 0.0 };
                        let ly = if em_cima { folga } else { af - altura_ind - folga };
                        let c = misturar(misturar(texto, fundo, 0.45), destaque, a.ativo.max(if win11 { 0.0 } else { 0.6 }));
                        t.caixa(lx, ly, lx + lw, ly + altura_ind, if win11 || ponto { altura_ind / 2.0 } else { 0.0 }, c, 1.0);
                    }
                }
                Alvo::Tray(_) => {
                    let f = a.hover;
                    if f > 0.01 || sendo_arrastado {
                        t.caixa(cx0, cy0, cx1, cy1, cantos.max(self.px(4) as f32), hover_c, if sendo_arrastado { 1.0 } else { f * 0.9 });
                    }
                    let tam = (self.px(16) as f32 * encolhe).round() as i32;
                    if let Some(img) = tela::icone(icone, tam) {
                        // arrastando para fora da barra: fica meio transparente (vai sair)
                        let sai = sendo_arrastado && self.arrasto_fora;
                        t.imagem(&img, tam, tam, ((x0 + x1) as i32 - tam) / 2, (alt - tam) / 2, if sai { 0.4 } else { 1.0 });
                    }
                }
                Alvo::Bandeja | Alvo::Setinha | Alvo::Relogio => {
                    let f = a.hover.max(if ativo { 1.0 } else { 0.0 });
                    if f > 0.01 {
                        t.caixa(cx0, cy0, cx1, cy1, cantos.max(self.px(4) as f32), hover_c, f * 0.9);
                    }
                    let rint = RECT { left: x0 as i32, top: 0, right: x1 as i32, bottom: alt };
                    if alvo == Alvo::Bandeja {
                        let n = if self.bat.is_some() { 3 } else { 2 };
                        let passo = self.px(24);
                        let x_ini = (rint.left + rint.right - passo * n) / 2;
                        let mut glifos = vec![painel_icone_rede(&self.rede), painel_icone_volume(self.vol.0, self.vol.1)];
                        if let Some((pct, carregando)) = self.bat {
                            glifos.push(icone_bateria(pct, carregando));
                        }
                        for (k, g) in glifos.iter().enumerate() {
                            let r = RECT { left: x_ini + k as i32 * passo, top: 0, right: x_ini + (k as i32 + 1) * passo, bottom: alt };
                            t.texto(g, self.fonte_icones, r, 1, texto, 1.0);
                        }
                    } else if alvo == Alvo::Setinha {
                        // aberta, a setinha vira para o outro lado
                        let pra_cima = em_cima == ativo;
                        t.texto(if pra_cima { "\u{E70E}" } else { "\u{E70D}" }, self.fonte_peq_icones(), rint, 1, texto, 1.0);
                    } else {
                        let rel = self.texto_relogio();
                        let mut partes = rel.split('|');
                        let hora = partes.next().unwrap_or("").to_string();
                        let data = partes.next().unwrap_or("").to_string();
                        if topo() {
                            t.texto(&self.texto_relogio_linha(), self.fonte, rint, 1, texto, 1.0);
                        } else if self.cfg.mostrar_data && alt >= self.px(34) {
                            let meio = alt / 2;
                            let (_, h1) = tela::medir(&hora, self.fonte_peq);
                            t.texto(&hora, self.fonte_peq, RECT { left: rint.left, top: meio - h1, right: rint.right, bottom: meio + 1 }, 1, texto, 1.0);
                            t.texto(&data, self.fonte_peq, RECT { left: rint.left, top: meio - 1, right: rint.right, bottom: meio + h1 }, 1, texto, 1.0);
                        } else {
                            t.texto(&hora, self.fonte, rint, 1, texto, 1.0);
                        }
                    }
                }
                Alvo::Titulo => {
                    let r = RECT { left: x0 as i32 + self.px(8), top: 0, right: x1 as i32, bottom: alt };
                    t.texto(&self.botoes[i].rotulo, self.fonte_titulo, r, 0, texto, 1.0);
                }
                Alvo::AreaDeTrabalho => {
                    let c = misturar(misturar(fundo, texto, 0.3), destaque, a.hover);
                    t.caixa(x0, self.px(8) as f32, x0 + 1.0, af - self.px(8) as f32, 0.0, c, 1.0);
                }
            }
        }
        t.mostrar(self.hwnd, self.pos_janela.0, self.pos_janela.1, 255);
        self.tela = Some(t);
    }

    /// Só a bolinha mudou: devolve o fundo dela e pinta de novo (bem mais leve que redesenhar tudo).
    fn renderizar_orb(&mut self) {
        if self.escondida_tela_cheia {
            return;
        }
        let (Some(mut t), Some((r, copia, cy_orb, tam_orb))) = (self.tela.take(), self.orb_fundo.take()) else {
            self.renderizar();
            return;
        };
        let (r, copia, cy, tam) = (r, copia, cy_orb, tam_orb);
        colar_area(&mut t, &r, &copia);
        let hover = self.anim.get("orion").map(|a| a.hover).unwrap_or(0.0);
        let cx = (r.left + r.right) as f32 / 2.0;
        self.pintar_orb_tam(&mut t, cx, cy, tam * (1.0 + 0.08 * hover));
        // só o quadradinho da bolinha é atualizado na tela (o resto da barra não é mexido)
        t.mostrar_parte(self.hwnd, self.pos_janela.0, self.pos_janela.1, 255, r);
        self.orb_fundo = Some((r, copia, cy, tam));
        self.tela = Some(t);
    }

    fn pintar_orb(&self, t: &mut tela::Tela, cx: f32, cy: f32, hover: f32) {
        let tam = self.px(self.cfg.orb_tamanho.clamp(18, 44)).min(t.h) as f32 * (1.0 + 0.08 * hover);
        self.pintar_orb_tam(t, cx, cy, tam);
    }

    fn pintar_orb_tam(&self, t: &mut tela::Tela, cx: f32, cy: f32, tam: f32) {
        let tempo = self.inicio.elapsed().as_secs_f32();
        desenhar_orb(t, cx, cy, tam, self.destaque(), self.orion_modo, self.orion_suave, tempo,
                     self.cfg.orb_respirar, self.escala);
    }

    /// Dock do estilo Mac: só os ícones num "pílula" centralizada; quem está perto do mouse cresce para cima.
    fn renderizar_dock(&mut self) {
        let mut rc: RECT = unsafe { std::mem::zeroed() };
        unsafe { GetClientRect(self.hwnd, &mut rc) };
        let (larg, alt_j) = (rc.right.max(1), rc.bottom.max(1));
        let mut t = match self.tela.take() {
            Some(t) if t.w == larg && t.h == alt_j => t,
            _ => tela::Tela::nova(larg, alt_j),
        };
        t.limpar();
        let fundo = cor(&self.cfg.cor_fundo, 0x101010);
        let destaque = self.destaque();
        let texto = cor(&self.cfg.cor_texto, 0xffffff);
        let opac = (self.cfg.opacidade as f32 / 255.0).max(0.004);
        let alt = self.altura() as f32;
        let ext = self.extra as f32;
        let desce = self.descida * (alt + self.margem_dock as f32 + self.px(4) as f32);
        let base = self.px(self.cfg.tamanho_icone.clamp(16, 48)) as f32;
        let amp = if self.cfg.mac_ampliar { self.cfg.mac_ampliacao.clamp(1.0, 2.2) } else { 1.0 };
        let lay = self.layout_dock();
        let pad = self.px(6) as f32;
        let meio = larg as f32 / 2.0;
        let (px0, px1) = match (lay.first(), lay.last()) {
            (Some(a), Some(b)) => (a.0 - pad, b.1 + pad),
            _ => (meio - pad, meio + pad),
        };
        let (y0, y1) = (ext + desce, ext + alt + desce);
        let raio = (self.px(self.cfg.cantos_barra.clamp(0, 24)) as f32).min(alt / 2.0);
        if self.descida < 0.999 {
            t.caixa(px0, y0, px1, y1, raio, fundo, opac);
            if self.cfg.linha_topo {
                t.contorno(px0, y0, px1, y1, raio, misturar(fundo, 0xffffff, 0.16), 0.8);
            }
            if self.mouse_x.is_some() && ext > 0.0 {
                // quase invisível: segura o mouse entre os ícones crescidos (senão ele "cai" no vão e o dock encolhe)
                t.caixa(px0, 0.0, px1, y0, 0.0, fundo, 0.004);
            }
        } else {
            // escondido: uma faixa quase invisível na beirada da tela chama o dock de volta
            t.caixa(px0, alt_j as f32 - self.px(2) as f32, px1, alt_j as f32, 0.0, fundo, 0.004);
        }
        let arrastado = self.arrasto.as_ref().filter(|a| a.ativo).map(|a| (a.chave.clone(), (a.x - a.ofs) as f32));
        let mut orb = None;
        let maior = (base * amp).round() as i32;
        for (i, b) in self.botoes.iter().enumerate() {
            let Some(&(lx0, lx1, z)) = lay.get(i) else { break };
            let a = self.anim.get(&b.chave).copied().unwrap_or(Anim { x: lx0, larg: lx1 - lx0, hover: 0.0, ativo: 0.0, aparecer: 1.0, press: 0.0, zoom: 1.0 });
            let (x0, x1) = match &arrastado {
                Some((k, x)) if *k == b.chave => (*x, *x + (lx1 - lx0)),
                _ => (lx0, lx1),
            };
            let cx = (x0 + x1) / 2.0;
            let some = a.aparecer.clamp(0.0, 1.0);
            let tam = base * z * (1.0 - 0.12 * a.press);
            // a base dos ícones fica parada: eles crescem para cima
            let chao = y0 + (alt + base) / 2.0 + (1.0 - some) * alt * 0.6;
            let cy = chao - tam / 2.0;
            match b.alvo {
                Alvo::Iniciar => {
                    let q = tam * 0.27;
                    let gap = (tam * 0.06).max(1.0);
                    let c = misturar(texto, destaque, a.hover.max(if b.ativo { 1.0 } else { 0.0 }));
                    for (dx, dy) in [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)] {
                        let qx = cx - q - gap / 2.0 + dx * (q + gap);
                        let qy = cy - q - gap / 2.0 + dy * (q + gap);
                        t.caixa(qx, qy, qx + q, qy + q, q * 0.22, misturar(c, destaque, dy * 0.4), 1.0);
                    }
                }
                Alvo::Orion => {
                    // fundo redondo, para a bolinha ter o mesmo peso dos ícones dos apps
                    let rf = tam * 0.48;
                    t.caixa(cx - rf, cy - rf, cx + rf, cy + rf, rf, misturar(fundo, 0x000000, 0.45), 0.95);
                    t.contorno(cx - rf, cy - rf, cx + rf, cy + rf, rf, destaque, 0.18 + 0.25 * a.hover);
                    let tam_orb = rf * 2.0;
                    let lado = (tam_orb * 1.08) as i32 + self.px(6);
                    let r = RECT { left: cx as i32 - lado / 2, top: cy as i32 - lado / 2, right: cx as i32 + lado / 2, bottom: cy as i32 + lado / 2 };
                    orb = Some((r, copiar_area(&mut t, &r), cy, tam_orb));
                    self.pintar_orb_tam(&mut t, cx, cy, tam_orb * (1.0 + 0.08 * a.hover));
                }
                Alvo::Janela(_) | Alvo::Fixado(_) => {
                    // parado: ícone no tamanho exato; crescendo: o maior, reduzido (sem gerar um ícone por tamanho)
                    let exato = (tam - base).abs() < 0.5;
                    let pedido = if exato { base as i32 } else { maior };
                    match tela::icone(b.icone, pedido) {
                        Some(img) if exato => t.imagem(&img, pedido, pedido, (cx - base / 2.0).round() as i32, (cy - base / 2.0).round() as i32, some),
                        Some(img) => t.imagem_escalada(&img, pedido, cx - tam / 2.0, cy - tam / 2.0, tam, some),
                        None => t.caixa(cx - tam / 2.0, cy - tam / 2.0, cx + tam / 2.0, cy + tam / 2.0, tam * 0.22, misturar(fundo, texto, 0.25), some),
                    }
                    if b.aberto && arrastado.as_ref().map(|(k, _)| *k != b.chave).unwrap_or(true) {
                        let r = self.px(2) as f32 * (1.0 + 0.3 * a.ativo);
                        let py = y1 - self.px(5) as f32;
                        let c = misturar(misturar(texto, fundo, 0.35), destaque, a.ativo);
                        t.caixa(cx - r, py - r, cx + r, py + r, r, c, some);
                    }
                }
                _ => {}
            }
        }
        self.orb_fundo = orb;
        t.mostrar(self.hwnd, self.pos_janela.0, self.pos_janela.1, 255);
        self.tela = Some(t);
    }

    fn fonte_peq_icones(&self) -> HFONT {
        self.fonte_peq_ic
    }

    fn indice_em(&self, x: i32, y: i32) -> Option<usize> {
        if self.dock() {
            // no dock só os ícones recebem o mouse (o resto é transparente): basta ver o x
            let xf = x as f32;
            return self.layout_dock().iter().position(|p| xf >= p.0 && xf < p.1);
        }
        self.botoes.iter().position(|b| x >= b.rc.left && x < b.rc.right && y >= b.rc.top && y < b.rc.bottom)
    }

    fn botao_em(&self, x: i32, y: i32) -> Option<Alvo> {
        self.indice_em(x, y).map(|i| self.botoes[i].alvo)
    }
}

fn painel_icone_rede(r: &sistema::Rede) -> &'static str {
    if !r.wifi {
        if r.internet { "\u{E839}" } else { "\u{EB55}" }
    } else if r.sinal > 66 {
        "\u{E701}"
    } else if r.sinal > 33 {
        "\u{E874}"
    } else {
        "\u{E873}"
    }
}

fn painel_icone_volume(v: f32, mudo: bool) -> &'static str {
    if mudo || v <= 0.001 {
        "\u{E74F}"
    } else if v < 0.34 {
        "\u{E993}"
    } else if v < 0.67 {
        "\u{E994}"
    } else {
        "\u{E995}"
    }
}

fn icone_bateria(pct: u8, carregando: bool) -> &'static str {
    const N: [&str; 11] = ["\u{EBA0}", "\u{EBA1}", "\u{EBA2}", "\u{EBA3}", "\u{EBA4}", "\u{EBA5}", "\u{EBA6}", "\u{EBA7}", "\u{EBA8}", "\u{EBA9}", "\u{EBAA}"];
    if carregando { "\u{EBB5}" } else { N[(pct as usize / 10).min(10)] }
}

/// Fonte dos ícones do Windows: "Segoe Fluent Icons" (Win 11) ou "Segoe MDL2 Assets" (Win 10).
fn face_icones() -> String {
    unsafe {
        let dc = GetDC(0);
        let nome = w("Segoe Fluent Icons");
        let f = CreateFontW(-16, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, nome.as_ptr());
        let ant = SelectObject(dc, f);
        let mut buf = [0u16; 64];
        let n = GetTextFaceW(dc, 64, buf.as_mut_ptr());
        SelectObject(dc, ant);
        DeleteObject(f);
        ReleaseDC(0, dc);
        let face = String::from_utf16_lossy(&buf[..(n.max(1) - 1) as usize]);
        if face.eq_ignore_ascii_case("Segoe Fluent Icons") { face } else { "Segoe MDL2 Assets".into() }
    }
}

fn area_de_trabalho(perto: HWND) -> (i32, i32, i32, i32) {
    unsafe {
        let mon = MonitorFromWindow(perto, MONITOR_DEFAULTTOPRIMARY);
        let mut mi: MONITORINFO = std::mem::zeroed();
        mi.cbSize = std::mem::size_of::<MONITORINFO>() as u32;
        GetMonitorInfoW(mon, &mut mi);
        let w = mi.rcWork;
        (w.left, w.top, w.right, w.bottom)
    }
}

/// Encaixa as janelas maximizadas do monitor da barra no espaço livre (sem tirar do modo maximizado).
/// Mantém a mesma "sobra" de borda que a janela já tinha (cada programa tem a sua).
fn encaixar_maximizadas(barra: HWND, livre: (i32, i32, i32, i32)) {
    struct Dados { mon: isize, lista: Vec<HWND> }
    unsafe extern "system" fn cada(h: HWND, lp: LPARAM) -> BOOL {
        let d = &mut *(lp as *mut Dados);
        // sem barra de título = vídeo/jogo em tela cheia (o Chrome/Edge continua "maximizado"): não encolhe
        let com_titulo = GetWindowLongW(h, GWL_STYLE) as u32 & WS_CAPTION == WS_CAPTION;
        if com_titulo && IsWindowVisible(h) != 0 && IsZoomed(h) != 0 && MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST) == d.mon {
            d.lista.push(h);
        }
        1
    }
    unsafe {
        let mut d = Dados { mon: MonitorFromWindow(barra, MONITOR_DEFAULTTOPRIMARY), lista: vec![] };
        EnumWindows(Some(cada), &mut d as *mut _ as LPARAM);
        for h in d.lista {
            let mut r: RECT = std::mem::zeroed();
            GetWindowRect(h, &mut r);
            let sobra = (livre.0 - r.left).clamp(0, 16); // borda invisível da janela (0 no Chrome/Edge, ~8 nas normais)
            let alvo = (livre.0 - sobra, livre.1 - sobra, livre.2 + sobra, livre.3 + sobra);
            if (r.left, r.top, r.right, r.bottom) != alvo {
                SetWindowPos(h, 0, alvo.0, alvo.1, alvo.2 - alvo.0, alvo.3 - alvo.1,
                             SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOOWNERZORDER | SWP_ASYNCWINDOWPOS);
            }
        }
    }
}

/// Última janela anotada como tela cheia (para não escrever a mesma linha no log a cada segundo).
static ULTIMA_CHEIA: std::sync::atomic::AtomicIsize = std::sync::atomic::AtomicIsize::new(0);

fn anotar_cheia(fg: HWND, linha: &str) {
    if ULTIMA_CHEIA.swap(fg, Ordering::Relaxed) != fg {
        anotar(linha);
    }
}

fn anotar(linha: &str) {
    let arq = std::env::current_exe().unwrap_or_default().with_file_name("barra_info.log");
    if std::fs::metadata(&arq).map(|m| m.len() < 30_000).unwrap_or(true) {
        let _ = std::fs::OpenOptions::new().create(true).append(true).open(arq)
            .and_then(|mut f| std::io::Write::write_all(&mut f, linha.as_bytes()));
    }
}

/// Tem um app em tela cheia (jogo, vídeo, apresentação) no monitor da barra?
fn tela_cheia_na_frente(barra: HWND) -> bool {
    unsafe {
        let fg = GetForegroundWindow();
        if fg == 0 || fg == barra {
            return false;
        }
        let classe = classe_janela(fg);
        if matches!(classe.as_str(), "Progman" | "WorkerW" | "Shell_TrayWnd" | "OrionMenu" | "OrionPainel" | "OrionBandeja") {
            return false;
        }
        let mut r: RECT = std::mem::zeroed();
        GetWindowRect(fg, &mut r);
        let mon = MonitorFromWindow(fg, MONITOR_DEFAULTTONEAREST);
        let mut mi: MONITORINFO = std::mem::zeroed();
        mi.cbSize = std::mem::size_of::<MONITORINFO>() as u32;
        GetMonitorInfoW(mon, &mut mi);
        let m = mi.rcMonitor;
        let da_barra = MonitorFromWindow(barra, MONITOR_DEFAULTTONEAREST) == mon;
        if !da_barra || IsWindowVisible(fg) == 0 {
            return false;
        }
        // (não dá para descartar janela "maximizada": o vídeo em tela cheia do Chrome/Edge continua marcado
        // como maximizado. Uma maximizada normal tem barra de título e não cobre o espaço da barra, então
        // a checagem de "cobre o monitor inteiro sem título" lá embaixo já separa as duas.)
        // o próprio Windows sabe quando tem jogo/vídeo/apresentação em tela cheia (é o que esconde a barra dele)
        let mut estado = 0i32;
        // 3 = jogo em tela cheia (Direct3D), 4 = modo apresentação. (O 2, "ocupado", aparece em casos normais: não serve.)
        // ...mas só vale se a janela em foco cobre o monitor inteiro (jogo em janela também usa Direct3D)
        let cobre = r.left <= m.left && r.top <= m.top && r.right >= m.right && r.bottom >= m.bottom;
        if SHQueryUserNotificationState(&mut estado) == 0 && matches!(estado, 3 | 4) && cobre {
            anotar_cheia(fg, &format!("tela cheia (Windows {estado}): {} | janela {},{},{},{}\n", exe_da_janela(fg), r.left, r.top, r.right, r.bottom));
            return true;
        }
        // janelas "fantasma" que cobrem a tela (sobreposições de lançadores, papéis de parede, gravadores...) não contam
        let ex = GetWindowLongPtrW(fg, GWL_EXSTYLE) as u32;
        if ex & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE) != 0 {
            return false;
        }
        let mut cloaked: u32 = 0;
        DwmGetWindowAttribute(fg, DWMWA_CLOAKED as u32, &mut cloaked as *mut u32 as *mut c_void, 4);
        if cloaked != 0 {
            return false;
        }
        // e a janela cobre o monitor INTEIRO, sem barra de título (uma maximizada normal nunca cobre a parte da
        // barra, porque esse espaço fica reservado para ela)
        let estilo = GetWindowLongW(fg, GWL_STYLE) as u32;
        let cheia = estilo & WS_CAPTION != WS_CAPTION
            && r.left <= m.left && r.top <= m.top && r.right >= m.right && r.bottom >= m.bottom;
        if cheia {
            // anota quem foi (para conferir se aparecer algum caso estranho)
            let w = mi.rcWork;
            let linha = format!("tela cheia: {} | classe {} | janela {},{},{},{} | monitor {},{},{},{} | livre {},{},{},{}\n",
                                exe_da_janela(fg), classe, r.left, r.top, r.right, r.bottom, m.left, m.top, m.right, m.bottom,
                                w.left, w.top, w.right, w.bottom);
            anotar_cheia(fg, &linha);
        }
        cheia
    }
}

#[allow(dead_code)]
fn pintar(hdc: HDC, rc: &RECT, c: u32) {
    unsafe {
        let b = CreateSolidBrush(c);
        FillRect(hdc, rc, b);
        DeleteObject(b);
    }
}

/// Caixa arredondada lisa (sem serrilhado) num desenho GDI: copia o fundo, pinta suavizado e devolve.
#[allow(dead_code)]
fn caixa_arredondada(hdc: HDC, rc: &RECT, c: u32, raio: i32) {
    if raio <= 0 {
        pintar(hdc, rc, c);
        return;
    }
    let (w_, h_) = (rc.right - rc.left, rc.bottom - rc.top);
    if w_ <= 0 || h_ <= 0 {
        return;
    }
    let mut t = tela::Tela::nova(w_, h_);
    unsafe {
        BitBlt(t.dc, 0, 0, w_, h_, hdc, rc.left, rc.top, SRCCOPY);
        t.caixa(0.0, 0.0, w_ as f32, h_ as f32, raio as f32, c, 1.0);
        BitBlt(hdc, rc.left, rc.top, w_, h_, t.dc, 0, 0, SRCCOPY);
    }
}

/// Ícone liso (redimensionado com qualidade) num desenho GDI.
pub fn icone_liso(hdc: HDC, x: i32, y: i32, ic: HICON, tam: i32) {
    let Some(img) = tela::icone(ic, tam) else { return };
    let mut t = tela::Tela::nova(tam, tam);
    unsafe {
        BitBlt(t.dc, 0, 0, tam, tam, hdc, x, y, SRCCOPY);
        t.imagem(&img, tam, tam, 0, 0, 1.0);
        BitBlt(hdc, x, y, tam, tam, t.dc, 0, 0, SRCCOPY);
    }
}

fn misturar(a: u32, b: u32, t: f32) -> u32 {
    let (ar, ag, ab) = rgb(a);
    let (br, bg, bb) = rgb(b);
    let m = |x: f32, y: f32| (x + (y - x) * t).round().clamp(0.0, 255.0) as u32;
    m(ar, br) | (m(ag, bg) << 8) | (m(ab, bb) << 16)
}


fn copiar_area(t: &mut tela::Tela, r: &RECT) -> Vec<u32> {
    let w = t.w;
    let h = t.h;
    let px = t.pixels();
    let mut v = Vec::with_capacity(((r.right - r.left) * (r.bottom - r.top)).max(0) as usize);
    for y in r.top..r.bottom {
        for x in r.left..r.right {
            v.push(if x >= 0 && y >= 0 && x < w && y < h { px[(y * w + x) as usize] } else { 0 });
        }
    }
    v
}

fn colar_area(t: &mut tela::Tela, r: &RECT, v: &[u32]) {
    let w = t.w;
    let h = t.h;
    let px = t.pixels();
    let mut i = 0;
    for y in r.top..r.bottom {
        for x in r.left..r.right {
            if x >= 0 && y >= 0 && x < w && y < h {
                px[(y * w + x) as usize] = v[i];
            }
            i += 1;
        }
    }
}

/// A bolinha do Orion. Quieta ela respira devagar com uma faísca dando a volta; ouvindo solta
/// ondas; pensando tem dois arcos girando; falando, um anel que ondula com a voz.
fn desenhar_orb(t: &mut tela::Tela, cx: f32, cy: f32, tam: f32, destaque: u32, modo: u32, nivel: f32, tempo: f32, respirar: bool, esc: f32) {
    use std::f32::consts::{PI, TAU};
    let r = tam / 2.0;
    let c1 = tela::canais(destaque);
    let c2 = tela::canais(tela::girar_tom(destaque, 50.0));
    let c3 = tela::canais(tela::girar_tom(destaque, -40.0));
    let respiro = if modo == 0 && respirar { 0.5 + 0.5 * (tempo * 1.7).sin() } else { 0.0 };
    let pulso = match modo {
        0 => 0.0,
        1 => 0.5 + 0.5 * (tempo * 3.2).sin(),
        2 => 0.45 + 0.1 * (tempo * 6.0).sin(),
        _ => nivel.clamp(0.0, 1.0),
    };
    let rc = r * (0.36 + 0.05 * respiro + 0.13 * pulso);
    let rh = r * (0.68 + 0.1 * respiro + 0.3 * pulso);
    let intens = if modo == 0 { 0.5 + 0.15 * respiro } else { 1.0 };
    let mix = |a: (f32, f32, f32), b: (f32, f32, f32), k: f32| (a.0 + (b.0 - a.0) * k, a.1 + (b.1 - a.1) * k, a.2 + (b.2 - a.2) * k);
    // faísca que orbita
    let vel = if modo == 0 { 0.9 } else if modo == 2 { 3.2 } else { 2.2 };
    let ang_f = tempo * vel;
    let raio_f = r * if modo == 0 { 0.7 } else { 0.82 };
    let (fx, fy) = (ang_f.cos() * raio_f, ang_f.sin() * raio_f);
    let (fx2, fy2) = ((ang_f - 0.35).cos() * raio_f, (ang_f - 0.35).sin() * raio_f);
    let tam_f = 1.6 * esc;
    t.sombreado(cx, cy, r + 1.0, |dx, dy| {
        let d = (dx * dx + dy * dy).sqrt();
        let ang = dy.atan2(dx);
        // composição local ("por cima") de várias camadas
        let mut cor = (0.0f32, 0.0f32, 0.0f32);
        let mut al = 0.0f32;
        let mut por_cima = |c: (f32, f32, f32), a: f32| {
            let a = a.clamp(0.0, 1.0);
            if a <= 0.0 {
                return;
            }
            let na = a + al * (1.0 - a);
            if na > 0.0 {
                cor = ((c.0 * a + cor.0 * al * (1.0 - a)) / na, (c.1 * a + cor.1 * al * (1.0 - a)) / na, (c.2 * a + cor.2 * al * (1.0 - a)) / na);
            }
            al = na;
        };
        // brilho em volta, com as cores girando devagar (efeito galáxia)
        if d < rh {
            let k = 1.0 - d / rh;
            let m = 0.5 + 0.5 * (ang * 2.0 + tempo * 0.8).sin();
            por_cima(mix(c1, c2, m * 0.6), k * k * 0.6 * intens);
        }
        // ouvindo: ondas saindo
        if modo == 1 {
            for i in 0..2 {
                let fase = (tempo * 0.9 + i as f32 * 0.5).fract();
                let rr = rc + fase * (r - rc);
                let a = (1.0 - fase) * 0.8 * (1.0 - ((d - rr).abs() / (1.1 * esc)).min(1.0));
                por_cima(mix(c1, c2, fase), a);
            }
        }
        // pensando: dois arcos girando em sentidos opostos
        if modo == 2 {
            for (raio, vel_a, c) in [(r * 0.86, 5.0, c2), (r * 0.66, -3.4, c3)] {
                let alvo = (tempo * vel_a).rem_euclid(TAU) - PI;
                let mut dif = (ang - alvo).abs();
                if dif > PI {
                    dif = TAU - dif;
                }
                let anel = 1.0 - ((d - raio).abs() / (1.0 * esc)).min(1.0);
                if anel > 0.0 && dif < 1.3 {
                    por_cima(c, anel * (1.0 - dif / 1.3));
                }
            }
        }
        // falando: anel que ondula com a voz
        if modo == 3 {
            let rr = rc * 1.3 + (ang * 6.0 + tempo * 9.0).sin() * nivel * r * 0.13;
            let a = (0.35 + 0.6 * nivel) * (1.0 - ((d - rr).abs() / (1.0 * esc)).min(1.0));
            por_cima(mix(c2, c1, 0.5 + 0.5 * (ang * 3.0).sin()), a);
        }
        // núcleo: esfera com luz em cima à esquerda, brilho e um redemoinho de cor por dentro
        let cob = (rc - d + 0.5).clamp(0.0, 1.0);
        if cob > 0.0 {
            let (nx, ny) = (dx / rc, dy / rc);
            let z = (1.0 - (nx * nx + ny * ny).min(1.0)).sqrt();
            let luz = (0.62 + 0.38 * (z * 0.7 - nx * 0.35 - ny * 0.45)).clamp(0.3, 1.0);
            let redemoinho = 0.5 + 0.5 * (ang * 3.0 + d / rc * 4.0 - tempo * 2.0).sin();
            let mut c = mix(mix(c1, c3, ((ny + 1.0) / 2.0) * 0.55), c2, redemoinho * 0.3);
            c = (c.0 * luz, c.1 * luz, c.2 * luz);
            let (sx, sy) = (nx + 0.38, ny + 0.42);
            let brilho = (1.0 - (sx * sx + sy * sy).sqrt() / 0.5).max(0.0).powi(2);
            c = mix(c, (1.0, 1.0, 1.0), 0.18 + brilho * 0.8);
            por_cima(c, cob * if modo == 0 { 0.88 } else { 1.0 });
        }
        // faísca + rastro
        for (px, py, f) in [(fx, fy, 1.0), (fx2, fy2, 0.45)] {
            let dd = ((dx - px).powi(2) + (dy - py).powi(2)).sqrt();
            let a = (1.0 - dd / (tam_f * if f < 1.0 { 0.8 } else { 1.0 })).max(0.0) * f * if modo == 0 { 0.75 } else { 1.0 };
            por_cima(mix(c2, (1.0, 1.0, 1.0), 0.6), a);
        }
        if al > 0.003 { Some((cor.0, cor.1, cor.2, al)) } else { None }
    });
}

/// Cor de destaque que você escolheu no Windows (Personalização > Cores).
fn destaque_do_windows() -> u32 {
    use windows_sys::Win32::System::Registry::*;
    unsafe {
        let mut v: u32 = 0;
        let mut tam = 4u32;
        let ok = RegGetValueW(HKEY_CURRENT_USER, w("Software\\Microsoft\\Windows\\DWM").as_ptr(), w("AccentColor").as_ptr(),
                              RRF_RT_REG_DWORD, std::ptr::null_mut(), &mut v as *mut u32 as *mut _, &mut tam);
        if ok == 0 { v & 0x00ffffff } else { 0xd47800 }
    }
}

/// Liga/desliga o desfoque atrás da barra (efeito vidro do Windows).
fn vidro(hwnd: HWND, ligar: bool) {
    #[repr(C)]
    struct Politica { estado: i32, flags: i32, cor: u32, anim: i32 }
    #[repr(C)]
    struct Dados { atributo: u32, dados: *mut c_void, tam: usize }
    unsafe {
        let user = GetModuleHandleW(w("user32.dll").as_ptr());
        if user == 0 {
            return;
        }
        let Some(f) = windows_sys::Win32::System::LibraryLoader::GetProcAddress(user, b"SetWindowCompositionAttribute\0".as_ptr()) else { return };
        let f: unsafe extern "system" fn(HWND, *mut Dados) -> BOOL = std::mem::transmute(f);
        let mut p = Politica { estado: if ligar { 3 } else { 0 }, flags: 0, cor: 0, anim: 0 };
        let mut d = Dados { atributo: 19, dados: &mut p as *mut _ as *mut c_void, tam: std::mem::size_of::<Politica>() };
        f(hwnd, &mut d);
    }
}

// ---------------------------------------------------------------- ações
pub(crate) fn ativar(hwnd: HWND) {
    unsafe {
        if GetForegroundWindow() == hwnd && IsIconic(hwnd) == 0 {
            ShowWindow(hwnd, SW_MINIMIZE);
        } else {
            if IsIconic(hwnd) != 0 {
                ShowWindow(hwnd, SW_RESTORE);
            }
            SetForegroundWindow(hwnd);
        }
    }
}

pub(crate) fn abrir(caminho: &str) {
    let op = w("open");
    let p = w(caminho);
    unsafe { ShellExecuteW(0, op.as_ptr(), p.as_ptr(), std::ptr::null(), std::ptr::null(), SW_SHOWNORMAL) };
}

#[allow(dead_code)]
fn menu_popup(hwnd: HWND, itens: &[(usize, &str)]) -> usize {
    let v: Vec<contexto::Item> = itens.iter().map(|(id, t)| if *id == 0 { contexto::Item::separador() } else { contexto::Item::novo(*id, t, "") }).collect();
    mostrar_menu(hwnd, v)
}

pub(crate) fn mostrar_menu(hwnd: HWND, itens: Vec<contexto::Item>) -> usize {
    let est = com_app(|a| a.estilo_menu()).unwrap_or(contexto::Estilo { fundo: 0x101010, destaque: 0xffcd60, texto: 0xffffff, esc: 1.0 });
    let mut p = POINT { x: 0, y: 0 };
    unsafe { GetCursorPos(&mut p) };
    contexto::mostrar(hwnd, itens, p.x, p.y, est)
}

/// Pede ao Orion para abrir uma página das Configurações dele ("barra", "geral"...) .
fn pedir_ao_orion(pagina: &str) {
    let arq = com_app(|a| a.cfg_caminho.with_file_name("abrir_config.pedido"));
    if let Some(arq) = arq {
        let _ = std::fs::write(arq, pagina);
    }
}

fn caminho_do_processo(hwnd: HWND) -> (String, u32) {
    unsafe {
        let mut pid = 0u32;
        GetWindowThreadProcessId(hwnd, &mut pid);
        (exe_da_janela(hwnd), pid)
    }
}

pub(crate) fn finalizar_processo(pid: u32) {
    unsafe {
        let h = OpenProcess(PROCESS_TERMINATE, 0, pid);
        if h != 0 {
            TerminateProcess(h, 1);
            CloseHandle(h);
        }
    }
}

pub(crate) fn abrir_local(caminho: &str) {
    if caminho.is_empty() {
        return;
    }
    let arg = w(&format!("/select,\"{caminho}\""));
    let exp = w("explorer.exe");
    unsafe { ShellExecuteW(0, w("open").as_ptr(), exp.as_ptr(), arg.as_ptr(), std::ptr::null(), SW_SHOWNORMAL) };
}

pub(crate) fn com_app<R>(f: impl FnOnce(&mut App) -> R) -> Option<R> {
    APP.with(|a| a.try_borrow_mut().ok().and_then(|mut g| g.as_mut().map(f)))
}

fn redesenhar(hwnd: HWND) {
    if com_app(|a| a.renderizar()).is_none() {
        unsafe { PostMessageW(hwnd, WM_REDESENHAR, 0, 0) }; // estava ocupado: desenha logo em seguida
    }
}

/// Um ícone da setinha foi solto em (x, y): se for em cima da barra, ele fica nela.
fn soltar_na_barra(chave: String, x: i32, y: i32) -> bool {
    com_app(|a| {
        let r = a.rect_tela();
        let folga = a.px(10);
        if x >= r.left && x < r.right && y >= r.top - folga && y < r.bottom + folga {
            if !a.cfg.bandeja_fixos.contains(&chave) {
                a.cfg.bandeja_fixos.push(chave);
                a.salvar_config();
            }
            a.montar();
            a.renderizar();
            true
        } else {
            false
        }
    }).unwrap_or(false)
}

fn redesenhar_barra() {
    let h = BARRA_HWND.load(Ordering::Relaxed);
    if h != 0 {
        unsafe { PostMessageW(h, WM_REDESENHAR, 0, 0) };
    }
}

fn abrir_menu_iniciar() {
    let dados = com_app(|a| {
        if !a.cfg.menu_ativo {
            return None;
        }
        let r = a.rect_tela();
        let x = a.botoes.iter().find(|b| b.alvo == Alvo::Iniciar).map(|b| r.left + b.rc.left).unwrap_or(r.left);
        Some((r, x, a.escala, a.opcoes_menu(), a.face_icones.clone()))
    }).flatten();
    match dados {
        Some((r, x, esc, op, face)) => menu::alternar(&r, x, esc, op, &face),
        None => {
            apertar(&[VK_LWIN]); // injetada: o gancho deixa passar e abre o Iniciar do Windows
        }
    }
}

/// Calendário do relógio (abre encostado nele; clicar de novo fecha).
fn abrir_calendario() {
    if let Some((barra, dir, esc, cores, face, dados)) = com_app(|a| {
        let r = a.rect_tela();
        let dir = a.botoes.iter().find(|b| b.alvo == Alvo::Relogio).map(|b| r.left + b.rc.right).unwrap_or(r.right);
        let cores = calendario::Cores { fundo: cor(&a.cfg.cor_fundo, 0x101010), destaque: a.destaque(), texto: cor(&a.cfg.cor_texto, 0xffffff) };
        (r, dir, a.escala, cores, a.face_icones.clone(), a.cfg_caminho.parent().map(|p| p.to_path_buf()).unwrap_or_default())
    }) {
        calendario::alternar(&barra, dir, esc, cores, &face, dados);
    }
}

fn clique(hwnd: HWND, alvo: Alvo) {
    match alvo {
        Alvo::Iniciar => abrir_menu_iniciar(),
        Alvo::Orion => {
            let teclas = com_app(|a| atalho(&a.cfg.atalho_orion)).unwrap_or_default();
            if !teclas.is_empty() {
                apertar(&teclas);
            }
        }
        Alvo::Janela(h) => ativar(h),
        Alvo::Fixado(i) => {
            if let Some(c) = com_app(|a| a.cfg.fixados.get(i).cloned()).flatten() {
                abrir(&c);
            }
        }
        Alvo::Relogio => abrir_calendario(),
        Alvo::Bandeja => {
            if let Some((barra, dir, esc, cores, face, atalho_o)) = com_app(|a| {
                let r = a.rect_tela();
                let dir = a.botoes.iter().find(|b| b.alvo == Alvo::Bandeja).map(|b| r.left + b.rc.right).unwrap_or(r.right);
                (r, dir, a.escala, a.cores_painel(), a.face_icones.clone(), atalho(&a.cfg.atalho_orion))
            }) {
                painel::alternar(&barra, dir, esc, cores, &face, atalho_o);
            }
        }
        Alvo::AreaDeTrabalho => apertar(&[VK_LWIN, b'D' as u16]),
        Alvo::Titulo => {}
        Alvo::Tray(i) => {
            if let Some(k) = com_app(|a| a.cfg.bandeja_fixos.get(i).cloned()).flatten() {
                bandeja::clicar_chave(&k, false);
            }
        }
        Alvo::Setinha => {
            if let Some((barra, cx, esc, est)) = com_app(|a| {
                let r = a.rect_tela();
                let cx = a.botoes.iter().find(|b| b.alvo == Alvo::Setinha).map(|b| r.left + (b.rc.left + b.rc.right) / 2).unwrap_or(r.right);
                let est = bandeja::Estilo { fundo: cor(&a.cfg.cor_fundo, 0x101010), destaque: a.destaque(), texto: cor(&a.cfg.cor_texto, 0xffffff),
                                            win11: a.cfg.estilo == "win11", fixos: a.cfg.bandeja_fixos.clone() };
                (r, cx, a.escala, est)
            }) {
                bandeja::alternar(&barra, cx, esc, est);
            }
        }
    }
    redesenhar(hwnd);
}

fn clique_direito(hwnd: HWND, alvo: Option<Alvo>) {
    use contexto::Item as I;
    match alvo {
        Some(Alvo::Tray(i)) => {
            // o menu é o do próprio app (igual ao Windows); Shift + botão direito = menu da barra
            let k = com_app(|a| a.cfg.bandeja_fixos.get(i).cloned()).flatten().unwrap_or_default();
            let shift = unsafe { GetKeyState(VK_SHIFT as i32) } < 0;
            if !shift {
                bandeja::clicar_chave(&k, true);
                return;
            }
            if mostrar_menu(hwnd, vec![I::novo(1, "Mover para a setinha", "\u{E70E}")]) == 1 {
                com_app(|a| a.mudar(|c| c.bandeja_fixos.retain(|x| *x != k)));
            }
        }
        Some(Alvo::Janela(h)) => {
            let (exe, pid) = caminho_do_processo(h);
            let (fixado, mesmas) = com_app(|a| (a.cfg.fixados.iter().any(|f| f.eq_ignore_ascii_case(&exe)),
                                                 a.janelas.iter().filter(|j| j.exe.eq_ignore_ascii_case(&exe)).count())).unwrap_or((false, 1));
            let (min, max) = unsafe { (IsIconic(h) != 0, IsZoomed(h) != 0) };
            let nome = nome_do_exe(&exe);
            let mut v = vec![
                I::novo(10, &format!("Abrir outra janela de {nome}"), "\u{E710}"),
                I::novo(1, if fixado { "Desafixar da barra" } else { "Fixar na barra" }, if fixado { "\u{E77A}" } else { "\u{E718}" }),
                I::novo(11, "Abrir o local do arquivo", "\u{E838}"),
                I::separador(),
            ];
            if min { v.push(I::novo(12, "Restaurar", "\u{E923}")); } else { v.push(I::novo(13, "Minimizar", "\u{E921}")); }
            v.push(I::novo(14, if max { "Restaurar tamanho" } else { "Maximizar" }, if max { "\u{E923}" } else { "\u{E922}" }));
            v.push(I::separador());
            v.push(I::novo(15, &format!("Não mostrar {nome} na barra"), "\u{ED1A}"));
            v.push(I::separador());
            v.push(I::novo(2, "Fechar janela", "\u{E8BB}"));
            if mesmas > 1 {
                v.push(I::novo(16, &format!("Fechar as {mesmas} janelas"), "\u{E8BB}"));
            }
            v.push(I::novo(17, "Finalizar tarefa", "\u{E711}").perigoso());
            match mostrar_menu(hwnd, v) {
                1 if !exe.is_empty() => {
                    com_app(|a| a.mudar(|c| if fixado { c.fixados.retain(|f| !f.eq_ignore_ascii_case(&exe)) } else { c.fixados.push(exe.clone()) }));
                }
                2 => unsafe { PostMessageW(h, WM_CLOSE, 0, 0); },
                10 => abrir(&exe),
                11 => abrir_local(&exe),
                12 => unsafe { ShowWindow(h, SW_RESTORE); SetForegroundWindow(h); },
                13 => unsafe { ShowWindow(h, SW_MINIMIZE); },
                14 => unsafe { ShowWindow(h, if max { SW_RESTORE } else { SW_MAXIMIZE }); },
                15 if !exe.is_empty() => { com_app(|a| a.mudar(|c| c.ocultos.push(exe.clone()))); }
                16 => {
                    let hs: Vec<HWND> = com_app(|a| a.janelas.iter().filter(|j| j.exe.eq_ignore_ascii_case(&exe)).map(|j| j.hwnd).collect()).unwrap_or_default();
                    for x in hs { unsafe { PostMessageW(x, WM_CLOSE, 0, 0) }; }
                }
                17 => finalizar_processo(pid),
                _ => {}
            }
        }
        Some(Alvo::Fixado(i)) => {
            let caminho = com_app(|a| a.cfg.fixados.get(i).cloned()).flatten().unwrap_or_default();
            let v = vec![I::novo(1, "Abrir", "\u{E8A7}"), I::novo(3, "Abrir o local do arquivo", "\u{E838}"), I::separador(),
                         I::novo(2, "Desafixar da barra", "\u{E77A}")];
            match mostrar_menu(hwnd, v) {
                1 => abrir(&caminho),
                3 => abrir_local(&caminho),
                2 => { com_app(|a| a.mudar(|c| { if i < c.fixados.len() { c.fixados.remove(i); } })); }
                _ => {}
            }
        }
        Some(Alvo::Orion) => {
            let v = vec![I::novo(1, "Chamar o Orion", "\u{E720}"),
                         I::novo(3, "Configurações do Orion", "\u{E713}"), I::novo(6, "Reiniciar o Orion", "\u{E72C}"), I::separador(),
                         I::marca(4, "Bolinha viva (anima mesmo quieto)", com_app(|a| a.cfg.orb_respirar).unwrap_or(true)),
                         I::novo(5, "Tirar a bolinha da barra", "\u{ED1A}")];
            match mostrar_menu(hwnd, v) {
                1 => clique(hwnd, Alvo::Orion),
                3 => pedir_ao_orion("geral"),
                4 => { com_app(|a| a.mudar(|c| c.orb_respirar = !c.orb_respirar)); }
                5 => { com_app(|a| a.mudar(|c| c.orion_na_barra = false)); }
                6 => pedir_ao_orion("reiniciar"),
                _ => {}
            }
        }
        Some(Alvo::Relogio) => {
            let (seg, data) = com_app(|a| (a.cfg.mostrar_segundos, a.cfg.mostrar_data)).unwrap_or((false, true));
            let v = vec![I::marca(1, "Mostrar os segundos", seg), I::marca(2, "Mostrar a data", data), I::separador(),
                         I::novo(3, "Calendário", "\u{E787}"), I::novo(4, "Ajustar data e hora", "\u{E823}")];
            match mostrar_menu(hwnd, v) {
                1 => { com_app(|a| a.mudar(|c| c.mostrar_segundos = !seg)); }
                2 => { com_app(|a| a.mudar(|c| c.mostrar_data = !data)); }
                3 => abrir_calendario(),
                4 => abrir("ms-settings:dateandtime"),
                _ => {}
            }
        }
        Some(Alvo::Bandeja) | Some(Alvo::Setinha) => {
            let v = vec![I::novo(1, "Mixer de volume", "\u{E767}"), I::novo(2, "Dispositivos de som", "\u{E7F5}"),
                         I::novo(3, "Conexões de rede", "\u{E839}"), I::separador(),
                         I::marca(4, "Mostrar internet, som e bateria", true),
                         I::marca(5, "Mostrar a setinha dos apps em segundo plano", com_app(|a| a.cfg.mostrar_setinha).unwrap_or(true))];
            match mostrar_menu(hwnd, v) {
                1 => abrir("sndvol.exe"),
                2 => abrir("mmsys.cpl"),
                3 => abrir("ncpa.cpl"),
                4 => { com_app(|a| a.mudar(|c| c.mostrar_bandeja = false)); }
                5 => { com_app(|a| a.mudar(|c| c.mostrar_setinha = !c.mostrar_setinha)); }
                _ => {}
            }
        }
        Some(Alvo::Iniciar) => {
            // igual ao Win+X do Windows
            let v = vec![
                I::novo(1, "Aplicativos instalados", "\u{E71D}"), I::novo(2, "Gerenciador de Tarefas", "\u{E9D9}"),
                I::novo(3, "Gerenciador de dispositivos", "\u{E772}"), I::novo(4, "Terminal", "\u{E756}"),
                I::novo(5, "Explorador de Arquivos", "\u{EC50}"), I::novo(6, "Executar", "\u{E7C5}"),
                I::novo(7, "Pesquisar", "\u{E721}"), I::separador(),
                I::sub("Desligar ou sair", "\u{E7E8}", vec![I::novo(20, "Bloquear", "\u{E72E}"), I::novo(21, "Sair da conta", "\u{F3B1}"),
                       I::separador(), I::novo(22, "Suspender", "\u{E708}"), I::novo(23, "Reiniciar", "\u{E777}"), I::novo(24, "Desligar", "\u{E7E8}")]),
                I::novo(8, "Área de trabalho", "\u{E7F4}"),
            ];
            match mostrar_menu(hwnd, v) {
                1 => abrir("ms-settings:appsfeatures"),
                2 => abrir("taskmgr.exe"),
                3 => abrir("devmgmt.msc"),
                4 => abrir(if std::path::Path::new(&format!("{}\\Microsoft\\WindowsApps\\wt.exe", std::env::var("LOCALAPPDATA").unwrap_or_default())).exists() { "wt.exe" } else { "powershell.exe" }),
                5 => abrir("explorer.exe"),
                6 => apertar(&[VK_LWIN, b'R' as u16]),
                7 => apertar(&[VK_LWIN, b'S' as u16]),
                8 => apertar(&[VK_LWIN, b'D' as u16]),
                20 => unsafe { windows_sys::Win32::System::Shutdown::LockWorkStation(); },
                21 => abrir_com("shutdown.exe", "/l"),
                22 => abrir_com("rundll32.exe", "powrprof.dll,SetSuspendState 0,1,0"),
                23 => abrir_com("shutdown.exe", "/r /t 0"),
                24 => abrir_com("shutdown.exe", "/s /t 0"),
                _ => {}
            }
        }
        _ => {
            let c = com_app(|a| a.cfg.clone()).unwrap_or_default();
            let ocultos = c.ocultos.clone();
            let mut v = vec![
                I::sub("Estilo", "\u{E771}", vec![I::marca(30, "Windows 10", c.estilo == "win10" && !c.mostrar_rotulos),
                       I::marca(31, "Windows 11", c.estilo == "win11"), I::marca(32, "Clássico (com nomes)", c.estilo == "win10" && c.mostrar_rotulos),
                       I::marca(37, "Mac (dock e barra em cima)", c.estilo == "mac")]),
                I::sub("Posição", "\u{E8A0}", vec![I::marca(33, "Embaixo", c.posicao != "cima"), I::marca(34, "Em cima", c.posicao == "cima")]),
                I::sub("Ícones", "\u{E8A9}", vec![I::marca(35, "Na esquerda", c.alinhamento != "centro"), I::marca(36, "No centro", c.alinhamento == "centro")]),
                I::sub("Aparência", "\u{E790}", vec![
                    I::marca(40, "Barra flutuante", c.flutuante), I::marca(41, "Efeito vidro", c.efeito_vidro),
                    I::marca(42, "Cor de destaque do Windows", c.usar_destaque_windows), I::marca(43, "Mostrar o nome das janelas", c.mostrar_rotulos),
                    I::marca(44, "Animações", c.animacoes), I::marca(45, "Bolinha do Orion", c.orion_na_barra),
                    I::marca(46, "Borda fininha", c.linha_topo)]),
                I::separador(),
                I::sub("Organizar janelas", "\u{E8A9}", vec![I::novo(50, "Cascata", "\u{E8A1}"), I::novo(51, "Lado a lado", "\u{E8A0}"),
                       I::novo(52, "Uma embaixo da outra", "\u{E8A4}"), I::novo(53, "Minimizar todas", "\u{E921}")]),
                I::novo(1, "Gerenciador de Tarefas", "\u{E9D9}"),
                I::novo(54, "Mostrar a área de trabalho", "\u{E7F4}"),
            ];
            if !ocultos.is_empty() {
                let mut sub = vec![];
                for (k, o) in ocultos.iter().enumerate().take(20) {
                    sub.push(I::novo(100 + k, &format!("Mostrar {} de novo", nome_do_exe(o)), "\u{E7B3}"));
                }
                v.push(I::sub("Apps escondidos da barra", "\u{ED1A}", sub));
            }
            v.push(I::separador());
            v.push(I::novo(55, "Todas as configurações da barra", "\u{E713}"));
            v.push(I::novo(56, "Reiniciar o Orion", "\u{E72C}"));
            v.push(I::novo(2, if c.substituir_barra_windows { "Mostrar a barra do Windows" } else { "Esconder a barra do Windows" }, "\u{E737}"));
            v.push(I::novo(3, "Fechar a barra do Orion", "\u{E8BB}").perigoso());
            let r = mostrar_menu(hwnd, v);
            match r {
                1 => abrir("taskmgr.exe"),
                2 => { com_app(|a| a.mudar(|c| c.substituir_barra_windows = !c.substituir_barra_windows)); }
                3 => {
                    // fechou de propósito: avisa o Orion para não ligar de novo sozinho
                    if let Some(c) = com_app(|a| a.cfg_caminho.with_file_name("barra_fechada.txt")) {
                        let _ = std::fs::write(c, "1");
                    }
                    unsafe { DestroyWindow(hwnd); }
                }
                30 | 31 | 32 | 37 => {
                    let nome = match r { 31 => "win11", 32 => "classico", 37 => "mac", _ => "win10" };
                    com_app(|a| { a.usar_preset(nome); a.salvar_config(); a.recarregar_memoria(); a.aplicar_config(); });
                }
                33 => { com_app(|a| a.mudar(|c| c.posicao = "baixo".into())); }
                34 => { com_app(|a| a.mudar(|c| c.posicao = "cima".into())); }
                35 => { com_app(|a| a.mudar(|c| c.alinhamento = "esquerda".into())); }
                36 => { com_app(|a| a.mudar(|c| c.alinhamento = "centro".into())); }
                40 => { com_app(|a| a.mudar(|c| c.flutuante = !c.flutuante)); }
                41 => { com_app(|a| a.mudar(|c| c.efeito_vidro = !c.efeito_vidro)); }
                42 => { com_app(|a| a.mudar(|c| c.usar_destaque_windows = !c.usar_destaque_windows)); }
                43 => { com_app(|a| a.mudar(|c| c.mostrar_rotulos = !c.mostrar_rotulos)); }
                44 => { com_app(|a| a.mudar(|c| c.animacoes = !c.animacoes)); }
                45 => { com_app(|a| a.mudar(|c| c.orion_na_barra = !c.orion_na_barra)); }
                46 => { com_app(|a| a.mudar(|c| c.linha_topo = !c.linha_topo)); }
                50 => unsafe { CascadeWindows(0, 0, std::ptr::null(), 0, std::ptr::null()); },
                51 => unsafe { TileWindows(0, MDITILE_VERTICAL, std::ptr::null(), 0, std::ptr::null()); },
                52 => unsafe { TileWindows(0, MDITILE_HORIZONTAL, std::ptr::null(), 0, std::ptr::null()); },
                53 => apertar(&[VK_LWIN, b'M' as u16]),
                54 => apertar(&[VK_LWIN, b'D' as u16]),
                55 => pedir_ao_orion("barra"),
                56 => pedir_ao_orion("reiniciar"),
                k if (100..120).contains(&k) => { com_app(|a| a.mudar(|c| { if k - 100 < c.ocultos.len() { c.ocultos.remove(k - 100); } })); }
                _ => {}
            }
        }
    }
    redesenhar(hwnd);
}

fn abrir_com(exe: &str, args: &str) {
    let (e, a) = (w(exe), w(args));
    unsafe { ShellExecuteW(0, w("open").as_ptr(), e.as_ptr(), a.as_ptr(), std::ptr::null(), SW_HIDE) };
}

static TECLA_WIN_ATIVA: AtomicBool = AtomicBool::new(false);
static WIN_SOZINHA: AtomicBool = AtomicBool::new(false);
static WIN_APERTADA: AtomicBool = AtomicBool::new(false);
static BARRA_HWND: AtomicIsize = AtomicIsize::new(0);
static GANCHO: AtomicIsize = AtomicIsize::new(0);
static PAI: AtomicIsize = AtomicIsize::new(0);

/// O Orion (que abriu a barra) ainda está aberto?
fn orion_vivo() -> bool {
    let pid = PAI.load(Ordering::Relaxed) as u32;
    if pid == 0 {
        return true;
    }
    unsafe {
        let h = OpenProcess(PROCESS_SYNCHRONIZE, 0, pid);
        if h == 0 {
            return false;
        }
        let vivo = WaitForSingleObject(h, 0) == WAIT_TIMEOUT;
        CloseHandle(h);
        vivo
    }
}

unsafe extern "system" fn gancho_teclado(code: i32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    match std::panic::catch_unwind(|| gancho_dentro(code, wp, lp)) {
        Ok(r) => r,
        Err(_) => CallNextHookEx(0, code, wp, lp),
    }
}

unsafe fn gancho_dentro(code: i32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if code >= 0 && TECLA_WIN_ATIVA.load(Ordering::Relaxed) {
        let k = &*(lp as *const KBDLLHOOKSTRUCT);
        if k.flags & LLKHF_INJECTED == 0 {
            let vk = k.vkCode as u16;
            let msg = wp as u32;
            let desce = msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN;
            if vk == VK_LWIN || vk == VK_RWIN {
                if desce {
                    if !WIN_APERTADA.swap(true, Ordering::Relaxed) {
                        WIN_SOZINHA.store(true, Ordering::Relaxed);
                    }
                } else {
                    WIN_APERTADA.store(false, Ordering::Relaxed);
                    if WIN_SOZINHA.swap(false, Ordering::Relaxed) {
                        // segura o "soltar" do Win e manda: tecla-fantasma + soltar Win.
                        // Assim o Windows acha que foi um atalho e não abre o Iniciar dele.
                        let seq = [tecla(0xE8, false), tecla(0xE8, true), tecla(vk, true)];
                        SendInput(3, seq.as_ptr(), std::mem::size_of::<INPUT>() as i32);
                        PostMessageW(BARRA_HWND.load(Ordering::Relaxed), WM_ABRIR_MENU, 0, 0);
                        return 1;
                    }
                }
            } else if desce && WIN_APERTADA.load(Ordering::Relaxed) {
                WIN_SOZINHA.store(false, Ordering::Relaxed); // Win+tecla é atalho do Windows: deixa passar
            }
        }
    }
    CallNextHookEx(0, code, wp, lp)
}

/// Liga o gancho do teclado só quando a opção está ativa (sem custo nenhum quando desligada).
/// Ele roda numa thread só dele: o teclado do PC nunca espera a barra desenhar.
fn atualizar_gancho(ativo: bool) {
    unsafe {
        let t = GANCHO.load(Ordering::SeqCst);
        if ativo && t == 0 {
            GANCHO.store(-1, Ordering::SeqCst);
            std::thread::spawn(|| {
                GANCHO.store(GetCurrentThreadId() as isize, Ordering::SeqCst);
                let h = SetWindowsHookExW(WH_KEYBOARD_LL, Some(gancho_teclado), GetModuleHandleW(std::ptr::null()), 0);
                let mut msg: MSG = std::mem::zeroed();
                while GetMessageW(&mut msg, 0, 0, 0) > 0 {
                    DispatchMessageW(&msg);
                }
                if h != 0 {
                    UnhookWindowsHookEx(h);
                }
                GANCHO.store(0, Ordering::SeqCst);
            });
        } else if !ativo && t > 0 {
            PostThreadMessageW(t as u32, WM_QUIT, 0, 0);
        }
        TECLA_WIN_ATIVA.store(ativo, Ordering::SeqCst);
    }
}

unsafe extern "system" fn evento_janelas(h: HWINEVENTHOOK, evento: u32, hwnd: HWND, id_obj: i32, id_filho: i32, t: u32, tempo: u32) {
    let _ = std::panic::catch_unwind(|| evento_dentro(h, evento, hwnd, id_obj, id_filho, t, tempo));
}

unsafe fn evento_dentro(_h: HWINEVENTHOOK, evento: u32, hwnd: HWND, id_obj: i32, _id_filho: i32, _t: u32, _tempo: u32) {
    if id_obj != OBJID_WINDOW || hwnd == 0 {
        return;
    }
    let barra = BARRA_HWND.load(Ordering::Relaxed);
    if barra == 0 || hwnd == barra {
        return;
    }
    // janelas de dentro de outras (botões, abas...) disparam muitos avisos: só as de cima importam
    if GetAncestor(hwnd, GA_ROOT) != hwnd {
        return;
    }
    // título mudou numa janela que nem está na barra (acontece o tempo todo): ignora
    if evento == EVENT_OBJECT_NAMECHANGE {
        let conhecida = com_app(|a| a.janelas.iter().any(|j| j.hwnd == hwnd)).unwrap_or(true);
        if !conhecida && !aparece_na_barra(hwnd, barra) {
            return; // (se ganhou título agora e passou a contar, segue)
        }
    }
    if evento == EVENT_OBJECT_LOCATIONCHANGE {
        // só interessa se a janela em foco mudou de tamanho (pode ter entrado em tela cheia)
        if hwnd == GetForegroundWindow() {
            SetTimer(barra, T_TELA, 120, None);
        }
        return;
    }
    // junta vários eventos seguidos num só redesenho (timer curto)
    SetTimer(barra, T_JANELAS, 60, None);
    SetTimer(barra, T_TELA, 120, None);
}

/// Se algo der errado aqui dentro, o erro é anotado e a barra continua viva (não fecha sozinha).
unsafe extern "system" fn wndproc(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| wndproc_dentro(hwnd, msg, wp, lp))) {
        Ok(r) => r,
        Err(_) => DefWindowProcW(hwnd, msg, wp, lp),
    }
}

unsafe fn wndproc_dentro(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if msg == tela::WM_QUADRO {
        tela::quadro_recebido(hwnd);
        return wndproc_dentro(hwnd, WM_TIMER, T_UI, 0);
    }
    match msg {
        WM_PAINT => {
            let mut ps: PAINTSTRUCT = std::mem::zeroed();
            BeginPaint(hwnd, &mut ps);
            EndPaint(hwnd, &ps);
            com_app(|a| a.renderizar());
            0
        }
        WM_REDESENHAR => {
            // vários pedidos seguidos viram um desenho só
            let mut m: MSG = std::mem::zeroed();
            while PeekMessageW(&mut m, hwnd, WM_REDESENHAR, WM_REDESENHAR, PM_REMOVE) != 0 {}
            com_app(|a| {
                a.montar();
                a.renderizar();
            });
            0
        }
        WM_ERASEBKGND => 1,
        WM_TIMER => {
            match wp {
                T_RELOGIO => {
                    let mudou = com_app(|a| {
                        let r = a.texto_relogio();
                        let mut m = r != a.ultimo_relogio;
                        a.ultimo_relogio = r;
                        // som a cada 1 s, internet a cada 5 s, bateria a cada 30 s
                        a.ciclo = a.ciclo.wrapping_add(1);
                        if a.cfg.mostrar_bandeja {
                            if let Some(v) = sistema::volume() {
                                if v != a.vol {
                                    a.vol = v;
                                    m = true;
                                }
                            }
                            if a.ciclo % 5 == 1 {
                                let r = sistema::rede();
                                if r != a.rede {
                                    a.rede = r;
                                    m = true;
                                }
                            }
                            if a.ciclo % 30 == 1 {
                                let b = sistema::bateria();
                                if b != a.bat {
                                    let mudou_qtd = b.is_some() != a.bat.is_some();
                                    a.bat = b;
                                    if mudou_qtd {
                                        a.montar();
                                    }
                                    m = true;
                                }
                            }
                        }
                        // o Iniciar / painel fecharam? apaga o destaque do botão
                        let ini = a.botoes.iter().any(|b| (b.alvo == Alvo::Iniciar && b.ativo != menu::aberto()) || (b.alvo == Alvo::Bandeja && b.ativo != painel::aberto())
                                                         || (b.alvo == Alvo::Setinha && b.ativo != bandeja::aberto())
                                                         || (b.alvo == Alvo::Relogio && b.ativo != calendario::aberto()));
                        if a.ciclo % 5 == 0 {
                            bandeja::manter_na_frente();
                        }
                        if a.ciclo % 3 == 0 && !orion_vivo() {
                            // o Orion fechou (ou caiu): a barra fecha junto e a do Windows volta
                            PostMessageW(a.hwnd, WM_ORION_FECHAR, 0, 0);
                        }
                        if a.ciclo == 4 && bandeja::quantos() < 3 {
                            bandeja::pedir_icones(); // de novo, só se quase ninguém respondeu da primeira vez
                        }
                        if ini {
                            a.montar();
                        }
                        a.conferir_tela_cheia();
                        a.conferir_dock_livre();
                        if a.cfg.substituir_barra_windows {
                            // o Windows às vezes mostra a barra dele de novo (ex.: depois de trocar de resolução)
                            let mut voltou = false;
                            for b in barras_windows() {
                                let mut r: RECT = std::mem::zeroed();
                                GetWindowRect(b, &mut r);
                                // visível E dentro da tela (com "ocultar automaticamente" ela fica fora)
                                if IsWindowVisible(b) != 0 && MonitorFromRect(&r, MONITOR_DEFAULTTONULL) != 0 && r.bottom - r.top > 4 {
                                    voltou = true;
                                }
                            }
                            if voltou && a.ciclo % 3 == 0 {
                                a.esconder_windows();
                            }
                        }
                        m
                    }).unwrap_or(false);
                    if mudou {
                        redesenhar(hwnd);
                    }
                }
                T_UI => {
                    let continuar = com_app(|a| {
                        let c = a.passo_animacao();
                        if !c {
                            a.animando = false;
                            tela::quadros_desligar(a.hwnd);
                        }
                        c
                    }).unwrap_or(false);
                    if !continuar {
                        KillTimer(hwnd, T_UI);
                    }
                    redesenhar(hwnd);
                }
                T_ORB => {
                    // a bolinha anima sozinha (30 quadros/s falando, ~20 quieta); só o pedaço dela é refeito
                    let (seguir, rapido) = com_app(|a| {
                        a.orion_suave += (a.orion_nivel - a.orion_suave) * 0.35;
                        let ativa = a.orion_modo != 0 || a.orion_suave > 0.01;
                        let seguir = a.cfg.orion_na_barra && (ativa || (a.cfg.orb_respirar && a.cfg.animacoes));
                        if seguir && !a.animando {
                            a.renderizar_orb();
                        }
                        (seguir, ativa)
                    }).unwrap_or((false, false));
                    if !seguir {
                        KillTimer(hwnd, T_ORB);
                    } else {
                        SetTimer(hwnd, T_ORB, if rapido { 33 } else { 66 }, None);
                    }
                }
                T_AREA => {
                    com_app(|a| {
                        if let Some(livre) = a.area_antes {
                            encaixar_maximizadas(a.hwnd, livre);
                        }
                        a.tentativas_area += 1;
                        if a.tentativas_area >= 2 {
                            a.area_antes = None;
                            KillTimer(hwnd, T_AREA);
                        }
                    });
                }
                T_REPOSICIONAR => {
                    KillTimer(hwnd, T_REPOSICIONAR);
                    com_app(|a| {
                        let esc = GetDpiForWindow(hwnd).max(96) as f32 / 96.0;
                        if (esc - a.escala).abs() > 0.01 {
                            a.escala = esc;
                            a.criar_fontes();
                        }
                        a.posicionar();
                        a.montar();
                        a.renderizar();
                    });
                }
                T_OCULTAR => {
                    KillTimer(hwnd, T_OCULTAR);
                    com_app(|a| {
                        if a.mouse_x.is_none() && a.arrasto.is_none() && a.dock_mostrar {
                            a.dock_mostrar = false;
                            a.pedir_animacao();
                        }
                    });
                }
                T_TELA => {
                    KillTimer(hwnd, T_TELA);
                    com_app(|a| a.conferir_tela_cheia());
                }
                T_JANELAS => {
                    KillTimer(hwnd, T_JANELAS);
                    com_app(|a| {
                        a.atualizar_janelas();
                        a.montar();
                    });
                    redesenhar(hwnd);
                }
                T_CONFIG => {
                    let mudou = com_app(|a| {
                        a.cuidar_topo(); // a barra de cima caiu? abre de novo
                        let m = a.ler_config();
                        if m {
                            a.aplicar_config();
                        }
                        // de vez em quando confere a lista de janelas (rede de segurança dos eventos)
                        if a.atualizar_janelas() {
                            a.montar();
                            return true;
                        }
                        m
                    }).unwrap_or(false);
                    if mudou {
                        redesenhar(hwnd);
                    }
                }
                _ => {}
            }
            0
        }
        WM_MOUSEMOVE => {
            let x = (lp & 0xffff) as i16 as i32;
            let y = ((lp >> 16) & 0xffff) as i16 as i32;
            com_app(|a| {
                if !a.rastreando_mouse {
                    let mut t = TRACKMOUSEEVENT { cbSize: std::mem::size_of::<TRACKMOUSEEVENT>() as u32, dwFlags: TME_LEAVE, hwndTrack: hwnd, dwHoverTime: 0 };
                    TrackMouseEvent(&mut t);
                    a.rastreando_mouse = true;
                }
                if a.dock() {
                    // a ampliação segue o mouse; mexeu no dock escondido: ele volta
                    if a.mouse_x != Some(x) {
                        a.mouse_x = Some(x);
                        if a.cfg.mac_ampliar {
                            a.pedir_animacao();
                        }
                    }
                    if !a.dock_mostrar {
                        a.dock_mostrar = true;
                        a.pedir_animacao();
                    }
                    KillTimer(hwnd, T_OCULTAR);
                }
                // arrastar um app: passa de 6 px e ele "solta" da barra e segue o mouse
                let limiar = a.px(6);
                let alt = a.altura();
                let mut reordenar = None;
                if let Some(arr) = a.arrasto.as_mut() {
                    arr.x = x;
                    let saiu = arr.chave.starts_with("t:") && (y < -limiar || y > alt + limiar);
                    if !arr.ativo && ((x - arr.inicio).abs() > limiar || saiu) {
                        arr.ativo = true;
                    }
                    if arr.ativo {
                        reordenar = Some((arr.chave.clone(), x - arr.ofs));
                    }
                }
                if let Some((chave, esq)) = reordenar {
                    a.pressionado = None;
                    a.arrasto_fora = y < -a.px(12) || y > a.altura() + a.px(12);
                    if chave.starts_with("t:") {
                        a.pedir_animacao();
                        return;
                    }
                    let larg = a.botoes.iter().find(|b| b.chave == chave).map(|b| b.rc.right - b.rc.left).unwrap_or(0);
                    let centro = esq + larg / 2;
                    let antes = a.botoes.iter().filter(|b| matches!(b.alvo, Alvo::Janela(_) | Alvo::Fixado(_)) && b.chave != chave && (b.rc.left + b.rc.right) / 2 < centro).count();
                    if let Some(i) = a.ordem.iter().position(|k| *k == chave) {
                        if i != antes {
                            let k = a.ordem.remove(i);
                            a.ordem.insert(antes.min(a.ordem.len()), k);
                            a.montar(); // os outros deslizam para abrir espaço
                        }
                    }
                    a.pedir_animacao();
                    return;
                }
                let novo = a.botao_em(x, y);
                if novo != a.hover {
                    a.hover = novo;
                    a.pedir_animacao();
                }
            });
            0
        }
        WM_SAIU_MOUSE => {
            com_app(|a| {
                a.hover = None;
                a.rastreando_mouse = false;
                a.mouse_x = None;
                if a.dock() && a.cfg.dock_ocultar {
                    SetTimer(hwnd, T_OCULTAR, 700, None);
                }
                a.pedir_animacao();
            });
            0
        }
        WM_LBUTTONDOWN => {
            let x = (lp & 0xffff) as i16 as i32;
            let y = ((lp >> 16) & 0xffff) as i16 as i32;
            com_app(|a| {
                if let Some(i) = a.indice_em(x, y) {
                    let esq = if a.dock() { a.layout_dock()[i].0 as i32 } else { a.botoes[i].rc.left };
                    let (chave, alvo) = (a.botoes[i].chave.clone(), a.botoes[i].alvo);
                    a.pressionado = Some(chave.clone());
                    if matches!(alvo, Alvo::Janela(_) | Alvo::Fixado(_) | Alvo::Tray(_)) {
                        a.arrasto = Some(Arrasto { chave, ofs: x - esq, inicio: x, x, ativo: false });
                        SetCapture(hwnd);
                    }
                    a.pedir_animacao();
                }
            });
            0
        }
        WM_LBUTTONUP => {
            let x = (lp & 0xffff) as i16 as i32;
            let y = ((lp >> 16) & 0xffff) as i16 as i32;
            let (arrastou, alvo) = com_app(|a| {
                let arr = a.arrasto.take();
                a.pressionado = None;
                a.pedir_animacao();
                let arrastou = arr.as_ref().map(|r| r.ativo).unwrap_or(false);
                let fora = std::mem::replace(&mut a.arrasto_fora, false);
                if arrastou {
                    if let Some(k) = arr.as_ref().and_then(|r| r.chave.strip_prefix("t:")).map(String::from) {
                        if fora {
                            // tirou da barra: o ícone volta para a setinha
                            a.cfg.bandeja_fixos.retain(|x| *x != k);
                            a.salvar_config();
                        }
                    } else {
                        a.salvar_ordem_fixados();
                    }
                    a.montar();
                }
                (arrastou, a.botao_em(x, y))
            }).unwrap_or((false, None));
            ReleaseCapture();
            if !arrastou {
                if let Some(alvo) = alvo {
                    clique(hwnd, alvo);
                }
            }
            0
        }
        WM_CAPTURECHANGED => {
            com_app(|a| {
                if a.arrasto.take().map(|r| r.ativo).unwrap_or(false) {
                    a.montar();
                }
                a.pressionado = None;
                a.pedir_animacao();
            });
            0
        }
        WM_MOUSEWHEEL => {
            // rodinha em cima do som/internet: muda o volume
            let delta = ((wp >> 16) & 0xffff) as i16 as i32;
            let mut p = POINT { x: (lp & 0xffff) as i16 as i32, y: ((lp >> 16) & 0xffff) as i16 as i32 };
            ScreenToClient(hwnd, &mut p);
            let na_bandeja = com_app(|a| a.botao_em(p.x, p.y) == Some(Alvo::Bandeja)).unwrap_or(false);
            if !na_bandeja {
                // rodinha em cima dos apps: vai para a janela de cima / de baixo na ordem da barra
                let prox = com_app(|a| {
                    if !a.cfg.rodinha_troca_janela {
                        return None;
                    }
                    let hs: Vec<isize> = a.botoes.iter().filter_map(|b| if let Alvo::Janela(h) = b.alvo { Some(h) } else { None }).collect();
                    if hs.is_empty() {
                        return None;
                    }
                    let fg = GetForegroundWindow();
                    let i = hs.iter().position(|h| *h == fg).map(|i| i as i32).unwrap_or(-1);
                    let n = hs.len() as i32;
                    Some(hs[(i + if delta < 0 { 1 } else { -1 }).rem_euclid(n) as usize])
                }).flatten();
                if let Some(h) = prox {
                    ativar(h);
                }
            }
            if na_bandeja {
                if let Some((v, _)) = sistema::volume() {
                    let novo = (v + delta as f32 / 120.0 * 0.02).clamp(0.0, 1.0);
                    sistema::definir_volume(novo);
                    com_app(|a| a.vol = (novo, false));
                    redesenhar(hwnd);
                }
            }
            0
        }
        WM_MBUTTONUP => {
            // botão do meio numa janela da barra: fecha ela (igual ao Windows)
            let x = (lp & 0xffff) as i16 as i32;
            let y = ((lp >> 16) & 0xffff) as i16 as i32;
            let alvo = com_app(|a| if a.cfg.clique_meio_fecha { a.botao_em(x, y) } else { None }).flatten();
            if let Some(Alvo::Janela(h)) = alvo {
                PostMessageW(h, WM_CLOSE, 0, 0);
            }
            0
        }
        WM_RBUTTONUP => {
            let x = (lp & 0xffff) as i16 as i32;
            let y = ((lp >> 16) & 0xffff) as i16 as i32;
            let alvo = com_app(|a| a.botao_em(x, y)).flatten();
            clique_direito(hwnd, alvo);
            0
        }
        WM_MOUSEACTIVATE => MA_NOACTIVATE as LRESULT, // clicar na barra não rouba o foco da janela atual
        WM_ORION_ESTADO => {
            let iniciar = com_app(|a| {
                let antes = a.orion_modo;
                a.orion_modo = wp as u32;
                a.orion_nivel = (lp as f32 / 100.0).clamp(0.0, 1.0);
                antes == 0 && a.orion_modo != 0
            }).unwrap_or(false);
            if iniciar {
                SetTimer(hwnd, T_ORB, 33, None);
            }
            0
        }
        WM_ABRIR_MENU => {
            abrir_menu_iniciar();
            0
        }
        WM_ORION_FECHAR => {
            DestroyWindow(hwnd);
            0
        }
        WM_SETTINGCHANGE if wp == 0x2F => 0, // SPI_SETWORKAREA: é a gente (ou o YASB) mudando a área: ignorar evita o "pisca-pisca"
        0x0320 | WM_SETTINGCHANGE => {
            // cor de destaque / tema mudou: só cores, sem mexer na posição
            let mudou = com_app(|a| {
                let n = destaque_do_windows();
                let m = n != a.destaque_win;
                a.destaque_win = n;
                m
            }).unwrap_or(false);
            if mudou {
                redesenhar(hwnd);
            }
            0
        }
        WM_DISPLAYCHANGE | WM_DPICHANGED => {
            // tela mudou de verdade: reposiciona (uma vez só, depois que o Windows se acalmar)
            SetTimer(hwnd, T_REPOSICIONAR, 400, None);
            0
        }
        WM_APPBAR => {
            if wp as u32 == ABN_POSCHANGED {
                // outra barra (YASB, Windows...) mudou: confere daqui a pouco, e só mexe se precisar
                SetTimer(hwnd, T_REPOSICIONAR, 300, None);
            } else if wp as u32 == ABN_FULLSCREENAPP {
                // o próprio Windows avisa quando um app entra/sai de tela cheia
                com_app(|a| a.conferir_tela_cheia());
            }
            0
        }
        WM_QUERYENDSESSION => 1,
        WM_ENDSESSION | WM_DESTROY => {
            bandeja::parar();
            painel::ao_fechar_barra();
            com_app(|a| {
                if let Some(mut f) = a.filho.take() {
                    let _ = f.kill();
                }
                a.devolver_windows();
                if a.appbar {
                    let mut d: APPBARDATA = std::mem::zeroed();
                    d.cbSize = std::mem::size_of::<APPBARDATA>() as u32;
                    d.hWnd = hwnd;
                    SHAppBarMessage(ABM_REMOVE, &mut d);
                    a.appbar = false;
                }
            });
            if msg == WM_DESTROY {
                PostQuitMessage(0);
            }
            0
        }
        _ => DefWindowProcW(hwnd, msg, wp, lp),
    }
}

fn main() {
    unsafe {
        SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let args: Vec<String> = std::env::args().collect();
        TOPO.store(args.iter().any(|a| a == "--topo"), Ordering::SeqCst);
        // uma barra só (e uma barra de cima só)
        let mutex = CreateMutexW(std::ptr::null(), 1, w(if topo() { "OrionBarra_topo" } else { "OrionBarra_unica" }).as_ptr());
        if GetLastError() == ERROR_ALREADY_EXISTS {
            return;
        }
        // --restaurar: só devolve a barra do Windows (o Orion usa se algo der errado)
        if args.iter().any(|a| a == "--restaurar") {
            let cfg = args.iter().skip(1).find(|a| !a.starts_with("--")).map(PathBuf::from)
                .unwrap_or_else(|| std::env::current_exe().unwrap_or_default().with_file_name("barra.json"));
            let arq = cfg.with_file_name("barra_windows_antes.txt");
            if let Some(antes) = std::fs::read_to_string(&arq).ok().and_then(|t| t.trim().parse::<usize>().ok()) {
                estado_appbar_windows(Some(antes));
                let _ = std::fs::remove_file(&arq);
            }
            for b in barras_windows() {
                ShowWindow(b, SW_SHOWNA);
                SetWindowPos(b, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
            }
            CloseHandle(mutex);
            return;
        }
        let pai: u32 = args.iter().position(|a| a == "--pai").and_then(|i| args.get(i + 1)).and_then(|p| p.parse().ok()).unwrap_or(0);
        PAI.store(pai as isize, Ordering::SeqCst);
        {
            let log = std::env::current_exe().unwrap_or_default().with_file_name("barra_erro.log");
            std::panic::set_hook(Box::new(move |info| {
                let onde = info.location().map(|l| format!("{}:{}", l.file(), l.line())).unwrap_or_default();
                let msg = info.payload().downcast_ref::<&str>().map(|s| s.to_string())
                    .or_else(|| info.payload().downcast_ref::<String>().cloned()).unwrap_or_default();
                let mut st: SYSTEMTIME = std::mem::zeroed();
                GetLocalTime(&mut st);
                let linha = format!("{:02}/{:02} {:02}:{:02}:{:02}  {onde}  {msg}\n", st.wDay, st.wMonth, st.wHour, st.wMinute, st.wSecond);
                let _ = std::fs::OpenOptions::new().create(true).append(true).open(&log)
                    .and_then(|mut f| std::io::Write::write_all(&mut f, linha.as_bytes()));
            }));
        }
        let cfg_caminho = args.iter().skip(1).find(|a| !a.starts_with("--") && a.parse::<u32>().is_err()).map(PathBuf::from).unwrap_or_else(|| {
            std::env::current_exe().unwrap_or_default().with_file_name("barra.json")
        });
        let inst = GetModuleHandleW(std::ptr::null());
        let classe = w(if topo() { CLASSE_TOPO } else { CLASSE });
        let wc = WNDCLASSW {
            style: CS_HREDRAW | CS_VREDRAW,
            lpfnWndProc: Some(wndproc),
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
        let hwnd = CreateWindowExW(
            WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_NOACTIVATE,
            classe.as_ptr(),
            w("Barra do Orion").as_ptr(),
            WS_POPUP,
            0, 0, 100, 40, 0, 0, inst, std::ptr::null(),
        );
        if hwnd == 0 {
            return;
        }
        let mut app = App {
            hwnd,
            cfg: Config::default(),
            cfg_caminho,
            cfg_mtime: None,
            escala: GetDpiForWindow(hwnd).max(96) as f32 / 96.0,
            janelas: vec![],
            botoes: vec![],
            hover: None,
            rastreando_mouse: false,
            icones: HashMap::new(),
            icones_exe: HashMap::new(),
            orion_modo: 0,
            orion_nivel: 0.0,
            orion_suave: 0.0,
            inicio: Instant::now(),
            fonte: 0,
            fonte_peq: 0,
            escondeu_windows: false,
            escondida_tela_cheia: false,
            estado_windows_autohide: None,
            appbar: false,
            ultimo_relogio: String::new(),
            anim: HashMap::new(),
            ordem: vec![],
            arrasto: None,
            pressionado: None,
            animando: false,
            vol: (0.0, false),
            rede: sistema::Rede::default(),
            bat: None,
            ciclo: 0,
            fonte_icones: 0,
            face_icones: String::new(),
            tela: None,
            fonte_peq_ic: 0,
            ultimo_quadro: Instant::now(),
            arrasto_fora: false,
            ultimo_appbar: None,
            area_antes: None,
            tentativas_area: 0,
            ultima_janela: None,
            ultimo_vidro: None,
            orb_fundo: None,
            destaque_win: destaque_do_windows(),
            pos_janela: (0, 0),
            cru: Config::default(),
            extra: 0,
            margem_dock: 0,
            mouse_x: None,
            dock_mostrar: true,
            descida: 0.0,
            titulo_app: String::new(),
            nomes_apps: HashMap::new(),
            fonte_titulo: 0,
            filho: None,
            filho_vezes: 0,
            dock_livre: false,
        };
        sistema::iniciar_com();
        BARRA_HWND.store(hwnd, Ordering::SeqCst);
        // lista de apps do Iniciar em segundo plano (abre na hora quando você clicar)
        std::thread::spawn(menu::carregar_apps);
        app.ler_config();
        app.vol = sistema::volume().unwrap_or((0.0, false));
        app.rede = sistema::rede();
        app.bat = sistema::bateria();
        atualizar_gancho(app.cfg.menu_ativo && app.cfg.menu_tecla_windows);
        let setinha = app.cfg.mostrar_setinha;
        if app.cfg_mtime.is_none() {
            app.salvar_config(); // primeira vez: cria o arquivo com o padrão, para dar para editar
        }
        app.criar_fontes();
        if app.cfg.substituir_barra_windows {
            app.esconder_windows();
        }
        app.posicionar();
        app.atualizar_janelas();
        app.montar();
        app.cuidar_topo();
        APP.with(|a| *a.borrow_mut() = Some(app));
        bandeja::ao_soltar(soltar_na_barra);
        if setinha {
            bandeja::iniciar(redesenhar_barra);
        }
        SetTimer(hwnd, T_ORB, 50, None);
        redesenhar(hwnd);
        // avisos do Windows quando janelas abrem, fecham, trocam de título ou de foco (sem ficar perguntando)
        let ganchos = [
            SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, 0, Some(evento_janelas), 0, 0, WINEVENT_OUTOFCONTEXT),
            SetWinEventHook(EVENT_SYSTEM_MINIMIZESTART, EVENT_SYSTEM_MINIMIZEEND, 0, Some(evento_janelas), 0, 0, WINEVENT_OUTOFCONTEXT),
            SetWinEventHook(EVENT_OBJECT_CREATE, EVENT_OBJECT_HIDE, 0, Some(evento_janelas), 0, 0, WINEVENT_OUTOFCONTEXT),
            SetWinEventHook(EVENT_OBJECT_NAMECHANGE, EVENT_OBJECT_NAMECHANGE, 0, Some(evento_janelas), 0, 0, WINEVENT_OUTOFCONTEXT),
            SetWinEventHook(EVENT_OBJECT_CLOAKED, EVENT_OBJECT_UNCLOAKED, 0, Some(evento_janelas), 0, 0, WINEVENT_OUTOFCONTEXT),
            // janela em foco mudou de tamanho: vídeo/jogo entrando ou saindo da tela cheia (F, F11, duplo clique)
            SetWinEventHook(EVENT_OBJECT_LOCATIONCHANGE, EVENT_OBJECT_LOCATIONCHANGE, 0, Some(evento_janelas), 0, 0, WINEVENT_OUTOFCONTEXT),
        ];
        SetTimer(hwnd, T_RELOGIO, 1000, None);
        SetTimer(hwnd, T_CONFIG, 1500, None);
        ShowWindow(hwnd, SW_SHOWNOACTIVATE);
        com_app(|a| a.conferir_tela_cheia()); // abriu com um vídeo em tela cheia na frente: já some
        let mut msg: MSG = std::mem::zeroed();
        while GetMessageW(&mut msg, 0, 0, 0) > 0 {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        for g in ganchos {
            if g != 0 {
                UnhookWinEvent(g);
            }
        }
        atualizar_gancho(false);
        CloseHandle(mutex);
    }
}

#[cfg(test)]
mod testes {
    use super::*;

    fn hora(h: u16, m: u16, s: u16) -> SYSTEMTIME {
        SYSTEMTIME { wYear: 2026, wMonth: 12, wDayOfWeek: 0, wDay: 8, wHour: h, wMinute: m, wSecond: s, wMilliseconds: 0 }
    }

    #[test]
    fn formatos_do_relogio() {
        assert_eq!(texto_do_relogio(&hora(15, 4, 9), false, false, false), "15:04|08/12/2026");
        assert_eq!(texto_do_relogio(&hora(15, 4, 9), true, false, false), "15:04:09|08/12/2026");
        assert_eq!(texto_do_relogio(&hora(15, 4, 9), false, true, false), "3:04 PM|08/12/2026");
        assert_eq!(texto_do_relogio(&hora(0, 30, 0), false, true, false), "12:30 AM|08/12/2026");
        assert_eq!(texto_do_relogio(&hora(12, 0, 0), false, true, true), "12:00 PM|ter. 08/12/2026");
    }
}
