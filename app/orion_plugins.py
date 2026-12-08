"""Plugins do Orion: pastas dentro de plugins/, cada uma com um plugin.json.

plugin.json:
  id, nome, descricao, versao, autor
  temas_barra: [ {nome, estilo (mac|win11|win10|classico), cores e opções da barra...} ]   (opcional, só dados)
  python: "main.py"   (opcional) — módulo com FUNCOES, FERRAMENTAS, GRUPOS e SIMPLES, igual aos recursos do Orion.
                       Roda com o mesmo acesso do Orion: só instale plugins em que você confia.
Quais estão ligados fica em dados/plugins.json (por padrão todos ligados, menos os que têm código Python)."""
import importlib.util
import json
import traceback

import orion_caminhos as CAMINHOS

PASTA = CAMINHOS.RAIZ / "plugins"
ARQ = CAMINHOS.DADOS / "plugins.json"
LOG = CAMINHOS.DADOS / "plugins_erros.log"


def listar():
    """Todos os plugins instalados (com a pasta em "_pasta"), em ordem de nome."""
    achados = []
    if not PASTA.exists():
        return achados
    for arq in sorted(PASTA.glob("*/plugin.json")):
        try:
            p = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(p, dict):
            continue
        p.setdefault("id", arq.parent.name)
        p.setdefault("nome", p["id"])
        p["_pasta"] = arq.parent
        achados.append(p)
    return sorted(achados, key=lambda p: str(p["nome"]).lower())


def _estado():
    try:
        d = json.loads(ARQ.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ativo(p):
    # código Python só roda se você ligar de propósito
    return bool(_estado().get(p["id"], not p.get("python")))


def definir(id_plugin, ligado):
    d = _estado()
    d[id_plugin] = bool(ligado)
    CAMINHOS.DADOS.mkdir(exist_ok=True)
    ARQ.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def temas_barra():
    """Temas da barra de todos os plugins ligados: [(plugin, tema)]."""
    return [(p, t) for p in listar() if ativo(p) for t in p.get("temas_barra", []) if isinstance(t, dict) and t.get("nome")]


def aplicar_tema_barra(tema):
    """Aplica o estilo do tema (predefinição) e depois as cores/opções dele."""
    import orion_barra as BARRA
    estilo = tema.get("estilo")
    if estilo in BARRA.PRESETS:
        BARRA.aplicar_preset(estilo)
    valores = {k: v for k, v in tema.items() if k in BARRA.PADRAO and k != "estilo"}
    if valores:
        BARRA.salvar(**valores)
    return f"Tema {tema['nome']} aplicado na barra."


def carregar_python(funcoes, ferramentas, grupos, simples):
    """Junta as ferramentas de voz dos plugins Python ligados (um plugin com erro é pulado e anotado no log)."""
    for p in listar():
        arq = p.get("python")
        if not arq or not ativo(p):
            continue
        caminho = (p["_pasta"] / arq).resolve()
        if p["_pasta"].resolve() not in caminho.parents or not caminho.is_file():
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"orion_plugin_{p['id']}", caminho)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            funcoes.update(getattr(mod, "FUNCOES", {}))
            ferramentas.extend(getattr(mod, "FERRAMENTAS", []))
            grupos.update(getattr(mod, "GRUPOS", {}))
            simples |= set(getattr(mod, "SIMPLES", set()))
        except Exception:
            try:
                with LOG.open("a", encoding="utf-8") as f:
                    f.write(f"--- {p['id']}\n{traceback.format_exc()}\n")
            except OSError:
                pass
