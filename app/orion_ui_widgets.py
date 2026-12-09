"""Widgets das Configurações do Orion no estilo Windows 11 (cores, PainelLinhas, Alternador, Seletor,
Deslizador, Botao, Campo, Lista, GradeTemas, animar, diálogo confirmar)."""
import ctypes
import time
import tkinter as tk
from tkinter import font as tkfont

import orion_tema


# ---------- cores: céu noturno (azul-tinta) com a cor do tema do Orion como destaque ----------
FUNDO = "#0e1320"          # área de conteúdo
LATERAL = "#0b0f1a"        # menu lateral, um tom mais fundo
CARTAO = "#151b2a"         # painel de cada seção
CARTAO_HOVER = "#1b2233"
BORDA = "#222a3c"          # contorno dos painéis
SEPARADOR = "#1e2536"      # traço entre as linhas de um painel
CONTROLE = "#1d2435"
CONTROLE_HOVER = "#252d40"
CONTROLE_BORDA = "#2c3549"
CAMPO = "#111725"
TEXTO = "#e9edf5"
TEXTO2 = "#a7b0c2"
TEXTO3 = "#6c778c"
NAV_SEL = "#151b2a"
NAV_HOVER = "#121827"
RAIO = 8


def acento_do_windows(padrao="#4cc2ff"):
    """Cor de destaque que você escolheu no Windows (a versão clara, que o Windows usa no modo escuro)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent") as k:
            pal, _ = winreg.QueryValueEx(k, "AccentPalette")
        r, g, b = pal[4], pal[5], pal[6]            # "Light 2"
        return "#%02x%02x%02x" % (r, g, b)
    except Exception:
        return padrao


def desenhar_orb_leve(c, cx, cy, R, T, fase=0.6):
    """Desenha o orb Leve parado num canvas (prévia)."""
    import math
    c.delete("all")
    c.create_oval(cx - R, cy - R, cx + R, cy + R, fill=T["painel"], outline="")
    for raio, f, cor in ((0.8, 0.09, T["acento"]), (0.58, 0.16, T["acento"]),
                         (0.36, 0.26, orion_tema.mistura(T["acento"], "#ffffff", 0.35))):
        c.create_oval(cx - R * raio, cy - R * raio, cx + R * raio, cy + R * raio,
                      fill=orion_tema.mistura(T["painel"], cor, f), outline="")
    for k, (cor, w) in enumerate(((T["acento2"], 1), (T["acento"], 2))):
        pts = []
        for i in range(48):
            th = i * math.pi / 24
            r = R * (0.6 - 0.04 * k) + R * 0.06 * (0.55 * math.sin(3 * th + fase * 2 + k) + 0.3 * math.sin(5 * th - fase * 3))
            pts += (cx + r * math.cos(th), cy + r * math.sin(th))
        c.create_polygon(*pts, smooth=True, fill="", outline=cor, width=w)
    rn = R * 0.09
    c.create_oval(cx - rn, cy - rn, cx + rn, cy + rn, fill=orion_tema.mistura(T["quente"], "#ffffff", 0.35), outline="")
    c.create_oval(cx - R + 1, cy - R + 1, cx + R - 1, cy + R - 1,
                  outline=orion_tema.mistura(T["borda"], T["acento"], 0.4), width=1.5)





# ============================================================
#  WIDGETS NO ESTILO WINDOWS 11
# ============================================================
def ret_arredondado(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


_FONTES = {}


def _medir(fonte, texto):
    """Largura do texto em pixels (as fontes ficam guardadas: criar Font a cada desenho é caro)."""
    f = _FONTES.get(fonte)
    if f is None:
        f = _FONTES[fonte] = tkfont.Font(font=fonte)
    return f.measure(texto)


def animar(widget, duracao, passo, fim=None):
    """Chama passo(k) com k indo de 0 a 1 (desacelerando no fim) a cada quadro, por `duracao` segundos.
    Uma animação nova no mesmo widget cancela a anterior."""
    inicio = time.perf_counter()
    antiga = getattr(widget, "_animacao", None)
    if antiga:
        try:
            widget.after_cancel(antiga)
        except (tk.TclError, ValueError):
            pass

    def quadro():
        try:
            t = min(1.0, (time.perf_counter() - inicio) / duracao)
            passo(1 - (1 - t) ** 3)
            if t < 1.0:
                widget._animacao = widget.after(8, quadro)
            else:
                widget._animacao = None
                if fim:
                    fim()
        except tk.TclError:          # a janela fechou no meio
            pass
    quadro()


class Cartao(tk.Canvas):
    """Cartão com cantos arredondados (o 'quadrado cinza' das Configurações do Windows)."""

    def __init__(self, pai, cor=CARTAO, **kw):
        super().__init__(pai, bg=pai["bg"], highlightthickness=0, height=10, **kw)
        self.cor = cor
        self.dentro = tk.Frame(self, bg=cor)
        self.janela = self.create_window(1, 1, anchor="nw", window=self.dentro)
        self.dentro.bind("<Configure>", self._ajustar)
        self.bind("<Configure>", self._ajustar)

    def _ajustar(self, _=None):
        w = self.winfo_width()
        h = self.dentro.winfo_reqheight() + 2
        if w < 10 or getattr(self, "_tam", None) == (w, h):
            return
        self._tam = (w, h)
        self.itemconfigure(self.janela, width=w - 2)
        self.configure(height=h)
        self.delete("fundo")
        ret_arredondado(self, 0, 0, w - 1, h - 1, RAIO, fill=self.cor, outline=BORDA, tags="fundo")
        self.tag_lower("fundo")


class PainelLinhas(tk.Canvas):
    """Painel de uma seção. No Windows cada widget do Tk é uma janela de verdade e criar cada uma custa caro,
    então título, descrição, separadores e o fundo arredondado são desenhados aqui; só os controles são widgets."""

    def __init__(self, pai):
        super().__init__(pai, bg=pai["bg"], highlightthickness=0, height=10)
        self.linhas = []
        self._pendente = None
        self._tam = None
        self.bind("<Configure>", lambda e: self._agendar())

    def adicionar(self, titulo, descricao):
        ctrl = tk.Frame(self, bg=CARTAO)
        r = {"realce": None, "y0": 0, "y1": 0, "ctrl": ctrl,
             "t": self.create_text(0, 0, text=titulo, anchor="nw", font=UI.fonte(10), fill=TEXTO),
             "d": self.create_text(0, 0, text=descricao, anchor="nw", font=UI.fonte(9), fill=TEXTO3)
             if descricao else None,
             "sep": self.create_line(0, 0, 0, 0, fill=SEPARADOR) if self.linhas else None,
             "win": self.create_window(0, 0, anchor="e", window=ctrl)}
        ctrl.bind("<Configure>", lambda e: self._agendar())      # ex.: "Personalizado" abriu embaixo do seletor
        self.linhas.append(r)
        self._agendar()
        return r

    def _agendar(self):
        if self._pendente is None:
            self._pendente = self.after_idle(self._layout)

    def _layout(self):
        self._pendente = None
        W = self.winfo_width()
        if W < 50:
            return
        y = 1
        for r in self.linhas:
            cw, ch = r["ctrl"].winfo_reqwidth(), r["ctrl"].winfo_reqheight()
            tw = max(160, min(460, W - cw - 36 - 32))       # o texto quebra no que sobra ao lado do controle
            self.itemconfigure(r["t"], width=tw)
            th = self._altura(r["t"])
            dh = 0
            if r["d"] is not None:
                self.itemconfigure(r["d"], width=tw)
                dh = self._altura(r["d"]) + 2
            h = max(26 + th + dh, ch + 16)
            if r["sep"] is not None:
                self.coords(r["sep"], 18, y, W - 18, y)
            topo = y + (h - th - dh) / 2
            self.coords(r["t"], 20, topo)
            if r["d"] is not None:
                self.coords(r["d"], 20, topo + th + 2)
            self.coords(r["win"], W - 18, y + h / 2)
            r["y0"], r["y1"] = y, y + h
            y += h
        H = int(y) + 1
        if self._tam != (W, H):
            self._tam = (W, H)
            self.configure(height=H)
            self.delete("fundo")
            ret_arredondado(self, 0, 0, W - 1, H - 1, RAIO, fill=CARTAO, outline=BORDA, tags="fundo")
            self.tag_lower("fundo")

    def _altura(self, item):
        b = self.bbox(item)
        return (b[3] - b[1]) if b else 0

    def realcar(self, r, duracao=1.4):
        """Acende a linha por um instante (usado ao chegar pela busca) e apaga aos poucos."""
        W = self.winfo_width()
        self.delete("realce")
        ret_arredondado(self, 4, r["y0"] + 3, W - 4, r["y1"] - 3, 6, fill=CARTAO_HOVER, outline="", tags="realce")
        self.tag_raise("realce", "fundo")

        def passo(k):
            self.itemconfigure("realce", fill=orion_tema.mistura(CARTAO_HOVER, CARTAO, max(0.0, k * 1.6 - 0.6)))
        animar(self, duracao, passo, fim=lambda: self.delete("realce"))


def icone_plugin(p):
    """Glifo do plugin: "icone" do plugin.json é um nome de ICONES ou o próprio caractere."""
    v = str(p.get("icone") or "")
    return ICONES.get(v) or (v if len(v) == 1 else ICONES["plugins"])


class PainelPlugins(tk.Canvas):
    """Lista de plugins (um por linha: ícone, nome, selo, descrição e os controles à direita), num Canvas só.
    Clicar na linha (fora dos controles) chama `ao_abrir(plugin)`; `filtrar` esconde quem não combina com a busca."""

    def __init__(self, pai, acento, ao_abrir):
        super().__init__(pai, bg=pai["bg"], highlightthickness=0, height=10, cursor="hand2")
        self.acento, self.ao_abrir = acento, ao_abrir
        self.linhas, self._pendente, self._tam, self._sobre = [], None, None, None
        self.bind("<Configure>", lambda e: self._agendar())
        self.bind("<Motion>", lambda e: self._passar(self._em(e.y)))
        self.bind("<Leave>", lambda e: self._passar(None))
        self.bind("<Button-1>", self._clique)

    def adicionar(self, p, montar_ctrl):
        ctrl = tk.Frame(self, bg=CARTAO)
        montar_ctrl(ctrl)
        ok = p.get("verificado")
        r = {"p": p, "y0": 0, "y1": 0, "ctrl": ctrl, "visivel": True,
             "busca": " ".join(str(p.get(k, "")) for k in ("nome", "descricao", "autor", "id")).lower(),
             "fundo": self.create_rectangle(0, 0, 0, 0, fill=CARTAO, outline="", tags="linha"),
             "ic_f": self.create_rectangle(0, 0, 0, 0, fill=CONTROLE, outline=CONTROLE_BORDA),
             "ic": self.create_text(0, 0, text=icone_plugin(p), font=UI.icone(18), fill=self.acento),
             "t": self.create_text(0, 0, text=p.get("nome", p["id"]), anchor="nw", font=UI.fonte(11, "bold"), fill=TEXTO),
             "selo": self.create_text(0, 0, text=" Verificado" if ok else " Terceiro", anchor="nw",
                                      font=UI.fonte(8), fill=self.acento if ok else "#f0b86e"),
             "d": self.create_text(0, 0, text=p.get("descricao", ""), anchor="nw", font=UI.fonte(9), fill=TEXTO3),
             "sep": self.create_line(0, 0, 0, 0, fill=SEPARADOR),
             "win": self.create_window(0, 0, anchor="e", window=ctrl)}
        ctrl.bind("<Configure>", lambda e: self._agendar())
        self.linhas.append(r)
        self._agendar()
        return r

    def filtrar(self, texto):
        texto = texto.strip().lower()
        for r in self.linhas:
            r["visivel"] = not texto or all(pal in r["busca"] for pal in texto.split())
            estado = "normal" if r["visivel"] else "hidden"
            for k in ("fundo", "ic_f", "ic", "t", "selo", "d", "sep", "win"):
                self.itemconfigure(r[k], state=estado)
        self._tam = None
        self._agendar()
        return sum(r["visivel"] for r in self.linhas)

    def _agendar(self):
        if self._pendente is None:
            self._pendente = self.after_idle(self._layout)

    def _layout(self):
        self._pendente = None
        W = self.winfo_width()
        if W < 50:
            return
        y, primeiro = 1, True
        for r in self.linhas:
            if not r["visivel"]:
                continue
            cw, ch = r["ctrl"].winfo_reqwidth(), r["ctrl"].winfo_reqheight()
            tw = max(160, W - cw - 72 - 40)
            self.itemconfigure(r["d"], width=tw)
            b = self.bbox(r["t"])
            th = (b[3] - b[1]) if b else 18
            b = self.bbox(r["d"])
            dh = (b[3] - b[1]) if b else 0
            h = max(30 + th + 4 + dh, ch + 24, 76)
            self.coords(r["fundo"], 2, y + 2, W - 2, y + h - 2)
            self.coords(r["sep"], 18, y, W - 18, y)
            self.itemconfigure(r["sep"], state="hidden" if primeiro else "normal")
            self.coords(r["ic_f"], 18, y + h / 2 - 20, 58, y + h / 2 + 20)
            self.coords(r["ic"], 38, y + h / 2)
            topo = y + (h - th - 4 - dh) / 2
            self.coords(r["t"], 72, topo)
            b = self.bbox(r["t"])
            self.coords(r["selo"], (b[2] if b else 72) + 10, topo + 3)
            self.coords(r["d"], 72, topo + th + 4)
            self.coords(r["win"], W - 18, y + h / 2)
            r["y0"], r["y1"] = y, y + h
            y += h
            primeiro = False
        H = max(int(y) + 1, 12)
        if self._tam != (W, H):
            self._tam = (W, H)
            self.configure(height=H)
            self.delete("borda")
            ret_arredondado(self, 0, 0, W - 1, H - 1, RAIO, fill=CARTAO, outline=BORDA, tags="borda")
            self.tag_lower("borda")

    def _em(self, y):
        return next((r for r in self.linhas if r["visivel"] and r["y0"] <= y < r["y1"]), None)

    def _passar(self, r):
        if r is self._sobre:
            return
        antigo, self._sobre = self._sobre, r
        # só o contorno acende (o fundo fica igual para combinar com os controles, que são widgets)
        for linha, de, para in ((antigo, self.acento, CARTAO), (r, CARTAO, self.acento)):
            if linha is not None:
                item = linha["fundo"]
                animar_cor = (lambda k, i=item, a=de, b=para: self.itemconfigure(
                    i, outline=orion_tema.mistura(CARTAO, orion_tema.mistura(a, b, k), 0.45)))
                animar(linha["ctrl"], 0.12, animar_cor)

    def _clique(self, e):
        r = self._em(e.y)
        if r is not None:
            self.ao_abrir(r["p"])


class GradeTemas(tk.Canvas):
    """Temas da barra em cartões com uma miniatura da barra, tudo desenhado num Canvas só.
    Clicar aplica; o tema em uso fica com a borda acesa."""

    LARG, ALT, ESPACO = 196, 108, 12

    def __init__(self, pai, temas, acento, ao_escolher):
        super().__init__(pai, bg=pai["bg"], highlightthickness=0, height=self.ALT, cursor="hand2")
        self.temas, self.acento, self.ao_escolher = temas, acento, ao_escolher
        self.caixas, self.passando, self._cols = [], None, None
        self.atual = self._em_uso()
        import orion_barra as BARRA
        self.estilo_atual = BARRA.ler().get("estilo")       # a miniatura mostra o tema no seu estilo
        self.bind("<Configure>", lambda e: self._desenhar())
        self.bind("<Motion>", lambda e: self._passar(self._em(e.x, e.y)))
        self.bind("<Leave>", lambda e: self._passar(None))
        self.bind("<Button-1>", self._clique)

    def _em_uso(self):
        import orion_barra as BARRA
        b = BARRA.ler()
        for i, t in enumerate(self.temas):
            if t.get("cor_fundo") == b.get("cor_fundo") and t.get("cor_destaque") == b.get("cor_destaque"):
                return i
        return None

    def _em(self, x, y):
        for i, (x0, y0, x1, y1) in enumerate(self.caixas):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return i
        return None

    def _passar(self, i):
        if i != self.passando:
            self.passando = i
            self._desenhar()

    def _clique(self, e):
        i = self._em(e.x, e.y)
        if i is not None:
            self.atual = i
            self._desenhar()
            self.ao_escolher(self.temas[i])

    def _desenhar(self):
        W = self.winfo_width()
        if W < 50:
            return
        L, A, E = self.LARG, self.ALT, self.ESPACO
        cols = max(1, (W + E) // (L + E))
        L = (W - (cols - 1) * E) // cols                     # os cartões ocupam a largura toda
        linhas = (len(self.temas) + cols - 1) // cols
        H = linhas * A + (linhas - 1) * E + 2
        if int(self["height"]) != H:
            self.configure(height=H)
        self.delete("all")
        self.caixas = []
        nomes_estilo = {"dock": "Dock", "win11": "Windows 11", "win10": "Windows 10", "classico": "Clássico"}
        for i, t in enumerate(self.temas):
            x0, y0 = (i % cols) * (L + E), (i // cols) * (A + E) + 1
            x1, y1 = x0 + L, y0 + A
            self.caixas.append((x0, y0, x1, y1))
            sel, hov = i == self.atual, i == self.passando
            borda = self.acento if sel else (CONTROLE_BORDA if hov else BORDA)
            ret_arredondado(self, x0, y0, x1 - 1, y1 - 1, RAIO, fill=CARTAO_HOVER if hov else CARTAO, outline=borda,
                            width=2 if sel else 1)
            # miniatura: "papel de parede" e a barra com as cores do tema
            px0, py0, px1, py1 = x0 + 10, y0 + 10, x1 - 10, y0 + 58
            ret_arredondado(self, px0, py0, px1, py1, 6, fill="#2a3550", outline="")
            # manchas no "papel de parede": deixam ver a transparência da barra
            self.create_oval(px0 + 14, py0 + 8, px0 + 70, py1 - 2, fill="#4b6fb0", outline="")
            self.create_oval(px1 - 66, py0 + 14, px1 - 16, py1 - 4, fill="#b0607e", outline="")
            fundo = t.get("cor_fundo", "#101010")
            op = max(0.0, min(1.0, t.get("opacidade", 255) / 255))
            vidro = t.get("efeito_vidro")
            cor_barra = orion_tema.mistura("#2a3550", fundo, (0.2 if vidro else 0.35) + 0.65 * op)
            pont = "gray50" if op < 0.5 else ""      # barra quase transparente: deixa o fundo aparecer
            destaque = t.get("cor_destaque", self.acento)
            estilo = self.estilo_atual or t.get("estilo", "win10")
            n, tam = 5, 9
            if estilo == "dock":
                bw = n * (tam + 5) + 10
                bx0 = (px0 + px1) / 2 - bw / 2
                ret_arredondado(self, bx0, py1 - 22, bx0 + bw, py1 - 5, 6, fill=cor_barra, outline="", stipple=pont)
                ix, iy = bx0 + 7, py1 - 18
            else:
                self.create_rectangle(px0, py1 - 16, px1, py1, fill=cor_barra, outline="", stipple=pont)
                if vidro or t.get("linha_topo"):
                    self.create_line(px0, py1 - 16, px1, py1 - 16, fill=orion_tema.mistura(cor_barra, "#ffffff", 0.35))
                ix = ((px0 + px1) / 2 - n * (tam + 5) / 2) if estilo == "win11" else px0 + 8
                iy = py1 - 12.5
            for k in range(n):
                cx = ix + k * (tam + 5)
                c = destaque if k == 0 else t.get("cor_texto", "#cfd6e4")
                self.create_rectangle(cx, iy, cx + tam, iy + tam, fill=c, outline="")
                if k in (1, 2):
                    self.create_rectangle(cx + 2, iy + tam + 1.5, cx + tam - 2, iy + tam + 3, fill=destaque, outline="")
            self.create_text(x0 + 12, y0 + 64, text=t["nome"], anchor="nw", font=UI.fonte(10, "bold"), fill=TEXTO)
            sub = nomes_estilo.get(estilo, estilo) + (f"  ·  {t['fonte']}" if t.get("fonte") else "")
            self.create_text(x0 + 12, y0 + 85, text=sub, anchor="nw", font=UI.fonte(8),
                             fill=TEXTO3)
            if sel:
                self.create_text(x1 - 14, y0 + 79, text="\ue73e", font=UI.icone(10), fill=self.acento)


class Alternador(tk.Canvas):
    """Interruptor Ativado/Desativado do Windows 11 (texto e chave num Canvas só; a bolinha desliza)."""

    def __init__(self, pai, valor, ao_mudar, acento):
        self.fonte = UI.fonte(10)
        self.x0 = _medir(self.fonte, "Desativado") + 10
        super().__init__(pai, width=self.x0 + 42, height=22, bg=pai["bg"], highlightthickness=0, cursor="hand2")
        self.valor, self.ao_mudar, self.acento = bool(valor), ao_mudar, acento
        self.pos = 1.0 if self.valor else 0.0
        self.bind("<Button-1>", self._clique)
        self._desenhar()

    def _desenhar(self):
        p, x0 = self.pos, self.x0
        self.delete("all")
        ret_arredondado(self, x0 + 1, 1, x0 + 41, 21, 10, fill=orion_tema.mistura(CAMPO, self.acento, p),
                        outline=orion_tema.mistura(TEXTO3, self.acento, p))
        r, cx = 4 + p, x0 + 11 + 19 * p
        self.create_oval(cx - r, 11 - r, cx + r, 11 + r, fill=orion_tema.mistura(TEXTO3, FUNDO, p), outline="")
        self.create_text(x0 - 10, 11, text="Ativado" if self.valor else "Desativado", anchor="e",
                         font=self.fonte, fill=TEXTO2)

    def _clique(self, _=None):
        self.valor = not self.valor
        a, b = self.pos, (1.0 if self.valor else 0.0)

        def passo(k):
            self.pos = a + (b - a) * k
            self._desenhar()
        animar(self, 0.16, passo)
        self.ao_mudar(self.valor)


class Deslizador(tk.Frame):
    """Controle deslizante (trilho fino + marcador com centro colorido)."""

    def __init__(self, pai, minimo, maximo, valor, passo, formato, ao_mudar, acento, largura=200):
        super().__init__(pai, bg=pai["bg"])
        self.min, self.max, self.passo = minimo, maximo, passo
        self.valor, self.formato, self.ao_mudar, self.acento = valor, formato, ao_mudar, acento
        self.L = largura
        self.rotulo = tk.Label(self, bg=pai["bg"], fg=TEXTO2, font=UI.fonte(10), width=7, anchor="e")
        self.rotulo.pack(side="left", padx=(0, 8))
        self.c = tk.Canvas(self, width=largura, height=24, bg=pai["bg"], highlightthickness=0, cursor="hand2")
        self.c.pack(side="left")
        self.c.bind("<Button-1>", self._arrastar)
        self.c.bind("<B1-Motion>", self._arrastar)
        self.c.bind("<ButtonRelease-1>", lambda e: self.ao_mudar(self.valor))
        self._desenhar()

    def _x(self):
        f = (self.valor - self.min) / (self.max - self.min)
        return 10 + f * (self.L - 20)

    def _desenhar(self):
        c, x = self.c, self._x()
        c.delete("all")
        c.create_line(10, 12, self.L - 10, 12, fill=CONTROLE_BORDA, width=4, capstyle="round")
        c.create_line(10, 12, x, 12, fill=self.acento, width=4, capstyle="round")
        c.create_oval(x - 10, 2, x + 10, 22, fill=CONTROLE_HOVER, outline=CONTROLE_BORDA)
        c.create_oval(x - 5, 7, x + 5, 17, fill=self.acento, outline="")
        self.rotulo.configure(text=self.formato(self.valor))

    def _arrastar(self, e):
        f = max(0.0, min(1.0, (e.x - 10) / (self.L - 20)))
        v = self.min + f * (self.max - self.min)
        v = round(round(v / self.passo) * self.passo, 3)
        if v != self.valor:
            self.valor = v
            self._desenhar()


class Seletor(tk.Frame):
    """Opções com nome lado a lado (ex.: Pequeno · Médio · Grande). Se houver `personalizado`, ganha a opção
    "Personalizado", que mostra o ajuste fino só quando escolhida (o valor exato continua possível)."""

    def __init__(self, pai, opcoes, valor, ao_mudar, acento, personalizado=None):
        super().__init__(pai, bg=pai["bg"])
        self.opcoes, self.ao_mudar, self.acento, self.personalizado = list(opcoes), ao_mudar, acento, personalizado
        self.valor = valor
        self.rotulos = [r for r, _ in self.opcoes] + (["Personalizado"] if personalizado else [])
        self.fonte = UI.fonte(9)
        self.larg, self.xs, x = [], [], 1
        for r in self.rotulos:
            w = _medir(self.fonte, r) + 22
            self.xs.append(x)
            self.larg.append(w)
            x += w + 1
        self.c = tk.Canvas(self, width=x, height=self.ALTURA, bg=CONTROLE_BORDA, highlightthickness=0, cursor="hand2")
        self.c.pack(anchor="e")
        self.c.bind("<Button-1>", lambda e: self._escolher(self._k(e.x)))
        self.c.bind("<Motion>", lambda e: self._passar(self._k(e.x)))
        self.c.bind("<Leave>", lambda e: self._passar(None))
        self.passando = None
        self.fino = tk.Frame(self, bg=pai["bg"])
        self.atual = self._indice(valor)
        self.sel = (self.xs[self.atual], self.larg[self.atual])      # posição do destaque (anima)
        self._desenhar()
        if self._e_personalizado(self.atual):
            self._abrir_fino()

    ALTURA = 28

    def _k(self, x):
        for k, (x0, w) in enumerate(zip(self.xs, self.larg)):
            if x < x0 + w + 1:
                return k
        return len(self.xs) - 1

    def _passar(self, k):
        if k != self.passando:
            self.passando = k
            self._desenhar()

    def _desenhar(self):
        c, h = self.c, self.ALTURA
        c.delete("all")
        sx, sw = self.sel
        for k, (x0, w) in enumerate(zip(self.xs, self.larg)):
            c.create_rectangle(x0, 1, x0 + w, h - 1, fill=CONTROLE_HOVER if k == self.passando else CONTROLE, outline="")
        c.create_rectangle(sx, 1, sx + sw, h - 1, fill=self.acento, outline="")
        for k, (x0, w) in enumerate(zip(self.xs, self.larg)):
            dentro = max(0, min(x0 + w, sx + sw) - max(x0, sx)) > w / 2          # o destaque está em cima
            cor = FUNDO if dentro else (TEXTO if k == self.passando else TEXTO2)
            c.create_text(x0 + w / 2, h / 2, text=self.rotulos[k], font=self.fonte, fill=cor)

    def _indice(self, valor):
        for i, (_, v) in enumerate(self.opcoes):
            if v == valor or (isinstance(v, float) and isinstance(valor, (int, float)) and abs(v - valor) < 1e-6):
                return i
        if self.personalizado:
            return len(self.opcoes)
        # sem "Personalizado": marca a opção mais próxima
        return min(range(len(self.opcoes)), key=lambda i: abs(self.opcoes[i][1] - valor)) if self.opcoes else 0

    def _e_personalizado(self, i):
        return self.personalizado is not None and i == len(self.opcoes)

    def _escolher(self, k):
        self.atual = k
        (a0, a1), (b0, b1) = self.sel, (self.xs[k], self.larg[k])

        def passo(t):
            self.sel = (a0 + (b0 - a0) * t, a1 + (b1 - a1) * t)
            self._desenhar()
        animar(self.c, 0.18, passo)
        if self._e_personalizado(k):
            self._abrir_fino()
            return
        self.fino.pack_forget()
        self.valor = self.opcoes[k][1]
        self.ao_mudar(self.valor)

    def _abrir_fino(self):
        if not self.fino.winfo_children():
            def mudou(v):
                self.valor = v
                self.ao_mudar(v)
            self.personalizado(self.fino, self.valor, mudou)
        self.fino.pack(anchor="e", pady=(8, 0))


class Botao(tk.Canvas):
    """Botão arredondado (desenhado uma vez; só redesenha ao passar o mouse)."""

    def __init__(self, pai, texto, comando, acento=None, largura=None):
        self.acento, self.comando, self._texto, self.largura = acento, comando, texto, largura
        self.fonte = UI.fonte(10, "bold" if acento else "normal")
        super().__init__(pai, bg=pai["bg"], highlightthickness=0, cursor="hand2", height=34, width=10)
        self._desenhar(False)
        self.bind("<Enter>", lambda e: self._desenhar(True))
        self.bind("<Leave>", lambda e: self._desenhar(False))
        self.bind("<Button-1>", lambda e: self.comando())

    def _desenhar(self, hover):
        w = int(self.largura * 9) if self.largura else tkfont.Font(font=self.fonte).measure(self._texto) + 36
        super().configure(width=w)
        self.delete("all")
        if self.acento:
            cor = _clarear(self.acento, 0.1) if hover else self.acento
            ret_arredondado(self, 1, 2, w - 1, 32, 4, fill=cor, outline=cor)
            frente = FUNDO
        else:
            ret_arredondado(self, 1, 2, w - 1, 32, 4, fill=CONTROLE_HOVER if hover else CONTROLE, outline=CONTROLE_BORDA)
            frente = TEXTO
        self.create_text(w / 2, 17, text=self._texto, font=self.fonte, fill=frente)

    def configure(self, cnf=None, **kw):
        if "text" in kw:
            self._texto = kw.pop("text")
            self._desenhar(False)
        if cnf or kw:
            return super().configure(cnf, **kw)
    config = configure


class Lista(tk.Label):
    """Caixa de seleção (dropdown) estilo Windows 11."""

    def __init__(self, pai, opcoes, valor, ao_mudar):
        self.opcoes, self.ao_mudar = opcoes, ao_mudar
        nome = dict(opcoes).get(valor, opcoes[0][1])
        super().__init__(pai, text=f"{nome}  ▾", bg=CONTROLE, fg=TEXTO, font=UI.fonte(10),
                         padx=12, pady=6, cursor="hand2", anchor="w", width=22, highlightthickness=1,
                         highlightbackground=CONTROLE_BORDA, highlightcolor=CONTROLE_BORDA)
        self.menu = tk.Menu(self, tearoff=0, bg=CARTAO, fg=TEXTO, activebackground=CONTROLE_HOVER,
                            activeforeground=TEXTO, bd=0, font=UI.fonte(10))
        for chave, rotulo in opcoes:
            self.menu.add_command(label=rotulo, command=lambda k=chave, r=rotulo: self._escolher(k, r))
        self.bind("<Button-1>", lambda e: self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height()))
        self.bind("<Enter>", lambda e: self.configure(bg=CONTROLE_HOVER))
        self.bind("<Leave>", lambda e: self.configure(bg=CONTROLE))

    def _escolher(self, chave, rotulo):
        self.configure(text=f"{rotulo}  ▾")
        self.ao_mudar(chave)


class Campo(tk.Frame):
    """Caixa de texto com a linha colorida embaixo quando está em foco."""

    def __init__(self, pai, valor, ao_salvar, acento, largura=24, oculto=False):
        super().__init__(pai, bg=CONTROLE_BORDA, padx=1, pady=1)
        miolo = tk.Frame(self, bg=CAMPO)
        miolo.pack(fill="both")
        self.var = tk.StringVar(value=valor)
        self.e = tk.Entry(miolo, textvariable=self.var, bg=CAMPO, fg=TEXTO, insertbackground=TEXTO,
                          relief="flat", bd=0, highlightthickness=0, font=UI.fonte(10), width=largura,
                          show="•" if oculto else "")
        self.e.pack(padx=10, pady=6)
        self.linha = tk.Frame(miolo, height=2, bg=CAMPO)
        self.linha.pack(fill="x")
        self.ao_salvar, self.acento, self.ultimo = ao_salvar, acento, valor
        self.e.bind("<FocusIn>", lambda e: self.linha.configure(bg=acento))
        self.e.bind("<FocusOut>", self._salvar)
        self.e.bind("<Return>", self._salvar)

    def _salvar(self, _=None):
        try:
            self.linha.configure(bg=CAMPO)
            v = self.var.get().strip()
        except tk.TclError:          # a aba foi trocada e a caixa já não existe
            return
        if v != self.ultimo:
            self.ultimo = v
            self.ao_salvar(v)


def _clarear(cor, t):
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(x + (255 - x) * t) for x in (r, g, b))


class UI:
    familia = "Segoe UI"
    icones = "Segoe MDL2 Assets"

    @classmethod
    def preparar(cls, raiz):
        fams = set(tkfont.families(raiz))
        if "Segoe UI Variable Text" in fams:
            cls.familia = "Segoe UI Variable Text"
        if "Segoe UI Variable Display Semibold" in fams:
            cls.titulo_familia = "Segoe UI Variable Display Semibold"
        elif "Segoe UI Variable Display" in fams:
            cls.titulo_familia = "Segoe UI Variable Display"
        if "Segoe Fluent Icons" in fams:
            cls.icones = "Segoe Fluent Icons"

    titulo_familia = "Segoe UI Semibold"

    @classmethod
    def fonte(cls, tam, peso="normal"):
        return (cls.familia, tam, peso)

    @classmethod
    def titulo(cls, tam):
        return (cls.titulo_familia, tam)

    @classmethod
    def icone(cls, tam=13):
        return (cls.icones, tam)


ICONES = {"geral": "", "voz": "", "escuta": "", "aparencia": "",
          "pastas": "", "chaves": "", "sobre": "", "pessoa": "",
          "robo": "", "windows": "", "pausa": "", "velocidade": "",
          "conversa": "", "mao": "", "mic": "", "tamanho": "",
          "legenda": "", "olho": "", "log": "", "pasta": "",
          "integracoes": "\ue71b", "sino": "\uea8f", "email": "\ue715", "camera": "\ue714",
          "rosto": "\ue77b", "zap": "\ue8bd",
          "barra": "\ue737", "plugins": "\uea86", "som": "\ue767", "teclado": "\ue765"}




# ============================================================
#  BARRA DE TÍTULO INTEGRADA (estilo navegador / Windows 11)
# ============================================================
# O Windows continua dono da janela (Snap, sombra, Win+setas, arrastar até a borda): só tiramos a faixa
# da barra de título no WM_NCCALCSIZE e desenhamos o topo e os botões no tema do Orion.
_WM_NCCALCSIZE = 0x0083
_SUBCLASSPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                                   ctypes.c_ssize_t, ctypes.c_size_t, ctypes.c_size_t)


class _RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


class _WINDOWPOS(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("depois", ctypes.c_void_p), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("cx", ctypes.c_int), ("cy", ctypes.c_int), ("flags", ctypes.c_uint)]


def _sem_barra_do_windows(top):
    """Tira a barra de título do Windows mantendo as bordas de redimensionar, Snap e a sombra."""
    u, cc = ctypes.windll.user32, ctypes.windll.comctl32
    cc.DefSubclassProc.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
    cc.DefSubclassProc.restype = ctypes.c_ssize_t
    cc.SetWindowSubclass.argtypes = (ctypes.c_void_p, _SUBCLASSPROC, ctypes.c_size_t, ctypes.c_size_t)
    u.IsZoomed.argtypes = (ctypes.c_void_p,)
    hwnd = u.GetParent(top.winfo_id())
    fixo = not any(top.resizable())
    sobra = [0]

    def proc(h, msg, wp, lp, _id, _dado):
        if msg == _WM_NCCALCSIZE and wp:
            r = _RECT.from_address(lp)
            topo, esq = r.t, r.l
            res = cc.DefSubclassProc(h, msg, wp, lp)
            # maximizada, a janela passa da tela pela espessura da borda: desconta isso em cima também
            r.t = topo + (r.l - esq if u.IsZoomed(h) else 0)
            return res
        if msg == 0x0046 and fixo:                                           # WINDOWPOSCHANGING
            # janela de tamanho fixo: o Tk soma a barra do Windows no tamanho; tira essa sobra de baixo
            wp_ = _WINDOWPOS.from_address(lp)
            if not wp_.flags & 0x0001:                                       # SWP_NOSIZE
                wp_.cy -= sobra[0]
        return cc.DefSubclassProc(h, msg, wp, lp)

    top._proc_titulo = _SUBCLASSPROC(proc)       # guardado: o Windows chama enquanto a janela existir
    # quanto o Tk soma em cima (barra + borda do Windows), que agora não existe mais
    r = _RECT()
    u.AdjustWindowRectEx(ctypes.byref(r), u.GetWindowLongW(hwnd, -16), 0, u.GetWindowLongW(hwnd, -20))
    sobra[0] = -r.t
    cc.SetWindowSubclass(hwnd, top._proc_titulo, 0x0E10, 0)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(1)), 4)
    u.GetWindowRect(hwnd, ctypes.byref(r))
    # FRAMECHANGED; na janela fixa manda o tamanho atual de novo para o WINDOWPOSCHANGING tirar a sobra
    u.SetWindowPos(hwnd, 0, 0, 0, r.r - r.l, r.b - r.t, 0x0002 | 0x0004 | 0x0010 | 0x0020 | (0 if fixo else 0x0001))
    return hwnd


class BarraTitulo(tk.Canvas):
    """Topo da janela desenhado pelo Orion: título, arrastar, duplo clique maximiza, botões do Windows.
    Crie logo depois do Toplevel (antes de empacotar o resto) para ela ficar em cima."""
    ALT, LARG = 32, 46

    def __init__(self, top, bg=FUNDO, titulo="", minimizar=True, maximizar=True):
        super().__init__(top, height=self.ALT, bg=bg, highlightthickness=0, bd=0)
        self.top, self.bg = top, bg
        self.pack(side="top", fill="x")
        self.botoes = (["min"] if minimizar else []) + (["max"] if maximizar else []) + ["fechar"]
        self._sobre = None
        self._texto = self.create_text(14, self.ALT // 2, text=titulo, anchor="w", fill=TEXTO3, font=UI.fonte(9))
        self.hwnd = None
        top.update_idletasks()
        self._instalar()
        # o Tk recria a moldura (outra janela do Windows) ao mudar transient/resizable ou ao mostrar a janela
        top.bind("<Map>", lambda e: e.widget is top and self._instalar(), add="+")
        self.bind("<Configure>", lambda e: self._desenhar())
        top.bind("<Configure>", lambda e: e.widget is top and self._desenhar(), add="+")
        self.bind("<Motion>", lambda e: self._passar(self._botao_em(e.x)))
        self.bind("<Leave>", lambda e: self._passar(None))
        self.bind("<ButtonPress-1>", self._apertar)
        self.bind("<ButtonRelease-1>", self._soltar)
        self.bind("<Double-Button-1>", lambda e: self._botao_em(e.x) is None and self._alternar())
        self.bind("<ButtonRelease-3>", self._menu_sistema)

    def _instalar(self):
        try:
            if ctypes.windll.user32.GetParent(self.top.winfo_id()) != self.hwnd:
                self.hwnd = _sem_barra_do_windows(self.top)
        except Exception:
            pass

    def titulo(self, texto):
        self.itemconfigure(self._texto, text=texto)

    def _botao_em(self, x):
        i = (self.winfo_width() - x) // self.LARG
        return self.botoes[len(self.botoes) - 1 - i] if 0 <= i < len(self.botoes) and x < self.winfo_width() else None

    def _desenhar(self):
        self.delete("bt")
        w, zoom = self.winfo_width(), self.top.state() == "zoomed"
        glifo = {"min": "", "max": "" if zoom else "", "fechar": ""}
        for i, b in enumerate(reversed(self.botoes)):
            x1 = w - i * self.LARG
            if b == self._sobre:
                cor = "#c42b1c" if b == "fechar" else orion_tema.mistura(self.bg, "#ffffff", 0.08)
                self.create_rectangle(x1 - self.LARG, 0, x1, self.ALT, fill=cor, outline="", tags="bt")
            self.create_text(x1 - self.LARG / 2, self.ALT / 2, text=glifo[b], font=(UI.icones, 8),
                             fill="#ffffff" if b == self._sobre else TEXTO2, tags="bt")

    def _passar(self, b):
        if b != self._sobre:
            self._sobre = b
            self._desenhar()

    def _apertar(self, e):
        self._apertado = self._botao_em(e.x)
        if self._apertado is None and self.hwnd:
            # o próprio Windows arrasta: Snap, Aero Shake e mover entre monitores continuam funcionando
            ctypes.windll.user32.ReleaseCapture()
            ctypes.windll.user32.SendMessageW(self.hwnd, 0x00A1, 2, 0)      # WM_NCLBUTTONDOWN, HTCAPTION

    def _soltar(self, e):
        b = self._botao_em(e.x)
        if b is None or b != getattr(self, "_apertado", None):
            return
        if b == "fechar":
            # SC_CLOSE: passa pelo WM_DELETE_WINDOW da janela, igual ao X do Windows
            ctypes.windll.user32.PostMessageW(self.hwnd, 0x0112, 0xF060, 0) if self.hwnd else self.top.destroy()
        elif b == "min":
            self.top.iconify()
        else:
            self._alternar()

    def _alternar(self):
        if "max" in self.botoes:
            self.top.state("normal" if self.top.state() == "zoomed" else "zoomed")

    def _menu_sistema(self, e):
        if not self.hwnd or self._botao_em(e.x):
            return
        u = ctypes.windll.user32
        u.GetSystemMenu.restype = ctypes.c_void_p
        u.TrackPopupMenu.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_void_p, ctypes.c_void_p)
        cmd = u.TrackPopupMenu(u.GetSystemMenu(self.hwnd, 0), 0x0100, e.x_root, e.y_root, 0, self.hwnd, None)
        if cmd:
            u.PostMessageW(self.hwnd, 0x0112, cmd, 0)


# ============================================================
#  DIÁLOGO DE CONFIRMAÇÃO (estilo Windows 11)
# ============================================================
def confirmar(pai, titulo, texto, so_ok=False, acento="#8fd3ff", sim="Sim, liberar"):
    d = tk.Toplevel(pai)
    d.title("Orion")
    d.configure(bg=CARTAO)
    d.resizable(False, False)
    d.transient(pai)
    BarraTitulo(d, bg=CARTAO, titulo="Orion", minimizar=False, maximizar=False)
    d.grab_set()
    resultado = {"ok": False}
    tk.Label(d, text=titulo, bg=CARTAO, fg=TEXTO, font=UI.fonte(14, "bold"), anchor="w").pack(
        fill="x", padx=24, pady=(22, 8))
    tk.Label(d, text=texto, bg=CARTAO, fg=TEXTO2, font=UI.fonte(10), justify="left", anchor="w",
             wraplength=440).pack(fill="x", padx=24, pady=(0, 20))
    rodape = tk.Frame(d, bg=FUNDO)
    rodape.pack(fill="x")

    def fim(ok):
        resultado["ok"] = ok
        d.destroy()

    if so_ok:
        Botao(rodape, "OK", lambda: fim(True), acento=acento, largura=10).pack(side="right", padx=24, pady=16)
    else:
        Botao(rodape, "Cancelar", lambda: fim(False), largura=10).pack(side="right", padx=(8, 24), pady=16)
        Botao(rodape, sim, lambda: fim(True), acento=acento).pack(side="right", pady=16)
    d.update_idletasks()
    x = pai.winfo_rootx() + (pai.winfo_width() - d.winfo_width()) // 2
    y = pai.winfo_rooty() + (pai.winfo_height() - d.winfo_height()) // 3
    d.geometry(f"+{max(0, x)}+{max(0, y)}")
    d.wait_window()
    return resultado["ok"]
