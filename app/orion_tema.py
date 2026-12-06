"""Temas e desenho da constelação do Orion (usado pelo app e pelas Configurações)."""
import config

TEMAS = {
    "gelo_dourado": dict(nome="Gelo e ouro", painel="#060a14", borda="#1a2a4a", neb=("#0e1e3d", "#132a52", "#241d3d"),
                         linha="#3e6fb3", estrela="#e6f2ff", quente="#ffc45e", fria="#9fd8ff",
                         acento="#8fd3ff", acento2="#ffc45e"),
    "nebulosa": dict(nome="Nebulosa", painel="#0b0612", borda="#3a1d4d", neb=("#2a0f3d", "#4a1650", "#163050"),
                     linha="#b061d6", estrela="#ffe6fa", quente="#ff8ad8", fria="#b9a4ff",
                     acento="#ff7ad9", acento2="#9d7bff"),
    "neon": dict(nome="Neon", painel="#03100b", borda="#0f3d2b", neb=("#062a1c", "#0a3d2a", "#08303a"),
                 linha="#1fc98a", estrela="#e0fff1", quente="#c6ff4d", fria="#39ffd1",
                 acento="#39ff9f", acento2="#00e0ff"),
    "supernova": dict(nome="Supernova", painel="#120604", borda="#4a1a0c", neb=("#3a1206", "#5a1c08", "#3d0f22"),
                      linha="#e0683a", estrela="#fff1de", quente="#ffd04d", fria="#ff8a5c",
                      acento="#ff7a3d", acento2="#ffd04d"),
}


def tema():
    return TEMAS.get(config.TEMA, TEMAS["gelo_dourado"])


def mistura(c1, c2, t):
    t = max(0.0, min(1.0, t))
    a = (int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16))
    b = (int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16))
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))


# Constelação de Órion (x, y, tamanho, tipo) — y para baixo
ESTRELAS = [
    (0.02, -0.80, 1.6, "estrela"),   # Meissa (cabeça)
    (-0.42, -0.50, 3.0, "quente"),   # Betelgeuse
    (0.37, -0.43, 2.2, "estrela"),   # Bellatrix
    (-0.14, 0.05, 2.1, "cinto"),     # Alnitak
    (0.00, 0.00, 2.3, "cinto"),      # Alnilam
    (0.14, -0.05, 2.1, "cinto"),     # Mintaka
    (-0.32, 0.62, 2.1, "estrela"),   # Saiph
    (0.42, 0.56, 3.0, "fria"),       # Rigel
]
LINHAS = [(0, 1), (0, 2), (1, 3), (2, 5), (3, 4), (4, 5), (3, 6), (5, 7)]



def icone_imagem(tam=64):
    """Ícone (PIL) com a constelação, para a bandeja e a janela."""
    from PIL import Image, ImageDraw
    T = tema()
    img = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    k = tam / 64

    def rgba(h):
        return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) + (255,)

    d.ellipse((2 * k, 2 * k, 62 * k, 62 * k), fill=rgba(T["painel"]), outline=rgba(T["acento"]), width=max(1, int(3 * k)))
    pts = [(32 * k + x * 22 * k, 32 * k + y * 22 * k) for x, y, _, _ in ESTRELAS]
    for a, b in LINHAS:
        d.line([pts[a], pts[b]], fill=rgba(T["linha"]), width=max(1, int(2 * k)))
    for (x, y), (_, _, t, tipo) in zip(pts, ESTRELAS):
        cor = {"quente": T["quente"], "fria": T["fria"]}.get(tipo, T["estrela"])
        r = (2 + t * 0.6) * k
        d.ellipse((x - r, y - r, x + r, y + r), fill=rgba(cor))
    return img
