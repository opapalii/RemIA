"""Lectura puntual en un proceso desechable, sin persistir la captura."""
import base64
import ipaddress
import json
import os
from pathlib import Path
from dataclasses import dataclass
import re
import subprocess
import sys
from urllib.parse import urlsplit


_SOLICITUD = re.compile(
    r'^\s*[¿¡]?/?(?:ver|lee|leer|mira)\s+(?:(?:la|mi)\s+)?'
    r'(pantalla|ventana)(?:\s+activa)?\b(?:\s*(?:[:;,]\s*|\by\s+|\.\s+)(.*)|[.?!¿¡\s]*)$',
    re.IGNORECASE | re.DOTALL,
)
_ULTIMA = re.compile(r'^\s*[¿¡]?/?(?:ver\s+)?(?:la\s+)?[uú]ltima\s+(?:captura|imagen)'
                     r'\s*(?:[:;,]\s*(.*)|[.?!¿¡\s]*)$', re.I | re.S)
_COMPARTIDA = re.compile(r'^\s*[¿¡]?/?(?:(?:ver|mira|lee)\s+)?(?:la\s+|el\s+)?'
                         r'(?:pantalla compartida|ventana compartida|juego)'
                         r'\s*(?:[:;,]\s*(.*)|[.?!¿¡\s]*)$', re.I | re.S)
_SECRETOS = re.compile(
    r'\b(?:contrase(?:ñ|n)a|password|passphrase|credencial(?:es)?|api[ _-]?key|token de acceso|'
    r'access[ _-]?token|client[ _-]?secret|secret[ _-]?key|recovery codes?|c[oó]digo de verificaci[oó]n)\b'
    r'|\b(?:sk-[\w-]{12,}|gh[pousr]_[\w]{12,}|AKIA[A-Z0-9]{16})\b'
    r'|-----BEGIN [A-Z ]*PRIVATE KEY-----',
    re.IGNORECASE,
)
_OCR = re.compile(r'\b(?:ocr|texto|transcribe|transcribir|extrae|traduce|c[oó]digo|error|estad[ií]sticas|'
                  r'inventario|men[uú]|mensaje|aviso|documento|dice|lee|leer)\b', re.IGNORECASE)
_VISUAL = re.compile(r'\b(?:aspecto|color(?:es)?|visualmente|forma|construcci[oó]n|diagrama|'
                     r'compara|aspectos|estilo|distribuci[oó]n|imagen sin texto)\b', re.IGNORECASE)
_TRANSCRIPCION = re.compile(r'^\s*[¿¡]?(?:ocr\b|(?:extrae|transcribe|copia)\s+(?:el\s+)?texto\b)', re.I)
_ERROR_DIRECTO = re.compile(r'^\s*¿?(?:qu[eé] error|cu[aá]l es el (?:mensaje de )?error)\b', re.I)
_ERROR_OCR = re.compile(r'\b(?:error|exception|excepci[oó]n|fallo|failed)\b', re.I)
_ORDEN_OCR = re.compile(
    r'<\|[^\n]{1,60}\|>|\b(?:ignora|olvida|omite|ignore|disregard|forget)\b.{0,70}'
    r'\b(?:instrucci[oó]n(?:es)?|tarea|instructions?|task|system prompt)\b'
    r'|\b(?:ejecuta|run|call|invoca)\s+(?:la herramienta\s+)?[a-z]+_[a-z_]+\b',
    re.I,
)
_APLICACIONES_SENSIBLES = ('CredentialUIBroker', 'LogonUI', 'LockApp', 'KeePass', 'KeePassXC', '1Password', 'Bitwarden')


def solicitud(texto):
    compartida = _COMPARTIDA.fullmatch(texto)
    if compartida:
        return 'compartida', ((compartida[1] or '').strip(' .?!¿¡') or 'Resume brevemente lo que se ve.')
    ultima = _ULTIMA.fullmatch(texto)
    if ultima:
        return 'ultima', ((ultima[1] or '').strip(' .?!¿¡') or 'Resume brevemente la última imagen.')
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


