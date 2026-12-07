"""
Recursos extras do Orion:
lembretes e timers, rotinas (ex: modo estudo), ver a tela, área de transferência,
clima, notícias, ditado e status do PC.

O jarvis.py registra tudo daqui no final da lista de ferramentas.
"""
import base64
import ctypes
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import config

SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _J():
    """O módulo principal (jarvis), sem importar de novo quando ele roda como programa."""
    return sys.modules.get("jarvis") or sys.modules["__main__"]


def _f(nome, desc, props, obrig):
    return {"type": "function", "function": {
        "name": nome, "description": desc,
        "parameters": {"type": "object", "properties": props, "required": obrig}}}


def _baixar_json(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "Orion/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _powershell(comando, timeout=20):
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + comando],
                       capture_output=True, timeout=timeout, creationflags=SEM_JANELA)
    return r.stdout.decode("utf-8", errors="replace").strip()


# ============================================================
#  LEMBRETES E TIMERS
# ============================================================
_trava_lembretes = threading.Lock()


def _arq_lembretes():
    return _J().DADOS / "lembretes.json"


def _quando(em_minutos=0, horario="", data=""):
    agora = datetime.datetime.now()
    if em_minutos and float(em_minutos) > 0:
        return agora + datetime.timedelta(minutes=float(em_minutos))
    m = re.search(r"(\d{1,2})\s*(?:[:h]\s*(\d{2}))?", str(horario or ""))
    if not m:
        return None
    hora, minuto = int(m.group(1)), int(m.group(2) or 0)
    if hora > 23 or minuto > 59:
        return None
    dia = agora.date()
    d = _J()._normalizar(str(data or "")).strip()
    if "depois de amanha" in d:
        dia += datetime.timedelta(days=2)
    elif "amanha" in d:
        dia += datetime.timedelta(days=1)
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
        dia = datetime.date.fromisoformat(d)
    elif re.fullmatch(r"\d{1,2}/\d{1,2}(/\d{4})?", d):
        partes = [int(x) for x in d.split("/")]
        dia = datetime.date(partes[2] if len(partes) == 3 else agora.year, partes[1], partes[0])
    alvo = datetime.datetime.combine(dia, datetime.time(hora, minuto))
    if alvo <= agora and not d:          # "às 8h" e já passou das 8 -> amanhã
        alvo += datetime.timedelta(days=1)
    return alvo


def _descrever(alvo):
    agora = datetime.datetime.now()
    falta = alvo - agora
    if falta.total_seconds() < 3600:
        minutos = max(1, round(falta.total_seconds() / 60))
        return f"daqui a {minutos} minuto{'s' if minutos > 1 else ''}"
    dia = "hoje" if alvo.date() == agora.date() else (
        "amanhã" if alvo.date() == agora.date() + datetime.timedelta(days=1) else alvo.strftime("dia %d/%m"))
    return f"{dia} às {alvo:%H:%M}"


def criar_lembrete(texto, em_minutos=0, horario="", data=""):
    alvo = _quando(em_minutos, horario, data)
    if not alvo:
        return "Não entendi quando. Pergunte daqui a quanto tempo ou que horas."
    with _trava_lembretes:
        lista = _J().carregar_json(_arq_lembretes(), [])
        lista.append({"texto": texto.strip(), "quando": alvo.isoformat(timespec="seconds")})
        _J().salvar_json(_arq_lembretes(), lista)
    _J().log(f"lembrete criado: '{texto}' para {alvo}")
    return f"Combinado, te lembro {_descrever(alvo)}."


def listar_lembretes():
    lista = sorted(_J().carregar_json(_arq_lembretes(), []), key=lambda x: x["quando"])
    if not lista:
        return "Nenhum lembrete marcado."
    return "Lembretes: " + "; ".join(
        f"{x['texto']} ({_descrever(datetime.datetime.fromisoformat(x['quando']))})" for x in lista[:10])


def cancelar_lembrete(trecho="todos"):
    t = _J()._normalizar(trecho).strip()
    with _trava_lembretes:
        lista = _J().carregar_json(_arq_lembretes(), [])
        if t in ("todos", "tudo", "todos os lembretes"):
            fica = []
        else:
            fica = [x for x in lista if t not in _J()._normalizar(x["texto"])]
        _J().salvar_json(_arq_lembretes(), fica)
    tirados = len(lista) - len(fica)
    return f"Cancelei {tirados} lembrete{'s' if tirados != 1 else ''}." if tirados else "Não achei esse lembrete."


def _vencidos():
    agora = datetime.datetime.now()
    with _trava_lembretes:
        lista = _J().carregar_json(_arq_lembretes(), [])
        vencidos = [x for x in lista if datetime.datetime.fromisoformat(x["quando"]) <= agora]
        if vencidos:
            _J().salvar_json(_arq_lembretes(), [x for x in lista if x not in vencidos])
    return vencidos


