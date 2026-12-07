"""
Visual "Galáxia" do Orion (opcional, ligado em Configurações > Aparência).

Sem bolinha: uma galáxia espiral inclinada que gira devagar e pulsa com a sua voz
(quando ele ouve) e com a voz dele (quando fala). Desenhada com Pillow numa janela
transparente de verdade do Windows (cada pixel com a sua transparência), então o
brilho se mistura com o que está atrás, sem borda e sem fundo.
"""
import math
import random

from PIL import Image, ImageDraw, ImageFont

from orion_tema import mistura

INCLINACAO = -0.32      # radianos: a galáxia fica um pouco "deitada" e torta
ACHATAMENTO = 0.42      # 1 = vista de cima; menor = mais de lado
NIVEIS = 6              # níveis de brilho pré-desenhados de cada estrela


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _brilho(tam, cor, forca=1.0, nitidez=2.2):
    """Uma estrela com brilho suave em volta (imagem RGBA pequena)."""
    tam = max(3, int(tam)) | 1
    mascara = Image.radial_gradient("L").resize((tam, tam), Image.BILINEAR)
    # radial_gradient: 0 no centro, 255 na borda -> inverte e deixa o miolo mais forte
    # (o gradiente vai de 0 no centro a 128 na borda do quadrado; além disso = transparente)
    mascara = mascara.point(lambda v: int(255 * forca * max(0.0, 1 - v / 128) ** nitidez))
    img = Image.new("RGBA", (tam, tam), _rgb(cor) + (0,))
    img.putalpha(mascara)
    return img


