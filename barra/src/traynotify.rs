//! Lista de TODOS os ícones de apps em segundo plano direto do Windows (a mesma que a tela
//! "Configurações > Personalização > Barra de tarefas > Outros ícones" usa). Assim a setinha mostra tudo,
//! mesmo os apps que não se registram de novo quando a barra do Orion liga.
//! Interface interna do Explorer (ITrayNotify + INotificationCb), usada também por ferramentas como o 7+ Taskbar Tweaker.

use std::ffi::c_void;
use windows_sys::core::GUID;
use windows_sys::Win32::System::Com::{CoCreateInstance, CLSCTX_LOCAL_SERVER};

const CLSID_TRAYNOTIFY: GUID = GUID::from_u128(0x25DEAD04_1EAC_4911_9E3A_AD0A4AB560FD);
const IID_ITRAYNOTIFY_8: GUID = GUID::from_u128(0xD133CE13_3537_48BA_93A7_AFCD5D2053B4); // Windows 8 até 11
const IID_INOTIFICATIONCB: GUID = GUID::from_u128(0xD782CCBA_AFB0_43F1_94DB_FDA3779EACCB);
const IID_IUNKNOWN: GUID = GUID::from_u128(0x00000000_0000_0000_C000_000000000046);

#[repr(C)]
pub struct NotifyItem {
    pub exe: *const u16,
    pub dica: *const u16,
    pub icone: isize,
    pub hwnd: isize,
    pub pref: u32,
    pub id: u32,
    pub guid: GUID,
}

#[repr(C)]
struct CbVtbl {
    qi: unsafe extern "system" fn(*mut Cb, *const GUID, *mut *mut c_void) -> i32,
    addref: unsafe extern "system" fn(*mut Cb) -> u32,
    release: unsafe extern "system" fn(*mut Cb) -> u32,
    notify: unsafe extern "system" fn(*mut Cb, u32, *const NotifyItem) -> i32,
}

#[repr(C)]
struct Cb {
    vtbl: *const CbVtbl,
}

#[repr(C)]
struct TrayVtbl {
    qi: usize,
    addref: usize,
    release: unsafe extern "system" fn(*mut c_void) -> u32,
    register: unsafe extern "system" fn(*mut c_void, *mut Cb, *mut u32) -> i32,
    unregister: unsafe extern "system" fn(*mut c_void, u32) -> i32,
}

fn mesmo(a: &GUID, b: &GUID) -> bool {
    a.data1 == b.data1 && a.data2 == b.data2 && a.data3 == b.data3 && a.data4 == b.data4
}

unsafe extern "system" fn qi(this: *mut Cb, iid: *const GUID, out: *mut *mut c_void) -> i32 {
    if out.is_null() {
        return 0x80004003u32 as i32; // E_POINTER
    }
    if mesmo(&*iid, &IID_IUNKNOWN) || mesmo(&*iid, &IID_INOTIFICATIONCB) {
        *out = this as *mut c_void;
        return 0;
    }
    *out = std::ptr::null_mut();
    0x80004002u32 as i32 // E_NOINTERFACE
}

unsafe extern "system" fn addref(_: *mut Cb) -> u32 {
    1
}

unsafe extern "system" fn release(_: *mut Cb) -> u32 {
    1
}

fn texto(p: *const u16) -> String {
    if p.is_null() {
        return String::new();
    }
    unsafe {
        let mut n = 0;
        while *p.add(n) != 0 && n < 1024 {
            n += 1;
        }
        String::from_utf16_lossy(std::slice::from_raw_parts(p, n))
    }
}

/// Um ícone que o Windows conhece: (exe, dica, ícone, janela, número, guid)
pub struct Item {
    pub exe: String,
    pub dica: String,
    pub icone: isize,
    pub hwnd: isize,
    pub id: u32,
    pub guid: Option<[u8; 16]>,
    pub removido: bool,
}

static mut AO_RECEBER: Option<fn(Item)> = None;

