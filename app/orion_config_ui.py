"""
Janela de Configurações do Orion — estilo Windows 11.
Abre pelo ícone do Orion perto do relógio -> Configurações.
Tudo salva na hora (igual às Configurações do Windows).
"""
import ctypes
import os
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, font as tkfont

import config
import jarvis as J
import orion_tema

# ---------- cores (tema escuro do Windows 11) ----------
FUNDO = "#202020"
CARTAO = "#2b2b2b"
CARTAO_HOVER = "#323232"
BORDA = "#1c1c1c"
CONTROLE = "#373737"
CONTROLE_HOVER = "#3f3f3f"
TEXTO = "#ffffff"
TEXTO2 = "#c5c5c5"
TEXTO3 = "#9a9a9a"
NAV_SEL = "#2d2d2d"

VOZES = [
    ("pt-BR-AntonioNeural", "Antonio (masculina)"),
    ("pt-BR-FranciscaNeural", "Francisca (feminina)"),
    ("pt-BR-ThalitaNeural", "Thalita (feminina)"),
]

_janela = None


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
        ret_arredondado(self, 0, 0, w - 1, h - 1, 8, fill=self.cor, outline=BORDA, tags="fundo")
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
            c.create_oval(24, 6, 34, 16, fill="#000000", outline="")
        else:
            ret_arredondado(c, 1, 1, 41, 21, 10, fill=FUNDO, outline="#9a9a9a")
            c.create_oval(7, 6, 17, 16, fill="#cfcfcf", outline="")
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
        c.create_line(10, 12, self.L - 10, 12, fill="#8a8a8a", width=4, capstyle="round")
        c.create_line(10, 12, x, 12, fill=self.acento, width=4, capstyle="round")
        c.create_oval(x - 10, 2, x + 10, 22, fill="#454545", outline="#5a5a5a")
        c.create_oval(x - 5, 7, x + 5, 17, fill=self.acento, outline="")
        self.rotulo.configure(text=self.formato(self.valor))

    def _arrastar(self, e):
        f = max(0.0, min(1.0, (e.x - 10) / (self.L - 20)))
        v = self.min + f * (self.max - self.min)
        v = round(round(v / self.passo) * self.passo, 3)
        if v != self.valor:
            self.valor = v
            self._desenhar()


class Botao(tk.Label):
    def __init__(self, pai, texto, comando, acento=None, largura=None):
        self.cor = acento or CONTROLE
        self.cor_hover = _clarear(acento, 0.12) if acento else CONTROLE_HOVER
        super().__init__(pai, text=texto, bg=self.cor, fg="#000000" if acento else TEXTO,
                         font=UI.fonte(10, "bold" if acento else "normal"), padx=16, pady=6, cursor="hand2",
                         width=largura)
        self.bind("<Button-1>", lambda e: comando())
        self.bind("<Enter>", lambda e: self.configure(bg=self.cor_hover))
        self.bind("<Leave>", lambda e: self.configure(bg=self.cor))


class Lista(tk.Label):
    """Caixa de seleção (dropdown) estilo Windows 11."""

    def __init__(self, pai, opcoes, valor, ao_mudar):
        self.opcoes, self.ao_mudar = opcoes, ao_mudar
        nome = dict(opcoes).get(valor, opcoes[0][1])
        super().__init__(pai, text=f"{nome}    ", bg=CONTROLE, fg=TEXTO, font=UI.fonte(10),
                         padx=12, pady=6, cursor="hand2", anchor="w", width=22)
        self.menu = tk.Menu(self, tearoff=0, bg=CARTAO, fg=TEXTO, activebackground="#3d3d3d",
                            activeforeground=TEXTO, bd=0, font=UI.fonte(10))
        for chave, rotulo in opcoes:
            self.menu.add_command(label=rotulo, command=lambda k=chave, r=rotulo: self._escolher(k, r))
        self.bind("<Button-1>", lambda e: self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height()))
        self.bind("<Enter>", lambda e: self.configure(bg=CONTROLE_HOVER))
        self.bind("<Leave>", lambda e: self.configure(bg=CONTROLE))

    def _escolher(self, chave, rotulo):
        self.configure(text=f"{rotulo}    ")
        self.ao_mudar(chave)


