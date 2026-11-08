import copy
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

from rem import config
from rem.acciones import RegistroAcciones, limpiar
from rem.herramientas import Registro, Resultado, normalizar_url, validar
from rem.plataforma import Orden

from .falsos import PlataformaFalsa

ESQUEMA = {"type": "object", "required": ["nombre"], "properties": {
    "nombre": {"type": "string", "enum": ["brave", "steam"]},
    "texto": {"type": "string", "maxLength": 10},
    "n": {"type": "integer", "minimum": 1, "maximum": 5},
    "si": {"type": "boolean"}}}


class PruebasValidar(unittest.TestCase):
    def test_falta_un_argumento_obligatorio(self):
        ok, error, _ = validar({}, ESQUEMA)
        self.assertFalse(ok)
        self.assertIn("nombre", error)

    def test_enum_ignora_mayusculas_y_devuelve_el_valor_canonico(self):
        ok, _, limpio = validar({"nombre": " Brave "}, ESQUEMA)
        self.assertTrue(ok)
        self.assertEqual(limpio, {"nombre": "brave"})

    def test_valor_fuera_del_enum(self):
        ok, error, _ = validar({"nombre": "chrome"}, ESQUEMA)
        self.assertFalse(ok)
        self.assertIn("brave", error)

    def test_los_argumentos_desconocidos_se_ignoran(self):
        ok, _, limpio = validar({"nombre": "steam", "comando": "rm -rf /"}, ESQUEMA)
        self.assertTrue(ok)
        self.assertEqual(limpio, {"nombre": "steam"})

    def test_argumentos_en_texto_json(self):
        ok, _, limpio = validar('{"nombre": "steam"}', ESQUEMA)
        self.assertTrue(ok)
        self.assertEqual(limpio["nombre"], "steam")
        ok, _, _ = validar("{roto", ESQUEMA)
        self.assertFalse(ok)

    def test_tipos_y_limites(self):
        self.assertFalse(validar({"nombre": "steam", "texto": "x" * 11}, ESQUEMA)[0])
        self.assertFalse(validar({"nombre": "steam", "texto": 5}, ESQUEMA)[0])
        self.assertTrue(validar({"nombre": "steam", "n": "3"}, ESQUEMA)[0])
        self.assertFalse(validar({"nombre": "steam", "n": 9}, ESQUEMA)[0])
        self.assertFalse(validar({"nombre": "steam", "n": True}, ESQUEMA)[0])
        self.assertEqual(validar({"nombre": "steam", "si": "true"}, ESQUEMA)[2]["si"], True)
        self.assertFalse(validar({"nombre": "steam", "si": "quizá"}, ESQUEMA)[0])

    def test_argumentos_nulos_o_vacios(self):
        self.assertFalse(validar(None, ESQUEMA)[0])  # falta 'nombre'
        self.assertTrue(validar(None, {"properties": {}, "required": []})[0])
        self.assertFalse(validar([1, 2], ESQUEMA)[0])


class PruebasUrl(unittest.TestCase):
    def test_urls_validas(self):
        self.assertEqual(normalizar_url("https://example.com/a?b=1")[0], "https://example.com/a?b=1")
        self.assertEqual(normalizar_url("example.com")[0], "https://example.com")
        self.assertEqual(normalizar_url("http://localhost:8080/x")[0], "http://localhost:8080/x")
        self.assertEqual(normalizar_url("localhost:8080")[0], "https://localhost:8080")
        self.assertEqual(normalizar_url("example.com:8443/ruta")[0], "https://example.com:8443/ruta")

    def test_urls_peligrosas_o_invalidas(self):
        for mala in ["javascript:alert(1)", "file:///etc/passwd", "data:text/html,<b>x</b>",
                     "mailto:a@b.com", "ftp://example.com", "http://user:clave@example.com",
                     "javascript://%0aalert(1)", "", "   ", "con espacios.com", "sinpunto",
                     "http://", "https://example.com:99999", "a" * 2100, "chrome://settings",
                     "https://exa\x00mple.com"]:
            url, error = normalizar_url(mala)
            self.assertIsNone(url, mala)
            self.assertTrue(error, mala)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.cfg = copy.deepcopy(config.PREDETERMINADA)
        self.plat = PlataformaFalsa()
        self.log = RegistroAcciones(self.dir / "acciones.log")

    def tearDown(self):
        self._tmp.cleanup()

    def registro(self, reloj=None):
        return Registro(self.cfg, self.plat, self.log, reloj)


