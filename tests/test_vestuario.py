import copy
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class PruebasVestuario(unittest.TestCase):
    def setUp(self):
        from PySide6.QtGui import QImage
        from rem import config, live2d, vestuario

        self.v = vestuario
        self.opciones = copy.deepcopy(config.PREDETERMINADA['vestuario'])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.runtime = self.raiz / 'runtime'
        self.runtime.mkdir()
        for nombre in live2d.RUNTIME:
            (self.runtime / nombre).touch()
        self.modelo = self.raiz / 'uno'
        self.modelo.mkdir()
        (self.modelo / 'demo.moc3').write_bytes(b'MOC3\x01\x00\x00\x00')
        imagen = QImage(4, 4, QImage.Format_ARGB32)
        imagen.fill(0xffffffff)
        self.assertTrue(imagen.save(str(self.modelo / 'textura.png')))
        self.manifiesto = self.modelo / 'demo.model3.json'
        self.manifiesto.write_text(json.dumps({'Version': 3, 'FileReferences': {
            'Moc': 'demo.moc3', 'Textures': ['textura.png'],
        }}))

    def test_importa_por_raiz_y_no_duplica_al_revisar_permiso(self):
        rutas = self.v.detectar([self.raiz, self.modelo])
        self.assertEqual(list(rutas.values()), [self.manifiesto.resolve()])
        opciones = self.v.integrar(self.opciones, rutas)
        self.assertFalse(opciones['modelos'][0].get('autorizada'))
        opciones = self.v.integrar(opciones, rutas, 'Artista', 'Referencia de prueba')
        self.assertEqual(len(opciones['modelos']), 1)
        self.assertEqual(opciones['modelos'][0]['licencia'], 'Referencia de prueba')
        self.assertFalse(opciones['modelos'][0].get('autorizada'))


    def test_audita_integridad_y_detecta_movimiento_sin_grupo(self):
        clip = self.modelo / 'demo_act_normal_w.motion3.json'
        clip.write_text(json.dumps({'Curves': []}))
        plan, ficha = self.v.auditar(self.manifiesto, self.runtime)
        self.assertEqual(ficha, dict(texturas=1, movimientos=1, expresiones=0, fisicas=False))
        self.assertIn('Idle', plan['modelo']['FileReferences']['Motions'])
        clip.write_text('archivo dañado')
        with self.assertRaisesRegex(ValueError, 'JSON inválido'):
            self.v.auditar(self.manifiesto, self.runtime)

    def test_prioridad_modo_y_horario_y_activacion_explicita(self):
        ids = {'a', 'b', 'c'}
        modos, horas = self.v.validar_reglas({'gaming': 'c'}, [
            {'hora': '21:30', 'id': 'b'}, {'hora': '08:00', 'id': 'a'}], ids)
        opciones = dict(self.opciones, seleccionado='a', por_modo=modos, horarios=horas)
        antes = datetime(2026, 11, 29, 2)
        self.assertEqual(self.v.elegir(opciones, 'normal', ids, antes), 'a')
        opciones['automatico'] = True
        self.assertEqual(self.v.elegir(opciones, 'normal', ids, antes), 'b')
        self.assertEqual(self.v.elegir(opciones, 'gaming', ids, antes), 'c')
        with self.assertRaises(ValueError):
            self.v.validar_reglas({}, horas + horas, ids)
