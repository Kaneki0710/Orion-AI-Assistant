// Instalador do Orion AI Assistant.
// - Instala/atualiza (nunca mexe na pasta dados/ do usuário)
// - Verifica o Python e oferece instalar
// - Atalhos (Menu Iniciar, Área de Trabalho, abrir com o Windows)
// - Registra em Configurações > Aplicativos, com desinstalador
// Os arquivos do Orion vão grudados no final deste .exe (ver build_instalador.py).
#define WIN32_LEAN_AND_MEAN
#include <initguid.h>
#include <windows.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <shellapi.h>
#include <commctrl.h>
#include <knownfolders.h>
#include <wchar.h>
#include <stdio.h>

#ifndef VERSAO
#define VERSAO L"0.0.0"
#endif
#define NOME L"Orion AI Assistant"
#define CHAVE_REG L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\OrionAIAssistant"
#define EDITOR L"Kaneki0710"

enum { ID_PASTA = 101, ID_PROCURAR, ID_DESKTOP, ID_INICIO, ID_ABRIR, ID_INSTALAR, ID_CANCELAR };

static HWND hJan, hPasta, hDesk, hInicio, hAbrir, hStatus, hPython, hInstalar, hCancelar, hProcurar, hBarra;
static HFONT fNormal, fTitulo, fPequena;
static int dpi = 96;
static wchar_t pythonAchado[MAX_PATH * 2];
static int atualizacao = 0;

static int S(int v) { return MulDiv(v, dpi, 96); }

static int existe_arquivo(const wchar_t *p) {
    DWORD a = GetFileAttributesW(p);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

// ---------------- Python ----------------
static int procurar_em(const wchar_t *base, wchar_t *saida) {
    wchar_t padrao[MAX_PATH * 2];
    WIN32_FIND_DATAW fd;
    int melhor = -1;
    swprintf(padrao, MAX_PATH * 2, L"%ls\\Python3*", base);
    HANDLE h = FindFirstFileW(padrao, &fd);
    if (h == INVALID_HANDLE_VALUE) return 0;
    do {
        if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) continue;
        int versao = _wtoi(fd.cFileName + 7);
        wchar_t teste[MAX_PATH * 2];
        swprintf(teste, MAX_PATH * 2, L"%ls\\%ls\\pythonw.exe", base, fd.cFileName);
        if (existe_arquivo(teste) && versao > melhor) { melhor = versao; wcscpy(saida, teste); }
    } while (FindNextFileW(h, &fd));
    FindClose(h);
    return melhor >= 0;
}

static int achar_python(wchar_t *saida) {
    wchar_t achado[MAX_PATH], local[MAX_PATH];
    if (SearchPathW(NULL, L"pyw.exe", NULL, MAX_PATH, achado, NULL)) { wcscpy(saida, achado); return 1; }
    if (SearchPathW(NULL, L"pythonw.exe", NULL, MAX_PATH, achado, NULL)) { wcscpy(saida, achado); return 1; }
    ExpandEnvironmentStringsW(L"%LOCALAPPDATA%\\Programs\\Python", local, MAX_PATH);
    return procurar_em(L"C:", saida) || procurar_em(local, saida) ||
           procurar_em(L"C:\\Program Files", saida) || procurar_em(L"D:", saida);
}

static void atualizar_status_python(void) {
    wchar_t txt[MAX_PATH * 3];
    if (achar_python(pythonAchado)) swprintf(txt, MAX_PATH * 3, L"\u2714  Python encontrado: %ls", pythonAchado);
    else { pythonAchado[0] = 0; wcscpy(txt, L"\u26A0  Python n\u00e3o encontrado \u2014 vou oferecer instalar ao clicar em Instalar."); }
    SetWindowTextW(hPython, txt);
}

