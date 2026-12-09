//! Menu Iniciar do Orion: abre na hora (com animação), pesquisa enquanto você digita, fixados,
//! todos os apps do Windows (inclusive os da Microsoft Store) com os ícones de verdade, energia,
//! e dá para arrastar um app para a barra de tarefas para fixar.
use crate::tela::{self, Tela};
use crate::{abrir, misturar, w};
use std::cell::RefCell;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::Instant;
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::Graphics::Gdi::*;
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::UI::Input::KeyboardAndMouse::*;
use windows_sys::Win32::UI::Shell::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

#[derive(Clone)]
pub struct AppItem {
    pub nome: String,
    pub caminho: String,
    chave: String,
}

static APPS: Mutex<Vec<AppItem>> = Mutex::new(Vec::new());
// ícones já prontos (carregados em segundo plano quando a barra abre): o Iniciar abre na hora
static ICONES_PRONTOS: Mutex<Option<HashMap<String, isize>>> = Mutex::new(None);

fn icone_pronto(caminho: &str) -> Option<isize> {
    ICONES_PRONTOS.lock().ok().and_then(|g| g.as_ref().and_then(|m| m.get(caminho).copied()))
}

fn guardar_icone(caminho: &str, h: isize) {
    if let Ok(mut g) = ICONES_PRONTOS.lock() {
        g.get_or_insert_with(HashMap::new).insert(caminho.to_string(), h);
    }
}

fn sem_acento(t: &str) -> String {
    t.to_lowercase().chars().map(|c| match c {
        'á' | 'à' | 'â' | 'ã' | 'ä' => 'a',
        'é' | 'è' | 'ê' | 'ë' => 'e',
        'í' | 'ì' | 'î' | 'ï' => 'i',
        'ó' | 'ò' | 'ô' | 'õ' | 'ö' => 'o',
        'ú' | 'ù' | 'û' | 'ü' => 'u',
        'ç' => 'c',
        o => o,
    }).collect()
}

fn item(nome: &str, caminho: &str) -> AppItem {
    AppItem { nome: nome.to_string(), caminho: caminho.to_string(), chave: sem_acento(nome) }
}

fn ruim(nome: &str) -> bool {
    let k = sem_acento(nome);
    ["uninstall", "desinstalar", "readme", "leia-me", "help", "ajuda", "website", "documentation", "release notes", "license", "licen"]
        .iter().any(|r| k.contains(r))
}

fn varrer(pasta: &Path, saida: &mut Vec<AppItem>, nivel: u32) {
    let Ok(lista) = std::fs::read_dir(pasta) else { return };
    for e in lista.flatten() {
        let p = e.path();
        if p.is_dir() {
            if nivel < 3 {
                varrer(&p, saida, nivel + 1);
            }
            continue;
        }
        let ext = p.extension().and_then(|x| x.to_str()).unwrap_or("").to_lowercase();
        if ext != "lnk" && ext != "url" {
            continue;
        }
        let nome = p.file_stem().and_then(|x| x.to_str()).unwrap_or("").to_string();
        if nome.is_empty() || ruim(&nome) {
            continue;
        }
        saida.push(item(&nome, &p.to_string_lossy()));
    }
}

/// Lê todos os apps e prepara os ícones (roda em segundo plano quando a barra abre).
pub fn carregar_apps() {
    carregar(false);
}

fn carregar(so_lista: bool) {
    crate::sistema::iniciar_com();
    let mut v: Vec<AppItem> = crate::shell::todos_os_apps().into_iter().filter(|(n, _)| !ruim(n)).map(|(n, c)| item(&n, &c)).collect();
    if v.len() < 5 {
        // sem a lista do Explorer: lê os atalhos do menu Iniciar
        v.push(item("Configurações", "ms-settings:"));
        for base in [std::env::var("ProgramData").ok().map(|p| PathBuf::from(p).join("Microsoft\\Windows\\Start Menu\\Programs")),
                     std::env::var("APPDATA").ok().map(|p| PathBuf::from(p).join("Microsoft\\Windows\\Start Menu\\Programs"))]
            .into_iter().flatten()
        {
            varrer(&base, &mut v, 0);
        }
    }
    v.sort_by(|a, b| a.chave.cmp(&b.chave));
    v.dedup_by(|a, b| a.chave == b.chave);
    *APPS.lock().unwrap() = v.clone();
    if so_lista {
        return;
    }
    // já deixa os ícones prontos (os mais usados primeiro)
    let comuns = ["microsoft edge", "google chrome", "explorador", "configuracoes", "visual studio code", "discord", "whatsapp",
                  "spotify", "steam", "obs studio", "calculadora", "bloco de notas", "microsoft store"];
    let mut ordem: Vec<&AppItem> = v.iter().filter(|a| comuns.iter().any(|c| a.chave.starts_with(c))).collect();
    ordem.extend(v.iter().filter(|a| !comuns.iter().any(|c| a.chave.starts_with(c))));
    for a in ordem {
        if icone_pronto(&a.caminho).is_none() {
            guardar_icone(&a.caminho, icone_de(&a.caminho, 48));
        }
    }
}

pub struct Opcoes {
    pub fundo: u32,
    pub destaque: u32,
    pub texto: u32,
    pub largura: i32,
    pub altura: i32,
    pub colunas: i32,
    pub centro: bool,
    pub fixados: Vec<String>,
    pub mostrar_todos: bool,
    pub cantos_menu: i32,
    pub opacidade: u8,
    pub pesquisa_web: bool,
}

#[derive(Clone, Copy, PartialEq)]
enum Alvo {
    Fixado(usize),
    Lista(usize),
    Web,
    Energia,
    Usuario,
}

