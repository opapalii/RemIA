import unittest

from rem.estilo import (DIRECTIVAS, Gobernador, Segmentador, detectar_tono, feminizar, limpiar_para_voz,
                        trocear_para_voz)


class PruebasSegmentador(unittest.TestCase):
    def test_frases_completas_y_el_resto_al_final(self):
        s = Segmentador()
        self.assertEqual(s.alimentar("Hola. Soy "), ["Hola."])
        self.assertEqual(s.alimentar("Rem. ¿Y tú"), ["Soy Rem."])
        self.assertEqual(s.alimentar("?"), [])            # sin espacio detrás aún no se sabe si acaba
        self.assertEqual(s.resto(), "¿Y tú?")

    def test_no_corta_dentro_de_una_accion(self):
        s = Segmentador()
        self.assertEqual(s.alimentar("*mueve las orejitas. Y sonríe* ¡Hola! "), ["*mueve las orejitas. Y sonríe* ¡Hola!"])


class PruebasTono(unittest.TestCase):
    def test_tonos(self):
        self.assertEqual(detectar_tono("hola")[0], "normal")
        self.assertEqual(detectar_tono("tengo un error en python")[0], "tecnico")
        self.assertEqual(detectar_tono("me aburro")[0], "jugueton")
        self.assertEqual(detectar_tono("qué tal el cyberpunk")[0], "emocionada")
        self.assertEqual(detectar_tono("hoy estoy triste")[0], "carinoso")
        self.assertEqual(detectar_tono("ha muerto mi perro")[0], "serio")

    def test_lo_serio_se_mantiene_tres_turnos_y_se_corta_con_una_broma(self):
        t, n = detectar_tono("ha muerto mi perro")
        t, n = detectar_tono("vale", t, n)
        self.assertEqual((t, n), ("serio", 2))
        self.assertEqual(detectar_tono("jaja cuéntame un chiste", t, n)[0], "jugueton")

    def test_directivas_ajustan_longitud_al_tono(self):
        self.assertIn("breve", DIRECTIVAS["normal"])
        self.assertIn("desarrollas lo necesario", DIRECTIVAS["emocionada"])
        self.assertIn("explica los pasos necesarios", DIRECTIVAS["tecnico"])
        self.assertIn("dedica espacio a lo importante", DIRECTIVAS["carinoso"])


class PruebasGobernador(unittest.TestCase):
    def test_desactivar_estilo_felino_conserva_emojis_generales(self):
        g = Gobernador()
        g.nueva_respuesta(felino=False)
        self.assertEqual(g.frase("Nya, vale. 😺😊"), "Vale. 😊")

    def test_marcas_acciones_y_emojis_respetan_el_tono(self):
        g = Gobernador()
        g.nueva_respuesta("serio")
        self.assertEqual(g.frase("¡Nya~! Lo siento mucho. *baja las orejas* 🐱"), "Lo siento mucho.")
        g.nueva_respuesta("normal")
        self.assertEqual(g.frase("Nya, claro 🐾🎀"), "Nya, claro 🐾")

    def test_no_repite_la_misma_marca_en_respuestas_seguidas(self):
        g = Gobernador()
        g.nueva_respuesta()
        self.assertIn("nya", g.frase("Nya, vale.").lower())
        g.cerrar_respuesta()
        g.nueva_respuesta()
        self.assertNotIn("nya", g.frase("Nya, vale.").lower())

    def test_femenino_solo_hablando_de_si_misma(self):
        self.assertEqual(feminizar("Estoy listo y me siento muy contento."), "Estoy lista y me siento muy contenta.")
        self.assertEqual(feminizar("Tu coche está listo."), "Tu coche está listo.")


class PruebasVoz(unittest.TestCase):
    def test_limpiar_para_voz_quita_lo_que_no_se_pronuncia(self):
        t = "¡Nya~! *mueve la cola* Abre `ls -la` en /home/jan/x o https://a.b 🐱 --verbose. **Listo**"
        self.assertEqual(limpiar_para_voz(t), "Abre en o . Listo".replace(" .", "."))
        self.assertEqual(limpiar_para_voz("¡Nya~! Hola", interjecciones=True), "¡Nya! Hola")
        self.assertEqual(limpiar_para_voz("🐱🐾 *ronronea*"), "")
        self.assertEqual(limpiar_para_voz('[feliz] ¡Mira [el manual](https://example.test/)! <break/>'),
                         '¡Mira el manual!')

    def test_trocear_la_primera_frase_sola_y_sin_pasarse_de_largo(self):
        trozos = trocear_para_voz("Hola. Qué tal. Muy bien. Y tú. " + "palabra " * 60, max_chars=100)
        self.assertEqual(trozos[0], "Hola.")
        self.assertTrue(all(len(t) <= 100 for t in trozos))
        self.assertEqual(" ".join(trozos).split()[:2], ["Hola.", "Qué"])


if __name__ == "__main__":
    unittest.main()
