from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rem.arquitectura import EventBus
from rem.memoria import SQLiteMemoryService
from rem.personaje import BASE, Personaje
from rem.ambiente import Ambiente, Iniciativa


class PruebasPersonaje(unittest.TestCase):
    def setUp(self):
        self.t = 0
        self.bus = EventBus()
        self.rem = Personaje(self.bus, lambda: self.t, lambda: 1000)

    def test_turnos_relajacion_y_limites(self):
        for _ in range(120):
            self.bus.publicar('turno', texto='¿Seguimos con el proyecto?')
        self.assertEqual(len(self.rem.contexto), 6)
        self.assertEqual(self.rem.objetivo, 'Explorando proyectos')
        self.assertEqual(self.rem.emocion, 'cansancio')
        self.assertEqual(self.rem.niveles['curiosidad'], 100)
        self.t += 300
        self.bus.publicar('fase', fase='escuchando')
        self.assertEqual(self.rem.actividad, 'Escuchando')
        self.assertEqual(self.rem.niveles['curiosidad'], (100 + BASE['curiosidad']) / 2)

    def test_sqlite_reabre_sin_incluir_texto_en_recuerdos(self):
        with TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'memoria.db'
            self.bus.publicar('turno', texto='Mi proyecto secreto se llama Albatros')
            with SQLiteMemoryService(ruta) as memoria:
                memoria.guardar_personaje(self.rem.guardar())
                self.assertEqual(memoria.listar_recuerdos(), [])
            nuevo = Personaje(EventBus(), lambda: 0, lambda: 1000)
            with SQLiteMemoryService(ruta) as memoria:
                estado = memoria.estado_personaje()
                self.assertNotIn('Albatros', str(estado))
                nuevo.restaurar(estado)
            self.assertEqual(nuevo.objetivo, self.rem.objetivo)
            self.assertEqual(nuevo.niveles, self.rem.niveles)
            self.assertFalse(nuevo.contexto)

    def test_reposo_entre_sesiones(self):
        self.bus.publicar('turno', texto='¿Un juego?')
        guardado = self.rem.guardar()
        nuevo = Personaje(EventBus(), lambda: 0, lambda: 1300)
        nuevo.restaurar(guardado)
        self.assertEqual(nuevo.niveles['energia'], (BASE['energia'] + guardado['niveles']['energia']) / 2)
        self.assertEqual(nuevo.objetivo, self.rem.objetivo)

    def test_estado_antiguo_o_fuera_de_rango(self):
        self.rem.restaurar({'niveles': {'energia': 200, 'curiosidad': True},
                            'intereses': 'desconocido'})
        self.assertEqual(self.rem.niveles, BASE)

    def test_propuestas_limitadas_y_sin_insistencia(self):
        i = Iniciativa()
        self.assertEqual(Ambiente().leer(dict(reloj=False, equipo=False)), {})
        self.assertFalse(i.elegir(self.rem, {'carga_alta': True}))
        distintas = set()
        for _ in range(3):
            distintas.add(i.elegir(self.rem, {}))
            self.assertFalse(i.elegir(self.rem, {}))
            i.sin_respuesta = False
        self.assertEqual(len(distintas), 3)
        self.assertFalse(i.elegir(self.rem, {}))
