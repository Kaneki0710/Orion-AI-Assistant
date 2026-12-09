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
    """Quando avisar. Usa o mesmo jeito de ler dia/hora da agenda; nunca devolve horário que já passou."""
    agora = datetime.datetime.now()
    try:
        if em_minutos and float(em_minutos) > 0:
            return agora + datetime.timedelta(minutes=float(em_minutos))
    except (TypeError, ValueError):
        return None
    ex = _J().EXTRAS
    hora, certo = ex._hora(horario) if horario else (None, False)
    dia = ex._dia(data)
    if not hora or not dia:
        return None
    alvo = datetime.datetime.combine(dia, hora)
    if alvo <= agora and not certo and hora.hour < 12 and alvo + datetime.timedelta(hours=12) > agora:
        alvo += datetime.timedelta(hours=12)           # "às 2" e já passou das 2h da manhã: 14h
    elif alvo <= agora and certo and not ex._sem_acento(data):
        alvo += datetime.timedelta(days=1)             # "às 8h" sem dia e já passou: amanhã
    return alvo if alvo > agora else None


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
        return "NÃO SALVEI: não entendi quando ou esse horário já passou. Pergunte daqui a quanto tempo ou que horas."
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
    img.thumbnail((1152, 1152))          # menor = bem menos tokens (o plano grátis tem limite por minuto)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=72)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def ver_tela(pergunta="O que tem na minha tela?"):
    try:
        imagem = _print_da_tela()
    except Exception as e:
        return f"Não consegui tirar o print da tela ({e})."
    pedido = ("Esta é a tela do PC Windows do usuário. Responda em português do Brasil, em no máximo 3 frases curtas "
              "(a resposta será falada em voz alta, sem markdown). Se for um erro, diga a causa provável e como resolver. "
              f"Pergunta: {pergunta}")
    return analisar_imagem(imagem, pedido, "tela")


def analisar_imagem(imagem, pedido, nome="imagem"):
    """Manda uma imagem (data URL) para o modelo com visão. Usado pela tela e pela webcam."""
    J = _J()
    msgs = [{"role": "user", "content": [{"type": "text", "text": pedido},
                                         {"type": "image_url", "image_url": {"url": imagem}}]}]
    espera_minima = None
    for provedor, modelo in config.MODELOS_VISAO:
        base, chave = J.PROVEDORES.get(provedor, (None, ""))
        if not chave:
            continue
        for tentativa in range(2):
            try:
                r = J._requisicao("/chat/completions", json.dumps(
                    {"model": modelo, "messages": msgs, "max_tokens": 400, "temperature": 0.3}).encode("utf-8"),
                    "application/json", base, chave)
                texto = J._limpar_resposta(r["choices"][0]["message"].get("content") or "", modelo)
                if texto:
                    J.log(f"{nome} com {modelo}")
                    return texto
                break
            except Exception as e:
                msg = str(e)
                J.log(f"{nome}: {modelo} falhou: {msg[:500]}")
                if "rate limit" in msg.lower() or "429" in msg:
                    espera = J._espera_do_erro(msg)
                    espera_minima = espera if espera_minima is None else min(espera, espera_minima)
                    if tentativa == 0 and espera <= 12:          # limite por minuto: espera um pouco e tenta de novo
                        time.sleep(espera + 0.5)
                        continue
                break
    if espera_minima is not None:
        quando = "um minutinho" if espera_minima <= 90 else f"uns {round(espera_minima / 60)} minutos"
        return f"O modelo que enxerga imagens atingiu o limite grátis. Tenta de novo daqui a {quando}."
    return "Não consegui analisar a imagem agora (os modelos com visão estão indisponíveis)."


# ============================================================
#  ÁREA DE TRANSFERÊNCIA
# ============================================================
def ler_area_de_transferencia():
    texto = _powershell("Get-Clipboard -Raw")
    if not texto:
        return "A área de transferência está vazia (ou não tem texto)."
    return "Texto copiado:\n" + (texto if len(texto) <= 6000 else texto[:6000] + "\n...[cortado]")


