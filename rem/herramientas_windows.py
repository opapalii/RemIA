"""Adaptador Windows sin dependencias adicionales ni comandos construidos con texto del usuario."""
import ctypes as c
from ctypes import wintypes as w
import json
import math
import os
from pathlib import Path
import subprocess
import time
from uuid import UUID


_INVENTARIO = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$os = Get-CimInstance Win32_OperatingSystem
$cpu = @(Get-CimInstance Win32_Processor)
$termica = @(Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue |
    ForEach-Object { [Math]::Round($_.CurrentTemperature / 10 - 273.15, 1) })
@{
  cpu = @($cpu | Select-Object -ExpandProperty Name)
  cpu_carga_pct = ($cpu | Measure-Object -Property LoadPercentage -Average).Average
  gpu = @(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name)
  ram_total_mib = [Math]::Round($os.TotalVisibleMemorySize / 1024)
  ram_disponible_mib = [Math]::Round($os.FreePhysicalMemory / 1024)
  actividad_s = [int]((Get-Date) - $os.LastBootUpTime).TotalSeconds
  bateria_pct = (Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue |
      Select-Object -First 1 -ExpandProperty EstimatedChargeRemaining)
  discos = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object {
    @{ unidad = $_.DeviceID; total_gib = [Math]::Round($_.Size / 1GB, 1); libre_gib = [Math]::Round($_.FreeSpace / 1GB, 1) }
  })
  zonas_acpi_c = $termica
} | ConvertTo-Json -Depth 4 -Compress
"""


def _sistema():
    return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"


def _proceso(argv, timeout):
    return subprocess.run(argv, capture_output=True, check=True, timeout=timeout,
                          encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW).stdout


def inventario():
    sistema = _sistema()
    ps = sistema / "WindowsPowerShell/v1.0/powershell.exe"
    datos = json.loads(_proceso([str(ps), "-NoProfile", "-NonInteractive", "-Command", _INVENTARIO], 12))
    datos["temperaturas_gpu"] = []
    datos["temperatura_cpu_c"] = None
    nvidia = sistema / "nvidia-smi.exe"
    if nvidia.is_file():
        try:
            salida = _proceso([str(nvidia), "--query-gpu=name,temperature.gpu,memory.total,utilization.gpu,memory.used",
                               "--format=csv,noheader,nounits"], 4)
            for linea in salida.splitlines():
                columnas = [v.strip() for v in linea.rsplit(",", 4)]
                if len(columnas) != 5:
                    continue
                nombre, valor, memoria, carga, usada = columnas
                try:
                    grados = float(valor.strip())
                except ValueError:
                    continue
                if math.isfinite(grados):
                    numeros = {k: int(v) if v.isascii() and v.isdecimal() else None
                               for k, v in (("vram_mib", memoria), ("carga_pct", carga), ("vram_usada_mib", usada))}
                    datos["temperaturas_gpu"].append(dict(gpu=nombre, c=grados, **numeros))
        except (OSError, subprocess.SubprocessError):
            pass
    return datos


def _api(dll, nombre, resultado, *argumentos):
    f = getattr(dll, nombre)
    f.argtypes, f.restype = argumentos, resultado
    return f


def ventanas():
    """Metadatos de ventanas de aplicaciones del escritorio actual."""
    user, kernel, dwm = c.windll.user32, c.windll.kernel32, c.windll.dwmapi
    visible = _api(user, "IsWindowVisible", w.BOOL, w.HWND)
    estilo = _api(user, "GetWindowLongW", w.LONG, w.HWND, c.c_int)
    titulo = _api(user, "GetWindowTextW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
    proceso = _api(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
    clase = _api(user, "GetClassNameW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
    atributo = _api(dwm, "DwmGetWindowAttribute", w.LONG, w.HWND, w.DWORD, c.c_void_p, w.DWORD)
    abrir = _api(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
    cerrar = _api(kernel, "CloseHandle", w.BOOL, w.HANDLE)
    imagen = _api(kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD,
                  w.LPWSTR, c.POINTER(w.DWORD))
    callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    enumerar = _api(user, "EnumWindows", w.BOOL, callback, w.LPARAM)
    resultado = []

    @callback
    def visita(hwnd, _):
        if not visible(hwnd) or estilo(hwnd, -20) & 0x80:
            return True
        oculto = w.DWORD()
        if atributo(hwnd, 14, c.byref(oculto), c.sizeof(oculto)) == 0 and oculto.value:
            return True
        texto, tipo, pid = c.create_unicode_buffer(257), c.create_unicode_buffer(128), w.DWORD()
        if not titulo(hwnd, texto, len(texto)):
            return True
        clase(hwnd, tipo, len(tipo))
        proceso(hwnd, c.byref(pid))
        if pid.value == os.getpid() or tipo.value in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}:
            return True
        handle = abrir(0x1000, False, pid.value)
        if handle:
            ruta = c.create_unicode_buffer(1024)
            try:
                disponible = imagen(handle, 0, ruta, c.byref(w.DWORD(len(ruta))))
            finally:
                cerrar(handle)
            if disponible:
                limpio = "".join(ch if ch.isprintable() else " " for ch in texto.value)
                resultado.append({"id": hwnd, "pid": pid.value, "titulo": " ".join(limpio.split()),
                                  "aplicacion": Path(ruta.value).stem})
        return True

    enumerar(visita, 0)
    return resultado


def ventana_activa():
    return _api(c.windll.user32, "GetForegroundWindow", w.HWND)()


def cambiar_ventana(ventana, accion):
    if ventana not in ventanas():
        return False, False, "La ventana cambió durante la confirmación."
    user, hwnd = c.windll.user32, ventana["id"]
    if accion == "cerrar":
        pedir_cierre = _api(user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        existe = _api(user, "IsWindow", w.BOOL, w.HWND)
        if not pedir_cierre(hwnd, 0x0010, 0, 0):
            return False, False, "Windows rechazó la petición de cierre."
        for _ in range(25):
            if not existe(hwnd):
                return True, True, "La ventana se ha cerrado."
            time.sleep(0.04)
        return False, False, "La ventana sigue abierta. Puede que la aplicación pida guardar cambios."
    minimizar = _api(user, "IsIconic", w.BOOL, w.HWND)
    maximizar = _api(user, "IsZoomed", w.BOOL, w.HWND)
    mostrar = _api(user, "ShowWindowAsync", w.BOOL, w.HWND, c.c_int)

    desde_minimizada = bool(minimizar(hwnd))

    def comprobado():
        if accion == "minimizar":
            return bool(minimizar(hwnd))
        if accion == "maximizar":
            return bool(maximizar(hwnd))
        return not minimizar(hwnd) and (desde_minimizada or not maximizar(hwnd))

    if comprobado():
        return True, True, "La ventana ya está en ese estado."
    if not mostrar(hwnd, {"minimizar": 6, "maximizar": 3, "restaurar": 9}[accion]):
        return False, False, "Windows rechazó el cambio de ventana."
    for _ in range(15):
        if comprobado():
            return True, True, "Estado de la ventana actualizado."
        time.sleep(0.04)
    return True, False, "Windows recibió la petición de ventana. No se pudo comprobar el cambio."


def multimedia(accion):
    tecla = {"alternar": 0xB3, "siguiente": 0xB0, "anterior": 0xB1}[accion]
    evento = _api(c.windll.user32, "keybd_event", None, w.BYTE, w.BYTE, w.DWORD, w.WPARAM)
    evento(tecla, 0, 0, 0)
    evento(tecla, 0, 2, 0)


_REPRODUCCION = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$m = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$p = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Esperar($operacion, $tipo) {
    $tarea = $asTask.MakeGenericMethod($tipo).Invoke($null, @($operacion))
    if (!$tarea.Wait(1800)) { throw 'WinRT timeout' }
    $tarea.Result
}
$sesion = (Esperar ($m::RequestAsync()) $m).GetCurrentSession()
if (!$sesion) { @{ disponible = $false } | ConvertTo-Json -Compress; exit }
function Estado {
    $datos = Esperar ($sesion.TryGetMediaPropertiesAsync()) $p
    @{ titulo = $datos.Title; artista = $datos.Artist; album = $datos.AlbumTitle;
       estado = $sesion.GetPlaybackInfo().PlaybackStatus.ToString() }
}
$antes = Estado
$despues = $antes
$verificado = $accion -eq 'consultar'
if ($accion -ne 'consultar') {
    $solicitud = switch ($accion) {
        'reproducir' { $sesion.TryPlayAsync() }
        'pausar' { $sesion.TryPauseAsync() }
        'siguiente' { $sesion.TrySkipNextAsync() }
        'anterior' { $sesion.TrySkipPreviousAsync() }
    }
    if (Esperar $solicitud ([bool])) {
        for ($i = 0; $i -lt 6; $i++) {
            $despues = Estado
            $verificado = switch ($accion) {
                'reproducir' { $despues.estado -eq 'Playing' }
                'pausar' { $despues.estado -eq 'Paused' }
                default {
                    $despues.titulo -and ($antes.titulo -ne $despues.titulo -or
                        $antes.artista -ne $despues.artista -or $antes.album -ne $despues.album)
                }
            }
            if ($verificado) { break }
            Start-Sleep -Milliseconds 100
        }
    }
}
$despues.disponible = $true
$despues.verificado = [bool]$verificado
$despues | ConvertTo-Json -Compress
"""


