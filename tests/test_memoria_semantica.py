import tempfile
import time
import unittest
from pathlib import Path

from rem.cerebro import construir_sistema
from rem.memoria import SQLiteMemoryService
from rem.recuperacion import consulta_contextual


class EmbeddingsPrueba:
    modelo = "prueba"
    dimension = 2

    def codificar(self, textos, *, consulta=False):
        return [(0, 1) if "tren" in texto or "ferrocarril" in texto else (1, 0) for texto in textos]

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

    def test_busqueda_hibrida_y_referencia_al_turno_anterior(self):
        with self.abrir() as memoria:
            memoria.guardar_recuerdo("viaje", "viajar en tren por Galicia")
            memoria.guardar_recuerdo("mascota", "gato siamés")
            self.vectores(memoria, 2)
            resultados = memoria.buscar_contexto("ir por ferrocarril")
            self.assertEqual([r.clave for r in resultados], ["viaje"])
            self.assertFalse(memoria.buscar_contexto("Hola"))
            historial = [{"role": "user", "content": "Quiero viajar en tren"}]
            resultados = memoria.buscar_contexto(consulta_contextual("¿Y eso?", historial))
            self.assertEqual([r.clave for r in resultados], ["viaje"])

    def test_presupuesto_mide_bloque_completo_y_registra_lo_incluido(self):
        with SQLiteMemoryService(":memory:") as memoria:
            largo = memoria.guardar_recuerdo("dibujo", "🎨" * 100)
            corto = memoria.guardar_recuerdo("bebida", "Café")
            recuerdos = sorted(memoria.listar_recuerdos(), key=lambda r: r.id)
            traza = {}
            sistema = construir_sistema(recuerdos=recuerdos, presupuesto_memoria=270, traza=traza)
            base = construir_sistema()
            self.assertEqual(traza, {"ids": [corto], "cota_tokens": len(sistema[len(base):].encode())})
            self.assertNotIn("🎨", sistema)
            self.assertLessEqual(traza["cota_tokens"], 270)
            self.assertEqual(construir_sistema(recuerdos=recuerdos, presupuesto_memoria=0), base)
