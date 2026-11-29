import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from windows import instalador


@unittest.skipUnless(os.name == 'nt', 'Instalador de Windows')
class PruebasInstalador(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name).resolve()
        self.inst = instalador.Instalacion(self.raiz / 'RemIA', self.raiz / 'escritorio', self.raiz / 'inicio')
        self.inst.raiz.mkdir()
        instalador.json_guardar(self.inst.raiz / 'conservar.json', {'marca': instalador.MARCA})
        self.inst.datos.mkdir()
        instalador.json_guardar(self.inst.estado, {'marca': instalador.MARCA, 'generacion': 'a' * 32})

    def test_copia_y_restauracion_sqlite_con_wal(self):
        p = self.inst.datos / 'memoria.sqlite3'
        with sqlite3.connect(p) as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE recuerdos (texto)')
            db.execute("INSERT INTO recuerdos VALUES ('Recuerdo privado')")
            db.commit()
            instalador.json_guardar(self.inst.datos / 'perfil.json', {'nombre': 'Prueba'})
            copia = self.raiz / 'copia.zip'
            self.inst.copia(copia)
        db.close()
        (self.inst.datos / 'voz.wav').write_bytes(b'recurso externo a la copia')
        instalador.json_guardar(self.inst.datos / 'perfil.json', {'nombre': 'Cambio'})
        self.inst.restaurar(copia)
        self.assertEqual(instalador.json_leer(self.inst.datos / 'perfil.json'), {'nombre': 'Prueba'})
        self.assertTrue((self.inst.datos / 'voz.wav').exists())
        with sqlite3.connect(p) as db:
            self.assertEqual(db.execute('SELECT texto FROM recuerdos').fetchone(), ('Recuerdo privado',))
        db.close()

    def test_rechaza_zip_que_intenta_salir_de_la_carpeta(self):
        copia = self.raiz / 'invalido.zip'
        with zipfile.ZipFile(copia, 'w') as z:
            z.writestr('copia.json', '{"formato": 1}')
            z.writestr('../archivo.json', '{}')
        with self.assertRaises(ValueError):
            self.inst.restaurar(copia)
        self.assertFalse((self.inst.raiz / 'archivo.json').exists())
        self.assertTrue(self.inst.datos.is_dir())

    def test_recupera_una_restauracion_interrumpida(self):
        precedente = self.inst.raiz / 'datos-anteriores'
        self.inst.datos.rename(precedente)
        (precedente / 'perfil.json').write_text('{}')
        (self.inst.raiz / 'datos-restaurar').mkdir()
        with self.inst.operacion():
            self.assertTrue((self.inst.datos / 'perfil.json').exists())
        self.assertFalse(precedente.exists())

    def test_diagnostico_no_exporta_contenido_ni_trazas(self):
        log = self.inst.datos / 'errores_rc.jsonl'
        log.write_text(json.dumps({'evento': 'error_inicio', 'fecha': '2026-11-29T10:11:12+00:00',
                                   'trace': 'ruta, identificador y secreto'}) + '\n', encoding='utf-8')
        salida = self.raiz / 'diagnostico.json'
        with patch.object(instalador, 'deteccion', return_value={'cuda': True}):
            self.inst.diagnostico(salida)
        self.assertEqual(instalador.json_leer(salida)['eventos'],
                         [{'fecha': '2026-11-29', 'evento': 'error_inicio'}])

    def test_empaquetado_excluye_modelos_y_datos(self):
        src = self.raiz / 'fuente'
        for ruta in ('rem/grafica.py', 'rem/assets/live2d/avatar.js', 'rem/assets/live2d/modelo.moc3',
                     'rem/assets/remia_presencia.png',
                     'rem/assets/live2d/live2dcubismcore.min.js', 'datos/perfil.json', '.venv/modelo.bin'):
            p = src / ruta
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('prueba')
        archivos = {rel.as_posix() for _, rel in instalador.archivos_programa(src)}
        self.assertEqual(archivos, {'rem/grafica.py', 'rem/assets/live2d/avatar.js'})


if __name__ == '__main__':
    unittest.main()