def iniciar_relogio(avisar):
    """Confere os lembretes a cada segundo. avisar(texto, atrasado) é chamado na hora certa."""
    def rodar():
        inicio = datetime.datetime.now()
        while True:
            try:
                for x in _vencidos():
                    atrasado = datetime.datetime.fromisoformat(x["quando"]) < inicio - datetime.timedelta(minutes=1)
                    avisar(x["texto"], atrasado)
            except Exception as e:
                _J().log(f"erro nos lembretes: {e!r}")
            time.sleep(1)
    threading.Thread(target=rodar, daemon=True).start()


# ============================================================
#  ROTINAS
# ============================================================
NAVEGADORES = {"edge": "msedge", "chrome": "chrome", "firefox": "firefox"}


def _exe_do_programa(nome):
    J = _J()
    chave = nome.lower().strip()
    apelido = J.APELIDOS_JANELA.get(chave)
    if apelido:
        return apelido
    cmd = os.path.expandvars(config.PROGRAMAS.get(chave, chave))
    return os.path.splitext(os.path.basename(cmd.split(" --")[0].strip('"')))[0].lower()


def _esperar_janela(exe, antes, segundos=12):
    """Espera a janela nova do programa aparecer (ou usa uma que já existia)."""
    J = _J()
    fim = time.time() + segundos
    while time.time() < fim:
        novas = [j for j in J._janelas() if exe in j[2] and j[0] not in antes]
        if novas:
            time.sleep(0.8)                      # deixa a janela terminar de abrir
            return novas[0]
        time.sleep(0.3)
    existentes = [j for j in J._janelas() if exe in j[2]]
    return existentes[0] if existentes else None


def _arrumar(janela, monitor, maximizar):
    J = _J()
    hwnd, titulo, _ = janela
    ctypes_, wintypes, u, k = J._win()
    h = wintypes.HWND(hwnd)
    if u.IsIconic(h):
        u.ShowWindow(h, 9)
    if monitor and len(J._monitores()) > 1:
        J._mover_hwnd(hwnd, titulo, monitor)
    if maximizar:
        u.ShowWindow(h, 3)


def rodar_rotina(nome="estudo"):
    J = _J()
    chave = J._normalizar(nome).replace("modo", "").replace("rotina", "").replace("de ", "").strip() or "estudo"
    rotina = config.ROTINAS.get(chave) or next((v for k, v in config.ROTINAS.items() if k in chave or chave in k), None)
    if not rotina:
        return f"Não tenho a rotina '{nome}'. Rotinas: {', '.join(config.ROTINAS)}."
    feitos = []
    for passo in rotina["passos"]:
        try:
            antes = {j[0] for j in J._janelas()}
            if "site" in passo:
                nav = passo.get("navegador", "edge")
                exe = NAVEGADORES.get(nav, nav)
                subprocess.Popen(["cmd", "/c", "start", "", exe, "--new-window", passo["site"]], creationflags=SEM_JANELA)
            else:
                exe = _exe_do_programa(passo["abrir"])
                J.abrir_programa(passo["abrir"])
            janela = _esperar_janela(exe, antes)
            if janela:
                _arrumar(janela, passo.get("monitor"), passo.get("maximizar", True))
                feitos.append(passo.get("abrir") or passo["site"])
            else:
                J.log(f"rotina {chave}: não achei a janela de {exe}")
        except Exception as e:
            J.log(f"rotina {chave}: erro no passo {passo}: {e!r}")
    J.log(f"rotina {chave} executada: {feitos}")
    return rotina.get("frase", "Rotina pronta.") if feitos else "Não consegui abrir os programas da rotina."


def listar_rotinas():
    return "Rotinas: " + "; ".join(f"{k}: " + ", ".join(p.get("abrir") or p.get("site", "") for p in v["passos"])
                                   for k, v in config.ROTINAS.items())


# ============================================================
#  VER A TELA
# ============================================================
def _print_da_tela():
    """Print do monitor onde está a janela em uso, já reduzido (menos dados para enviar)."""
    from PIL import ImageGrab
    J = _J()
    caixa = None
    try:
        ctypes_, wintypes, u, k = J._win()
        u.MonitorFromWindow.restype = wintypes.HMONITOR
        mon = u.MonitorFromWindow(u.GetForegroundWindow(), 2)

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            r = mi.rcMonitor
            caixa = (r.left, r.top, r.right, r.bottom)
    except Exception:
        pass
    img = ImageGrab.grab(bbox=caixa, all_screens=True).convert("RGB")
    img.thumbnail((1600, 1600))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def ver_tela(pergunta="O que tem na minha tela?"):
    J = _J()
    try:
        imagem = _print_da_tela()
    except Exception as e:
        return f"Não consegui tirar o print da tela ({e})."
    pedido = ("Esta é a tela do PC Windows do usuário. Responda em português do Brasil, em no máximo 3 frases curtas "
              "(a resposta será falada em voz alta, sem markdown). Se for um erro, diga a causa provável e como resolver. "
              f"Pergunta: {pergunta}")
    msgs = [{"role": "user", "content": [{"type": "text", "text": pedido},
                                         {"type": "image_url", "image_url": {"url": imagem}}]}]
    for provedor, modelo in config.MODELOS_VISAO:
        base, chave = J.PROVEDORES.get(provedor, (None, ""))
        if not chave:
            continue
        try:
            r = J._requisicao("/chat/completions", json.dumps(
                {"model": modelo, "messages": msgs, "max_tokens": 400, "temperature": 0.3}).encode("utf-8"),
                "application/json", base, chave)
            texto = J._limpar_resposta(r["choices"][0]["message"].get("content") or "", modelo)
            if texto:
                J.log(f"ver_tela com {modelo}")
                return texto
        except Exception as e:
            J.log(f"ver_tela: {modelo} falhou: {str(e)[:150]}")
    return "Não consegui analisar a tela agora (os modelos com visão estão indisponíveis)."