static int rodar_e_esperar(wchar_t *linha, DWORD flags) {
    STARTUPINFOW si = { sizeof(si) };
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(NULL, linha, NULL, NULL, FALSE, flags, NULL, NULL, &si, &pi)) return -1;
    // continua processando a janela enquanto espera (não "trava")
    while (MsgWaitForMultipleObjects(1, &pi.hProcess, FALSE, INFINITE, QS_ALLINPUT) == WAIT_OBJECT_0 + 1) {
        MSG m;
        while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); }
    }
    DWORD codigo = 1;
    GetExitCodeProcess(pi.hProcess, &codigo);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    return (int)codigo;
}

static int garantir_python(void) {
    if (pythonAchado[0] || achar_python(pythonAchado)) return 1;
    int r = MessageBoxW(hJan,
        L"O Orion precisa do Python (gratuito) e n\u00e3o achei ele neste PC.\n\n"
        L"Sim \u2014 instalar o Python agora, automaticamente\n"
        L"N\u00e3o \u2014 abrir o site python.org para eu instalar e continuar mesmo assim\n"
        L"Cancelar \u2014 parar a instala\u00e7\u00e3o",
        L"Instalar " NOME, MB_YESNOCANCEL | MB_ICONQUESTION);
    if (r == IDCANCEL) return 0;
    if (r == IDNO) {
        ShellExecuteW(hJan, L"open", L"https://www.python.org/downloads/", NULL, NULL, SW_SHOWNORMAL);
        return 1;
    }
    SetWindowTextW(hStatus, L"Instalando o Python (abre uma janela, pode demorar alguns minutos)...");
    wchar_t cmd[] = L"winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements";
    int codigo = rodar_e_esperar(cmd, CREATE_NEW_CONSOLE);
    if (codigo == -1) {
        MessageBoxW(hJan, L"N\u00e3o consegui instalar automaticamente (o winget n\u00e3o est\u00e1 dispon\u00edvel).\n"
                          L"Vou abrir o site do Python: instale e depois abra o Orion.", L"Instalar " NOME, MB_ICONWARNING);
        ShellExecuteW(hJan, L"open", L"https://www.python.org/downloads/", NULL, NULL, SW_SHOWNORMAL);
    }
    atualizar_status_python();
    return 1;
}

// ---------------- pacote grudado no .exe ----------------
static BYTE *pacote = NULL;
static DWORD tamPacote = 0;

