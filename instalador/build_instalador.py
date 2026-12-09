"""
Monta o instalador do Orion para uma nova versão.

    python build_instalador.py

1. Lê a versão em app/orion_caminhos.py (VERSAO = "...")
2. Compila instalador.c (precisa do Zig: pip install ziglang)
3. Gruda no final do .exe os arquivos do Orion: app/, ferramentas/, Orion.exe, LEIA-ME.md
   (a pasta dados/ do usuário NUNCA entra: o instalador nunca mexe nela)
Resultado: Instalar-Orion-AI-Assistant-v<versao>.exe
"""
import re
import struct
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent                       # pasta do repositório / do Orion
INCLUIR = ["app", "barra", "ferramentas", "plugins", "Orion.exe", "LEIA-ME.md"]
OFICIAIS = {"temas_barra", "monitor_sistema"}     # igual a orion_plugins.OFICIAIS
PULAR = {"__pycache__", "dados", "_versao_antiga", "src", "target", ".cargo", ".ruff_cache"}


def versao():
    texto = (RAIZ / "app" / "orion_caminhos.py").read_text(encoding="utf-8")
    return re.search(r'VERSAO\s*=\s*"([^"]+)"', texto).group(1)


def arquivos():
    for item in INCLUIR:
        p = RAIZ / item
        if p.is_file():
            yield p
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                partes = f.relative_to(RAIZ).parts
                # plugins: só os que vêm com o Orion (os da loja instalados aqui não vão no instalador)
                if partes[0] == "plugins" and len(partes) > 2 and partes[1] not in OFICIAIS:
                    continue
                if f.is_file() and not (PULAR & set(partes)) and f.suffix not in (".pyc", ".log") and not f.name.endswith("_novo.exe"):
                    yield f
        else:
            sys.exit(f"Faltando: {p}")


def banner():
    """Arte do topo do instalador: degradê azul-noite, estrelas e a galáxia do Orion (2x para telas com zoom)."""
    import random
    sys.path.insert(0, str(RAIZ / "app"))
    from PIL import Image, ImageDraw, ImageFilter
    import orion_galaxia
    import orion_tema
    W, H, k = 680, 180, 2
    T = orion_tema.TEMAS["gelo_dourado"]
    img = Image.new("RGBA", (W * k, H * k), (14, 17, 23, 255))
    d = ImageDraw.Draw(img)
    for x in range(W * k):                                   # degradê da esquerda para a direita
        t = x / (W * k)
        cor = orion_tema.mistura("#0e1117", "#132036", min(1.0, t * 1.3))
        d.line((x, 0, x, H * k), fill=cor)
    brilho = Image.new("L", img.size, 0)
    ImageDraw.Draw(brilho).ellipse((W * k * 0.55, -H * k * 0.4, W * k * 1.05, H * k * 1.3), fill=70)
    brilho = brilho.filter(ImageFilter.GaussianBlur(70))
    img = Image.composite(Image.new("RGBA", img.size, T["acento"]), img, brilho)
    d = ImageDraw.Draw(img)
    rnd = random.Random(21)
    for _ in range(220):
        x, y, q = rnd.uniform(0, W * k), rnd.uniform(0, H * k), rnd.random()
        r = (0.6 + 1.6 * q ** 3) * k
        d.ellipse((x - r, y - r, x + r, y + r), fill=orion_tema.mistura("#0e1117", T["estrela"], 0.25 + 0.65 * q))
    g = orion_galaxia.Galaxia()
    g.construir(1.15 * k, T)
    gal = g.desenhar(4.0, "falando", 0.5, 1.0)
    gal = gal.crop((0, 0, gal.size[0], min(gal.size[1], int(g.cy * 2))))
    img.alpha_composite(gal, (int(W * k * 0.80 - gal.size[0] / 2), int(H * k * 0.5 - g.cy)))
    fade = Image.new("L", img.size, 0)                       # some suavemente no fundo embaixo
    fd = ImageDraw.Draw(fade)
    for y in range(H * k):
        fd.line((0, y, W * k, y), fill=int(255 * max(0.0, (y / (H * k) - 0.6) / 0.4) ** 1.5))
    img = Image.composite(Image.new("RGBA", img.size, (14, 17, 23, 255)), img, fade)
    img.convert("RGB").save(AQUI / "banner.png", optimize=True)


def pacote():
    lista = list(arquivos())
    dados = bytearray(struct.pack("<I", len(lista)))
    for f in lista:
        rel = str(f.relative_to(RAIZ)).replace("/", "\\").encode("utf-16-le")
        conteudo = f.read_bytes()
        dados += struct.pack("<H", len(rel) // 2) + rel + struct.pack("<I", len(conteudo)) + conteudo
        print(f"  + {f.relative_to(RAIZ)}  ({len(conteudo):,} bytes)")
    return bytes(dados)


def main():
    v = versao()
    print(f"Versão: {v}")
    base = AQUI / "instalador_base.exe"
    banner()
    subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu", "-O2", "-municode",
                    "-Wl,--subsystem,windows", f'-DVERSAO=L"{v}"', "-o", str(base),
                    str(AQUI / "instalador.c"), str(AQUI / "instalador.rc"),
                    "-lole32", "-luuid", "-lshell32", "-lcomctl32", "-ladvapi32", "-lgdi32", "-luser32", "-lgdiplus", "-lshlwapi"], check=True, cwd=AQUI)
    p = pacote()
    saida = RAIZ / f"Instalar-Orion-AI-Assistant-v{v}.exe"
    saida.write_bytes(base.read_bytes() + p + struct.pack("<I", len(p)) + b"ORIONPK1")
    base.unlink()
    print(f"\nPronto: {saida.name}  ({saida.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
