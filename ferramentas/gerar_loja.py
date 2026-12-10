"""Gera os arquivos do repositório da loja (Orion-Plugins) a partir da pasta loja/.

Cada loja/<id>/ (com plugin.json) vira plugins/<id>.zip, e loja.json lista todos com o sha256 do zip.
Uso:  py -3 ferramentas/gerar_loja.py [pasta_de_saida]   (padrão: ../Orion-Plugins, ao lado do projeto)
Depois é só commitar e dar push nessa pasta."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOJA = RAIZ / "loja"
CAMPOS = ("id", "nome", "descricao", "versao", "autor", "python", "icone", "detalhes", "app", "temas_barra")


def zipar(pasta, destino):
    # data fixa e ordem fixa: o mesmo conteúdo sempre dá o mesmo sha256
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for arq in sorted(p for p in pasta.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            info = zipfile.ZipInfo(arq.relative_to(pasta).as_posix(), (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, arq.read_bytes())


def main():
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ.parent / "Orion-Plugins"
    (saida / "plugins").mkdir(parents=True, exist_ok=True)
    itens = []
    for pj in sorted(LOJA.glob("*/plugin.json")):
        p = json.loads(pj.read_text(encoding="utf-8"))
        p.setdefault("id", pj.parent.name)
        if p["id"] != pj.parent.name:
            sys.exit(f"{pj}: o id precisa ser igual ao nome da pasta")
        z = saida / "plugins" / f"{p['id']}.zip"
        zipar(pj.parent, z)
        item = {k: p[k] for k in CAMPOS if k in p}
        item["sha256"] = hashlib.sha256(z.read_bytes()).hexdigest()
        itens.append(item)
        print("ok", p["id"])
    (saida / "loja.json").write_text(json.dumps({"plugins": itens}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(itens)} plugin(s) em {saida}")


if __name__ == "__main__":
    main()
