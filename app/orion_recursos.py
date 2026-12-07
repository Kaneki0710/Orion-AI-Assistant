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
    "status": (r"como (ta|esta) (o )?(meu )?(pc|computador)|status|cpu|processador|memoria|\bram\b|gpu|placa de video|"
               r"lento|travando|pesad|disco|espaco", ["status_pc", "o_que_esta_pesando"]),
}

SIMPLES = {"criar_lembrete", "cancelar_lembrete", "rodar_rotina", "ver_tela", "copiar_texto", "clima",
           "definir_cidade", "iniciar_ditado", "status_pc"}

REGRAS = ("Lembretes/timers: use criar_lembrete (em_minutos ou horario). "
          "Texto copiado: leia com ler_area_de_transferencia; se pedirem para traduzir/resumir/corrigir, faça e copie o "
          "resultado com copiar_texto, dizendo só que copiou. "
          "Notícias: resuma 3 manchetes em uma frase cada.")


def comando_local(t):
    """Atalhos sem IA. t já vem normalizado."""
    if re.fullmatch(r"(modo|rotina( de)?) estudo|hora de estudar|vamos estudar|bora estudar", t):
        return rodar_rotina("estudo")
    if re.fullmatch(r"(como (ta|esta) (o )?meu (pc|computador)|status do (pc|computador))", t):
        return status_pc()
    return None
