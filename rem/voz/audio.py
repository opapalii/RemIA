"""Grabación del micrófono con detección de silencio (sin guardar nada en disco)."""
import array
import importlib
import math
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from collections import deque
from dataclasses import dataclass

from . import ErrorVoz

TASA = 16000                                  # lo que necesita whisper
BLOQUE_S = 0.1
BLOQUE_BYTES = int(TASA * BLOQUE_S) * 2       # 16 bits = 2 bytes por muestra


def _encolar(cola, bloque):
    try:
        cola.put_nowait(bloque)
    except queue.Full:
        try:
            cola.get_nowait()
        except queue.Empty:
            pass
        cola.put_nowait(bloque)


def _muestras(pcm):
    a = array.array("h")
    a.frombytes(pcm[:len(pcm) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    return a


def rms(pcm):
    a = _muestras(pcm)
    return math.sqrt(sum(x * x for x in a) / len(a)) if a else 0.0


def _banda_de_voz(pcm, nivel):
    a = _muestras(pcm)
    if len(a) < 2:
        return False
    energia = nivel * nivel * (len(a) - 1)
    diferencias = sum((x - y) ** 2 for x, y in zip(a, a[1:]))
    return .0025 * energia <= diferencias <= 1.21 * energia


def a_16k_mono(pcm, tasa, canales):
    """Convierte audio de 16 bits a 16 kHz mono (mezcla canales; remuestrea de forma sencilla)."""
    a = _muestras(pcm)
    if canales > 1:
        a = array.array("h", (sum(a[i:i + canales]) // canales
                              for i in range(0, len(a) - canales + 1, canales)))
    if tasa != TASA and len(a):
        if tasa % TASA == 0:  # 48000 -> 16000: media de cada grupo (filtro simple)
            r = tasa // TASA
            a = array.array("h", (sum(a[i:i + r]) // r for i in range(0, len(a) - r + 1, r)))
        else:                 # p. ej. 44100: interpolación lineal
            razon = tasa / TASA
            n = int(len(a) / razon)
            salida = array.array("h")
            for i in range(n):
                pos = i * razon
                j = int(pos)
                x1 = a[j + 1] if j + 1 < len(a) else a[j]
                salida.append(int(a[j] + (x1 - a[j]) * (pos - j)))
            a = salida
    if sys.byteorder == "big":
        a.byteswap()
    return a.tobytes()


def escribir_wav(ruta, pcm):
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TASA)
        w.writeframes(pcm)


@dataclass
class Grabacion:
    pcm: bytes = b""
    motivo: str = "fin"      # fin | sin_voz | max | cancelado
    duracion_s: float = 0.0
    umbral: float = 0.0
    fin_voz_s: float = 0.0


class Detector:
    """Decide cuándo empieza y cuándo acaba la frase mirando la energía de cada bloque."""
    MIN_UMBRAL = 250

    def __init__(self, bloque_s=BLOQUE_S, umbral=0, silencio_s=1.0, espera_voz_s=8.0, max_s=20.0,
                 calibracion_s=0.4, fin_adaptativo=False):
        self.umbral_fijo = umbral
        self.umbral = float(umbral)
        self.n_silencio = max(1, round(silencio_s / bloque_s))
        self.n_silencio_breve = max(1, math.ceil(self.n_silencio * 0.6))
        self.n_margen = math.ceil(0.2 / bloque_s)
        self.n_frase_larga = math.ceil(3 / bloque_s)
        self.fin_adaptativo = fin_adaptativo
        self._pausa_interna = 0
        self.max_espera = int(espera_voz_s / bloque_s) if espera_voz_s is not None else None
        self.max_bloques = int(max_s / bloque_s)
        self.n_calib = max(1, round(calibracion_s / bloque_s))
        self.calib, self.estado, self.n = [], "calibrando", 0
        self._ambiente = 0.0
        self.inicio = None        # índice (desde 0) del primer bloque con voz
        self.ultimo_voz = 0       # nº de bloques hasta el último con voz
        self._altos = self._silencio = 0

    def alimentar(self, nivel):
        self.n += 1
        if self.estado == "calibrando":
            self.calib.append(nivel)
            if len(self.calib) >= self.n_calib:
                if not self.umbral_fijo:
                    self._ambiente = sorted(self.calib)[len(self.calib) // 4]
                    self.umbral = max(self.MIN_UMBRAL, self._ambiente * 3)
                self.estado = "esperando"
        elif self.estado == "esperando":
            self._altos = self._altos + 1 if nivel > self.umbral else 0
            if self.max_espera is None and not self._altos and not self.umbral_fijo and nivel:
                self._ambiente += .025 * (min(nivel, self.umbral * .5) - self._ambiente)
                self.umbral = max(self.MIN_UMBRAL, self._ambiente * 3)
            if self._altos >= 2:
                self.estado, self.inicio, self.ultimo_voz = "hablando", self.n - self._altos, self.n
            elif self.max_espera is not None and self.n > self.max_espera:
                self.estado = "sin_voz"
        elif self.estado == "hablando":
            if nivel >= self.umbral * 0.7:
                self._pausa_interna = max(self._pausa_interna, self._silencio)
                self._silencio, self.ultimo_voz = 0, self.n
            else:
                self._silencio += 1
            limite = self.n_silencio
            if self.fin_adaptativo and self.ultimo_voz - self.inicio < self.n_frase_larga:
                limite = min(limite, max(self.n_silencio_breve, self._pausa_interna + self.n_margen))
            if self._silencio >= limite:
                self.estado = "fin"
            elif self.n - self.inicio >= self.max_bloques:
                self.estado = "max"
        return self.estado


def _bucle(leer_bloque, cfg, cancelacion, al_estado, filtro=None):
    det = Detector(umbral=cfg.get("umbral", 0), silencio_s=cfg.get("silencio_s", 1.0),
                   espera_voz_s=cfg.get("espera_voz_s", 8.0), max_s=cfg.get("max_s", 20.0),
                   fin_adaptativo=cfg.get("fin_adaptativo", False))
    margen = 3
    prerrollo = deque(maxlen=margen + 2)
    bloques, previo, ultimo_dato = [], None, time.monotonic()
    atenuar = cfg.get("atenuar_ruido", False)
    while True:
        if cancelacion is not None and cancelacion.cancelada:
            return Grabacion(motivo="cancelado")
        bloque = leer_bloque()
        if cancelacion is not None and cancelacion.cancelada:
            return Grabacion(motivo="cancelado")
        if bloque is None:
            if time.monotonic() - ultimo_dato > 3:
                raise ErrorVoz("El micrófono no envía audio. ¿Está silenciado o desconectado?")
            continue
        ultimo_dato = time.monotonic()
        nivel = rms(bloque)
        if filtro and filtro(bloque, nivel):
            bloque, nivel = bytes(len(bloque)), 0
        nivel_vad = nivel
        if filtro and det.estado == "esperando" and nivel > det.umbral and not _banda_de_voz(bloque, nivel):
            nivel_vad = 0
        estado = det.alimentar(nivel_vad)
        if atenuar and nivel < det.umbral * 0.7:
            muestras = array.array("h", (x // 4 for x in _muestras(bloque)))
            if sys.byteorder == "big":
                muestras.byteswap()
            bloque = muestras.tobytes()
        if bloques:
            bloques.append(bloque)
        else:
            prerrollo.append(bloque)
            if estado == "hablando":
                bloques = list(prerrollo)
                prerrollo.clear()
        if estado != previo and al_estado:
            al_estado(estado)
        previo = estado
        if estado == "sin_voz":
            return Grabacion(motivo="sin_voz", duracion_s=det.n * BLOQUE_S, umbral=det.umbral)
        if estado in ("fin", "max"):
            sobrantes = max(0, det.n - det.ultimo_voz - margen)
            conservados = len(bloques) - sobrantes
            return Grabacion(b"".join(bloques[:conservados]), estado, conservados * BLOQUE_S, det.umbral,
                             (det.n - det.ultimo_voz) * BLOQUE_S)


# ------------------------------------------------------------------ sounddevice
def listar_sd(sd):
    try:
        return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
                if d.get("max_input_channels", 0) > 0]
    except Exception as e:  # noqa: BLE001
        raise ErrorVoz(f"No puedo listar los micrófonos: {e}") from e


def _dispositivo_sd(sd, valor):
    valor = str(valor or "").strip()
    if not valor:
        return None
    if valor.isdigit():
        return int(valor)
    for i, nombre in listar_sd(sd):
        if valor.lower() in nombre.lower():
            return i
    raise ErrorVoz(f"No encuentro el micrófono «{valor}». Mira la lista con /micros.")


class GrabadoraSD:
    nombre = "sounddevice"

    def __init__(self, sd, dispositivo=""):
        self.sd = sd
        self.dispositivo = dispositivo

    def listar(self):
        return [(str(i), n) for i, n in listar_sd(self.sd)]

    def _abrir(self, cola, dispositivo):
        try:
            defecto = int(self.sd.query_devices(dispositivo, "input")["default_samplerate"])
        except Exception:  # noqa: BLE001
            defecto = 48000
        ultimo = None
        for tasa, canales in ((TASA, 1), (TASA, 2), (defecto, 1), (defecto, 2)):
            try:
                s = self.sd.RawInputStream(
                    samplerate=tasa, channels=canales, dtype="int16", device=dispositivo,
                    blocksize=int(tasa * BLOQUE_S),
                    callback=lambda datos, n, t, estado: _encolar(cola, bytes(datos)))
                return s, tasa, canales
            except Exception as e:  # noqa: BLE001
                ultimo = e
        raise ErrorVoz(f"No he podido abrir el micrófono: {ultimo}")

    def grabar(self, cfg, cancelacion=None, al_estado=None, filtro=None):
        dispositivo = _dispositivo_sd(self.sd, cfg.get("microfono", self.dispositivo))
        cola = queue.Queue(maxsize=3)
        stream, tasa, canales = self._abrir(cola, dispositivo)
        try:
            stream.start()

            def leer():
                try:
                    return a_16k_mono(cola.get(timeout=BLOQUE_S), tasa, canales)
                except queue.Empty:
                    return None
            return _bucle(leer, cfg, cancelacion, al_estado, filtro)
        except ErrorVoz:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErrorVoz(f"Fallo del micrófono: {e}") from e
        finally:
            for f in (stream.stop, stream.close):
                try:
                    f()
                except Exception:  # noqa: BLE001
                    pass


# --------------------------------------------------- arecord / parec (Linux, sin instalar nada)
class GrabadoraProceso:
    def __init__(self, nombre, comando_base, opcion_dispositivo, listar_cmd=None):
        self.nombre = nombre
        self.comando_base = list(comando_base)
        self.opcion_dispositivo = opcion_dispositivo  # función: dispositivo -> lista de argumentos
        self.listar_cmd = listar_cmd

    def listar(self):
        if not self.listar_cmd:
            return []
        try:
            r = subprocess.run(self.listar_cmd[0], capture_output=True, text=True, timeout=10,
                               errors="replace")
        except (OSError, subprocess.SubprocessError):
            return []
        return self.listar_cmd[1](r.stdout)

    def grabar(self, cfg, cancelacion=None, al_estado=None, filtro=None):
        dispositivo = str(cfg.get("microfono", "") or "").strip()
        cmd = self.comando_base + (self.opcion_dispositivo(dispositivo) if dispositivo else [])
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE)
        except OSError as e:
            raise ErrorVoz(f"No he podido abrir el micrófono con {self.nombre}: {e}") from e
        cola = queue.Queue(maxsize=3)

        def lector():
            while True:
                datos = p.stdout.read(BLOQUE_BYTES)
                if not datos:
                    _encolar(cola, None)
                    return
                _encolar(cola, datos)
        threading.Thread(target=lector, daemon=True).start()

        def leer():
            try:
                b = cola.get(timeout=BLOQUE_S)
            except queue.Empty:
                return None
            if b is None:
                try:
                    p.wait(timeout=2)
                    err = p.stderr.read().decode("utf-8", "replace").strip()[-300:]
                except Exception:  # noqa: BLE001
                    err = ""
                raise ErrorVoz(f"{self.nombre} dejó de enviar audio. {err}".strip())
            return b
        try:
            return _bucle(leer, cfg, cancelacion, al_estado, filtro)
        finally:
            p.terminate()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
            for f in (p.stdout, p.stderr):
                try:
                    f.close()
                except OSError:
                    pass


def _fuentes_pactl(salida):
    res = []
    for linea in salida.splitlines():
        partes = linea.split("\t")
        if len(partes) >= 2 and not partes[1].endswith(".monitor"):
            res.append((partes[1], partes[1]))
    return res


def _tarjetas_arecord(salida):
    return [(f"plughw:{c},{d}", f"{n.strip()}") for c, n, d in
            re.findall(r"card (\d+): [^\n]*?\[([^\]]*)\], device (\d+):", salida)]


def elegir_grabadora(cfg_voz, sd=None, which=shutil.which, sistema=None):
    """Devuelve (grabadora | None, notas). Prefiere sounddevice; en Linux usa parec/arecord si falta."""
    sistema = sistema or ("windows" if sys.platform.startswith("win") else "linux")
    notas = []
    try:
        sd = sd or importlib.import_module("sounddevice")
    except (ImportError, OSError) as e:
        sd = None
        notas.append(f"sounddevice no está disponible ({type(e).__name__}).")
    if sd is not None:
        try:
            if listar_sd(sd):
                return GrabadoraSD(sd), notas
            notas.append("sounddevice no ve ningún micrófono.")
        except ErrorVoz as e:
            notas.append(str(e))
    if sistema == "linux":
        exe = which("parec")
        if exe:
            return GrabadoraProceso(
                "parec", [exe, "--rate=16000", "--channels=1", "--format=s16le"],
                lambda d: [f"--device={d}"],
                ([which("pactl"), "list", "short", "sources"], _fuentes_pactl) if which("pactl") else None), notas
        notas.append("parec no está instalado.")
        exe = which("arecord")
        if exe:
            return GrabadoraProceso(
                "arecord", [exe, "-q", "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1"],
                lambda d: ["-D", d], ([exe, "-l"], _tarjetas_arecord)), notas
        notas.append("arecord no está instalado.")
    return None, notas
