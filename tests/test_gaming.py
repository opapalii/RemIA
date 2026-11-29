import importlib.util
import unittest

if importlib.util.find_spec("PySide6"):
    from rem.gaming import Sesiones, atajo, perfiles_validos


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 no instalado")
class PruebasGaming(unittest.TestCase):
    def test_sesion_requiere_ventana_y_acaba_con_el_proceso(self):
        s = Sesiones()
        procesos = {12: "juego.exe", 44: "otro.exe"}
        self.assertFalse(s.actualizar(procesos, 9, 0))
        self.assertTrue(s.actualizar(procesos, 12, 1))
        self.assertFalse(s.actualizar(procesos, 9, 10))
        self.assertEqual(s.actual, "juego.exe")
        self.assertTrue(s.actualizar(procesos, 44, 25))
        self.assertEqual(s.ultima, ("juego.exe", 24))
        self.assertTrue(s.actualizar({12: "juego.exe"}, 9, 31))
        self.assertEqual(s.ultima, ("otro.exe", 6))
        self.assertIsNone(s.actual)

    def test_perfiles_y_atajos_validados(self):
        dato = {"nombre": "Prueba", "exe": "Mi Juego.EXE"}
        self.assertEqual(perfiles_validos([dato])["mi juego.exe"]["render"], "suspendido")
        for p in (dict(dato, exe=r"C:\Juego.exe"), dict(dato, vision="false"), dict(dato, render="rapido")):
            with self.assertRaises(ValueError):
                perfiles_validos([p])
        with self.assertRaises(ValueError):
            perfiles_validos([dato, dato])
        self.assertEqual(atajo("Alt + Ctrl + f9"), ("Ctrl+Alt+F9", 3, 0x78))
        for t in ("F9", "Ctrl+F12", "Ctrl+Alt+F9+T"):
            with self.assertRaises(ValueError):
                atajo(t)
