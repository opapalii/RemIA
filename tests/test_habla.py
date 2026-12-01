import copy
import json
import math
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

from rem import config
from rem.habla import ErrorHabla, Hablante, MotorChatterbox, Reproductor, envolvente_rms
from rem.trabajador_tts import generar_con_referencia

AQUI = Path(__file__).parent
FALSO, JUGADOR = str(AQUI / "trabajador_falso.py"), str(AQUI / "jugador_falso.py")


def esperar(cond, segundos=8):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        if cond():
            return True
        time.sleep(0.02)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        d = Path(self._tmp.name)
        self.log_tts, self.log_rep = d / "tts.txt", d / "rep.txt"
        p = mock.patch.dict(os.environ, {"FAKE_TTS_LOG": str(self.log_tts), "FAKE_PLAYER_LOG": str(self.log_rep),
                                         "FAKE_PLAYER_SEG": "0.05", "FAKE_TTS_RETARDO": "0"})
        p.start()
        self.addCleanup(p.stop)
        self.cfg = copy.deepcopy(config.PREDETERMINADA)["salida"]
        self.raiz = d

    def motor(self, modo="ok"):
        m = MotorChatterbox(self.cfg, self.raiz, [sys.executable, FALSO, "--modo", modo])
        self.addCleanup(m.cerrar)
        return m

    def hablante(self, modo="ok"):
        h = Hablante(self.cfg, self.motor(modo), Reproductor([sys.executable, JUGADOR]))
        self.addCleanup(h.cerrar)
        return h

    def encendida(self, modo="ok"):
        h = self.hablante(modo)
        h.activar()
        self.assertTrue(esperar(lambda: h.estado == "lista"), h.estado)
        return h

    def textos(self, ruta):
        return ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []


def wav(ruta, trozos):
    """trozos: lista de (segundos, amplitud)."""
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        for seg, amp in trozos:
            w.writeframes(b"".join(struct.pack("<h", int(amp * math.sin(i / 5))) for i in range(int(16000 * seg))))


class PruebasEnvolvente(Base):
    def test_silencio_voz_silencio(self):
        ruta = self.raiz / "a.wav"
        wav(ruta, [(0.2, 0), (0.3, 12000), (0.2, 0)])
        env, paso = envolvente_rms(ruta)
        self.assertEqual(paso, 0.02)
        self.assertEqual(len(env), 35)
        self.assertLess(max(env[:8]), 0.05)
        self.assertGreater(min(env[12:22]), 0.8)
        self.assertLess(max(env[-8:]), 0.05)

    def test_archivo_inexistente_o_roto(self):
        self.assertEqual(envolvente_rms(self.raiz / "no.wav")[0], [])
        (self.raiz / "roto.wav").write_bytes(b"nada")
        self.assertEqual(envolvente_rms(self.raiz / "roto.wav")[0], [])


