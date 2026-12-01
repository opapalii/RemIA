"""Política de residencia y muestreo bajo demanda para la interfaz."""
from dataclasses import dataclass
import json
import os
import subprocess
import threading
import time

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot

from . import config
from .ollama import OllamaError
from .vision import host_local
from .voz.faster import ReconocedorFaster


@dataclass(frozen=True)
class Politica:
    nombre: str
    whisper_s: int
    voz_s: int
    ollama: object
    fps_reposo: int
    suspender_s: int


PERFILES = {
    'equilibrado': Politica('Equilibrado', 120, 300, None, 60, 0),
    'gaming': Politica('Gaming', 0, 45, 0, 12, 0),
    'bajo': Politica('Bajo consumo', 0, 60, '45s', 8, 30),
}


def politica(preferencia, gaming=False):
    return PERFILES['gaming' if gaming else preferencia] if gaming or preferencia in PERFILES else PERFILES['equilibrado']


def muestra_windows():
    if os.name != 'nt':
        return dict(t=time.monotonic(), procesos={}, gpu={})
    from .herramientas_windows import _sistema, _proceso

    sistema = _sistema()
    pid = os.getpid()
    consulta = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$todo = Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId
$ids = @(__PID__)
do {
  $nuevos = @($todo | Where-Object { $_.ParentProcessId -in $ids -and $_.ProcessId -notin $ids } |
              Select-Object -ExpandProperty ProcessId)
  $ids += $nuevos
} while ($nuevos.Count)
@(Get-Process -Id $ids -ErrorAction SilentlyContinue |
  Where-Object ProcessName -notin @('powershell','pwsh','conhost','nvidia-smi') |
  Select-Object Id, CPU, WorkingSet64) | ConvertTo-Json -Compress
