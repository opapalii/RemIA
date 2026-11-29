import unittest

from rem.comportamiento import Comportamiento, ajustes_validos, extracto


class PruebasComportamiento(unittest.TestCase):
    def setUp(self):
        self.t = 0
        self.opciones = ajustes_validos({})
        self.politica = Comportamiento(self.opciones, lambda: self.t, lambda minimo, _: minimo)

    def test_no_acumula_paseos_y_reserva_tiempo_tras_actividad(self):
        self.t = 40
        self.assertIsNone(self.politica.siguiente(False, True))
        self.politica.actividad()
        self.t = 60
        self.assertIsNone(self.politica.siguiente(True, True))
        self.t = 76
        self.assertEqual(self.politica.siguiente(True, True), 'paseo')
        self.assertNotEqual(self.politica.siguiente(True, True), 'paseo')

    def test_ignora_primer_plano_inicial_y_comparte_pausa_con_cursor(self):
        self.assertIsNone(self.politica.ventana(33, True))
        self.assertEqual(self.politica.cursor(True, True), 'cursor')
        self.assertIsNone(self.politica.cursor(True, True))
        self.t = 8
        self.assertIsNone(self.politica.ventana(50, True))
        self.t = 16
        self.assertEqual(self.politica.ventana(71, True), 'ventana')
        self.assertIsNone(self.politica.ventana(71, True))
        self.assertIsNone(self.politica.ventana(None, True))

    def test_perfiles_silencian_autonomia_y_conservan_estados_de_voz(self):
        self.t = 100
        for modo in ('concentracion', 'gaming'):
            self.opciones['modo'] = modo
            self.assertIsNone(self.politica.siguiente(True, True))
            self.assertIsNone(self.politica.cursor(True, True))
            self.assertEqual(self.politica.estado('hablando'), 'hablando')
            self.assertEqual(self.politica.estado('lista'), 'descanso')
        self.assertEqual(self.politica.estado('lista', moviendo=True), 'desplazamiento')
        self.assertEqual(self.politica.estado('hablando', detenido=True), 'descanso')

    def test_frecuencias_independientes_y_descanso(self):
        self.opciones.update(frecuencia_movimiento='nunca', frecuencia_interacciones='frecuente')
        self.politica.reiniciar()
        self.t = 17
        self.assertEqual(self.politica.siguiente(True, True), 'idle')
        self.assertIsNone(self.politica.siguiente(True, True))
        self.t = 60
        self.assertEqual(self.politica.estado('lista'), 'descanso')
        self.politica.actividad()
        self.assertEqual(self.politica.estado('lista'), 'lista')
        self.opciones.update(frecuencia_movimiento='frecuente', frecuencia_interacciones='nunca')
        self.politica.reiniciar()
        self.t = 77
        self.assertEqual(self.politica.siguiente(True, True), 'paseo')

    def test_recorta_en_limite_y_respeta_palabras(self):
        self.assertEqual(extracto('hola  qué\n tal'), 'hola qué tal')
        self.assertEqual(extracto('uno dos tres cuatro', 13), '…tres cuatro')
        self.assertEqual(extracto('a' * 100, 10), '…' + 'a' * 9)
        self.assertEqual(extracto('uno dos tres cuatro', 12, inicio=True), 'uno dos…')