class PruebasMotor(Base):
    def test_chatterbox_recibe_exageracion_y_pausa_sin_pitch_artificial(self):
        from rem.expresion import Pauta

        self.cfg.update(proveedor="chatterbox", exageracion=.5)
        motor = MotorChatterbox(self.cfg, self.raiz)
        motor.proc = mock.Mock()
        motor.proc.poll.return_value = None
        motor._msgs.put({"tipo": "audio", "id": 1, "ruta": "respuesta.wav"})
        motor.generar("Me alegra.", Pauta("alegria", .5, .4, .1, 45, .08))
        datos = json.loads(motor.proc.stdin.write.call_args.args[0])
        self.assertAlmostEqual(datos["exageracion"], .58)
        self.assertEqual(datos["pausa_ms"], 45)
        self.assertNotIn("pitch", datos)
        self.assertNotIn("velocidad", datos)

    def test_selecciona_kokoro_sin_necesitar_el_clon_de_chatterbox(self):
        python = self.raiz / "python-kokoro"
        python.touch()
        self.cfg.update(proveedor="kokoro", python_kokoro=str(python), codigo="inexistente")
        m = MotorChatterbox(self.cfg, self.raiz)
        self.assertTrue(m.instalado)
        self.assertEqual(m.comando()[:2], [str(python), str(Path(__file__).parent.parent / "rem" / "trabajador_kokoro.py")])
        self.assertEqual(m.comando()[2:], ["--rubberband", self.cfg["kokoro_rubberband"]])
        python.unlink()
        self.assertIn("Kokoro", m.que_falta()[0])

    def test_rechaza_proveedor_desconocido(self):
        self.cfg["proveedor"] = "inventado"
        self.assertIn("desconocido", MotorChatterbox(self.cfg, self.raiz).que_falta()[0])

    def test_reutiliza_referencia_y_la_recarga_si_cambia(self):
        referencia = self.raiz / "referencia.wav"
        referencia.write_bytes(b"primera")
        motor = mock.Mock()
        motor.generate.return_value = "audio"
        audio, firma = generar_con_referencia(motor, "hola", {"exaggeration": 0.5}, str(referencia), None)
        self.assertEqual(audio, "audio")
        self.assertEqual(motor.generate.call_args.kwargs["audio_prompt_path"], str(referencia))
        _, firma = generar_con_referencia(motor, "otra", {"exaggeration": 0.7}, str(referencia), firma)
        self.assertNotIn("audio_prompt_path", motor.generate.call_args.kwargs)
        self.assertEqual(motor.generate.call_args.kwargs["exaggeration"], 0.7)
        referencia.write_bytes(b"referencia cambiada")
        generar_con_referencia(motor, "hola", {}, str(referencia), firma)
        self.assertEqual(motor.generate.call_args.kwargs["audio_prompt_path"], str(referencia))
        referencia.unlink()
        with self.assertRaises(FileNotFoundError):
            generar_con_referencia(motor, "hola", {}, str(referencia), firma)
        _, sin_firma = generar_con_referencia(motor, "hola", {}, "", firma)
        self.assertIsNone(sin_firma)
        self.assertNotIn("audio_prompt_path", motor.generate.call_args.kwargs)

    def test_cargar_generar_y_cerrar(self):
        m = self.motor()
        m.iniciar(10)
        self.assertEqual(m.dispositivo, "cuda")
        ruta, dur, gen = m.generar("Hola")
        self.assertTrue(Path(ruta).exists())
        self.assertEqual(self.textos(self.log_tts), ["Hola"])
        os.unlink(ruta)
        proc = m.proc
        m.cerrar()
        self.assertIsNotNone(proc.poll())

    def test_aviso_de_cpu_y_errores(self):
        m = self.motor("aviso")
        m.iniciar(10)
        self.assertIn("uso la CPU", m.aviso)
        with self.assertRaises(ErrorHabla) as cm:
            self.motor("carga_mala").iniciar(10)
        self.assertIn("no puedo cargar", str(cm.exception))

    def test_error_al_generar_y_proceso_que_muere(self):
        m = self.motor("error_generar")
        m.iniciar(10)
        with self.assertRaises(ErrorHabla) as cm:
            m.generar("esto falla")
        self.assertIn("sin memoria", str(cm.exception))
        self.assertTrue(Path(m.generar("esto no")[0]).exists())   # se recupera
        m2 = self.motor("muere")
        m2.iniciar(10)
        with self.assertRaises(ErrorHabla):
            m2.generar("hola")

    def test_si_tarda_demasiado_se_reinicia(self):
        self.cfg["timeout_s"] = 0.5
        m = self.motor("lento")
        m.iniciar(10)
        with self.assertRaises(ErrorHabla) as cm:
            m.generar("hola")
        self.assertIn("tarda demasiado", str(cm.exception))
        self.assertFalse(m.vivo)

    def test_que_falta_sin_comando_propio(self):
        self.cfg["proveedor"] = "chatterbox"
        self.cfg["python"] = str(self.raiz / "python-inexistente")
        self.cfg["codigo"] = str(self.raiz / "codigo-inexistente")
        m = MotorChatterbox(self.cfg, self.raiz)
        self.assertFalse(m.instalado)
        self.assertEqual(len(m.que_falta()), 2)
        self.assertTrue(m.comando()[1].endswith("trabajador_tts.py"))


