import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class PruebasLive2D(unittest.TestCase):
    def setUp(self):
        from rem import live2d

        self.live2d = live2d
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        raiz = Path(temporal.name)
        self.runtime = raiz / 'runtime'
        self.runtime.mkdir()
        for nombre in live2d.RUNTIME:
            (self.runtime / nombre).touch()
        self.carpeta = raiz / 'modelo'
        self.carpeta.mkdir()
        (self.carpeta / 'rem.moc3').write_bytes(b'MOC3\x01\x00\x00\x00')
        for nombre in ('textura #1.png', 'idle.motion3.json', 'listen.exp3.json'):
            (self.carpeta / nombre).touch()
        self.modelo = self.carpeta / 'Rem.model3.json'
        self.refs = {
            'Moc': 'rem.moc3', 'Textures': ['textura #1.png'],
            'Motions': {'Idle': [{'File': 'idle.motion3.json', 'Sound': 'no-se-reproduce.wav'}]},
            'Expressions': [{'Name': 'listening', 'File': 'listen.exp3.json'}],
        }

    def preparar(self):
        self.modelo.write_text(json.dumps({'Version': 3, 'FileReferences': self.refs}), encoding='utf-8')
        return self.live2d.preparar(self.modelo, self.runtime)

    def test_resuelve_archivos_y_no_habilita_audio_de_movimientos(self):
        plan = self.preparar()
        refs = plan['modelo']['FileReferences']
        self.assertTrue(refs['Textures'][0].endswith('/textura%20%231.png'))
        self.assertTrue(refs['Moc'].startswith('file:'))
        self.assertNotIn('Sound', refs['Motions']['Idle'][0])
        self.assertEqual(refs['Expressions'][0]['Name'], 'listening')
        self.assertEqual(len(plan['scripts']), 3)

    def test_rechaza_recursos_externos_y_faltantes(self):
        for ruta in ('https://ejemplo.invalid/textura.png', '../runtime/pixi.min.js', 'inexistente.png'):
            with self.subTest(ruta=ruta), self.assertRaises(ValueError):
                self.refs['Textures'] = [ruta]
                self.preparar()

    def test_rechaza_un_moc_incompatible_antes_de_abrir_el_visor(self):
        (self.carpeta / 'rem.moc3').write_bytes(b'MOC3\xff\x00\x00\x00')
        with self.assertRaisesRegex(ValueError, 'MOC3 inválido.*rem.moc3'):
            self.preparar()

    def test_carga_expresion_del_autor_y_mapa_local(self):
        self.refs['Expressions'] = [{'Name': 'exp_01', 'File': 'listen.exp3.json'}]
        (self.carpeta / 'remia.expresiones.json').write_text(json.dumps({'alegria': 'exp_01'}))
        (self.carpeta / 'listen.exp3.json').write_text(json.dumps({
            'FadeInTime': .4, 'Parameters': [
                {'Id': 'ParamMouthForm', 'Value': .63},
                {'Id': 'ParamEyeLOpen', 'Value': .8, 'Blend': 'Multiply'},
                {'Id': 'ParamAngleZ', 'Value': 2, 'Blend': 'Overwrite'},
                {'Id': 'ParamFoo', 'Value': 'inválido'},
            ],
        }))
        clip = self.preparar()['expresiones']['alegria']
        self.assertEqual(clip['entrada'], .4)
        self.assertEqual(clip['nombre'], 'exp_01')
        self.assertEqual([p['mezcla'] for p in clip['parametros']], ['Add', 'Multiply', 'Overwrite'])