struct Menu {
    hwnd: HWND,
    esc: f32,
    op: Opcoes,
    apps: Vec<AppItem>,
    fixados: Vec<AppItem>,
    busca: String,
    resultados: Vec<usize>,
    sel: usize,
    rolagem: f32,
    rolagem_alvo: f32,
    max_rol: f32,
    hover: Option<Alvo>,
    anim: Vec<(Alvo, f32)>,
    areas: Vec<(Alvo, RECT)>,
    icones: HashMap<String, isize>,
    fonte: HFONT,
    fonte_peq: HFONT,
    fonte_tit: HFONT,
    fonte_busca: HFONT,
    glifos: HFONT,
    usuario: String,
    abriu: Instant,
    fechando: Option<Instant>,
    pos: (i32, i32),
    tam: (i32, i32),
    em_cima: bool,
    cursor_t: Instant,
    arrasto: Option<(Alvo, i32, i32, HWND)>,
    base: Vec<u32>,
    tela: Option<Tela>,
    vidro: crate::desenho::Vidro,
    lista_tela: Option<Tela>,
    ultimo_quadro: Instant,
    animando: bool,
}

thread_local! {
    static MENU: RefCell<Option<Menu>> = const { RefCell::new(None) };
    static FECHOU: RefCell<Option<Instant>> = const { RefCell::new(None) };
}

const SOMBRA: i32 = 18;
const T_ANIM: usize = 1;

fn com<R>(f: impl FnOnce(&mut Menu) -> R) -> Option<R> {
    MENU.with(|m| m.try_borrow_mut().ok().and_then(|mut g| g.as_mut().map(f)))
}

pub fn aberto() -> bool {
    MENU.with(|m| m.borrow().is_some())
}

pub fn fechar() {
    let h = com(|m| m.hwnd);
    if let Some(h) = h {
        fechar_animado(h);
    }
}

fn fechar_animado(hwnd: HWND) {
    let ja = com(|m| {
        let j = m.fechando.is_some();
        if !j {
            m.fechando = Some(Instant::now());
        }
        j
    }).unwrap_or(true);
    if !ja {
        animar(hwnd);
    }
}

fn icone_de(caminho: &str, tam: i32) -> isize {
    // o Explorer dá o ícone de verdade (inclusive dos apps da Store) no tamanho certo
    let h = crate::shell::icone(caminho, tam);
    if h != 0 {
        return h;
    }
    if caminho.contains(':') && !caminho.contains(":\\") {
        return 0;
    }
    unsafe {
        let mut info: SHFILEINFOW = std::mem::zeroed();
        let p = w(caminho);
        SHGetFileInfoW(p.as_ptr(), 0, &mut info, std::mem::size_of::<SHFILEINFOW>() as u32, SHGFI_ICON | SHGFI_LARGEICON);
        info.hIcon
    }
}

fn nome_usuario() -> String {
    std::env::var("USERNAME").unwrap_or_else(|_| "Você".into())
}

fn suave(k: f32) -> f32 {
    1.0 - (1.0 - k.clamp(0.0, 1.0)).powi(3)
}

/// Abre o menu (ou fecha, se já estiver aberto). `ancora_x` = onde está o botão Iniciar.
pub fn alternar(barra: &RECT, ancora_x: i32, esc: f32, op: Opcoes, glifos_face: &str) {
    if aberto() {
        fechar();
        return;
    }
    if FECHOU.with(|f| f.borrow().map(|t| t.elapsed().as_millis() < 250).unwrap_or(false)) {
        return;
    }
    if APPS.lock().unwrap().is_empty() {
        carregar(true); // ainda não deu tempo de carregar em segundo plano: só a lista, rápido
    }
    unsafe {
        let inst = GetModuleHandleW(std::ptr::null());
        let classe = w("OrionMenu");
        let wc = WNDCLASSW {
            style: 0,
            lpfnWndProc: Some(proc_menu),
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
        let larg = (op.largura.clamp(420, 900) as f32 * esc) as i32 + 2 * SOMBRA;
        let alt = (op.altura.clamp(420, 900) as f32 * esc) as i32 + 2 * SOMBRA;
        let margem = (10.0 * esc) as i32;
        let x = if op.centro { barra.left + (barra.right - barra.left - larg) / 2 }
                else { (ancora_x - SOMBRA).clamp(barra.left + margem - SOMBRA, (barra.right - larg - margem + SOMBRA).max(margem)) };
        let em_cima = barra.top <= 0 && barra.bottom < 200;
        let y = if em_cima { barra.bottom + margem - SOMBRA } else { barra.top - alt - margem + SOMBRA };
        let hwnd = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_LAYERED, classe.as_ptr(), w("Iniciar").as_ptr(), WS_POPUP,
                                   x, y, larg, alt, 0, 0, inst, std::ptr::null());
        if hwnd == 0 {
            return;
        }
        let ui = w(&crate::desenho::fonte_ui());
        let ui_semi = w(&crate::desenho::fonte_ui());
        let face = w(glifos_face);
        let q = ANTIALIASED_QUALITY as u32;
        let px = |v: f32| (v * esc) as i32;
        let apps = APPS.lock().unwrap().clone();
        // fixados: os guardados ou, na primeira vez, uns apps comuns que existirem
        let mut fixados: Vec<AppItem> = vec![];
        if op.fixados.is_empty() {
            for nome in ["microsoft edge", "google chrome", "explorador de arquivos", "explorador", "configuracoes", "visual studio code",
                         "discord", "whatsapp", "spotify", "steam", "obs studio", "calculadora", "bloco de notas", "microsoft store"] {
                if let Some(a) = apps.iter().find(|a| a.chave == nome) {
                    if !fixados.iter().any(|f| f.chave == a.chave) {
                        fixados.push(a.clone());
                    }
                }
            }
        } else {
            for c in &op.fixados {
                if let Some(a) = apps.iter().find(|a| a.caminho.eq_ignore_ascii_case(c)) {
                    fixados.push(a.clone());
                } else if !c.is_empty() {
                    let nome = Path::new(c).file_stem().and_then(|s| s.to_str()).unwrap_or(c).to_string();
                    fixados.push(item(&nome, c));
                }
            }
        }
        let m = Menu {
            hwnd,
            esc,
            op,
            resultados: (0..apps.len()).collect(),
            apps,
            fixados,
            busca: String::new(),
            sel: 0,
            rolagem: 0.0,
            rolagem_alvo: 0.0,
            max_rol: 0.0,
            hover: None,
            anim: vec![],
            areas: vec![],
            icones: HashMap::new(),
            fonte: CreateFontW(-px(12.5), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, q, 0, ui.as_ptr()),
            fonte_peq: CreateFontW(-px(11.5), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, q, 0, ui.as_ptr()),
            fonte_tit: CreateFontW(-px(13.5), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, q, 0, ui_semi.as_ptr()),
            fonte_busca: CreateFontW(-px(14.0), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, q, 0, ui.as_ptr()),
            glifos: CreateFontW(-px(16.0), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, q, 0, face.as_ptr()),
            usuario: nome_usuario(),
            abriu: Instant::now(),
            fechando: None,
            pos: (x, y),
            tam: (larg, alt),
            em_cima,
            cursor_t: Instant::now(),
            arrasto: None,
            base: vec![],
            tela: None,
            vidro: Default::default(),
            lista_tela: None,
            ultimo_quadro: Instant::now(),
            animando: false,
        };
        MENU.with(|c| *c.borrow_mut() = Some(m));
        com(|m| m.desenhar());
        ShowWindow(hwnd, SW_SHOW);
        SetForegroundWindow(hwnd);
        SetFocus(hwnd);
        animar(hwnd);
        SetTimer(hwnd, 2, 530, None); // cursor da pesquisa piscando
    }
}