class PruebasReproductor(Base):
    def test_audio_invalidado_antes_del_arranque_no_abre_el_reproductor(self):
        r = Reproductor([sys.executable, JUGADOR])
        token = threading.Event()
        token.set()
        inicio = mock.Mock()
        self.assertFalse(r.reproducir("viejo.wav", cancelacion=token, al_inicio=inicio))
        self.assertIsNone(r.proc)
        inicio.assert_not_called()

    def test_reproduce_y_se_para(self):
        r = Reproductor([sys.executable, JUGADOR])
        self.assertTrue(r.reproducir("a.wav"))
        self.assertEqual(self.textos(self.log_rep), ["a.wav"])
        os.environ["FAKE_PLAYER_SEG"] = "5"
        res = []
        t = threading.Thread(target=lambda: res.append(r.reproducir("b.wav")))
        t.start()
        self.assertTrue(esperar(lambda: len(self.textos(self.log_rep)) == 2))
        r.parar()
        t.join(5)
        self.assertEqual(res, [False])

    def test_winsound_se_puede_interrumpir_sin_bloquear(self):
        ruta = self.raiz / "sonido.wav"
        wav(ruta, [(5, 12000)])
        winsound = mock.Mock(SND_FILENAME=1, SND_ASYNC=2, SND_PURGE=4)
        with mock.patch.dict(sys.modules, {"winsound": winsound}):
            r = Reproductor(["winsound"])
            resultado = []
            t = threading.Thread(target=lambda: resultado.append(r.reproducir(ruta)))
            t.start()
            time.sleep(0.05)
            r.parar()
            t.join(1)
        self.assertEqual(resultado, [False])
        self.assertEqual(winsound.PlaySound.call_args_list[-1].args, (None, winsound.SND_PURGE))

    @unittest.skipIf(sys.platform.startswith("win"), "solo Linux")
    def test_sin_reproductor(self):
        with mock.patch("shutil.which", return_value=None):
            r = Reproductor()
        self.assertFalse(r.disponible)


