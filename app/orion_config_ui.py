"""
Janela de Configurações do Orion — estilo Windows 11.
Abre pelo ícone do Orion perto do relógio -> Configurações.
Tudo salva na hora (igual às Configurações do Windows).
"""
import ctypes
import tkinter as tk
import unicodedata
import webbrowser
from tkinter import font as tkfont

import config
import jarvis as J
import orion_tema

from orion_ui_widgets import (
    BarraTitulo,
    confirmar,
    BORDA,
    Botao,
    CAMPO,
    CONTROLE,
    CONTROLE_BORDA,
    Deslizador,
    FUNDO,
    ICONES,
    LATERAL,
    NAV_HOVER,
    NAV_SEL,
    PainelLinhas,
    Seletor,
    TEXTO,
    TEXTO2,
    TEXTO3,
    UI,
    animar,
    desenhar_orb_leve,
    ret_arredondado,
)
from orion_config_paginas import (PaginasConfig, VISUAIS, VOZES, definir_iniciar_com_windows,
                                  iniciar_com_windows_ativo)
from orion_config_assistente import Assistente

# o que outros arquivos usam daqui (orion_app.pyw): continua funcionando como antes
__all__ = ["abrir", "configurar_orion", "escolher_visual", "Configuracoes", "Assistente", "confirmar",
           "iniciar_com_windows_ativo", "definir_iniciar_com_windows", "VOZES", "VISUAIS"]

_janela = None


def configurar_orion(app):
    """Primeira vez: "Vamos configurar o seu Orion" (nome, chave, visual, sons)."""
    return Assistente(app).top


def escolher_visual(app):          # compatibilidade com versões antigas
    return configurar_orion(app)




def abrir(app, E):
    """Abre (ou traz para frente) a janela de Configurações."""
    global _janela
    if _janela is not None:
        try:
            _janela.top.deiconify()
            trazer_para_frente(_janela.top)
            return
        except Exception:
            _janela = None
    _janela = Configuracoes(app, E)
    _janela.top.after(30, lambda: trazer_para_frente(_janela.top))


def trazer_para_frente(top):
    """Põe a janela na frente com o foco. O Windows não deixa um programa em segundo plano (bandeja, atalho,
    voz) roubar o foco; ligando a fila de entrada à do app em foco por um instante, ele deixa."""
    try:
        u = ctypes.windll.user32
        h = u.GetParent(top.winfo_id()) or top.winfo_id()
        frente = u.GetForegroundWindow()
        eu = ctypes.windll.kernel32.GetCurrentThreadId()
        dele = u.GetWindowThreadProcessId(frente, None) if frente else 0
        ligou = dele and dele != eu and u.AttachThreadInput(dele, eu, True)
        if u.IsIconic(h):
            u.ShowWindow(h, 9)                   # SW_RESTORE
        u.BringWindowToTop(h)
        u.SetForegroundWindow(h)
        if ligou:
            u.AttachThreadInput(dele, eu, False)
        top.lift()
        top.focus_force()
    except Exception:
        top.lift()



