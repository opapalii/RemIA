"""Servicio de voz: escucha una frase (pulsar para hablar) y la transcribe. No guarda audio."""
import os
import posixpath
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from . import ErrorVoz
from .audio import elegir_grabadora, escribir_wav
from .whisper import ReconocedorWhisper


@dataclass
class Escucha:
    texto: str = ""
    motivo: str = "fin"        # fin | max | sin_voz | cancelado
    grabacion_s: float = 0.0
    reconocimiento_s: float = 0.0


class Voz:
    def __init__(self, cfg, grabadora, reconocedor, notas=None, raiz=None):
        self.cfg = cfg
        self.grabadora = grabadora
        self.reconocedor = reconocedor
        self.notas = list(notas or [])
        self.raiz = Path(raiz) if raiz else Path.cwd()
        self.bloqueada = False
        self.bloqueo_externo = None   # función: True mientras Rem está hablando (no se oye a sí misma)

    @classmethod
    def crear(cls, cfg, raiz):
        v = cfg["voz"]
        grabadora, n1 = elegir_grabadora(v)
        reconocedor, n2 = ReconocedorWhisper.detectar(v.get("whisper", {}), raiz, v.get("idioma", "es"))
        return cls(cfg, grabadora, reconocedor, n1 + n2, raiz)

    @property
    def lista(self):
        return self.grabadora is not None and self.reconocedor is not None

    def ayuda_instalacion(self):
        """Qué falta y los comandos exactos para arreglarlo."""
        l = []
        if self.reconocedor is None:
            l.append("Falta whisper.cpp o su modelo.")
            l.append("  Programa (CachyOS/Arch):  sudo pacman -S whisper-cpp")
            l.append("  Modelo (466 MiB, usa ~850 MB de RAM):")
            ruta = (self.raiz / "modelos").as_posix()
            modelo = posixpath.join(ruta, "ggml-small.bin")
            l.append(f"    mkdir -p {ruta} && curl -L -o {modelo} "
                     "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin")
        if self.grabadora is None:
            l.append("Falta una forma de grabar el micrófono.")
            l.append("  Linux:  sudo pacman -S alsa-utils   (o:  sudo pacman -S python-sounddevice)")
            l.append("  Windows:  pip install sounddevice   (si falla con tu Python, usaremos Python 3.11)")
        return l

    def estado_texto(self):
        l = [f"Micrófono: {self.grabadora.nombre if self.grabadora else 'NO disponible'}"
             f" · micro elegido: {self.cfg['voz'].get('microfono') or 'el predeterminado'}"]
        if self.reconocedor:
            r = self.reconocedor
            l.append(f"Whisper: {' '.join(r.comando_base)} · modelo {os.path.basename(r.modelo)} · "
                     f"idioma {r.idioma} · {r.hilos} hilos · {'con GPU' if r.gpu else 'solo CPU'}")
        else:
            l.append("Whisper: NO disponible")
        l += [f"  nota: {n}" for n in self.notas] + self.ayuda_instalacion()
        return l

    def escuchar(self, cancelacion=None, al_estado=None):
        if self.bloqueada or (self.bloqueo_externo and self.bloqueo_externo()):
            raise ErrorVoz("Estoy hablando; espera un momento.")
        if not self.lista:
            raise ErrorVoz("La voz no está lista. Escribe /voz para ver qué falta.")
        t0 = time.perf_counter()
        rec = self.grabadora.grabar(self.cfg["voz"], cancelacion, al_estado)
        t1 = time.perf_counter()
        if rec.motivo == "cancelado" or rec.motivo == "sin_voz" or not rec.pcm:
            return Escucha("", rec.motivo if rec.motivo != "fin" else "sin_voz", t1 - t0)
        fd, ruta = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            escribir_wav(ruta, rec.pcm)
            texto = self.reconocedor.transcribir(ruta, cancelacion)
        finally:
            try:
                os.unlink(ruta)  # el audio no se conserva
            except OSError:
                pass
        return Escucha(texto, rec.motivo, t1 - t0, time.perf_counter() - t1)