static int ler_pacote(void) {
    wchar_t eu[MAX_PATH];
    GetModuleFileNameW(NULL, eu, MAX_PATH);
    HANDLE h = CreateFileW(eu, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (h == INVALID_HANDLE_VALUE) return 0;
    LARGE_INTEGER t, pos;
    BYTE rodape[12];
    DWORD lidos = 0;
    GetFileSizeEx(h, &t);
    if (t.QuadPart < 12) { CloseHandle(h); return 0; }
    pos.QuadPart = t.QuadPart - 12;
    SetFilePointerEx(h, pos, NULL, FILE_BEGIN);
    ReadFile(h, rodape, 12, &lidos, NULL);
    if (lidos != 12 || memcmp(rodape + 4, "ORIONPK1", 8) != 0) { CloseHandle(h); return 0; }
    tamPacote = *(DWORD *)rodape;
    if ((LONGLONG)tamPacote > t.QuadPart - 12) { CloseHandle(h); return 0; }
    pos.QuadPart = t.QuadPart - 12 - tamPacote;
    SetFilePointerEx(h, pos, NULL, FILE_BEGIN);
    pacote = (BYTE *)HeapAlloc(GetProcessHeap(), 0, tamPacote);
    ReadFile(h, pacote, tamPacote, &lidos, NULL);
    CloseHandle(h);
    return lidos == tamPacote;
}

static int escrever_arquivo(const wchar_t *alvo, const BYTE *dados, DWORD tam) {
    wchar_t pai[MAX_PATH * 2];
    wcscpy(pai, alvo);
    wchar_t *b = wcsrchr(pai, L'\\');
    if (b) { *b = 0; SHCreateDirectoryExW(NULL, pai, NULL); }
    for (int tentativa = 0; tentativa < 6; tentativa++) {
        HANDLE h = CreateFileW(alvo, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (h != INVALID_HANDLE_VALUE) {
            DWORD escritos = 0;
            BOOL ok = WriteFile(h, dados, tam, &escritos, NULL);
            CloseHandle(h);
            return ok && escritos == tam;
        }
        Sleep(500);   // arquivo em uso (ex: o Orion fechando): espera um pouco
    }
    return 0;
}

// formato: u32 quantidade; para cada arquivo: u16 tamanho_nome, nome UTF-16, u32 tamanho, bytes
static int extrair(const wchar_t *destino, wchar_t *erro) {
    BYTE *c = pacote, *fim = pacote + tamPacote;
    DWORD n = *(DWORD *)c; c += 4;
    for (DWORD i = 0; i < n; i++) {
        if (c + 2 > fim) return 0;
        WORD len = *(WORD *)c; c += 2;
        wchar_t rel[MAX_PATH] = L"";
        if (len >= MAX_PATH || c + len * 2 + 4 > fim) return 0;
        memcpy(rel, c, len * 2); rel[len] = 0; c += len * 2;
        DWORD tam = *(DWORD *)c; c += 4;
        if (c + tam > fim) return 0;
        wchar_t alvo[MAX_PATH * 2];
        swprintf(alvo, MAX_PATH * 2, L"%ls\\%ls", destino, rel);
        if (!escrever_arquivo(alvo, c, tam)) { swprintf(erro, MAX_PATH * 3, L"N\u00e3o consegui gravar:\n%ls", alvo); return 0; }
        c += tam;
    }
    return 1;
}

// ---------------- Orion rodando ----------------
static void fechar_orion(const wchar_t *pasta) {
    wchar_t arq[MAX_PATH * 2];
    char txt[32] = "";
    swprintf(arq, MAX_PATH * 2, L"%ls\\dados\\orion.pid", pasta);
    HANDLE h = CreateFileW(arq, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD lidos = 0;
    ReadFile(h, txt, sizeof(txt) - 1, &lidos, NULL);
    CloseHandle(h);
    DWORD pid = (DWORD)atoi(txt);
    if (!pid) return;
    HANDLE p = OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE, pid);
    if (!p) return;
    // só fecha se for mesmo o Python do Orion (o número do processo pode ter sido reaproveitado)
    wchar_t img[MAX_PATH];
    DWORD tam = MAX_PATH;
    if (QueryFullProcessImageNameW(p, 0, img, &tam)) {
        CharLowerW(img);
        if (wcsstr(img, L"python")) { TerminateProcess(p, 0); WaitForSingleObject(p, 3000); }
    }
    CloseHandle(p);
}

// ---------------- atalhos ----------------
static int criar_atalho(const wchar_t *lnk, const wchar_t *alvo, const wchar_t *pasta) {
    IShellLinkW *sl = NULL;
    IPersistFile *pf = NULL;
    int ok = 0;
    if (FAILED(CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, &IID_IShellLinkW, (void **)&sl))) return 0;
    sl->lpVtbl->SetPath(sl, alvo);
    sl->lpVtbl->SetWorkingDirectory(sl, pasta);
    sl->lpVtbl->SetDescription(sl, L"Orion - assistente de voz");
    sl->lpVtbl->SetIconLocation(sl, alvo, 0);
    if (SUCCEEDED(sl->lpVtbl->QueryInterface(sl, &IID_IPersistFile, (void **)&pf))) {
        ok = SUCCEEDED(pf->lpVtbl->Save(pf, lnk, TRUE));
        pf->lpVtbl->Release(pf);
    }
    sl->lpVtbl->Release(sl);
    return ok;
}

static void caminho_conhecido(REFKNOWNFOLDERID id, const wchar_t *nome, wchar_t *saida) {
    PWSTR p = NULL;
    saida[0] = 0;
    if (SUCCEEDED(SHGetKnownFolderPath(id, 0, NULL, &p))) {
        swprintf(saida, MAX_PATH * 2, L"%ls\\%ls", p, nome);
        CoTaskMemFree(p);
    }
}

// ---------------- registro (Configurações > Aplicativos) ----------------
static void reg_texto(HKEY k, const wchar_t *nome, const wchar_t *valor) {
    RegSetValueExW(k, nome, 0, REG_SZ, (const BYTE *)valor, (DWORD)((wcslen(valor) + 1) * sizeof(wchar_t)));
}
static void registrar(const wchar_t *pasta) {
    HKEY k;
    wchar_t tmp[MAX_PATH * 2];
    if (RegCreateKeyExW(HKEY_CURRENT_USER, CHAVE_REG, 0, NULL, 0, KEY_WRITE, NULL, &k, NULL) != ERROR_SUCCESS) return;
    reg_texto(k, L"DisplayName", NOME);
    reg_texto(k, L"DisplayVersion", VERSAO);
    reg_texto(k, L"Publisher", EDITOR);
    reg_texto(k, L"InstallLocation", pasta);
    swprintf(tmp, MAX_PATH * 2, L"\"%ls\\Desinstalar.exe\"", pasta);
    reg_texto(k, L"UninstallString", tmp);
    swprintf(tmp, MAX_PATH * 2, L"%ls\\Orion.exe", pasta);
    reg_texto(k, L"DisplayIcon", tmp);
    reg_texto(k, L"URLInfoAbout", L"https://github.com/Kaneki0710/Orion-AI-Assistant");
    DWORD um = 1, tamanho = tamPacote / 1024 + 1;
    RegSetValueExW(k, L"NoModify", 0, REG_DWORD, (BYTE *)&um, 4);
    RegSetValueExW(k, L"NoRepair", 0, REG_DWORD, (BYTE *)&um, 4);
    RegSetValueExW(k, L"EstimatedSize", 0, REG_DWORD, (BYTE *)&tamanho, 4);
    RegCloseKey(k);
}
static int pasta_registrada(wchar_t *saida) {
    HKEY k;
    DWORD tam = MAX_PATH * 2 * sizeof(wchar_t), tipo = 0;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, CHAVE_REG, 0, KEY_READ, &k) != ERROR_SUCCESS) return 0;
    LONG r = RegQueryValueExW(k, L"InstallLocation", NULL, &tipo, (BYTE *)saida, &tam);
    RegCloseKey(k);
    return r == ERROR_SUCCESS && tipo == REG_SZ && saida[0];
}