# ============================================================
#  ÁREA DE TRANSFERÊNCIA
# ============================================================
def ler_area_de_transferencia():
    texto = _powershell("Get-Clipboard -Raw")
    if not texto:
        return "A área de transferência está vazia (ou não tem texto)."
    return "Texto copiado:\n" + (texto if len(texto) <= 6000 else texto[:6000] + "\n...[cortado]")


def copiar_texto(texto):
    subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $env:ORION_TEXTO"],
                   env={**os.environ, "ORION_TEXTO": texto}, creationflags=SEM_JANELA)
    return "Pronto, copiei. É só colar com Ctrl+V."


# ============================================================
#  CLIMA (Open-Meteo, grátis e sem chave)
# ============================================================
TEMPO = {0: "céu limpo", 1: "quase sem nuvens", 2: "parcialmente nublado", 3: "nublado", 45: "neblina", 48: "neblina",
         51: "garoa fraca", 53: "garoa", 55: "garoa forte", 61: "chuva fraca", 63: "chuva", 65: "chuva forte",
         66: "chuva congelada", 67: "chuva congelada", 71: "neve fraca", 73: "neve", 75: "neve forte",
         80: "pancadas de chuva", 81: "pancadas de chuva", 82: "pancadas fortes de chuva",
         95: "tempestade", 96: "tempestade com granizo", 99: "tempestade com granizo"}


def definir_cidade(cidade):
    config.salvar(CIDADE=cidade.strip())
    return f"Anotado, sua cidade é {cidade.strip()}."


def clima(cidade=""):
    cidade = (cidade or config.CIDADE or "").strip()
    if not cidade:
        return "Não sei sua cidade. Pergunte ao usuário e salve com definir_cidade."
    try:
        g = _baixar_json("https://geocoding-api.open-meteo.com/v1/search?count=1&language=pt&name="
                         + urllib.parse.quote(cidade))
        if not g.get("results"):
            return f"Não achei a cidade {cidade}."
        lugar = g["results"][0]
        p = _baixar_json(
            f"https://api.open-meteo.com/v1/forecast?latitude={lugar['latitude']}&longitude={lugar['longitude']}"
            "&current=temperature_2m,apparent_temperature,weather_code"
            "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"
            "&timezone=auto&forecast_days=2")
    except Exception as e:
        return f"Não consegui ver o clima agora ({e})."
    a, d = p["current"], p["daily"]
    agora = f"Em {lugar['name']} agora: {round(a['temperature_2m'])} graus, {TEMPO.get(a['weather_code'], 'tempo variado')}"
    if abs(a["apparent_temperature"] - a["temperature_2m"]) >= 2:
        agora += f", com sensação de {round(a['apparent_temperature'])}"
    hoje = (f"Hoje: mínima de {round(d['temperature_2m_min'][0])} e máxima de {round(d['temperature_2m_max'][0])}, "
            f"{d['precipitation_probability_max'][0]}% de chance de chuva")
    amanha = (f"Amanhã: {TEMPO.get(d['weather_code'][1], 'tempo variado')}, até {round(d['temperature_2m_max'][1])} graus, "
              f"{d['precipitation_probability_max'][1]}% de chance de chuva")
    return f"{agora}. {hoje}. {amanha}."


# ============================================================
#  NOTÍCIAS (manchetes do g1)
# ============================================================
FEEDS = {"geral": "https://g1.globo.com/rss/g1/", "tecnologia": "https://g1.globo.com/rss/g1/tecnologia/",
         "economia": "https://g1.globo.com/rss/g1/economia/", "politica": "https://g1.globo.com/rss/g1/politica/",
         "mundo": "https://g1.globo.com/rss/g1/mundo/", "ciencia": "https://g1.globo.com/rss/g1/ciencia-e-saude/",
         "games": "https://g1.globo.com/rss/g1/pop-arte/games/"}


def noticias(tema="geral"):
    t = _J()._normalizar(tema or "geral")
    url = next((v for k, v in FEEDS.items() if k in t), FEEDS["geral"])
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Orion/1.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            raiz = ET.fromstring(r.read())
        titulos = [i.findtext("title", "").strip() for i in raiz.iter("item")][:6]
    except Exception as e:
        return f"Não consegui buscar as notícias agora ({e})."
    return "Manchetes do g1: " + " | ".join(t for t in titulos if t) if titulos else "Não achei manchetes agora."