impl Menu {
    fn px(&self, v: f32) -> i32 {
        (v * self.esc).round() as i32
    }

    fn h(&self, a: Alvo) -> f32 {
        self.anim.iter().find(|(x, _)| *x == a).map(|(_, v)| *v).unwrap_or(0.0)
    }

    fn filtrar(&mut self) {
        let q = sem_acento(self.busca.trim());
        if q.is_empty() {
            self.resultados = (0..self.apps.len()).collect();
        } else {
            // primeiro o que começa com o texto, depois o que tem uma palavra que começa, depois o que contém
            let mut pont: Vec<(u8, usize)> = self.apps.iter().enumerate().filter_map(|(i, a)| {
                if a.chave.starts_with(&q) {
                    Some((0, i))
                } else if a.chave.split([' ', '-', '_', '.']).any(|p| p.starts_with(&q)) {
                    Some((1, i))
                } else if a.chave.contains(&q) {
                    Some((2, i))
                } else {
                    None
                }
            }).collect();
            pont.sort();
            self.resultados = pont.into_iter().map(|(_, i)| i).collect();
        }
        self.sel = 0;
        self.rolagem = 0.0;
        self.rolagem_alvo = 0.0;
    }

    fn icone(&mut self, caminho: &str, _tam: i32) -> isize {
        if let Some(i) = icone_pronto(caminho) {
            return i;
        }
        let i = icone_de(caminho, 48);
        guardar_icone(caminho, i);
        i
    }

    fn desenhar_icone_app(&mut self, t: &mut Tela, caminho: &str, nome: &str, x: i32, y: i32, tam: i32, alfa: f32) {
        let ic = self.icone(caminho, tam.max(32));
        if ic != 0 {
            if let Some(img) = tela::icone(ic, tam) {
                t.imagem(&img, tam, tam, x, y, alfa);
                return;
            }
        }
        // sem ícone: um quadrado com a inicial ou o símbolo
        t.caixa(x as f32, y as f32, (x + tam) as f32, (y + tam) as f32, self.px(6.0) as f32, misturar(self.op.destaque, 0x000000, 0.35), alfa);
        let (simbolo, f) = if caminho.starts_with("ms-settings") { ("\u{E713}".to_string(), self.glifos) }
                           else { (nome.chars().next().unwrap_or('?').to_uppercase().collect(), self.fonte_tit) };
        t.texto(&simbolo, f, RECT { left: x, top: y, right: x + tam, bottom: y + tam }, 1, 0xffffff, alfa);
    }

    /// Abrir: sobe deslizando + aparece; fechar: desce um pouco + some. (deslocamento, transparência)
    fn janela_animada(&self) -> (i32, u8) {
        let k = match self.fechando {
            Some(f) => 1.0 - suave(f.elapsed().as_secs_f32() / 0.12),
            None => suave(self.abriu.elapsed().as_secs_f32() / 0.22),
        };
        (((1.0 - k) * self.px(26.0) as f32) as i32 * if self.em_cima { -1 } else { 1 }, (k * 255.0) as u8)
    }

    /// Só mexe a janela (sem redesenhar nada dentro) — usado nos quadros de abrir/fechar.
    fn mover(&self) {
        let (d, a) = self.janela_animada();
        Tela::mover(self.hwnd, self.pos.0, self.pos.1 + d, a);
    }

