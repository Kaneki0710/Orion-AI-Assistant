//! Coisas do Explorer: a lista de TODOS os apps (igual ao "Todos os apps" do Windows, inclusive os da
//! Microsoft Store, como WhatsApp e Calculadora) e o ícone de verdade de qualquer coisa, no tamanho certo.

use windows::core::{Interface, PCWSTR};
use windows::Win32::Foundation::SIZE;
use windows::Win32::System::Com::CoTaskMemFree;
use windows::Win32::UI::Shell::*;

fn w(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

/// (nome, caminho para abrir) de todos os apps do Windows.
pub fn todos_os_apps() -> Vec<(String, String)> {
    let mut v = vec![];
    unsafe {
        let pasta = w("shell:AppsFolder");
        let Ok(raiz) = SHCreateItemFromParsingName::<_, _, IShellItem>(PCWSTR(pasta.as_ptr()), None) else { return v };
        let Ok(en) = raiz.BindToHandler::<_, IEnumShellItems>(None, &BHID_EnumItems) else { return v };
        loop {
            let mut itens: [Option<IShellItem>; 16] = Default::default();
            let mut n = 0u32;
            if en.Next(&mut itens, Some(&mut n)).is_err() || n == 0 {
                break;
            }
            for it in itens.iter().take(n as usize).flatten() {
                let (Ok(nome), Ok(id)) = (it.GetDisplayName(SIGDN_NORMALDISPLAY), it.GetDisplayName(SIGDN_PARENTRELATIVEPARSING)) else { continue };
                let (ns, is) = (nome.to_string().unwrap_or_default(), id.to_string().unwrap_or_default());
                CoTaskMemFree(Some(nome.0 as _));
                CoTaskMemFree(Some(id.0 as _));
                if ns.is_empty() || is.starts_with("http") {
                    continue;
                }
                v.push((ns, format!("shell:AppsFolder\\{is}")));
            }
        }
    }
    v
}

/// Ícone de verdade (arquivo, atalho ou app da Store) já no tamanho pedido, liso. 0 se não achar.
pub fn icone(caminho: &str, tam: i32) -> isize {
    use windows_sys::Win32::Graphics::Gdi::*;
    use windows_sys::Win32::UI::WindowsAndMessaging::{CreateIconIndirect, ICONINFO};
    unsafe {
        let p = w(caminho);
        let Ok(it) = SHCreateItemFromParsingName::<_, _, IShellItem>(PCWSTR(p.as_ptr()), None) else { return 0 };
        let Ok(f) = it.cast::<IShellItemImageFactory>() else { return 0 };
        let Ok(hb) = f.GetImage(SIZE { cx: tam, cy: tam }, SIIGBF_ICONONLY | SIIGBF_BIGGERSIZEOK) else { return 0 };
        let hb = hb.0 as isize;
        let mut bm: BITMAP = std::mem::zeroed();
        GetObjectW(hb, std::mem::size_of::<BITMAP>() as i32, &mut bm as *mut _ as *mut _);
        let (bw, bh) = (bm.bmWidth.max(1), bm.bmHeight.abs().max(1));
        let mut bi: BITMAPINFO = std::mem::zeroed();
        bi.bmiHeader.biSize = std::mem::size_of::<BITMAPINFOHEADER>() as u32;
        bi.bmiHeader.biWidth = bw;
        bi.bmiHeader.biHeight = -bh;
        bi.bmiHeader.biPlanes = 1;
        bi.bmiHeader.biBitCount = 32;
        let mut px = vec![0u32; (bw * bh) as usize];
        let dc = GetDC(0);
        GetDIBits(dc, hb, 0, bh as u32, px.as_mut_ptr() as *mut _, &mut bi, DIB_RGB_COLORS);
        DeleteObject(hb);
        // o ícone do Windows quer a cor "normal" (não pré-multiplicada); sem alfa nenhum = tudo opaco
        let tem_alfa = px.iter().any(|v| v >> 24 != 0);
        let pre = tem_alfa && px.iter().all(|v| {
            let a = v >> 24;
            ((v >> 16) & 0xff) <= a && ((v >> 8) & 0xff) <= a && (v & 0xff) <= a
        });
        for v in px.iter_mut() {
            let a = if tem_alfa { *v >> 24 } else { 255 };
            if pre && a > 0 && a < 255 {
                let d = |s: u32| ((((*v >> s) & 0xff) * 255 / a).min(255)) << s;
                *v = (a << 24) | d(16) | d(8) | d(0);
            } else {
                *v = (a << 24) | (*v & 0xffffff);
            }
        }
        let mut bits: *mut std::ffi::c_void = std::ptr::null_mut();
        let cor = CreateDIBSection(dc, &bi, DIB_RGB_COLORS, &mut bits, 0, 0);
        ReleaseDC(0, dc);
        if cor == 0 || bits.is_null() {
            return 0;
        }
        std::ptr::copy_nonoverlapping(px.as_ptr(), bits as *mut u32, px.len());
        let mascara = CreateBitmap(bw, bh, 1, 1, std::ptr::null());
        let ii = ICONINFO { fIcon: 1, xHotspot: 0, yHotspot: 0, hbmMask: mascara, hbmColor: cor };
        let h = CreateIconIndirect(&ii);
        DeleteObject(cor);
        DeleteObject(mascara);
        h
    }
}
