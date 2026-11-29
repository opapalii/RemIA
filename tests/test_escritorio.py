import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class PruebasEscritorio(unittest.TestCase):
    def test_posicion_relativa_se_recupera_en_otro_monitor(self):
        from PySide6.QtCore import QPoint, QRect, QSize
        from rem.escritorio import posicion_inicial

        tamano = QSize(200, 320)
        area = QRect(-1280, 40, 1280, 680)
        self.assertEqual(posicion_inicial([25, 10], tamano, area), QPoint(-1255, 50))
        self.assertEqual(posicion_inicial([5000, 9000], tamano, area), QPoint(-200, 400))
        self.assertEqual(posicion_inicial([None, 'x'], tamano, area), posicion_inicial([], tamano, area))

    def test_limita_en_monitor_izquierdo_sin_invocar_coordenadas_del_primario(self):
        from PySide6.QtCore import QPoint, QRect, QSize
        from rem.escritorio import limitar

        area = QRect(-1280, 0, 1280, 980)
        tamano = QSize(236, 349)
        self.assertEqual(limitar(QPoint(-80, 1000), tamano, area), QPoint(-236, 631))
        self.assertEqual(limitar(QPoint(-1400, -30), tamano, area), QPoint(-1280, 0))

    def test_geometria_a_150_por_ciento(self):
        from PySide6.QtCore import QRect
        from rem.escritorio import escalar_rectangulo

        origen = QRect(1920, 0, 1920, 1080)
        destino = QRect(1920, 0, 1280, 720)
        ventana = QRect(2070, 75, 1500, 750)
        self.assertEqual(escalar_rectangulo(ventana, origen, destino, 1.5), QRect(2020, 50, 1000, 500))

    def test_fullscreen_y_superficies_validas(self):
        from PySide6.QtCore import QRect
        from rem.escritorio import borde_superior, cubre_monitor

        monitor = QRect(0, 0, 1920, 1080)
        self.assertTrue(cubre_monitor(monitor.adjusted(1, 1, -1, -1), monitor))
        self.assertFalse(cubre_monitor(QRect(0, 0, 1920, 1040), monitor))
        candidatas = {1: QRect(0, 150, 800, 250), 2: QRect(0, 460, 400, 180)}
        self.assertEqual(borde_superior(candidatas, 35, 330, 1040), 2)
        self.assertIsNone(borde_superior(candidatas, 1700, 330, 1040))
        candidatas[1].setHeight(350)
        self.assertIsNone(borde_superior(candidatas, 35, 330, 1040))
