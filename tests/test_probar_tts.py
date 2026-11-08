import importlib.util
import tempfile
import unittest
import wave
from pathlib import Path

RUTA = Path(__file__).resolve().parent.parent / "probar_tts.py"
spec = importlib.util.spec_from_file_location("probar_tts", RUTA)
tts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tts)  # solo usa la librería estándar al importarse (torch va dentro de main)


class PruebasMedicionTTS(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_las_frases_caben_en_el_limite_de_la_demo_oficial(self):
        self.assertTrue(all(len(t) <= tts.LIMITE_DEMO for _, t in tts.FRASES))

    def test_guardar_wav_recorta_lo_que_se_sale_de_rango(self):
        ruta = self.dir / "a.wav"
        tts.guardar_wav(ruta, [0.0, 0.5, 2.0, -2.0], 24000)
        with wave.open(str(ruta)) as w:
            self.assertEqual((w.getframerate(), w.getnchannels(), w.getnframes()), (24000, 1, 4))
            datos = w.readframes(4)
        import struct
        self.assertEqual(struct.unpack("<4h", datos), (0, 16383, 32767, -32768))

    def test_medir_calcula_duracion_tiempo_real_y_guarda_los_audios(self):
        filas = tts.medir(lambda texto: [0.1] * 48000, [("a", "hola"), ("b", "adiós")], 24000,
                          self.dir, "cpu")
        self.assertEqual([f["nombre"] for f in filas], ["a", "b"])
        self.assertAlmostEqual(filas[0]["audio_s"], 2.0)
        self.assertGreaterEqual(filas[0]["rtf"], 0)
        self.assertTrue(all(Path(f["wav"]).is_file() for f in filas))

    def test_un_fallo_de_una_frase_no_para_la_medicion(self):
        def generar(texto):
            if texto == "mal":
                raise RuntimeError("CUDA out of memory")
            return [0.0] * 24000
        filas = tts.medir(generar, [("a", "mal"), ("b", "bien")], 24000, self.dir, "cuda")
        self.assertIn("out of memory", filas[0]["error"])
        self.assertAlmostEqual(filas[1]["audio_s"], 1.0)
        texto = "\n".join(tts.lineas_resumen("cuda", {"carga (s)": "3.0"}, filas))
        self.assertIn("ERROR", texto)
        self.assertIn("x", texto)

    def test_las_lecturas_de_memoria_no_rompen_sin_nvidia_smi(self):
        self.assertIn(type(tts.vram_usada_mib()), (int, type(None)))
        self.assertIn(type(tts.ram_mib()), (int, type(None)))


if __name__ == "__main__":
    unittest.main()
