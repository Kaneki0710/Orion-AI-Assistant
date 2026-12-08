"""
Janela de Configurações do Orion — estilo Windows 11.
Abre pelo ícone do Orion perto do relógio -> Configurações.
Tudo salva na hora (igual às Configurações do Windows).
"""
import ctypes
import os
import subprocess
import sys
import io
import threading
import time
import tkinter as tk
import wave
import webbrowser
from pathlib import Path
from tkinter import filedialog, font as tkfont

import config
import jarvis as J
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

VOZES = [
    ("pt-BR-AntonioNeural", "Antonio (masculina)"),
    ("pt-BR-FranciscaNeural", "Francisca (feminina)"),
    ("pt-BR-ThalitaNeural", "Thalita (feminina)"),
]

_janela = None
VISUAIS = [("galaxia", "Galáxia (completo)"), ("leve", "Leve (orb otimizado)")]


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


def configurar_orion(app):
    """Primeira vez: "Vamos configurar o seu Orion" (nome, chave, visual, sons)."""
    return Assistente(app).top


def escolher_visual(app):          # compatibilidade com versões antigas
    return configurar_orion(app)


class Assistente:
    """Configuração inicial em passos, estilo Windows 11."""

    def __init__(self, app):
        import threading
        self.app, self.threading = app, threading
        raiz = app.root
        UI.preparar(raiz)
        self.T = orion_tema.tema()
        self.acento = self.T["acento"]
        self.escolhas = {"SEU_NOME": config.SEU_NOME or "", "VISUAL": "galaxia" if config.VISUAL == "galaxia" else "leve",
                         "SONS": bool(config.SONS)}
        self.chave = ""
        self.passos = ["bem_vindo"] + ([] if J._ler_chave("chave.txt") else ["chave"]) + ["visual", "sons", "pronto"]
        self.i = 0
        top = self.top = tk.Toplevel(raiz)
        top.title("Configurar o Orion")
        top.configure(bg=FUNDO)
        top.resizable(False, False)
        top.attributes("-topmost", True)
        top.protocol("WM_DELETE_WINDOW", self.concluir)
        try:
            self._img_icone = __import__("PIL.ImageTk", fromlist=["ImageTk"]).PhotoImage(orion_tema.icone_imagem(64))
            top.iconphoto(False, self._img_icone)
        except Exception:
            pass
        # painel da esquerda: arte da galáxia + lista de passos (desenhado uma vez)
        self.lado = tk.Canvas(top, width=270, height=500, bg=LATERAL, highlightthickness=0)
        self.lado.pack(side="left", fill="y")
        self._arte = self._arte_lateral()
        if self._arte:
            self.lado.create_image(0, 0, anchor="nw", image=self._arte)
        self.lado.create_text(28, 36, text=config.NOME_ASSISTENTE, anchor="w", fill=TEXTO, font=UI.fonte(18, "bold"))
        self.lado.create_text(29, 62, text=f"Assistente de voz  ·  v{J.CAMINHOS.VERSAO}", anchor="w", fill=TEXTO3,
                              font=UI.fonte(9))
        nomes = {"bem_vindo": "Boas-vindas", "chave": "Chave do Groq", "visual": "Visual", "sons": "Sons",
                 "pronto": "Tudo pronto"}
        self.marcas = []
        y0 = 500 - 44 * len(self.passos) - 24
        for k, p in enumerate(self.passos):
            y = y0 + k * 44
            bola = self.lado.create_oval(28, y - 11, 50, y + 11, fill=LATERAL, outline=TEXTO3, width=2)
            num = self.lado.create_text(39, y, text=str(k + 1), fill=TEXTO3, font=UI.fonte(9, "bold"))
            nome = self.lado.create_text(64, y, text=nomes[p], anchor="w", fill=TEXTO3, font=UI.fonte(10))
            if k < len(self.passos) - 1:
                self.lado.create_line(39, y + 13, 39, y + 31, fill=BORDA, width=2)
            self.marcas.append((bola, num, nome))

        direita = tk.Frame(top, bg=FUNDO)
        direita.pack(side="left", fill="both")
        self.corpo = tk.Frame(direita, bg=FUNDO, width=560, height=420)
        self.corpo.pack(fill="both", padx=32, pady=(32, 8))
        self.corpo.pack_propagate(False)
        rodape = tk.Frame(direita, bg=FUNDO)
        rodape.pack(fill="x", padx=32, pady=(0, 24))
        self.pontos = tk.Canvas(rodape, width=1, height=1, bg=FUNDO, highlightthickness=0)
        self.b_prox = Botao(rodape, "Próximo", self.proximo, acento=self.acento)
        self.b_prox.pack(side="right")
        self.b_volta = Botao(rodape, "Voltar", self.voltar)
        self.b_volta.pack(side="right", padx=8)
        self.mostrar()
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        top.geometry(f"+{(top.winfo_screenwidth() - w) // 2}+{(top.winfo_screenheight() - h) // 3}")
        top.focus_force()

    # ---------- navegação ----------
    def mostrar(self):
        for w in self.corpo.winfo_children():
            w.destroy()
        getattr(self, "passo_" + self.passos[self.i])()
        for k, (bola, num, nome) in enumerate(self.marcas):       # passos: feito ✓, atual, próximos
            if k < self.i:
                self.lado.itemconfigure(bola, fill=self.acento, outline=self.acento)
                self.lado.itemconfigure(num, text="✓", fill=LATERAL)
                self.lado.itemconfigure(nome, fill=TEXTO2, font=UI.fonte(10))
            elif k == self.i:
                self.lado.itemconfigure(bola, fill=LATERAL, outline=self.acento)
                self.lado.itemconfigure(num, text=str(k + 1), fill=self.acento)
                self.lado.itemconfigure(nome, fill=TEXTO, font=UI.fonte(10, "bold"))
            else:
                self.lado.itemconfigure(bola, fill=LATERAL, outline=TEXTO3)
                self.lado.itemconfigure(num, text=str(k + 1), fill=TEXTO3)
                self.lado.itemconfigure(nome, fill=TEXTO3, font=UI.fonte(10))
        ultimo = self.i == len(self.passos) - 1
        self.b_prox.configure(text="Começar" if ultimo else "Próximo")
        if self.i == 0:
            self.b_volta.pack_forget()
        elif not self.b_volta.winfo_ismapped():
            self.b_volta.pack(side="right", padx=8)

    def proximo(self):
        self._guardar()
        if self.i == len(self.passos) - 1:
            self.concluir(boas_vindas=True)
            return
        self.i += 1
        self.mostrar()

    def voltar(self):
        self._guardar()
        self.i = max(0, self.i - 1)
        self.mostrar()

    def _guardar(self):
        if hasattr(self, "e_nome") and self.e_nome.winfo_exists():
            self.escolhas["SEU_NOME"] = self.e_nome.get().strip()
        if hasattr(self, "e_chave") and self.e_chave.winfo_exists():
            self.chave = self.e_chave.get().strip()

    def concluir(self, boas_vindas=False):
        self._guardar()
        if self.chave:
            (J.DADOS / "chave.txt").write_text(self.chave + "\n", encoding="utf-8")
            J.atualizar_chaves()
        config.salvar(**{k: v for k, v in self.escolhas.items() if k != "SEU_NOME" or v}, CONFIGURADO=True)
        self.app.gal_falhou = False
        self.app.reconstruir()
        self.top.destroy()
        if boas_vindas:
            nome = config.SEU_NOME or ""
            frase = f"Tudo pronto{', ' + nome if nome else ''}. É só dizer: Hey Orion."
            E = getattr(self.app, "E", None)

            def falar():
                # O Orion aparece falando e só some quando a fala termina (antes era um tempo fixo de 4 s).
                try:
                    import orion_sons
                    if E is not None and E.modo == "dormindo":
                        E.voce, E.resposta, E.modo = "", frase, "falando"
                    orion_sons.tocar("abrir", esperar=True)
                    J.falar(frase)
                    orion_sons.tocar("fechar")
                except Exception as e:
                    J.log(f"boas-vindas: {e!r}")
                finally:
                    if E is not None and E.modo == "falando" and E.resposta == frase:
                        E.modo = "dormindo"
            self.threading.Thread(target=falar, daemon=True).start()

    def _arte_lateral(self):
        """Fundo do painel: degradê escuro com a galáxia do tema no meio (renderizado uma vez)."""
        try:
            import random
            from PIL import Image, ImageDraw, ImageTk
            import orion_galaxia
            w, h = 270, 500
            img = Image.new("RGBA", (w, h), LATERAL)
            d = ImageDraw.Draw(img)
            topo = orion_tema.mistura(LATERAL, self.acento, 0.10)
            for y in range(h):                                     # degradê do topo para baixo
                d.line((0, y, w, y), fill=orion_tema.mistura(topo, LATERAL, min(1.0, y / (h * 0.75))))
            rnd = random.Random(9)
            for _ in range(70):
                x, y, k = rnd.uniform(0, w), rnd.uniform(0, h), rnd.random()
                r = 0.5 + 1.2 * k ** 3
                d.ellipse((x - r, y - r, x + r, y + r), fill=orion_tema.mistura(LATERAL, self.T["estrela"], 0.2 + 0.6 * k))
            g = orion_galaxia.Galaxia()
            g.construir(0.78, self.T)
            gal = g.desenhar(4.0, "falando", 0.45, 1.0)
            gal = gal.crop((0, 0, gal.size[0], min(gal.size[1], int(g.cy * 2))))
            img.alpha_composite(gal, ((w - gal.size[0]) // 2, 92))
            d = ImageDraw.Draw(img)
            d.line((w - 1, 0, w - 1, h), fill=BORDA)
            return ImageTk.PhotoImage(img.convert("RGB"))
        except Exception:
            return None

    # ---------- peças ----------
    def _titulo(self, titulo, sub):
        tk.Label(self.corpo, text=titulo, bg=FUNDO, fg=TEXTO, font=UI.fonte(20, "bold")).pack(anchor="w")
        tk.Label(self.corpo, text=sub, bg=FUNDO, fg=TEXTO2, font=UI.fonte(10), wraplength=520,
                 justify="left").pack(anchor="w", pady=(6, 20))

    def _entrada(self, valor, oculto=False):
        borda = tk.Frame(self.corpo, bg=BORDA, padx=1, pady=1)
        borda.pack(anchor="w", fill="x")
        e = tk.Entry(borda, bg=CAMPO, fg=TEXTO, insertbackground=TEXTO, relief="flat", bd=0,
                     highlightthickness=0, font=UI.fonte(12), show="•" if oculto else "")
        e.pack(fill="x", ipady=8, padx=10)
        e.insert(0, valor)
        e.bind("<FocusIn>", lambda ev: borda.configure(bg=self.acento))
        e.bind("<FocusOut>", lambda ev: borda.configure(bg=BORDA))
        e.bind("<Return>", lambda ev: self.proximo())
        return e

    def _cartoes(self, opcoes, chave, ao_escolher=None):
        """Cartões lado a lado; o escolhido fica com a borda colorida."""
        linha = tk.Frame(self.corpo, bg=FUNDO)
        linha.pack(anchor="w", fill="x")
        caixas = {}

        def marcar(valor):
            self.escolhas[chave] = valor
            for v, cx in caixas.items():
                cx.configure(bg=self.acento if v == valor else BORDA)
            if ao_escolher:
                ao_escolher(valor)
        for valor, titulo, selo, texto, desenho in opcoes:
            caixa = tk.Frame(linha, bg=BORDA, padx=2, pady=2, cursor="hand2")
            caixa.pack(side="left", padx=(0, 12))
            miolo = tk.Frame(caixa, bg=CARTAO, padx=14, pady=12)
            miolo.pack()
            cv = tk.Canvas(miolo, width=222, height=124, bg=CARTAO, highlightthickness=0)
            cv.pack()
            desenho(cv)
            tk.Label(miolo, text=titulo, bg=CARTAO, fg=TEXTO, font=UI.fonte(12, "bold")).pack(anchor="w", pady=(8, 0))
            tk.Label(miolo, text=selo, bg=CARTAO, fg=self.acento, font=UI.fonte(9, "bold")).pack(anchor="w")
            tk.Label(miolo, text=texto, bg=CARTAO, fg=TEXTO2, font=UI.fonte(9), wraplength=222,
                     justify="left").pack(anchor="w", pady=(4, 0))
            for w in (caixa, miolo, cv) + tuple(miolo.winfo_children()):
                w.bind("<Button-1>", lambda e, v=valor: marcar(v))
            caixas[valor] = caixa
        for v, cx in caixas.items():               # marca o atual (sem tocar som ao abrir o passo)
            cx.configure(bg=self.acento if v == self.escolhas[chave] else BORDA)

    # ---------- passos ----------
    def passo_bem_vindo(self):
        cv = tk.Canvas(self.corpo, width=96, height=96, bg=FUNDO, highlightthickness=0)
        cv.pack(anchor="w", pady=(0, 10))
        desenhar_orb_leve(cv, 48, 48, 44, self.T)
        self._titulo("Configuração inicial",
                     "Leva menos de um minuto. Tudo pode ser alterado depois em Configurações.")
        tk.Label(self.corpo, text="Como devo chamar você?", bg=FUNDO, fg=TEXTO2, font=UI.fonte(10)).pack(
            anchor="w", pady=(0, 6))
        self.e_nome = self._entrada(self.escolhas["SEU_NOME"])
        self.e_nome.focus_set()

    def passo_chave(self):
        import webbrowser
        self._titulo("Chave de API do Groq",
                     "Necessária para entender a sua voz e responder. Crie uma conta gratuita, gere uma chave "
                     "e cole abaixo. Ela fica armazenada apenas neste computador.")
        Botao(self.corpo, "Obter chave gratuita", lambda: webbrowser.open("https://console.groq.com/keys"),
              acento=self.acento).pack(anchor="w", pady=(0, 14))
        tk.Label(self.corpo, text="Chave (começa com gsk_):", bg=FUNDO, fg=TEXTO2, font=UI.fonte(10)).pack(
            anchor="w", pady=(0, 6))
        self.e_chave = self._entrada(self.chave, oculto=True)
        tk.Label(self.corpo, text="Você pode pular esta etapa e adicionar a chave depois em Configurações > Chaves de API.", bg=FUNDO,
                 fg=TEXTO3, font=UI.fonte(9)).pack(anchor="w", pady=(8, 0))

    def passo_visual(self):
        from PIL import Image, ImageTk
        self._titulo("Estilo visual", "Os dois estilos reagem à voz durante a conversa.")
        self._img_gal = None
        try:
            import orion_galaxia
            g = orion_galaxia.Galaxia()
            g.construir(0.75, self.T)
            img = g.desenhar(3.0, "falando", 0.6, 1.0)
            fundo = Image.new("RGBA", img.size, tuple(int(CARTAO[i:i + 2], 16) for i in (1, 3, 5)) + (255,))
            fundo.alpha_composite(img)
            fundo = fundo.crop((0, 0, img.size[0], min(img.size[1], int(g.cy * 2 + 4))))
            fundo.thumbnail((236, 130))
            self._img_gal = ImageTk.PhotoImage(fundo.convert("RGB"))
        except Exception:
            pass

        def gal(cv):
            if self._img_gal:
                cv.create_image(118, 65, image=self._img_gal)
            else:
                desenhar_orb_leve(cv, 118, 65, 56, self.T)
        self._cartoes((("galaxia", "Galáxia", "Recomendado",
                        "Animação completa, sincronizada com a fala.", gal),
                       ("leve", "Leve", "Menor consumo", "Orb minimalista, com uso mínimo de processamento.",
                        lambda cv: desenhar_orb_leve(cv, 118, 65, 56, self.T))), "VISUAL")

    def passo_sons(self):
        self._titulo("Efeitos sonoros", "Um som breve ao abrir e ao fechar. Clique para ouvir.")

        def onda(cv, ligado):
            import math
            pts = []
            for i in range(60):
                x = 28 + i * 3.1
                a = (22 if ligado else 2) * math.exp(-((i - 30) / 14) ** 2)
                pts += (x, 65 + a * math.sin(i * 0.9))
            cv.create_line(*pts, fill=self.acento if ligado else TEXTO3, width=2, smooth=True)
            cv.create_text(118, 112, text="♪ abrir   ♪ fechar" if ligado else "silêncio", fill=TEXTO3,
                           font=UI.fonte(9))

        def ouvir(v):
            if v:
                import orion_sons

                def tocar():
                    orion_sons.tocar("abrir", esperar=True, forcar=True)
                    time.sleep(0.25)
                    orion_sons.tocar("fechar", esperar=True, forcar=True)
                self.threading.Thread(target=tocar, daemon=True).start()
        self._cartoes(((True, "Com sons", "Recomendado", "Som de abertura e de fechamento.",
                        lambda cv: onda(cv, True)),
                       (False, "Sem sons", "Silencioso", "Abre e fecha sem efeitos sonoros.",
                        lambda cv: onda(cv, False))), "SONS", ao_escolher=ouvir)

    def passo_pronto(self):
        nome = self.escolhas.get("SEU_NOME") or ""
        self._titulo(f"Tudo pronto{', ' + nome if nome else ''}", "Para começar:")
        for icone, texto in (("mic", "Diga \"Hey Orion\" seguido do comando."),
                             ("velocidade", f"{(config.ATALHO_CHAMAR or 'ctrl+alt+o').upper()} ativa o assistente pelo teclado."),
                             ("mao", f"\"{config.PALAVRA_DISPENSAR.capitalize()}\" oculta o assistente; \"desliga o Orion\" encerra."),
                             ("geral", "As Configurações ficam no ícone do Orion na bandeja.")):
            cartao = Cartao(self.corpo)
            cartao.pack(fill="x", pady=3)
            linha = tk.Frame(cartao.dentro, bg=CARTAO, padx=14, pady=10)
            linha.pack(fill="x")
            tk.Label(linha, text=ICONES[icone], bg=CARTAO, fg=self.acento, font=(UI.icones, 13)).pack(
                side="left", padx=(0, 12))
            tk.Label(linha, text=texto, bg=CARTAO, fg=TEXTO2, font=UI.fonte(10), wraplength=440,
                     justify="left").pack(side="left")


def abrir(app, E):
    """Abre (ou traz para frente) a janela de Configurações."""
    global _janela
    if _janela is not None:
        try:
            _janela.top.deiconify()
            _janela.top.lift()
            _janela.top.focus_force()
            return
        except Exception:
            _janela = None
    _janela = Configuracoes(app, E)


# ============================================================
#  WIDGETS NO ESTILO WINDOWS 11
# ============================================================
def ret_arredondado(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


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
        if w < 10:
            return
        self.itemconfigure(self.janela, width=w - 2)
        self.configure(height=h)
        self.delete("fundo")
        ret_arredondado(self, 0, 0, w - 1, h - 1, RAIO, fill=self.cor, outline=BORDA, tags="fundo")
        self.tag_lower("fundo")


class Alternador(tk.Frame):
    """Interruptor Ativado/Desativado do Windows 11."""

    def __init__(self, pai, valor, ao_mudar, acento):
        super().__init__(pai, bg=pai["bg"])
        self.valor, self.ao_mudar, self.acento = bool(valor), ao_mudar, acento
        self.rotulo = tk.Label(self, bg=pai["bg"], fg=TEXTO2, font=UI.fonte(10))
        self.rotulo.pack(side="left", padx=(0, 10))
        self.c = tk.Canvas(self, width=42, height=22, bg=pai["bg"], highlightthickness=0, cursor="hand2")
        self.c.pack(side="left")
        for w in (self.c, self.rotulo):
            w.bind("<Button-1>", self._clique)
        self._desenhar()

    def _desenhar(self):
        c = self.c
        c.delete("all")
        if self.valor:
            ret_arredondado(c, 1, 1, 41, 21, 10, fill=self.acento, outline=self.acento)
            c.create_oval(25, 6, 35, 16, fill=FUNDO, outline="")
        else:
            ret_arredondado(c, 1, 1, 41, 21, 10, fill=CAMPO, outline=TEXTO3)
            c.create_oval(7, 7, 15, 15, fill=TEXTO3, outline="")
        self.rotulo.configure(text="Ativado" if self.valor else "Desativado")

    def _clique(self, _=None):
        self.valor = not self.valor
        self._desenhar()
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
          "barra": "\ue737", "som": "\ue767", "teclado": "\ue765"}


# ============================================================
#  JANELA
# ============================================================
class Configuracoes:
    def __init__(self, app, E):
        self.app, self.E = app, E
        top = self.top = tk.Toplevel(app.root)
        UI.preparar(top)
        top.title("Orion — Configurações")
        top.configure(bg=FUNDO)
        top.geometry("960x700")
        top.minsize(800, 560)
        top.protocol("WM_DELETE_WINDOW", self.fechar)
        self.acento = self._cor_acento()
        try:
            top.iconphoto(False, self._icone_janela())
        except Exception:
            pass
        top.update_idletasks()
        self._barra_escura()

        # --- barra lateral ---
        lateral = tk.Frame(top, bg=LATERAL, width=244)
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        cab = tk.Frame(lateral, bg=LATERAL)
        cab.pack(fill="x", padx=16, pady=(20, 18))
        self.mini = tk.Canvas(cab, width=46, height=46, bg=LATERAL, highlightthickness=0)
        self.mini.pack(side="left")
        self._desenhar_mini(self.mini, 23, 23, 21)
        tt = tk.Frame(cab, bg=LATERAL)
        tt.pack(side="left", padx=10)
        tk.Label(tt, text=config.NOME_ASSISTENTE, bg=LATERAL, fg=TEXTO, font=UI.titulo(15)).pack(anchor="w")
        selo = tk.Canvas(tt, height=18, width=10, bg=LATERAL, highlightthickness=0)
        selo.pack(anchor="w", pady=(2, 0))
        texto_v = f"v{J.CAMINHOS.VERSAO}"
        wv = tkfont.Font(font=UI.fonte(8, "bold")).measure(texto_v) + 14
        selo.configure(width=wv)
        ret_arredondado(selo, 0, 0, wv - 1, 17, 8, fill=orion_tema.mistura(LATERAL, self.acento, 0.18), outline="")
        selo.create_text(wv / 2, 9, text=texto_v, fill=self.acento, font=UI.fonte(8, "bold"))

        grupos = [("Assistente", [("geral", "Geral"), ("voz", "Voz e áudio"), ("escuta", "Escuta e ativação"),
                                  ("aparencia", "Aparência")]),
                  ("Recursos", [("integracoes", "Integrações"), ("pastas", "Acesso a pastas"),
                                ("barra", "Barra de tarefas")]),
                  ("Sistema", [("chaves", "Chaves de API"), ("sobre", "Sobre")])]
        self.paginas = [p for _, itens in grupos for p in itens]
        self.subtitulos = {
            "geral": "Perfil, nome do assistente e inicialização.",
            "voz": "Voz de resposta, velocidade da fala e efeitos sonoros.",
            "escuta": "Modo conversa, atalhos de ativação e sensibilidade do microfone.",
            "aparencia": "Tema, estilo do orb e legenda na tela.",
            "pastas": "Pastas em que o assistente pode procurar, abrir e editar arquivos.",
            "chaves": "Chaves dos serviços de IA usados para entender e responder.",
            "integracoes": "Personalidade, alertas, reconhecimento do locutor, e-mail, OBS e WhatsApp.",
            "barra": "Barra de tarefas e menu Iniciar próprios, integrados ao assistente.",
            "sobre": "Versão, registro de atividade e comandos de voz.",
        }
        self.itens_nav = {}
        self._estrela2 = orion_tema.tema().get("acento2", self.acento)
        for titulo_grupo, itens in grupos:
            tk.Label(lateral, text=titulo_grupo, bg=LATERAL, fg=TEXTO3, font=UI.fonte(9), anchor="w").pack(
                fill="x", padx=26, pady=(14, 4))
            for chave, nome in itens:
                self.itens_nav[chave] = self._item_nav(lateral, chave, nome)

        # rodapé da lateral: status e GitHub
        rodape = tk.Frame(lateral, bg=LATERAL)
        rodape.pack(side="bottom", fill="x", padx=16, pady=16)
        status = tk.Frame(rodape, bg=LATERAL)
        status.pack(fill="x")
        self.ponto_status = tk.Canvas(status, width=10, height=10, bg=LATERAL, highlightthickness=0)
        self.ponto_status.pack(side="left", padx=(2, 8))
        self.texto_status = tk.Label(status, text="", bg=LATERAL, fg=TEXTO3, font=UI.fonte(9))
        self.texto_status.pack(side="left")
        git = tk.Label(rodape, text="Repositório no GitHub", bg=LATERAL, fg=TEXTO3, font=UI.fonte(9), cursor="hand2",
                       anchor="w")
        git.pack(fill="x", padx=(2, 0), pady=(8, 0))
        git.bind("<Button-1>", lambda e: webbrowser.open(J.CAMINHOS.REPOSITORIO))
        git.bind("<Enter>", lambda e: git.configure(fg=self.acento))
        git.bind("<Leave>", lambda e: git.configure(fg=TEXTO3))
        self._atualizar_status()

        # --- conteúdo com rolagem ---
        direita = tk.Frame(top, bg=FUNDO)
        direita.pack(side="left", fill="both", expand=True)
        self.cabecalho = tk.Canvas(direita, height=104, bg=FUNDO, highlightthickness=0)
        self.cabecalho.pack(fill="x")
        self._img_cab = self._arte_cabecalho()
        if self._img_cab:
            self.cabecalho.create_image(0, 0, anchor="nw", image=self._img_cab)
        self.titulo = self.cabecalho.create_text(32, 44, text="", anchor="w", fill=TEXTO, font=UI.titulo(26))
        self.subtitulo = self.cabecalho.create_text(33, 80, text="", anchor="w", fill=TEXTO2, font=UI.fonte(10))
        area = tk.Frame(direita, bg=FUNDO)
        area.pack(fill="both", expand=True, padx=(18, 0))
        self.rolagem = tk.Canvas(area, bg=FUNDO, highlightthickness=0)
        self.rolagem.pack(side="left", fill="both", expand=True)
        self.conteudo = tk.Frame(self.rolagem, bg=FUNDO)
        self.janela_conteudo = self.rolagem.create_window(0, 0, anchor="nw", window=self.conteudo)
        self.conteudo.bind("<Configure>", lambda e: self.rolagem.configure(scrollregion=self.rolagem.bbox("all")))
        self.rolagem.bind("<Configure>", lambda e: self.rolagem.itemconfigure(self.janela_conteudo, width=e.width - 30))
        top.bind_all("<MouseWheel>", self._rolar)

        # --- aviso "Salvo" ---
        self.aviso = tk.Label(top, text="", bg=CONTROLE, fg=TEXTO, font=UI.fonte(10), padx=16, pady=9,
                              highlightthickness=1, highlightbackground=CONTROLE_BORDA)
        self.mostrar("geral")
        top.after(150, lambda: (top.lift(), top.focus_force()))

    # ---------- janela ----------
    def _barra_escura(self):
        try:
            hwnd = ctypes.windll.user32.GetParent(self.top.winfo_id())
            sim = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(sim), 4)      # barra de título escura
            cor = ctypes.c_int(int(FUNDO[5:7] + FUNDO[3:5] + FUNDO[1:3], 16))          # mesma cor do fundo
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cor), 4)      # cor da barra (Win 11)
            canto = ctypes.c_int(2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(canto), 4)    # cantos arredondados
        except Exception:
            pass

    def _arte_cabecalho(self):
        """Faixa do topo: brilho suave da cor do tema + estrelinhas (desenhada uma vez com o Pillow)."""
        try:
            import random
            from PIL import Image, ImageDraw, ImageFilter, ImageTk
            w, h = 1600, 104
            T = orion_tema.tema()
            img = Image.new("RGB", (w, h), FUNDO)
            brilho = Image.new("L", (w, h), 0)
            d = ImageDraw.Draw(brilho)
            d.ellipse((w * 0.40, -h * 1.6, w * 0.85, h * 1.2), fill=30)
            brilho = brilho.filter(ImageFilter.GaussianBlur(60))
            img = Image.composite(Image.new("RGB", (w, h), T["acento"]), img, brilho)
            d = ImageDraw.Draw(img)
            rnd = random.Random(4)
            for _ in range(70):
                x, y, k = rnd.uniform(0, w), rnd.uniform(0, h), rnd.random()
                cor = orion_tema.mistura(FUNDO, T["estrela"], 0.25 + 0.6 * k)
                r = 0.6 + 1.1 * k ** 3
                d.ellipse((x - r, y - r, x + r, y + r), fill=cor)
            d.line((0, h - 1, w, h - 1), fill=BORDA)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    def _atualizar_status(self):
        try:
            pausado = bool(getattr(self.E, "pausado", False))
            cor = "#e8b04a" if pausado else "#4ade80"
            self.ponto_status.delete("all")
            self.ponto_status.create_oval(1, 1, 9, 9, fill=cor, outline="")
            self.texto_status.configure(text="Escuta pausada" if pausado else "Escuta ativa")
            self.top.after(1500, self._atualizar_status)
        except tk.TclError:
            pass

    def _cor_acento(self):
        return orion_tema.tema()["acento"]

    def _tema(self, nome=None):
        return orion_tema.TEMAS.get(nome or config.TEMA, orion_tema.TEMAS["gelo_dourado"])

    def _icone_janela(self):
        from PIL import ImageTk
        self._img_icone = ImageTk.PhotoImage(orion_tema.icone_imagem(64))
        return self._img_icone

    def _desenhar_mini(self, c, cx, cy, R, nome_tema=None):
        """Orb pequeno (estilo Leve) para o cabeçalho e para escolher o tema."""
        desenhar_orb_leve(c, cx, cy, R, self._tema(nome_tema))

    def fechar(self):
        global _janela
        try:
            self.top.unbind_all("<MouseWheel>")
        except Exception:
            pass
        self.top.destroy()
        _janela = None

    def _rolar(self, e):
        try:
            if self.conteudo.winfo_height() > self.rolagem.winfo_height():
                self.rolagem.yview_scroll(int(-e.delta / 120), "units")
        except Exception:
            pass

    def salvo(self, texto="Salvo"):
        self.aviso.configure(text=f"✓  {texto}")
        self.aviso.place(relx=1.0, rely=1.0, x=-20, y=-20, anchor="se")
        if hasattr(self, "_t_aviso"):
            self.top.after_cancel(self._t_aviso)
        self._t_aviso = self.top.after(1600, self.aviso.place_forget)

    def salvar(self, **valores):
        config.salvar(**valores)
        self.salvo()

    # ---------- navegação ----------
    def _item_nav(self, pai, chave, nome):
        f = tk.Frame(pai, bg=LATERAL, cursor="hand2")
        f.pack(fill="x", padx=10, pady=1)
        ic = tk.Label(f, text=ICONES[chave], bg=LATERAL, fg=TEXTO3, font=UI.icone(12))
        ic.pack(side="left", padx=(14, 12), pady=8)
        tx = tk.Label(f, text=nome, bg=LATERAL, fg=TEXTO2, font=UI.fonte(10))
        tx.pack(side="left")
        estrela = tk.Canvas(f, width=14, height=14, bg=LATERAL, highlightthickness=0)
        estrela.pack(side="right", padx=(0, 12))
        partes = (f, ic, tx, estrela)

        def cor(bg):
            ativo = self.atual == chave
            for w in partes:
                w.configure(bg=bg)
            ic.configure(fg=self.acento if ativo else TEXTO3)
            tx.configure(fg=TEXTO if ativo else TEXTO2)
            estrela.delete("all")
            if ativo:      # estrela de quatro pontas (a do Orion), em vez da barrinha genérica
                estrela.create_polygon(7, 0, 8.6, 5.4, 14, 7, 8.6, 8.6, 7, 14, 5.4, 8.6, 0, 7, 5.4, 5.4,
                                       fill=self._estrela2, outline="")

        for w in partes:
            w.bind("<Button-1>", lambda e: self.mostrar(chave))
            w.bind("<Enter>", lambda e: cor(NAV_SEL if self.atual == chave else NAV_HOVER))
            w.bind("<Leave>", lambda e: cor(NAV_SEL if self.atual == chave else LATERAL))
        return cor

    def mostrar(self, chave):
        self.atual = chave
        for k, cor in self.itens_nav.items():
            cor(NAV_SEL if k == chave else LATERAL)
        for w in self.conteudo.winfo_children():
            w.destroy()
        self.rolagem.yview_moveto(0)
        self.cabecalho.itemconfigure(self.titulo, text=dict(self.paginas)[chave])
        self.cabecalho.itemconfigure(self.subtitulo, text=self.subtitulos.get(chave, ""))
        getattr(self, f"pagina_{chave}")()

    # ---------- blocos de página ----------
    def secao(self, texto):
        """Título da seção; as linhas seguintes entram num único painel."""
        tk.Label(self.conteudo, text=texto, bg=FUNDO, fg=TEXTO, font=UI.titulo(12),
                 anchor="w").pack(fill="x", padx=(12, 0), pady=(22, 8))
        self._painel = None

    def _painel_atual(self):
        if getattr(self, "_painel", None) is None or not self._painel.winfo_exists():
            self._painel = Cartao(self.conteudo)
            self._painel.pack(fill="x", padx=(10, 0), pady=0)
            self._painel.linhas = 0
        return self._painel

    def linha(self, icone, titulo, descricao, controle_fn):
        """Uma linha de configuração dentro do painel da seção: título, descrição e o controle à direita.
        (`icone` ficou só por compatibilidade: as linhas não levam mais ícone.)"""
        painel = self._painel_atual()
        if painel.linhas:
            tk.Frame(painel.dentro, bg=SEPARADOR, height=1).pack(fill="x", padx=18)
        painel.linhas += 1
        d = tk.Frame(painel.dentro, bg=CARTAO)
        d.pack(fill="x")
        # o controle reserva o espaço dele primeiro; o texto quebra linha no que sobrar
        direita = tk.Frame(d, bg=CARTAO)
        direita.pack(side="right", padx=18)
        textos = tk.Frame(d, bg=CARTAO)
        textos.pack(side="left", fill="x", expand=True, padx=(20, 12), pady=13)
        tk.Label(textos, text=titulo, bg=CARTAO, fg=TEXTO, font=UI.fonte(10), anchor="w").pack(fill="x")
        if descricao:
            desc = tk.Label(textos, text=descricao, bg=CARTAO, fg=TEXTO3, font=UI.fonte(9), anchor="w",
                            justify="left", wraplength=380)
            desc.pack(fill="x", pady=(2, 0))
            # quebra no espaço que sobrou ao lado do controle (nunca corta o texto)
            textos.bind("<Configure>", lambda e, lb=desc: lb.configure(wraplength=max(160, min(460, e.width))))
        controle_fn(direita)
        return d

    # ---------- páginas ----------
    def pagina_geral(self):
        self.secao("Perfil")
        self.linha("pessoa", "Seu nome", "Como o assistente se dirige a você. Em branco, usa \"senhor\".",
                   lambda p: Campo(p, config.SEU_NOME, lambda v: self.salvar(SEU_NOME=v), self.acento).pack())
        self.linha("robo", "Nome do assistente", f"Palavra de ativação: \"Hey {config.NOME_ASSISTENTE}\".",
                   lambda p: Campo(p, config.NOME_ASSISTENTE, self._mudar_nome, self.acento).pack())
        self.linha("pasta", "Cidade", "Usada para previsão do tempo e alertas de chuva.",
                   lambda p: Campo(p, config.CIDADE, lambda v: self.salvar(CIDADE=v), self.acento).pack())
        self.secao("Inicialização")
        self.linha("windows", "Iniciar com o Windows", "Abre o assistente automaticamente ao entrar no Windows.",
                   lambda p: Alternador(p, iniciar_com_windows_ativo(), self._alternar_inicio, self.acento).pack())
        self.linha("pausa", "Pausar escuta", "Desativa o microfone, inclusive a palavra de ativação, até ser retomada.",
                   lambda p: Alternador(p, self.E.pausado, self._pausar, self.acento).pack())

    def pagina_voz(self):
        self.secao("Fala")
        self.linha("voz", "Voz", "Voz neural da Microsoft. Requer conexão com a internet.",
                   lambda p: Lista(p, VOZES, config.VOZ, lambda v: self.salvar(VOZ=v)).pack())

        def vel(p):
            atual = int(str(config.VELOCIDADE_VOZ).replace("%", "") or 0)
            Deslizador(p, -20, 40, atual, 5, lambda v: f"{int(v):+d}%",
                       lambda v: self.salvar(VELOCIDADE_VOZ=f"{int(v):+d}%"), self.acento).pack()
        self.linha("velocidade", "Velocidade da fala", None, vel)
        self.linha("voz", "Testar voz", "Reproduz uma frase com a voz e a velocidade atuais.",
                   lambda p: Botao(p, "Testar", self._testar_voz).pack())
        self.secao("Efeitos sonoros")
        self.linha("voz", "Sons de abertura e fechamento", "Efeito sonoro quando o assistente aparece e quando é dispensado.",
                   lambda p: Alternador(p, config.SONS, lambda v: self.salvar(SONS=v), self.acento).pack())
        self.linha("velocidade", "Volume dos efeitos", None,
                   lambda p: Deslizador(p, 10, 100, int(config.VOLUME_SONS), 5, lambda v: f"{int(v)}%",
                                        lambda v: self.salvar(VOLUME_SONS=int(v)), self.acento).pack())
        self.linha("voz", "Testar efeitos", None, lambda p: Botao(p, "Reproduzir", self._testar_sons).pack())

    def pagina_escuta(self):
        self.secao("Conversa")
        self.linha("conversa", "Modo conversa",
                   "Após responder, continua ouvindo sem exigir a palavra de ativação.",
                   lambda p: Alternador(p, config.MODO_CONVERSA, lambda v: self.salvar(MODO_CONVERSA=v),
                                        self.acento).pack())
        self.linha("conversa", "Tempo de espera", "Por quanto tempo o modo conversa aguarda uma nova fala.",
                   lambda p: Deslizador(p, 3, 20, config.CONVERSA_SEGUNDOS, 1, lambda v: f"{int(v)} s",
                                        lambda v: self.salvar(CONVERSA_SEGUNDOS=int(v)), self.acento).pack())
        self.linha("mao", "Palavra para dispensar",
                   "Encerra a interação e oculta o orb. \"Pode minimizar\" e \"fecha o orb\" também funcionam.",
                   lambda p: Campo(p, config.PALAVRA_DISPENSAR, lambda v: v and self.salvar(PALAVRA_DISPENSAR=v),
                                   self.acento, largura=18).pack())
        self.linha("mao", "Atalho de teclado", "Ativa ou oculta o assistente sem falar. Exemplos: ctrl+alt+o, ctrl+shift+espaco, "
                   "f9. Aplicado após reiniciar. Em branco, desativado.",
                   lambda p: Campo(p, config.ATALHO_CHAMAR, lambda v: self.salvar(ATALHO_CHAMAR=v.lower()),
                                   self.acento, largura=18).pack())
        self.secao("Microfone")
        estado_det = J.PORTEIRO.status if J.PORTEIRO else "desligado"
        self.linha("mic", "Detecção local da palavra de ativação",
                   "Reconhecida no próprio computador, sem internet. Apenas o comando seguinte é enviado para a nuvem.",
                   lambda p: tk.Label(p, text=estado_det.capitalize(), bg=CARTAO,
                                      fg=self.acento if estado_det == "ativo" else TEXTO3, font=UI.fonte(10)).pack())

        def sens(p):
            # 1 = pouco sensível (ignora barulho) ... 10 = muito sensível
            atual = round(1 + (5.0 - float(config.SENSIBILIDADE)) / 0.39)
            Deslizador(p, 1, 10, max(1, min(10, atual)), 1, lambda v: f"{int(v)}",
                       lambda v: self.salvar(SENSIBILIDADE=round(5.0 - (v - 1) * 0.39, 2)), self.acento).pack()
        self.linha("mic", "Sensibilidade do microfone",
                   "Aumente se a sua voz não for detectada; diminua se ruídos ativarem o assistente.", sens)

    def pagina_aparencia(self):
        self.secao("Tema")
        cartao = Cartao(self.conteudo)
        cartao.pack(fill="x", padx=(10, 0), pady=2)
        grade = tk.Frame(cartao.dentro, bg=CARTAO)
        grade.pack(padx=16, pady=16, anchor="w")
        for k, (chave, T) in enumerate(orion_tema.TEMAS.items()):
            sel = chave == config.TEMA
            caixa = tk.Frame(grade, bg=T["acento"] if sel else BORDA, padx=2, pady=2, cursor="hand2")
            caixa.grid(row=0, column=k, padx=6)
            miolo = tk.Frame(caixa, bg=CARTAO_HOVER)
            miolo.pack()
            cv = tk.Canvas(miolo, width=96, height=84, bg=CARTAO_HOVER, highlightthickness=0)
            cv.pack(padx=8, pady=(8, 2))
            self._desenhar_mini(cv, 48, 42, 38, chave)
            nome = tk.Label(miolo, text=T["nome"], bg=CARTAO_HOVER, fg=TEXTO, font=UI.fonte(9))
            nome.pack(pady=(0, 8))
            for w in (caixa, miolo, cv, nome):
                w.bind("<Button-1>", lambda e, ch=chave: self._mudar_tema(ch))

        self.secao("Visual")
        self.linha("olho", "Estilo",
                   "Galáxia: animação completa, reage à voz. "
                   "Leve: orb minimalista, com menor uso de processamento.",
                   lambda p: Lista(p, VISUAIS, "galaxia" if config.VISUAL == "galaxia" else "leve",
                                   self._mudar_visual).pack())
        self.secao("Orb")
        self.linha("tamanho", "Tamanho", None,
                   lambda p: Deslizador(p, 0.6, 1.6, float(config.TAMANHO_BOLINHA), 0.1, lambda v: f"{v:.1f}x",
                                        self._mudar_tamanho, self.acento).pack())
        self.secao("Área de trabalho")
        self.linha("olho", "Orb central",
                   "Sem nenhuma janela em primeiro plano, o orb aparece ampliado no centro da tela.",
                   lambda p: Alternador(p, config.ORB_CENTRAL, lambda v: self.salvar(ORB_CENTRAL=v), self.acento).pack())
        self.linha("tamanho", "Tamanho do orb central", None,
                   lambda p: Deslizador(p, 1.2, 3.0, float(config.TAMANHO_CENTRAL), 0.1, lambda v: f"{v:.1f}x",
                                        lambda v: self.salvar(TAMANHO_CENTRAL=round(v, 1)), self.acento).pack())
        self.secao("Legenda")
        self.linha("legenda", "Mostrar legenda", "Exibe a transcrição da sua fala e a resposta abaixo do orb.",
                   lambda p: Alternador(p, config.MOSTRAR_LEGENDA, lambda v: self.salvar(MOSTRAR_LEGENDA=v),
                                        self.acento).pack())
        self.linha("olho", "Pré-visualizar", "Exibe o orb por 3 segundos com as opções atuais.",
                   lambda p: Botao(p, "Pré-visualizar", self._previa).pack())

    def pagina_pastas(self):
        self.secao("Pastas autorizadas")
        fixas = {k.lower() for k in config.PASTAS}
        extras = J.carregar_json(J.ARQ_PASTAS, {})
        for apelido, caminho in J._raizes().items():
            def ctrl(p, a=apelido):
                if a in fixas:
                    tk.Label(p, text="Padrão", bg=CARTAO, fg=TEXTO3, font=UI.fonte(9)).pack()
                else:
                    Botao(p, "Remover", lambda: self._remover_pasta(a)).pack()
            self.linha("pasta", apelido.capitalize(), str(caminho), ctrl)
        if not extras:
            tk.Label(self.conteudo, text="As pastas padrão são definidas em config.py. As pastas adicionadas aqui podem ser removidas a qualquer momento.",
                     bg=FUNDO, fg=TEXTO3, font=UI.fonte(9), anchor="w").pack(fill="x", padx=12, pady=(6, 0))
        rodape = tk.Frame(self.conteudo, bg=FUNDO)
        rodape.pack(fill="x", padx=10, pady=14)
        Botao(rodape, "Adicionar pasta", self._adicionar_pasta, acento=self.acento).pack(side="left")

    def pagina_integracoes(self):
        import orion_extras as X
        self.secao("Personalidade")
        self.linha("robo", "Estilo de resposta", "Tom das respostas. Também pode ser alterado por voz, por exemplo: \"fica no modo Jarvis\".",
                   lambda p: Lista(p, [(k, n) for k, (n, _) in X.PERSONALIDADES.items()],
                                   getattr(config, "PERSONALIDADE", "padrao"),
                                   lambda v: self.salvar(PERSONALIDADE=v)).pack())
        self.secao("Alertas")
        self.linha("sino", "Alertas automáticos", "Previsão de chuva (requer cidade), disco quase cheio, memória alta e "
                   "atualizações. Silenciados das 23h às 7h.",
                   lambda p: Alternador(p, getattr(config, "AVISOS", True), lambda v: self.salvar(AVISOS=v),
                                        self.acento).pack())
        self.linha("sino", "Ler notificações em voz alta", "Lê as notificações do Windows (WhatsApp, Discord e outros) quando chegam. "
                   "Com a opção desativada, diga \"lê minhas notificações\".",
                   lambda p: Alternador(p, getattr(config, "LER_NOTIFICACOES", False),
                                        lambda v: self.salvar(LER_NOTIFICACOES=v), self.acento).pack())
        self.secao("Reconhecimento do locutor")
        tem = X.voz_cadastrada()
        self.linha("rosto", "Perfil de voz" + (": cadastrado" if tem else ": não cadastrado"),
                   "Leia três frases para criar o perfil. Os dados ficam apenas neste computador.",
                   lambda p: Botao(p, "Refazer" if tem else "Cadastrar", self._cadastrar_voz,
                                   acento=None if tem else self.acento).pack())
        self.linha("rosto", "Responder apenas à minha voz", "Ignora TV e outras pessoas. Se a sua voz for recusada, "
                   "reduza o rigor ou refaça o perfil.",
                   lambda p: Alternador(p, getattr(config, "SO_MINHA_VOZ", False), self._so_minha_voz,
                                        self.acento).pack())
        self.linha("velocidade", "Rigor da verificação", "1 aceita vozes semelhantes; 10 exige correspondência alta.",
                   lambda p: Deslizador(p, 1, 10, int(getattr(config, "RIGOR_VOZ", 5)), 1, lambda v: f"{int(v)}",
                                        lambda v: self.salvar(RIGOR_VOZ=int(v)), self.acento).pack())
        integ = X.integracoes()
        em = integ.get("email") or {}
        self.secao("E-mail")
        self.linha("email", "Endereço", "Gmail, Yahoo, iCloud, UOL, BOL e outros. Acesso somente leitura: nada é apagado, marcado ou enviado.",
                   lambda p: Campo(p, em.get("endereco", ""), lambda v: self._integ("email", endereco=v.strip()),
                                   self.acento, largura=26).pack())
        self.linha("chaves", "Senha de app", "Diferente da senha da conta. No Gmail, gere em myaccount.google.com/apppasswords "
                   "(requer verificação em duas etapas).",
                   lambda p: Campo(p, em.get("senha", ""), lambda v: self._integ("email", senha=v.replace(" ", "")),
                                   self.acento, largura=26, oculto=True).pack())
        self.linha("email", "Testar conexão", None,
                   lambda p: Botao(p, "Testar", lambda: self._testar("E-mail", lambda: X.ler_emails(1))).pack())
        ob = integ.get("obs") or {}
        self.secao("OBS Studio")
        self.linha("camera", "Senha do WebSocket", "No OBS, abra Ferramentas > Configurações do servidor WebSocket, ative o "
                   "servidor e copie a senha.",
                   lambda p: Campo(p, ob.get("senha", ""), lambda v: self._integ("obs", senha=v.strip()),
                                   self.acento, largura=22, oculto=True).pack())
        self.linha("camera", "Porta", "Padrão: 4455.",
                   lambda p: Campo(p, str(ob.get("porta", 4455)),
                                   lambda v: v.isdigit() and self._integ("obs", porta=int(v)), self.acento,
                                   largura=8).pack())
        self.linha("camera", "Testar conexão", "Comandos disponíveis: \"começa a gravar\", \"salva o replay\", \"muda pra cena Jogo\".",
                   lambda p: Botao(p, "Testar", lambda: self._testar("OBS", lambda: X.obs("status"))).pack())
        self.secao("WhatsApp")
        contatos = X._ler("contatos.json", {})
        nomes = ", ".join(c["nome"] for c in contatos.values()) or "Nenhum contato salvo"
        self.linha("zap", "Contatos salvos", f"{nomes}. Para adicionar, diga: \"salva o número do João: 11 91234-5678\".",
                   lambda p: None)

    def _integ(self, nome, **valores):
        import orion_extras as X
        X.salvar_integracao(nome, **valores)
        self.salvo()

    def _testar(self, nome, fn):
        self.salvo("Testando…")

        def rodar():
            try:
                r = fn()
            except Exception as e:
                r = f"Erro: {e}"
            self.top.after(0, lambda: confirmar(self.top, f"Teste: {nome}", r[:600], so_ok=True, acento=self.acento))
        threading.Thread(target=rodar, daemon=True).start()

    def _so_minha_voz(self, v):
        import orion_extras as X
        if v and not X.voz_cadastrada():
            confirmar(self.top, "Cadastre sua voz primeiro",
                      "Clique em Cadastrar e leia as 3 frases. Depois ligue esta opção.", so_ok=True, acento=self.acento)
            self.mostrar("integracoes")
            return
        self.salvar(SO_MINHA_VOZ=v)

    def _cadastrar_voz(self):
        import orion_extras as X
        if not (J.PORTEIRO and J.PORTEIRO.modelo is not None):
            confirmar(self.top, "Ainda não dá", "O detector de voz offline ainda está carregando "
                      f"({J.PORTEIRO.status if J.PORTEIRO else 'desligado'}). Tente daqui a pouco.",
                      so_ok=True, acento=self.acento)
            return
        frases = ["Ei Orion, como está o clima hoje?", "Abre o VS Code e toca uma música.",
                  "Quero ouvir as notícias de tecnologia."]
        d = tk.Toplevel(self.top)
        d.title("Orion")
        d.configure(bg=CARTAO)
        d.resizable(False, False)
        d.transient(self.top)
        d.grab_set()
        tk.Label(d, text="Cadastrar sua voz", bg=CARTAO, fg=TEXTO, font=UI.fonte(14, "bold"), anchor="w").pack(
            fill="x", padx=24, pady=(22, 8))
        info = tk.Label(d, text="Preparando…", bg=CARTAO, fg=TEXTO2, font=UI.fonte(10), justify="left", anchor="w",
                        wraplength=420)
        info.pack(fill="x", padx=24)
        frase = tk.Label(d, text="", bg=CARTAO, fg=self.acento, font=UI.fonte(13, "bold"), wraplength=420,
                         justify="left", anchor="w")
        frase.pack(fill="x", padx=24, pady=(12, 22))
        d.geometry(f"460x220+{self.top.winfo_rootx() + 120}+{self.top.winfo_rooty() + 140}")

        def mostrar(txt_info, txt_frase=""):
            def aplicar():
                if d.winfo_exists():
                    info.configure(text=txt_info)
                    frase.configure(text=txt_frase)
            try:
                d.after(0, aplicar)
            except (tk.TclError, RuntimeError):
                pass

        def gravar():
            import sounddevice as sd
            pausado_antes = self.E.pausado
            self.E.pausado = True                         # o Orion não reage enquanto você lê as frases
            amostras = []
            try:
                mostrar("Preparando o reconhecimento de voz (na primeira vez baixa 13 MB)…")
                X._modelo_spk()
                for i, f in enumerate(frases):
                    for n in (3, 2, 1):
                        mostrar(f"Frase {i + 1} de 3: leia em voz alta quando aparecer “Fale agora”. {n}…", f)
                        time.sleep(0.7)
                    mostrar(f"Frase {i + 1} de 3  ·  🎙  Fale agora", f)
                    # grava cru (sem NumPy), do mesmo jeito que o ouvido do Orion
                    blocos = []
                    with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1600) as fluxo:
                        for _ in range(45):                       # 45 x 0,1 s = 4,5 s
                            dados, _ = fluxo.read(1600)
                            blocos.append(bytes(dados))
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as w:
                        w.setnchannels(1)
                        w.setsampwidth(2)
                        w.setframerate(16000)
                        w.writeframes(b"".join(blocos))
                    amostras.append(buf.getvalue())
                mostrar("Analisando…")
                ok, msg = X.cadastrar_voz(amostras)
            except Exception as e:
                ok, msg = False, f"Não deu certo: {e}"
            finally:
                self.E.pausado = pausado_antes
            mostrar(("✓  " if ok else "") + msg + ("  Agora dá para ligar \"Só obedecer a minha voz\"." if ok else ""))

            def fechar():
                if d.winfo_exists():
                    d.destroy()
                self.mostrar("integracoes")
            try:
                d.after(3500 if ok else 6000, fechar)
            except (tk.TclError, RuntimeError):
                pass
        threading.Thread(target=gravar, daemon=True).start()

    # ---------- barra de tarefas do Orion ----------
    def _barra(self, **valores):
        import orion_barra as BARRA
        BARRA.salvar(**valores)
        self.salvo("Salvo e aplicado à barra")

    def _amostras(self, pai, cores, atual, ao_mudar):
        """Bolinhas de cor para escolher (a escolhida fica com um anel)."""
        c = tk.Canvas(pai, height=30, width=len(cores) * 30 + 4, bg=pai["bg"], highlightthickness=0, cursor="hand2")

        def desenhar(sel):
            c.delete("all")
            for i, cor in enumerate(cores):
                x = 4 + i * 30 + 13
                if cor.lower() == (sel or "").lower():
                    c.create_oval(x - 13, 2, x + 13, 28, outline=TEXTO, width=2)
                c.create_oval(x - 9, 6, x + 9, 24, fill=cor, outline=CONTROLE_BORDA)

        def clique(e):
            i = (e.x - 4) // 30
            if 0 <= i < len(cores):
                desenhar(cores[i])
                ao_mudar(cores[i])
        c.bind("<Button-1>", clique)
        desenhar(atual)
        return c

    def pagina_barra(self):
        import orion_barra as BARRA
        b = BARRA.ler()
        self.secao("Geral")

        def ligar(v):
            config.salvar(BARRA_ATIVA=v)
            msg = BARRA.iniciar() if v else BARRA.parar()
            self.salvo(msg)
        self.linha("windows", "Usar a barra de tarefas do Orion", "Substitui a barra do Windows enquanto estiver ativa. "
                   "Ao desativar, a barra do Windows é restaurada imediatamente.",
                   lambda p: Alternador(p, getattr(config, "BARRA_ATIVA", False), ligar, self.acento).pack())

        def preset(nome):
            BARRA.aplicar_preset(nome)
            self.salvo("Estilo aplicado")
            self.mostrar("barra")
        self.linha("aparencia", "Predefinição", "Aplica um conjunto de opções como ponto de partida.",
                   lambda p: [Botao(p, rot, lambda n=n: preset(n), acento=self.acento if b.get("estilo") == n and
                                    (n != "classico" or b.get("mostrar_rotulos")) and
                                    (n == "classico" or not b.get("mostrar_rotulos")) else None).pack(side="left", padx=3)
                              for n, rot in (("win10", "Win 10"), ("win11", "Win 11"), ("classico", "Clássico"))])
        self.secao("Layout")
        self.linha("tamanho", "Posição", None, lambda p: Lista(p, [("baixo", "Embaixo"), ("cima", "Em cima")],
                                                                b["posicao"], lambda v: self._barra(posicao=v)).pack())
        self.linha("tamanho", "Alinhamento dos ícones", None,
                   lambda p: Lista(p, [("esquerda", "À esquerda"), ("centro", "Centralizado")], b["alinhamento"],
                                   lambda v: self._barra(alinhamento=v)).pack())
        self.linha("legenda", "Mostrar rótulos das janelas", "Botões largos com o título de cada janela.",
                   lambda p: Alternador(p, b["mostrar_rotulos"], lambda v: self._barra(mostrar_rotulos=v),
                                        self.acento).pack())
        self.linha("tamanho", "Altura", None, lambda p: Deslizador(p, 30, 64, b["altura"], 2, lambda v: f"{int(v)} px",
                                                                   lambda v: self._barra(altura=int(v)), self.acento).pack())
        self.linha("tamanho", "Tamanho dos ícones", None,
                   lambda p: Deslizador(p, 16, 36, b["tamanho_icone"], 2, lambda v: f"{int(v)} px",
                                        lambda v: self._barra(tamanho_icone=int(v)), self.acento).pack())
        self.linha("tamanho", "Arredondamento dos botões", None,
                   lambda p: Deslizador(p, 0, 12, b["cantos"], 1, lambda v: f"{int(v)}",
                                        lambda v: self._barra(cantos=int(v)), self.acento).pack())
        self.linha("tamanho", "Barra flutuante", "Afastada das bordas da tela, com cantos arredondados.",
                   lambda p: Alternador(p, b["flutuante"], lambda v: self._barra(flutuante=v), self.acento).pack())
        self.linha("tamanho", "Margem (modo flutuante)", None,
                   lambda p: Deslizador(p, 0, 24, b["margem"], 1, lambda v: f"{int(v)} px",
                                        lambda v: self._barra(margem=int(v)), self.acento).pack())
        self.linha("tamanho", "Arredondamento (modo flutuante)", None,
                   lambda p: Deslizador(p, 0, 24, b["cantos_barra"], 1, lambda v: f"{int(v)}",
                                        lambda v: self._barra(cantos_barra=int(v)), self.acento).pack())
        self.linha("tamanho", "Indicador de apps abertos", None,
                   lambda p: Lista(p, [("linha", "Linha"), ("ponto", "Ponto")], b["indicador"],
                                   lambda v: self._barra(indicador=v)).pack())
        self.linha("tamanho", "Contorno", "Linha discreta ao redor da barra.",
                   lambda p: Alternador(p, b["linha_topo"], lambda v: self._barra(linha_topo=v), self.acento).pack())
        self.secao("Cores")
        self.linha("windows", "Usar a cor de destaque do Windows", "Acompanha a cor definida em Personalização > Cores.",
                   lambda p: Alternador(p, b["usar_destaque_windows"], lambda v: self._barra(usar_destaque_windows=v),
                                        self.acento).pack())
        self.linha("aparencia", "Cor de destaque", "Usada no orb e no indicador de apps abertos.",
                   lambda p: self._amostras(p, ["#60cdff", self.acento, "#ffb454", "#ff6b81", "#7ee787", "#c792ea",
                                                "#ffffff"], b["cor_destaque"],
                                            lambda v: self._barra(cor_destaque=v)).pack())
        self.linha("aparencia", "Cor de fundo", None,
                   lambda p: self._amostras(p, ["#101010", "#1c1c1c", "#202020", "#0b1220", "#14101f", "#0f1a14"],
                                            b["cor_fundo"], lambda v: self._barra(cor_fundo=v)).pack())
        self.linha("aparencia", "Cor ao passar o mouse", None,
                   lambda p: self._amostras(p, ["#2b2b2b", "#2d2d2d", "#383838", "#1f2a3a", "#2a1f3a", "#1f3a2a"],
                                            b["cor_botao_hover"], lambda v: self._barra(cor_botao_hover=v)).pack())
        self.linha("aparencia", "Cor do app ativo", None,
                   lambda p: self._amostras(p, ["#333333", "#2d2d2d", "#3d3d3d", "#24344a", "#34244a", "#244a34"],
                                            b["cor_botao_ativo"], lambda v: self._barra(cor_botao_ativo=v)).pack())
        self.linha("olho", "Opacidade do fundo", "Afeta apenas o fundo; ícones e textos permanecem opacos.",
                   lambda p: Deslizador(p, 40, 100, round(b["opacidade"] / 2.55), 5, lambda v: f"{int(v)}%",
                                        lambda v: self._barra(opacidade=int(v * 2.55)), self.acento).pack())
        self.linha("olho", "Efeito vidro", "Desfoca o conteúdo atrás da barra. Recomendado com opacidade abaixo de 80%.",
                   lambda p: Alternador(p, b["efeito_vidro"], lambda v: self._barra(efeito_vidro=v), self.acento).pack())
        self.secao("Animações e orb")
        self.linha("aparencia", "Animações", "Transições ao passar o mouse, abrir e reorganizar apps.",
                   lambda p: Alternador(p, b["animacoes"], lambda v: self._barra(animacoes=v), self.acento).pack())
        self.linha("velocidade", "Velocidade das animações", None,
                   lambda p: Deslizador(p, 0.5, 2.0, float(b["velocidade_animacao"]), 0.1, lambda v: f"{v:.1f}x",
                                        lambda v: self._barra(velocidade_animacao=round(float(v), 1)), self.acento).pack())
        self.linha("robo", "Tamanho do orb", None,
                   lambda p: Deslizador(p, 20, 44, b["orb_tamanho"], 2, lambda v: f"{int(v)} px",
                                        lambda v: self._barra(orb_tamanho=int(v)), self.acento).pack())
        self.linha("robo", "Orb animado em repouso", "Mantém uma animação suave mesmo quando o assistente está inativo.",
                   lambda p: Alternador(p, b["orb_respirar"], lambda v: self._barra(orb_respirar=v), self.acento).pack())
        self.secao("Itens exibidos")
        for chave, icone, titulo in (("botao_iniciar", "windows", "Botão Iniciar"),
                                     ("orion_na_barra", "robo", "Orb do assistente"),
                                     ("mostrar_relogio", "conversa", "Relógio"), ("mostrar_data", "conversa", "Data"),
                                     ("mostrar_segundos", "conversa", "Segundos no relógio"),
                                     ("mostrar_bandeja", "som", "Rede, volume e bateria"),
                                     ("mostrar_setinha", "sino", "Ícones ocultos da bandeja"),
                                     ("mostrar_area_de_trabalho", "tamanho", "Botão Mostrar área de trabalho"),
                                     ("substituir_barra_windows", "windows", "Ocultar a barra do Windows")):
            self.linha(icone, titulo, None, lambda p, k=chave: Alternador(p, b[k], lambda v, kk=k: self._barra(**{kk: v}),
                                                                          self.acento).pack())
        self.linha("pasta", "Apps fixados", "Clique com o botão direito em um app para fixar ou desafixar. Arraste para reordenar.", lambda p: None)
        self.secao("Menu Iniciar")
        self.linha("windows", "Usar o menu Iniciar do Orion", "Pesquisa, apps fixados e lista completa. Desativado, abre o Iniciar do Windows.",
                   lambda p: Alternador(p, b["menu_ativo"], lambda v: self._barra(menu_ativo=v), self.acento).pack())
        self.linha("teclado", "Abrir com a tecla Windows", "Atalhos como Win+E e Win+D continuam funcionando.",
                   lambda p: Alternador(p, b["menu_tecla_windows"], lambda v: self._barra(menu_tecla_windows=v),
                                        self.acento).pack())
        self.linha("tamanho", "Posição", None, lambda p: Lista(p, [("barra", "Acima do botão"), ("centro", "Centralizado")],
                                                                b["menu_posicao"], lambda v: self._barra(menu_posicao=v)).pack())
        self.linha("tamanho", "Largura", None, lambda p: Deslizador(p, 460, 900, b["menu_largura"], 20, lambda v: f"{int(v)} px",
                                                                    lambda v: self._barra(menu_largura=int(v)), self.acento).pack())
        self.linha("tamanho", "Altura", None, lambda p: Deslizador(p, 440, 900, b["menu_altura"], 20, lambda v: f"{int(v)} px",
                                                                   lambda v: self._barra(menu_altura=int(v)), self.acento).pack())
        self.linha("tamanho", "Colunas de fixados", None,
                   lambda p: Deslizador(p, 4, 8, b["menu_colunas"], 1, lambda v: f"{int(v)}",
                                        lambda v: self._barra(menu_colunas=int(v)), self.acento).pack())
        self.linha("pasta", "Mostrar \"Todos os apps\"", None,
                   lambda p: Alternador(p, b["menu_mostrar_todos"], lambda v: self._barra(menu_mostrar_todos=v),
                                        self.acento).pack())
        self.linha("conversa", "Sugerir pesquisa na web", "Exibe a opção ao final dos resultados da pesquisa.",
                   lambda p: Alternador(p, b["menu_pesquisa_web"], lambda v: self._barra(menu_pesquisa_web=v),
                                        self.acento).pack())
        self.linha("tamanho", "Arredondamento", None,
                   lambda p: Deslizador(p, 0, 24, b["menu_cantos"], 1, lambda v: f"{int(v)}",
                                        lambda v: self._barra(menu_cantos=int(v)), self.acento).pack())
        self.linha("olho", "Opacidade", None,
                   lambda p: Deslizador(p, 60, 100, round(b["menu_opacidade"] / 2.55), 5, lambda v: f"{int(v)}%",
                                        lambda v: self._barra(menu_opacidade=int(v * 2.55)), self.acento).pack())
        self.secao("Relógio")
        self.linha("conversa", "Formato de 12 horas", "Exibe 3:45 PM em vez de 15:45.",
                   lambda p: Alternador(p, b["relogio_12h"], lambda v: self._barra(relogio_12h=v), self.acento).pack())
        self.linha("conversa", "Dia da semana na data", "Exemplo: ter. 08/12/2026.",
                   lambda p: Alternador(p, b["mostrar_dia_semana"], lambda v: self._barra(mostrar_dia_semana=v),
                                        self.acento).pack())
        self.linha("conversa", "Calendário", "Clique no relógio para ver o calendário com agenda e lembretes. "
                   "Use a roda do mouse ou as setas para trocar o mês.", lambda p: None)
        self.secao("Comportamento")
        self.linha("tamanho", "Ocultar em tela cheia", "Oculta a barra durante vídeos, jogos e apresentações em tela cheia.",
                   lambda p: Alternador(p, b["ocultar_tela_cheia"], lambda v: self._barra(ocultar_tela_cheia=v),
                                        self.acento).pack())
        self.linha("tamanho", "Fechar com o botão do meio", "Clicar com o botão do meio em um app fecha a janela.",
                   lambda p: Alternador(p, b["clique_meio_fecha"], lambda v: self._barra(clique_meio_fecha=v),
                                        self.acento).pack())
        self.linha("tamanho", "Alternar janelas com a roda do mouse", "Gire a roda sobre os apps para ir à janela seguinte ou anterior.",
                   lambda p: Alternador(p, b["rodinha_troca_janela"], lambda v: self._barra(rodinha_troca_janela=v),
                                        self.acento).pack())
        self.linha("robo", "Reiniciar o Orion", "Encerra e abre o assistente novamente. Por voz: \"Orion, reinicia o Orion\".",
                   lambda p: Botao(p, "Reiniciar", self._reiniciar_orion, acento=self.acento).pack())

    def _reiniciar_orion(self):
        try:
            import __main__
            if hasattr(__main__, "reiniciar_orion"):
                __main__.reiniciar_orion()
                return
        except Exception:
            pass
        self.salvo("Não foi possível reiniciar por aqui. Use o ícone do Orion na bandeja.")

    def pagina_chaves(self):
        self.secao("Provedores de IA")
        for arquivo, titulo, link, desc in (
                ("chave.txt", "Groq", "https://console.groq.com/keys", "Provedor principal. Também transcreve a sua voz."),
                ("chave_gemini.txt", "Google Gemini", "https://aistudio.google.com/apikey",
                 "Provedor reserva, usado quando o limite gratuito do Groq é atingido.")):
            atual = J._ler_chave(arquivo)

            def ctrl(p, arq=arquivo, val=atual, u=link):
                campo = Campo(p, val, lambda v, a=arq: self._salvar_chave(a, v), self.acento, largura=22, oculto=True)
                campo.pack(side="left")
                olho = tk.Label(p, text=ICONES["olho"], bg=CARTAO, fg=TEXTO3, font=UI.icone(12), cursor="hand2")
                olho.pack(side="left", padx=(8, 8))
                olho.bind("<Button-1>", lambda e: campo.e.configure(show="" if campo.e.cget("show") else "•"))
                Botao(p, "Obter chave", lambda: webbrowser.open(u)).pack(side="left")
            status = "configurada" if atual else "não configurada"
            self.linha("chaves", f"{titulo}: {status}", desc, ctrl)

    def pagina_sobre(self):
        cartao = Cartao(self.conteudo)
        cartao.pack(fill="x", padx=(10, 0), pady=(6, 2))
        d = cartao.dentro
        cv = tk.Canvas(d, width=120, height=120, bg=CARTAO, highlightthickness=0)
        cv.pack(side="left", padx=20, pady=20)
        self._desenhar_mini(cv, 60, 60, 54)
        t = tk.Frame(d, bg=CARTAO)
        t.pack(side="left", fill="x", padx=6)
        tk.Label(t, text=config.NOME_ASSISTENTE, bg=CARTAO, fg=TEXTO, font=UI.titulo(24),
                 anchor="w").pack(fill="x")
        tk.Label(t, text=config.SIGNIFICADO_NOME, bg=CARTAO, fg=TEXTO2, font=UI.fonte(10), anchor="w").pack(fill="x")
        tk.Label(t, text=f"Versão {J.CAMINHOS.VERSAO}", bg=CARTAO, fg=TEXTO3, font=UI.fonte(9),
                 anchor="w").pack(fill="x", pady=(6, 0))

        self.secao("Código aberto")
        self.linha("windows", "Repositório no GitHub", J.CAMINHOS.REPOSITORIO.replace("https://", ""),
                   lambda p: Botao(p, "Abrir", lambda: webbrowser.open(J.CAMINHOS.REPOSITORIO), acento=self.acento).pack())
        self.secao("Diagnóstico")
        self.linha("log", "Registro de atividade", "Tudo o que foi ouvido, ignorado e executado. Útil para diagnosticar problemas.",
                   lambda p: Botao(p, "Abrir registro", lambda: os.startfile(str(J.ARQ_LOG))).pack())
        self.linha("pasta", "Pasta de instalação", str(J.RAIZ),
                   lambda p: Botao(p, "Abrir pasta", lambda: os.startfile(str(J.RAIZ))).pack())
        self.secao("Comandos de voz")
        dicas = [
            ("Hey Orion, abre o Discord", "Abre ou traz o app para a frente"),
            ("Dispensado", "Oculta o orb (configurável em Escuta e ativação)"),
            ("Hey Orion, minimiza o YouTube", "Controla janelas"),
            ("Hey Orion, lembra que…", "Salva uma informação na memória"),
            ("Hey Orion, libera a pasta Imagens", "Autoriza uma pasta, com confirmação"),
            ("Hey Orion, desliga", "Encerra o assistente"),
        ]
        cartao = Cartao(self.conteudo)
        cartao.pack(fill="x", padx=(10, 0), pady=2)
        for frase, o_que in dicas:
            ln = tk.Frame(cartao.dentro, bg=CARTAO)
            ln.pack(fill="x", padx=20, pady=7)
            tk.Label(ln, text=frase, bg=CARTAO, fg=TEXTO, font=UI.fonte(10), anchor="w").pack(side="left")
            tk.Label(ln, text=o_que, bg=CARTAO, fg=TEXTO3, font=UI.fonte(9), anchor="e").pack(side="right")
        tk.Frame(cartao.dentro, bg=CARTAO, height=8).pack()

    # ---------- ações ----------
    def _mudar_nome(self, v):
        if not v:
            return
        self.salvar(NOME_ASSISTENTE=v)
        if J.PORTEIRO:
            J.PORTEIRO.montar_gramatica()

    def _pausar(self, v):
        if self.E.pausado != v:
            self.E.pedir_pausa = True
        self.salvo("Escuta pausada" if v else "Escuta ligada")

    def _alternar_inicio(self, v):
        ok = definir_iniciar_com_windows(v)
        self.salvo(("Vai abrir com o Windows" if v else "Não abre mais com o Windows") if ok else "Não consegui mudar")

    def _testar_sons(self):
        import threading
        import orion_sons

        def tocar():
            orion_sons.tocar("abrir", esperar=True, forcar=True)
            time.sleep(0.25)
            orion_sons.tocar("fechar", esperar=True, forcar=True)
        threading.Thread(target=tocar, daemon=True).start()

    def _testar_voz(self):
        import threading
        nome = config.SEU_NOME or "senhor"
        threading.Thread(target=J.falar, args=(f"Olá, {nome}. Esta é a minha voz agora.",), daemon=True).start()

    def _mudar_tema(self, chave):
        self.salvar(TEMA=chave)
        self.acento = self._cor_acento()
        self.app.reconstruir()
        self._desenhar_mini(self.mini, 22, 22, 20)
        self.mostrar("aparencia")
        self._previa()

    def _mudar_visual(self, escolha):
        self.salvar(VISUAL=escolha)
        self.app.gal_falhou = False
        self.app.reconstruir()
        self._previa()

    def _mudar_tamanho(self, v):
        self.salvar(TAMANHO_BOLINHA=round(v, 1))
        self.app.reconstruir()
        self._previa()

    def _previa(self):
        self.E.previa_ate = time.time() + 3

    def _remover_pasta(self, apelido):
        J.remover_pasta(apelido)
        self.salvo("Pasta removida")
        self.mostrar("pastas")

    def _adicionar_pasta(self):
        caminho = filedialog.askdirectory(parent=self.top, title="Escolha a pasta para liberar ao Orion")
        if not caminho:
            return
        p = Path(caminho).resolve()
        motivo = J._pasta_proibida(p)
        if motivo:
            confirmar(self.top, "Não dá para liberar", motivo, so_ok=True, acento=self.acento)
            return
        apelido = p.name.lower()
        if confirmar(self.top, "Liberar esta pasta?",
                     f"O Orion vai poder procurar, abrir, ler e editar arquivos em:\n\n{p}\n\nApelido: {apelido}",
                     acento=self.acento):
            extras = J.carregar_json(J.ARQ_PASTAS, {})
            extras[apelido] = str(p)
            J.salvar_json(J.ARQ_PASTAS, extras)
            J.log(f"pasta liberada pelas configurações: {p}")
            self.salvo("Pasta liberada")
            self.mostrar("pastas")

    def _salvar_chave(self, arquivo, valor):
        (J.DADOS / arquivo).write_text((valor or "cole_sua_chave_aqui") + "\n", encoding="utf-8")
        J.atualizar_chaves()
        self.salvo("Chave salva")
        self.mostrar("chaves")