def copiar_texto(texto):
    subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $env:ORION_TEXTO"], timeout=15,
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
#  PERGUNTAR AO CLAUDE (app do Claude para computador)
# ============================================================
def _claude_instalado():
    """O app do Claude registra o link claude:// no Windows quando é instalado."""
    try:
        import winreg
        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_CLASSES_ROOT):
            try:
                with winreg.OpenKey(raiz, r"Software\Classes\claude" if raiz == winreg.HKEY_CURRENT_USER else "claude"):
                    return True
            except OSError:
                continue
    except ImportError:
        pass
    return False


def _janela_do_claude():
    J = _J()
    return next((j for j in J._janelas() if j[2] == "claude"), None)


def _enviar_no_claude(janela_antes, segundos=15):
    """Espera o app do Claude abrir com a pergunta e aperta Enter (só se a janela em foco for mesmo o Claude)."""
    J = _J()
    fim = time.time() + segundos
    while time.time() < fim:
        time.sleep(0.5)
        try:
            ctypes_, wintypes, u, k = J._win()
            frente = u.GetForegroundWindow()
            j = _janela_do_claude()
            if j and frente and int(frente) == j[0]:
                time.sleep(2.0 if janela_antes is None else 1.2)      # deixa a conversa nova carregar
                if int(u.GetForegroundWindow() or 0) != j[0]:
                    return False
                import pyautogui
                pyautogui.press("enter")
                return True
        except Exception as e:
            J.log(f"enviar no Claude: {e!r}")
            return False
    return False


def perguntar_ao_claude(pergunta, onde="chat", pasta="", enviar=True):
    """Abre o app do Claude numa conversa nova com a pergunta (e envia). onde='code' abre no Claude Code."""
    J = _J()
    pergunta = (pergunta or "").strip()
    q = urllib.parse.quote(pergunta[:12000], safe="")
    codigo = "code" in J._normalizar(onde or "")
    if not _claude_instalado():
        if codigo:
            url = "https://claude.ai/code" + (f"?q={q}" if q else "")
        else:
            url = "https://claude.ai/new" + (f"?q={q}" if q else "")
        subprocess.Popen(["cmd", "/c", "start", "", url], creationflags=SEM_JANELA)
        return ("Não achei o app do Claude instalado, então abri o Claude no navegador"
                + (" com a sua pergunta." if pergunta else "."))
    if codigo:
        url = "claude://code/new"
        extras = []
        if q:
            extras.append(f"q={q}")
        if pasta:
            try:
                extras.append("folder=" + urllib.parse.quote(str(J._resolver(pasta)), safe=""))
            except Exception:
                pass
        url += ("?" + "&".join(extras)) if extras else ""
    else:
        url = "claude://claude.ai/new" + (f"?q={q}" if q else "")
    antes = _janela_do_claude()
    os.startfile(url)
    J.log(f"abriu o Claude ({'code' if codigo else 'chat'}): {pergunta[:80]}")
    if not pergunta:
        return "Abri o Claude."
    if enviar and getattr(config, "CLAUDE_ENVIAR_SOZINHO", True):
        if _enviar_no_claude(antes):
            return "Pronto, perguntei pro Claude. A resposta está aparecendo lá."
        return "Abri o Claude com a sua pergunta escrita, é só apertar Enter."
    return "Abri o Claude com a sua pergunta escrita, é só revisar e enviar."


def _claude_local(t, original=""):
    m = re.fullmatch(r"(?:pergunta|pergunte|pede|peca|fala|manda|pesquisa|ve|veja|consulta) (?:pro|pra|para o|ao|no|com o) "
                     r"claude( code)?(?: (?:que|se|sobre|pra|para|como|o que|qual|quais|quanto|por que|porque|isso))?(?: (.+))?", t)
    if m:
        texto = m.group(2) or ""
        if original:      # usa o texto original (com acentos e pontuação) para a pergunta
            o = re.search(r"claude(?: code)?[\s,:]*(?:que |se |sobre |pra |para )?(.+)$", original, re.I | re.S)
            if o:
                texto = o.group(1).strip()
        return perguntar_ao_claude(texto, "code" if m.group(1) else "chat")
    if re.fullmatch(r"(abre|abrir|abra|inicia|liga) (o )?claude( code)?", t):
        return perguntar_ao_claude("", "code" if t.endswith("code") else "chat")
    return None


