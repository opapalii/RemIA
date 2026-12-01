"""Proceso auxiliar de la voz de Rem. Se ejecuta con el Python del ENTORNO DE CHATTERBOX, no con el de Rem.

Habla con Rem por líneas JSON (stdin/stdout):
  Rem -> aquí: {"id": 1, "texto": "...", "exageracion": 0.5, "temperatura": 0.8, "cfg_weight": 0.5}
               {"cmd": "salir"}
  aquí -> Rem: {"tipo": "listo", "dispositivo": "cuda", "aviso": "", "sr": 24000}
               {"tipo": "audio", "id": 1, "ruta": "/tmp/rem_tts_x.wav", "duracion_s": 2.3, "generar_s": 1.1}
               {"tipo": "error", "id": 1, "error": "..."}
Usa el código de la demo OFICIAL ES-ES (la instalación normal de chatterbox-tts no trae el español de España).
"""
import argparse
import gc
import json
import os
import shutil
import sys
import tempfile
import time
import wave
from pathlib import Path

LIMITE_DEMO = 300   # la demo oficial recorta el texto a 300 caracteres
REPO_ES_ES = "ResembleAI/Chatterbox-Multilingual-es-es"
T3_ES_ES = "t3_es_es.safetensors"
S3GEN_ES_ES = "s3gen_v3.pt"
TOKENIZADOR = "grapheme_mtl_merged_expanded_v1.json"


def cargar_modelo_es_es(modulo_tts, dispositivo, hf_hub_download, snapshot_download):
    """Carga los pesos comunes y los dos pesos específicos de la demo ES-ES."""
    base_dir = Path(snapshot_download(
        repo_id="ResembleAI/chatterbox",
        repo_type="model",
        revision="main",
        allow_patterns=["ve.pt", TOKENIZADOR, "conds.pt"],
        token=os.getenv("HF_TOKEN"),
    ))
    for nombre in (T3_ES_ES, S3GEN_ES_ES):
        origen = Path(hf_hub_download(
            repo_id=REPO_ES_ES,
            filename=nombre,
            repo_type="model",
            token=os.getenv("HF_TOKEN"),
        ))
        destino = base_dir / nombre
        if not destino.exists():
            try:
                os.symlink(origen, destino)
            except OSError:
                shutil.copy(origen, destino)
    return modulo_tts.ChatterboxTTS.from_local(
        base_dir,
        dispositivo,
        t3_filename=T3_ES_ES,
        s3gen_filename=S3GEN_ES_ES,
    )


def generar_con_referencia(motor, texto, opciones, referencia, referencia_preparada):
    """Reutiliza los condicionantes si el archivo de referencia no ha cambiado."""
    firma = None
    if referencia:
        ruta = os.path.expanduser(referencia)
        info = os.stat(ruta)
        firma = (ruta, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if firma != referencia_preparada:
            opciones["audio_prompt_path"] = ruta
    return motor.generate(texto, **opciones), firma


def main(argv=None):
    proto = sys.stdout
    sys.stdout = sys.stderr   # lo que impriman las librerías no ensucia el protocolo

    def enviar(obj):
        proto.write(json.dumps(obj, ensure_ascii=False) + "\n")
        proto.flush()

    ap = argparse.ArgumentParser()
    ap.add_argument("--codigo", required=True)
    ap.add_argument("--dispositivo", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--referencia", default="")
    args, _ = ap.parse_known_args(argv)
    try:
        import numpy as np
        import torch
        from huggingface_hub import hf_hub_download, snapshot_download
        sys.path.insert(0, os.path.expanduser(args.codigo))
        from chatterbox.src.chatterbox import tts as modulo_tts
        if not hasattr(modulo_tts, "ChatterboxTTS"):
            raise ImportError("El código indicado no contiene el cargador TTS de la demo ES-ES.")
    except Exception as e:  # noqa: BLE001
        enviar({"tipo": "error", "error": f"No puedo importar Chatterbox: {type(e).__name__}: {e}"})
        return 1
    motor, dispositivo, aviso = None, "", ""
    for d in (["cuda", "cpu"] if args.dispositivo == "auto" else [args.dispositivo]):
        if d == "cuda" and not torch.cuda.is_available():
            aviso = "No hay GPU con CUDA disponible; uso la CPU (más lento)."
            continue
        try:
            motor, dispositivo = cargar_modelo_es_es(
                modulo_tts, d, hf_hub_download, snapshot_download
            ), d
            break
        except Exception as e:  # noqa: BLE001
            if d == "cuda" and args.dispositivo == "auto":
                aviso = f"La GPU no ha podido con el modelo ({type(e).__name__}); uso la CPU (más lento)."
                gc.collect()
                torch.cuda.empty_cache()
                continue
            enviar({"tipo": "error", "error": f"No puedo cargar el modelo en {d}: {type(e).__name__}: {e}"})
            return 1
    if motor is None:
        enviar({"tipo": "error", "error": "No he podido cargar el modelo en ningún dispositivo."})
        return 1
    enviar({"tipo": "listo", "dispositivo": dispositivo, "aviso": aviso, "sr": int(motor.sr)})
    referencia_preparada = None
    for linea in sys.stdin:
        try:
            pet = json.loads(linea)
        except ValueError:
            continue
        if pet.get("cmd") == "salir":
            break
        idp = pet.get("id")
        ruta = None
        try:
            pausa_ms = pet.get("pausa_ms", 0)
            if type(pausa_ms) is not int or not 0 <= pausa_ms <= 150:
                raise ValueError("Pausa fuera de 0 a 150 ms")
            kw = dict(exaggeration=float(pet.get("exageracion", 0.7)), temperature=float(pet.get("temperatura", 0.7)),
                      cfg_weight=float(pet.get("cfg_weight", 0.5)), language_id="es")
            t0 = time.perf_counter()
            wav, referencia_preparada = generar_con_referencia(
                motor, str(pet["texto"])[:LIMITE_DEMO], kw, args.referencia, referencia_preparada)
            x = wav.squeeze(0).cpu().numpy()
            fd, ruta = tempfile.mkstemp(prefix="rem_tts_", suffix=".wav")
            os.close(fd)
            tasa = int(motor.sr)
            pausa = tasa * pausa_ms // 1000
            with wave.open(ruta, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(tasa)
                w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes() + bytes(pausa * 2))
            enviar({"tipo": "audio", "id": idp, "ruta": ruta, "duracion_s": (len(x) + pausa) / tasa,
                    "generar_s": time.perf_counter() - t0})
        except Exception as e:  # noqa: BLE001
            referencia_preparada = None
            if ruta:
                try:
                    os.unlink(ruta)
                except OSError:
                    pass
            enviar({"tipo": "error", "id": idp, "error": f"{type(e).__name__}: {e}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