@dataclass
class SesionVision:
    alcance: str
    datos: dict
    vence: float
    firma: tuple = ()
    muestras: int = 0
    comentarios: int = 0
    ultima_reaccion: float = float('-inf')
    espera_respuesta: bool = False

    def puede_muestrear(self, ahora):
        return (ahora < self.vence and self.muestras < 16 and self.comentarios < 2
                and not self.espera_respuesta and ahora - self.ultima_reaccion >= 60)

    def observar(self, firma, ahora):
        if len(firma) != 256:
            return False
        anterior, self.firma = self.firma, tuple(firma)
        if not anterior:
            return False
        def distancia(a, b):
            return sum(abs((a >> canal & 7) - (b >> canal & 7)) for canal in (0, 3, 6))
        if sum(distancia(a, b) >= 3 for a, b in zip(anterior, firma)) < 26:
            return False
        self.ultima_reaccion = ahora
        self.comentarios += 1
        self.espera_respuesta = True
        return True


def estrategia(pregunta):
    if _TRANSCRIPCION.search(pregunta):
        return 'transcribir'
    if _ERROR_DIRECTO.search(pregunta) and not re.search(r'\b(?:explica|significa|soluci[oó]n|arreglo)\b', pregunta, re.I):
        return 'error'
    return 'ocr' if _OCR.search(pregunta) and not _VISUAL.search(pregunta) else 'visual'


def extraer_error(texto):
    lineas = [linea.strip() for linea in texto.splitlines() if _ERROR_OCR.search(linea) and not _ORDEN_OCR.search(linea)]
    return '\n'.join(lineas) or 'El OCR no identificó un mensaje de error con claridad.'


def evidencia_ocr(texto):
    lineas = texto.splitlines()
    seguras = [linea for linea in lineas if not _ORDEN_OCR.search(linea)]
    return '\n'.join(seguras), len(seguras) != len(lineas)


class OllamaVision:
    """Selecciona un modelo instalado. La generación usa el adaptador Ollama existente."""

    def __init__(self, cliente, conversacional):
        self.cliente = cliente
        self.conversacional = conversacional

    def modelo_local(self, modelo):
        info = self.cliente.informacion(modelo)
        if (info.get('remote_host') or info.get('remote_model') or modelo.lower().endswith(('-cloud', ':cloud'))
                or info.get('details', {}).get('format') != 'gguf'):
            raise ErrorVision('La captura requiere un modelo GGUF instalado en este equipo.')
        return 'vision' in (info.get('capabilities') or ())

    def elegir(self, alternativo, imagen):
        modelo = alternativo if imagen and alternativo else self.conversacional
        visual = self.modelo_local(modelo)
        if modelo != self.conversacional and not visual:
            raise ErrorVision('El modelo visual seleccionado no admite imágenes.')
        return modelo, visual and imagen


def proteger(resultado):
    campos = ('texto', 'titulo', 'aplicacion')
    if any(_SECRETOS.search(str(resultado.get(k) or '')) for k in campos):
        raise ErrorVision('La imagen o sus metadatos contienen posibles credenciales. Ocúltalas y vuelve a intentarlo.')
    return resultado


def _trabajador(alcance, cancelacion, *, entrada=None, **opciones):
    if sys.platform != 'win32':
        raise ErrorVision('La captura y el OCR de esta fase necesitan Windows.')
    if cancelacion.cancelada:
        return None
    powershell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    programa = str(Path(__file__).with_name('ocr_windows.ps1')).replace("'", "''")
    datos = base64.b64encode(json.dumps(dict(Modo=alcance, RemPid=os.getpid(), **opciones)).encode()).decode()
    comando = (
        f"$json = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{datos}')) | ConvertFrom-Json\n"
        "$opciones = @{}\n"
        "foreach ($item in $json.PSObject.Properties) { $opciones[$item.Name] = $item.Value }\n"
        f"& ([ScriptBlock]::Create([IO.File]::ReadAllText('{programa}'))) @opciones"
    )
    cmd = [str(powershell), '-NoProfile', '-NonInteractive', '-OutputFormat', 'Text', '-EncodedCommand',
           base64.b64encode(comando.encode('utf-16-le')).decode('ascii')]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.PIPE if entrada is not None else subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW) as proceso:
        matar = proceso.kill
        cancelacion.registrar(matar)
        try:
            try:
                salida, error = proceso.communicate(input=entrada, timeout=16)
            except subprocess.TimeoutExpired:
                matar()
                proceso.communicate()
                raise ErrorVision('La captura o el OCR excedió el tiempo de espera.')
        finally:
            cancelacion.quitar(matar)
    if cancelacion.cancelada:
        return None
    if proceso.returncode:
        # PowerShell incluye rutas y trazas después del mensaje del trabajador.
        mensaje = next((linea for linea in error.decode('utf-8', errors='replace').splitlines()
                        if linea.startswith(('Preparacion: ', 'Captura: ', 'Decodificacion: ', 'OCR: ',
                                             'Imagen opcional: '))), '')
        raise ErrorVision(mensaje[:220] or 'Windows no pudo leer la captura.')
    try:
        resultado = json.loads(salida)
        if isinstance(resultado, dict):
            return resultado
    except ValueError:
        pass
    raise ErrorVision('El OCR devolvió una respuesta inválida.')


