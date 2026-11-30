"""Estado narrativo local. Solo conserva categorías, nunca el texto de un turno."""
from collections import deque
import re
import time

from .texto import sin_acentos


TEMAS = {
    'música': r'\b(musica|cancion|canciones|disco)\b',
    'proyectos': r'\b(proyecto|programar|codigo|programacion)\b',
    'juegos': r'\b(juego|juegos|videojuego|partida)\b',
}
BASE = {'energia': 65, 'curiosidad': 45, 'concentracion': 35}
ACTIVIDADES = {'pensando': 'Ordenando ideas', 'hablando': 'Conversando',
               'escuchando': 'Escuchando', 'lista': 'En reposo'}


class Personaje:
    def __init__(self, bus, reloj=time.monotonic, calendario=time.time):
        self.reloj = reloj
        self.calendario = calendario
        self.reiniciar()
        bus.suscribir('turno', self.turno)
        bus.suscribir('fase', self.fase)
        bus.suscribir('pauta', self.pauta)
        bus.suscribir('sesion', self.sesion)

    def reiniciar(self):
        self.ultima = self.reloj()
        self.niveles = dict(BASE)
        self.intereses = dict.fromkeys(TEMAS, 0)
        self.contexto = deque(maxlen=6)
        self.actividad = ACTIVIDADES['lista']
        self.emocion = 'neutral'

    def evolucionar(self):
        ahora = self.reloj()
        factor = 0.5 ** (max(0, ahora - self.ultima) / 300)
        self.ultima = ahora
        for clave, base in BASE.items():
            self.niveles[clave] = base + (self.niveles[clave] - base) * factor

    def turno(self, evento):
        self.evolucionar()
        texto = sin_acentos(evento.datos['texto'][:1000])
        tema = next((t for t, patron in TEMAS.items() if re.search(patron, texto)), 'charla')
        self.contexto.append(tema)
        if tema in self.intereses:
            for t in TEMAS:
                self.intereses[t] = self.intereses[t] * .9 + (10 if t == tema else 0)
        for clave, delta in [('energia', -2), ('curiosidad', 6 if '?' in texto else 2),
                             ('concentracion', 5 if tema == 'proyectos' else 1)]:
            self.niveles[clave] = max(0, min(100, self.niveles[clave] + delta))
        if self.niveles['energia'] < 25:
            self.emocion = 'cansancio'
        elif re.search(r'\b(no entiendo|me confunde)\b', texto):
            self.emocion = 'confusion'
        elif self.niveles['curiosidad'] > 70 and tema != 'charla':
            self.emocion = 'entusiasmo'
        elif '?' in texto:
            self.emocion = 'curiosidad'
        else:
            self.emocion = 'concentracion' if tema == 'proyectos' else 'pensativa'

    def fase(self, evento):
        self.evolucionar()
        self.actividad = ACTIVIDADES.get(evento.datos['fase'], 'En pausa')

    def pauta(self, evento):
        self.emocion = evento.datos['estado']

    def sesion(self, evento):
        self.contexto.clear()
        self.actividad = 'En reposo' if evento.datos['abierta'] else 'Descanso'

    @property
    def objetivo(self):
        tema = max(self.intereses, key=self.intereses.get)
        return 'Explorando ' + tema if self.intereses[tema] >= 8 else 'En reposo'

    def guardar(self):
        self.evolucionar()
        return dict(niveles=dict(self.niveles), intereses=dict(self.intereses), instante=int(self.calendario()))

    def restaurar(self, datos):
        if not isinstance(datos, dict):
            return
        for grupo, destino in [('niveles', self.niveles), ('intereses', self.intereses)]:
            valores = datos.get(grupo)
            if isinstance(valores, dict):
                for clave in destino:
                    valor = valores.get(clave)
                    if type(valor) in (float, int) and 0 <= valor <= 100:
                        destino[clave] = valor
        instante = datos.get('instante')
        if type(instante) is int and 0 <= instante <= self.calendario():
            self.ultima = self.reloj() - max(0, int(self.calendario()) - instante)
            self.evolucionar()