class PruebasAplicacionesYUrls(Base):
    def test_abrir_aplicacion_comprobada(self):
        r = self.registro().ejecutar("abrir_aplicacion", {"nombre": "brave"})
        self.assertTrue(r.ok and r.verificado)
        self.assertEqual(self.plat.lanzados[0].comando, ["/falso/brave"])

    def test_si_no_se_pudo_comprobar_no_se_dice_que_esta_comprobado(self):
        self.plat.resultado_lanzar = (True, False, "Lo he lanzado, pero no he podido comprobar.")
        r = self.registro().ejecutar("abrir_aplicacion", {"nombre": "brave"})
        self.assertTrue(r.ok)
        self.assertFalse(r.verificado)

    def test_fallo_al_lanzar(self):
        self.plat.resultado_lanzar = (False, False, "No he podido lanzarlo: boom")
        r = self.registro().ejecutar("abrir_aplicacion", {"nombre": "brave"})
        self.assertFalse(r.ok)

    def test_aplicacion_no_instalada(self):
        self.plat.apps.pop("steam")
        r = self.registro().ejecutar("abrir_aplicacion", {"nombre": "steam"})
        self.assertFalse(r.ok)
        self.assertIn("No encuentro", r.mensaje)
        self.assertEqual(self.plat.lanzados, [])

    def test_aplicacion_desconocida_no_lanza_nada(self):
        r = self.registro().ejecutar("abrir_aplicacion", {"nombre": "powershell"})
        self.assertFalse(r.ok)
        self.assertIn("No encuentro", r.mensaje)
        self.assertEqual(self.plat.lanzados, [])

    def test_aplicacion_extra_definida_en_la_configuracion(self):
        self.cfg["herramientas"]["aplicaciones"]["bloc_de_notas"] = sys.executable
        reg = self.registro()
        self.assertTrue(reg.ejecutar("abrir_aplicacion", {"nombre": "el bloc de notas"}).ok)
        self.assertEqual(self.plat.lanzados[0].comando, [sys.executable])

    def test_nombre_de_aplicacion_extra_no_valido_se_ignora_con_aviso(self):
        self.cfg["herramientas"]["aplicaciones"]["Mala App; rm"] = "x"
        reg = self.registro()
        self.assertEqual(len(reg.avisos), 1)

    def test_abrir_url_valida_usa_el_navegador(self):
        r = self.registro().ejecutar("abrir_url", {"url": "wikipedia.org"})
        self.assertTrue(r.ok)
        self.assertEqual(self.plat.urls[0][0], "https://wikipedia.org")
        self.assertEqual(self.plat.urls[0][1], self.plat.apps["brave"])

    def test_abrir_url_peligrosa_no_abre_nada(self):
        for mala in ["javascript:alert(1)", "file:///C:/Windows/System32/cmd.exe", "http://a:b@x.com"]:
            r = self.registro().ejecutar("abrir_url", {"url": mala})
            self.assertFalse(r.ok, mala)
        self.assertEqual(self.plat.urls, [])