    fn desenhar(&mut self) {
        let (larg, alt) = self.tam;
        let mut t = match self.tela.take() {
            Some(t) if t.w == larg && t.h == alt => t,
            _ => Tela::nova(larg, alt),
        };
        // a janela inteira desliza (o desenho de dentro fica parado = bem mais leve)
        let (desloc_janela, alfa) = self.janela_animada();
        let desloc = 0;
        let fundo = misturar(self.op.fundo, 0x202020, 0.55);
        let txt = self.op.texto;
        let txt2 = misturar(txt, fundo, 0.42);
        let hover_c = misturar(fundo, 0xffffff, 0.075);
        let raio = self.px(self.op.cantos_menu.clamp(0, 24) as f32) as f32;
        let opac = (self.op.opacidade.max(60) as f32 / 255.0).min(0.985);
        let (x0, y0, x1, y1) = (SOMBRA as f32, (SOMBRA + desloc) as f32, (larg - SOMBRA) as f32, (alt - SOMBRA + desloc) as f32);
        if self.base.is_empty() {
            for s in (1..=SOMBRA).rev() {
                let a = 0.11 * (1.0 - s as f32 / SOMBRA as f32).powi(2);
                t.caixa(x0 - s as f32 * 0.5, y0 - s as f32 * 0.2, x1 + s as f32 * 0.5, y1 + s as f32 * 0.8, raio + s as f32, 0, a);
            }
            t.caixa(x0, y0, x1, y1, raio, fundo, opac);
            self.base = t.pixels().to_vec();
        } else {
            t.copiar_de(&self.base);
        }
        self.areas.clear();
        let (bx0, by0, bx1, by1) = (SOMBRA, SOMBRA + desloc, larg - SOMBRA, alt - SOMBRA + desloc);
        let m = self.px(24.0);
        // caixa de pesquisa
        let bh = self.px(38.0);
        let caixa = RECT { left: bx0 + m, top: by0 + m, right: bx1 - m, bottom: by0 + m + bh };
        t.caixa(caixa.left as f32, caixa.top as f32, caixa.right as f32, caixa.bottom as f32, self.px(6.0) as f32, misturar(fundo, 0xffffff, 0.06), 1.0);
        t.contorno(caixa.left as f32, caixa.top as f32, caixa.right as f32, caixa.bottom as f32, self.px(6.0) as f32, 0xffffff, 0.06);
        t.caixa(caixa.left as f32 + self.px(6.0) as f32, caixa.bottom as f32 - 2.0, caixa.right as f32 - self.px(6.0) as f32, caixa.bottom as f32, 1.0, self.op.destaque, 1.0);
        t.texto("\u{E721}", self.glifos, RECT { left: caixa.left + self.px(10.0), top: caixa.top, right: caixa.left + self.px(34.0), bottom: caixa.bottom }, 0, txt2, 1.0);
        let tx = RECT { left: caixa.left + self.px(42.0), top: caixa.top, right: caixa.right - self.px(10.0), bottom: caixa.bottom };
        if self.busca.is_empty() {
            t.texto("Digite para pesquisar apps, configurações e na web", self.fonte_busca, tx, 0, txt2, 1.0);
        } else {
            let wtxt = t.texto(&self.busca, self.fonte_busca, tx, 0, txt, 1.0);
            if (self.cursor_t.elapsed().as_millis() / 530) % 2 == 0 {
                let cx = (tx.left + wtxt + 1) as f32;
                t.caixa(cx, caixa.top as f32 + self.px(10.0) as f32, cx + 1.0, caixa.bottom as f32 - self.px(10.0) as f32, 0.0, txt, 1.0);
            }
        }
        let rodape_h = self.px(62.0);
        let mut y = caixa.bottom + self.px(22.0);
        let fundo_lista = by1 - rodape_h;
        if self.busca.is_empty() {
            t.texto("Fixados", self.fonte_tit, RECT { left: bx0 + m + self.px(8.0), top: y, right: bx1, bottom: y + self.px(22.0) }, 0, txt, 1.0);
            y += self.px(32.0);
            let cols = self.op.colunas.clamp(3, 10);
            let cw = (bx1 - bx0 - 2 * m) / cols;
            let ch = self.px(84.0);
            let fix = self.fixados.clone();
            let linhas_fix = ((fix.len() as i32 + cols - 1) / cols).clamp(1, 3);
            for (i, a) in fix.iter().enumerate().take((linhas_fix * cols) as usize) {
                let cx = bx0 + m + (i as i32 % cols) * cw;
                let cy = y + (i as i32 / cols) * ch;
                let r = RECT { left: cx + self.px(2.0), top: cy, right: cx + cw - self.px(2.0), bottom: cy + ch - self.px(4.0) };
                let ent = 1.0;
                let sobe = 0;
                let hv = self.h(Alvo::Fixado(i));
                if hv > 0.01 {
                    t.caixa(r.left as f32, r.top as f32, r.right as f32, r.bottom as f32, self.px(6.0) as f32, hover_c, hv);
                }
                let tam = self.px(32.0);
                self.desenhar_icone_app(&mut t, &a.caminho, &a.nome, (r.left + r.right - tam) / 2, r.top + self.px(12.0) + sobe - (hv * self.px(2.0) as f32) as i32, tam, ent);
                t.texto(&a.nome, self.fonte_peq, RECT { left: r.left + self.px(4.0), top: r.top + self.px(50.0) + sobe, right: r.right - self.px(4.0), bottom: r.bottom }, 1, txt, ent);
                self.areas.push((Alvo::Fixado(i), r));
            }
            y += linhas_fix * ch + self.px(10.0);
            if !self.op.mostrar_todos {
                y = fundo_lista;
            } else {
                t.texto("Todos os apps", self.fonte_tit, RECT { left: bx0 + m + self.px(8.0), top: y, right: bx1, bottom: y + self.px(22.0) }, 0, txt, 1.0);
                y += self.px(30.0);
            }
        } else {
            t.texto("Melhor resultado e apps", self.fonte_tit, RECT { left: bx0 + m + self.px(8.0), top: y, right: bx1, bottom: y + self.px(22.0) }, 0, txt, 1.0);
            y += self.px(30.0);
        }
        // lista (todos os apps ou resultados), com rolagem suave
        if y < fundo_lista {
            let lh = self.px(40.0);
            let topo = y;
            let base_lista = fundo_lista - self.px(4.0);
            let mut lista = match self.lista_tela.take() {
                Some(l) if l.w == larg && l.h == base_lista - topo => l,
                _ => Tela::nova(larg, base_lista - topo),
            };
            lista.limpar();
            let total = self.resultados.len() as i32 + if self.busca.is_empty() || !self.op.pesquisa_web { 0 } else { 1 };
            self.max_rol = (total * lh - (base_lista - topo - self.px(8.0))).max(0) as f32;
            self.rolagem_alvo = self.rolagem_alvo.clamp(0.0, self.max_rol);
            self.rolagem = self.rolagem.clamp(0.0, self.max_rol);
            let rol = self.rolagem as i32;
            let primeiro = (rol / lh).max(0) as usize;
            let visiveis = ((base_lista - topo) / lh + 2) as usize;
            let res = self.resultados.clone();
            for (k, &idx) in res.iter().enumerate().skip(primeiro).take(visiveis) {
                let ly = k as i32 * lh - rol;
                let r = RECT { left: bx0 + m, top: ly, right: bx1 - m, bottom: ly + lh - self.px(2.0) };
                let selecionado = !self.busca.is_empty() && k == self.sel;
                let hv = self.h(Alvo::Lista(k)).max(if selecionado { 1.0 } else { 0.0 });
                if hv > 0.01 {
                    lista.caixa(r.left as f32, r.top as f32, r.right as f32, r.bottom as f32, self.px(6.0) as f32,
                                if selecionado { misturar(fundo, 0xffffff, 0.1) } else { hover_c }, hv);
                    if selecionado {
                        lista.caixa(r.left as f32, (r.top + self.px(10.0)) as f32, (r.left + self.px(3.0)) as f32, (r.bottom - self.px(10.0)) as f32, 1.5, self.op.destaque, 1.0);
                    }
                }
                let a = self.apps[idx].clone();
                let tam = self.px(24.0);
                self.desenhar_icone_app(&mut lista, &a.caminho, &a.nome, r.left + self.px(12.0) + (hv * self.px(2.0) as f32) as i32, (r.top + r.bottom - tam) / 2, tam, 1.0);
                lista.texto(&a.nome, self.fonte, RECT { left: r.left + self.px(48.0), top: r.top, right: r.right - self.px(8.0), bottom: r.bottom }, 0, txt, 1.0);
                self.areas.push((Alvo::Lista(k), RECT { top: r.top + topo, bottom: (r.bottom + topo).min(base_lista), ..r }));
            }
            if !self.busca.is_empty() && self.op.pesquisa_web {
                let k = self.resultados.len();
                let ly = k as i32 * lh - rol;
                let r = RECT { left: bx0 + m, top: ly, right: bx1 - m, bottom: ly + lh - self.px(2.0) };
                let hv = self.h(Alvo::Web).max(if self.sel == k { 1.0 } else { 0.0 });
                if hv > 0.01 {
                    lista.caixa(r.left as f32, r.top as f32, r.right as f32, r.bottom as f32, self.px(6.0) as f32, misturar(fundo, 0xffffff, 0.09), hv);
                }
                lista.texto("\u{E774}", self.glifos, RECT { left: r.left + self.px(14.0), top: r.top, right: r.left + self.px(40.0), bottom: r.bottom }, 0, txt, 1.0);
                lista.texto(&format!("Pesquisar na web: {}", self.busca), self.fonte, RECT { left: r.left + self.px(48.0), top: r.top, right: r.right - self.px(8.0), bottom: r.bottom }, 0, txt, 1.0);
                self.areas.push((Alvo::Web, RECT { top: r.top + topo, bottom: r.bottom + topo, ..r }));
            }
            // barrinha de rolagem fininha
            if self.max_rol > 0.0 {
                let alt_l = (base_lista - topo) as f32;
                let prop = alt_l / (alt_l + self.max_rol);
                let ph = (alt_l * prop).max(self.px(24.0) as f32);
                let py = (alt_l - ph) * (self.rolagem / self.max_rol);
                let bxr = (bx1 - self.px(10.0)) as f32;
                lista.caixa(bxr, py, bxr + self.px(3.0) as f32, py + ph, 1.5, txt2, 0.5);
            }
            // cola a lista com as bordas de cima/baixo esmaecendo (só as 10 linhas das pontas mudam; o resto é cópia direta)
            let lw = lista.w;
            let lhgt = lista.h;
            {
                let px = lista.pixels();
                let fade = 10.min(lhgt / 2);
                for yy in (0..fade).chain((lhgt - fade).max(fade)..lhgt) {
                    let f = (((yy as f32 + 0.5) / fade as f32).min((lhgt - yy) as f32 / fade as f32).clamp(0.0, 1.0) * 256.0) as u32;
                    for v in &mut px[(yy * lw) as usize..((yy + 1) * lw) as usize] {
                        let e = |s: u32| ((((*v >> s) & 0xff) * f) >> 8) << s;
                        *v = e(24) | e(16) | e(8) | e(0);
                    }
                }
            }
            t.imagem(lista.pixels(), lw, lhgt, 0, topo, 1.0);
            self.lista_tela = Some(lista);
        }
        // rodapé: usuário e energia
        let ry = by1 - rodape_h;
        t.caixa(bx0 as f32, ry as f32, bx1 as f32, by1 as f32, raio, 0x000000, 0.2);
        t.caixa(bx0 as f32, ry as f32, bx1 as f32, ry as f32 + raio, 0.0, fundo, opac);
        t.caixa(bx0 as f32, ry as f32, bx1 as f32, ry as f32 + raio, 0.0, 0x000000, 0.2);
        t.caixa(bx0 as f32 + 1.0, ry as f32, bx1 as f32 - 1.0, ry as f32 + 1.0, 0.0, misturar(fundo, 0xffffff, 0.1), 1.0);
        let ur = RECT { left: bx0 + m, top: ry + self.px(12.0), right: bx0 + m + self.px(220.0), bottom: by1 - self.px(12.0) };
        let hu = self.h(Alvo::Usuario);
        if hu > 0.01 {
            t.caixa(ur.left as f32, ur.top as f32, ur.right as f32, ur.bottom as f32, self.px(6.0) as f32, hover_c, hu);
        }
        let av = self.px(28.0) as f32;
        let ax = (ur.left + self.px(8.0)) as f32;
        let ay = (ur.top + ur.bottom) as f32 / 2.0 - av / 2.0;
        t.caixa(ax, ay, ax + av, ay + av, av / 2.0, misturar(self.op.destaque, 0x000000, 0.3), 1.0);
        let inicial: String = self.usuario.chars().next().unwrap_or('?').to_uppercase().collect();
        t.texto(&inicial, self.fonte_tit, RECT { left: ax as i32, top: ay as i32, right: (ax + av) as i32, bottom: (ay + av) as i32 }, 1, 0xffffff, 1.0);
        t.texto(&self.usuario.clone(), self.fonte, RECT { left: (ax + av) as i32 + self.px(10.0), top: ur.top, right: ur.right, bottom: ur.bottom }, 0, txt, 1.0);
        self.areas.push((Alvo::Usuario, ur));
        let er = RECT { left: bx1 - m - self.px(40.0), top: ry + self.px(12.0), right: bx1 - m, bottom: by1 - self.px(12.0) };
        let he = self.h(Alvo::Energia);
        if he > 0.01 {
            t.caixa(er.left as f32, er.top as f32, er.right as f32, er.bottom as f32, self.px(6.0) as f32, hover_c, he);
        }
        t.texto("\u{E7E8}", self.glifos, er, 1, txt, 1.0);
        self.areas.push((Alvo::Energia, er));
        t.contorno(x0, y0, x1, y1, raio, misturar(fundo, 0xffffff, 0.12), 1.0);
        self.vidro.painel(self.hwnd, self.pos.0 + SOMBRA, self.pos.1 + desloc_janela + SOMBRA, self.tam.0 - 2 * SOMBRA,
                          self.tam.1 - 2 * SOMBRA, raio as i32);
        t.mostrar(self.hwnd, self.pos.0, self.pos.1 + desloc_janela, alfa);
        self.tela = Some(t);
    }

