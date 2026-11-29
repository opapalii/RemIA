from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rem.arquitectura import EventBus
from rem.memoria import SQLiteMemoryService
from rem.personaje import BASE, Personaje


class PruebasPersonaje(unittest.TestCase):
    def setUp(self):
        self.t = 0
        self.bus = EventBus()
        self.rem = Personaje(self.bus, lambda: self.t)

    def test_turnos_relajacion_y_limites(self):
        for _ in range(120):
            self.bus.publicar('turno', texto='¿Seguimos con el proyecto?')
        self.assertEqual(len(self.rem.contexto), 6)
        self.assertEqual(self.rem.objetivo, 'Explorando proyectos')
        self.assertEqual(self.rem.emocion, 'curiosidad')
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
            nuevo = Personaje(EventBus(), lambda: 0)
            with SQLiteMemoryService(ruta) as memoria:
                estado = memoria.estado_personaje()
                self.assertNotIn('Albatros', str(estado))
                nuevo.restaurar(estado)
            self.assertEqual(nuevo.objetivo, self.rem.objetivo)
            self.assertEqual(nuevo.niveles, self.rem.niveles)
            self.assertFalse(nuevo.contexto)

    def test_estado_antiguo_o_fuera_de_rango(self):
        self.rem.restaurar({'niveles': {'energia': 200, 'curiosidad': True},
                            'intereses': 'desconocido'})
        self.assertEqual(self.rem.niveles, BASE)