class PruebasCarpetasYBusqueda(Base):
    def setUp(self):
        super().setUp()
        self.permitida = self.dir / "permitida"
        self.fuera = self.dir / "fuera"
        for d in (self.permitida / "sub", self.permitida / ".oculto", self.permitida / "node_modules",
                  self.fuera):
            d.mkdir(parents=True)
        for f in (self.permitida / "Informe_Final.pdf", self.permitida / "sub" / "informe borrador.txt",
                  self.permitida / ".oculto" / "informe_secreto.txt",
                  self.permitida / "node_modules" / "informe.js",
                  self.permitida / "canción.mp3", self.fuera / "informe_fuera.txt"):
            f.write_text("x", encoding="utf-8")
        self.cfg["herramientas"]["carpetas_permitidas"] = [str(self.permitida)]

    def rutas(self, r):
        return sorted(Path(x["ruta"]).name for x in r.datos["resultados"])

    def test_busca_por_nombre_sin_ocultas_ni_ignoradas(self):
        r = self.registro().ejecutar("buscar_archivos", {"texto": "informe"})
        self.assertTrue(r.ok and r.verificado)
        self.assertEqual(self.rutas(r), ["Informe_Final.pdf", "informe borrador.txt"])

    def test_ignora_acentos_y_mayusculas(self):
        r = self.registro().ejecutar("buscar_archivos", {"texto": "CANCION"})
        self.assertEqual(self.rutas(r), ["canción.mp3"])

    def test_varias_palabras_deben_estar_todas(self):
        r = self.registro().ejecutar("buscar_archivos", {"texto": "informe borrador"})
        self.assertEqual(self.rutas(r), ["informe borrador.txt"])

    def test_sin_resultados(self):
        r = self.registro().ejecutar("buscar_archivos", {"texto": "no_existe_nada"})
        self.assertTrue(r.ok)
        self.assertEqual(r.datos["resultados"], [])

    def test_limite_de_resultados(self):
        reg = self.registro()
        reg.max_resultados = 1
        r = reg.ejecutar("buscar_archivos", {"texto": "informe"})
        self.assertEqual(len(r.datos["resultados"]), 1)
        self.assertIn("puede haber más", r.mensaje)

    def test_limite_de_tiempo(self):
        reg = self.registro()
        reg.limite_busqueda_s = -1
        r = reg.ejecutar("buscar_archivos", {"texto": "informe"})
        self.assertTrue(r.ok)
        self.assertEqual(r.datos["resultados"], [])
        self.assertIn("tiempo", r.mensaje)

    def test_no_busca_ni_abre_fuera_de_las_carpetas_permitidas(self):
        reg = self.registro()
        for carpeta in (str(self.fuera), str(self.permitida / ".." / "fuera"), str(self.dir)):
            self.assertFalse(reg.ejecutar("buscar_archivos", {"texto": "informe", "carpeta": carpeta}).ok)
            self.assertFalse(reg.ejecutar("abrir_carpeta", {"carpeta": carpeta}).ok)
        self.assertEqual(self.plat.carpetas_abiertas, [])

    def test_carpeta_permitida_por_ruta(self):
        r = self.registro().ejecutar("abrir_carpeta", {"carpeta": str(self.permitida / "sub")})
        self.assertTrue(r.ok)
        self.assertEqual(self.plat.carpetas_abiertas[0], (self.permitida / "sub").resolve())

    def test_carpeta_que_no_existe(self):
        r = self.registro().ejecutar("abrir_carpeta", {"carpeta": str(self.permitida / "nada")})
        self.assertFalse(r.ok)

    @unittest.skipUnless(hasattr(os, "symlink"), "sin enlaces simbólicos")
    def test_un_enlace_simbolico_no_permite_escapar(self):
        try:
            os.symlink(self.fuera, self.permitida / "atajo", target_is_directory=True)
        except OSError:
            self.skipTest("no se pueden crear enlaces simbólicos aquí")
        r = self.registro().ejecutar("buscar_archivos", {"texto": "informe_fuera"})
        self.assertEqual([x for x in r.datos["resultados"] if "informe_fuera" in x["ruta"]], [])
        r2 = self.registro().ejecutar("abrir_carpeta", {"carpeta": str(self.permitida / "atajo")})
        self.assertFalse(r2.ok)

    def test_alias_de_carpetas_del_usuario(self):
        desc, docs = self.dir / "Descargas", self.dir / "Documentos"
        desc.mkdir()
        docs.mkdir()
        self.plat.carpetas = {"descargas": desc, "documentos": docs}
        self.cfg["herramientas"]["carpetas_permitidas"] = []
        reg = self.registro()
        self.assertTrue(reg.ejecutar("abrir_carpeta", {"carpeta": "mis descargas"}).ok)
        self.assertEqual(self.plat.carpetas_abiertas[-1], desc)
        self.assertTrue(reg.ejecutar("abrir_carpeta", {"carpeta": "Documentos"}).ok)
        r = reg.ejecutar("abrir_carpeta", {"carpeta": "el sistema"})
        self.assertFalse(r.ok)
        self.assertIn("Opciones", r.mensaje)


