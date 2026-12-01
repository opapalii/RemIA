import tempfile
import time
import unittest
import copy
import sqlite3
from hashlib import sha256
from pathlib import Path

from rem import config
from rem.cerebro import Cerebro, construir_sistema
from rem.inspector_memoria import operar
from rem.memoria import MemoriaDatoInvalidoError, SQLiteMemoryService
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
            sistema = construir_sistema(recuerdos=recuerdos, presupuesto_memoria=320, traza=traza)
            base = construir_sistema()
            self.assertEqual(traza["ids"], [corto])
            self.assertEqual(traza["cota_tokens"], len(sistema[len(base):].encode()))
            self.assertNotIn("🎨", sistema)
            self.assertLessEqual(traza["cota_tokens"], 320)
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
            cerebro.responder("Recuerda que mi color favorito ahora es verde.")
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

    def test_migra_esquema_original_sin_perder_procedencia_ni_fechas(self):
        valor = "mi bebida favorita es el té"
        clave = sha256(valor.encode()).hexdigest()
        fecha = "2024-08-03T11:00:00+00:00"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "anterior.sqlite3"
            anterior = sqlite3.connect(ruta)
            with anterior:
                anterior.execute("""
                    CREATE TABLE memories (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, key TEXT, value TEXT,
                        category TEXT, source TEXT, importance INTEGER, confidence REAL, active INTEGER,
                        created_at TEXT, updated_at TEXT, last_used_at TEXT, UNIQUE(kind, key)
                    )
                """)
                anterior.execute("INSERT INTO memories VALUES (9, 'explicit', ?, ?, 'explicit', 'user',"
                                 " 4, 1, 1, ?, ?, NULL)", (clave, valor, fecha, fecha))
            anterior.close()
            with SQLiteMemoryService(ruta) as memoria:
                recuerdo = memoria.obtener_recuerdo(9)
                self.assertEqual((recuerdo.valor, recuerdo.origen, recuerdo.categoria, recuerdo.creado_en),
                                 (valor, "user", "preferencia", fecha))
                memoria.activar_categoria("preferencia", False)
                self.assertFalse(memoria.buscar_contexto("bebida favorita"))
            with SQLiteMemoryService(ruta) as memoria:
                self.assertEqual(memoria.obtener_recuerdo(9), recuerdo)

    def test_importa_exportacion_local_sin_sobrescribir_y_rechaza_archivo_parcial(self):
        with tempfile.TemporaryDirectory() as carpeta, SQLiteMemoryService(":memory:") as origen:
            ruta = str(Path(carpeta) / "memoria.json")
            identidad = origen.guardar_recuerdo("bebida", "Café", categoria="preferencia")
            referencia = [(identidad, origen.listar_recuerdos()[0].actualizado_en)]
            origen.actualizar_recuerdo(identidad, valor="Té")
            self.assertEqual(origen.consultar_usados(referencia)[0]["value"], "Café")
            origen.guardar_recuerdo("proyecto", "Lumen", categoria="proyecto")
            origen.activar_categoria("proyecto", False)
            origen.guardar_personaje({"intereses": {"música": 10}})
            operar(origen, "exportar", {"ruta": ruta})
            with SQLiteMemoryService(":memory:") as destino:
                destino.guardar_recuerdo("proyecto", "Mi versión")
                operar(destino, "importar", {"ruta": ruta})
                self.assertEqual(destino.recuperar("proyecto"), "Mi versión")
                self.assertEqual(destino.recuperar("bebida"), "Té")
                importado = destino.buscar_recuerdos("bebida")[0]
                self.assertEqual(destino.revisiones(importado.id)[0]["value"], "Café")
                self.assertEqual(destino.estado_personaje(), origen.estado_personaje())
                self.assertEqual(destino.categorias_desactivadas(), ["proyecto"])
            archivo = origen.exportar()
            archivo["recuerdos"][-1]["importance"] = 99
            with SQLiteMemoryService(":memory:") as destino:
                with self.assertRaises(MemoriaDatoInvalidoError):
                    destino.importar(archivo)
                self.assertFalse(destino.listar_recuerdos())
