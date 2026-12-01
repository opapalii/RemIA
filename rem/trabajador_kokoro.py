"""Trabajador Kokoro para CPU: mismo protocolo JSON por líneas que Chatterbox."""
import json
import argparse
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave


def normalizar_texto(texto, num2words):
    """Prepara exclusivamente el texto hablado en español."""
    texto = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', texto)
    texto = re.sub(r'https?://\S+|www\.\S+',
                   lambda m: ' ' + (re.search(r'[.,!?;:]+$', m.group()) or [''])[0], texto)
    texto = re.sub(r'```.*?```|`[^`]*`', ' ', texto, flags=re.S)
    texto = re.sub(r'\*\*([^*]+)\*\*', r'\1', texto)
    texto = re.sub(r'\*[^*\n]+\*', ' ', texto)
    texto = re.sub(r'(?::|;|=|8)[-^\']?[)(DPp/\\]', ' ', texto)
    def apocopar(palabras):
        return re.sub(r'veintiun$', 'veintiún', re.sub(r'uno$', 'un', palabras))
    def numero(m):
        prefijo, entero, decimal, sufijo, porcentaje = m.groups()
        moneda = (prefijo or sufijo or '').strip()
        palabras = num2words(int(entero.replace('.', '')), lang='es')
        if moneda:
            palabras = apocopar(palabras)
            unidad = 'euro' if moneda == '€' else 'dólar'
            palabras += ' ' + unidad + ('' if palabras == 'un' else ('es' if moneda == '$' else 's'))
            if decimal and len(decimal) <= 2:
                centimos = int(decimal.ljust(2, '0'))
                if centimos:
                    palabras += ' con ' + apocopar(num2words(centimos, lang='es'))
                    palabras += ' céntimo' if centimos == 1 else ' céntimos'
            elif decimal:
                palabras += ' coma ' + ' '.join(num2words(int(d), lang='es') for d in decimal)
        elif decimal:
            palabras += ' coma ' + ' '.join(num2words(int(d), lang='es') for d in decimal)
        if porcentaje:
            palabras += ' por ciento'
        return palabras
    texto = re.sub(r'(?<!\w)([€$]\s*)?(\d+(?:\.\d{3})*)(?:,(\d+))?(?:\s*([€$]))?(?:\s*(%))?', numero, texto)
    texto = ''.join(c if c.isalnum() or c.isspace() or c in '.,;:¿?¡!' else ' ' for c in texto)
    return re.sub(r'\s+([.,;:!?])', r'\1', ' '.join(texto.split()))


def aplicar_pitch(ruta, semitonos, ejecutable):
    """Cambia el tono conservando duración y formantes mediante Rubber Band."""
    if semitonos == 0:
        return
    with wave.open(ruta, "rb") as original:
        formato = (original.getnchannels(), original.getsampwidth(), original.getframerate(), original.getnframes())
    fd, procesada = tempfile.mkstemp(prefix="rem_pitch_", suffix=".wav")
    os.close(fd)
    try:
        subprocess.run([ejecutable, "--fine", "--formant", "--quiet", "--pitch", str(semitonos), ruta, procesada],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        with wave.open(procesada, "rb") as resultado:
            if (resultado.getnchannels(), resultado.getsampwidth(), resultado.getframerate(), resultado.getnframes()) != formato:
                raise ValueError("El audio procesado tiene un formato o duración inesperados")
        os.replace(procesada, ruta)
    finally:
        if os.path.exists(procesada):
            os.unlink(procesada)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rubberband", default="rubberband")
    args = ap.parse_args(argv)
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    proto = sys.stdout
    sys.stdout = sys.stderr

    def enviar(obj):
        proto.write(json.dumps(obj, ensure_ascii=False) + "\n")
        proto.flush()

    try:
        import numpy as np
        import torch
        from kokoro import KPipeline
        from num2words import num2words
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        motor = KPipeline(lang_code="e", repo_id="hexgrad/Kokoro-82M", device="cpu")
        motor.load_voice("ef_dora")
    except Exception as e:  # noqa: BLE001
        enviar({"tipo": "error", "error": f"No puedo cargar Kokoro: {type(e).__name__}: {e}"})
        return 1
    enviar({"tipo": "listo", "dispositivo": "cpu", "aviso": "", "sr": 24000})
    for linea in sys.stdin:
        try:
            pet = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(pet, dict):
            continue
        if pet.get("cmd") == "salir":
            break
        ident = pet.get("id")
        ruta = None
        try:
            t0 = time.perf_counter()
            pitch, velocidad = float(pet.get("pitch", 0)), float(pet.get("velocidad", 1))
            if not (math.isfinite(pitch) and -12 <= pitch <= 12 and math.isfinite(velocidad) and 0.5 <= velocidad <= 2):
                raise ValueError("Pitch fuera de -12 a 12 o velocidad fuera de 0,5 a 2")
            pausa_ms = pet.get("pausa_ms", 0)
            if type(pausa_ms) is not int or not 0 <= pausa_ms <= 150:
                raise ValueError("Pausa fuera de 0 a 150 ms")
            texto = normalizar_texto(str(pet["texto"])[:300], num2words)
            partes = [resultado.audio.numpy() for resultado in motor(texto, voice="ef_dora", speed=velocidad)
                      if resultado.audio is not None]
            if not partes:
                raise ValueError("Kokoro no ha generado audio")
            audio = np.concatenate(partes)
            if pausa_ms:
                audio = np.pad(audio, (0, pausa_ms * 24))
            if not np.isfinite(audio).all():
                raise ValueError("Kokoro ha generado audio no finito")
            fd, ruta = tempfile.mkstemp(prefix="rem_tts_", suffix=".wav")
            os.close(fd)
            with wave.open(ruta, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
            aplicar_pitch(ruta, pitch, args.rubberband)
            enviar({"tipo": "audio", "id": ident, "ruta": ruta, "duracion_s": len(audio) / 24000,
                    "generar_s": time.perf_counter() - t0})
        except Exception as e:  # noqa: BLE001
            if ruta:
                try:
                    os.unlink(ruta)
                except OSError:
                    pass
            enviar({"tipo": "error", "id": ident, "error": f"{type(e).__name__}: {e}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