# ============================================================
#  DITADO
# ============================================================
DITADO = {"ativo": False}
PARAR_DITADO = r"(pronto|terminei|acabou|para de (escrever|digitar)|fim do ditado|encerra(r)? (o )?ditado|chega)"


def iniciar_ditado():
    DITADO["ativo"] = True
    return "Modo ditado ligado. Pode falar que eu escrevo onde o cursor estiver. Diga pronto para parar."


def processar_ditado(texto):
    """Escreve uma fala do ditado. Devolve False quando é para parar."""
    J = _J()
    t = J._normalizar(texto).strip(" .,!?")
    if re.fullmatch(PARAR_DITADO, t):
        DITADO["ativo"] = False
        return False
    chamada = J.separar_comando(texto)
    if chamada is not None:
        texto = chamada
    if re.fullmatch(r"(nova linha|pula (uma )?linha|enter|proxima linha)", t):
        import pyautogui
        pyautogui.press("enter")
        return True
    if texto.strip():
        J.digitar_texto(texto.strip() + " ")
    return True


# ============================================================
#  STATUS DO PC
# ============================================================
def _cpu_uso(intervalo=0.5):
    from ctypes import wintypes
    k = ctypes.windll.kernel32

    def amostra():
        ocioso, kernel, usuario = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        k.GetSystemTimes(ctypes.byref(ocioso), ctypes.byref(kernel), ctypes.byref(usuario))
        return [(f.dwHighDateTime << 32) | f.dwLowDateTime for f in (ocioso, kernel, usuario)]
    a = amostra()
    time.sleep(intervalo)
    b = amostra()
    ocioso, total = b[0] - a[0], (b[1] - a[1]) + (b[2] - a[2])
    return max(0.0, min(100.0, 100.0 * (1 - ocioso / total))) if total else 0.0


def _ram():
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return (m.ullTotalPhys - m.ullAvailPhys) / 2 ** 30, m.ullTotalPhys / 2 ** 30


def _gpu_uso():
    saida = _powershell("(Get-Counter '\\GPU Engine(*engtype_3D)\\Utilization Percentage' -ErrorAction SilentlyContinue)"
                        ".CounterSamples | Measure-Object CookedValue -Sum | ForEach-Object { [math]::Round($_.Sum) }")
    try:
        return min(100, int(float(saida.replace(",", "."))))
    except ValueError:
        return None


def status_pc():
    try:
        cpu = _cpu_uso()
        usada, total = _ram()
    except Exception:
        return "Isso só funciona no Windows."
    partes = [f"Processador em {cpu:.0f}%", f"memória {usada:.1f} de {total:.0f} GB ({usada / total * 100:.0f}%)"]
    gpu = _gpu_uso()
    if gpu is not None:
        partes.append(f"placa de vídeo em {gpu}%")
    discos = []
    for letra in "CDE":
        try:
            u = shutil.disk_usage(f"{letra}:\\")
            discos.append(f"{letra}: {u.free / 2 ** 30:.0f} GB livres")
        except Exception:
            pass
    if discos:
        partes.append("disco " + ", ".join(discos))
    return ", ".join(partes) + "."


def o_que_esta_pesando():
    ram = _powershell("Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 5 | "
                      "ForEach-Object { '{0} ({1:N1} GB)' -f $_.ProcessName, ($_.WorkingSet64 / 1GB) }")
    cpu = _powershell("$n = (Get-CimInstance Win32_ComputerSystem).NumberOfLogicalProcessors; "
                      "(Get-Counter '\\Process(*)\\% Processor Time' -ErrorAction SilentlyContinue).CounterSamples | "
                      "Where-Object { $_.InstanceName -notin '_total','idle' } | Sort-Object CookedValue -Descending | "
                      "Select-Object -First 5 | ForEach-Object { '{0} ({1:N0}%)' -f $_.InstanceName, ($_.CookedValue / $n) }",
                      timeout=30)
    return (f"Mais usando processador agora: {', '.join(cpu.splitlines()) or 'não consegui medir'}. "
            f"Mais usando memória: {', '.join(ram.splitlines()) or 'não consegui medir'}.")


# ============================================================
#  AJUSTES RÁPIDOS DO WINDOWS (sem pedir confirmação)
# ============================================================
_FOCO_IDS = {"desligado": "Microsoft.QuietHoursProfile.Unrestricted_Button",
             "prioridade": "Microsoft.QuietHoursProfile.PriorityOnly_Button",
             "alarmes": "Microsoft.QuietHoursProfile.AlarmsOnly_Button"}


