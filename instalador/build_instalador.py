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
INCLUIR = ["app", "ferramentas", "Orion.exe", "LEIA-ME.md"]
PULAR = {"__pycache__", "dados", "_versao_antiga"}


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
                if f.is_file() and not (PULAR & set(f.relative_to(RAIZ).parts)) and f.suffix != ".pyc":
                    yield f
        else:
            sys.exit(f"Faltando: {p}")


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
    subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu", "-O2", "-municode",
                    "-Wl,--subsystem,windows", f'-DVERSAO=L"{v}"', "-o", str(base),
                    str(AQUI / "instalador.c"), str(AQUI / "instalador.rc"),
                    "-lole32", "-luuid", "-lshell32", "-lcomctl32", "-ladvapi32", "-lgdi32", "-luser32"], check=True, cwd=AQUI)
    p = pacote()
    saida = RAIZ / f"Instalar-Orion-AI-Assistant-v{v}.exe"
    saida.write_bytes(base.read_bytes() + p + struct.pack("<I", len(p)) + b"ORIONPK1")
    base.unlink()
    print(f"\nPronto: {saida.name}  ({saida.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
