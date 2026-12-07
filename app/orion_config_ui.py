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

# ---------- cores (tema escuro do Windows 11) ----------
FUNDO = "#0e1117"          # fundo azul-noite (combina com a galáxia)
LATERAL = "#0a0d12"
CARTAO = "#161b24"
CARTAO_HOVER = "#1c2230"
BORDA = "#232b38"
CONTROLE = "#222a37"
CONTROLE_HOVER = "#2b3445"
CAMPO = "#0f141c"
TEXTO = "#f2f5fa"
TEXTO2 = "#b9c2d0"
TEXTO3 = "#7d889a"
NAV_SEL = "#182030"
NAV_HOVER = "#131925"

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
        self._titulo("Vamos configurar o seu Orion",
                     "Leva menos de um minuto. Dá para mudar tudo depois em Configurações (ícone perto do relógio).")
        tk.Label(self.corpo, text="Como devo te chamar?", bg=FUNDO, fg=TEXTO2, font=UI.fonte(10)).pack(
            anchor="w", pady=(0, 6))
        self.e_nome = self._entrada(self.escolhas["SEU_NOME"])
        self.e_nome.focus_set()

    def passo_chave(self):
        import webbrowser
        self._titulo("Chave do Groq (grátis)",
                     "É o que deixa o Orion pensar e entender a sua voz. Crie uma conta grátis, gere uma chave "
                     "e cole aqui. Ela fica só no seu PC.")
        Botao(self.corpo, "Pegar minha chave grátis", lambda: webbrowser.open("https://console.groq.com/keys"),
              acento=self.acento).pack(anchor="w", pady=(0, 14))
        tk.Label(self.corpo, text="Cole a chave (começa com gsk_):", bg=FUNDO, fg=TEXTO2, font=UI.fonte(10)).pack(
            anchor="w", pady=(0, 6))
        self.e_chave = self._entrada(self.chave, oculto=True)
        tk.Label(self.corpo, text="Pode pular e colocar depois em Configurações > Chaves de API.", bg=FUNDO,
                 fg=TEXTO3, font=UI.fonte(9)).pack(anchor="w", pady=(8, 0))

    def passo_visual(self):
        from PIL import Image, ImageTk
        self._titulo("Como você quer ver o Orion?", "Os dois reagem à sua voz e à voz dele.")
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
                        "Gira, pulsa com as vozes e acende a legenda enquanto ele fala.", gal),
                       ("leve", "Leve", "Para PC mais fraco", "Orb minimalista com anel de onda. Gasta o mínimo.",
                        lambda cv: desenhar_orb_leve(cv, 118, 65, 56, self.T))), "VISUAL")

    def passo_sons(self):
        self._titulo("Efeitos sonoros", "Um som curtinho quando ele abre e quando fecha. Clique para ouvir.")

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
        self._cartoes(((True, "Com sons", "Recomendado", "Whoosh e um acorde brilhante ao abrir; o inverso ao fechar.",
                        lambda cv: onda(cv, True)),
                       (False, "Sem sons", "Silencioso", "Ele só abre e fecha, sem nenhum som.",
                        lambda cv: onda(cv, False))), "SONS", ao_escolher=ouvir)

    def passo_pronto(self):
        nome = self.escolhas.get("SEU_NOME") or ""
        self._titulo(f"Tudo pronto{', ' + nome if nome else ''}!", "Algumas dicas para começar:")
        for icone, texto in (("mic", "Diga \"Hey Orion\" e fale o que precisa, tudo de uma vez se quiser."),
                             ("velocidade", f"{(config.ATALHO_CHAMAR or 'ctrl+alt+o').upper()} chama o Orion sem falar."),
                             ("mao", f"\"{config.PALAVRA_DISPENSAR.capitalize()}\" esconde o Orion; \"desliga o Orion\" fecha."),
                             ("geral", "Clique no ícone perto do relógio para as Configurações.")):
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
        ret_arredondado(self, 0, 0, w - 1, h - 1, 12, fill=self.cor, outline=BORDA, tags="fundo")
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
            c.create_oval(23, 5, 35, 17, fill=FUNDO, outline="")
        else:
            ret_arredondado(c, 1, 1, 41, 21, 10, fill=CONTROLE, outline=TEXTO3)
            c.create_oval(7, 6, 17, 16, fill=TEXTO2, outline="")
        self.rotulo.configure(text="Ativado" if self.valor else "Desativado")

    def _clique(self, _=None):
        self.valor = not self.valor
        self._desenhar()
        self.ao_mudar(self.valor)


