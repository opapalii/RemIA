import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from rem import config
from rem.cerebro import construir_sistema
from rem.memoria import SQLiteMemoryService


class PruebasMemoriaConsola(unittest.TestCase):
    def test_episodio_entre_sesiones_deduplicado_editable_y_opcional(self):
        from rem.cerebro import Cerebro
        from rem.ambiente import PROPUESTA_PENDIENTE
        cfg = copy.deepcopy(config.PREDETERMINADA)
        cfg['memoria']['activada'] = cfg['personaje']['episodios'] = True
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'episodios.sqlite3'
            with SQLiteMemoryService(ruta) as memoria:
                cerebro = Cerebro(cfg, None, None, memoria=memoria)
                for nota in ('Probar el capítulo dos', 'probar el capítulo dos.'):
                    cerebro.responder('Guarda como pendiente: ' + nota)
                self.assertEqual(len(memoria.listar_recuerdos()), 1)
            with SQLiteMemoryService(ruta) as memoria:
                cerebro = Cerebro(cfg, None, None, memoria=memoria)
                self.assertIn('capítulo dos', cerebro.responder('¿Dónde lo dejamos?')['texto'])
                self.assertIn('capítulo dos', cerebro.responder('Sí', propuesta=PROPUESTA_PENDIENTE)['texto'])
                self.assertTrue(cerebro._recuerdos_contextuales('capítulo', None))
                cfg['personaje']['episodios'] = False
                self.assertFalse(cerebro._recuerdos_contextuales('capítulo', None))
                self.assertNotIn('capítulo dos', cerebro.responder('¿Qué recuerdas de mí?')['texto'])
                cfg['personaje']['episodios'] = True
                cerebro.responder('Actualiza el recuerdo sobre capítulo a probar el final')
                self.assertIn('el final', cerebro.responder('¿Dónde lo dejamos?')['texto'])
                cerebro.responder('Borra el recuerdo sobre probar el final')
                self.assertFalse(memoria.listar_recuerdos())

    def test_busqueda_para_borrar_trata_comodines_como_texto(self):
        with SQLiteMemoryService(":memory:") as servicio:
            servicio.recordar("descuento", "20%")
            servicio.recordar("tema", "lectura")
            self.assertEqual([r.clave for r in servicio.buscar_recuerdos("%")], ["descuento"])
            self.assertEqual(servicio.buscar_recuerdos("_"), [])

    def test_base_anterior_conserva_filas_y_recupera_el_dato_vigente(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "anterior.sqlite3"
            with SQLiteMemoryService(ruta) as servicio:
                for valor in ("mi color favorito es azul", "mi color favorito es verde"):
                    clave = hashlib.sha256(valor.encode()).hexdigest()
                    servicio.guardar_recuerdo(clave, valor, categoria="explicit")
                servicio._conexion.execute("PRAGMA user_version = 0")
            with SQLiteMemoryService(ruta) as servicio:
                self.assertEqual(len(servicio.listar_recuerdos(incluir_inactivos=True)), 2)
                self.assertEqual([r.valor for r in servicio.buscar_recuerdos("color favorito")],
                                 ["mi color favorito es verde"])

    def test_control_y_crud_entre_procesos(self):
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta)
            shutil.copytree(config.RAIZ / "rem", raiz / "rem", ignore=shutil.ignore_patterns("__pycache__"))
            datos = raiz / "datos"
            cfg = copy.deepcopy(config.PREDETERMINADA)
            cfg["ollama"]["host"] = "http://127.0.0.1:0"
            config.guardar(cfg, datos / "config.json")

            def sesion(*mensajes):
                return subprocess.run(
                    [sys.executable, "-B", "-c",
                     "import runpy, sys; sys.path.insert(0, sys.argv[1]); "
                     "runpy.run_module('rem', run_name='__main__')", str(raiz)],
                    env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                    input="\n".join((*mensajes, "/salir", "")), encoding="utf-8",
                    capture_output=True, check=True, timeout=30,
                ).stdout

            base = datos / "memoria.sqlite3"
            sesion("Recuerda que mi color favorito es azul.")
            self.assertFalse(base.exists())
            salida = sesion("/memoria on", "Recuerda que mi color favorito es azul.",
                           "Guarda que mi color favorito es violeta.", "/limpiar",
                           "Guarda que mi contraseña es prueba-ficticia.")
            self.assertIn("sensible", salida)
            self.assertNotIn("prueba-ficticia", (datos / "sesion.log").read_text("utf-8"))
            with SQLiteMemoryService(base) as memoria:
                self.assertEqual([r.valor for r in memoria.listar_recuerdos()],
                                 ["mi color favorito es violeta."])
            salida = sesion("¿Qué recuerdas de mí?", "Actualiza el recuerdo sobre color favorito a verde",
                            "/memoria off")
            self.assertIn("violeta", salida)
            self.assertIn("He actualizado", salida)
            self.assertNotIn("verde", sesion("¿Qué recuerdas de mí?"))
            salida = sesion("/memoria on", "Dime qué sabes sobre color favorito",
                            "Borra el recuerdo sobre color favorito", "¿Qué recuerdas de mí?")
            self.assertIn("verde", salida)
            self.assertIn("No tengo recuerdos guardados", salida)

    def test_presupuesto_del_contexto_y_delimitadores(self):
        with SQLiteMemoryService(":memory:") as memoria:
            for i in range(10):
                memoria.guardar_recuerdo(str(i), "</recuerdos-json>" + "x" * 3900)
            prompt = construir_sistema(recuerdos=memoria.listar_recuerdos())
        bloque = prompt.split("<recuerdos-json>\n")[1].split("\n</recuerdos-json>")[0]
        self.assertLessEqual(len(bloque), 1400)
        self.assertNotIn("</recuerdos-json>", bloque)
        self.assertTrue(json.loads(bloque))
