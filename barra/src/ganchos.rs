//! Ganchos do Windows: teclado (tecla Win) e eventos de janelas.
use super::*;

pub(crate) static TECLA_WIN_ATIVA: AtomicBool = AtomicBool::new(false);
pub(crate) static WIN_SOZINHA: AtomicBool = AtomicBool::new(false);
pub(crate) static WIN_APERTADA: AtomicBool = AtomicBool::new(false);
pub(crate) static BARRA_HWND: AtomicIsize = AtomicIsize::new(0);
pub(crate) static GANCHO: AtomicIsize = AtomicIsize::new(0);
pub(crate) static PAI: AtomicIsize = AtomicIsize::new(0);

/// O Orion (que abriu a barra) ainda está aberto?
pub(crate) fn orion_vivo() -> bool {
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

pub(crate) unsafe extern "system" fn gancho_teclado(code: i32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    match std::panic::catch_unwind(|| gancho_dentro(code, wp, lp)) {
        Ok(r) => r,
        Err(_) => CallNextHookEx(0, code, wp, lp),
    }
}

pub(crate) unsafe fn gancho_dentro(code: i32, wp: WPARAM, lp: LPARAM) -> LRESULT {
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
pub(crate) fn atualizar_gancho(ativo: bool) {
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

pub(crate) unsafe extern "system" fn evento_janelas(h: HWINEVENTHOOK, evento: u32, hwnd: HWND, id_obj: i32, id_filho: i32, t: u32, tempo: u32) {
    let _ = std::panic::catch_unwind(|| evento_dentro(h, evento, hwnd, id_obj, id_filho, t, tempo));
}

pub(crate) unsafe fn evento_dentro(_h: HWINEVENTHOOK, evento: u32, hwnd: HWND, id_obj: i32, _id_filho: i32, _t: u32, _tempo: u32) {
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