def reproduccion(accion):
    inicio = {k: "$accion = '" + k + "'\n" for k in ("consultar", "reproducir", "pausar", "siguiente", "anterior")}
    exe = _sistema() / "WindowsPowerShell/v1.0/powershell.exe"
    return json.loads(_proceso([str(exe), "-NoProfile", "-NonInteractive", "-Command",
                                inicio[accion] + _REPRODUCCION], 7))


def _guid(valor):
    return (c.c_byte * 16).from_buffer_copy(UUID(valor).bytes_le)


def volumen(accion, nivel=None):
    """Consulta y cambia el volumen maestro del dispositivo multimedia predeterminado."""
    ole = c.windll.ole32
    iniciar = _api(ole, "CoInitializeEx", w.LONG, c.c_void_p, w.DWORD)
    crear = _api(ole, "CoCreateInstance", w.LONG, c.c_void_p, c.c_void_p, w.DWORD,
                 c.c_void_p, c.POINTER(c.c_void_p))

    def revisar(hr):
        if hr < 0:
            raise OSError(f"Core Audio devolvió 0x{hr & 0xffffffff:08x}")

    def metodo(objeto, indice, resultado, *tipos):
        tabla = c.cast(objeto, c.POINTER(c.POINTER(c.c_void_p)))[0]
        return c.WINFUNCTYPE(resultado, c.c_void_p, *tipos)(tabla[indice])

    enumerador, dispositivo, control = (c.c_void_p() for _ in range(3))
    revisar(iniciar(None, 0))
    try:
        revisar(crear(_guid("BCDE0395-E52F-467C-8E3D-C4579291692E"), None, 23,
                      _guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), c.byref(enumerador)))
        revisar(metodo(enumerador, 4, w.LONG, c.c_int, c.c_int, c.POINTER(c.c_void_p))(
            enumerador, 0, 1, c.byref(dispositivo)))
        revisar(metodo(dispositivo, 3, w.LONG, c.c_void_p, w.DWORD, c.c_void_p, c.POINTER(c.c_void_p))(
            dispositivo, _guid("5CDF2C82-841E-4546-9722-0CF74078229A"), 23, None, c.byref(control)))
        if accion == "fijar":
            revisar(metodo(control, 7, w.LONG, c.c_float, c.c_void_p)(control, nivel / 100, None))
        if accion in ("silenciar", "activar"):
            revisar(metodo(control, 14, w.LONG, w.BOOL, c.c_void_p)(control, accion == "silenciar", None))
        valor, silencio = c.c_float(), w.BOOL()
        revisar(metodo(control, 9, w.LONG, c.POINTER(c.c_float))(control, c.byref(valor)))
        revisar(metodo(control, 15, w.LONG, c.POINTER(w.BOOL))(control, c.byref(silencio)))
        return {"nivel": round(valor.value * 100), "silenciado": bool(silencio.value)}
    finally:
        for objeto in (control, dispositivo, enumerador):
            if objeto:
                metodo(objeto, 2, w.ULONG)(objeto)
        ole.CoUninitialize()