    fn alvo_em(&self, x: i32, y: i32) -> Option<Alvo> {
        self.areas.iter().rev().find(|(_, r)| x >= r.left && x < r.right && y >= r.top && y < r.bottom).map(|(a, _)| *a)
    }

    fn caminho_de(&self, alvo: Alvo) -> Option<(String, String)> {
        match alvo {
            Alvo::Fixado(i) => self.fixados.get(i).map(|a| (a.nome.clone(), a.caminho.clone())),
            Alvo::Lista(k) => self.resultados.get(k).map(|&i| (self.apps[i].nome.clone(), self.apps[i].caminho.clone())),
            _ => None,
        }
    }

    /// Um passo de animação; devolve true enquanto algo se mexe.
    fn passo(&mut self) -> (bool, bool) {
        let dt = self.ultimo_quadro.elapsed().as_secs_f32().clamp(0.001, 0.05);
        self.ultimo_quadro = Instant::now();
        let k = |base: f32| 1.0 - (1.0 - base).powf(dt / 0.0156);
        let janela = self.fechando.is_some() || self.abriu.elapsed().as_secs_f32() < 0.25;
        let mut falta = false;
        if (self.rolagem_alvo - self.rolagem).abs() > 0.5 {
            self.rolagem += (self.rolagem_alvo - self.rolagem) * k(0.28);
            falta = true;
        } else if self.rolagem != self.rolagem_alvo {
            self.rolagem = self.rolagem_alvo;
            falta = true;
        }
        let todos: Vec<Alvo> = self.areas.iter().map(|(a, _)| *a).collect();
        for a in todos {
            if !self.anim.iter().any(|(x, _)| *x == a) {
                self.anim.push((a, 0.0));
            }
        }
        let hover = self.hover;
        for (a, v) in self.anim.iter_mut() {
            let alvo = if hover == Some(*a) { 1.0 } else { 0.0 };
            if (alvo - *v).abs() > 0.02 {
                *v += (alvo - *v) * k(0.3);
                falta = true;
            } else if *v != alvo {
                *v = alvo;
                falta = true;
            }
        }
        (falta, janela)
    }
}

