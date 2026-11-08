"""Prueba la CALIDAD de la conversación de Rem con el modelo REAL de Ollama. No abre nada de verdad.

Uso:   python evaluar_conversacion.py                  (modelo de datos/config.json)
       python evaluar_conversacion.py --modelo huihui_ai/qwen3.5-abliterated:2b
Pasa 15 frases típicas por el mismo camino que el chat (personalidad, intenciones, estilo y herramientas
simuladas) y escribe evaluacion_resultados.txt con cada respuesta, los tiempos y los problemas detectados.
Sirve para comparar modelos: ejecútalo con cada uno y compara los avisos.
"""
import argparse
import copy
import random
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from rem import config as cfgmod
from rem.acciones import RegistroAcciones
from rem.arquitectura import crear_proveedor
from rem.cerebro import Cerebro
from rem.estilo import _EMOJI, _RE_ACCION, _RE_FEM, _RE_MARCA
from rem.herramientas import Registro
from rem.ollama import Cliente, OllamaError
from rem.perfil import Perfil
from tests.falsos import AppFalsa, PlataformaFalsa, app_instalada

FRASES = ["hola", "¿qué tal estás?", "me aburro", "abre discord", "¿puedes hablar?", "¿qué te parece Cyberpunk 2077?",
          "hoy he tenido un mal día", "cuéntame un chiste", "tengo un error en python: NameError", "¿cómo me llamo?",
          "gracias", "ya", "¿quién eres?", "dime algo bonito", "buenas noches"]
_GENERICA = re.compile(r"¿(?:en qué|cómo) (?:te )?puedo ayudar", re.I)
_TECNICA = re.compile(r"/habla|--\w|\.json|\bconfig\b|\bpython\b|/home/", re.I)


def evaluar(cfg, cliente, frases=FRASES, nombre="Jan", proveedor=None):
    """Devuelve una lista de dicts: entrada, salida, segundos, tono, error."""
    with tempfile.TemporaryDirectory() as tmp:
        plat = PlataformaFalsa(instaladas=[app_instalada("Discord", ["/falso/discord"], ["discord"])])
        registro = Registro(cfg, plat, RegistroAcciones(Path(tmp) / "a.log", activo=False), datos_dir=tmp)
        perfil = Perfil(Path(tmp) / "perfil.json")
        perfil.guardar_nombre(nombre)
        cerebro = Cerebro(cfg, cliente, registro, perfil, azar=random.Random(1), app=AppFalsa("apagada"),
                          proveedor=proveedor)
        res = []
        for f in frases:
            t0 = time.perf_counter()
            try:
                r = cerebro.responder(f, confirmar=lambda t: True)
                res.append({"entrada": f, "salida": r["texto"], "segundos": time.perf_counter() - t0,
                            "tono": r["tono"], "error": None})
            except OllamaError as e:
                res.append({"entrada": f, "salida": "", "segundos": time.perf_counter() - t0, "tono": "", "error": str(e)})
                break
        return res


def problemas(res):
    avisos = []
    for r in res:
        t, e = r["salida"], r["entrada"]
        if r["error"]:
            avisos.append(f"«{e}»: error del modelo: {r['error']}")
            continue
        if len(re.findall(r"[.!?…]+(?:\s|$)", t)) > 3 or len(t) > 280:
            avisos.append(f"«{e}»: respuesta larga ({len(t)} caracteres)")
        if _TECNICA.search(t) and not _TECNICA.search(e) and "python" not in e.lower():
            avisos.append(f"«{e}»: habla de cosas técnicas sin que se lo pidan")
        if _RE_FEM.search(t):
            avisos.append(f"«{e}»: se habla en masculino")
        if _GENERICA.search(t):
            avisos.append(f"«{e}»: pregunta genérica de asistente")
        if not t:
            avisos.append(f"«{e}»: respuesta vacía")
    ok = [r["salida"] for r in res if r["salida"]]
    if ok and not any(_RE_MARCA.search(t) or _EMOJI.search(t) or _RE_ACCION.search(t) for t in ok):
        avisos.append("ninguna respuesta tiene toque gatuno (nya, miau, emojis o acciones)")
    aperturas = [" ".join(re.sub(r"[^\w\s]", "", t.lower()).split()[:2]) for t in ok]
    for a in sorted({a for a in aperturas if a}):
        if aperturas.count(a) >= 3:
            avisos.append(f"{aperturas.count(a)} respuestas empiezan igual: «{a}…»")
    return avisos


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default="")
    args = ap.parse_args(argv)
    cfg, _ = cfgmod.cargar()
    cfg = copy.deepcopy(cfg)
    if args.modelo:
        cfg["ollama"]["modelo"] = args.modelo
    cliente, proveedor = crear_proveedor(cfg)
    try:
        real = cliente.nombre_real(cfg["ollama"]["modelo"])
    except OllamaError as e:
        print(e)
        return 1
    if real is None:
        print(f"El modelo {cfg['ollama']['modelo']} no está descargado (ollama pull ...).")
        return 1
    cfg["ollama"]["modelo"] = real
    print(f"Probando {real} con {len(FRASES)} frases (puede tardar unos minutos)...")
    res = evaluar(cfg, cliente, proveedor=proveedor)
    avisos = problemas(res)
    lineas = [f"Evaluación de Rem · {datetime.now():%Y-%m-%d %H:%M} · modelo {real}", ""]
    for r in res:
        lineas += [f"Tú:  {r['entrada']}", f"Rem: {r['salida'] or '(sin respuesta)'}",
                   f"     [{r['segundos']:.1f} s · tono {r['tono']}]", ""]
    lineas += ["PROBLEMAS DETECTADOS:"] + ([f"  - {a}" for a in avisos] or ["  ninguno"])
    texto = "\n".join(lineas)
    Path("evaluacion_resultados.txt").write_text(texto, encoding="utf-8")
    print(texto)
    print("\n(guardado en evaluacion_resultados.txt)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