class Deslizador(tk.Frame):
    """Slider do Windows 11 (trilho fino + bolinha com centro colorido)."""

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
        c.create_line(10, 12, self.L - 10, 12, fill=CONTROLE_HOVER, width=4, capstyle="round")
        c.create_line(10, 12, x, 12, fill=self.acento, width=4, capstyle="round")
        c.create_oval(x - 9, 3, x + 9, 21, fill=FUNDO, outline=self.acento, width=2)
        c.create_oval(x - 4, 8, x + 4, 16, fill=self.acento, outline="")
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
            cor = _clarear(self.acento, 0.14) if hover else self.acento
            ret_arredondado(self, 1, 1, w - 1, 33, 10, fill=cor, outline=cor)
            frente = "#06121c"
        else:
            ret_arredondado(self, 1, 1, w - 1, 33, 10, fill=CONTROLE_HOVER if hover else CONTROLE, outline=BORDA)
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
        super().__init__(pai, text=f"{nome}    ▾", bg=CONTROLE, fg=TEXTO, font=UI.fonte(10),
                         padx=12, pady=7, cursor="hand2", anchor="w", width=22)
        self.menu = tk.Menu(self, tearoff=0, bg=CARTAO, fg=TEXTO, activebackground=CONTROLE_HOVER,
                            activeforeground=TEXTO, bd=0, font=UI.fonte(10))
        for chave, rotulo in opcoes:
            self.menu.add_command(label=rotulo, command=lambda k=chave, r=rotulo: self._escolher(k, r))
        self.bind("<Button-1>", lambda e: self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height()))
        self.bind("<Enter>", lambda e: self.configure(bg=CONTROLE_HOVER))
        self.bind("<Leave>", lambda e: self.configure(bg=CONTROLE))

    def _escolher(self, chave, rotulo):
        self.configure(text=f"{rotulo}    ▾")
        self.ao_mudar(chave)


class Campo(tk.Frame):
    """Caixa de texto com a linha colorida embaixo quando está em foco."""

    def __init__(self, pai, valor, ao_salvar, acento, largura=24, oculto=False):
        super().__init__(pai, bg=BORDA, padx=1, pady=1)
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
        if "Segoe Fluent Icons" in fams:
            cls.icones = "Segoe Fluent Icons"

    @classmethod
    def fonte(cls, tam, peso="normal"):
        return (cls.familia, tam, peso)

    @classmethod
    def icone(cls, tam=13):
        return (cls.icones, tam)


