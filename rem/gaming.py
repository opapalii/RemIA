"""Detección local de sesiones y registro del atajo de Windows."""
import ctypes as c
from ctypes import wintypes as w
import os
import re
import time

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from .herramientas_windows import _api


RENDER = ("reducido", "suspendido")
_MOD = {"Alt": 1, "Ctrl": 2, "Shift": 4}


def atajo(texto):
    partes = [p.strip() for p in texto.split("+")]
    mods, tecla = partes[:-1], partes[-1].upper()
    if (not {"Ctrl", "Alt"}.intersection(mods) or len(set(mods)) != len(mods)
            or any(m not in _MOD for m in mods) or not re.fullmatch(r"[A-Z0-9]|F(?:[1-9]|1[01])", tecla)):
        raise ValueError("Usa Ctrl o Alt, más una letra, un número o F1–F11. Ejemplo: Ctrl+Alt+F9.")
    codigo = 0x6F + int(tecla[1:]) if len(tecla) > 1 else ord(tecla)
    return "+".join([m for m in ("Ctrl", "Alt", "Shift") if m in mods] + [tecla]), sum(_MOD[m] for m in mods), codigo


def perfiles_validos(perfiles):
    if not isinstance(perfiles, list) or len(perfiles) > 30:
        raise ValueError("Puedes configurar hasta 30 perfiles de juego.")
    salida = {}
    for p in perfiles:
        if not isinstance(p, dict):
            raise ValueError("Perfil de juego inválido.")
        exe, nombre = p.get("exe"), p.get("nombre")
        if (not isinstance(exe, str) or not re.fullmatch(r"[\w .()-]{1,76}\.exe", exe, re.I)
                or not isinstance(nombre, str) or not nombre.strip() or len(nombre) > 60 or not nombre.isprintable()):
            raise ValueError("Cada perfil necesita un nombre y un ejecutable, por ejemplo juego.exe.")
        exe = exe.casefold()
        if exe in salida:
            raise ValueError(f"Ya hay un perfil para {exe}.")
        render = p.get("render", "suspendido")
        if render not in RENDER:
            raise ValueError("Elige un modo de renderizado válido.")
        preferencias = {k: p.get(k, False) for k in ("memoria", "vision", "liberar")}
        if any(type(v) is not bool for v in preferencias.values()):
            raise ValueError("Las preferencias del juego deben ser interruptores válidos.")
        salida[exe] = dict(exe=exe, nombre=nombre.strip(), render=render, **preferencias)
    return salida


class _Proceso(c.Structure):
    _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD),
                ("heap", c.c_size_t), ("module", w.DWORD), ("threads", w.DWORD),
                ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD),
                ("exe", w.WCHAR * 260)]