def _fonte(tamanho):
    for nome in ("segoeui.ttf", "seguisb.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(tamanho)


def _suave(p):
    """ease-out cúbico (0..1)."""
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


class Galaxia:
    def __init__(self):
        self.s = None

    # ---------- montagem (uma vez por tamanho/tema) ----------
    def construir(self, s, T):
        self.s, self.T = s, T
        self.R = 58 * s                                     # mesmo "tamanho" do orb clássico
        self.Rg = self.R * 1.75                             # raio da galáxia
        self.W = int(max(2 * self.Rg + 30, 330 * min(s, 1.2)))
        self.cx = self.W / 2
        self.cy = self.Rg * 0.62 + 10 * s + 8
        self.topo_legenda = int(self.cy + self.Rg * 0.55 + 6 * s)
        self.H = int(self.topo_legenda + 12 + 150 * min(s, 1.4))
        rnd = random.Random(11)

        # paleta do centro (quente) para a borda (fria)
        paleta = [mistura("#ffffff", T["quente"], 0.35), T["quente"], mistura(T["quente"], T["acento"], 0.5),
                  T["acento"], mistura(T["acento"], T["fria"], 0.5), T["fria"], mistura(T["fria"], T["acento2"], 0.4),
                  mistura(T["estrela"], T["fria"], 0.3)]
        self.paleta = paleta
        tamanhos = [5 * s, 8 * s, 12 * s, 17 * s]
        self.sprites = [[[_brilho(tm, cor, forca=(k + 1) / NIVEIS) for k in range(NIVEIS)]
                         for tm in tamanhos] for cor in paleta]
        self.clarao = [_brilho(26 * s, paleta[0], forca=(k + 1) / NIVEIS, nitidez=2.6) for k in range(NIVEIS)]

        # estrelas: braços espirais + bojo no meio + poeira solta
        self.estrelas = []
        for _ in range(170):                                # braços
            braco = rnd.randrange(2)
            r = 0.12 + 0.88 * rnd.random() ** 0.8
            ang = braco * math.pi + 2.6 * math.log(r / 0.12) + rnd.gauss(0, 0.22 + 0.12 * r)
            self._nova(rnd, r, ang, len(paleta))
        for _ in range(55):                                 # bojo
            self._nova(rnd, abs(rnd.gauss(0, 0.13)) + 0.02, rnd.uniform(0, 2 * math.pi), 3)
        for _ in range(45):                                 # poeira entre os braços
            self._nova(rnd, rnd.uniform(0.2, 1.05), rnd.uniform(0, 2 * math.pi), len(paleta), fraca=True)

        # névoa e sombra: fixas, já recortadas e em vários brilhos (nada disso é refeito a cada quadro)
        nevoa = _brilho(self.Rg * 2.3, mistura(T["neb"][1], T["acento"], 0.35), forca=0.30, nitidez=1.3)
        nevoa = nevoa.resize((int(self.Rg * 2.3), max(3, int(self.Rg * 2.3 * ACHATAMENTO))), Image.BILINEAR)
        nevoa = nevoa.rotate(math.degrees(-INCLINACAO), resample=Image.BICUBIC, expand=True)
        sombra = _brilho(self.Rg * 2.7, T["painel"], forca=0.62, nitidez=0.9)
        sombra = sombra.resize((int(self.Rg * 2.7), max(3, int(self.Rg * 2.7 * (ACHATAMENTO + 0.12)))), Image.BILINEAR)
        sombra = sombra.rotate(math.degrees(-INCLINACAO), resample=Image.BICUBIC, expand=True)
        self.sombra = self._recorte(sombra)
        alfa = nevoa.getchannel("A")
        self.nevoas = []
        for k in range(6):                                   # 6 intensidades da névoa
            n = nevoa.copy()
            fator = 0.8 + 0.9 * k / 5
            n.putalpha(alfa.point(lambda v, f=fator: min(255, int(v * f))))
            self.nevoas.append(self._recorte(n))
        self.nucleos = [_brilho(self.R * (0.55 + 0.75 * k / 7), paleta[0], forca=0.55 + 0.45 * k / 7, nitidez=1.8)
                        for k in range(8)]
        self.explosao = [_brilho(self.R * (0.8 + 2.2 * k / 5), "#ffffff", forca=0.9 - 0.12 * k, nitidez=1.5)
                         for k in range(6)]
        self.lua = [_brilho(9 * s, T["acento2"], forca=(k + 1) / NIVEIS) for k in range(NIVEIS)]
        self.anel = [_brilho(7 * s, T["acento"], forca=(k + 1) / NIVEIS) for k in range(NIVEIS)]
        self.anel_quente = [_brilho(7 * s, T["quente"], forca=(k + 1) / NIVEIS) for k in range(NIVEIS)]
        self.ondas = []                  # (início, tipo) tipo: "sai" (falando/chegada) ou "entra" (ouvindo)
        self.ultima_onda = 0.0
        self.fonte1, self.fonte2 = _fonte(max(11, int(12 * min(s, 1.4)))), _fonte(max(12, int(13 * min(s, 1.4))))
        self._leg_layout = (None, None)
        self._leg_cache = (None, None)
        self._leg_desde = 0.0
        self.rot = 0.0
        self.vel = 0.12
        self.brilho_modo = 1.0
        self.t_ant = None
        self.cheguei = False
        self.n_ant = 0.0
        self.custo = 0.0                 # tempo médio por quadro (para aliviar em PC lento)

    def _recorte(self, img):
        """Pré-recorta uma camada centralizada no núcleo para caber na imagem (colar vira só um alpha_composite)."""
        w, h = img.size
        px, py = int(self.cx - w / 2), int(self.cy - h / 2)
        fx, fy = max(0, -px), max(0, -py)
        img = img.crop((fx, fy, min(w, self.W - px), min(h, self.H - py)))
        return img, (max(0, px), max(0, py))

    def _nova(self, rnd, r, ang, cores, fraca=False):
        cor = min(len(self.paleta) - 1, int(r * (cores - 1) + rnd.uniform(-0.6, 0.6)) if cores > 3 else rnd.randrange(cores))
        cor = max(0, cor)
        tam = 0 if fraca else rnd.choices((0, 1, 2, 3), (55, 28, 12, 5))[0]
        self.estrelas.append([r, ang, cor, tam, rnd.uniform(0.35, 1.0) * (0.45 if fraca else 1.0),
                              rnd.uniform(0, 6.3), rnd.uniform(0.6, 1.6), fraca])

    def _ponto(self, r, ang, rot, esc):
        x = math.cos(ang + rot) * r * self.Rg * esc
        y = math.sin(ang + rot) * r * self.Rg * esc * ACHATAMENTO
        ci, si = math.cos(INCLINACAO), math.sin(INCLINACAO)
        return self.cx + x * ci - y * si, self.cy + x * si + y * ci, math.sin(ang + rot)

    def _colar(self, img, sprite, x, y):
        w, h = sprite.size
        px, py = int(x - w / 2), int(y - h / 2)
        if px < 0 or py < 0 or px + w > self.W or py + h > self.H:
            return
        img.alpha_composite(sprite, (px, py))

    # ---------- um quadro ----------
    def desenhar(self, t, modo, nivel, escala, l1="", l2="", entrada=1.0, saida=0.0, revelar=1.0):
        """entrada/saida: 0..1 das animações de abrir e fechar. revelar: quanto da resposta já foi falado."""
        import time as _t
        t0 = _t.perf_counter()
        dt = 0.033 if self.t_ant is None else max(0.0, min(0.1, t - self.t_ant))
        self.t_ant = t
        n = max(0.0, min(1.0, nivel))
        # velocidade e brilho mudam suavemente entre os modos (nada de "pulo")
        alvo_vel = {"pensando": 1.25, "ouvindo": 0.22 + 0.5 * n, "falando": 0.3 + 0.35 * n}.get(modo, 0.12)
        self.vel += (alvo_vel - self.vel) * min(1.0, dt * 4)
        forma = _suave(entrada)                               # abrir: big bang girando do centro para fora
        some = saida ** 1.6                                   # fechar: implode girando para o núcleo
        self.rot += self.vel * dt + (1 - forma) * dt * 5 + some * dt * 9
        img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        presenca = forma * (1 - some)

        if presenca > 0.05:
            camada, pos = self.sombra
            img.alpha_composite(camada, pos)
        if presenca > 0.4:
            camada, pos = self.nevoas[min(5, int(n * 6))]
            img.alpha_composite(camada, pos)

        # estrelas
        leve = self.custo > 0.018                             # PC sofrendo: pula a poeira
        respira = 1 + 0.10 * n
        for r, ang, cor, tam, base, fase, vel, fraca in self.estrelas:
            if fraca and leve:
                continue
            # cada estrela chega/vai com um pequeno atraso conforme a distância do centro
            f_in = _suave(forma * 1.35 - r * 0.35)
            f_out = min(1.0, max(0.0, some * 1.4 - (1 - r) * 0.4))
            raio = r * f_in * (1 - f_out) * respira
            giro = (1 - f_in) * 2.4 - f_out * 2.0
            if modo == "falando":                         # cada palavra empurra as estrelas pra fora
                raio *= 1 + 0.06 * n * math.sin(fase + t * 6)
            x, y, frente = self._ponto(raio, ang + giro, self.rot, escala)
            b = base * (0.75 + 0.25 * math.sin(t * vel * 2 + fase)) * (0.82 + 0.18 * frente)
            if modo == "falando":                         # ondas de luz saindo do centro pelos braços
                b *= 0.55 + 1.2 * n * (0.5 + 0.5 * math.sin(r * 11 - t * 8))
            elif modo == "ouvindo":                       # ondas entrando (ele "puxa" a sua voz)
                b *= 0.6 + 1.0 * n * (0.6 + 0.4 * math.sin(r * 9 + t * 7))
            elif modo == "pensando":
                b *= 0.7 + 0.45 * (0.5 + 0.5 * math.sin(ang * 2 + t * 5))
            b *= 1 + (1 - f_in) * 1.5 + f_out * 1.2            # brilham mais enquanto voam
            k = max(0, min(NIVEIS - 1, int(b * NIVEIS)))
            self._colar(img, self.sprites[cor][tam][k], x, y)
            # brilho ocasional (estrela "piscando forte")
            if tam >= 2 and not fraca and math.sin(t * 0.7 * vel + fase * 7) > 0.985:
                self._colar(img, self.clarao[min(NIVEIS - 1, 2 + int(3 * n))], x, y)

        # explosão de luz no núcleo ao abrir e ao fechar
        flash = max((1 - forma) * min(1.0, entrada * 6), some * (1 - some) * 4)
        if flash > 0.05:
            self._colar(img, self.explosao[min(5, int(flash * 6))], self.cx, self.cy)

        # núcleo: pulsa com a voz; ao pensar, bate num ritmo
        pulso = n if modo != "pensando" else 0.35 + 0.3 * (0.5 + 0.5 * math.sin(t * 6))
        kn = int((0.25 + 0.75 * pulso) * presenca * (len(self.nucleos) - 1) + 0.5)
        self._colar(img, self.nucleos[max(0, min(len(self.nucleos) - 1, kn))], self.cx, self.cy)

        # ondas: chegada, a cada "batida" da voz dele (sai) e com a sua voz (entra)
        if entrada >= 0.85 and not self.cheguei:
            self.cheguei = True
            self.ondas += [(t, "sai"), (t - 0.12, "sai")]
        if entrada < 0.1:
            self.cheguei = False
        if t - self.ultima_onda > 0.28:
            if modo == "falando" and n > 0.7 and self.n_ant <= 0.7:
                self.ondas.append((t, "sai"))
                self.ultima_onda = t
            elif modo == "ouvindo" and n > 0.3:
                self.ondas.append((t, "entra"))
                self.ultima_onda = t
        self.n_ant = n
        self.ondas = [o for o in self.ondas if t - o[0] < 1.2][-3:]
        for inicio, tipo in self.ondas:
            idade = max(0.0, (t - inicio) / 1.2)
            if tipo == "sai":
                raio, sprites = 0.12 + 1.0 * _suave(idade), self.anel_quente
            else:
                raio, sprites = 1.1 - 0.95 * _suave(idade), self.anel
            k = max(0, min(NIVEIS - 1, int((1 - idade) ** 2 * NIVEIS)))
            pontos = 44
            for i in range(pontos):
                x, y, _ = self._ponto(raio, 2 * math.pi * i / pontos, self.rot * 0.5, escala)
                self._colar(img, sprites[k], x, y)

        # cometas com rastro girando enquanto pensa
        if modo == "pensando" and presenca > 0.5:
            for i in range(3):
                for rastro in range(6):
                    x, y, _ = self._ponto(0.42 + 0.05 * i, t * 3.4 + i * 2.094 - rastro * 0.11, 0, escala)
                    self._colar(img, self.lua[max(0, NIVEIS - 1 - rastro)], x, y)

        # legenda (aparece subindo e o texto acende conforme ele fala)
        if (l1 or l2) and presenca > 0.3:
            leg = self._legenda(l1, l2, revelar, t)
            if leg is not None:
                p = _suave((t - self._leg_desde) / 0.28)
                if p < 1 or some > 0:
                    leg = leg.copy()
                    leg.putalpha(leg.getchannel("A").point(lambda v, f=p * (1 - some): int(v * f)))
                img.alpha_composite(leg, (0, self.topo_legenda + int((1 - p) * 10)))
        self.custo = self.custo * 0.9 + (_t.perf_counter() - t0) * 0.1
        return img

    def _quebrar(self, texto, fonte, largura):
        linhas, atual = [], ""
        for palavra in texto.split():
            teste = (atual + " " + palavra).strip()
            if fonte.getlength(teste) <= largura or not atual:
                atual = teste
            else:
                linhas.append(atual)
                atual = palavra
        if atual:
            linhas.append(atual)
        if len(linhas) > 4:                                   # cabe no máximo 4 linhas: corta com reticências
            linhas = linhas[:4]
            linhas[3] = linhas[3].rstrip(" .,") + "…"
        return linhas

    def _legenda(self, l1, l2, revelar=1.0, t=0.0):
        if self._leg_layout[0] != (l1, l2):                  # texto novo: refaz o layout e anima a entrada
            if not self._leg_layout[0] or self._leg_layout[0][1] != l2:
                self._leg_desde = t
            self._leg_layout = ((l1, l2), self._montar_layout(l1, l2))
        total = len(l2)
        mostrar = total if revelar >= 1 else int(total * max(0.0, revelar))
        chave = ((l1, l2), mostrar)
        if self._leg_cache[0] == chave:
            return self._leg_cache[1]
        camada = self._desenhar_legenda(self._leg_layout[1], mostrar)
        self._leg_cache = (chave, camada)
        return camada

    def _montar_layout(self, l1, l2):
        largura = self.W - 24
        d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        y, blocos = 9, []
        for texto, fonte, cor, resposta in ((l1, self.fonte1, (159, 176, 207, 255), False),
                                            (l2, self.fonte2, (238, 244, 255, 255), True)):
            if not texto:
                continue
            for linha in self._quebrar(texto, fonte, largura - 28):
                caixa = d.textbbox((0, 0), linha, font=fonte)
                blocos.append((linha, fonte, cor, y, resposta))
                y += (caixa[3] - caixa[1]) + 6
            y += 2
        return blocos, y

    def _desenhar_legenda(self, layout, mostrar):
        blocos, y = layout
        altura_max = self.H - self.topo_legenda
        camada = Image.new("RGBA", (self.W, altura_max), (0, 0, 0, 0))
        d = ImageDraw.Draw(camada)
        fundo = min(y + 6, altura_max - 2)
        d.rounded_rectangle((12, 0, self.W - 12, fundo), radius=14, fill=_rgb(self.T["painel"]) + (205,),
                            outline=_rgb(self.T["acento"]) + (90,), width=1)
        apagado = (130, 140, 160, 150)
        restante = mostrar
        for linha, fonte, cor, yy, resposta in blocos:
            if yy > fundo - 10:
                break
            if not resposta or restante >= len(linha):
                d.text((self.W / 2, yy), linha, font=fonte, fill=cor, anchor="ma")
            else:                                             # parte já falada acesa, o resto apagadinho
                x0 = self.W / 2 - fonte.getlength(linha) / 2
                feito = linha[:max(0, restante)]
                d.text((x0, yy), linha, font=fonte, fill=apagado, anchor="la")
                if feito:
                    d.text((x0, yy), feito, font=fonte, fill=cor, anchor="la")
            if resposta:
                restante -= len(linha) + 1
        return camada


class JanelaTransparente:
    """Janela do Windows com transparência por pixel (UpdateLayeredWindow), sem foco e sem barra de tarefas."""

    def __init__(self, ao_clicar=None, ao_clicar_direito=None):
        import ctypes
        from ctypes import wintypes
        self.ct, self.wt = ctypes, wintypes
        u = self.u = ctypes.WinDLL("user32", use_last_error=True)
        g = self.g = ctypes.WinDLL("gdi32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        LRESULT = ctypes.c_ssize_t
        self.WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", self.WNDPROC),
                        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                        ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

        class BLENDFUNCTION(ctypes.Structure):
            _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

        self.BITMAPINFOHEADER, self.BLENDFUNCTION = BITMAPINFOHEADER, BLENDFUNCTION
        u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.DefWindowProcW.restype = LRESULT
        u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                      wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        u.CreateWindowExW.restype = wintypes.HWND
        u.RegisterClassExW.argtypes = [ctypes.c_void_p]
        u.RegisterClassExW.restype = wintypes.ATOM
        u.GetDC.argtypes = [wintypes.HWND]
        u.GetDC.restype = wintypes.HDC
        u.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                          ctypes.POINTER(wintypes.SIZE), wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                          wintypes.DWORD, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
        u.UpdateLayeredWindow.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.UINT]
        g.CreateCompatibleDC.argtypes = [wintypes.HDC]
        g.CreateCompatibleDC.restype = wintypes.HDC
        g.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                       wintypes.HANDLE, wintypes.DWORD]
        g.CreateDIBSection.restype = wintypes.HBITMAP
        g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        g.SelectObject.restype = wintypes.HGDIOBJ
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        k.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        k.GetModuleHandleW.restype = wintypes.HMODULE
        u.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
        u.LoadCursorW.restype = wintypes.HANDLE

        self.ao_clicar, self.ao_clicar_direito = ao_clicar, ao_clicar_direito

        def proc(hwnd, msg, wparam, lparam):
            try:
                if msg == 0x0021:                  # WM_MOUSEACTIVATE -> não pega o foco
                    return 3
                if msg == 0x0202 and self.ao_clicar:            # botão esquerdo
                    self.ao_clicar()
                elif msg == 0x0205 and self.ao_clicar_direito:  # botão direito
                    self.ao_clicar_direito()
            except Exception:
                pass
            return u.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._proc = self.WNDPROC(proc)            # guardado para não ser coletado
        hinst = k.GetModuleHandleW(None)
        nome_classe = "OrionGalaxia"
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(wc)
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.hCursor = u.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = nome_classe
        if not u.RegisterClassExW(ctypes.byref(wc)) and ctypes.get_last_error() != 1410:
            raise OSError(f"RegisterClassExW falhou ({ctypes.get_last_error()})")
        estilo_ex = 0x00080000 | 0x00000008 | 0x00000080 | 0x08000000   # LAYERED | TOPMOST | TOOLWINDOW | NOACTIVATE
        self.hwnd = u.CreateWindowExW(estilo_ex, nome_classe, "ORION_OVERLAY", 0x80000000, 0, 0, 1, 1,
                                      None, None, hinst, None)
        if not self.hwnd:
            raise OSError(f"CreateWindowExW falhou ({ctypes.get_last_error()})")
        self.tela = u.GetDC(None)
        self.mem = g.CreateCompatibleDC(self.tela)
        self.bmp = None
        self.tam = None
        self.visivel = False

    def mostrar(self, img, x, y, alpha=1.0):
        ct, wt = self.ct, self.wt
        w, h = img.size
        if self.tam != (w, h):
            if self.bmp:
                self.g.SelectObject(self.mem, self._velho)
                self.g.DeleteObject(self.bmp)
            bi = self.BITMAPINFOHEADER(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
            self.bits = ct.c_void_p()
            self.bmp = self.g.CreateDIBSection(self.mem, ct.byref(bi), 0, ct.byref(self.bits), None, 0)
            if not self.bmp:
                raise OSError("CreateDIBSection falhou")
            self._velho = self.g.SelectObject(self.mem, self.bmp)
            self.tam = (w, h)
        dados = img.tobytes("raw", "BGRa")                        # BGRA com alfa pré-multiplicado
        ct.memmove(self.bits, dados, len(dados))
        mistura = self.BLENDFUNCTION(0, 0, max(0, min(255, int(alpha * 255))), 1)
        ok = self.u.UpdateLayeredWindow(self.hwnd, self.tela, ct.byref(wt.POINT(int(x), int(y))),
                                        ct.byref(wt.SIZE(w, h)), self.mem, ct.byref(wt.POINT(0, 0)), 0,
                                        ct.byref(mistura), 2)
        if not ok:
            raise OSError(f"UpdateLayeredWindow falhou ({ct.get_last_error()})")
        if not self.visivel:
            self.u.ShowWindow(self.hwnd, 4)                         # mostra sem ativar
            self.u.SetWindowPos(self.hwnd, wt.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            self.visivel = True

    def esconder(self):
        if self.visivel:
            self.u.ShowWindow(self.hwnd, 0)
            self.visivel = False
