"""Política local de la mascota. El reloj y el azar se inyectan en las pruebas."""
import random
import time


MODOS = {'normal': 'Normal', 'concentracion': 'Concentración', 'gaming': 'Gaming'}
FRECUENCIAS = {'nunca': 'Nunca', 'espaciada': 'Espaciada', 'normal': 'Normal', 'frecuente': 'Frecuente'}
PAUSAS = {'espaciada': (85, 135, 32), 'normal': (35, 60, 15), 'frecuente': (16, 28, 8)}


def ajustes_validos(opciones):
    return {
        clave: opciones[clave] if isinstance(opciones.get(clave), str) and opciones[clave] in valores else 'normal'
        for clave, valores in (('modo', MODOS), ('frecuencia_movimiento', FRECUENCIAS),
                               ('frecuencia_interacciones', FRECUENCIAS))
    }


class Comportamiento:
    def __init__(self, opciones, reloj=time.monotonic, azar=random.uniform):
        self.opciones = opciones
        self.reloj = reloj
        self.azar = azar
        self.reiniciar()

    @property
    def normal(self):
        return self.opciones['modo'] == 'normal'

    @property
    def reacciones(self):
        return self.normal and self.opciones['frecuencia_interacciones'] != 'nunca'

    def _siguiente(self, clave, ahora):
        pausa = PAUSAS.get(self.opciones[clave])
        return ahora + self.azar(*pausa[:2]) if pausa else float('inf')

    def reiniciar(self):
        self.actividad()
        self.cerca = False
        self.frente = None
        self.ultimo_gesto = float('-inf')

    def actividad(self):
        self.ultima_actividad = ahora = self.reloj()
        self.paseo = self._siguiente('frecuencia_movimiento', ahora)
        self.idle = self._siguiente('frecuencia_interacciones', ahora)

    def estado(self, fase, detenido=False, moviendo=False):
        if detenido:
            return 'descanso'
        if fase in ('escuchando', 'pensando', 'hablando'):
            return fase
        if moviendo:
            return 'desplazamiento'
        return 'descanso' if self.reloj() - self.ultima_actividad >= 55 else 'lista'

    def cursor(self, cerca, disponible):
        entro = cerca and not self.cerca
        self.cerca = cerca
        if entro and disponible and self.normal:
            self.actividad()
            return self._gesto('cursor')
        return None

    def ventana(self, hwnd, disponible):
        cambio = hwnd and self.frente and hwnd != self.frente
        self.frente = hwnd
        return self._gesto('ventana') if cambio and disponible else None

    def _gesto(self, nombre):
        if self.reacciones:
            ahora = self.reloj()
            _, _, intervalo = PAUSAS[self.opciones['frecuencia_interacciones']]
            if ahora - self.ultimo_gesto >= intervalo:
                self.ultimo_gesto = ahora
                self.idle = self._siguiente('frecuencia_interacciones', ahora)
                return nombre
        return None

    def siguiente(self, disponible, puede_pasear):
        if not disponible or not self.normal:
            return None
        ahora = self.reloj()
        if puede_pasear and not self.cerca and ahora >= self.paseo:
            self.paseo = self._siguiente('frecuencia_movimiento', ahora)
            return 'paseo'
        if ahora >= self.idle:
            return self._gesto('idle')
        return None


def extracto(texto, limite=150, *, inicio=False):
    texto = ' '.join(texto.split())
    if len(texto) <= limite:
        return texto
    if inicio:
        parte = texto[:limite - 1]
        return (parte.rsplit(' ', 1)[0] if ' ' in parte and texto[limite - 1] != ' ' else parte) + '…'
    corte = len(texto) - limite + 1
    if texto[corte - 1] != ' ':
        corte = texto.find(' ', corte) + 1 or corte
    return '…' + texto[corte:].lstrip()
