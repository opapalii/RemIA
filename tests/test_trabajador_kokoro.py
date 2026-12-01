import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from types import SimpleNamespace
from unittest import mock

from rem.trabajador_kokoro import aplicar_pitch, main, normalizar_texto
from rem.estilo import limpiar_para_voz


class PruebasTrabajadorKokoro(unittest.TestCase):
    def test_normalizacion_de_texto_hablado(self):
        numeros = {0: 'cero', 1: 'uno', 2: 'dos', 5: 'cinco', 12: 'doce', 21: 'veintiuno', 25: 'veinticinco', 50: 'cincuenta', 1234: 'mil doscientos treinta y cuatro'}
        convertir = lambda n, **kw: numeros[n]
        casos = {
            '¿Qué tal, niña? ¡Bien!': '¿Qué tal, niña? ¡Bien!',
            '**Hola** *ronronea* 🐾 :) ~ [aquí](https://ejemplo.es)': 'Hola aquí',
            'Mira https://ejemplo.es y #prueba @casa': 'Mira y prueba casa',
            'Visita https://ejemplo.es. ¡Gracias!': 'Visita. ¡Gracias!',
            '12,50 € y $1,25; 50%': 'doce euros con cincuenta céntimos y un dólar con veinticinco céntimos; cincuenta por ciento',
            '2,50 litros': 'dos coma cinco cero litros',
            '1.234 y 2 €': 'mil doscientos treinta y cuatro y dos euros',
            '¡1 €!': '¡un euro!',
            '21 €': 'veintiún euros',
        }
        for entrada, esperado in casos.items():
            with self.subTest(entrada=entrada):
                self.assertEqual(normalizar_texto(entrada, convertir), esperado)
        self.assertTrue(limpiar_para_voz('¿Qué tal?').startswith('¿'))

    def test_pitch_cero_y_error_conservan_el_original(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "voz.wav")
            with wave.open(ruta, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\0" * 8)
            with open(ruta, "rb") as f:
                original = f.read()
            with mock.patch("rem.trabajador_kokoro.subprocess.run") as ejecutar:
                aplicar_pitch(ruta, 0, "rubberband")
                ejecutar.assert_not_called()
                ejecutar.side_effect = subprocess.CalledProcessError(1, "rubberband")
                with self.assertRaises(subprocess.CalledProcessError):
                    aplicar_pitch(ruta, 2, "rubberband")
            with open(ruta, "rb") as f:
                self.assertEqual(f.read(), original)

    def test_pitch_conserva_formato_y_duracion(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "voz.wav")
            with wave.open(ruta, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\0" * 8)
            def procesar(cmd, **kw):
                self.assertEqual(cmd[1:6], ["--fine", "--formant", "--quiet", "--pitch", "2"])
                shutil.copyfile(cmd[-2], cmd[-1])
            with mock.patch("rem.trabajador_kokoro.subprocess.run", side_effect=procesar):
                aplicar_pitch(ruta, 2, "rubberband")
            with wave.open(ruta, "rb") as w:
                self.assertEqual(w.getnframes(), 4)

    def test_protocolo_y_recuperacion_tras_error(self):
        audio = mock.MagicMock()
        audio.__len__.return_value = 4
        audio.__mul__.return_value.astype.return_value.tobytes.return_value = b"\0" * 8
        numpy = mock.Mock()
        numpy.concatenate.return_value = audio
        numpy.isfinite.return_value.all.return_value = True
        numpy.clip.return_value = audio
        motor = mock.MagicMock()
        motor.side_effect = [RuntimeError("fallo"), [SimpleNamespace(audio=mock.Mock())]]
        kokoro = SimpleNamespace(KPipeline=mock.Mock(return_value=motor))
        entrada = io.StringIO('null\n{"id": 1, "texto": "uno"}\n{"id": 3, "texto": "mal", "velocidad": 0}\n'
                              '{"id": 2, "texto": "dos", "pitch": 2, "velocidad": 1.2}\n{"cmd": "salir"}\n')
        salida, errores = io.StringIO(), io.StringIO()
        with mock.patch.dict(sys.modules, {"numpy": numpy, "torch": mock.Mock(), "kokoro": kokoro,
                                          "num2words": SimpleNamespace(num2words=lambda n, **kw: str(n))}), \
             mock.patch.object(sys, "stdin", entrada), mock.patch.object(sys, "stdout", salida), \
             mock.patch.object(sys, "stderr", errores), \
             mock.patch("rem.trabajador_kokoro.aplicar_pitch") as pitch:
            self.assertEqual(main([]), 0)
        mensajes = [json.loads(linea) for linea in salida.getvalue().splitlines()]
        self.assertEqual([m["tipo"] for m in mensajes], ["listo", "error", "error", "audio"])
        self.assertEqual(mensajes[1]["id"], 1)
        self.assertEqual(mensajes[2]["id"], 3)
        self.assertEqual(mensajes[3]["id"], 2)
        ruta = mensajes[3]["ruta"]
        try:
            with wave.open(ruta, "rb") as w:
                self.assertEqual((w.getframerate(), w.getnchannels(), w.getnframes()), (24000, 1, 4))
        finally:
            os.unlink(ruta)
        motor.load_voice.assert_called_once_with("ef_dora")
        self.assertEqual(motor.call_args.kwargs["speed"], 1.2)
        pitch.assert_called_once_with(ruta, 2.0, "rubberband")


if __name__ == "__main__":
    unittest.main()
