"""Reconoce PCM de 16 kHz recibido por stdin, sin crear archivos de audio."""
import argparse
import json
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", required=True)
    ap.add_argument("--idioma", default="es")
    ap.add_argument("--hilos", type=int, default=4)
    ap.add_argument("--persistente", action="store_true")
    ap.add_argument("--palabra", default="")
    args = ap.parse_args()
    proto = sys.stdout
    sys.stdout = sys.stderr
    try:
        import numpy as np
        from faster_whisper import WhisperModel
        model = WhisperModel(args.modelo, device="cpu", compute_type="int8", cpu_threads=args.hilos,
                             local_files_only=True)
        while True:
            pista = args.palabra
            if args.persistente:
                cabecera = sys.stdin.buffer.read(4)
                if not cabecera:
                    break
                tamaño = int.from_bytes(cabecera, "little")
                con_pista = tamaño & (1 << 31)
                tamaño &= (1 << 31) - 1
                if len(cabecera) != 4 or not 0 < tamaño <= 4_000_000 or tamaño % 2:
                    raise ValueError("Tamaño PCM inválido")
                if con_pista:
                    largo = int.from_bytes(sys.stdin.buffer.read(1), "little")
                    if not 0 < largo <= 160:
                        raise ValueError("Palabra de activación inválida")
                    pista = sys.stdin.buffer.read(largo).decode("utf-8")
                pcm = sys.stdin.buffer.read(tamaño)
                if len(pcm) != tamaño:
                    raise ValueError("PCM incompleto")
            else:
                pcm = sys.stdin.buffer.read()
            audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
            segmentos, _ = model.transcribe(audio, language=args.idioma, beam_size=1,
                                           vad_filter=False, condition_on_previous_text=False,
                                           hotwords=pista or None)
            texto = " ".join(s.text.strip() for s in segmentos).strip()
            print(json.dumps({"texto": texto}), file=proto, flush=True)
            if not args.persistente:
                break
        return 0
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}), file=proto, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
