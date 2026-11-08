import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from rem import cli
from rem.perfil import Perfil, detectar_nombre, limpiar_nombre


class PruebasNombres(unittest.TestCase):
    def test_limpiar_nombre(self):
        self.assertEqual(limpiar_nombre("ana"), "Ana")
        self.assertEqual(limpiar_nombre("juan carlos"), "Juan Carlos")
        self.assertEqual(limpiar_nombre("María José García López"), "María José García")
        self.assertEqual(limpiar_nombre("Ana y tengo hambre"), "Ana")
        self.assertEqual(limpiar_nombre("  «Pepe».  "), "Pepe")
        self.assertEqual(limpiar_nombre("O'Brien"), "O'Brien")
        self.assertEqual(limpiar_nombre("Jean-Luc"), "Jean-Luc")
        self.assertEqual(limpiar_nombre("ñandú"), "Ñandú")
        self.assertEqual(limpiar_nombre("McDonald"), "McDonald")  # no toca mayúsculas ya puestas

    def test_cosas_que_no_son_nombres(self):
        for malo in ("", "   ", "carlos123", "x" * 50, "12345", "a_b", "<script>", "y mañana"):
            self.assertEqual(limpiar_nombre(malo), "", malo)

    def test_detectar_cuando_el_usuario_dice_su_nombre(self):
        self.assertEqual(detectar_nombre("me llamo ana"), "Ana")
        self.assertEqual(detectar_nombre("Hola, mi nombre es Carlos Pérez."), "Carlos Pérez")
        self.assertEqual(detectar_nombre("llámame Pepe"), "Pepe")
        self.assertEqual(detectar_nombre("llamame pepe por favor"), "Pepe")
        self.assertEqual(detectar_nombre("me llamo Ana y tengo hambre"), "Ana")

    def test_no_detectar_preguntas_negaciones_ni_frases_incompletas(self):
        for frase in ("¿cómo me llamo?", "dime como me llamo", "sabes mi nombre", "no me llamo Juan",
                      "me llamo", "quién soy", "cual es mi nombre?"):
            self.assertEqual(detectar_nombre(frase), "", frase)


class PruebasPerfil(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ruta = Path(self._tmp.name) / "datos" / "perfil.json"

    def test_guardar_cargar_y_olvidar(self):
        p = Perfil(self.ruta)
        self.assertEqual(p.nombre, "")
        self.assertEqual(p.guardar_nombre("lucía"), "Lucía")
        self.assertEqual(Perfil(self.ruta).nombre, "Lucía")
        self.assertEqual([f.name for f in self.ruta.parent.iterdir()], ["perfil.json"])
        self.assertTrue(p.olvidar_nombre())
        self.assertEqual(Perfil(self.ruta).nombre, "")
        self.assertFalse(p.olvidar_nombre())

    def test_un_nombre_no_valido_no_se_guarda(self):
        p = Perfil(self.ruta)
        self.assertEqual(p.guardar_nombre("1234"), "")
        self.assertFalse(self.ruta.exists())

    def test_archivo_roto_o_con_basura_se_ignora(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text("{roto", encoding="utf-8")
        self.assertEqual(Perfil(self.ruta).nombre, "")
        self.ruta.write_text('{"nombre": 5, "otro": "x"}', encoding="utf-8")
        p = Perfil(self.ruta)
        self.assertEqual(p.nombre, "")
        self.assertEqual(p.datos, {"otro": "x"})


class PruebasComandos(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.perfil = Perfil(Path(self._tmp.name) / "perfil.json")

    def ejecutar(self, linea):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            seguir = cli._comando(linea, None, None, None, None, None, {}, self.perfil)
        return seguir, salida.getvalue()

    def test_nombre_y_olvidar(self):
        self.assertIn("Todavía no sé", self.ejecutar("/nombre")[1])
        self.assertIn("te llamarás Ana", self.ejecutar("/nombre ana")[1])
        self.assertIn("Te llamas Ana", self.ejecutar("/nombre")[1])
        self.assertIn("no parece un nombre", self.ejecutar("/nombre 1234")[1])
        self.assertEqual(self.perfil.nombre, "Ana")
        self.assertIn("He olvidado", self.ejecutar("/olvidar nombre")[1])
        self.assertIn("No tenía", self.ejecutar("/olvidar nombre")[1])
        self.assertIn("Uso:", self.ejecutar("/olvidar otra cosa")[1])

    def test_salir(self):
        self.assertFalse(self.ejecutar("/salir")[0])


if __name__ == "__main__":
    unittest.main()