# ============================================================
#  MÚSICA (YouTube, de graça; continua tocando parecidas, igual Alexa)
# ============================================================
def _primeiro_video(busca):
    req = urllib.request.Request(
        "https://www.youtube.com/results?search_query=" + urllib.parse.quote(busca),
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/131.0 Safari/537.36", "Accept-Language": "pt-BR,pt;q=0.9"})
    with urllib.request.urlopen(req, timeout=10) as r:
        html = r.read().decode("utf-8", errors="replace")
    # o primeiro vídeo de verdade da lista (pula anúncios e shorts), com o título dele
    v = re.search(r'"videoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})".{0,3000}?"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"',
                  html, re.S)
    if v:
        try:
            titulo = json.loads(f'"{v.group(2)}"')
        except ValueError:
            titulo = ""
        return v.group(1), titulo
    m = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
    return (m.group(1) if m else None), ""


def tocar_musica(pedido="", onde=""):
    """Toca uma música/artista/playlist. YouTube (padrão, toca sozinho e segue com parecidas) ou Spotify."""
    J = _J()
    pedido = (pedido or "").strip() or getattr(config, "MUSICA_PADRAO", "músicas mais tocadas Brasil")
    lugar = J._normalizar(onde or getattr(config, "MUSICA_ONDE", "youtube"))
    if "spotify" in lugar:
        try:
            os.startfile("spotify:search:" + urllib.parse.quote(pedido))
            return f"Abri a busca de {pedido} no Spotify, é só dar play no primeiro resultado."
        except OSError:
            return "Não achei o Spotify instalado. Quer que eu toque no YouTube?"
    try:
        video, titulo = _primeiro_video(pedido)
    except Exception as e:
        J.log(f"música: busca falhou: {e!r}")
        video, titulo = None, ""
    if not video:
        subprocess.Popen(["cmd", "/c", "start", "", "https://www.youtube.com/results?search_query="
                          + urllib.parse.quote(pedido)], creationflags=SEM_JANELA)
        return f"Não consegui dar play direto, então abri a busca de {pedido} no YouTube."
    if "music" in lugar:
        url = f"https://music.youtube.com/watch?v={video}&list=RDAMVM{video}"
    else:
        url = f"https://www.youtube.com/watch?v={video}&list=RD{video}"      # mix: segue tocando parecidas
    subprocess.Popen(["cmd", "/c", "start", "", url], creationflags=SEM_JANELA)
    J.log(f"tocando: {pedido} -> {titulo} ({video})")
    curto = re.split(r"\s[|(\[]|\s-\s(?:clipe|video|ao vivo|official|oficial)", titulo, flags=re.I)[0].strip() if titulo else ""
    return f"Tocando {curto[:70]}." if curto else f"Tocando {pedido}."


def _tecla_midia(tecla):
    import pyautogui
    pyautogui.press(tecla)


def _musica_local(t, original=""):
    if re.fullmatch(r"(pausa|pause|pausar|para|parar)( a| o)? (musica|som|video|isso)|pausa", t):
        _tecla_midia("playpause")
        return "Pausei."
    if re.fullmatch(r"(continua|continuar|volta|despausa|solta)( a| o)? (musica|som|video)|play|despausa", t):
        _tecla_midia("playpause")
        return "Continuando."
    if re.fullmatch(r"(proxima|pula|passa|avanca)( a| essa| esta)?( musica| faixa)?|proxima musica", t):
        _tecla_midia("nexttrack")
        return "Próxima."
    if re.fullmatch(r"(volta|anterior)( a)? (musica|faixa)( anterior)?|musica anterior", t):
        _tecla_midia("prevtrack")
        return "Voltando."
    m = re.fullmatch(r"(?:toca|toque|tocar|play|(?:coloca|coloque|bota|poe|ponha) (?:pra tocar|para tocar)|"
                     r"(?:coloca|coloque|bota|poe|ponha) (?:uma |um |a |o |as |os )?"
                     r"(?:musica|musicas|som|playlist|album)|(?:quero|vamos|bora) ouvir)"
                     r"(?: (?:uma|um|a|o|as|os|alguma|algum))?(?: (?:musica|musicas|som|playlist|album|mix|cancao))?"
                     r"(?: (?:de|do|da|dos|das|chamada|chamado))?(?: (.+?))?"
                     r"(?: (?:no|na|pelo|pela) (youtube music|youtube|spotify))?", t)
    if not m:
        return None
    pedido = (m.group(1) or "").strip()
    if pedido in ("coisa", "alguma coisa", "qualquer coisa", "algo", "musica", "uma musica", "som", "qualquer", "ai"):
        pedido = ""
    return tocar_musica(pedido, m.group(2) or "")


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
    "ajustar_windows": ajustar_windows, "perguntar_ao_claude": perguntar_ao_claude,
    "tocar_musica": tocar_musica,
}

