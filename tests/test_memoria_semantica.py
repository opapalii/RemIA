import tempfile
import time
import unittest
from pathlib import Path

from rem.memoria import SQLiteMemoryService


class EmbeddingsPrueba:
    modelo = "prueba"
    dimension = 2

    def codificar(self, textos, *, consulta=False):
        return [(0, 1) if "tren" in texto else (1, 0) for texto in textos]

    def close(self):
        pass


class MemoriaSemanticaTests(unittest.TestCase):
    def abrir(self, ruta=":memory:"):
        memoria = SQLiteMemoryService(ruta, embeddings=EmbeddingsPrueba())
        self.addCleanup(memoria.close)
        return memoria

    def vectores(self, memoria, cantidad):
        for _ in range(100):
            with memoria._lock:
                filas = memoria._conexion_activa().execute(
                    "SELECT memory_id, vector FROM memory_embeddings ORDER BY memory_id"
                ).fetchall()
            if len(filas) == cantidad:
                return [(fila[0], fila[1]) for fila in filas]
            time.sleep(0.01)
        self.fail(f"Índice incompleto: {memoria.error_indice}")

    def test_indice_reconstruye_conserva_y_elimina_vectores(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "memoria.db"
            with self.abrir(ruta) as memoria:
                identificador = memoria.guardar_recuerdo("viaje", "viajar en tren")
                original = self.vectores(memoria, 1)
            with self.abrir(ruta) as memoria:
                self.assertEqual(self.vectores(memoria, 1), original)
                memoria.actualizar_recuerdo(identificador, valor="viajar en avión")
                self.assertNotEqual(self.vectores(memoria, 1), original)
                memoria.eliminar_recuerdo(identificador)
                self.assertEqual(self.vectores(memoria, 0), [])