static int parece_orion(const wchar_t *pasta) {
    wchar_t t[MAX_PATH * 2];
    swprintf(t, MAX_PATH * 2, L"%ls\\app\\orion_app.pyw", pasta);
    if (existe_arquivo(t)) return 1;
    swprintf(t, MAX_PATH * 2, L"%ls\\Orion.exe", pasta);
    return existe_arquivo(t);
}

// ---------------- apagar (só o que é do Orion) ----------------
static void apagar(const wchar_t *caminho) {
    wchar_t duplo[MAX_PATH * 2 + 2] = L"";
    wcsncpy(duplo, caminho, MAX_PATH * 2);
    duplo[wcslen(duplo) + 1] = 0;          // a API pede dois zeros no fim
    SHFILEOPSTRUCTW op = { 0 };
    op.wFunc = FO_DELETE;
    op.pFrom = duplo;
    op.fFlags = FOF_NO_UI;
    SHFileOperationW(&op);
}

// ---------------- instalar ----------------
static void instalar(void) {
    wchar_t pasta[MAX_PATH * 2], erro[MAX_PATH * 3] = L"", t[MAX_PATH * 2], dir[MAX_PATH * 2];
    GetWindowTextW(hPasta, pasta, MAX_PATH * 2);
    size_t L = wcslen(pasta);
    while (L > 3 && (pasta[L - 1] == L'\\' || pasta[L - 1] == L'/')) pasta[--L] = 0;
    if (L < 3) { MessageBoxW(hJan, L"Escolha uma pasta de instala\u00e7\u00e3o.", NOME, MB_ICONWARNING); return; }
    if (!garantir_python()) return;

    EnableWindow(hInstalar, FALSE);
    EnableWindow(hCancelar, FALSE);
    EnableWindow(hProcurar, FALSE);
    SendMessageW(hBarra, PBM_SETPOS, 10, 0);
    SetWindowTextW(hStatus, L"Fechando o Orion (se estiver aberto)...");
    fechar_orion(pasta);
    SendMessageW(hBarra, PBM_SETPOS, 25, 0);
    SetWindowTextW(hStatus, L"Copiando os arquivos...");
    SHCreateDirectoryExW(NULL, pasta, NULL);
    if (!extrair(pasta, erro)) {
        if (!erro[0]) wcscpy(erro, L"O instalador parece estar corrompido. Baixe de novo.");
        MessageBoxW(hJan, erro, L"Erro ao instalar", MB_ICONERROR);
        EnableWindow(hInstalar, TRUE); EnableWindow(hCancelar, TRUE); EnableWindow(hProcurar, TRUE);
        return;
    }
    SendMessageW(hBarra, PBM_SETPOS, 70, 0);
    // desinstalador = cópia deste .exe
    wchar_t eu[MAX_PATH];
    GetModuleFileNameW(NULL, eu, MAX_PATH);
    swprintf(t, MAX_PATH * 2, L"%ls\\Desinstalar.exe", pasta);
    if (_wcsicmp(eu, t) != 0) CopyFileW(eu, t, FALSE);

    SetWindowTextW(hStatus, L"Criando atalhos...");
    wchar_t exe[MAX_PATH * 2];
    swprintf(exe, MAX_PATH * 2, L"%ls\\Orion.exe", pasta);
    caminho_conhecido(&FOLDERID_Programs, NOME L".lnk", dir);
    if (dir[0]) criar_atalho(dir, exe, pasta);
    caminho_conhecido(&FOLDERID_Desktop, NOME L".lnk", dir);
    if (dir[0]) {
        if (SendMessageW(hDesk, BM_GETCHECK, 0, 0) == BST_CHECKED) criar_atalho(dir, exe, pasta);
        else DeleteFileW(dir);
    }
    caminho_conhecido(&FOLDERID_Startup, L"Orion.lnk", dir);   // mesmo nome que as Configurações do Orion usam
    if (dir[0]) {
        if (SendMessageW(hInicio, BM_GETCHECK, 0, 0) == BST_CHECKED) criar_atalho(dir, exe, pasta);
        else DeleteFileW(dir);
    }
    SendMessageW(hBarra, PBM_SETPOS, 90, 0);
    registrar(pasta);
    SendMessageW(hBarra, PBM_SETPOS, 100, 0);
    SetWindowTextW(hStatus, atualizacao ? L"Atualizado! Seus dados foram mantidos." : L"Instalado!");

    int abrir = SendMessageW(hAbrir, BM_GETCHECK, 0, 0) == BST_CHECKED;
    MessageBoxW(hJan, atualizacao
        ? L"Orion atualizado com sucesso!\n\nSuas chaves, mem\u00f3ria e configura\u00e7\u00f5es foram mantidas."
        : L"Orion instalado com sucesso!\n\nNa primeira vez ele instala o que precisa (abre uma janela preta, \u00e9 s\u00f3 esperar).\n"
          L"Depois coloque sua chave gr\u00e1tis do Groq em Configura\u00e7\u00f5es \u2192 Chaves de API\n"
          L"(pegue em console.groq.com/keys).\n\nPara chamar: \"Hey Orion\".",
        NOME, MB_ICONINFORMATION);
    if (abrir) ShellExecuteW(NULL, L"open", exe, NULL, pasta, SW_SHOWNORMAL);
    DestroyWindow(hJan);
}