class PruebasHoraYTareas(Base):
    def test_hora_en_espanol(self):
        reg = self.registro(reloj=lambda: datetime(2026, 10, 21, 21, 34))
        r = reg.ejecutar("hora_actual", {})
        self.assertTrue(r.ok and r.verificado)
        self.assertEqual(r.mensaje, "21:34")  # por defecto, solo la hora
        self.assertEqual(r.directo, "Son las 21:34.")
        r = reg.ejecutar("hora_actual", {"que": "fecha"})
        self.assertEqual(r.directo, "Hoy es miércoles 21 de octubre de 2026.")
        r = reg.ejecutar("hora_actual", {"que": "Ambas"})
        self.assertEqual(r.directo, "Son las 21:34 del miércoles 21 de octubre de 2026.")
        r = reg.ejecutar("hora_actual", {"que": "el día"})
        self.assertEqual(r.mensaje, "miércoles 21 de octubre de 2026")
        una = self.registro(reloj=lambda: datetime(2026, 10, 21, 1, 5))
        self.assertEqual(una.ejecutar("hora_actual", {}).directo, "Es la 01:05.")

    def test_tarea_pide_confirmacion_y_no_hace_nada_si_se_niega(self):
        textos = []
        r = self.registro().ejecutar("ejecutar_tarea", {"nombre": "abrir_steam"},
                                     confirmar=lambda t: textos.append(t) or False)
        self.assertFalse(r.ok)
        self.assertEqual(self.plat.lanzados, [])
        self.assertIn("abrir_steam", textos[0])
        self.assertIn("abrir_aplicacion(nombre=steam)", textos[0])

    def test_tarea_autorizada_se_ejecuta(self):
        r = self.registro().ejecutar("ejecutar_tarea", {"nombre": "abrir_steam"},
                                     confirmar=lambda t: True)
        self.assertTrue(r.ok and r.verificado)
        self.assertEqual(self.plat.lanzados[0].comando, ["/falso/steam"])

    def test_sin_forma_de_pedir_confirmacion_se_deniega(self):
        r = self.registro().ejecutar("ejecutar_tarea", {"nombre": "abrir_steam"})
        self.assertFalse(r.ok)
        self.assertEqual(self.plat.lanzados, [])

    def test_si_el_callback_de_confirmacion_falla_se_deniega(self):
        def roto(_):
            raise RuntimeError("boom")
        r = self.registro().ejecutar("ejecutar_tarea", {"nombre": "abrir_steam"}, confirmar=roto)
        self.assertFalse(r.ok)
        self.assertEqual(self.plat.lanzados, [])

    def test_tarea_inexistente(self):
        r = self.registro().ejecutar("ejecutar_tarea", {"nombre": "formatear_disco"},
                                     confirmar=lambda t: True)
        self.assertFalse(r.ok)

    def test_una_tarea_se_detiene_en_el_primer_fallo(self):
        self.cfg["herramientas"]["tareas"]["doble"] = {"descripcion": "dos pasos", "pasos": [
            {"herramienta": "abrir_aplicacion", "argumentos": {"nombre": "steam"}},
            {"herramienta": "abrir_url", "argumentos": {"url": "example.com"}}]}
        self.plat.resultado_lanzar = (False, False, "fallo")
        r = self.registro().ejecutar("ejecutar_tarea", {"nombre": "doble"}, confirmar=lambda t: True)
        self.assertFalse(r.ok)
        self.assertIn("paso 1", r.mensaje)
        self.assertEqual(self.plat.urls, [])

    def test_tareas_mal_definidas_se_ignoran_con_aviso(self):
        malo = {"herramienta": "abrir_aplicacion", "argumentos": {"nombre": "steam"}}
        self.cfg["herramientas"]["tareas"] = {
            "desconocida": {"pasos": [{"herramienta": "borrar_todo", "argumentos": {}}]},
            "recursiva": {"pasos": [{"herramienta": "ejecutar_tarea", "argumentos": {"nombre": "x"}}]},
            "sin_pasos": {"pasos": []},
            "args_malos": {"pasos": [{"herramienta": "abrir_aplicacion", "argumentos": {}}]},
            "Nombre Raro!": {"pasos": [malo]}}
        reg = self.registro()
        self.assertEqual(len(reg.avisos), 5)
        self.assertNotIn("ejecutar_tarea", reg.nombres())

    def test_sin_tareas_no_se_ofrece_la_herramienta(self):
        self.cfg["herramientas"]["tareas"] = {}
        self.assertNotIn("ejecutar_tarea", self.registro().nombres())


