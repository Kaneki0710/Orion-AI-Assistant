//! Janelas maximizadas: encaixar no espaço livre ao lado da barra.
use super::*;

/// Encaixa as janelas maximizadas do monitor da barra no espaço livre (sem tirar do modo maximizado).
/// Mantém a mesma "sobra" de borda que a janela já tinha (cada programa tem a sua).
pub(crate) fn encaixar_maximizadas(barra: HWND, livre: (i32, i32, i32, i32)) {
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
