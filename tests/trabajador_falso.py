"""Trabajador de voz FALSO: habla el mismo protocolo que rem/trabajador_tts.py pero fabrica un pitido.
Modos (--modo): ok | aviso | carga_mala | muere | error_generar | lento. Anota los textos en $FAKE_TTS_LOG."""
import json
import math
import os
import struct
import sys
import tempfile
import time
import wave


def main():
    modo = sys.argv[sys.argv.index("--modo") + 1] if "--modo" in sys.argv else "ok"
    out = sys.stdout

    def enviar(o):
        out.write(json.dumps(o) + "\n")
        out.flush()
    if modo == "carga_mala":
        enviar({"tipo": "error", "error": "no puedo cargar el modelo"})
        return 1
    enviar({"tipo": "listo", "dispositivo": "cpu" if modo == "aviso" else "cuda",
            "aviso": "No hay GPU con CUDA disponible; uso la CPU (más lento)." if modo == "aviso" else "", "sr": 16000})
    retardo = float(os.environ.get("FAKE_TTS_RETARDO", "0"))
    for linea in sys.stdin:
        pet = json.loads(linea)
        if pet.get("cmd") == "salir":
            return 0
        if os.environ.get("FAKE_TTS_LOG"):
            with open(os.environ["FAKE_TTS_LOG"], "a", encoding="utf-8") as f:
                f.write(pet["texto"] + "\n")
        if modo == "muere":
            return 3
        if modo == "lento":
            time.sleep(5)
        if modo == "error_generar" and "falla" in pet["texto"]:
            enviar({"tipo": "error", "id": pet["id"], "error": "RuntimeError: sin memoria"})
            continue
        time.sleep(retardo)
        fd, ruta = tempfile.mkstemp(prefix="rem_tts_falso_", suffix=".wav")
        os.close(fd)
        with wave.open(ruta, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"".join(struct.pack("<h", int(12000 * math.sin(i / 8)) if 1600 < i < 3200 else 0)
                                   for i in range(4800)))
        enviar({"tipo": "audio", "id": pet["id"], "ruta": ruta, "duracion_s": 0.3, "generar_s": 0.05})


if __name__ == "__main__":
    sys.exit(main())