def assistente_de_foco(modo="alarmes"):
    """Muda o Assistente de Foco clicando no botão certo da página (pela automação do Windows) e fecha a página."""
    m = _J()._normalizar(modo or "")
    if any(p in m for p in ("deslig", "desativ", "off", "nenhum", "tira")):
        chave = "desligado"
    elif "prior" in m:
        chave = "prioridade"
    else:
        chave = "alarmes"
    script = r"""
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [Windows.Automation.AutomationElement]
Start-Process 'ms-settings:quiethours'
$janela = $null; $botao = $null
for ($i = 0; $i -lt 40 -and -not $botao; $i++) {
  Start-Sleep -Milliseconds 250
  $cond = New-Object Windows.Automation.PropertyCondition($A::ClassNameProperty, 'ApplicationFrameWindow')
  foreach ($w in $A::RootElement.FindAll([Windows.Automation.TreeScope]::Children, $cond)) {
    if ($w.Current.Name -match 'Configura|Settings|Defini') {
      $janela = $w
      $c2 = New-Object Windows.Automation.PropertyCondition($A::AutomationIdProperty, '__ID__')
      $botao = $w.FindFirst([Windows.Automation.TreeScope]::Descendants, $c2)
      if ($botao) { break }
    }
  }
}
if (-not $botao) { 'NAO_ACHEI'; exit }
$ok = $false
foreach ($p in @([Windows.Automation.SelectionItemPattern]::Pattern, [Windows.Automation.InvokePattern]::Pattern,
                  [Windows.Automation.TogglePattern]::Pattern)) {
  $o = $null
  if ($botao.TryGetCurrentPattern($p, [ref]$o)) {
    if ($o -is [Windows.Automation.SelectionItemPattern]) { $o.Select() }
    elseif ($o -is [Windows.Automation.InvokePattern]) { $o.Invoke() }
    else { $o.Toggle() }
    $ok = $true; break
  }
}
Start-Sleep -Milliseconds 500
$wp = $null
if ($janela.TryGetCurrentPattern([Windows.Automation.WindowPattern]::Pattern, [ref]$wp)) { $wp.Close() }
if ($ok) { 'OK' } else { 'SEM_CLIQUE' }
""".replace("__ID__", _FOCO_IDS[chave])
    try:
        saida = _powershell(script, timeout=30)
    except Exception as e:
        saida = f"erro {e}"
    _J().log(f"assistente de foco -> {chave}: {saida[-60:]}")
    if saida.strip().endswith("OK"):
        return {"desligado": "Assistente de foco desligado.",
                "prioridade": "Assistente de foco ligado: só prioridade.",
                "alarmes": "Assistente de foco ligado: só alarmes."}[chave]
    subprocess.Popen(["cmd", "/c", "start", "", "ms-settings:quiethours"], creationflags=SEM_JANELA)
    return ("Não consegui clicar sozinho (no Windows 11 ele virou 'Não incomodar'). Abri a página do "
            f"Assistente de foco: é só escolher '{chave}'.")


# ---- brilho: monitor de PC (DDC/CI) ou notebook (WMI)
def _monitores_fisicos():
    from ctypes import wintypes

    class PHYSICAL_MONITOR(ctypes.Structure):
        _fields_ = [("handle", wintypes.HANDLE), ("descricao", ctypes.c_wchar * 128)]
    dx = ctypes.WinDLL("dxva2")
    u = ctypes.WinDLL("user32")
    hmons = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    u.EnumDisplayMonitors(None, None, PROC(lambda h, dc, r, l: hmons.append(h) or True), 0)
    fisicos = []
    for h in hmons:
        n = wintypes.DWORD()
        if dx.GetNumberOfPhysicalMonitorsFromHMONITOR(wintypes.HMONITOR(h), ctypes.byref(n)) and n.value:
            arr = (PHYSICAL_MONITOR * n.value)()
            if dx.GetPhysicalMonitorsFromHMONITOR(wintypes.HMONITOR(h), n.value, arr):
                fisicos.append((dx, arr, n.value))
    return fisicos


def brilho(nivel="50"):
    """nivel: 0-100, ou 'mais' / 'menos'."""
    from ctypes import wintypes
    t = _J()._normalizar(str(nivel))
    num = re.search(r"\d+", t)
    relativo = 0 if num else (15 if re.search(r"mais|aument|sobe|\+", t) else -15)
    alvo = max(0, min(100, int(num.group()))) if num else None
    mudou = 0
    try:
        for dx, arr, n in _monitores_fisicos():
            for i in range(n):
                h = arr[i].handle
                mn, atual, mx = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                if dx.GetMonitorBrightness(h, ctypes.byref(mn), ctypes.byref(atual), ctypes.byref(mx)):
                    faixa = max(1, mx.value - mn.value)
                    pct = alvo if alvo is not None else (atual.value - mn.value) * 100 / faixa + relativo
                    pct = max(0, min(100, pct))
                    if dx.SetMonitorBrightness(h, wintypes.DWORD(int(mn.value + faixa * pct / 100))):
                        mudou += 1
                        alvo_final = round(pct)
            dx.DestroyPhysicalMonitors(n, arr)
    except Exception as e:
        _J().log(f"brilho DDC: {e!r}")
    if mudou:
        return f"Brilho em {alvo_final}%."
    # notebook
    pct = alvo if alvo is not None else None
    if pct is None:
        atual = _powershell("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness")
        try:
            pct = max(0, min(100, int(atual.split()[0]) + relativo))
        except (ValueError, IndexError):
            pct = None
    if pct is not None:
        r = _powershell(f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods) | "
                        f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={pct}}} | "
                        "Out-Null; 'OK'")
        if r.endswith("OK"):
            return f"Brilho em {pct}%."
    return ("Seu monitor não deixa mudar o brilho pelo PC (falta o DDC/CI ligado no menu do monitor). "
            "Dá para mudar pelos botões dele.")


