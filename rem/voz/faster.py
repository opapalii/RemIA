"""Adaptador de faster-whisper en Python aislado; el audio viaja por stdin."""
import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path

from . import ErrorVoz
from .whisper import limpiar_transcripcion

TRABAJADOR = Path(__file__).with_name("trabajador_faster.py")


def _matar(proceso):
    # En Windows el lanzador del entorno puede crear otro proceso Python.
    if os.name == "nt":
        try:
            taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/taskkill.exe"
            subprocess.run([str(taskkill), "/PID", str(proceso.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            pass
    if proceso.poll() is None:
        proceso.kill()


def _terminar(proceso):
    _matar(proceso)
    proceso.communicate()


class ReconocedorFaster:
    def __init__(self, python, modelo, idioma="es", hilos=4, timeout_s=60):
        self.comando_base = [python, str(TRABAJADOR)]
        self.modelo, self.idioma, self.hilos, self.timeout_s = str(modelo), idioma, hilos, timeout_s
        self.gpu = False
        self.retener_s = 0
        self._proc = None
        self._lock = threading.Lock()
        self._ultimo = 0.

    @classmethod
    def detectar(cls, cfg, idioma="es"):
        python = os.path.expanduser(cfg.get("faster_python", ""))
        modelo = Path(os.path.expanduser(cfg.get("faster_modelo", "")))
        if not Path(python).is_file() or not all((modelo / f).is_file() for f in ("model.bin", "config.json", "tokenizer.json")):
            return None, ["Falta el entorno de faster-whisper o el modelo base local."]
        return cls(python, modelo, idioma), []

    def _comando(self):
        return self.comando_base + ["--modelo", self.modelo, "--idioma", self.idioma, "--hilos", str(self.hilos)]

    def preparar(self):
        if self.retener_s and not self.residente:
            with self._lock:
                if self.retener_s and not self.residente:
                    self._arrancar_persistente(self._comando())

    def transcribir_pcm(self, pcm, cancelacion=None, *, palabra=""):
        cmd = self._comando()
        if self.retener_s or self._proc is not None:
            with self._lock:
                if not self.retener_s:
                    self._cerrar()
                else:
                    return self._persistente(cmd, pcm, cancelacion, palabra)
        if palabra:
            cmd += ["--palabra", palabra]
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise ErrorVoz(f"No puedo iniciar faster-whisper: {e}") from e
        inicio = time.monotonic()
        entrada = pcm
        while True:
            try:
                salida, error = p.communicate(input=entrada, timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                entrada = None
                if cancelacion is not None and cancelacion.cancelada:
                    _terminar(p)
                    return ""
                if time.monotonic() - inicio > self.timeout_s:
                    _terminar(p)
                    raise ErrorVoz("faster-whisper ha excedido el tiempo de espera.")
        return self._resultado(salida, error, p.returncode)

    @staticmethod
    def _resultado(salida, error=b"", codigo=0):
        try:
            resultado = json.loads(salida.decode("utf-8"))
        except (ValueError, UnicodeError):
            raise ErrorVoz("faster-whisper devolvió una respuesta inválida: " + error.decode("utf-8", "replace")[-300:])
        if not isinstance(resultado, dict):
            raise ErrorVoz("faster-whisper devolvió una respuesta inválida.")
        if codigo != 0 or resultado.get("error"):
            raise ErrorVoz("faster-whisper falló: " + resultado.get("error", "error desconocido"))
        return limpiar_transcripcion(resultado.get("texto", ""))

    @property
    def residente(self):
        return self._proc is not None and self._proc.poll() is None

    def _arrancar_persistente(self, cmd):
        self._cerrar()
        try:
            self._proc = subprocess.Popen(cmd + ["--persistente"], stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as error:
            raise ErrorVoz(f"No puedo iniciar faster-whisper: {error}") from error
        self._ultimo = time.monotonic()

    def _persistente(self, cmd, pcm, cancelacion, palabra):
        if cancelacion and cancelacion.cancelada:
            return ""
        if not pcm or len(pcm) % 2 or len(pcm) > 4_000_000:
            raise ErrorVoz("Tamaño de audio no admitido.")
        if not self.residente:
            self._arrancar_persistente(cmd)
        proc = self._proc
        respuesta = queue.Queue(maxsize=1)
        pista = palabra.encode("utf-8")
        if len(pista) > 160:
            raise ErrorVoz("Palabra de activación demasiado larga.")

        def intercambiar():
            try:
                longitud = len(pcm) | (1 << 31) if pista else len(pcm)
                proc.stdin.write(longitud.to_bytes(4, "little"))
                if pista:
                    proc.stdin.write(bytes([len(pista)]) + pista)
                proc.stdin.write(pcm)
                proc.stdin.flush()
                respuesta.put(proc.stdout.readline())
            except (OSError, ValueError):
                respuesta.put(b"")

        t = threading.Thread(target=intercambiar, daemon=True)
        t.start()
        fin = time.monotonic() + self.timeout_s
        while True:
            if (cancelacion and cancelacion.cancelada) or time.monotonic() >= fin:
                self._cerrar(forzar=True)
                t.join(timeout=1)
                if cancelacion and cancelacion.cancelada:
                    return ""
                raise ErrorVoz("faster-whisper ha excedido el tiempo de espera.")
            try:
                salida = respuesta.get(timeout=.1)
                break
            except queue.Empty:
                continue
        if cancelacion and cancelacion.cancelada:
            self._cerrar(forzar=True)
            return ""
        try:
            return self._resultado(salida)
        except ErrorVoz:
            self._cerrar(forzar=True)
            raise
        finally:
            self._ultimo = time.monotonic()

    @property
    def caducado(self):
        return self._proc is not None and time.monotonic() - self._ultimo >= self.retener_s

    def caducar(self):
        if self.caducado and self._lock.acquire(blocking=False):
            try:
                if self.caducado:
                    self._cerrar()
            finally:
                self._lock.release()

    def cerrar(self):
        with self._lock:
            self._cerrar()

    def _cerrar(self, forzar=False):
        p, self._proc = self._proc, None
        if p is None:
            return
        try:
            if forzar:
                _matar(p)
            else:
                p.stdin.close()
            p.wait(timeout=2)
        except (OSError, subprocess.SubprocessError):
            _matar(p)
            p.wait(timeout=2)
        finally:
            for stream in (p.stdin, p.stdout):
                try:
                    stream.close()
                except OSError:
                    pass
