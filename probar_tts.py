#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
probar_tts.py - Fase D (solo MEDICIÓN): ¿cómo va Chatterbox ES-ES en TU PC?

Usa exactamente el código de la demo oficial de ResembleAI (el Space
"Chatterbox-Multilingual-TTS-es-es"), que es el que sabe cargar el ajuste ES-ES.
Se ejecuta con el Python del entorno de Chatterbox (no con el de Rem):

    ~/entornos/chatterbox/bin/python probar_tts.py --codigo ~/chatterbox-es

Opciones:  --dispositivo cuda|cpu|ambos (por defecto ambos)
           --referencia voz.wav   (opcional: una grabación TUYA o autorizada para fijar la voz)
Crea 'tts_resultados.txt' y los audios de prueba en datos/tts_pruebas/ para que los escuches.
No guarda nada más ni usa servicios externos (solo descarga los modelos la primera vez).
"""
import argparse
import array
import gc
import os
import shutil
import subprocess
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
SALIDA = RAIZ / "tts_resultados.txt"
CARPETA_WAV = RAIZ / "datos" / "tts_pruebas"

FRASES = [
    ("corta", "Hola, ya estoy aquí."),
    ("media", "He abierto Discord, pero no hace falta que me des las gracias, nya."),
    ("larga", "Mañana hará sol en Madrid, así que no te olvides de salir a dar un paseo un rato."),
    ("expresiva", "¿Otra vez me pides lo mismo? Hmph... está bien, lo hago, pero solo porque me lo pides tú."),
    ("corta_2", "Hola, ya estoy aquí."),   # repetida: ya sin el calentamiento de la primera vez
]
LIMITE_DEMO = 300  # la demo oficial corta el texto en 300 caracteres
MODELO_ES_ES = "ResembleAI/Chatterbox-Multilingual-es-es"
MODELO_BASE = "ResembleAI/chatterbox"
T3_ES_ES = "t3_es_es.safetensors"
S3GEN_ES_ES = "s3gen_v3.pt"
TOKENIZADOR = "grapheme_mtl_merged_expanded_v1.json"


def ram_mib():
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for linea in f:
                if linea.startswith("VmRSS:"):
                    return int(linea.split()[1]) // 1024
    except OSError:
        pass
    return None


def vram_usada_mib():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10)
        return int(r.stdout.strip().splitlines()[0])
    except Exception:  # noqa: BLE001
        return None


def guardar_wav(ruta, muestras, sr):
    """Guarda muestras en coma flotante (-1..1; lista o array) como WAV de 16 bits."""
    if hasattr(muestras, "tolist"):
        muestras = muestras.tolist()
    pcm = array.array("h", (max(-32768, min(32767, int(x * 32767))) for x in muestras))
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def medir(generar, frases, sr, carpeta, etiqueta):
    """Genera cada frase y mide. 'generar(texto)' devuelve las muestras del audio."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    res = []
    for nombre, texto in frases:
        fila = {"nombre": nombre, "texto": texto}
        t0 = time.perf_counter()
        try:
            muestras = generar(texto)
            fila["gen_s"] = time.perf_counter() - t0
            fila["audio_s"] = len(muestras) / sr
            fila["rtf"] = fila["gen_s"] / fila["audio_s"] if fila["audio_s"] else None
            fila["wav"] = str(carpeta / f"{etiqueta}_{nombre}.wav")
            guardar_wav(fila["wav"], muestras, sr)
        except Exception as e:  # noqa: BLE001 - p. ej. sin memoria en la GPU
            fila["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        res.append(fila)
        print(f"  {etiqueta}/{nombre}: " + (fila["error"] if "error" in fila else
              f"{fila['gen_s']:.1f} s para {fila['audio_s']:.1f} s de audio"), flush=True)
    return res


def lineas_resumen(etiqueta, info, filas):
    l = [f"== {etiqueta} ==", *[f"  {k}: {v}" for k, v in info.items()]]
    for f in filas:
        if "error" in f:
            l.append(f"  [{f['nombre']}] ERROR {f['error']}")
        else:
            l.append(f"  [{f['nombre']}] {f['gen_s']:.1f} s generando · {f['audio_s']:.1f} s de audio · "
                     f"x{f['rtf']:.2f} del tiempo real · {f['wav']}")
    return l


def cargar_motor(dispositivo, carpeta_codigo):
    sys.path.insert(0, str(Path(carpeta_codigo).expanduser()))
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    from huggingface_hub import hf_hub_download, snapshot_download

    base_dir = Path(snapshot_download(
        repo_id=MODELO_BASE,
        repo_type="model",
        revision="main",
        allow_patterns=["ve.pt", TOKENIZADOR, "conds.pt"],
    ))
    for nombre in (T3_ES_ES, S3GEN_ES_ES):
        origen = hf_hub_download(repo_id=MODELO_ES_ES, filename=nombre, repo_type="model")
        destino = base_dir / ("s3gen.pt" if nombre == S3GEN_ES_ES else nombre)
        if not destino.exists():
            try:
                os.symlink(origen, destino)
            except OSError:
                try:
                    os.link(origen, destino)
                except OSError:
                    shutil.copy2(origen, destino)
    return ChatterboxMultilingualTTS.from_local(base_dir, dispositivo, t3_model=T3_ES_ES)


def generador(motor, referencia):
    def generar(texto):
        kw = dict(exaggeration=0.5, temperature=0.8, cfg_weight=0.5, language_id="es")
        if referencia:
            kw["audio_prompt_path"] = referencia
        wav = motor.generate(texto[:LIMITE_DEMO], **kw)
        return wav.squeeze(0).cpu().numpy()
    return generar


def probar(dispositivo, args, torch):
    info = {"dispositivo": dispositivo, "RAM del proceso antes (MiB)": ram_mib(),
            "VRAM usada antes (MiB)": vram_usada_mib()}
    t0 = time.perf_counter()
    try:
        motor = cargar_motor(dispositivo, args.codigo)
    except Exception as e:  # noqa: BLE001
        info["carga"] = f"FALLÓ: {type(e).__name__}: {str(e)[:300]}"
        return info, []
    info["carga (s)"] = f"{time.perf_counter() - t0:.1f}"
    info["RAM del proceso tras cargar (MiB)"] = ram_mib()
    info["VRAM usada tras cargar (MiB)"] = vram_usada_mib()
    filas = medir(generador(motor, args.referencia), FRASES, motor.sr, CARPETA_WAV, dispositivo)
    info["RAM pico aprox. (MiB)"] = ram_mib()
    info["VRAM usada al acabar (MiB)"] = vram_usada_mib()
    if dispositivo == "cuda":
        info["VRAM máx. de PyTorch (MiB)"] = int(torch.cuda.max_memory_allocated() / 2 ** 20)
    del motor
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return info, filas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codigo", default="~/chatterbox-es")
    ap.add_argument("--dispositivo", choices=["cuda", "cpu", "ambos"], default="ambos")
    ap.add_argument("--referencia", default=None)
    args = ap.parse_args()
    import torch
    cab = [f"MEDICIÓN DE CHATTERBOX ES-ES - {datetime.now():%Y-%m-%d %H:%M}",
           f"Python {sys.version.split()[0]} · torch {torch.__version__} · CUDA disponible: "
           f"{torch.cuda.is_available()}" + (f" ({torch.cuda.get_device_name(0)})" if torch.cuda.is_available() else ""),
           f"Hilos de CPU para torch: {torch.get_num_threads()} · referencia de voz: {args.referencia or 'ninguna'}",
           "Nota: Chatterbox no hace streaming; 'tiempo hasta el primer audio' = lo que tarda la frase entera.", ""]
    cuerpo = []
    for d in (["cuda", "cpu"] if args.dispositivo == "ambos" else [args.dispositivo]):
        if d == "cuda" and not torch.cuda.is_available():
            cuerpo += ["== cuda ==", "  no disponible en este entorno (PyTorch no ve la GPU)", ""]
            continue
        print(f"\nProbando en {d}...", flush=True)
        info, filas = probar(d, args, torch)
        cuerpo += lineas_resumen(d, info, filas) + [""]
    SALIDA.write_text("\n".join(cab + cuerpo), encoding="utf-8")
    print(f"\nListo. Resultados: {SALIDA}\nAudios para escuchar: {CARPETA_WAV}")


if __name__ == "__main__":
    main()