class Campo(tk.Frame):
    """Caixa de texto com a linha colorida embaixo quando está em foco."""

    def __init__(self, pai, valor, ao_salvar, acento, largura=24, oculto=False):
        super().__init__(pai, bg="#3a3a3a", padx=1, pady=1)
        miolo = tk.Frame(self, bg="#2d2d2d")
        miolo.pack(fill="both")
        self.var = tk.StringVar(value=valor)
        self.e = tk.Entry(miolo, textvariable=self.var, bg="#2d2d2d", fg=TEXTO, insertbackground=TEXTO,
                          relief="flat", bd=0, highlightthickness=0, font=UI.fonte(10), width=largura,
                          show="•" if oculto else "")
        self.e.pack(padx=10, pady=6)
        self.linha = tk.Frame(miolo, height=2, bg="#2d2d2d")
        self.linha.pack(fill="x")
        self.ao_salvar, self.acento, self.ultimo = ao_salvar, acento, valor
        self.e.bind("<FocusIn>", lambda e: self.linha.configure(bg=acento))
        self.e.bind("<FocusOut>", self._salvar)
        self.e.bind("<Return>", self._salvar)

    def _salvar(self, _=None):
        try:
            self.linha.configure(bg="#2d2d2d")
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
          "legenda": "", "olho": "", "log": "", "pasta": ""}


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
        lateral = tk.Frame(top, bg=FUNDO, width=250)
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        cab = tk.Frame(lateral, bg=FUNDO)
        cab.pack(fill="x", padx=16, pady=(18, 14))
        self.mini = tk.Canvas(cab, width=44, height=44, bg=FUNDO, highlightthickness=0)
        self.mini.pack(side="left")
        self._desenhar_mini(self.mini, 22, 22, 20)
        tt = tk.Frame(cab, bg=FUNDO)
        tt.pack(side="left", padx=10)
        tk.Label(tt, text=config.NOME_ASSISTENTE, bg=FUNDO, fg=TEXTO, font=UI.fonte(13, "bold")).pack(anchor="w")
        tk.Label(tt, text="Assistente de voz", bg=FUNDO, fg=TEXTO3, font=UI.fonte(9)).pack(anchor="w")

        self.paginas = [("geral", "Geral"), ("voz", "Voz"), ("escuta", "Escuta"), ("aparencia", "Aparência"),
                        ("pastas", "Pastas liberadas"), ("chaves", "Chaves de API"), ("sobre", "Sobre")]
        self.itens_nav = {}
        for chave, nome in self.paginas:
            self.itens_nav[chave] = self._item_nav(lateral, chave, nome)

        # --- conteúdo com rolagem ---
        direita = tk.Frame(top, bg=FUNDO)
        direita.pack(side="left", fill="both", expand=True)
        self.titulo = tk.Label(direita, text="", bg=FUNDO, fg=TEXTO, font=UI.fonte(24, "bold"), anchor="w")
        self.titulo.pack(fill="x", padx=(10, 30), pady=(22, 12))
        area = tk.Frame(direita, bg=FUNDO)
        area.pack(fill="both", expand=True)
        self.rolagem = tk.Canvas(area, bg=FUNDO, highlightthickness=0)
        self.rolagem.pack(side="left", fill="both", expand=True)
        self.conteudo = tk.Frame(self.rolagem, bg=FUNDO)
        self.janela_conteudo = self.rolagem.create_window(0, 0, anchor="nw", window=self.conteudo)
        self.conteudo.bind("<Configure>", lambda e: self.rolagem.configure(scrollregion=self.rolagem.bbox("all")))
        self.rolagem.bind("<Configure>", lambda e: self.rolagem.itemconfigure(self.janela_conteudo, width=e.width - 30))
        top.bind_all("<MouseWheel>", self._rolar)

        # --- aviso "Salvo" ---
        self.aviso = tk.Label(top, text="", bg="#2f2f2f", fg=TEXTO, font=UI.fonte(10), padx=14, pady=8)
        self.mostrar("geral")
        top.after(150, lambda: (top.lift(), top.focus_force()))

    # ---------- janela ----------
    def _barra_escura(self):
        try:
            hwnd = ctypes.windll.user32.GetParent(self.top.winfo_id())
            sim = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(sim), 4)      # barra de título escura
            cor = ctypes.c_int(0x00202020)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cor), 4)      # cor da barra (Win 11)
        except Exception:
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
        """Orb pequeno (constelação) para o cabeçalho e para escolher o tema."""
        T = self._tema(nome_tema)
        c.delete("all")
        c.create_oval(cx - R, cy - R, cx + R, cy + R, fill=T["painel"], outline=T["acento"], width=1.5)
        c.create_oval(cx - R * 0.55, cy - R * 0.5, cx + R * 0.45, cy + R * 0.5, fill=T["neb"][1], outline="")
        ESTRELAS, LINHAS = orion_tema.ESTRELAS, orion_tema.LINHAS
        pts = [(cx + x * R * 0.7, cy + y * R * 0.7) for x, y, _, _ in ESTRELAS]
        for a, b in LINHAS:
            c.create_line(*pts[a], *pts[b], fill=T["linha"], width=1)
        for (x, y), (_, _, tam, tipo) in zip(pts, ESTRELAS):
            cor = {"quente": T["quente"], "fria": T["fria"]}.get(tipo, T["estrela"])
            r = 0.6 + tam * R / 40
            c.create_oval(x - r, y - r, x + r, y + r, fill=cor, outline="")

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
        f = tk.Frame(pai, bg=FUNDO, cursor="hand2")
        f.pack(fill="x", padx=8, pady=1)
        barra = tk.Frame(f, bg=FUNDO, width=3, height=18)
        barra.pack(side="left", padx=(4, 8))
        ic = tk.Label(f, text=ICONES[chave], bg=FUNDO, fg=TEXTO, font=UI.icone(13))
        ic.pack(side="left", padx=(2, 12), pady=8)
        tx = tk.Label(f, text=nome, bg=FUNDO, fg=TEXTO, font=UI.fonte(10))
        tx.pack(side="left")
        partes = (f, ic, tx)

        def cor(bg):
            for w in partes:
                w.configure(bg=bg)
            barra.configure(bg=self.acento if self.atual == chave else bg)

        for w in partes:
            w.bind("<Button-1>", lambda e: self.mostrar(chave))
            w.bind("<Enter>", lambda e: cor(NAV_SEL if self.atual == chave else "#292929"))
            w.bind("<Leave>", lambda e: cor(NAV_SEL if self.atual == chave else FUNDO))
        return cor

    def mostrar(self, chave):
        self.atual = chave
        for k, cor in self.itens_nav.items():
            cor(NAV_SEL if k == chave else FUNDO)
        for w in self.conteudo.winfo_children():
            w.destroy()
        self.rolagem.yview_moveto(0)
        self.titulo.configure(text=dict(self.paginas)[chave])
        getattr(self, f"pagina_{chave}")()

    # ---------- blocos de página ----------
    def secao(self, texto):
        tk.Label(self.conteudo, text=texto, bg=FUNDO, fg=TEXTO, font=UI.fonte(10, "bold"),
                 anchor="w").pack(fill="x", padx=(12, 0), pady=(14, 6))

    def linha(self, icone, titulo, descricao, controle_fn):
        """Uma linha de configuração: ícone, título/descrição e o controle à direita."""
        cartao = Cartao(self.conteudo)
        cartao.pack(fill="x", padx=(10, 0), pady=2)
        d = cartao.dentro
        tk.Label(d, text=ICONES.get(icone, ""), bg=CARTAO, fg=TEXTO, font=UI.icone(16), width=2).pack(
            side="left", padx=(16, 12), pady=16)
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
            caixa = tk.Frame(grade, bg=T["acento"] if sel else "#3a3a3a", padx=2, pady=2, cursor="hand2")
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
        self.linha("olho", "Galáxia (teste)",
                   "Sem bolinha: uma galáxia que gira e pulsa com a sua voz e com a voz dele. "
                   "Funciona também grande no centro da Área de Trabalho.",
                   lambda p: Alternador(p, config.VISUAL == "galaxia", self._mudar_visual, self.acento).pack())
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

    def _mudar_visual(self, ligado):
        self.salvar(VISUAL="galaxia" if ligado else "constelacao")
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