class Windows:
    def __init__(self):
        kernel = c.WinDLL("kernel32", use_last_error=True)
        user = c.WinDLL("user32", use_last_error=True)
        self.snapshot = _api(kernel, "CreateToolhelp32Snapshot", w.HANDLE, w.DWORD, w.DWORD)
        self.primero = _api(kernel, "Process32FirstW", w.BOOL, w.HANDLE, c.POINTER(_Proceso))
        self.siguiente = _api(kernel, "Process32NextW", w.BOOL, w.HANDLE, c.POINTER(_Proceso))
        self.cerrar = _api(kernel, "CloseHandle", w.BOOL, w.HANDLE)
        self.frente = _api(user, "GetForegroundWindow", w.HWND)
        self.visible = _api(user, "IsWindowVisible", w.BOOL, w.HWND)
        self.pid = _api(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
        self.registrar = _api(user, "RegisterHotKey", w.BOOL, w.HWND, c.c_int, w.UINT, w.UINT)
        self.quitar = _api(user, "UnregisterHotKey", w.BOOL, w.HWND, c.c_int)

    def procesos(self, perfiles):
        handle = self.snapshot(2, 0)
        if handle == c.c_void_p(-1).value:
            raise c.WinError(c.get_last_error())
        try:
            p = _Proceso()
            p.size = c.sizeof(p)
            hallados = {}
            hay = self.primero(handle, c.byref(p))
            while hay:
                exe = p.exe.casefold()
                if exe in perfiles and p.pid != os.getpid():
                    hallados[p.pid] = exe
                hay = self.siguiente(handle, c.byref(p))
            if c.get_last_error() != 18:  # ERROR_NO_MORE_FILES
                raise c.WinError(c.get_last_error())
            return hallados
        finally:
            self.cerrar(handle)

    def ventana_activa(self):
        hwnd = self.frente()
        pid = w.DWORD()
        if hwnd and self.visible(hwnd):
            self.pid(hwnd, c.byref(pid))
        return hwnd, pid.value


class Sesiones:
    def __init__(self):
        self.actual = None
        self.inicio = None
        self.ultima = None
        self._pid = None

    @property
    def pid(self):
        return self._pid

    def actualizar(self, procesos, pid, ahora):
        frente = procesos.get(pid)
        anterior = self.actual
        if frente:
            self.actual, self._pid = frente, pid
        elif procesos.get(self._pid) != anterior:
            self.actual, self._pid = None, None
        if self.actual != anterior:
            if anterior:
                self.ultima = anterior, max(0, int(ahora - self.inicio))
            self.inicio = ahora if self.actual else None
        return self.actual != anterior


class AtajoWindows(QAbstractNativeEventFilter):
    ID = 0x5241

    def __init__(self, windows, al_pulsar):
        super().__init__()
        self.windows, self.al_pulsar = windows, al_pulsar
        self.activo = None
        QGuiApplication.instance().installNativeEventFilter(self)

    def aplicar(self, combinacion):
        if combinacion == self.activo:
            return True
        anterior = self.activo
        if anterior:
            self.windows.quitar(None, self.ID)
        self.activo = None
        if combinacion:
            _, mods, tecla = atajo(combinacion)
            if not self.windows.registrar(None, self.ID, mods | 0x4000, tecla):
                if anterior:
                    self.aplicar(anterior)
                return False
        self.activo = combinacion
        return True

    def nativeEventFilter(self, tipo, mensaje):
        if self.activo and tipo in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            msg = w.MSG.from_address(int(mensaje))
            if not msg.hWnd and msg.message == 0x0312 and msg.wParam == self.ID:
                self.al_pulsar()
                return True, 0
        return False, 0

    def cerrar(self):
        self.aplicar(None)
        QGuiApplication.instance().removeNativeEventFilter(self)


class Gaming(QObject):
    cambiado = Signal()
    hablar = Signal()

    def __init__(self, parent=None, windows=None):
        super().__init__(parent)
        self.windows = windows or Windows()
        self.sesiones = Sesiones()
        self.perfiles = {}
        self.error = ""
        self.atajo = AtajoWindows(self.windows, self._hablar)
        self.timer = QTimer(self, interval=2500)
        self.timer.timeout.connect(self.comprobar)

    @property
    def perfil(self):
        return self.perfiles.get(self.sesiones.actual)

    def configurar(self, opciones):
        perfiles = perfiles_validos(opciones["perfiles"])
        tecla = atajo(opciones["atajo"])[0]
        vigentes = perfiles if opciones["activado"] else {}
        if not self.atajo.aplicar(tecla if vigentes else None):
            raise ValueError("Windows no pudo reservar el atajo. Prueba otra combinación.")
        self.perfiles = vigentes
        if self.perfiles:
            self.timer.start()
            self.comprobar()
        else:
            self.timer.stop()
            self.sesiones.actualizar({}, None, time.monotonic())
            self.error = ""
        self.cambiado.emit()

    def comprobar(self):
        try:
            procesos = self.windows.procesos(self.perfiles)
            _, pid = self.windows.ventana_activa()
        except OSError:
            if not self.error:
                self.error = "Windows no pudo comprobar los procesos."
                self.cambiado.emit()
            return
        habia_error, self.error = self.error, ""
        cambio = self.sesiones.actualizar(procesos, pid, time.monotonic())
        if cambio or habia_error:
            self.cambiado.emit()

    def objetivo(self):
        if not self.perfil:
            return None
        hwnd, pid = self.windows.ventana_activa()
        return (hwnd, pid) if hwnd and pid == self.sesiones.pid else None

    def _hablar(self):
        if self.perfiles:
            self.comprobar()
            if self.objetivo():
                self.hablar.emit()

    def cerrar(self):
        self.timer.stop()
        self.atajo.cerrar()