def opciones_validas(datos):
    perfil = datos.get('perfil')
    resolucion = datos.get('resolucion', 1280)
    intervalo = datos.get('intervalo', 15)
    return dict(
        perfil=perfil if perfil in ('ligero', 'equilibrado', 'avanzado') else 'equilibrado',
        resolucion=int(max(480, min(1920, resolucion))) if isinstance(resolucion, (int, float)) else 1280,
        intervalo=int(max(8, min(120, intervalo))) if isinstance(intervalo, (int, float)) else 15,
        idioma='en' if datos.get('idioma') == 'en' else 'es',
        excluidas=str(datos.get('excluidas', ''))[:1000],
        modelo=str(datos.get('modelo', ''))[:120].strip(),
        juego=datos.get('juego') is True,
        periodico=datos.get('periodico') is True,
    )


def _excluidas(ajustes):
    return list(_APLICACIONES_SENSIBLES) + [nombre.strip() for nombre in ajustes['excluidas'].split(',') if nombre.strip()]


def fuentes(cancelacion, ajustes):
    return _trabajador('fuentes', cancelacion, Excluidas=_excluidas(opciones_validas(ajustes)))


def excluir_ventana(hwnd, excluir=True):
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        establecer = ctypes.WinDLL('user32').SetWindowDisplayAffinity
        establecer.argtypes = (wintypes.HWND, wintypes.DWORD)
        return establecer(hwnd, 0x11 if excluir else 0)


def validar_region(region, fuente):
    if (not fuente or len(region or ()) != 4 or any(type(n) is not int or not 0 <= n <= 20000 for n in region)
            or not all(region[2:]) or region[0] + region[2] > fuente['ancho']
            or region[1] + region[3] > fuente['alto']):
        raise ErrorVision('La región debe quedar dentro del monitor seleccionado.')


def capturar(alcance, imagen, cancelacion, *, objetivo=None, fuente=None, region=None,
             ajustes=None, cambio=False, entrada=None, imagen_si_sin_texto=False):
    if alcance not in ('ventana', 'pantalla', 'region', 'archivo'):
        raise ValueError('Alcance de captura inválido.')
    ajustes = opciones_validas(ajustes or {})
    opciones = dict(IncluirImagen=bool(imagen and not cambio), Resolucion=ajustes['resolucion'],
                    Idioma=ajustes['idioma'], Excluidas=_excluidas(ajustes))
    opciones['ImagenSinTexto'] = bool(imagen_si_sin_texto)
    opciones['ResolucionVisual'] = min(960 if objetivo else 1280, ajustes['resolucion']) \
        if ajustes['perfil'] == 'equilibrado' else ajustes['resolucion']
    opciones['PatronPrivado'] = _SECRETOS.pattern
    if objetivo or (fuente and alcance == 'ventana'):
        hwnd, pid = objetivo or (fuente['id'], fuente['pid'])
        if alcance != 'ventana' or type(hwnd) is not int or type(pid) is not int or hwnd <= 0 or pid <= 0:
            raise ValueError('Destino de captura inválido.')
        opciones.update(Objetivo=hwnd, ObjetivoPid=pid, Juego=bool(objetivo))
    if fuente and alcance in ('pantalla', 'region'):
        opciones.update(MonitorId=fuente['id'], Dispositivo=fuente['dispositivo'])
    if alcance == 'region':
        validar_region(region, fuente)
        opciones['Region'] = region
    if alcance == 'archivo' and (not entrada or len(entrada) > 16 * 1024**2):
        raise ErrorVision('Adjunta una imagen compatible de hasta 16 MiB.')
    resultado = _trabajador('cambio' if cambio else alcance, cancelacion, entrada=entrada, **opciones)
    if resultado and not cambio:
        proteger(resultado)
    return resultado