# ============================================================
#  DIÁLOGO DE CONFIRMAÇÃO (estilo Windows 11)
# ============================================================
def confirmar(pai, titulo, texto, so_ok=False, acento="#8fd3ff"):
    d = tk.Toplevel(pai)
    d.title("Orion")
    d.configure(bg=CARTAO)
    d.resizable(False, False)
    d.transient(pai)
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
        Botao(rodape, "Sim, liberar", lambda: fim(True), acento=acento, largura=12).pack(side="right", pady=16)
    d.update_idletasks()
    x = pai.winfo_rootx() + (pai.winfo_width() - d.winfo_width()) // 2
    y = pai.winfo_rooty() + (pai.winfo_height() - d.winfo_height()) // 3
    d.geometry(f"+{max(0, x)}+{max(0, y)}")
    try:
        hwnd = ctypes.windll.user32.GetParent(d.winfo_id())
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(1)), 4)
    except Exception:
        pass
    d.wait_window()
    return resultado["ok"]


# ============================================================
#  ABRIR COM O WINDOWS
# ============================================================
def _atalho_inicio():
    return Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup\Orion.lnk"


def iniciar_com_windows_ativo():
    return _atalho_inicio().exists()


def definir_iniciar_com_windows(ligar):
    atalho = _atalho_inicio()
    try:
        if not ligar:
            if atalho.exists():
                atalho.unlink()
            return True
        if J.CAMINHOS.EXE.exists():                       # o jeito novo: aponta para o Orion.exe
            alvo, args = J.CAMINHOS.EXE, ""
        else:
            exe = Path(sys.executable)
            pyw = exe.with_name("pythonw.exe")
            alvo, args = (pyw if pyw.exists() else exe), f'"{J.PASTA / "orion_app.pyw"}"'
        env = {**os.environ, "ORION_ATALHO": str(atalho), "ORION_ALVO": str(alvo),
               "ORION_ARGS": args, "ORION_PASTA": str(J.RAIZ)}
        cmd = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:ORION_ATALHO); "
               "$s.TargetPath=$env:ORION_ALVO; $s.Arguments=$env:ORION_ARGS; "
               "$s.WorkingDirectory=$env:ORION_PASTA; $s.Description='Orion - assistente de voz'; $s.Save()")
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], env=env, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return atalho.exists()
    except Exception as e:
        J.log(f"erro ao mudar 'abrir com o Windows': {e!r}")
        return False
