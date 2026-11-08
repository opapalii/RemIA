"""Voz de salida de Rem: Chatterbox ES-ES en un proceso aparte, cola de frases y reproducción.

Las frases se generan MIENTRAS suena la anterior (así no hay cortes entre frases) y todo se puede silenciar al
instante. Aquí no se toca el chat: el cerebro entrega frases ya listas y esto las convierte en sonido.
"""
import array
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

from .estilo import limpiar_para_voz, trocear_para_voz

TRABAJADOR = Path(__file__).with_name("trabajador_tts.py")


class ErrorHabla(Exception):
    pass


def envolvente_rms(ruta, paso_s=0.02):
    """Volumen del audio cada paso_s segundos, entre 0 y 1: lo que mueve la boca del avatar."""
    try:
        with wave.open(str(ruta), "rb") as w:
            n, sr, ancho, canales = w.getnframes(), w.getframerate(), w.getsampwidth(), w.getnchannels()
            crudo = w.readframes(n)
    except (OSError, EOFError, wave.Error):
        return [], paso_s
    if ancho != 2 or not crudo:
        return [], paso_s
    datos = array.array("h")
    datos.frombytes(crudo[:len(crudo) - len(crudo) % 2])
    if sys.byteorder == "big":
        datos.byteswap()
    paso = max(1, int(sr * paso_s)) * canales
    valores = []
    for i in range(0, len(datos), paso):
        ventana = datos[i:i + paso]
        valores.append(math.sqrt(sum(v * v for v in ventana) / len(ventana)) / 32768.0 if ventana else 0.0)
    pico = sorted(valores)[int(len(valores) * 0.95)] if valores else 0.0
    return ([min(1.0, v / pico) if pico > 1e-4 else 0.0 for v in valores]), paso_s


