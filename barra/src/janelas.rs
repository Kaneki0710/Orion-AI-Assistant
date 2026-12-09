//! Janelas abertas: quais aparecem na barra, ícones, nomes dos programas.
use super::*;

pub(crate) fn texto_janela(hwnd: HWND) -> String {
    let mut buf = [0u16; 256];
    let n = unsafe { GetWindowTextW(hwnd, buf.as_mut_ptr(), 256) };
    String::from_utf16_lossy(&buf[..n.max(0) as usize])
}

pub(crate) fn classe_janela(hwnd: HWND) -> String {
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
pub(crate) fn aparece_na_barra(hwnd: HWND, propria: HWND) -> bool {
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
        // "ferramenta" que não pega o foco é janela de apoio, mesmo marcada para a barra
        // (o Raycast faz isso: a barra do Windows esconde, então aqui também)
        if ex & WS_EX_NOACTIVATE != 0 && ex & WS_EX_TOOLWINDOW != 0 {
            return false;
        }
        if IsIconic(hwnd) == 0 {
            let mut r: RECT = std::mem::zeroed();
            GetWindowRect(hwnd, &mut r);
            // minúscula (poucos pixels) = janela escondida de app em segundo plano
            if r.right - r.left < 8 || r.bottom - r.top < 8 || MonitorFromRect(&r, MONITOR_DEFAULTTONULL) == 0 {
                return false;
            }
        }
        let classe = classe_janela(hwnd);
        !matches!(classe.as_str(), "Progman" | "WorkerW" | "Shell_TrayWnd" | "Shell_SecondaryTrayWnd")
    }
}

pub(crate) unsafe extern "system" fn enum_cb(hwnd: HWND, lp: LPARAM) -> BOOL {
    let lista = &mut *(lp as *mut Vec<HWND>);
    lista.push(hwnd);
    1
}

pub(crate) fn listar_janelas(propria: HWND) -> Vec<Janela> {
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

pub(crate) fn icone_da_janela(hwnd: HWND) -> HICON {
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

pub(crate) fn tamanho_icone(h: HICON) -> i32 {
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

pub(crate) fn icone_do_exe(caminho: &str) -> HICON {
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
pub(crate) fn descricao_do_exe(caminho: &str) -> Option<String> {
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

pub(crate) fn nome_do_exe(caminho: &str) -> String {
    let base = caminho.rsplit(['\\', '/']).next().unwrap_or(caminho);
    let base = base.strip_suffix(".exe").or_else(|| base.strip_suffix(".lnk")).unwrap_or(base);
    let mut c = base.chars();
    match c.next() {
        Some(p) => p.to_uppercase().collect::<String>() + c.as_str(),
        None => String::new(),
    }
}


impl App {
    pub(crate) fn icone(&mut self, hwnd: HWND, exe: &str) -> HICON {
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

    pub(crate) fn icone_exe(&mut self, caminho: &str) -> HICON {
        let k = caminho.to_lowercase();
        if let Some(&i) = self.icones_exe.get(&k) {
            return i;
        }
        let ic = icone_do_exe(caminho);
        self.icones_exe.insert(k, ic);
        ic
    }

    pub(crate) fn atualizar_janelas(&mut self) -> bool {
        let mut novas = listar_janelas(self.hwnd);
        novas.retain(|j| self.janela_e_daqui(j.hwnd));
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
        // abriu um app novo com o dock escondido: o dock aparece deslizando e some de novo daqui a pouco
        let abriu = !self.janelas.is_empty() && novas.iter().any(|j| !self.janelas.iter().any(|v| v.hwnd == j.hwnd));
        if abriu && self.dock() && self.cfg.dock_ocultar && !self.dock_mostrar {
            self.dock_mostrar = true;
            self.pedir_animacao();
            if self.mouse_x.is_none() {
                unsafe { SetTimer(self.hwnd, T_OCULTAR, 2500, None) };
            }
        }
        self.icones.retain(|k, _| vivas.contains(k));
        self.janelas = novas;
        mudou
    }

}
