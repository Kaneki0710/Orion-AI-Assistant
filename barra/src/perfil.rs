//! Perfil do usuário do Windows (foto e nome) e o menu do perfil da barra de cima do estilo Dock.
use crate::tela;
use std::cell::RefCell;
use std::rc::Rc;

thread_local! {
    // foto redonda já pronta por tamanho (lê o arquivo uma vez só)
    static FOTOS: RefCell<Vec<(i32, Option<Rc<Vec<u32>>>)>> = const { RefCell::new(Vec::new()) };
}

/// Nome de quem está usando o Windows (o nome de exibição; sem ele, o nome de login).
pub fn nome() -> String {
    use windows_sys::Win32::Security::Authentication::Identity::{GetUserNameExW, NameDisplay};
    let mut buf = [0u16; 256];
    let mut n = buf.len() as u32;
    let ok = unsafe { GetUserNameExW(NameDisplay, buf.as_mut_ptr(), &mut n) } != 0;
    let s = if ok { String::from_utf16_lossy(&buf[..n as usize]) } else { String::new() };
    if s.trim().is_empty() { std::env::var("USERNAME").unwrap_or_else(|_| "Usuário".into()) } else { s }
}

/// Há quanto tempo o PC está ligado ("ligado há 3 h 12 min").
pub fn ligado_ha() -> String {
    let min = unsafe { windows_sys::Win32::System::SystemInformation::GetTickCount64() } / 60_000;
    let (d, h, m) = (min / 1440, (min / 60) % 24, min % 60);
    if d > 0 { format!("ligado há {d} d {h} h") } else if h > 0 { format!("ligado há {h} h {m} min") } else { format!("ligado há {m} min") }
}

/// Caminho da foto da conta (o Windows guarda no registro, por SID).
fn caminho_foto() -> Option<String> {
    use windows_sys::Win32::System::Registry::*;
    let sid = sid_atual()?;
    let chave = crate::w(&format!("SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\AccountPicture\\Users\\{sid}"));
    for valor in ["Image192", "Image240", "Image96", "Image448"] {
        let v = crate::w(valor);
        let mut buf = [0u16; 520];
        let mut tam = (buf.len() * 2) as u32;
        let r = unsafe { RegGetValueW(HKEY_LOCAL_MACHINE, chave.as_ptr(), v.as_ptr(), RRF_RT_REG_SZ, std::ptr::null_mut(), buf.as_mut_ptr().cast(), &mut tam) };
        if r == 0 {
            let s = String::from_utf16_lossy(&buf[..(tam as usize / 2).saturating_sub(1)]);
            if std::path::Path::new(&s).exists() {
                return Some(s);
            }
        }
    }
    let padrao = "C:\\ProgramData\\Microsoft\\User Account Pictures\\user-192.png";
    std::path::Path::new(padrao).exists().then(|| padrao.into())
}

fn sid_atual() -> Option<String> {
    use windows_sys::Win32::Foundation::{CloseHandle, LocalFree};
    use windows_sys::Win32::Security::Authorization::ConvertSidToStringSidW;
    use windows_sys::Win32::Security::{GetTokenInformation, TokenUser, TOKEN_QUERY, TOKEN_USER};
    use windows_sys::Win32::System::Threading::{GetCurrentProcess, OpenProcessToken};
    unsafe {
        let mut tok = 0;
        if OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &mut tok) == 0 {
            return None;
        }
        let mut buf = [0u8; 256];
        let mut n = 0u32;
        let ok = GetTokenInformation(tok, TokenUser, buf.as_mut_ptr().cast(), buf.len() as u32, &mut n) != 0;
        CloseHandle(tok);
        if !ok {
            return None;
        }
        let tu = &*(buf.as_ptr() as *const TOKEN_USER);
        let mut p: *mut u16 = std::ptr::null_mut();
        if ConvertSidToStringSidW(tu.User.Sid, &mut p) == 0 || p.is_null() {
            return None;
        }
        let mut len = 0;
        while *p.add(len) != 0 {
            len += 1;
        }
        let s = String::from_utf16_lossy(std::slice::from_raw_parts(p, len));
        LocalFree(p as _);
        Some(s)
    }
}