ICONES = {"geral": "", "voz": "", "escuta": "", "aparencia": "",
          "pastas": "", "chaves": "", "sobre": "", "pessoa": "",
          "robo": "", "windows": "", "pausa": "", "velocidade": "",
          "conversa": "", "mao": "", "mic": "", "tamanho": "",
          "legenda": "", "olho": "", "log": "", "pasta": "",
          "integracoes": "\ue71b", "sino": "\uea8f", "email": "\ue715", "camera": "\ue714",
          "rosto": "\ue77b", "zap": "\ue8bd"}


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
        top.geometry("900x620")
        top.minsize(760, 520)
        top.protocol("WM_DELETE_WINDOW", self.fechar)
        self.acento = self._cor_acento()
        try:
            top.iconphoto(False, self._icone_janela())
        except Exception:
            pass
        top.update_idletasks()
        self._barra_escura()

        # --- barra lateral ---
        lateral = tk.Frame(top, bg=LATERAL, width=250)
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        cab = tk.Frame(lateral, bg=LATERAL)
        cab.pack(fill="x", padx=16, pady=(20, 18))
        self.mini = tk.Canvas(cab, width=46, height=46, bg=LATERAL, highlightthickness=0)
        self.mini.pack(side="left")
        self._desenhar_mini(self.mini, 23, 23, 21)
        tt = tk.Frame(cab, bg=LATERAL)
        tt.pack(side="left", padx=10)
        tk.Label(tt, text=config.NOME_ASSISTENTE, bg=LATERAL, fg=TEXTO, font=UI.fonte(14, "bold")).pack(anchor="w")
        selo = tk.Canvas(tt, height=18, width=10, bg=LATERAL, highlightthickness=0)
        selo.pack(anchor="w", pady=(2, 0))
        texto_v = f"v{J.CAMINHOS.VERSAO}"
        wv = tkfont.Font(font=UI.fonte(8, "bold")).measure(texto_v) + 14
        selo.configure(width=wv)
        ret_arredondado(selo, 0, 0, wv - 1, 17, 8, fill=orion_tema.mistura(LATERAL, self.acento, 0.18), outline="")
        selo.create_text(wv / 2, 9, text=texto_v, fill=self.acento, font=UI.fonte(8, "bold"))

        self.paginas = [("geral", "Geral"), ("voz", "Voz"), ("escuta", "Escuta"), ("aparencia", "Aparência"),
                        ("pastas", "Pastas liberadas"), ("integracoes", "Integrações"), ("chaves", "Chaves de API"),
                        ("sobre", "Sobre")]
        self.subtitulos = {
            "geral": "Quem é você, como chamar o Orion e como ele inicia.",
            "voz": "Como ele fala: voz, velocidade e efeitos sonoros.",
            "escuta": "Como ele ouve: conversa, palavra de dispensar e microfone.",
            "aparencia": "Visual, tema e tamanho do Orion na tela.",
            "pastas": "Pastas onde ele pode procurar, abrir e editar arquivos.",
            "chaves": "As chaves grátis que deixam o Orion pensar e ouvir.",
            "integracoes": "Personalidade, avisos, sua voz, e-mail, OBS e WhatsApp.",
            "sobre": "Versão, código aberto e comandos úteis.",
        }
        self.itens_nav = {}
        for chave, nome in self.paginas:
            self.itens_nav[chave] = self._item_nav(lateral, chave, nome)

        # rodapé da lateral: status e GitHub
        rodape = tk.Frame(lateral, bg=LATERAL)
        rodape.pack(side="bottom", fill="x", padx=16, pady=16)
        status = tk.Frame(rodape, bg=LATERAL)
        status.pack(fill="x")
        self.ponto_status = tk.Canvas(status, width=10, height=10, bg=LATERAL, highlightthickness=0)
        self.ponto_status.pack(side="left", padx=(2, 8))
        self.texto_status = tk.Label(status, text="", bg=LATERAL, fg=TEXTO2, font=UI.fonte(9))
        self.texto_status.pack(side="left")
        git = tk.Label(rodape, text="  Código no GitHub  ↗", bg=LATERAL, fg=TEXTO3, font=UI.fonte(9), cursor="hand2",
                       anchor="w")
        git.pack(fill="x", pady=(8, 0))
        git.bind("<Button-1>", lambda e: webbrowser.open(J.CAMINHOS.REPOSITORIO))
        git.bind("<Enter>", lambda e: git.configure(fg=self.acento))
        git.bind("<Leave>", lambda e: git.configure(fg=TEXTO3))
        self._atualizar_status()

        # --- conteúdo com rolagem ---
        direita = tk.Frame(top, bg=FUNDO)
        direita.pack(side="left", fill="both", expand=True)
        self.cabecalho = tk.Canvas(direita, height=96, bg=FUNDO, highlightthickness=0)
        self.cabecalho.pack(fill="x")
        self._img_cabecalho = self._arte_cabecalho()
        if self._img_cabecalho:
            self.cabecalho.create_image(0, 0, anchor="nw", image=self._img_cabecalho)
        self.titulo = self.cabecalho.create_text(30, 30, text="", anchor="w", fill=TEXTO, font=UI.fonte(22, "bold"))
        self.subtitulo = self.cabecalho.create_text(31, 64, text="", anchor="w", fill=TEXTO2, font=UI.fonte(10))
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
        self.aviso = tk.Label(top, text="", bg=CARTAO_HOVER, fg=TEXTO, font=UI.fonte(10), padx=14, pady=8)
        self.mostrar("geral")
        top.after(150, lambda: (top.lift(), top.focus_force()))

    # ---------- janela ----------
    def _barra_escura(self):
        try:
            hwnd = ctypes.windll.user32.GetParent(self.top.winfo_id())
            sim = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(sim), 4)      # barra de título escura
            cor = ctypes.c_int(0x00170e0a)                                                 # BGR do LATERAL
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cor), 4)      # cor da barra (Win 11)
        except Exception:
            pass

    def _arte_cabecalho(self):
        """Faixa do topo: brilho suave da cor do tema + estrelinhas (desenhada uma vez com o Pillow)."""
        try:
            import random
            from PIL import Image, ImageDraw, ImageFilter, ImageTk
            w, h = 1400, 96
            T = orion_tema.tema()
            img = Image.new("RGB", (w, h), FUNDO)
            brilho = Image.new("L", (w, h), 0)
            d = ImageDraw.Draw(brilho)
            d.ellipse((w * 0.35, -h * 1.2, w * 0.95, h * 1.6), fill=60)
            brilho = brilho.filter(ImageFilter.GaussianBlur(60))
            img = Image.composite(Image.new("RGB", (w, h), T["acento"]), img, brilho)
            d = ImageDraw.Draw(img)
            rnd = random.Random(4)
            for _ in range(90):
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
            self.texto_status.configure(text="Escuta pausada" if pausado else "Ouvindo \"Hey Orion\"")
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
        barra = tk.Frame(f, bg=LATERAL, width=3, height=20)
        barra.pack(side="left", padx=(2, 8))
        ic = tk.Label(f, text=ICONES[chave], bg=LATERAL, fg=TEXTO2, font=UI.icone(13))
        ic.pack(side="left", padx=(2, 12), pady=9)
        tx = tk.Label(f, text=nome, bg=LATERAL, fg=TEXTO2, font=UI.fonte(10))
        tx.pack(side="left")
        partes = (f, ic, tx)

        def cor(bg):
            ativo = self.atual == chave
            for w in partes:
                w.configure(bg=bg)
            ic.configure(fg=self.acento if ativo else TEXTO2)
            tx.configure(fg=TEXTO if ativo else TEXTO2)
            barra.configure(bg=self.acento if ativo else bg)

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
        tk.Label(self.conteudo, text=texto.upper(), bg=FUNDO, fg=TEXTO3, font=UI.fonte(8, "bold"),
                 anchor="w").pack(fill="x", padx=(14, 0), pady=(18, 6))

    def linha(self, icone, titulo, descricao, controle_fn):
        """Uma linha de configuração: ícone, título/descrição e o controle à direita."""
        cartao = Cartao(self.conteudo)
        cartao.pack(fill="x", padx=(10, 0), pady=2)
        d = cartao.dentro
        selo = tk.Canvas(d, width=36, height=36, bg=CARTAO, highlightthickness=0)
        selo.pack(side="left", padx=(14, 12), pady=12)
        ret_arredondado(selo, 0, 0, 35, 35, 10, fill=orion_tema.mistura(CARTAO, self.acento, 0.14), outline="")
        selo.create_text(18, 18, text=ICONES.get(icone, ""), fill=self.acento, font=UI.icone(14))
        textos = tk.Frame(d, bg=CARTAO)
        textos.pack(side="left", fill="x", expand=True, pady=12)
        tk.Label(textos, text=titulo, bg=CARTAO, fg=TEXTO, font=UI.fonte(10), anchor="w").pack(fill="x")
        if descricao:
            tk.Label(textos, text=descricao, bg=CARTAO, fg=TEXTO3, font=UI.fonte(9), anchor="w",
                     justify="left", wraplength=360).pack(fill="x")
        direita = tk.Frame(d, bg=CARTAO)
        direita.pack(side="right", padx=16)
        controle_fn(direita)
        return cartao

    # ---------- páginas ----------
    def pagina_geral(self):
        self.secao("Você")
        self.linha("pessoa", "Seu nome", "Como o Orion chama você. Vazio = \"senhor\".",
                   lambda p: Campo(p, config.SEU_NOME, lambda v: self.salvar(SEU_NOME=v), self.acento).pack())
        self.linha("robo", "Nome do assistente", f"Você chama ele dizendo \"Hey {config.NOME_ASSISTENTE}\".",
                   lambda p: Campo(p, config.NOME_ASSISTENTE, self._mudar_nome, self.acento).pack())
        self.linha("pasta", "Sua cidade", "Para o clima (\"Hey Orion, vai chover hoje?\").",
                   lambda p: Campo(p, config.CIDADE, lambda v: self.salvar(CIDADE=v), self.acento).pack())
        self.secao("Sistema")
        self.linha("windows", "Abrir com o Windows", "O Orion liga sozinho quando o computador inicia.",
                   lambda p: Alternador(p, iniciar_com_windows_ativo(), self._alternar_inicio, self.acento).pack())
        self.linha("pausa", "Pausar escuta", "Enquanto pausado, ele não ouve nada (nem o \"Hey Orion\").",
                   lambda p: Alternador(p, self.E.pausado, self._pausar, self.acento).pack())

    def pagina_voz(self):
        self.secao("Como ele fala")
        self.linha("voz", "Voz", "Voz neural da Microsoft (precisa de internet).",
                   lambda p: Lista(p, VOZES, config.VOZ, lambda v: self.salvar(VOZ=v)).pack())

        def vel(p):
            atual = int(str(config.VELOCIDADE_VOZ).replace("%", "") or 0)
            Deslizador(p, -20, 40, atual, 5, lambda v: f"{int(v):+d}%",
                       lambda v: self.salvar(VELOCIDADE_VOZ=f"{int(v):+d}%"), self.acento).pack()
        self.linha("velocidade", "Velocidade da fala", None, vel)
        self.linha("voz", "Testar a voz", "Ouça como ele está falando agora.",
                   lambda p: Botao(p, "Testar", self._testar_voz).pack())
        self.secao("Efeitos sonoros")
        self.linha("voz", "Sons ao abrir e fechar", "Um whoosh com acorde quando ele aparece e quando some.",
                   lambda p: Alternador(p, config.SONS, lambda v: self.salvar(SONS=v), self.acento).pack())
        self.linha("velocidade", "Volume dos efeitos", None,
                   lambda p: Deslizador(p, 10, 100, int(config.VOLUME_SONS), 5, lambda v: f"{int(v)}%",
                                        lambda v: self.salvar(VOLUME_SONS=int(v)), self.acento).pack())
        self.linha("voz", "Ouvir os efeitos", None, lambda p: Botao(p, "Ouvir", self._testar_sons).pack())

    def pagina_escuta(self):
        self.secao("Conversa")
        self.linha("conversa", "Modo conversa",
                   "Depois de responder, continua ouvindo sem precisar de \"Hey Orion\".",
                   lambda p: Alternador(p, config.MODO_CONVERSA, lambda v: self.salvar(MODO_CONVERSA=v),
                                        self.acento).pack())
        self.linha("conversa", "Tempo de conversa", "Quanto tempo ele espera você continuar falando.",
                   lambda p: Deslizador(p, 3, 20, config.CONVERSA_SEGUNDOS, 1, lambda v: f"{int(v)} s",
                                        lambda v: self.salvar(CONVERSA_SEGUNDOS=int(v)), self.acento).pack())
        self.linha("mao", "Palavra para dispensar",
                   "Fale isso para ele se esconder. Também entende \"pode minimizar\" e \"fecha o orb\".",
                   lambda p: Campo(p, config.PALAVRA_DISPENSAR, lambda v: v and self.salvar(PALAVRA_DISPENSAR=v),
                                   self.acento, largura=18).pack())
        self.linha("mao", "Tecla para chamar", "Chama (ou esconde) o Orion sem falar. Ex: ctrl+alt+o, ctrl+shift+espaco, "
                   "f9. Vale depois de reiniciar o Orion. Vazio = desligado.",
                   lambda p: Campo(p, config.ATALHO_CHAMAR, lambda v: self.salvar(ATALHO_CHAMAR=v.lower()),
                                   self.acento, largura=18).pack())
        self.secao("Microfone")
        estado_det = J.PORTEIRO.status if J.PORTEIRO else "desligado"
        self.linha("mic", "Detector local do \"Hey Orion\"",
                   "Reconhece a chamada no seu PC (offline). Só o que vem depois vai para a internet.",
                   lambda p: tk.Label(p, text=estado_det.capitalize(), bg=CARTAO,
                                      fg=self.acento if estado_det == "ativo" else TEXTO3, font=UI.fonte(10)).pack())

        def sens(p):
            # 1 = pouco sensível (ignora barulho) ... 10 = muito sensível
            atual = round(1 + (5.0 - float(config.SENSIBILIDADE)) / 0.39)
            Deslizador(p, 1, 10, max(1, min(10, atual)), 1, lambda v: f"{int(v)}",
                       lambda v: self.salvar(SENSIBILIDADE=round(5.0 - (v - 1) * 0.39, 2)), self.acento).pack()
        self.linha("mic", "Sensibilidade do microfone",
                   "Aumente se ele não te ouvir. Diminua se ele reagir a qualquer barulho.", sens)

    def pagina_aparencia(self):
        self.secao("Tema do orb")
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
                   "Galáxia: visual completo, gira e pulsa com as vozes. "
                   "Leve: orb minimalista, gasta o mínimo do PC.",
                   lambda p: Lista(p, VISUAIS, "galaxia" if config.VISUAL == "galaxia" else "leve",
                                   self._mudar_visual).pack())
        self.secao("Orb")
        self.linha("tamanho", "Tamanho do orb", None,
                   lambda p: Deslizador(p, 0.6, 1.6, float(config.TAMANHO_BOLINHA), 0.1, lambda v: f"{v:.1f}x",
                                        self._mudar_tamanho, self.acento).pack())
        self.secao("Na Área de Trabalho")
        self.linha("olho", "Orb grande flutuando no centro",
                   "Quando você chama o Orion sem nenhum programa na frente, ele aparece grande no meio da tela.",
                   lambda p: Alternador(p, config.ORB_CENTRAL, lambda v: self.salvar(ORB_CENTRAL=v), self.acento).pack())
        self.linha("tamanho", "Tamanho no centro", None,
                   lambda p: Deslizador(p, 1.2, 3.0, float(config.TAMANHO_CENTRAL), 0.1, lambda v: f"{v:.1f}x",
                                        lambda v: self.salvar(TAMANHO_CENTRAL=round(v, 1)), self.acento).pack())
        self.secao("Legenda")
        self.linha("legenda", "Mostrar legenda", "Texto do que você falou e da resposta embaixo do orb.",
                   lambda p: Alternador(p, config.MOSTRAR_LEGENDA, lambda v: self.salvar(MOSTRAR_LEGENDA=v),
                                        self.acento).pack())
        self.linha("olho", "Ver como está", "Mostra o orb por 3 segundos.",
                   lambda p: Botao(p, "Mostrar prévia", self._previa).pack())

    def pagina_pastas(self):
        self.secao("Pastas que o Orion pode usar")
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
            tk.Label(self.conteudo, text="As pastas \"Padrão\" ficam no config.py. As que você liberar aparecem aqui.",
                     bg=FUNDO, fg=TEXTO3, font=UI.fonte(9), anchor="w").pack(fill="x", padx=12, pady=(6, 0))
        rodape = tk.Frame(self.conteudo, bg=FUNDO)
        rodape.pack(fill="x", padx=10, pady=14)
        Botao(rodape, "Liberar outra pasta…", self._adicionar_pasta, acento=self.acento).pack(side="left")

    def pagina_integracoes(self):
        import orion_extras as X
        self.secao("Personalidade")
        self.linha("robo", "Jeito de falar", "Como o Orion conversa com você. Também dá para pedir: \"fica no modo Jarvis\".",
                   lambda p: Lista(p, [(k, n) for k, (n, _) in X.PERSONALIDADES.items()],
                                   getattr(config, "PERSONALIDADE", "padrao"),
                                   lambda v: self.salvar(PERSONALIDADE=v)).pack())
        self.secao("Avisos")
        self.linha("sino", "Avisar sozinho", "Chuva chegando (precisa da cidade), disco quase cheio, memória alta e "
                   "versão nova do Orion. Fica quieto das 23h às 7h.",
                   lambda p: Alternador(p, getattr(config, "AVISOS", True), lambda v: self.salvar(AVISOS=v),
                                        self.acento).pack())
        self.linha("sino", "Ler notificações em voz alta", "Quando chegar notificação no Windows (WhatsApp, Discord...), "
                   "ele fala. Dá para pedir \"lê minhas notificações\" mesmo desligado.",
                   lambda p: Alternador(p, getattr(config, "LER_NOTIFICACOES", False),
                                        lambda v: self.salvar(LER_NOTIFICACOES=v), self.acento).pack())
        self.secao("Sua voz")
        tem = X.voz_cadastrada()
        self.linha("rosto", "Cadastrar minha voz" + (" — cadastrada ✓" if tem else ""),
                   "Você lê 3 frases e ele aprende a sua voz (fica só no seu PC, offline).",
                   lambda p: Botao(p, "Cadastrar de novo" if tem else "Cadastrar", self._cadastrar_voz,
                                   acento=None if tem else self.acento).pack())
        self.linha("rosto", "Só obedecer a minha voz", "Ignora a TV e outras pessoas. Se ele te ignorar às vezes, "
                   "diminua o rigor ou cadastre de novo.",
                   lambda p: Alternador(p, getattr(config, "SO_MINHA_VOZ", False), self._so_minha_voz,
                                        self.acento).pack())
        self.linha("velocidade", "Rigor", "1 = aceita vozes parecidas · 10 = bem rigoroso.",
                   lambda p: Deslizador(p, 1, 10, int(getattr(config, "RIGOR_VOZ", 5)), 1, lambda v: f"{int(v)}",
                                        lambda v: self.salvar(RIGOR_VOZ=int(v)), self.acento).pack())
        integ = X.integracoes()
        em = integ.get("email") or {}
        self.secao("E-mail (só leitura)")
        self.linha("email", "Endereço", "Gmail, Yahoo, iCloud, UOL, BOL... Ele só lê: nunca apaga, marca ou manda.",
                   lambda p: Campo(p, em.get("endereco", ""), lambda v: self._integ("email", endereco=v.strip()),
                                   self.acento, largura=26).pack())
        self.linha("chaves", "Senha de app", "Não é a sua senha normal. No Gmail, crie em myaccount.google.com/apppasswords "
                   "(precisa da verificação em 2 etapas).",
                   lambda p: Campo(p, em.get("senha", ""), lambda v: self._integ("email", senha=v.replace(" ", "")),
                                   self.acento, largura=26, oculto=True).pack())
        self.linha("email", "Testar o e-mail", None,
                   lambda p: Botao(p, "Testar", lambda: self._testar("E-mail", lambda: X.ler_emails(1))).pack())
        ob = integ.get("obs") or {}
        self.secao("OBS Studio")
        self.linha("camera", "Senha do WebSocket", "No OBS: Ferramentas > Configurações do servidor WebSocket > Ativar "
                   "servidor. Copie a senha de lá e cole aqui.",
                   lambda p: Campo(p, ob.get("senha", ""), lambda v: self._integ("obs", senha=v.strip()),
                                   self.acento, largura=22, oculto=True).pack())
        self.linha("camera", "Porta", "Padrão: 4455.",
                   lambda p: Campo(p, str(ob.get("porta", 4455)),
                                   lambda v: v.isdigit() and self._integ("obs", porta=int(v)), self.acento,
                                   largura=8).pack())
        self.linha("camera", "Testar o OBS", "Diga: \"começa a gravar\", \"salva o replay\", \"muda pra cena Jogo\".",
                   lambda p: Botao(p, "Testar", lambda: self._testar("OBS", lambda: X.obs("status"))).pack())
        self.secao("WhatsApp")
        contatos = X._ler("contatos.json", {})
        nomes = ", ".join(c["nome"] for c in contatos.values()) or "nenhum ainda"
        self.linha("zap", "Contatos salvos", f"{nomes}. Para salvar, diga: \"salva o número do João: 11 91234-5678\".",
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

    def pagina_chaves(self):
        self.secao("Inteligência (o cérebro do Orion)")
        for arquivo, titulo, link, desc in (
                ("chave.txt", "Groq", "https://console.groq.com/keys", "Principal. Também faz a transcrição da sua voz."),
                ("chave_gemini.txt", "Google Gemini", "https://aistudio.google.com/apikey",
                 "Reserva: entra quando o Groq bate o limite grátis.")):
            atual = J._ler_chave(arquivo)

            def ctrl(p, arq=arquivo, val=atual):
                campo = Campo(p, val, lambda v, a=arq: self._salvar_chave(a, v), self.acento, largura=30, oculto=True)
                campo.pack(side="left")
                olho = tk.Label(p, text=ICONES["olho"], bg=CARTAO, fg=TEXTO2, font=UI.icone(12), cursor="hand2")
                olho.pack(side="left", padx=(8, 0))
                olho.bind("<Button-1>", lambda e: campo.e.configure(show="" if campo.e.cget("show") else "•"))
            status = "Configurada ✓" if atual else "Não configurada"
            self.linha("chaves", f"{titulo} — {status}", desc, ctrl)
            lk = tk.Label(self.conteudo, text=f"Pegar uma chave grátis: {link}", bg=FUNDO, fg=self.acento,
                          font=UI.fonte(9, "underline"), cursor="hand2", anchor="w")
            lk.pack(fill="x", padx=14, pady=(2, 8))
            lk.bind("<Button-1>", lambda e, u=link: webbrowser.open(u))

    def pagina_sobre(self):
        cartao = Cartao(self.conteudo)
        cartao.pack(fill="x", padx=(10, 0), pady=(6, 2))
        d = cartao.dentro
        cv = tk.Canvas(d, width=120, height=120, bg=CARTAO, highlightthickness=0)
        cv.pack(side="left", padx=20, pady=20)
        self._desenhar_mini(cv, 60, 60, 54)
        t = tk.Frame(d, bg=CARTAO)
        t.pack(side="left", fill="x", padx=6)
        tk.Label(t, text=config.NOME_ASSISTENTE.upper(), bg=CARTAO, fg=TEXTO, font=UI.fonte(22, "bold"),
                 anchor="w").pack(fill="x")
        tk.Label(t, text=config.SIGNIFICADO_NOME, bg=CARTAO, fg=TEXTO2, font=UI.fonte(10), anchor="w").pack(fill="x")
        tk.Label(t, text=f"Versão {J.CAMINHOS.VERSAO}", bg=CARTAO, fg=TEXTO3, font=UI.fonte(9),
                 anchor="w").pack(fill="x", pady=(6, 0))

        self.secao("Código aberto")
        self.linha("windows", "Repositório no GitHub", J.CAMINHOS.REPOSITORIO.replace("https://", ""),
                   lambda p: Botao(p, "Abrir", lambda: webbrowser.open(J.CAMINHOS.REPOSITORIO), acento=self.acento).pack())
        self.secao("Ferramentas")
        self.linha("log", "Registro (log)", "Tudo o que ele ouviu, ignorou e fez. Útil para achar problemas.",
                   lambda p: Botao(p, "Abrir log", lambda: os.startfile(str(J.ARQ_LOG))).pack())
        self.linha("pasta", "Pasta do Orion", str(J.RAIZ),
                   lambda p: Botao(p, "Abrir pasta", lambda: os.startfile(str(J.RAIZ))).pack())
        self.secao("Comandos de voz úteis")
        dicas = [
            ("Hey Orion, abre o Discord", "abre ou traz para frente"),
            ("Dispensado", "esconde o orb (a palavra muda na aba Escuta)"),
            ("Hey Orion, foca no Chrome / minimiza o YouTube", "controla janelas"),
            ("Hey Orion, lembra que…", "guarda na memória"),
            ("Hey Orion, libera a pasta Imagens", "ele confirma o caminho antes"),
            ("Hey Orion, desliga", "fecha o Orion"),
        ]
        cartao = Cartao(self.conteudo)
        cartao.pack(fill="x", padx=(10, 0), pady=2)
        for frase, o_que in dicas:
            ln = tk.Frame(cartao.dentro, bg=CARTAO)
            ln.pack(fill="x", padx=18, pady=5)
            tk.Label(ln, text=f"“{frase}”", bg=CARTAO, fg=TEXTO, font=UI.fonte(10), anchor="w").pack(side="left")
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
