//! Appbar: esconder/devolver a barra do Windows, reservar espaço na tela, posicionar.
use super::*;

// ---------------------------------------------------------------- barra do Windows (esconder/devolver)
pub(crate) fn barras_windows() -> Vec<HWND> {
    let mut v = vec![];
    unsafe {
        let eu = GetCurrentProcessId();
        // a barra de cima do estilo Dock também tem uma "Shell_TrayWnd" (a bandeja falsa): essa não é do Windows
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

pub(crate) fn estado_appbar_windows(novo: Option<usize>) -> usize {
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
    pub(crate) fn esconder_windows(&mut self) {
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

    pub(crate) fn devolver_windows(&mut self) {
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
}

impl App {
    pub(crate) fn posicionar(&mut self) {
        unsafe {
            let sw = GetSystemMetrics(SM_CXSCREEN);
            let sh = GetSystemMetrics(SM_CYSCREEN);
            let h = self.altura();
            let m = if self.cfg.flutuante { self.px(self.cfg.margem.clamp(0, 40)) } else { 0 };
            let dock = self.dock();
            // dock: faixa transparente em cima, para os ícones crescerem embaixo do mouse
            // (mais um espaço para o nome do app aparecer acima do ícone)
            self.extra = if dock && self.cfg.mac_ampliar {
                (self.px(self.cfg.tamanho_icone.clamp(16, 48)) as f32 * (self.cfg.mac_ampliacao.clamp(1.0, 2.2) - 1.0)).ceil() as i32 + self.px(4)
            } else {
                0
            } + if dock { self.px(34) } else { 0 };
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
}

pub(crate) fn area_de_trabalho(perto: HWND) -> (i32, i32, i32, i32) {
    unsafe {
        let mon = MonitorFromWindow(perto, MONITOR_DEFAULTTOPRIMARY);
        let mut mi: MONITORINFO = std::mem::zeroed();
        mi.cbSize = std::mem::size_of::<MONITORINFO>() as u32;
        GetMonitorInfoW(mon, &mut mi);
        let w = mi.rcWork;
        (w.left, w.top, w.right, w.bottom)
    }
}
