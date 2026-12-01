import tempfile
import time
import unittest
import copy
from pathlib import Path

from rem import config
from rem.cerebro import Cerebro, construir_sistema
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
            memoria.guardar_recuerdo("dibujo", "🎨" * 100)
            corto = memoria.guardar_recuerdo("bebida", "Café")
            recuerdos = sorted(memoria.listar_recuerdos(), key=lambda r: r.id)
            traza = {}
            sistema = construir_sistema(recuerdos=recuerdos, presupuesto_memoria=270, traza=traza)
            base = construir_sistema()
            self.assertEqual(traza, {"ids": [corto], "cota_tokens": len(sistema[len(base):].encode())})
            self.assertNotIn("🎨", sistema)
            self.assertLessEqual(traza["cota_tokens"], 270)
            self.assertEqual(construir_sistema(recuerdos=recuerdos, presupuesto_memoria=0), base)

    def test_entidades_similares_alias_y_desactivacion(self):
        with SQLiteMemoryService(":memory:") as memoria:
            milo = memoria.guardar_recuerdo("a", "Mi gato Milo juega en el balcón", categoria="hecho")
            mila = memoria.guardar_recuerdo("b", "Mi gato Mila duerme en el balcón", categoria="hecho")
            memoria.guardar_recuerdo("alias:milín", "Milín = Milo", categoria="alias", origen="episodio")
            self.assertEqual([r.id for r in memoria.buscar_contexto("¿Dónde juega mi gato Milo?")], [milo])
            self.assertEqual([r.id for r in memoria.buscar_contexto("¿Dónde duerme mi gato Mila?")], [mila])
            self.assertEqual(memoria.buscar_contexto("¿Dónde juega Milín?")[0].id, milo)
            memoria.activar_categoria("alias", False)
            self.assertFalse(memoria.buscar_contexto("¿Dónde juega Milín?"))
            memoria.activar_categoria("hecho", False)
            self.assertFalse(memoria.buscar_contexto("Milo"))
            self.assertEqual(len(memoria.listar_recuerdos()), 3)

    def test_correccion_explicita_es_reversible_y_caducidad_no_borra(self):
        cfg = copy.deepcopy(config.PREDETERMINADA)
        cfg["memoria"]["activada"] = cfg["personaje"]["episodios"] = True
        with SQLiteMemoryService(":memory:") as memoria:
            cerebro = Cerebro(cfg, None, None, memoria=memoria)
            cerebro.responder("Recuerda que mi color favorito es azul.")
            anterior = memoria.listar_recuerdos()[0]
            cerebro.responder("Recuerda que ya no mi color favorito es azul, ahora mi color favorito es verde.")
            actual = memoria.listar_recuerdos()[0]
            self.assertEqual(actual.id, anterior.id)
            self.assertIn("verde", actual.valor)
            revision, = memoria.revisiones(actual.id)
            self.assertEqual(revision["source"], anterior.origen)
            self.assertTrue(memoria.restaurar_revision(actual.id, revision["id"]))
            self.assertEqual(memoria.recuperar(anterior.clave), anterior.valor)
            cerebro.responder("Guarda como temporal hasta 2000-01-02: Préstamo del libro")
            self.assertFalse(memoria.buscar_contexto("préstamo"))
            self.assertFalse(memoria.buscar_recuerdos("préstamo"))
            self.assertEqual(len(memoria.listar_recuerdos(incluir_inactivos=True)), 2)
            memoria.eliminar_recuerdo(actual.id)
            self.assertFalse(memoria.revisiones(actual.id))