fn pesquisar_web(q: &str) {
    let codificado: String = q.bytes().map(|b| match b {
        b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => (b as char).to_string(),
        b' ' => "+".into(),
        _ => format!("%{b:02X}"),
    }).collect();
    abrir(&format!("https://www.google.com/search?q={codificado}"));
}

fn energia(hwnd: HWND) {
    use crate::contexto::Item as I;
    let itens = vec![I::novo(1, "Bloquear", "\u{E72E}"), I::novo(2, "Suspender", "\u{E708}"), I::separador(),
                     I::novo(3, "Reiniciar", "\u{E777}"), I::novo(4, "Desligar", "\u{E7E8}")];
    let r = crate::mostrar_menu(hwnd, itens);
    if r != 0 {
        fechar();
    }
    let rodar = |prog: &str, args: &str| unsafe {
        let p = w(prog);
        let a = w(args);
        ShellExecuteW(0, w("open").as_ptr(), p.as_ptr(), a.as_ptr(), std::ptr::null(), SW_HIDE);
    };
    match r {
        1 => unsafe { windows_sys::Win32::System::Shutdown::LockWorkStation(); },
        2 => rodar("rundll32.exe", "powrprof.dll,SetSuspendState 0,1,0"),
        3 => rodar("shutdown.exe", "/r /t 0"),
        4 => rodar("shutdown.exe", "/s /t 0"),
        _ => {}
    }
}

fn abrir_item(hwnd: HWND, alvo: Alvo) {
    let dados = com(|m| (m.caminho_de(alvo), m.busca.clone())).unwrap_or((None, String::new()));
    match alvo {
        Alvo::Web => {
            fechar_animado(hwnd);
            pesquisar_web(&dados.1);
        }
        Alvo::Energia => energia(hwnd),
        Alvo::Usuario => {
            fechar_animado(hwnd);
            abrir("ms-settings:yourinfo");
        }
        _ => {
            if let Some((_, caminho)) = dados.0 {
                fechar_animado(hwnd);
                abrir(&caminho);
            }
        }
    }
}

fn salvar_fixados() {
    let lista = com(|m| m.fixados.iter().map(|a| a.caminho.clone()).collect::<Vec<_>>()).unwrap_or_default();
    crate::com_app(|a| {
        a.cfg.menu_fixados = lista;
        a.salvar_config();
    });
}

fn fixar_na_barra(caminho: &str) {
    crate::com_app(|a| {
        if !a.cfg.fixados.iter().any(|f| f.eq_ignore_ascii_case(caminho)) {
            a.cfg.fixados.push(caminho.to_string());
            a.salvar_config();
            a.montar();
            a.renderizar();
        }
    });
}

