"""Observaciones opcionales para el personaje. Solo se toman al evaluar una propuesta."""
import ctypes
from ctypes import wintypes
from datetime import datetime
import sys


PROPUESTA_PENDIENTE = '¿Consultamos si quedó algún tema pendiente?'


class Alimentacion(ctypes.Structure):
    _fields_ = [(k, ctypes.c_ubyte) for k in ('red', 'estado', 'porcentaje', 'ahorro')] + [
        ('restante', wintypes.DWORD), ('total', wintypes.DWORD)]


class Ambiente:
    def __init__(self):
        self.cpu_previa = None

    @staticmethod
    def escritorio_en_reposo():
        if sys.platform != 'win32':
            return False
        class UltimaEntrada(ctypes.Structure):
            _fields_ = [('tamano', wintypes.UINT), ('instante', wintypes.DWORD)]
        muestra = UltimaEntrada(ctypes.sizeof(UltimaEntrada), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(muestra)):
            return False
        transcurrido = (ctypes.windll.kernel32.GetTickCount() - muestra.instante) & 0xffffffff
        return transcurrido >= 90000

    def leer(self, opciones):
        datos = {}
        if opciones['reloj']:
            ahora = datetime.now()
            datos.update(hora=ahora.hour, dia=ahora.weekday())
        if sys.platform == 'win32' and opciones['equipo']:
            kernel = ctypes.windll.kernel32
            bateria = Alimentacion()
            if kernel.GetSystemPowerStatus(ctypes.byref(bateria)) and bateria.porcentaje <= 100:
                datos['bateria_baja'] = bateria.red == 0 and bateria.porcentaje <= 20
            tiempos = [ctypes.c_ulonglong() for _ in range(3)]
            if kernel.GetSystemTimes(*(ctypes.byref(t) for t in tiempos)):
                idle, sistema, usuario = (t.value for t in tiempos)
                total = sistema + usuario
                if self.cpu_previa and total > self.cpu_previa[0]:
                    datos['carga_alta'] = (idle - self.cpu_previa[1]) / (total - self.cpu_previa[0]) < .15
                self.cpu_previa = total, idle
        else:
            self.cpu_previa = None
        return datos


class Iniciativa:
    def __init__(self):
        self.ofrecidas = set()
        self.sin_respuesta = False
        self.ultima = ''

    def elegir(self, personaje, datos):
        if self.sin_respuesta or len(self.ofrecidas) >= 3 or datos.get('carga_alta'):
            return ''
        opciones = []
        if datos.get('bateria_baja'):
            opciones.append('Queda poca batería. ¿Dejamos las animaciones en bajo consumo?')
        tema = personaje.contexto[-1] if personaje.contexto else None
        por_tema = {'música': '¿Probamos a imaginar una banda sonora para esta escena?',
                    'proyectos': '¿Retomamos el proyecto del que hablábamos?',
                    'juegos': '¿Qué mecánica del juego te ha llamado la atención?'}
        if tema in por_tema:
            opciones.append(por_tema[tema])
        elif datos.get('episodios') and personaje.intereses['proyectos'] >= 8:
            opciones.append(PROPUESTA_PENDIENTE)
        if datos.get('hora', -1) in range(6, 11):
            opciones.append('Escena de mañana. ¿Qué título le pondrías al capítulo de hoy?')
        if datos.get('dia') in (5, 6):
            opciones.append('¿Improvisamos una pequeña aventura de fin de semana?')
        if datos.get('sesion_s', 0) > 3600:
            opciones.append('Llevamos un rato en esta escena. ¿Le ponemos título?')
        opciones.extend(['¿Inventamos un nombre para una constelación de píxeles?',
                         '¿Te apetece un acertijo corto?', '¿Dibujamos un personaje con tres palabras?'])
        texto = next((t for t in opciones if t not in self.ofrecidas), '')
        if texto:
            self.ofrecidas.add(texto)
            self.sin_respuesta = True
            self.ultima = texto
        return texto