class MotorChatterbox:
    """Habla con trabajador_tts.py (Python del entorno de Chatterbox) por líneas JSON."""

    def __init__(self, cfg, raiz, comando=None):
        self.cfg, self.raiz = cfg, Path(raiz)
        self._comando = comando
        self.proc, self.dispositivo, self.aviso, self._idp = None, "", "", 0
        self._stderr = None
        self._msgs, self._lock = queue.Queue(), threading.Lock()
        self.log = self.raiz / "datos" / "tts.log"

    def comando(self):
        if self._comando is not None:
            return list(self._comando)
        c = self.cfg
        cmd = [os.path.expanduser(c["python"]), str(TRABAJADOR), "--codigo", os.path.expanduser(c["codigo"]),
               "--dispositivo", c.get("dispositivo", "auto")]
        if c.get("referencia"):
            cmd += ["--referencia", os.path.expanduser(c["referencia"])]
        return cmd

    def que_falta(self):
        if self._comando is not None:
            return []
        faltan = []
        if not Path(os.path.expanduser(self.cfg["python"])).exists():
            faltan.append(f"el Python del entorno de Chatterbox ({self.cfg['python']})")
        if not Path(os.path.expanduser(self.cfg["codigo"])).is_dir():
            faltan.append(f"el código de la demo ES-ES ({self.cfg['codigo']})")
        return faltan

    @property
    def instalado(self):
        return not self.que_falta()

    @property
    def vivo(self):
        return self.proc is not None and self.proc.poll() is None

    def _leer(self, proc):
        for linea in proc.stdout:
            try:
                self._msgs.put(json.loads(linea))
            except ValueError:
                pass
        self._msgs.put({"tipo": "fin_proceso"})

    def iniciar(self, espera_s=3600):
        """Arranca el proceso y espera a que cargue el modelo (la primera vez descarga ~10 GB)."""
        self.cerrar()
        self._msgs = queue.Queue()
        try:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            err = open(self.log, "w", encoding="utf-8")
        except OSError:
            err = subprocess.DEVNULL
        try:
            self.proc = subprocess.Popen(self.comando(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                                         text=True, encoding="utf-8", bufsize=1,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            if err is not subprocess.DEVNULL:
                err.close()
            raise ErrorHabla(f"No he podido arrancar el proceso de voz: {e}") from e
        self._stderr = err if err is not subprocess.DEVNULL else None
        threading.Thread(target=self._leer, args=(self.proc,), daemon=True).start()
        fin = time.monotonic() + espera_s
        while time.monotonic() < fin:
            try:
                m = self._msgs.get(timeout=0.5)
            except queue.Empty:
                continue
            if m.get("tipo") == "listo":
                self.dispositivo, self.aviso = m.get("dispositivo", ""), m.get("aviso", "")
                return m
            if m.get("tipo") in ("error", "fin_proceso"):
                self.cerrar()
                raise ErrorHabla(m.get("error") or f"El proceso de voz se cerró al arrancar (mira {self.log}).")
        self.cerrar()
        raise ErrorHabla("El modelo de voz tarda demasiado en cargar.")

    def generar(self, texto):
        """Devuelve (ruta_wav, duracion_s, generar_s)."""
        with self._lock:
            if not self.vivo:
                raise ErrorHabla("El proceso de voz no está en marcha.")
            self._idp += 1
            c = self.cfg
            pet = {"id": self._idp, "texto": texto, "exageracion": c.get("exageracion", 0.5),
                   "temperatura": c.get("temperatura", 0.8), "cfg_weight": c.get("cfg_weight", 0.5)}
            try:
                self.proc.stdin.write(json.dumps(pet, ensure_ascii=False) + "\n")
                self.proc.stdin.flush()
            except OSError as e:
                raise ErrorHabla("Se ha cerrado el proceso de voz.") from e
            fin = time.monotonic() + float(c.get("timeout_s", 120))
            while time.monotonic() < fin:
                try:
                    m = self._msgs.get(timeout=0.2)
                except queue.Empty:
                    continue
                if m.get("tipo") == "fin_proceso":
                    raise ErrorHabla(f"El proceso de voz se ha cerrado (mira {self.log}).")
                if m.get("id") != self._idp:
                    continue
                if m.get("tipo") == "error":
                    raise ErrorHabla(m.get("error", "error desconocido"))
                if m.get("tipo") == "audio":
                    return m["ruta"], float(m.get("duracion_s", 0)), float(m.get("generar_s", 0))
            self.cerrar()
            raise ErrorHabla("La voz tarda demasiado en generar; la he reiniciado.")

    def cerrar(self):
        p, self.proc = self.proc, None
        stderr, self._stderr = self._stderr, None
        if p is None:
            if stderr is not None:
                stderr.close()
            return
        try:
            p.stdin.write('{"cmd": "salir"}\n')
            p.stdin.flush()
            p.wait(timeout=2)
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.SubprocessError:
                p.kill()
        for stream in (p.stdin, p.stdout, p.stderr):
            try:
                if stream is not None:
                    stream.close()
            except OSError:
                pass
        if stderr is not None:
            stderr.close()


class Reproductor:
    """Reproduce un wav y se puede parar al instante."""

    def __init__(self, comando=None):
        self.comando = comando if comando is not None else self._detectar()
        self.proc, self._lock = None, threading.Lock()
        self._win_stop = threading.Event()

    @staticmethod
    def _detectar():
        if sys.platform.startswith("win"):
            return ["winsound"]
        for exe, args in (("pw-play", []), ("paplay", []), ("aplay", ["-q"]),
                          ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"])):
            ruta = shutil.which(exe)
            if ruta:
                return [ruta, *args]
        return None

    @property
    def disponible(self):
        return self.comando is not None

    @property
    def nombre(self):
        return os.path.basename(self.comando[0]) if self.comando else "ninguno"

    def reproducir(self, ruta):
        """True si ha sonado entera; False si se paró o falló."""
        if self.comando == ["winsound"]:
            try:
                import winsound
                with wave.open(str(ruta), "rb") as audio:
                    duracion = audio.getnframes() / max(audio.getframerate(), 1)
                self._win_stop.clear()
                winsound.PlaySound(str(ruta), winsound.SND_FILENAME | winsound.SND_ASYNC)
                parado = self._win_stop.wait(duracion)
                winsound.PlaySound(None, winsound.SND_PURGE)
                return not parado
            except (OSError, EOFError, wave.Error):
                return False
            except (ImportError, RuntimeError):
                return False
        with self._lock:
            try:
                self.proc = subprocess.Popen([*self.comando, str(ruta)], stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL)
            except OSError:
                return False
            proc = self.proc
        return proc.wait() == 0

    def parar(self):
        if self.comando == ["winsound"]:
            self._win_stop.set()
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except (ImportError, RuntimeError):
                pass
            return
        with self._lock:
            p = self.proc
        if p is not None and p.poll() is None:
            p.terminate()


AYUDA_INSTALACION = (
    "Para que Rem hable hace falta Chatterbox ES-ES (≈10 GB en total) con su propio Python 3.11:\n"
    "  1) Python 3.11:      yay -S python311        (y git:  sudo pacman -S git)\n"
    "  2) Entorno:          python3.11 -m venv ~/entornos/chatterbox\n"
    "  3) PyTorch (CUDA):   ~/entornos/chatterbox/bin/pip install torch==2.8.0 torchaudio==2.8.0 "
    "--index-url https://download.pytorch.org/whl/cu128\n"
    "  4) Código oficial:   git clone https://huggingface.co/spaces/ResembleAI/Chatterbox-Multilingual-TTS-es-es "
    "~/chatterbox-es\n"
    "  5) Dependencias:     ~/entornos/chatterbox/bin/pip install -r ~/chatterbox-es/requirements.txt\n"
    "Las rutas se cambian en datos/config.json > salida (python y codigo).")


class Hablante:
    def __init__(self, cfg, motor, reproductor):
        self.cfg, self.motor, self.rep = cfg, motor, reproductor
        self.activa, self._cargando, self.error = False, False, ""
        self.reproducidas, self.ultima, self.oyentes = 0, {}, []
        self._epoca, self._pend = 0, 0
        self._texto_q, self._audio_q = queue.Queue(), queue.Queue(maxsize=2)
        self._lock = threading.RLock()
        self._hilos_vivos = False

    # ---- estado
    @property
    def estado(self):
        if not self.motor.instalado or not self.rep.disponible:
            return "no_instalada"
        if not self.activa:
            return "apagada"
        if self._cargando:
            return "cargando"
        if self.error:
            return "error"
        return "hablando" if self._pend > 0 else "lista"

    def esperando(self):
        """True mientras Rem tiene algo que decir o está sonando (la voz de entrada no escucha entonces)."""
        return self.activa and self._pend > 0

    def avisar(self, evento):
        for f in list(self.oyentes):
            try:
                f(evento)
            except Exception:  # noqa: BLE001 - un oyente roto no debe callar a Rem
                pass

    def detalle(self):
        l = [f"Estado de mi voz: {self.estado}"]
        falta = self.motor.que_falta()
        if falta:
            l.append("Me falta: " + "; ".join(falta))
            l.append(AYUDA_INSTALACION)
        if not self.rep.disponible:
            l.append("No encuentro cómo reproducir sonido (instala pipewire, pulseaudio, alsa-utils o ffmpeg).")
        else:
            l.append(f"Reproductor: {self.rep.nombre}")
        if self.motor.dispositivo:
            l.append(f"Dispositivo del modelo: {self.motor.dispositivo}")
        if self.motor.aviso:
            l.append(f"Aviso: {self.motor.aviso}")
        if self.error:
            l.append(f"Último error: {self.error} (más detalle en {self.motor.log})")
        if self.ultima:
            u = self.ultima
            l.append(f"Última frase: {u['generar_s']:.1f} s generando para {u['duracion_s']:.1f} s de audio "
                     f"(factor {u['generar_s'] / max(u['duracion_s'], 0.01):.2f}; por debajo de 1 va en tiempo real)")
        return l

    # ---- encender y apagar
    def activar(self):
        with self._lock:
            if self.estado == "no_instalada":
                return False, "Mi voz todavía no está instalada; escribe /tts para ver los pasos."
            if self.activa and not self.error:
                return True, "Mi voz ya estaba encendida."
            self.activa, self._cargando, self.error = True, True, ""
        threading.Thread(target=self._cargar, daemon=True).start()
        return True, "He encendido mi voz; la primera vez tarda unos segundos en cargar."

    def _cargar(self):
        try:
            self.motor.iniciar()
        except ErrorHabla as e:
            with self._lock:
                self.error, self._cargando = str(e), False
            return
        with self._lock:
            self._cargando = False
            if not self.activa:      # la apagaron mientras cargaba
                self.motor.cerrar()
                return
            if not self._hilos_vivos:
                self._hilos_vivos = True
                for f in (self._generar, self._sonar):
                    threading.Thread(target=f, daemon=True).start()
        self.avisar({"tipo": "lista"})

    def desactivar(self):
        self.silenciar()
        with self._lock:
            estaba = self.activa
            self.activa, self._cargando, self.error = False, False, ""
        self.motor.cerrar()
        return True, "He apagado mi voz." if estaba else "Mi voz ya estaba apagada."

    def cerrar(self):
        self.activa = False
        self._hilos_vivos = False
        self.silenciar()
        self.motor.cerrar()

    # ---- hablar
    def decir(self, texto):
        """Encola lo que se pronunciará (sin acciones, emojis ni rutas). No bloquea. True si se encoló algo."""
        if self.estado not in ("lista", "hablando"):
            return False
        frases = trocear_para_voz(limpiar_para_voz(texto, self.cfg.get("pronunciar_interjecciones", False)),
                                  int(self.cfg.get("max_caracteres", 220)))
        with self._lock:
            for f in frases:
                self._pend += 1
                self._texto_q.put((self._epoca, f))
        return bool(frases)

    def silenciar(self):
        with self._lock:
            self._epoca += 1
            self._pend = 0
            for q in (self._texto_q, self._audio_q):
                while True:
                    try:
                        item = q.get_nowait()
                    except queue.Empty:
                        break
                    if q is self._audio_q:
                        self._borrar(item[2])
        self.rep.parar()
        self.avisar({"tipo": "silencio"})

    def esperar_fin(self, timeout=30):
        fin = time.monotonic() + timeout
        while self._pend > 0 and time.monotonic() < fin:
            time.sleep(0.02)
        return self._pend == 0

    @staticmethod
    def _borrar(ruta):
        try:
            os.unlink(ruta)
        except OSError:
            pass

    def _fallo(self, epoca, mensaje):
        with self._lock:
            if epoca == self._epoca:
                self._pend = max(0, self._pend - 1)
            self.error = mensaje

    def _generar(self):
        while self._hilos_vivos:
            try:
                epoca, texto = self._texto_q.get(timeout=0.2)
            except queue.Empty:
                continue
            if epoca != self._epoca or not self.activa:
                continue
            try:
                ruta, dur, gen_s = self.motor.generar(texto)
            except ErrorHabla as e:
                self._fallo(epoca, str(e))
                continue
            while self._hilos_vivos:           # la cola de audio es corta a propósito: se genera un poco por delante
                if epoca != self._epoca:
                    self._borrar(ruta)
                    break
                try:
                    self._audio_q.put((epoca, texto, ruta, dur, gen_s), timeout=0.2)
                    break
                except queue.Full:
                    continue

    def _sonar(self):
        while self._hilos_vivos:
            try:
                epoca, texto, ruta, dur, gen_s = self._audio_q.get(timeout=0.2)
            except queue.Empty:
                continue
            if epoca != self._epoca:
                self._borrar(ruta)
                continue
            env, paso = envolvente_rms(ruta)
            self.avisar({"tipo": "inicio", "texto": texto, "envolvente": env, "paso_s": paso, "duracion_s": dur,
                         "t0": time.monotonic()})
            ok = self.rep.reproducir(ruta)
            self._borrar(ruta)
            with self._lock:
                if epoca != self._epoca:
                    continue
                self._pend = max(0, self._pend - 1)
                if ok:
                    self.reproducidas += 1
                    self.ultima = {"generar_s": gen_s, "duracion_s": dur}
                termino = self._pend == 0
            if termino:
                self.avisar({"tipo": "fin"})