// ---------------- desinstalar ----------------
static int desinstalar(void) {
    wchar_t eu[MAX_PATH], pasta[MAX_PATH * 2], t[MAX_PATH * 2], msg[MAX_PATH * 3];
    GetModuleFileNameW(NULL, eu, MAX_PATH);
    wcscpy(pasta, eu);
    wchar_t *b = wcsrchr(pasta, L'\\');
    if (b) *b = 0;
    if (!parece_orion(pasta)) {
        MessageBoxW(NULL, L"N\u00e3o achei o Orion nesta pasta.", L"Desinstalar " NOME, MB_ICONWARNING);
        return 1;
    }
    swprintf(msg, MAX_PATH * 3, L"Desinstalar o Orion AI Assistant de:\n%ls ?", pasta);
    if (MessageBoxW(NULL, msg, L"Desinstalar " NOME, MB_YESNO | MB_ICONQUESTION) != IDYES) return 0;
    int r = MessageBoxW(NULL,
        L"Apagar tamb\u00e9m os seus dados?\n(chaves de API, mem\u00f3ria, configura\u00e7\u00f5es e o modelo de voz)\n\n"
        L"Sim \u2014 apagar tudo\nN\u00e3o \u2014 manter a pasta \"dados\" (para reinstalar depois sem perder nada)",
        L"Desinstalar " NOME, MB_YESNOCANCEL | MB_ICONQUESTION | MB_DEFBUTTON2);
    if (r == IDCANCEL) return 0;
    fechar_orion(pasta);
    // apaga só o que é do Orion, nunca a pasta inteira (vai que tem outras coisas suas lá)
    const wchar_t *itens[] = { L"app", L"ferramentas", L"_versao_antiga", L"Orion.exe", L"LEIA-ME.md" };
    for (int i = 0; i < 5; i++) { swprintf(t, MAX_PATH * 2, L"%ls\\%ls", pasta, itens[i]); apagar(t); }
    if (r == IDYES) { swprintf(t, MAX_PATH * 2, L"%ls\\dados", pasta); apagar(t); }
    caminho_conhecido(&FOLDERID_Programs, NOME L".lnk", t);  if (t[0]) DeleteFileW(t);
    caminho_conhecido(&FOLDERID_Desktop, NOME L".lnk", t);   if (t[0]) DeleteFileW(t);
    caminho_conhecido(&FOLDERID_Startup, L"Orion.lnk", t);    if (t[0]) DeleteFileW(t);
    RegDeleteTreeW(HKEY_CURRENT_USER, CHAVE_REG);
    MessageBoxW(NULL, r == IDYES ? L"Orion desinstalado." : L"Orion desinstalado. Seus dados ficaram na pasta \"dados\".",
                L"Desinstalar " NOME, MB_ICONINFORMATION);
    // apaga o próprio desinstalador (e a pasta, se ficou vazia) depois de fechar
    wchar_t linha[MAX_PATH * 6];
    swprintf(linha, MAX_PATH * 6, L"cmd.exe /c ping 127.0.0.1 -n 3 >nul & del /f /q \"%ls\" & rmdir \"%ls\"", eu, pasta);
    STARTUPINFOW si = { sizeof(si) };
    PROCESS_INFORMATION pi;
    if (CreateProcessW(NULL, linha, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    }
    return 0;
}

// ---------------- janela ----------------
static void procurar_pasta(void) {
    IFileOpenDialog *d = NULL;
    if (FAILED(CoCreateInstance(&CLSID_FileOpenDialog, NULL, CLSCTX_ALL, &IID_IFileOpenDialog, (void **)&d))) return;
    DWORD op = 0;
    d->lpVtbl->GetOptions(d, &op);
    d->lpVtbl->SetOptions(d, op | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM);
    d->lpVtbl->SetTitle(d, L"Onde instalar o Orion?");
    if (SUCCEEDED(d->lpVtbl->Show(d, hJan))) {
        IShellItem *it = NULL;
        if (SUCCEEDED(d->lpVtbl->GetResult(d, &it))) {
            PWSTR p = NULL;
            if (SUCCEEDED(it->lpVtbl->GetDisplayName(it, SIGDN_FILESYSPATH, &p))) {
                wchar_t final[MAX_PATH * 2];
                // pasta que já tem o Orion = atualizar ali; senão cria a subpasta "Orion AI Assistant"
                if (parece_orion(p)) wcscpy(final, p);
                else swprintf(final, MAX_PATH * 2, L"%ls\\%ls", p, NOME);
                SetWindowTextW(hPasta, final);
                CoTaskMemFree(p);
            }
            it->lpVtbl->Release(it);
        }
    }
    d->lpVtbl->Release(d);
}

static HWND controle(const wchar_t *classe, const wchar_t *texto, DWORD estilo, int x, int y, int w, int h, int id, HFONT f) {
    HWND c = CreateWindowExW(0, classe, texto, WS_CHILD | WS_VISIBLE | estilo, S(x), S(y), S(w), S(h),
                             hJan, (HMENU)(INT_PTR)id, GetModuleHandleW(NULL), NULL);
    SendMessageW(c, WM_SETFONT, (WPARAM)f, TRUE);
    return c;
}

static LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    switch (m) {
    case WM_COMMAND:
        switch (LOWORD(w)) {
        case ID_PROCURAR: procurar_pasta(); return 0;
        case ID_INSTALAR: instalar(); return 0;
        case ID_CANCELAR: DestroyWindow(h); return 0;
        }
        break;
    case WM_CTLCOLORSTATIC:
        SetBkMode((HDC)w, TRANSPARENT);
        return (LRESULT)GetSysColorBrush(COLOR_WINDOW);
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(h, m, w, l);
}

int WINAPI wWinMain(HINSTANCE hi, HINSTANCE hp, PWSTR cmd, int show) {
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    INITCOMMONCONTROLSEX icc = { sizeof(icc), ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES };
    InitCommonControlsEx(&icc);

    wchar_t eu[MAX_PATH];
    GetModuleFileNameW(NULL, eu, MAX_PATH);
    wchar_t *nome = wcsrchr(eu, L'\\');
    nome = nome ? nome + 1 : eu;
    if (wcsstr(cmd, L"/desinstalar") || _wcsnicmp(nome, L"Desinstalar", 11) == 0) return desinstalar();

    if (!ler_pacote()) {
        MessageBoxW(NULL, L"Este instalador est\u00e1 incompleto ou corrompido. Baixe de novo.", NOME, MB_ICONERROR);
        return 1;
    }

    HDC tela = GetDC(NULL);
    dpi = GetDeviceCaps(tela, LOGPIXELSY);
    ReleaseDC(NULL, tela);
    fNormal = CreateFontW(-S(15), 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
    fPequena = CreateFontW(-S(13), 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
    fTitulo = CreateFontW(-S(26), 0, 0, 0, FW_SEMIBOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");

    WNDCLASSW wc = { 0 };
    wc.lpfnWndProc = proc;
    wc.hInstance = hi;
    wc.hCursor = LoadCursor(NULL, IDC_ARROW);
    wc.hbrBackground = GetSysColorBrush(COLOR_WINDOW);
    wc.hIcon = LoadIconW(hi, MAKEINTRESOURCEW(1));
    wc.lpszClassName = L"OrionInstalador";
    RegisterClassW(&wc);

    RECT r = { 0, 0, S(540), S(395) };
    DWORD estilo = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    AdjustWindowRect(&r, estilo, FALSE);
    int lw = r.right - r.left, lh = r.bottom - r.top;
    hJan = CreateWindowExW(0, wc.lpszClassName, L"Instalar " NOME, estilo,
                           (GetSystemMetrics(SM_CXSCREEN) - lw) / 2, (GetSystemMetrics(SM_CYSCREEN) - lh) / 3,
                           lw, lh, NULL, NULL, hi, NULL);

    wchar_t pasta[MAX_PATH * 2];
    if (pasta_registrada(pasta) && parece_orion(pasta)) atualizacao = 1;
    else {
        wchar_t local[MAX_PATH];
        ExpandEnvironmentStringsW(L"%LOCALAPPDATA%\\Programs", local, MAX_PATH);
        swprintf(pasta, MAX_PATH * 2, L"%ls\\%ls", local, NOME);
    }

    HWND ic = CreateWindowExW(0, L"STATIC", NULL, WS_CHILD | WS_VISIBLE | SS_ICON, S(24), S(20), S(48), S(48),
                              hJan, NULL, hi, NULL);
    SendMessageW(ic, STM_SETICON, (WPARAM)LoadImageW(hi, MAKEINTRESOURCEW(1), IMAGE_ICON, S(48), S(48), 0), 0);
    controle(L"STATIC", NOME, 0, 84, 18, 420, 34, 0, fTitulo);
    controle(L"STATIC", atualizacao ? L"Vers\u00e3o " VERSAO L" \u2014 atualizar (seus dados s\u00e3o mantidos)"
                                    : L"Vers\u00e3o " VERSAO L" \u2014 assistente de voz \"Hey Orion\"",
             0, 86, 52, 430, 20, 0, fPequena);

    controle(L"STATIC", L"Pasta de instala\u00e7\u00e3o:", 0, 24, 96, 300, 20, 0, fNormal);
    hPasta = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", pasta, WS_CHILD | WS_VISIBLE | ES_AUTOHSCROLL,
                             S(24), S(118), S(392), S(28), hJan, (HMENU)ID_PASTA, hi, NULL);
    SendMessageW(hPasta, WM_SETFONT, (WPARAM)fNormal, TRUE);
    hProcurar = controle(L"BUTTON", L"Procurar...", BS_PUSHBUTTON, 424, 117, 92, 30, ID_PROCURAR, fNormal);

    hDesk = controle(L"BUTTON", L"Criar atalho na \u00c1rea de Trabalho", BS_AUTOCHECKBOX, 24, 162, 480, 24, ID_DESKTOP, fNormal);
    hInicio = controle(L"BUTTON", L"Abrir o Orion junto com o Windows", BS_AUTOCHECKBOX, 24, 190, 480, 24, ID_INICIO, fNormal);
    hAbrir = controle(L"BUTTON", L"Abrir o Orion quando terminar", BS_AUTOCHECKBOX, 24, 218, 480, 24, ID_ABRIR, fNormal);
    SendMessageW(hDesk, BM_SETCHECK, BST_CHECKED, 0);
    SendMessageW(hAbrir, BM_SETCHECK, BST_CHECKED, 0);
    wchar_t inicio[MAX_PATH * 2];
    caminho_conhecido(&FOLDERID_Startup, L"Orion.lnk", inicio);
    if (inicio[0] && existe_arquivo(inicio)) SendMessageW(hInicio, BM_SETCHECK, BST_CHECKED, 0);   // mantém o que já era

    hPython = controle(L"STATIC", L"", SS_PATHELLIPSIS, 24, 256, 492, 20, 0, fPequena);
    hBarra = CreateWindowExW(0, PROGRESS_CLASSW, NULL, WS_CHILD | WS_VISIBLE, S(24), S(286), S(492), S(8), hJan, NULL, hi, NULL);
    hStatus = controle(L"STATIC", L"", 0, 24, 300, 492, 20, 0, fPequena);
    hCancelar = controle(L"BUTTON", L"Cancelar", BS_PUSHBUTTON, 424, 340, 92, 32, ID_CANCELAR, fNormal);
    hInstalar = controle(L"BUTTON", atualizacao ? L"Atualizar" : L"Instalar", BS_DEFPUSHBUTTON, 322, 340, 92, 32, ID_INSTALAR, fNormal);
    atualizar_status_python();

    ShowWindow(hJan, SW_SHOWNORMAL);
    UpdateWindow(hJan);
    SetFocus(hInstalar);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (!IsDialogMessageW(hJan, &msg)) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    }
    CoUninitialize();
    return 0;
}
