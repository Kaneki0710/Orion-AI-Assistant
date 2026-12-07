"""
Efeitos sonoros do Orion (abrir, fechar, desligar), sintetizados aqui mesmo.

Nada de arquivo de áudio baixado: os sons são gerados em Python puro na primeira vez
(whoosh de ruído filtrado + acorde brilhante + grave suave + eco) e guardados em dados/sons.
"""
import array
import math
import random
import threading
import time
import wave

import config

TAXA = 32000
VERSAO_SONS = 1          # mude se o desenho dos sons mudar (gera de novo)


def _ns(seg):
    return int(seg * TAXA)


def _tom(buf, inicio, freq, dur, ganho, decai=0.35, ataque=0.008, glide=0.0, harm=(1.0, 0.35, 0.12)):
    """Nota com harmônicos, leve chorus e envelope (ataque rápido, queda exponencial)."""
    i0 = _ns(inicio)
    n = min(_ns(dur), len(buf) - i0)
    for d in (-1.7, 1.7):                                   # duas vozes levemente desafinadas = brilho "vivo"
        fase = 0.0
        for i in range(n):
            t = i / TAXA
            f = freq * (1 + glide * t / dur) + d
            fase += 2 * math.pi * f / TAXA
            env = min(1.0, t / ataque) * math.exp(-t / decai)
            v = sum(h * math.sin(fase * (k + 1)) for k, h in enumerate(harm))
            buf[i0 + i] += v * env * ganho * 0.5


def _whoosh(buf, inicio, dur, corte_de, corte_ate, ganho, pico=0.45, semente=3):
    """Ruído filtrado com o filtro abrindo/fechando (som de 'vento' rápido)."""
    rnd = random.Random(semente)
    i0 = _ns(inicio)
    n = min(_ns(dur), len(buf) - i0)
    y = 0.0
    for i in range(n):
        p = i / n
        corte = corte_de * (corte_ate / corte_de) ** p        # varredura exponencial do filtro
        a = 1 - math.exp(-2 * math.pi * corte / TAXA)
        y += a * (rnd.uniform(-1, 1) - y)
        env = (p / pico) ** 1.5 if p < pico else ((1 - p) / (1 - pico)) ** 2
        buf[i0 + i] += y * env * ganho


def _grave(buf, inicio, dur, f_de, f_ate, ganho, decai=0.25):
    i0 = _ns(inicio)
    n = min(_ns(dur), len(buf) - i0)
    fase = 0.0
    for i in range(n):
        t = i / TAXA
        f = f_de + (f_ate - f_de) * (i / n)
        fase += 2 * math.pi * f / TAXA
        env = min(1.0, t / 0.03) * math.exp(-t / decai)
        buf[i0 + i] += math.sin(fase) * env * ganho


def _eco(buf, mistura=0.28):
    """Reverb simples (dois ecos com realimentação) para dar 'espaço'."""
    saida = list(buf)
    for atraso, fb in ((0.047, 0.42), (0.067, 0.36), (0.101, 0.25)):
        d = _ns(atraso)
        linha = [0.0] * len(buf)
        for i in range(d, len(buf)):
            linha[i] = buf[i - d] + linha[i - d] * fb
        for i in range(len(buf)):
            saida[i] += linha[i] * mistura / 3
    return saida


def _desenhar(tipo):
    if tipo == "abrir":
        buf = [0.0] * _ns(1.0)
        _whoosh(buf, 0.0, 0.42, 350, 7000, 0.30)
        _grave(buf, 0.02, 0.6, 95, 135, 0.30)
        for k, (t0, f) in enumerate(((0.13, 659.25), (0.20, 987.77), (0.27, 1318.51))):
            _tom(buf, t0, f, 0.7, 0.20 - 0.04 * k, decai=0.32)
        rnd = random.Random(5)
        for _ in range(5):                                    # faíscas
            _tom(buf, 0.28 + rnd.uniform(0, 0.2), rnd.choice((2637, 3136, 3520)), 0.15, 0.035, decai=0.04,
                 harm=(1.0,))
    elif tipo == "fechar":
        buf = [0.0] * _ns(0.85)
        _whoosh(buf, 0.0, 0.38, 6000, 300, 0.24, pico=0.25, semente=7)
        for k, (t0, f) in enumerate(((0.0, 1318.51), (0.07, 987.77), (0.14, 659.25))):
            _tom(buf, t0, f, 0.55, 0.13 + 0.03 * k, decai=0.2)
        _grave(buf, 0.12, 0.45, 140, 75, 0.25, decai=0.18)
    else:                                                     # desligar: "power down" mais longo
        buf = [0.0] * _ns(1.4)
        _whoosh(buf, 0.0, 0.8, 5000, 150, 0.22, pico=0.15, semente=11)
        for k, (t0, f) in enumerate(((0.0, 987.77), (0.12, 739.99), (0.24, 493.88), (0.38, 329.63))):
            _tom(buf, t0, f, 0.9, 0.16, decai=0.3, glide=-0.08)
        _grave(buf, 0.1, 0.9, 160, 45, 0.3, decai=0.4)
    return _eco(buf)


def _arquivo(tipo):
    import jarvis
    vol = int(getattr(config, "VOLUME_SONS", 70))
    pasta = jarvis.DADOS / "sons"
    pasta.mkdir(exist_ok=True)
    arq = pasta / f"{tipo}_v{VERSAO_SONS}_{vol}.wav"
    if not arq.exists():
        amostras = _desenhar(tipo)
        pico = max(1e-6, max(abs(v) for v in amostras))
        ganho = 0.9 / pico * (vol / 100)
        n = len(amostras)
        pcm = array.array("h", (int(max(-1.0, min(1.0, v * ganho * (1 if i < n - 400 else (n - i) / 400))) * 32000)
                                for i, v in enumerate(amostras)))
        tmp = arq.with_suffix(".tmp")
        with wave.open(str(tmp), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(TAXA)
            w.writeframes(pcm.tobytes())
        tmp.replace(arq)
        for velho in pasta.glob(f"{tipo}_v*.wav"):            # apaga versões antigas (outro volume)
            if velho != arq:
                try:
                    velho.unlink()
                except OSError:
                    pass
    return arq


DURACAO = {"abrir": 0.55, "fechar": 0.45, "desligar": 1.1}    # quanto tempo o microfone ignora


def tocar(tipo, esperar=False, forcar=False):
    """Toca um efeito (se os sons estiverem ligados). esperar=True só volta quando acabar."""
    if not forcar and not getattr(config, "SONS", True):
        return
    try:
        import winsound
        import jarvis
        arq = _arquivo(tipo)
    except Exception as e:
        try:
            import jarvis
            jarvis.log(f"som {tipo}: {e!r}")
        except Exception:
            pass
        return

    def rodar():
        jarvis.FALANDO.set()                                  # o microfone não confunde o som com a sua voz
        try:
            winsound.PlaySound(str(arq), winsound.SND_FILENAME | winsound.SND_NODEFAULT)
        except Exception:
            pass
        finally:
            time.sleep(0.05)
            if not jarvis._TRAVA_VOZ.locked():                # se ele começou a falar nesse meio tempo, não libera
                jarvis.FALANDO.clear()
    if esperar:
        rodar()
    else:
        threading.Thread(target=rodar, daemon=True).start()


def preparar():
    """Gera os sons em segundo plano (para o primeiro 'abrir' não atrasar)."""
    def gerar():
        for tipo in DURACAO:
            try:
                _arquivo(tipo)
            except Exception:
                pass
    threading.Thread(target=gerar, daemon=True).start()
