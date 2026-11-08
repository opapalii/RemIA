import sqlite3
import tempfile
import unittest
from pathlib import Path

from rem.memoria import (
    MemoriaBaseDatosError,
    MemoriaCerradaError,
    MemoriaDatoInvalidoError,
    MemoriaSensibleError,
    SQLiteMemoryService,
)


class PruebasSQLiteMemoryService(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.ruta = str(Path(self.directorio.name) / "memoria.sqlite3")
        self.memoria = SQLiteMemoryService(self.ruta)

    def tearDown(self):
        self.memoria.close()
        self.directorio.cleanup()

    def test_crea_esquema_y_persiste_entre_instancias(self):
        identificador = self.memoria.guardar_recuerdo(
            "bebida", "café sin azúcar", tipo="preference", categoria="preferencia"
        )
        self.memoria.close()
        otra = SQLiteMemoryService(self.ruta)
        try:
            recuerdo = otra.listar_recuerdos()[0]
            self.assertEqual(recuerdo.id, identificador)
            self.assertEqual(recuerdo.tipo, "preference")
            self.assertEqual(otra.recuperar("bebida"), "café sin azúcar")
        finally:
            otra.close()

    def test_recordar_actualiza_por_tipo_y_olvidar_hace_borrado_real(self):
        self.memoria.recordar("color", "azul")
        self.memoria.recordar("color", "verde")
        recuerdos = self.memoria.listar_recuerdos()
        self.assertEqual(len(recuerdos), 1)
        self.assertEqual(recuerdos[0].valor, "verde")
        self.assertTrue(self.memoria.olvidar("color"))
        self.assertEqual(self.memoria.listar_recuerdos(), [])
        conexion = sqlite3.connect(self.ruta)
        try:
            self.assertEqual(conexion.execute("SELECT COUNT(*) FROM memories").fetchone()[0], 0)
        finally:
            conexion.close()

    def test_eliminar_todos_recuerdos_es_atomico(self):
        self.memoria.recordar("uno", "primero")
        self.memoria.recordar("dos", "segundo")
        self.assertEqual(self.memoria.eliminar_todos_recuerdos(), 2)
        self.assertEqual(self.memoria.listar_recuerdos(), [])

    def test_error_en_borrado_total_hace_rollback_completo(self):
        self.memoria.recordar("conservar", "primero")
        self.memoria.recordar("bloqueado", "segundo")
        conexion = self.memoria._conexion
        conexion.execute(
            """
            CREATE TRIGGER bloquear_borrado_total
            BEFORE DELETE ON memories
            WHEN OLD.key = 'bloqueado'
            BEGIN
                SELECT RAISE(ABORT, 'borrado bloqueado');
            END
            """
        )
        conexion.commit()
        with self.assertRaises(MemoriaBaseDatosError):
            self.memoria.eliminar_todos_recuerdos()
        self.assertEqual(
            [recuerdo.clave for recuerdo in self.memoria.listar_recuerdos()],
            ["bloqueado", "conservar"],
        )

    def test_actualizar_y_buscar_recuerdo(self):
        identificador = self.memoria.guardar_recuerdo(
            "ciudad", "Madrid", categoria="identidad", importancia=4
        )
        self.assertTrue(self.memoria.actualizar_recuerdo(identificador, valor="Toledo"))
        encontrados = self.memoria.buscar_recuerdos("Tole")
        self.assertEqual([recuerdo.id for recuerdo in encontrados], [identificador])
        self.assertEqual(encontrados[0].valor, "Toledo")

    def test_separa_recuerdos_de_resumenes(self):
        self.memoria.guardar_recuerdo("tema", "Python")
        resumen_id = self.memoria.guardar_resumen(
            "sesion-1", "Se habló de Python.", inicio="2026-11-07T10:00:00Z",
            fin="2026-11-07T10:10:00Z", mensajes=4
        )
        self.assertEqual(len(self.memoria.listar_recuerdos()), 1)
        self.assertEqual(len(self.memoria.listar_resumenes()), 1)
        self.assertEqual(self.memoria.buscar_resumenes("Python")[0].id, resumen_id)
        self.assertTrue(self.memoria.eliminar_resumen(resumen_id))
        self.assertEqual(self.memoria.listar_resumenes(), [])
        self.assertEqual(len(self.memoria.listar_recuerdos()), 1)

    def test_filtra_por_categoria_y_limita_busqueda(self):
        self.memoria.guardar_recuerdo("uno", "común", categoria="general", importancia=1)
        self.memoria.guardar_recuerdo("dos", "común", categoria="preferencia", importancia=5)
        encontrados = self.memoria.buscar_recuerdos(
            "común", categorias=["preferencia"], limite=1
        )
        self.assertEqual(len(encontrados), 1)
        self.assertEqual(encontrados[0].clave, "dos")

    def test_rechaza_datos_sensibles_y_no_guarda_nada(self):
        with self.assertRaises(MemoriaSensibleError):
            self.memoria.guardar_recuerdo("api_key", "valor-secreto")
        with self.assertRaises(MemoriaSensibleError):
            self.memoria.guardar_recuerdo("dato", "Bearer abcdefghijklmnop")
        self.assertEqual(self.memoria.listar_recuerdos(), [])

    def test_rechaza_patron_sensible_al_actualizar(self):
        identificador = self.memoria.guardar_recuerdo("dato", "normal")
        with self.assertRaises(MemoriaSensibleError):
            self.memoria.actualizar_recuerdo(identificador, valor="Bearer abcdefghijklmnop")
        self.assertEqual(self.memoria.recuperar("dato"), "normal")

    def test_detecta_variantes_de_credenciales(self):
        for clave in ("api key", "api-key", "access_token", "contraseña", "client secret"):
            with self.subTest(clave=clave):
                with self.assertRaises(MemoriaSensibleError):
                    self.memoria.guardar_recuerdo(clave, "valor")
        with self.assertRaises(MemoriaSensibleError):
            self.memoria.guardar_recuerdo("dato", "normal", categoria="api key")

    def test_no_existe_bypass_publico_del_filtrado(self):
        with self.assertRaises(TypeError):
            self.memoria.guardar_recuerdo("dato", "normal", permitir_sensible=True)

    def test_actualizacion_combina_la_clave_original_con_el_nuevo_valor(self):
        identificador = self.memoria.guardar_recuerdo("dato", "normal")
        self.memoria._conexion.execute(
            "UPDATE memories SET key = ? WHERE id = ?", ("api key", identificador)
        )
        self.memoria._conexion.commit()
        with self.assertRaises(MemoriaSensibleError):
            self.memoria.actualizar_recuerdo(identificador, valor="valor")

    def test_rechaza_resumenes_sensibles(self):
        with self.assertRaises(MemoriaSensibleError):
            self.memoria.guardar_resumen(
                "sesion", "La api key es abc", inicio="a", fin="b"
            )

    def test_actualizacion_de_categoria_tambien_filtra_datos_sensibles(self):
        identificador = self.memoria.guardar_recuerdo("dato", "normal")
        with self.assertRaises(MemoriaSensibleError):
            self.memoria.actualizar_recuerdo(identificador, categoria="access token")

    def test_valida_entradas(self):
        with self.assertRaises(MemoriaDatoInvalidoError):
            self.memoria.guardar_recuerdo("", "valor")
        with self.assertRaises(MemoriaDatoInvalidoError):
            self.memoria.guardar_recuerdo("clave", "valor", importancia=6)
        with self.assertRaises(MemoriaDatoInvalidoError):
            self.memoria.guardar_resumen("sesion", "resumen", inicio="a", fin="b", mensajes=-1)

    def test_operaciones_tras_cierre_fallan_de_forma_explicita(self):
        self.memoria.close()
        with self.assertRaises(MemoriaCerradaError):
            self.memoria.listar_recuerdos()
        self.memoria.close()

    def test_context_manager_cierra_el_servicio(self):
        with SQLiteMemoryService(self.ruta) as memoria:
            memoria.recordar("clave", "valor")
        with self.assertRaises(MemoriaCerradaError):
            memoria.recuperar("clave")

    def test_informa_de_un_error_al_abrir_una_ruta_invalida(self):
        with self.assertRaises(MemoriaBaseDatosError):
            SQLiteMemoryService(self.directorio.name)


if __name__ == "__main__":
    unittest.main()