def bluetooth(ligar=True):
    estado = "On" if ligar else "Off"
    script = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and
  $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($t, $tipo) { $n = $asTask.MakeGenericMethod($tipo).Invoke($null, @($t)); $n.Wait(-1) | Out-Null; $n.Result }
[Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioAccessStatus, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
Esperar ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
$radios = Esperar ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$bt = $radios | Where-Object { $_.Kind -eq 'Bluetooth' }
if (-not $bt) { 'SEM_BT'; exit }
[Windows.Devices.Radios.RadioState, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
foreach ($b in $bt) { $r = Esperar ($b.SetStateAsync('__ESTADO__')) ([Windows.Devices.Radios.RadioAccessStatus]) }
"$r"
""".replace("__ESTADO__", estado)
    saida = _powershell(script, timeout=30)
    if "SEM_BT" in saida:
        return "Não achei Bluetooth nesse PC."
    if saida.strip().endswith("Allowed"):
        return "Bluetooth ligado." if ligar else "Bluetooth desligado."
    _J().log(f"bluetooth: {saida[-120:]}")
    return "O Windows não deixou mudar o Bluetooth agora. Posso abrir a página do Bluetooth."


def _explorer(nome, valor):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                        0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, nome, 0, winreg.REG_DWORD, valor)
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)          # avisa o Explorer


def extensoes_de_arquivo(mostrar=True):
    _explorer("HideFileExt", 0 if mostrar else 1)
    return ("Pronto, extensões " + ("aparecendo" if mostrar else "escondidas") +
            ". Nas pastas já abertas, aperte F5 para atualizar.")


def arquivos_ocultos(mostrar=True):
    _explorer("Hidden", 1 if mostrar else 2)
    return ("Pronto, arquivos ocultos " + ("aparecendo" if mostrar else "escondidos") +
            ". Nas pastas já abertas, aperte F5 para atualizar.")


def modo_de_jogo(ligar=True):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar") as k:
        winreg.SetValueEx(k, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1 if ligar else 0)
    return "Modo de jogo ligado." if ligar else "Modo de jogo desligado."


def velocidade_do_mouse(nivel="10"):
    """1 a 20 (o padrão do Windows é 10), ou 'mais'/'menos'."""
    t = _J()._normalizar(str(nivel))
    atual = ctypes.c_int()
    ctypes.windll.user32.SystemParametersInfoW(0x70, 0, ctypes.byref(atual), 0)
    num = re.search(r"\d+", t)
    novo = int(num.group()) if num else atual.value + (3 if re.search(r"mais|aument|rapid", t) else -3)
    novo = max(1, min(20, novo))
    ctypes.windll.user32.SystemParametersInfoW(0x71, 0, ctypes.c_void_p(novo), 0x1 | 0x2)
    return f"Velocidade do mouse em {novo} de 20 (o normal é 10)."


def tempo_de_tela(minutos=10, o_que="tela"):
    """Depois de quantos minutos parado a tela desliga (ou o PC suspende). 0 = nunca."""
    num = re.search(r"\d+", str(minutos))
    m = int(num.group()) if num else (0 if "nunca" in _J()._normalizar(str(minutos)) else 10)
    qual = "standby" if "susp" in _J()._normalizar(o_que) or "dorm" in _J()._normalizar(o_que) else "monitor"
    for fonte in ("ac", "dc"):
        subprocess.run(["powercfg", "/change", f"{qual}-timeout-{fonte}", str(m)], capture_output=True,
                       creationflags=SEM_JANELA)
    if not m:
        return "Pronto, o PC não vai mais suspender sozinho." if qual == "standby" else "Pronto, a tela não vai mais desligar sozinha."
    coisa = "o PC suspende" if qual == "standby" else "a tela desliga"
    return f"Pronto, {coisa} depois de {m} minutos parado."


def bloquear_pc():
    ctypes.windll.user32.LockWorkStation()
    return "PC bloqueado."


AJUSTES = {"foco": assistente_de_foco, "brilho": brilho, "bluetooth": bluetooth, "extensoes": extensoes_de_arquivo,
           "arquivos_ocultos": arquivos_ocultos, "modo_de_jogo": modo_de_jogo, "mouse": velocidade_do_mouse,
           "tela_desliga": lambda v: tempo_de_tela(v, "tela"), "pc_suspende": lambda v: tempo_de_tela(v, "suspender"),
           "bloquear": lambda v="": bloquear_pc()}
_LIGA = ("bluetooth", "extensoes", "arquivos_ocultos", "modo_de_jogo")


def ajustar_windows(ajuste, valor=""):
    if ajuste not in AJUSTES:
        return f"Ajuste desconhecido. Opções: {', '.join(AJUSTES)}."
    v = str(valor)
    if ajuste in _LIGA:
        n = _J()._normalizar(v).strip()
        v = bool(re.search(r"mostr|exib|lig|ativ|true|sim|on\b|^1$", n) or not n) and \
            not re.search(r"deslig|desativ|false|\bnao\b|off|escond|^0$", n)
    try:
        return AJUSTES[ajuste](v)
    except Exception as e:
        _J().log(f"ajuste {ajuste}: {e!r}")
        return f"Não consegui fazer esse ajuste ({e})."


def _ajuste_local(t):
    """Frases comuns de ajustes, sem IA. t já vem normalizado."""
    liga = r"(liga|ligar|ativa|ativar|coloca|colocar|poe|bota|acende|habilita)"
    desl = r"(desliga|desligar|desativa|desativar|tira|tirar|apaga|desabilita)"
    foco = r"(o )?(assistente de foco|modo foco|foco|nao perturbe|modo nao perturbe|nao incomodar)"
    if re.fullmatch(rf"{desl} {foco}", t):
        return assistente_de_foco("desligado")
    m = re.fullmatch(rf"{liga} {foco}( (so|somente|apenas|com|em|no|modo)?( (os|as|o|a))? ?(alarmes?|prioridades?))?", t)
    if m:
        return assistente_de_foco("prioridade" if m.group(0).find("prior") >= 0 else "alarmes")
    m = re.fullmatch(r"(coloca |deixa |muda |poe )?(o )?brilho (em|para|pra|no|a) (\d{1,3})( por cento|%)?", t)
    if m:
        return brilho(m.group(4))
    if re.fullmatch(r"(aumenta|sobe|mais) (o )?brilho|brilho (mais alto|maior)", t):
        return brilho("mais")
    if re.fullmatch(r"(diminui|abaixa|baixa|menos) (o )?brilho|brilho (mais baixo|menor)", t):
        return brilho("menos")
    m = re.fullmatch(rf"({liga}|{desl}) (o )?bluetooth", t)
    if m:
        return bluetooth(not re.match(desl, m.group(1)))
    if re.fullmatch(r"(bloqueia|bloquear|trava|travar) (o )?(pc|computador|tela)", t):
        return bloquear_pc()
    m = re.fullmatch(r"(mostra|mostrar|exibe|exibir|esconde|esconder|oculta|ocultar) (as )?extens(oes|ao)( dos arquivos)?", t)
    if m:
        return extensoes_de_arquivo(m.group(1).startswith(("mostr", "exib")))
    m = re.fullmatch(r"(mostra|mostrar|exibe|exibir|esconde|esconder) (os )?arquivos (ocultos|escondidos)", t)
    if m:
        return arquivos_ocultos(m.group(1).startswith(("mostr", "exib")))
    m = re.fullmatch(rf"({liga}|{desl}) (o )?modo (de )?jogo", t)
    if m:
        return modo_de_jogo(not re.match(desl, m.group(1)))
    return None


# ============================================================
#  REGISTRO NO JARVIS
# ============================================================
FUNCOES = {
    "criar_lembrete": criar_lembrete, "listar_lembretes": listar_lembretes, "cancelar_lembrete": cancelar_lembrete,
    "rodar_rotina": rodar_rotina, "listar_rotinas": listar_rotinas,
    "ver_tela": ver_tela,
    "ler_area_de_transferencia": ler_area_de_transferencia, "copiar_texto": copiar_texto,
    "clima": clima, "definir_cidade": definir_cidade, "noticias": noticias,
    "iniciar_ditado": iniciar_ditado,
    "status_pc": status_pc, "o_que_esta_pesando": o_que_esta_pesando,
    "ajustar_windows": ajustar_windows,
}

FERRAMENTAS = [
    _f("criar_lembrete", "Cria um lembrete ou timer. Use em_minutos para 'daqui a X' ou horario (HH:MM) + data opcional.",
       {"texto": {"type": "string", "description": "O que lembrar, ex: 'tirar a pizza do forno'"},
        "em_minutos": {"type": "number"}, "horario": {"type": "string", "description": "ex: 18:30"},
        "data": {"type": "string", "description": "'amanha', 'dd/mm' ou vazio (hoje)"}}, ["texto"]),
    _f("listar_lembretes", "Lista os lembretes marcados.", {}, []),
    _f("cancelar_lembrete", "Cancela lembretes que contenham o trecho (ou 'todos').", {"trecho": {"type": "string"}}, []),
    _f("rodar_rotina", "Roda uma rotina que abre e arruma programas (ex: 'estudo').", {"nome": {"type": "string"}}, ["nome"]),
    _f("listar_rotinas", "Lista as rotinas disponíveis.", {}, []),
    _f("ver_tela", "Tira um print da tela do usuário e responde uma pergunta sobre ela (ex: 'que erro é esse?').",
       {"pergunta": {"type": "string"}}, ["pergunta"]),
    _f("ler_area_de_transferencia", "Lê o texto que o usuário copiou (Ctrl+C).", {}, []),
    _f("copiar_texto", "Coloca um texto na área de transferência (para o usuário colar).",
       {"texto": {"type": "string"}}, ["texto"]),
    _f("clima", "Clima agora, hoje e amanhã. Sem cidade = cidade salva do usuário.",
       {"cidade": {"type": "string"}}, []),
    _f("definir_cidade", "Salva a cidade do usuário (para o clima).", {"cidade": {"type": "string"}}, ["cidade"]),
    _f("noticias", "Manchetes do g1 (geral, tecnologia, economia, politica, mundo, ciencia, games).",
       {"tema": {"type": "string"}}, []),
    _f("iniciar_ditado", "Liga o modo ditado: tudo que o usuário falar é digitado onde o cursor estiver, até 'pronto'.", {}, []),
    _f("status_pc", "Uso de processador, memória, placa de vídeo e espaço em disco agora.", {}, []),
    _f("o_que_esta_pesando", "Os programas que mais estão usando processador e memória agora.", {}, []),
    _f("ajustar_windows", "Faz na hora um ajuste do Windows (sem abrir nada): foco = Assistente de foco "
       "(valor: alarmes, prioridade ou desligado); brilho (0-100, mais, menos); bluetooth (ligar/desligar); "
       "extensoes e arquivos_ocultos (mostrar/esconder); modo_de_jogo (ligar/desligar); mouse (velocidade 1-20, "
       "mais, menos); tela_desliga e pc_suspende (minutos parado, 0 = nunca); bloquear.",
       {"ajuste": {"type": "string", "enum": ["foco", "brilho", "bluetooth", "extensoes", "arquivos_ocultos",
                                               "modo_de_jogo", "mouse", "tela_desliga", "pc_suspende", "bloquear"]},
        "valor": {"type": "string"}}, ["ajuste"]),
]

GRUPOS = {
    "lembretes": (r"lembr|avis[ae]|alarme|timer|cronometro|daqui|minutos|despert|\bas \d",
                  ["criar_lembrete", "listar_lembretes", "cancelar_lembrete"]),
    "rotinas": (r"rotina|modo |estud", ["rodar_rotina", "listar_rotinas"]),
    "tela": (r"tela|vendo|esse erro|isso aqui|o que e isso|olha (isso|aqui|a)|print", ["ver_tela"]),
    "transferencia": (r"copi|colei|area de transferencia|traduz|resum|corrig|explica (isso|esse|o que)",
                      ["ler_area_de_transferencia", "copiar_texto"]),
    "clima": (r"clima|tempo|chov|chuva|temperatura|calor|frio|graus|previsao|guarda.?chuva|cidade|moro",
              ["clima", "definir_cidade"]),
    "noticias": (r"noticia|novidade|aconteceu|manchete", ["noticias"]),
    "ditado": (r"ditad|escreve o que|digita o que|vou falar e (voce|vc) (escreve|digita)", ["iniciar_ditado"]),
    "ajustes": (r"foco|perturb|incomodar|notifica|brilho|bluetooth|extens|ocult|modo (de )?jogo|mouse|cursor|"
                r"bloque|trava (o )?(pc|computador|tela)|desliga a tela|tela deslig|suspend|dormir|hibern|"
                r"configura", ["ajustar_windows"]),
    "status": (r"como (ta|esta) (o )?(meu )?(pc|computador)|status|cpu|processador|memoria|\bram\b|gpu|placa de video|"
               r"lento|travando|pesad|disco|espaco", ["status_pc", "o_que_esta_pesando"]),
}

SIMPLES = {"criar_lembrete", "cancelar_lembrete", "rodar_rotina", "ver_tela", "copiar_texto", "clima",
           "definir_cidade", "iniciar_ditado", "status_pc", "ajustar_windows"}

REGRAS = ("Assistente de foco, brilho, bluetooth, extensões, arquivos ocultos, modo de jogo, mouse, tempo de tela e "
          "bloquear o PC: use ajustar_windows e FAÇA (não abra a página). "
          "Lembretes/timers: use criar_lembrete (em_minutos ou horario). "
          "Texto copiado: leia com ler_area_de_transferencia; se pedirem para traduzir/resumir/corrigir, faça e copie o "
          "resultado com copiar_texto, dizendo só que copiou. "
          "Notícias: resuma 3 manchetes em uma frase cada.")


def comando_local(t):
    """Atalhos sem IA. t já vem normalizado."""
    ajuste = _ajuste_local(t)
    if ajuste:
        return ajuste
    if re.fullmatch(r"(modo|rotina( de)?) estudo|hora de estudar|vamos estudar|bora estudar", t):
        return rodar_rotina("estudo")
    if re.fullmatch(r"(como (ta|esta) (o )?meu (pc|computador)|status do (pc|computador))", t):
        return status_pc()
    return None
