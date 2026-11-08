"""Reconocimiento de voz con whisper.cpp (el programa whisper-cli, todo en tu PC)."""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from ..texto import sin_acentos
from . import ErrorVoz

NOMBRES_EXE = ("whisper-cli", "whisper-cpp", "whisper.cpp")
MODELOS_PREFERIDOS = ("ggml-small.bin", "ggml-small-q5_1.bin", "ggml-small-q8_0.bin",
                      "ggml-medium.bin", "ggml-medium-q5_0.bin", "ggml-base.bin",
                      "ggml-base-q5_1.bin", "ggml-large-v3-turbo.bin",
                      "ggml-large-v3-turbo-q5_0.bin", "ggml-tiny.bin")
_RUIDO = re.compile(r"\[[^\]]*\]|\([^)]*\)|♪+|\*[^*]*\*")
_ALUCINACIONES = ("subtitulos", "amara.org", "gracias por ver", "suscribete", "subtitulado por",
                  "traduccion por", "no olvides suscribirte")


def limpiar_transcripcion(texto):
    """Quita etiquetas como [BLANK_AUDIO] y las frases que whisper se inventa con silencio."""
    t = " ".join(_RUIDO.sub(" ", texto or "").split())
    if len(t) < 90 and any(a in sin_acentos(t) for a in _ALUCINACIONES):
        return ""
    return t


class ReconocedorWhisper:
    def __init__(self, comando_base, modelo, idioma="es", hilos=0, gpu=False, timeout_s=60):
        self.comando_base = list(comando_base)
        self.modelo = str(modelo)
        self.idioma = idioma
        self.hilos = hilos or max(1, min(8, (os.cpu_count() or 4) // 2))
        self.gpu = gpu
        self.timeout_s = timeout_s

    def comando(self, ruta_wav):
        cmd = self.comando_base + ["-m", self.modelo, "-f", str(ruta_wav), "-l", self.idioma,
                                   "-nt", "-np", "-t", str(self.hilos)]
        return cmd if self.gpu else cmd + ["-ng"]

    def transcribir(self, ruta_wav, cancelacion=None):
        if not Path(self.modelo).is_file():
            raise ErrorVoz(f"No encuentro el modelo de whisper: {self.modelo}")
        kw = {}
        if sys.platform.startswith("win"):
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            p = subprocess.Popen(self.comando(ruta_wav), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
        except OSError as e:
            raise ErrorVoz(f"No he podido ejecutar whisper: {e}") from e
        limite = time.monotonic() + self.timeout_s
        while True:
            try:
                salida, error = p.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                if cancelacion is not None and cancelacion.cancelada:
                    p.kill()
                    p.communicate()
                    return ""
                if time.monotonic() > limite:
                    p.kill()
                    p.communicate()
                    raise ErrorVoz(f"whisper tardó más de {self.timeout_s} s y lo he cortado.")
        if p.returncode != 0:
            detalle = error.decode("utf-8", "replace").strip()[-300:]
            raise ErrorVoz(f"whisper falló (código {p.returncode}). {detalle}")
        return limpiar_transcripcion(salida.decode("utf-8", "replace"))

    @classmethod
    def detectar(cls, cfg_whisper, raiz, idioma="es", which=shutil.which):
        """Devuelve (ReconocedorWhisper | None, notas) buscando el programa y el modelo."""
        raiz, notas = Path(raiz), []
        exe = None
        manual = str(cfg_whisper.get("ejecutable", "") or "").strip()
        if manual:
            manual = os.path.expanduser(manual)
            exe = manual if os.path.isfile(manual) else which(manual)
            if not exe:
                notas.append(f"No existe el ejecutable configurado: {manual}")
        else:
            exe = next((e for e in (which(n) for n in NOMBRES_EXE) if e), None)
            for cand in ("whisper/whisper-cli", "whisper/Release/whisper-cli",
                         "whisper.cpp/build/bin/whisper-cli", "whisper.cpp/build/bin/Release/whisper-cli"):
                for suf in ("", ".exe"):
                    if not exe and (raiz / (cand + suf)).is_file():
                        exe = str(raiz / (cand + suf))
            if not exe:
                notas.append("No encuentro whisper-cli (whisper.cpp).")
        modelo = str(cfg_whisper.get("modelo", "") or "").strip()
        if modelo:
            modelo = os.path.expanduser(modelo)
            if not os.path.isfile(modelo):
                notas.append(f"No existe el modelo configurado: {modelo}")
                modelo = ""
        else:
            modelo = _buscar_modelo([raiz / "modelos", raiz / "modelos" / "whisper", raiz / "whisper" / "models"])
            if not modelo:
                notas.append("No encuentro ningún modelo ggml-*.bin en la carpeta modelos.")
        if not exe or not modelo:
            return None, notas
        return cls([exe], modelo, idioma, cfg_whisper.get("hilos", 0), bool(cfg_whisper.get("gpu", False)),
                   cfg_whisper.get("timeout_s", 60)), notas


def _buscar_modelo(carpetas):
    for nombre in MODELOS_PREFERIDOS:
        for c in carpetas:
            if (c / nombre).is_file():
                return str(c / nombre)
    for c in carpetas:
        if c.is_dir():
            for f in sorted(c.glob("ggml-*.bin")):
                n = f.name.lower()
                if not any(x in n for x in (".en", "silero", "vad", "encoder")):
                    return str(f)
    return ""
