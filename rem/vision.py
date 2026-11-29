"""Lectura puntual en un proceso desechable, sin persistir la captura."""
import base64
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit


_SOLICITUD = re.compile(
    r'^\s*[¿¡]?/?(?:ver|lee|leer|mira)\s+(?:(?:la|mi)\s+)?'
    r'(pantalla|ventana)(?:\s+activa)?\b(?:\s*(?:[:;,]\s*|\by\s+|\.\s+)(.*)|[.?!¿¡\s]*)$',
    re.IGNORECASE | re.DOTALL,
)


def solicitud(texto):
    coincidencia = _SOLICITUD.fullmatch(texto)
    if not coincidencia:
        return None
    alcance, pregunta = coincidencia.groups()
    return alcance.lower(), ((pregunta or '').strip(' .?!¿¡') or 'Resume brevemente lo relevante de la captura.')


def host_local(host):
    try:
        url = urlsplit(host)
        return (url.scheme in ('http', 'https') and url.username is None and not url.query
                and not url.fragment and url.path in ('', '/') and ipaddress.ip_address(url.hostname).is_loopback)
    except (ValueError, TypeError):
        return False


class ErrorVision(RuntimeError):
    pass


def capturar(alcance, imagen, cancelacion, *, objetivo=None):
    if sys.platform != 'win32':
        raise ErrorVision('La captura y el OCR de esta fase necesitan Windows.')
    if alcance not in ('ventana', 'pantalla'):
        raise ValueError('Alcance de captura inválido.')
    if cancelacion.cancelada:
        return None
    if objetivo is not None:
        hwnd, pid = objetivo
        if alcance != 'ventana' or type(hwnd) is not int or type(pid) is not int or hwnd <= 0 or pid <= 0:
            raise ValueError('Destino Gaming inválido.')
    powershell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    programa = Path(__file__).with_name('ocr_windows.ps1').read_text(encoding='utf-8-sig')
    incluir = ' -IncluirImagen' if imagen else ''
    comando = f"& {{\n{programa}\n}} -Modo {alcance} -RemPid {os.getpid()}{incluir}"
    if objetivo:
        comando += f' -Objetivo {hwnd} -ObjetivoPid {pid}'
    # EncodedCommand conserva las comillas del código fijo del paquete en Windows.
    cmd = [str(powershell), '-NoProfile', '-NonInteractive', '-EncodedCommand',
           base64.b64encode(comando.encode('utf-16-le')).decode('ascii')]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW) as proceso:
        fin = time.monotonic() + 16
        while True:
            if cancelacion.cancelada or time.monotonic() >= fin:
                proceso.kill()
                proceso.communicate()
                if cancelacion.cancelada:
                    return None
                raise ErrorVision('La captura o el OCR excedió el tiempo de espera.')
            try:
                salida, error = proceso.communicate(timeout=.15)
                break
            except subprocess.TimeoutExpired:
                pass
    if proceso.returncode:
        # PowerShell incluye rutas y trazas después del mensaje del trabajador.
        mensaje = error.decode('utf-8', errors='replace').splitlines()
        raise ErrorVision((mensaje[0].strip() if mensaje else 'Windows no pudo leer la captura.')[:220])
    try:
        resultado = json.loads(salida)
        return {k: resultado.get(k, '') for k in ('texto', 'aplicacion', 'titulo', 'imagen',
                                                 'ms', 'ancho', 'alto', 'cpu_ms', 'pico_mib', 'idioma')}
    except (ValueError, AttributeError):
        raise ErrorVision('El OCR devolvió una respuesta inválida.') from None
