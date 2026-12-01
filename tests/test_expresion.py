import unittest

from rem.expresion import Expresion


class PruebasExpresion(unittest.TestCase):
    def test_siete_pautas_locales(self):
        pares = {
            "Enhorabuena, lo lograste.": "alegria",
            "¿Qué encontraste?": "curiosidad",
            "¡Qué sorpresa!": "sorpresa",
            "Lo siento mucho.": "preocupacion",
            "Vamos paso a paso.": "concentracion",
            "¡Ja, qué gracioso!": "diversion",
            "No me alegra esa noticia.": "neutral",
        }
        for frase, esperado in pares.items():
            with self.subTest(esperado):
                self.assertEqual(Expresion({}, "").interpretar(frase).estado, esperado)

    def test_contexto_serio_y_modos_limitan_expresividad(self):
        expresion = Expresion({"intensidad": 100}, "Estoy triste")
        self.assertTrue(expresion.seria)
        self.assertEqual(expresion.interpretar("¡Qué gracioso!").estado, "preocupacion")
        for modo, limite in [("gaming", .3), ("concentracion", .4)]:
            expresion = Expresion({"intensidad": 100}, "", modo)
            self.assertEqual(expresion.interpretar("¡Qué sorpresa!").estado, "neutral")
            self.assertEqual(expresion.interpretar("¡Genial!").intensidad, limite)

    def test_intensidad_pausas_y_apagado(self):
        self.assertIsNone(Expresion({"activada": False}, "tema serio").interpretar("¡Genial!"))
        self.assertIsNone(Expresion({"intensidad": 0}, "").interpretar("¡Genial!"))
        completa = Expresion({}, "").interpretar("¿Y ahora?")
        parcial = Expresion({}, "").interpretar("¿Y ahora")
        self.assertGreater(completa.pausa_ms, 0)
        self.assertEqual(parcial.pausa_ms, 0)
        tranquila = Expresion({}, "").interpretar("La cita es mañana.")
        suspenso = Expresion({}, "").interpretar("Puede que llegue…")
        self.assertGreater(suspenso.pausa_ms, tranquila.pausa_ms)
        self.assertLess(Expresion({}, "").interpretar("Lo siento mucho.").exageracion, 0)
        sin_prosodia = Expresion({"pitch": 0, "velocidad": 0, "pausas": 0}, "").interpretar("¡Genial!")
        self.assertEqual((sin_prosodia.pitch, sin_prosodia.velocidad, sin_prosodia.pausa_ms), (0, 0, 0))