# ============================================================
#  JANELA
# ============================================================
class Configuracoes(PaginasConfig):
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
        self.barra_titulo = BarraTitulo(top, bg=LATERAL, titulo="Orion — Configurações")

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
                                ("barra", "Barra de tarefas"), ("plugins", "Plugins")]),
                  ("Sistema", [("chaves", "Chaves de API"), ("sobre", "Sobre")])]
        self.paginas = [p for _, itens in grupos for p in itens]
        caixa = tk.Frame(lateral, bg=CONTROLE_BORDA, padx=1, pady=1)
        caixa.pack(fill="x", padx=16, pady=(0, 6))
        miolo = tk.Frame(caixa, bg=CAMPO)
        miolo.pack(fill="x")
        tk.Label(miolo, text="\ue721", bg=CAMPO, fg=TEXTO3, font=UI.icone(10)).pack(side="left", padx=(10, 6))
        self.var_busca = tk.StringVar()
        self.campo_busca = tk.Entry(miolo, textvariable=self.var_busca, bg=CAMPO, fg=TEXTO, insertbackground=TEXTO,
                                    relief="flat", bd=0, highlightthickness=0, font=UI.fonte(10))
        self.campo_busca.pack(side="left", fill="x", expand=True, pady=7, padx=(0, 8))
        self.dica_busca = tk.Label(miolo, text="Buscar configuração", bg=CAMPO, fg=TEXTO3, font=UI.fonte(10))
        self.dica_busca.place(x=30, rely=0.5, anchor="w")
        self.dica_busca.bind("<Button-1>", lambda e: self.campo_busca.focus_set())
        self.var_busca.trace_add("write", lambda *_: self._ao_digitar())
        self.campo_busca.bind("<Escape>", lambda e: self.var_busca.set(""))
        self.campo_busca.bind("<Return>", lambda e: self._abrir_primeiro())
        # monta o índice ao clicar no campo (antes de digitar): a primeira busca já sai na hora
        self.campo_busca.bind("<FocusIn>", lambda e: self._indice is None and self.top.after(
            30, lambda: self._indice is None and setattr(self, "_indice", self._montar_indice())))
        self._indice = None              # montado só na primeira busca
        self._t_busca = None
        self._resultados = []
        self.subtitulos = {
            "geral": "Perfil, nome do assistente e inicialização.",
            "voz": "Voz de resposta, velocidade da fala e efeitos sonoros.",
            "escuta": "Modo conversa, atalhos de ativação e sensibilidade do microfone.",
            "aparencia": "Tema, estilo do orb e legenda na tela.",
            "pastas": "Pastas em que o assistente pode procurar, abrir e editar arquivos.",
            "chaves": "Chaves dos serviços de IA usados para entender e responder.",
            "integracoes": "Personalidade, alertas, reconhecimento do locutor, e-mail, OBS e WhatsApp.",
            "barra": "Barra de tarefas e menu Iniciar próprios, integrados ao assistente.",
            "plugins": "Temas e recursos extras instalados na pasta de plugins.",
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
        # cada página é um Frame dentro de `area`; depois de montada ela fica guardada (trocar é só mostrar/esconder)
        self.area = tk.Frame(self.rolagem, bg=FUNDO)
        self.conteudo = self.area
        self.janela_conteudo = self.rolagem.create_window(0, 0, anchor="nw", window=self.area)
        self.area.bind("<Configure>", lambda e: self.rolagem.configure(scrollregion=self.rolagem.bbox("all")))
        self.rolagem.bind("<Configure>", lambda e: self.rolagem.itemconfigure(self.janela_conteudo, width=e.width - 30))
        top.bind_all("<MouseWheel>", self._rolar)

        # --- aviso "Salvo" ---
        self.aviso = tk.Label(top, text="", bg=CONTROLE, fg=TEXTO, font=UI.fonte(10), padx=16, pady=9,
                              highlightthickness=1, highlightbackground=CONTROLE_BORDA)
        self.atual = None
        self._cache = {}
        self._mt = self._mtimes()
        self.mostrar("geral")
        top.after(150, lambda: (top.lift(), top.focus_force()))

    # ---------- janela ----------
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
            if self.area.winfo_height() > self.rolagem.winfo_height():
                self.rolagem.yview_scroll(int(-e.delta / 120), "units")
        except Exception:
            pass

    def salvo(self, texto="Salvo"):
        self.aviso.configure(text=f"✓  {texto}")
        visivel = bool(self.aviso.winfo_ismapped())
        animar(self.aviso, 0.2, lambda k: self.aviso.place(relx=1.0, rely=1.0, x=-20,
                                                          y=-20 if visivel else int(-20 + 26 * (1 - k)), anchor="se"))
        if hasattr(self, "_t_aviso"):
            self.top.after_cancel(self._t_aviso)
        self._t_aviso = self.top.after(1600, self.aviso.place_forget)

    def salvar(self, **valores):
        config.salvar(**valores)
        self._guardar_mtimes()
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

        estado = {"bg": LATERAL}

        def pintar(bg):
            estado["bg"] = bg
            cor(bg)

        def suave(alvo):
            a = estado["bg"]
            if a != alvo:
                animar(f, 0.14, lambda k: pintar(orion_tema.mistura(a, alvo, k)))

        for w in partes:
            w.bind("<Button-1>", lambda e: self.mostrar(chave))
            w.bind("<Enter>", lambda e: suave(NAV_SEL if self.atual == chave else NAV_HOVER))
            w.bind("<Leave>", lambda e: suave(NAV_SEL if self.atual == chave else LATERAL))

        def direto(bg):
            if getattr(f, "_animacao", None):
                f.after_cancel(f._animacao)
                f._animacao = None
            pintar(bg)
        return direto

    @staticmethod
    def _mtimes():
        import orion_barra
        out = []
        for p in (config.ARQ_PERSONALIZADAS, orion_barra.ARQ):
            try:
                out.append(p.stat().st_mtime_ns)
            except OSError:
                out.append(0)
        return tuple(out)

    def _guardar_mtimes(self):
        """Depois de salvar daqui mesmo: as páginas guardadas continuam valendo."""
        self._mt = self._mtimes()

    def _esconder_paginas(self, menos=None):
        guardadas = {f for f, _ in self._cache.values()}
        for w in self.area.winfo_children():
            if w is menos:
                continue
            if w in guardadas:
                w.pack_forget()
            else:
                w.destroy()          # resultados de busca antigos

    def mostrar(self, chave):
        """Mostra a página. Montar custa caro no Windows (cada controle é uma janela), então ela fica guardada;
        é refeita se for a página atual (pedido de atualizar) ou se as configurações mudaram por fora (ex.: voz)."""
        mt = self._mtimes()
        if mt != self._mt:
            self._mt = mt
            for f, _ in self._cache.values():
                f.destroy()
            self._cache.clear()
        recriar = chave == self.atual or chave not in self._cache
        self.atual = chave
        for k, cor in self.itens_nav.items():
            cor(NAV_SEL if k == chave else LATERAL)
        velho = None
        if recriar:
            velho = self._cache.pop(chave, None)
            frame = tk.Frame(self.area, bg=FUNDO)
            self.conteudo, self._linhas, self._painel = frame, {}, None
            getattr(self, f"pagina_{chave}")()
            self._cache[chave] = (frame, self._linhas)
        frame, self._linhas = self._cache[chave]
        self.conteudo = frame
        self._esconder_paginas(menos=frame)
        if velho:
            velho[0].destroy()
        frame.pack(fill="x")
        self.rolagem.yview_moveto(0)
        self._trocar_titulo(dict(self.paginas)[chave], self.subtitulos.get(chave, ""))

    def _trocar_titulo(self, titulo, sub):
        """O título da página entra deslizando e acendendo."""
        c = self.cabecalho
        c.itemconfigure(self.titulo, text=titulo)
        c.itemconfigure(self.subtitulo, text=sub)

        def passo(k):
            d = 14 * (1 - k)
            c.coords(self.titulo, 32 + d, 44)
            c.coords(self.subtitulo, 33 + d, 80)
            c.itemconfigure(self.titulo, fill=orion_tema.mistura(FUNDO, TEXTO, k))
            c.itemconfigure(self.subtitulo, fill=orion_tema.mistura(FUNDO, TEXTO2, k))
        animar(c, 0.22, passo)

    # ---------- blocos de página ----------
    def secao(self, texto):
        """Título da seção; as linhas seguintes entram num único painel."""
        tk.Label(self.conteudo, text=texto, bg=FUNDO, fg=TEXTO, font=UI.titulo(12),
                 anchor="w").pack(fill="x", padx=(12, 0), pady=(22, 8))
        self._painel = None

    def _painel_atual(self):
        if getattr(self, "_painel", None) is None or not self._painel.winfo_exists():
            self._painel = PainelLinhas(self.conteudo)
            self._painel.pack(fill="x", padx=(10, 0), pady=0)
        return self._painel

    def escala(self, p, opcoes, valor, ao_mudar, minimo, maximo, passo, formato):
        """Seletor com nomes; "Personalizado" abre o controle deslizante com o valor exato."""
        return Seletor(p, opcoes, valor, ao_mudar, self.acento,
                       personalizado=lambda pai, v, mudou: Deslizador(pai, minimo, maximo, v, passo, formato, mudou,
                                                                      self.acento, largura=180).pack())

    def linha(self, icone, titulo, descricao, controle_fn):
        """Uma linha de configuração dentro do painel da seção: título, descrição e o controle à direita.
        (`icone` ficou só por compatibilidade: as linhas não levam mais ícone.)"""
        if getattr(self, "_coleta", None) is not None:
            self._coleta.append((titulo, descricao or ""))
            return None
        painel = self._painel_atual()
        r = painel.adicionar(titulo, descricao)
        controle_fn(r["ctrl"])
        if hasattr(self, "_linhas"):
            self._linhas.setdefault(titulo, (painel, r))
        return r["ctrl"]

    # ---------- busca ----------
    @staticmethod
    def _norm(t):
        t = unicodedata.normalize("NFD", t.lower())
        return "".join(c for c in t if unicodedata.category(c) != "Mn")

    def _montar_indice(self):
        """Lê o título e a descrição de cada opção, sem desenhar os controles (feito uma vez só)."""
        indice = []
        real, linhas = self.conteudo, getattr(self, "_linhas", {})
        for chave, nome in self.paginas:
            self._coleta = []
            self.conteudo = tk.Frame(self.top)          # nunca é mostrado
            self._painel = None
            try:
                getattr(self, f"pagina_{chave}")()
            except Exception:
                pass
            finally:
                self.conteudo.destroy()
            indice += [(chave, nome, t, d) for t, d in self._coleta]
        self._coleta = None
        self.conteudo, self._linhas = real, linhas
        self._painel = None
        return indice

    def _ao_digitar(self):
        texto = self.var_busca.get()
        if texto:
            self.dica_busca.place_forget()
        else:
            self.dica_busca.place(x=30, rely=0.5, anchor="w")
        if self._t_busca:
            self.top.after_cancel(self._t_busca)
        self._t_busca = self.top.after(140, self._buscar)          # espera parar de digitar

    def _buscar(self):
        self._t_busca = None
        termo = self._norm(self.var_busca.get().strip())
        if not termo:
            if self.atual == "_busca":
                self.mostrar(getattr(self, "_antes_busca", "geral"))
            return
        if self._indice is None:
            self._indice = self._montar_indice()
        palavras = termo.split()
        achados = [r for r in self._indice
                   if all(p in self._norm(f"{r[2]} {r[3]} {r[1]}") for p in palavras)]
        if self.atual != "_busca":
            self._antes_busca = self.atual
        self.atual = "_busca"
        self._linhas = {}
        for k, cor in self.itens_nav.items():
            cor(LATERAL)
        self._esconder_paginas()
        self.conteudo = tk.Frame(self.area, bg=FUNDO)
        self.conteudo.pack(fill="x")
        self._painel = None
        self.rolagem.yview_moveto(0)
        self._resultados = achados
        n = len(achados)
        self._trocar_titulo("Resultados", (f"{n} resultado{'s' if n != 1 else ''} para "
                                           f"\"{self.var_busca.get().strip()}\"") if n else
                            "Nenhuma configuração encontrada. Tente outra palavra.")
        pagina_atual = None
        for chave, nome, titulo, desc in achados:
            if chave != pagina_atual:
                self.secao(nome)
                pagina_atual = chave
            self.linha("", titulo, desc or None,
                       lambda p, c=chave, t=titulo: Botao(p, "Abrir", lambda: self._ir(c, t)).pack())

    def _abrir_primeiro(self):
        if self._t_busca:
            self.top.after_cancel(self._t_busca)
            self._buscar()
        if self._resultados:
            self._ir(self._resultados[0][0], self._resultados[0][2])

    def _ir(self, chave, titulo):
        """Abre a página da opção, rola até ela e destaca a linha por um instante."""
        self.var_busca.set("")
        if self._t_busca:
            self.top.after_cancel(self._t_busca)
            self._t_busca = None
        self.dica_busca.place(x=30, rely=0.5, anchor="w")
        self.mostrar(chave)
        item = self._linhas.get(titulo)
        if item is None:
            return
        painel, r = item
        self.top.update_idletasks()
        altura = max(1, self.area.winfo_height())
        y = painel.winfo_rooty() + r["y0"] - self.area.winfo_rooty()
        self.rolagem.yview_moveto(max(0.0, (y - 40) / altura))
        painel.realcar(r)