/// Lê a imagem pelo próprio Windows (qualquer formato que o Explorer mostra) no tamanho pedido.
fn ler_imagem(caminho: &str, tam: i32) -> Option<Vec<u32>> {
    use windows::core::HSTRING;
    use windows::Win32::Foundation::SIZE;
    use windows::Win32::Graphics::Gdi::{DeleteObject, GetDIBits, GetDC, ReleaseDC, BITMAPINFO, BITMAPINFOHEADER, DIB_RGB_COLORS};
    use windows::Win32::UI::Shell::{IShellItemImageFactory, SHCreateItemFromParsingName, SIIGBF_BIGGERSIZEOK, SIIGBF_RESIZETOFIT};
    unsafe {
        let _ = windows::Win32::System::Com::CoInitializeEx(None, windows::Win32::System::Com::COINIT_APARTMENTTHREADED);
        let f: IShellItemImageFactory = SHCreateItemFromParsingName(&HSTRING::from(caminho), None).ok()?;
        let hb = f.GetImage(SIZE { cx: tam, cy: tam }, SIIGBF_RESIZETOFIT | SIIGBF_BIGGERSIZEOK).ok()?;
        let mut bi: BITMAPINFO = std::mem::zeroed();
        bi.bmiHeader = BITMAPINFOHEADER { biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32, biWidth: tam, biHeight: -tam,
                                          biPlanes: 1, biBitCount: 32, ..std::mem::zeroed() };
        let mut px = vec![0u32; (tam * tam) as usize];
        let dc = GetDC(None);
        let n = GetDIBits(dc, hb, 0, tam as u32, Some(px.as_mut_ptr().cast()), &mut bi, DIB_RGB_COLORS);
        ReleaseDC(None, dc);
        let _ = DeleteObject(hb);
        (n > 0).then_some(px)
    }
}

/// Foto da conta, redonda (borda lisa) e pré-multiplicada, pronta para `Tela::imagem`.
pub fn foto(tam: i32) -> Option<Rc<Vec<u32>>> {
    if tam <= 0 {
        return None;
    }
    if let Some(v) = FOTOS.with(|f| f.borrow().iter().find(|(t, _)| *t == tam).map(|(_, v)| v.clone())) {
        return v;
    }
    let v = caminho_foto().and_then(|c| ler_imagem(&c, tam)).map(|mut px| {
        let tem_alfa = px.iter().any(|p| p >> 24 != 0);
        let r = tam as f32 / 2.0;
        for y in 0..tam {
            for x in 0..tam {
                let d = ((x as f32 + 0.5 - r).powi(2) + (y as f32 + 0.5 - r).powi(2)).sqrt();
                let k = (r - d + 0.5).clamp(0.0, 1.0);
                let p = &mut px[(y * tam + x) as usize];
                let a = if tem_alfa { (*p >> 24) as f32 / 255.0 } else { 1.0 };
                let (b, g, rr) = ((*p & 0xff) as f32, ((*p >> 8) & 0xff) as f32, ((*p >> 16) & 0xff) as f32);
                // sem alfa na imagem: as cores ainda não estão multiplicadas
                let m = if tem_alfa { k } else { k * a };
                let s = |c: f32| (c * m).round().min(255.0) as u32;
                *p = (((a * k * 255.0).round() as u32) << 24) | (s(rr) << 16) | (s(g) << 8) | s(b);
            }
        }
        Rc::new(px)
    });
    FOTOS.with(|f| f.borrow_mut().push((tam, v.clone())));
    v
}

/// Desenha a foto (ou um círculo com a inicial, se não tiver foto) centrada em (cx, cy).
pub fn desenhar(t: &mut tela::Tela, cx: f32, cy: f32, tam: i32, fundo: u32, texto: u32, destaque: u32, fonte: windows_sys::Win32::Graphics::Gdi::HFONT) {
    let (x, y) = ((cx - tam as f32 / 2.0).round() as i32, (cy - tam as f32 / 2.0).round() as i32);
    match foto(tam) {
        Some(img) => t.imagem(&img, tam, tam, x, y, 1.0),
        None => {
            let r = tam as f32 / 2.0;
            t.caixa(cx - r, cy - r, cx + r, cy + r, r, crate::misturar(fundo, destaque, 0.55), 1.0);
            let ini: String = nome().chars().next().map(|c| c.to_uppercase().collect()).unwrap_or_default();
            let rc = windows_sys::Win32::Foundation::RECT { left: x, top: y, right: x + tam, bottom: y + tam };
            t.texto(&ini, fonte, rc, 1, texto, 1.0);
        }
    }
}
