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
import sys
import tempfile
import time
import wave

LIMITE_DEMO = 300   # la demo oficial recorta el texto a 300 caracteres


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
        sys.path.insert(0, os.path.expanduser(args.codigo))
        from chatterbox.src.chatterbox.tts import ChatterboxTTS
    except Exception as e:  # noqa: BLE001
        enviar({"tipo": "error", "error": f"No puedo importar Chatterbox: {type(e).__name__}: {e}"})
        return 1
    motor, dispositivo, aviso = None, "", ""
    for d in (["cuda", "cpu"] if args.dispositivo == "auto" else [args.dispositivo]):
        if d == "cuda" and not torch.cuda.is_available():
            aviso = "No hay GPU con CUDA disponible; uso la CPU (más lento)."
            continue
        try:
            motor, dispositivo = ChatterboxTTS.from_pretrained(d), d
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
    for linea in sys.stdin:
        try:
            pet = json.loads(linea)
        except ValueError:
            continue
        if pet.get("cmd") == "salir":
            break
        idp = pet.get("id")
        try:
            kw = dict(exaggeration=float(pet.get("exageracion", 0.5)), temperature=float(pet.get("temperatura", 0.8)),
                      cfg_weight=float(pet.get("cfg_weight", 0.5)), language_id="es")
            if args.referencia:
                kw["audio_prompt_path"] = os.path.expanduser(args.referencia)
            t0 = time.perf_counter()
            wav = motor.generate(str(pet["texto"])[:LIMITE_DEMO], **kw)
            x = wav.squeeze(0).cpu().numpy()
            fd, ruta = tempfile.mkstemp(prefix="rem_tts_", suffix=".wav")
            os.close(fd)
            with wave.open(ruta, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(int(motor.sr))
                w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
            enviar({"tipo": "audio", "id": idp, "ruta": ruta, "duracion_s": len(x) / float(motor.sr),
                    "generar_s": time.perf_counter() - t0})
        except Exception as e:  # noqa: BLE001
            enviar({"tipo": "error", "id": idp, "error": f"{type(e).__name__}: {e}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