FERRAMENTAS = [
    _f("criar_lembrete", "Cria um lembrete ou timer. Use em_minutos para 'daqui a X' ou horario (HH:MM) + data opcional.",
       {"texto": {"type": "string", "description": "O que lembrar, ex: 'tirar a pizza do forno'"},
        "em_minutos": {"type": "number"}, "horario": {"type": "string", "description": "como o usuário disse, com o período se ele falou: "
                                                                "'18:30', '2 da tarde'"},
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
    _f("tocar_musica", "Toca música (artista, música, gênero, playlist) no YouTube (padrão, segue tocando parecidas) "
       "ou Spotify. Pedido vazio = músicas populares. Para pausar/pular use atalho (pausar_continuar_midia, proxima_midia).",
       {"pedido": {"type": "string"}, "onde": {"type": "string", "enum": ["youtube", "youtube music", "spotify"]}}, []),
    _f("perguntar_ao_claude", "Abre o app do Claude (outra IA, da Anthropic) numa conversa nova com a pergunta do "
       "usuário e envia. Use quando ele pedir para perguntar/pedir algo AO CLAUDE. onde='code' abre no Claude Code "
       "(para programar; pasta opcional). Passe a pergunta completa, nas palavras dele.",
       {"pergunta": {"type": "string"}, "onde": {"type": "string", "enum": ["chat", "code"]},
        "pasta": {"type": "string"}}, ["pergunta"]),
]

GRUPOS = {
    "claude": (r"claude", ["perguntar_ao_claude"]),
    "musica": (r"toca|tocar|toque|musica|cancao|playlist|album|ouvir|spotify|youtube|cantor|banda|\bsom\b",
               ["tocar_musica"]),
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
           "definir_cidade", "iniciar_ditado", "status_pc", "ajustar_windows", "perguntar_ao_claude", "tocar_musica"}

REGRAS = ("Assistente de foco, brilho, bluetooth, extensões, arquivos ocultos, modo de jogo, mouse, tempo de tela e "
          "bloquear o PC: use ajustar_windows e FAÇA (não abra a página). "
          "Lembretes/timers: use criar_lembrete (em_minutos ou horario). "
          "Texto copiado: leia com ler_area_de_transferencia; se pedirem para traduzir/resumir/corrigir, faça e copie o "
          "resultado com copiar_texto, dizendo só que copiou. "
          "Notícias: resuma 3 manchetes em uma frase cada.")


def comando_local(t, original=""):
    """Atalhos sem IA. t já vem normalizado; original é a fala como veio (com acentos)."""
    claude = _claude_local(t, original)
    if claude:
        return claude
    musica = _musica_local(t, original)
    if musica:
        return musica
    ajuste = _ajuste_local(t)
    if ajuste:
        return ajuste
    if re.fullmatch(r"(modo|rotina( de)?) estudo|hora de estudar|vamos estudar|bora estudar", t):
        return rodar_rotina("estudo")
    if re.fullmatch(r"(como (ta|esta) (o )?meu (pc|computador)|status do (pc|computador))", t):
        return status_pc()
    return None