class PruebasRobustez(Base):
    def test_herramienta_inexistente(self):
        r = self.registro().ejecutar("borrar_disco", {})
        self.assertFalse(r.ok)
        self.assertIn("No existe", r.mensaje)

    def test_una_herramienta_lenta_se_corta_por_tiempo(self):
        self.cfg["herramientas"]["tiempo_max_s"] = 0.2
        reg = self.registro()
        reg._anadir("lenta", "x", {}, [], lambda a: time.sleep(1.5) or Resultado(True, "tarde"))
        t0 = time.monotonic()
        r = reg.ejecutar("lenta", {})
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertFalse(r.ok)
        self.assertIn("tardó más", r.mensaje)

    def test_una_herramienta_que_falla_no_tumba_a_rem(self):
        reg = self.registro()

        def rota(a):
            raise ValueError("fallo interno")
        reg._anadir("rota", "x", {}, [], rota)
        r = reg.ejecutar("rota", {})
        self.assertFalse(r.ok)
        self.assertIn("fallo interno", r.mensaje)

    def test_los_esquemas_tienen_el_formato_de_ollama(self):
        reg = self.registro()
        nombres = [e["function"]["name"] for e in reg.esquemas()]
        self.assertEqual(nombres, ["abrir_aplicacion", "abrir_url", "abrir_carpeta",
                                   "buscar_archivos", "hora_actual", "reproducir_musica",
                                   "control_musica", "ejecutar_tarea"])
        for e in reg.esquemas():
            self.assertEqual(e["type"], "function")
            self.assertEqual(e["function"]["parameters"]["type"], "object")

    def test_resultado_para_el_modelo_es_json_corto(self):
        import json
        r = Resultado(True, "ok", True, {"resultados": ["a" * 5000]})
        texto = r.para_modelo()
        self.assertLessEqual(len(texto), 1500)
        self.assertEqual(Resultado(False, "mal").para_modelo(),
                         json.dumps({"ok": False, "comprobado": False, "mensaje": "mal"},
                                    ensure_ascii=False))


class PruebasRegistroDeAcciones(Base):
    def test_se_anota_cada_accion_sin_parametros_de_url(self):
        reg = self.registro()
        reg.ejecutar("abrir_url", {"url": "https://example.com/ruta?token=SECRETO123&x=1"})
        reg.ejecutar("abrir_aplicacion", {"nombre": "powershell"})
        texto = (self.dir / "acciones.log").read_text(encoding="utf-8")
        self.assertNotIn("SECRETO123", texto)
        self.assertIn("https://example.com/ruta", texto)
        self.assertEqual(len(self.log.ultimas(10)), 2)

    def test_se_tapan_los_campos_con_nombre_de_secreto(self):
        self.assertEqual(limpiar({"api_key": "abc", "clave": "x", "nombre": "ok"}),
                         {"api_key": "***", "clave": "***", "nombre": "ok"})

    def test_el_registro_se_recorta_cuando_crece(self):
        log = RegistroAcciones(self.dir / "pequeno.log", max_bytes=1500)
        for i in range(60):
            log.anotar("hora_actual", {"i": i}, Resultado(True, f"ok {i}", True))
        lineas = log.ultimas(1000)
        self.assertLess(len(lineas), 60)
        self.assertIn('"i": 59', lineas[-1])

    def test_desactivado_no_escribe(self):
        log = RegistroAcciones(self.dir / "no.log", activo=False)
        log.anotar("x", {}, Resultado(True, "ok"))
        self.assertFalse((self.dir / "no.log").exists())


if __name__ == "__main__":
    unittest.main()