""".replace('__PID__', str(pid))
    procesos = {}
    try:
        ps = sistema / 'WindowsPowerShell/v1.0/powershell.exe'
        filas = json.loads(_proceso([str(ps), '-NoProfile', '-NonInteractive', '-Command', consulta], 7))
        for p in filas if isinstance(filas, list) else [filas]:
            procesos[p['Id']] = (float(p['CPU'] or 0), int(p['WorkingSet64']))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        pass
    gpu = {}
    try:
        texto = _proceso([str(sistema / 'nvidia-smi.exe'),
                          '--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu',
                          '--format=csv,noheader,nounits'], 3)
        gpupct, vram, total, temp = [float(v) for v in texto.splitlines()[0].split(',')]
        gpu = dict(carga=gpupct, vram=vram, total=total, temperatura=temp)
    except (IndexError, OSError, ValueError, subprocess.SubprocessError):
        pass
    return dict(t=time.monotonic(), procesos=procesos, gpu=gpu)


def resumir(actual, anterior=None):
    procesos = actual['procesos']
    cpu = None
    if anterior and procesos and anterior['procesos'] and actual['t'] > anterior['t']:
        comun = procesos.keys() & anterior['procesos'].keys()
        delta = sum(max(0, procesos[k][0] - anterior['procesos'][k][0]) for k in comun)
        cpu = round(delta * 100 / (actual['t'] - anterior['t']), 1)
    return dict(cpu=cpu, procesos=len(procesos) or None,
                ram=round(sum(p[1] for p in procesos.values()) / 2**20, 1) if procesos else None,
                **actual['gpu'])


class Rendimiento(QObject):
    cambiado = Signal()
    datosCambiados = Signal()
    _medida = Signal(object, object)

    def __init__(self, rem):
        super().__init__(rem)
        self.rem = rem
        self._ultima = time.monotonic()
        self._en_curso = self._suspendido = self._panel = self._midiendo = False
        self._anterior = None
        self._datos = {}
        self._latencias = {}
        self._mantenimiento = threading.Lock()
        self._timer = QTimer(self, interval=5000)
        self._timer.timeout.connect(self.comprobar)
        self._medida.connect(self._recibir)
        rem.estadoCambiado.connect(self.actividad)
        rem.gamingCambiado.connect(self.aplicar)
        self.aplicar()
        self._timer.start()

    @property
    def politica(self):
        return politica(self.perfil, bool(self.rem.gamingRender))

    @Property(str, notify=cambiado)
    def perfil(self):
        return self.rem.cfg['rendimiento']['perfil']

    @Property(str, notify=cambiado)
    def efectivo(self):
        return self.politica.nombre

    @Property(bool, notify=cambiado)
    def suspendido(self):
        return self._suspendido

    @Property(int, notify=cambiado)
    def fpsReposo(self):
        return self.politica.fps_reposo

    @Property(int, notify=cambiado)
    def fpsActivo(self):
        return 12 if self.politica.nombre != 'Equilibrado' else 60

    @Property('QVariantMap', notify=datosCambiados)
    def datos(self):
        return dict(self._datos, **self._latencias)

    @Slot(str, result=str)
    def guardar(self, perfil):
        if perfil not in PERFILES:
            return 'Selecciona un perfil válido.'
        if perfil == self.perfil:
            return ''
        try:
            opciones = dict(self.rem.cfg['rendimiento'], perfil=perfil)
            config.guardar(dict(self.rem.cfg, rendimiento=opciones))
        except OSError as error:
            return str(error)
        self.rem.cfg['rendimiento'] = opciones
        self.aplicar()
        if perfil == 'gaming' and not self.rem.gamingRender:
            self.rem._reposo_gaming.start()
        return ''

    def aplicar(self):
        polit = self.politica
        # Una sesión de juego conserva su permiso independiente de descarga de Ollama.
        retencion = polit.ollama if self.perfil == 'gaming' or not self.rem.gamingRender else None
        self.rem.cerebro.keep_alive = retencion if host_local(self.rem.cfg['ollama']['host']) else None
        rec = getattr(self.rem.voz, 'reconocedor', None)
        if isinstance(rec, ReconocedorFaster):
            rec.retener_s = polit.whisper_s
        self._ultima = time.monotonic()
        self._suspendido = False
        self.cambiado.emit()

    def actividad(self):
        en_curso = self.rem.enTurno or self.rem.hablando or self.rem.hablante.esperando() is True
        if en_curso or self._en_curso != en_curso:
            self.despertar()
        self._en_curso = en_curso

    @Slot()
    def despertar(self):
        self._ultima = time.monotonic()
        if self._suspendido:
            self._suspendido = False
            self.cambiado.emit()

    def comprobar(self):
        reposo = time.monotonic() - self._ultima
        polit = self.politica
        if not (self.rem.enTurno or self.rem.hablante.esperando()):
            if polit.suspender_s and not self._suspendido and reposo >= polit.suspender_s:
                self._suspendido = True
                self.cambiado.emit()
            if reposo >= polit.voz_s:
                self.rem.hablante.suspender()
        rec = getattr(self.rem.voz, 'reconocedor', None)
        if isinstance(rec, ReconocedorFaster) and rec.caducado and self._mantenimiento.acquire(blocking=False):
            def caducar():
                try:
                    rec.caducar()
                finally:
                    self._mantenimiento.release()
            threading.Thread(target=caducar, daemon=True).start()
        if self._panel:
            self.actualizar()

    @Slot(bool)
    def mostrar(self, abierto):
        self._panel = abierto
        if abierto:
            self.actualizar()

    @Slot()
    def actualizar(self):
        if self._midiendo:
            return
        self._midiendo = True

        def muestrear():
            muestra = muestra_windows()
            residentes = None
            if host_local(self.rem.cfg['ollama']['host']):
                try:
                    residentes = self.rem.cliente.residentes()
                except OllamaError:
                    pass
            self._medida.emit(muestra, residentes)

        threading.Thread(target=muestrear, daemon=True).start()

    @Slot(object, object)
    def _recibir(self, muestra, residentes):
        self._midiendo = False
        self._datos = resumir(muestra, self._anterior)
        self._anterior = muestra
        if isinstance(residentes, list):
            elegido = next((m for m in residentes if m.get('name') == self.rem.cerebro.modelo
                           or m.get('model') == self.rem.cerebro.modelo), None)
            self._datos['ollama'] = (round(elegido.get('size_vram', 0) / 2**20, 1) if elegido else 0)
            self._datos['ollama_residente'] = elegido is not None
        rec = getattr(self.rem.voz, 'reconocedor', None)
        self._datos['voz'] = self.rem.hablante.motor.vivo is True
        self._datos['whisper'] = isinstance(rec, ReconocedorFaster) and rec.residente
        self.datosCambiados.emit()

    def latencia(self, clave, segundos):
        self._latencias[clave] = None if segundos is None else round(segundos, 3)
        self.datosCambiados.emit()

    def cerrar(self):
        self._timer.stop()
        rec = getattr(self.rem.voz, 'reconocedor', None)
        if isinstance(rec, ReconocedorFaster):
            rec.cerrar()