fn menu_contexto(hwnd: HWND, alvo: Alvo) {
    use crate::contexto::Item as I;
    let Some((_nome, caminho)) = com(|m| m.caminho_de(alvo)).flatten() else { return };
    let fixado = matches!(alvo, Alvo::Fixado(_)) || com(|m| m.fixados.iter().any(|f| f.caminho.eq_ignore_ascii_case(&caminho))).unwrap_or(false);
    let mut itens = vec![I::novo(4, "Abrir", "\u{E8A7}"), I::separador(),
                         I::novo(1, if fixado { "Desafixar do Iniciar" } else { "Fixar no Iniciar" }, if fixado { "\u{E77A}" } else { "\u{E718}" }),
                         I::novo(2, "Fixar na barra de tarefas", "\u{E718}")];
    if let Alvo::Fixado(i) = alvo {
        itens.push(I::novo(5, "Mover para o começo", "\u{E70E}").perigoso_se(i == 0));
    }
    if !caminho.starts_with("shell:") && !caminho.starts_with("ms-") {
        itens.push(I::separador());
        itens.push(I::novo(3, "Abrir o local do arquivo", "\u{E838}"));
    }
    let escolha = crate::mostrar_menu(hwnd, itens);
    if aberto() {
        unsafe { SetForegroundWindow(hwnd) }; // o Iniciar volta a ter o foco (clicar fora fecha de novo)
    }
    match escolha {
        4 => abrir_item(hwnd, alvo),
        1 => {
            com(|m| {
                if fixado {
                    m.fixados.retain(|f| !f.caminho.eq_ignore_ascii_case(&caminho));
                } else if let Some(a) = m.apps.iter().find(|a| a.caminho.eq_ignore_ascii_case(&caminho)) {
                    m.fixados.push(a.clone());
                }
            });
            salvar_fixados();
            com(|m| m.desenhar());
        }
        2 => fixar_na_barra(&caminho),
        5 => {
            if let Alvo::Fixado(i) = alvo {
                com(|m| {
                    let a = m.fixados.remove(i);
                    m.fixados.insert(0, a);
                });
                salvar_fixados();
                com(|m| m.desenhar());
            }
        }
        3 => {
            let arg = w(&format!("/select,\"{caminho}\""));
            unsafe { ShellExecuteW(0, w("open").as_ptr(), w("explorer.exe").as_ptr(), arg.as_ptr(), std::ptr::null(), SW_SHOWNORMAL) };
            fechar_animado(hwnd);
        }
        _ => {}
    }
}

trait Desliga {
    fn perigoso_se(self, nao: bool) -> Self;
}

impl Desliga for crate::contexto::Item {
    fn perigoso_se(mut self, nao: bool) -> Self {
        if nao {
            self.ativo = false;
        }
        self
    }
}

fn animar(hwnd: HWND) {
    let novo = com(|m| {
        let n = !m.animando;
        if n {
            m.animando = true;
            m.ultimo_quadro = Instant::now();
        }
        n
    }).unwrap_or(false);
    if novo {
        tela::quadros_ligar(hwnd); // só liga quando começa (antes cada movimento do mouse "zerava" o relógio)
    }
}

fn parar_animacao(hwnd: HWND) {
    let parou = com(|m| std::mem::replace(&mut m.animando, false)).unwrap_or(false);
    let _ = parou;
    tela::quadros_desligar(hwnd);
}

/// Se algo der errado aqui dentro, o erro é anotado e a barra continua viva (não fecha sozinha).
unsafe extern "system" fn proc_menu(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| proc_menu_dentro(hwnd, msg, wp, lp))) {
        Ok(r) => r,
        Err(_) => DefWindowProcW(hwnd, msg, wp, lp),
    }
}