unsafe extern "system" fn notify(_: *mut Cb, evento: u32, item: *const NotifyItem) -> i32 {
    if item.is_null() {
        return 0;
    }
    let i = &*item;
    let g = &i.guid;
    let tem_guid = g.data1 != 0 || g.data2 != 0 || g.data3 != 0 || g.data4 != [0; 8];
    let mut gb = [0u8; 16];
    gb[..4].copy_from_slice(&g.data1.to_le_bytes());
    gb[4..6].copy_from_slice(&g.data2.to_le_bytes());
    gb[6..8].copy_from_slice(&g.data3.to_le_bytes());
    gb[8..].copy_from_slice(&g.data4);
    let it = Item {
        exe: texto(i.exe),
        dica: texto(i.dica),
        icone: i.icone,
        hwnd: i.hwnd,
        id: i.id,
        guid: if tem_guid { Some(gb) } else { None },
        // (os avisos do Windows não dizem com certeza quando um ícone saiu; quem decide é o próprio app
        // pela barra, ou a janela dele fechar)
        removido: { let _ = evento; false },
    };
    #[allow(static_mut_refs)]
    if let Some(f) = AO_RECEBER {
        let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| f(it)));
    }
    0
}

static VTBL: CbVtbl = CbVtbl { qi, addref, release, notify };
static mut CB: Cb = Cb { vtbl: &VTBL };
static mut TRAY: *mut c_void = std::ptr::null_mut();
static mut REGISTRO: u32 = 0;

/// Começa a ouvir a lista de ícones do Windows. `f` é chamado para cada ícone (os que já existem e os novos).
/// Precisa rodar na thread da janela (com o "laço de mensagens"), que é por onde o Windows avisa.
pub fn iniciar(f: fn(Item)) -> bool {
    unsafe {
        AO_RECEBER = Some(f);
        #[allow(static_mut_refs)]
        if !TRAY.is_null() {
            return true;
        }
        let mut p: *mut c_void = std::ptr::null_mut();
        if CoCreateInstance(&CLSID_TRAYNOTIFY, std::ptr::null_mut(), CLSCTX_LOCAL_SERVER, &IID_ITRAYNOTIFY_8, &mut p) != 0 || p.is_null() {
            return false;
        }
        let vt = *(p as *const *const TrayVtbl);
        let mut h = 0u32;
        #[allow(static_mut_refs)]
        let r = ((*vt).register)(p, std::ptr::addr_of_mut!(CB), &mut h);
        if r != 0 {
            ((*vt).release)(p);
            return false;
        }
        TRAY = p;
        REGISTRO = h;
        true
    }
}

pub fn parar() {
    unsafe {
        #[allow(static_mut_refs)]
        if TRAY.is_null() {
            return;
        }
        let vt = *(TRAY as *const *const TrayVtbl);
        ((*vt).unregister)(TRAY, REGISTRO);
        ((*vt).release)(TRAY);
        TRAY = std::ptr::null_mut();
    }
}

#[cfg(test)]
mod testes {
    fn mostra(i: super::Item) {
        let vivo = unsafe { windows_sys::Win32::UI::WindowsAndMessaging::IsWindow(i.hwnd) } != 0;
        println!("ITEM exe={} dica={:?} hwnd={} vivo={} id={} guid={} icone={}", i.exe, i.dica, i.hwnd, vivo, i.id, i.guid.is_some(), i.icone);
    }
    #[test]
    #[ignore]
    fn lista_icones() {
        use windows_sys::Win32::UI::WindowsAndMessaging::*;
        unsafe {
            windows_sys::Win32::System::Com::CoInitializeEx(std::ptr::null(), 2);
            assert!(super::iniciar(mostra));
            let fim = std::time::Instant::now() + std::time::Duration::from_secs(2);
            let mut m: MSG = std::mem::zeroed();
            while std::time::Instant::now() < fim {
                while PeekMessageW(&mut m, 0, 0, 0, PM_REMOVE) != 0 {
                    DispatchMessageW(&m);
                }
                std::thread::sleep(std::time::Duration::from_millis(20));
            }
            super::parar();
        }
    }
}
