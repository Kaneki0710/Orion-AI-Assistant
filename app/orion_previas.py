"""Miniaturas dos formatos do menu Iniciar e dos estilos da barra (desenhadas com PIL, sem arquivos de imagem).
Desenha em 3x e reduz: fica liso. Guardadas em memória por (tipo, nome, cor)."""
from functools import lru_cache

from PIL import Image, ImageDraw

LARG, ALT = 196, 122
K = 3                                   # escala do desenho (depois reduz com antialias)

FUNDO_TELA = (38, 46, 62)
FUNDO_TELA2 = (58, 52, 78)
PAINEL = (32, 32, 36)
PAINEL2 = (44, 44, 50)
LINHA = (78, 78, 86)
TEXTO = (150, 150, 158)
CORES_APPS = [(66, 133, 244), (234, 67, 53), (251, 188, 5), (52, 168, 83), (155, 89, 182), (0, 172, 193),
              (255, 112, 67), (120, 144, 156)]


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) if len(c) == 6 else (96, 205, 255)


def _tela():
    img = Image.new("RGB", (LARG * K, ALT * K))
    d = ImageDraw.Draw(img)
    for y in range(ALT * K):              # papel de parede em degradê
        t = y / (ALT * K)
        d.line([(0, y), (LARG * K, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(FUNDO_TELA, FUNDO_TELA2)))
    return img, d


def _r(d, x0, y0, x1, y1, raio=0, cor=PAINEL, borda=None):
    d.rounded_rectangle([x0 * K, y0 * K, x1 * K, y1 * K], radius=raio * K, fill=cor,
                        outline=borda, width=K if borda else 0)


def _app(d, x, y, t, i, redondo=False):
    cor = CORES_APPS[i % len(CORES_APPS)]
    if redondo:
        d.ellipse([x * K, y * K, (x + t) * K, (y + t) * K], fill=cor)
    else:
        _r(d, x, y, x + t, y + t, t * 0.25, cor)


def _txt(d, x, y, w, cor=TEXTO, h=2.2):
    _r(d, x, y, x + w, y + h, h / 2, cor)


def _fim(img):
    return img.resize((LARG, ALT), Image.LANCZOS)


def _barra_baixo(d, acento, centro=True, h=10):
    _r(d, 0, ALT - h, LARG, ALT, 0, (24, 24, 28))
    n = 6
    x = (LARG - n * 10) / 2 if centro else 6
    for i in range(n):
        _app(d, x + i * 10 + 1, ALT - h + 2, h - 4, i)
    return ALT - h


# ---------------------------------------------------------------- menu Iniciar
def _menu_win11(d, a):
    topo = _barra_baixo(d, a)
    x0, x1, y0, y1 = 48, 148, 14, topo - 4
    _r(d, x0, y0, x1, y1, 5, PAINEL, LINHA)
    _r(d, x0 + 6, y0 + 6, x1 - 6, y0 + 13, 3, PAINEL2)
    _r(d, x0 + 8, y0 + 12.2, x1 - 8, y0 + 13, 0, a)
    for i in range(12):
        _app(d, x0 + 9 + (i % 6) * 14.5, y0 + 19 + (i // 6) * 14, 8, i)
    for i in range(4):
        _app(d, x0 + 8, y0 + 50 + i * 9, 5, i + 3)
        _txt(d, x0 + 16, y0 + 51.5 + i * 9, 30 + (i * 7) % 20)
    _r(d, x0, y1 - 11, x1, y1, 0, (26, 26, 30))
    d.ellipse([(x0 + 6) * K, (y1 - 8) * K, (x0 + 12) * K, (y1 - 2) * K], fill=a)
    _txt(d, x0 + 15, y1 - 6, 16)


def _menu_win10(d, a):
    topo = _barra_baixo(d, a, centro=False)
    x0, x1, y0, y1 = 0, 112, 20, topo
    _r(d, x0, y0, x1, y1, 0, PAINEL)
    _r(d, x0, y0, x0 + 10, y1, 0, (24, 24, 28))
    for i in range(4):
        _r(d, x0 + 3, y1 - 8 - i * 8, x0 + 7, y1 - 4 - i * 8, 1, TEXTO)
    for i in range(7):
        _app(d, x0 + 14, y0 + 5 + i * 10, 5, i)
        _txt(d, x0 + 22, y0 + 6.5 + i * 10, 18 + (i * 9) % 16)
    for i in range(6):
        cx, cy = x0 + 60 + (i % 2) * 24, y0 + 5 + (i // 2) * 24
        cor = tuple(int(c * 0.55 + p * 0.45) for c, p in zip(a, PAINEL))
        _r(d, cx, cy, cx + 22, cy + 22, 0, cor)
        _app(d, cx + 7, cy + 6, 8, i)


def _menu_pesquisa(d, a):
    _barra_baixo(d, a)
    x0, x1, y0 = 34, 162, 22
    _r(d, x0, y0, x1, y0 + 46, 6, PAINEL, LINHA)
    _r(d, x0 + 5, y0 + 4, x1 - 5, y0 + 14, 4, PAINEL2)
    d.ellipse([(x0 + 9) * K, (y0 + 6.5) * K, (x0 + 14) * K, (y0 + 11.5) * K], outline=TEXTO, width=K)
    _txt(d, x0 + 18, y0 + 8, 40)
    _r(d, x0 + 4, y0 + 18, x1 - 4, y0 + 26, 3, PAINEL2)
    _r(d, x0 + 4, y0 + 19.5, x0 + 5.2, y0 + 24.5, 0.6, a)
    for i in range(3):
        _app(d, x0 + 8, y0 + 19.5 + i * 9, 5, i + 1)
        _txt(d, x0 + 16, y0 + 21 + i * 9, 34 - i * 6)


def _menu_gnome(d, a):
    _r(d, 0, 0, LARG, ALT, 0, (16, 16, 20))
    _r(d, 58, 8, 138, 18, 5, PAINEL2)
    d.ellipse([62 * K, 10.5 * K, 67 * K, 15.5 * K], outline=TEXTO, width=K)
    _txt(d, 71, 12, 30)
    for i in range(18):
        x, y = 26 + (i % 6) * 25, 28 + (i // 6) * 28
        _app(d, x + 4, y, 13, i, redondo=i % 3 == 0)
        _txt(d, x + 2, y + 17, 17, h=1.8)
    d.ellipse([92 * K, 113 * K, 95 * K, 116 * K], fill=a)
    d.ellipse([99 * K, 113 * K, 102 * K, 116 * K], fill=LINHA)


def _menu_kde(d, a):
    topo = _barra_baixo(d, a, centro=False)
    x0, x1, y0, y1 = 2, 122, 16, topo - 3
    _r(d, x0, y0, x1, y1, 4, PAINEL, LINHA)
    _r(d, x0, y0, x1, y0 + 16, 4, (24, 24, 28))
    d.ellipse([(x0 + 4) * K, (y0 + 3) * K, (x0 + 14) * K, (y0 + 13) * K], fill=a)
    _txt(d, x0 + 17, y0 + 7, 18)
    _r(d, x0 + 46, y0 + 4, x1 - 5, y0 + 12, 2, PAINEL2)
    for i in range(5):
        cor = tuple(int(c * 0.45 + p * 0.55) for c, p in zip(a, PAINEL)) if i == 0 else None
        if cor:
            _r(d, x0 + 3, y0 + 20 + i * 10, x0 + 40, y0 + 28 + i * 10, 2, cor)
        _r(d, x0 + 6, y0 + 22.5 + i * 10, x0 + 9, y0 + 25.5 + i * 10, 1, TEXTO)
        _txt(d, x0 + 12, y0 + 23 + i * 10, 20)
    _r(d, x0 + 43, y0 + 20, x0 + 43.6, y1 - 4, 0, LINHA)
    for i in range(7):
        _app(d, x0 + 48, y0 + 20 + i * 10, 6, i)
        _txt(d, x0 + 57, y0 + 22 + i * 10, 28 + (i * 11) % 22)


MENUS = {"win11": ("Windows 11", _menu_win11), "win10": ("Windows 10", _menu_win10),
         "pesquisa": ("Só pesquisa", _menu_pesquisa), "gnome": ("GNOME", _menu_gnome), "kde": ("KDE", _menu_kde)}


# ---------------------------------------------------------------- barra de tarefas
def _relogio(d, x, y):
    _txt(d, x, y, 12)
    _txt(d, x + 2, y + 3.5, 8, h=1.6)


def _barra_win10(d, a):
    _r(d, 0, ALT - 14, LARG, ALT, 0, (20, 20, 22))
    _r(d, 4, ALT - 11, 12, ALT - 3, 0, a)
    for i in range(6):
        _app(d, 18 + i * 13, ALT - 11, 8, i)
    _r(d, 18, ALT - 1.6, 26, ALT - 0.6, 0, a)
    _relogio(d, LARG - 18, ALT - 10)


def _barra_win11(d, a):
    _r(d, 0, ALT - 16, LARG, ALT, 0, (30, 30, 34))
    x = (LARG - 7 * 13) / 2
    _r(d, x, ALT - 13, x + 9, ALT - 4, 2, a)
    for i in range(6):
        _app(d, x + 13 + i * 13, ALT - 13, 9, i)
    _r(d, x + 16, ALT - 2.2, x + 19, ALT - 1.2, 0.5, a)
    _relogio(d, LARG - 18, ALT - 11)


def _barra_classico(d, a):
    _r(d, 0, ALT - 14, LARG, ALT, 0, (20, 20, 22))
    _r(d, 4, ALT - 11, 12, ALT - 3, 0, a)
    for i in range(4):
        x = 16 + i * 38
        _r(d, x, ALT - 12, x + 35, ALT - 2, 1, (44, 44, 48) if i == 0 else (30, 30, 34))
        _app(d, x + 2, ALT - 10, 6, i)
        _txt(d, x + 11, ALT - 8, 18)
    _relogio(d, LARG - 18, ALT - 10)


def _barra_dock(d, a):
    _r(d, 0, 0, LARG, 8, 0, (24, 24, 28))
    d.ellipse([4 * K, 2 * K, 8 * K, 6 * K], fill=a)
    _txt(d, 12, 3, 16, h=1.8)
    _txt(d, LARG - 22, 3, 18, h=1.8)
    _r(d, 44, ALT - 22, 152, ALT - 4, 6, (52, 54, 64), (90, 92, 104))
    for i in range(7):
        t = 13 if i != 3 else 16
        _app(d, 49 + i * 14.6 - (1.5 if i == 3 else 0), ALT - 18 - (3 if i == 3 else 0), t - 1, i)
    for i in (0, 2, 3):
        d.ellipse([(55 + i * 14.6) * K, (ALT - 5.5) * K, (56.6 + i * 14.6) * K, (ALT - 3.9) * K], fill=TEXTO)


def _barra_gnome(d, a):
    _r(d, 0, 0, LARG, 9, 0, (0, 0, 0))
    _txt(d, 4, 3.5, 14, h=1.8)
    _txt(d, LARG / 2 - 10, 3.5, 20, cor=(220, 220, 225), h=1.8)
    _r(d, LARG - 22, 3, LARG - 4, 6, 1.5, TEXTO)
    _r(d, 56, ALT - 20, 140, ALT - 4, 5, (30, 30, 32))       # dock embaixo
    for i in range(4):
        _app(d, 61 + i * 15, ALT - 17, 10, i)
    for k in range(9):                                         # "mostrar aplicativos" no fim
        x, y = 124 + (k % 3) * 3.2, ALT - 15.4 + (k // 3) * 3.2
        d.ellipse([x * K, y * K, (x + 1.6) * K, (y + 1.6) * K], fill=TEXTO)


def _barra_kde(d, a):
    _r(d, 6, ALT - 17, LARG - 6, ALT - 4, 4, (27, 30, 36), (60, 66, 78))
    d.ellipse([10 * K, (ALT - 14.5) * K, 18 * K, (ALT - 6.5) * K], fill=a)
    for i in range(6):
        _app(d, 24 + i * 13, ALT - 14.5, 8, i)
    _r(d, 24, ALT - 5.6, 32, ALT - 4.8, 0, a)
    _relogio(d, LARG - 26, ALT - 13)


def _barra_minimal(d, a):
    _r(d, 58, ALT - 18, 138, ALT - 5, 6, (22, 22, 24), (58, 58, 62))
    for i in range(6):
        _app(d, 63 + i * 12, ALT - 15, 8, i)
    d.ellipse([67 * K, (ALT - 6.8) * K, 68.6 * K, (ALT - 5.2) * K], fill=a)


BARRAS = {"win10": ("Windows 10", _barra_win10), "win11": ("Windows 11", _barra_win11),
          "classico": ("Clássico", _barra_classico), "dock": ("Dock", _barra_dock),
          "gnome": ("GNOME", _barra_gnome), "kde": ("KDE Plasma", _barra_kde), "minimal": ("Minimal", _barra_minimal)}


@lru_cache(maxsize=64)
def previa(tipo, nome, acento="#60cdff"):
    """Imagem PIL (LARG x ALT) do formato do Iniciar (`tipo` = "menu") ou do estilo da barra ("barra")."""
    img, d = _tela()
    tabela = MENUS if tipo == "menu" else BARRAS
    tabela[nome][1](d, _hex(acento))
    return _fim(img)