unsafe fn proc_menu_dentro(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if msg == tela::WM_QUADRO {
        tela::quadro_recebido(hwnd);
        return proc_menu_dentro(hwnd, WM_TIMER, T_ANIM, 0);
    }
    let xy = || ((lp & 0xffff) as i16 as i32, ((lp >> 16) & 0xffff) as i16 as i32);
    match msg {
        WM_TIMER if wp == T_ANIM => {
            // fechando: quando terminar a animação, destrói
            let acabou = com(|m| m.fechando.map(|f| f.elapsed().as_secs_f32() > 0.13).unwrap_or(false)).unwrap_or(false);
            if acabou {
                DestroyWindow(hwnd);
                return 0;
            }
            let seguir = com(|m| {
                let (conteudo, janela) = m.passo();
                if conteudo {
                    m.desenhar();
                } else if janela {
                    m.mover(); // só abrindo/fechando: não precisa redesenhar nada
                }
                conteudo || janela
            }).unwrap_or(false);
            if !seguir {
                parar_animacao(hwnd);
            }
            0
        }
        WM_TIMER if wp == 2 => {
            if com(|m| !m.busca.is_empty()).unwrap_or(false) {
                com(|m| m.desenhar());
            }
            0
        }
        WM_MOUSEMOVE => {
            let (x, y) = xy();
            // arrastando um app: o "fantasma" segue o mouse
            let arr = com(|m| m.arrasto).flatten();
            if let Some((alvo, x0, y0, f)) = arr {
                if f == 0 && ((x - x0).abs() > 6 || (y - y0).abs() > 6) {
                    let dados = com(|m| {
                        let c = m.caminho_de(alvo).map(|x| x.1).unwrap_or_default();
                        let tam = m.px(32.0);
                        let ic = m.icone(&c, tam);
                        (tela::icone(ic, tam), tam, m.esc)
                    });
                    if let Some((Some(img), tam, esc)) = dados {
                        let fh = tela::fantasma(&img, tam, esc);
                        com(|m| m.arrasto = Some((alvo, x0, y0, fh)));
                    }
                } else if f != 0 {
                    tela::mover_fantasma(f);
                }
                return 0;
            }
            com(|m| {
                let n = m.alvo_em(x, y);
                if n != m.hover {
                    m.hover = n;
                    let mut t = TRACKMOUSEEVENT { cbSize: std::mem::size_of::<TRACKMOUSEEVENT>() as u32, dwFlags: TME_LEAVE, hwndTrack: hwnd, dwHoverTime: 0 };
                    TrackMouseEvent(&mut t);
                }
            });
            animar(hwnd);
            0
        }
        0x02A3 => {
            com(|m| m.hover = None);
            animar(hwnd);
            0
        }
        WM_LBUTTONDOWN => {
            let (x, y) = xy();
            if let Some(a) = com(|m| m.alvo_em(x, y)).flatten() {
                if matches!(a, Alvo::Fixado(_) | Alvo::Lista(_)) {
                    com(|m| m.arrasto = Some((a, x, y, 0)));
                    SetCapture(hwnd);
                }
            }
            0
        }
        WM_LBUTTONUP => {
            let (x, y) = xy();
            let arr = com(|m| m.arrasto.take()).flatten();
            ReleaseCapture();
            if let Some((alvo, _, _, f)) = arr {
                if f != 0 {
                    // soltou um app arrastado: em cima da barra = fixa na barra
                    DestroyWindow(f);
                    let mut p = POINT { x: 0, y: 0 };
                    GetCursorPos(&mut p);
                    let barra = crate::com_app(|a| (a.rect_tela(), a.px(12))).unwrap_or((RECT { left: 0, top: 0, right: 0, bottom: 0 }, 0));
                    let (r, folga) = barra;
                    if p.x >= r.left && p.x < r.right && p.y >= r.top - folga && p.y < r.bottom + folga {
                        if let Some((_, c)) = com(|m| m.caminho_de(alvo)).flatten() {
                            fixar_na_barra(&c);
                        }
                    }
                    return 0;
                }
            }
            if let Some(a) = com(|m| m.alvo_em(x, y)).flatten() {
                abrir_item(hwnd, a);
            }
            0
        }
        WM_RBUTTONUP => {
            let (x, y) = xy();
            if let Some(a) = com(|m| m.alvo_em(x, y)).flatten() {
                menu_contexto(hwnd, a);
            }
            0
        }
        WM_MOUSEWHEEL => {
            let delta = ((wp >> 16) & 0xffff) as i16 as i32;
            com(|m| m.rolagem_alvo = (m.rolagem_alvo - delta as f32 * m.px(40.0) as f32 / 120.0 * 2.5).clamp(0.0, m.max_rol));
            animar(hwnd);
            0
        }
        WM_CHAR => {
            let c = char::from_u32(wp as u32).unwrap_or('\0');
            if !c.is_control() {
                com(|m| {
                    m.busca.push(c);
                    m.filtrar();
                    m.cursor_t = Instant::now();
                    m.desenhar();
                });
            }
            0
        }
        WM_KEYDOWN => {
            let vk = wp as u16;
            match vk {
                VK_ESCAPE => {
                    let limpou = com(|m| {
                        if m.busca.is_empty() {
                            false
                        } else {
                            m.busca.clear();
                            m.filtrar();
                            m.desenhar();
                            true
                        }
                    }).unwrap_or(false);
                    if !limpou {
                        fechar_animado(hwnd);
                    }
                }
                VK_BACK => {
                    com(|m| {
                        m.busca.pop();
                        m.filtrar();
                        m.cursor_t = Instant::now();
                        m.desenhar();
                    });
                }
                VK_DOWN | VK_UP => {
                    com(|m| {
                        let total = m.resultados.len() + if m.busca.is_empty() || !m.op.pesquisa_web { 0 } else { 1 };
                        if total > 0 {
                            m.sel = if vk == VK_DOWN { (m.sel + 1).min(total - 1) } else { m.sel.saturating_sub(1) };
                            let lh = m.px(40.0) as f32;
                            let y = m.sel as f32 * lh;
                            let vis = m.px(360.0) as f32;
                            if y < m.rolagem_alvo {
                                m.rolagem_alvo = y;
                            } else if y + lh > m.rolagem_alvo + vis {
                                m.rolagem_alvo = y + lh - vis;
                            }
                        }
                    });
                    animar(hwnd);
                }
                VK_RETURN => {
                    let alvo = com(|m| {
                        if m.busca.is_empty() {
                            None
                        } else if m.sel < m.resultados.len() {
                            Some(Alvo::Lista(m.sel))
                        } else if !m.op.pesquisa_web {
                            None
                        } else {
                            Some(Alvo::Web)
                        }
                    }).flatten();
                    if let Some(a) = alvo {
                        abrir_item(hwnd, a);
                    }
                }
                _ => {}
            }
            0
        }
        WM_ACTIVATE => {
            // perdeu o foco para o nosso próprio menu do botão direito: continua aberto
            let para_menu = {
                let mut b = [0u16; 32];
                let n = GetClassNameW(lp as HWND, b.as_mut_ptr(), 32);
                String::from_utf16_lossy(&b[..n.max(0) as usize]) == "OrionContexto"
            };
            if (wp & 0xffff) == 0 && !para_menu && com(|m| m.arrasto.is_none()).unwrap_or(true) {
                fechar_animado(hwnd);
            }
            if (wp & 0xffff) != 0 {
                SetFocus(hwnd);
            }
            0
        }
        WM_DESTROY => {
            parar_animacao(hwnd);
            MENU.with(|c| {
                let Ok(mut g) = c.try_borrow_mut() else { return };
                if let Some(m) = g.take() {
                    for f in [m.fonte, m.fonte_peq, m.fonte_tit, m.fonte_busca, m.glifos] {
                        DeleteObject(f);
                    }
                    let _ = m.icones; // os ícones ficam guardados para a próxima vez
                    if let Some((_, _, _, f)) = m.arrasto {
                        if f != 0 {
                            DestroyWindow(f);
                        }
                    }
                }
            });
            FECHOU.with(|f| *f.borrow_mut() = Some(Instant::now()));
            0
        }
        _ => DefWindowProcW(hwnd, msg, wp, lp),
    }
}
