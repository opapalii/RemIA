"""Geometría del escritorio de Windows. No lee títulos, imágenes ni contenido."""
import ctypes
from ctypes import wintypes
import os

from PySide6.QtCore import QPoint, QRect


def limitar(posicion, tamano, area):
    return QPoint(
        max(area.x(), min(posicion.x(), area.right() - tamano.width() + 1)),
        max(area.y(), min(posicion.y(), area.bottom() - tamano.height() + 1)),
    )


def escalar_rectangulo(rect, origen, destino, factor):
    x = destino.x() + (rect.x() - origen.x()) / factor
    y = destino.y() + (rect.y() - origen.y()) / factor
    return QRect(round(x), round(y), round(rect.width() / factor), round(rect.height() / factor))


def posicion_inicial(coordenadas, tamano, area):
    if (isinstance(coordenadas, list) and len(coordenadas) == 2
            and all(type(v) is int and abs(v) < 100000 for v in coordenadas)):
        punto = area.topLeft() + QPoint(*coordenadas)
    else:
        punto = QPoint(area.right() - tamano.width() - 18, area.bottom())
    return limitar(punto, tamano, area)


def cubre_monitor(rect, monitor):
    tolerancia = 2
    return rect.adjusted(-tolerancia, -tolerancia, tolerancia, tolerancia).contains(monitor)


def borde_superior(ventanas, centro, alto_minimo, suelo):
    delante = []
    for identificador, rect in ventanas.items():
        if rect.left() <= centro <= rect.right() and alto_minimo <= rect.top() <= suelo:
            if not any(otra.top() <= rect.top() <= otra.bottom() for otra in delante):
                return identificador
        if rect.left() <= centro <= rect.right():
            delante.append(rect)
    return None


class EscritorioWindows:
    """Consulta puntual, sin hooks, en las coordenadas físicas de Win32."""

    class Monitor(ctypes.Structure):
        _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                    ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD),
                    ('szDevice', wintypes.WCHAR * 32)]

    def __init__(self):
        u = ctypes.WinDLL('user32')
        self.dwm = ctypes.WinDLL('dwmapi').DwmGetWindowAttribute
        self.dwm.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
        self.enum_cb = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.EnumWindows.argtypes = (self.enum_cb, wintypes.LPARAM)
        u.GetForegroundWindow.restype = wintypes.HWND
        u.GetShellWindow.restype = wintypes.HWND
        for nombre in ('IsWindowVisible', 'IsIconic', 'IsZoomed'):
            getattr(u, nombre).argtypes = (wintypes.HWND,)
        u.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        u.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        u.MonitorFromPoint.argtypes = (wintypes.POINT, wintypes.DWORD)
        u.MonitorFromPoint.restype = wintypes.HANDLE
        u.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
        u.MonitorFromWindow.restype = wintypes.HANDLE
        u.GetMonitorInfoW.argtypes = (wintypes.HANDLE, ctypes.POINTER(self.Monitor))
        u.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        self.u = u
        self.pid = os.getpid()

    @staticmethod
    def rect(r):
        return QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)

    def monitor(self, handle):
        info = self.Monitor()
        info.cbSize = ctypes.sizeof(info)
        return info if self.u.GetMonitorInfoW(handle, ctypes.byref(info)) else None

    def marco(self, hwnd):
        r = wintypes.RECT()
        if self.dwm(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
            if not self.u.GetWindowRect(hwnd, ctypes.byref(r)):
                return QRect()
        return self.rect(r)

    def visible(self, hwnd):
        if not hwnd or not self.u.IsWindowVisible(hwnd) or self.u.IsIconic(hwnd):
            return False
        pid = wintypes.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == self.pid or hwnd == self.u.GetShellWindow():
            return False
        clase = ctypes.create_unicode_buffer(32)
        self.u.GetClassNameW(hwnd, clase, len(clase))
        if clase.value in ('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'):
            return False
        oculta = wintypes.DWORD()
        self.dwm(hwnd, 14, ctypes.byref(oculta), ctypes.sizeof(oculta))
        return not oculta.value

    def pantalla_completa(self, pantalla):
        hwnd = self.u.GetForegroundWindow()
        if not self.visible(hwnd) or self.u.IsZoomed(hwnd):
            return False
        info = self.monitor(self.u.MonitorFromWindow(hwnd, 2))
        if not info:
            return False
        rect = self.rect(info.rcMonitor)
        return rect.topLeft() == pantalla.geometry().topLeft() and cubre_monitor(self.marco(hwnd), rect)

    def primer_plano(self):
        hwnd = self.u.GetForegroundWindow()
        return hwnd if self.visible(hwnd) else None

    def ventanas(self, pantalla):
        resultado = {}
        area = pantalla.geometry()
        info = self.monitor(self.u.MonitorFromPoint(wintypes.POINT(area.x(), area.y()), 2))
        if not info:
            return resultado
        monitor = self.rect(info.rcMonitor)

        @self.enum_cb
        def agregar(hwnd, _):
            if self.visible(hwnd):
                rect = self.marco(hwnd)
                if rect.width() >= 100 and rect.height() >= 80 and rect.intersects(monitor):
                    resultado[hwnd] = escalar_rectangulo(rect, monitor, area, pantalla.devicePixelRatio())
            return True

        self.u.EnumWindows(agregar, 0)
        return resultado

    def posicion(self, hwnd, pantalla):
        if not self.visible(hwnd):
            return None
        area = pantalla.geometry()
        info = self.monitor(self.u.MonitorFromPoint(wintypes.POINT(area.x(), area.y()), 2))
        if info is None:
            return None
        monitor = self.rect(info.rcMonitor)
        rect = self.marco(hwnd)
        if rect.intersects(monitor):
            return escalar_rectangulo(rect, monitor, area, pantalla.devicePixelRatio())
        return None