class PruebasHablante(Base):
    def test_conserva_primera_frase_durante_carga_y_reanuda_tras_reposo(self):
        h = self.hablante()
        self.assertTrue(h.activar(precargar=False)[0])
        self.assertTrue(h.decir("Primera."))
        self.assertTrue(h.esperar_fin(10))
        self.assertEqual(h.reproducidas, 1)
        p = h.motor.proc
        h.suspender()
        self.assertTrue(esperar(lambda: p.poll() is not None))
        self.assertTrue(h.activa)
        self.assertTrue(h.decir("Segunda."))
        self.assertTrue(h.esperar_fin(10))
        self.assertEqual(h.reproducidas, 2)
        self.assertIsNot(h.motor.proc, p)

    def test_no_instalada_apagada_y_encendida(self):
        self.cfg["python_kokoro"] = str(self.raiz / "python-inexistente")
        h = Hablante(self.cfg, MotorChatterbox(self.cfg, self.raiz), Reproductor([sys.executable, JUGADOR]))
        self.assertEqual(h.estado, "no_instalada")
        self.assertFalse(h.activar()[0])
        self.assertFalse(h.decir("hola"))
        self.assertIn("/tts", h.activar()[1])
        h2 = self.hablante()
        self.assertEqual(h2.estado, "apagada")
        self.assertFalse(h2.decir("hola"))                       # apagada: no encola nada
        ok, msg = h2.activar()
        self.assertTrue(ok)
        self.assertIn("la primera vez tarda", msg)
        self.assertTrue(esperar(lambda: h2.estado == "lista"))
        self.assertIn("ya estaba encendida", h2.activar()[1])

    def test_dice_lo_limpio_en_orden_y_borra_los_temporales(self):
        h = self.encendida()
        eventos = []
        h.oyentes.append(eventos.append)
        self.assertTrue(h.decir("¡Nya~! Hola. *mueve la cola* ¿Qué tal? 🐱"))
        self.assertTrue(h.esperando())
        self.assertTrue(h.esperar_fin(8))
        self.assertEqual(self.textos(self.log_tts), ["Hola.", "¿Qué tal?"])
        rutas = self.textos(self.log_rep)
        self.assertEqual(len(rutas), 2)
        self.assertFalse(any(Path(r).exists() for r in rutas))
        self.assertEqual(h.reproducidas, 2)
        self.assertTrue(esperar(lambda: h.estado == "lista"))
        tipos = [e["tipo"] for e in eventos]
        self.assertEqual(tipos.count("inicio"), 2)
        self.assertEqual(tipos[-1], "fin")
        self.assertEqual(tipos.count("fin"), 1)                  # la boca se cierra solo al acabar todo
        self.assertGreater(len(eventos[0]["envolvente"]), 5)
        self.assertEqual(eventos[0]["texto"], "Hola.")

    def test_pauta_llega_con_la_frase_que_suena(self):
        from rem.expresion import Expresion
        h = self.encendida()
        eventos = []
        h.oyentes.append(eventos.append)
        a = Expresion({}, "").interpretar("¡Genial!")
        b = Expresion({}, "").interpretar("¿Y ahora?")
        h.decir("¡Genial!", a)
        h.decir("¿Y ahora?", b)
        self.assertTrue(h.esperar_fin(10))
        self.assertEqual([e["pauta"] for e in eventos if e["tipo"] == "inicio"], [a, b])

    def test_lo_que_no_se_pronuncia_no_se_encola(self):
        h = self.encendida()
        self.assertFalse(h.decir("🐱🐾 *ronronea* nya~"))
        self.assertFalse(h.esperando())
        self.assertEqual(self.textos(self.log_tts), [])

    def test_silenciar_corta_al_instante_y_se_puede_seguir_hablando(self):
        os.environ["FAKE_PLAYER_SEG"] = "1"
        h = self.encendida()
        eventos = []
        h.oyentes.append(eventos.append)
        h.decir("Uno. Dos. Tres. Cuatro. Cinco.")
        self.assertTrue(esperar(lambda: len(self.textos(self.log_rep)) >= 1))
        t0 = time.monotonic()
        h.silenciar()
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertFalse(h.esperando())
        self.assertEqual(h.estado, "lista")
        self.assertEqual(eventos[-1]["tipo"], "silencio")
        time.sleep(0.5)
        self.assertLessEqual(len(self.textos(self.log_rep)), 2)   # lo pendiente no llegó a sonar
        self.assertLess(h.reproducidas, 2)
        os.environ["FAKE_PLAYER_SEG"] = "0.05"
        self.assertTrue(h.decir("Otra vez."))
        self.assertTrue(h.esperar_fin(8))
        self.assertEqual(h.reproducidas, 1)

    def test_la_siguiente_frase_se_genera_mientras_suena_la_anterior(self):
        os.environ.update(FAKE_TTS_RETARDO="0.25", FAKE_PLAYER_SEG="0.25")
        h = self.encendida()
        t0 = time.monotonic()
        frase = "Esta es una frase bastante larga para que no se junte con la siguiente de ninguna manera"
        h.decir(". ".join(f"{frase} número {n}" for n in range(4)) + ".")
        self.assertTrue(h.esperar_fin(10))
        total = time.monotonic() - t0
        self.assertEqual(h.reproducidas, 4)
        self.assertLess(total, 1.7)    # en serie serían ≥ 2,0 s (4 × (0,25 + 0,25)); así ronda 1,25 s

    def test_error_de_carga_y_aviso_de_cpu_se_muestran(self):
        h = self.hablante("carga_mala")
        h.activar()
        self.assertTrue(esperar(lambda: h.estado == "error"))
        self.assertIn("no puedo cargar", "\n".join(h.detalle()))
        h2 = self.encendida("aviso")
        self.assertIn("uso la CPU", "\n".join(h2.detalle()))

    def test_un_fallo_al_generar_deja_el_estado_en_error_sin_colgarse(self):
        h = self.encendida("error_generar")
        h.decir("Esto falla.")
        self.assertTrue(esperar(lambda: h.estado == "error"))
        self.assertFalse(h.esperando())
        self.assertIn("sin memoria", h.error)

    def test_apagar_cierra_el_proceso(self):
        h = self.encendida()
        proc = h.motor.proc
        self.assertTrue(h.desactivar()[0])
        self.assertEqual(h.estado, "apagada")
        self.assertIsNotNone(proc.poll())
        self.assertIn("ya estaba apagada", h.desactivar()[1])


if __name__ == "__main__":
    unittest.main()
