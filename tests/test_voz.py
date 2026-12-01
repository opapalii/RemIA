import contextlib
import copy
import io
import json
import math
import os
import random
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

from rem import cli, config
from rem.ollama import Cancelacion
from rem.voz import ErrorVoz
from rem.voz.activacion import Activacion
from rem.voz.audio import (BLOQUE_BYTES, Detector, Grabacion, GrabadoraProceso, GrabadoraSD,
                           _bucle, a_16k_mono, elegir_grabadora, escribir_wav, rms)
from rem.voz.servicio import Escucha, Voz
from rem.voz.eco import Eco
from rem.voz.whisper import ReconocedorWhisper, limpiar_transcripcion
from rem.voz.faster import ReconocedorFaster

CFG = {"silencio_s": 0.5, "espera_voz_s": 5, "max_s": 10, "umbral": 0}


class PruebasActivacion(unittest.TestCase):
    def test_prefijo_exacto_y_ventana_de_conversacion(self):
        reloj = mock.Mock(return_value=100)
        activar = Activacion({}, reloj)
        self.assertIsNone(activar.filtrar("Le dije rem."))
        self.assertIsNone(activar.filtrar("Remolino"))
        self.assertEqual(activar.filtrar("¡Rém, ¿qué hora es?"), "¿qué hora es?")
        self.assertEqual(activar.filtrar("¿Y en Roma?"), "¿Y en Roma?")
        reloj.return_value = 146
        self.assertIsNone(activar.filtrar("¿Y en Roma?"))
        self.assertIsNone(activar.filtrar("Premio de la semana"))
        self.assertIsNone(activar.filtrar("Un frame de vídeo"))
        self.assertEqual(activar.filtrar("Prem, dime la hora."), "dime la hora.")

    def test_palabra_sola_abre_un_turno_si_la_conversacion_esta_desactivada(self):
        activar = Activacion({"palabra_activacion": "Hola Ada", "conversacion_manos_libres": False}, lambda: 10)
        self.assertEqual(activar.filtrar("Hola, Ada."), "")
        self.assertEqual(activar.filtrar("Dime la hora"), "Dime la hora")
        self.assertIsNone(activar.filtrar("Otra pregunta"))


def bloque(amp, tasa=16000, canales=1):
    n = int(tasa * 0.1)
    return b"".join(struct.pack("<h", amp if (i // 40) % 2 else -amp) * canales for i in range(n))


class PruebasAudio(unittest.TestCase):
    def test_rms_y_conversiones(self):
        self.assertEqual(rms(b""), 0.0)
        self.assertAlmostEqual(rms(struct.pack("<hh", 3000, -3000)), 3000)
        a48 = struct.pack("<6h", 3, 6, 9, 30, 30, 30)
        self.assertEqual(struct.unpack("<2h", a_16k_mono(a48, 48000, 1)), (6, 30))
        est = struct.pack("<4h", 10, 30, -10, 10)
        self.assertEqual(struct.unpack("<2h", a_16k_mono(est, 16000, 2)), (20, 0))
        self.assertEqual(len(a_16k_mono(bloque(1000, 44100), 44100, 1)), 3200)  # 100 ms a 16 kHz

    def test_wav(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "a.wav"
            escribir_wav(ruta, bloque(500))
            with wave.open(str(ruta)) as w:
                self.assertEqual((w.getframerate(), w.getnchannels(), w.getsampwidth()), (16000, 1, 2))
                self.assertEqual(w.getnframes(), 1600)


class PruebasDetector(unittest.TestCase):
    def correr(self, niveles, **kw):
        d = Detector(**kw)
        for n in niveles:
            if d.alimentar(n) in ("fin", "sin_voz", "max"):
                break
        return d

    def test_solo_silencio(self):
        self.assertEqual(self.correr([10] * 50, espera_voz_s=1.0).estado, "sin_voz")

    def test_frase_completa(self):
        d = self.correr([10] * 5 + [4000] * 8 + [10] * 20, silencio_s=0.5)
        self.assertEqual((d.estado, d.inicio, d.ultimo_voz), ("fin", 5, 13))

    def test_un_golpe_suelto_no_es_voz(self):
        d = self.correr([10] * 5 + [4000] + [10] * 20, espera_voz_s=1.0)
        self.assertEqual(d.estado, "sin_voz")

    def test_umbral_automatico_segun_el_ruido_de_fondo(self):
        ruidoso = self.correr([100] * 5 + [280] * 6, espera_voz_s=60)   # umbral = 300
        self.assertEqual(ruidoso.estado, "esperando")
        self.assertEqual(self.correr([100] * 5 + [400] * 3, espera_voz_s=60).estado, "hablando")

    def test_una_pausa_corta_no_corta_la_frase_y_el_maximo_si(self):
        d = self.correr([10] * 5 + [4000] * 3 + [10] * 3 + [4000] * 3 + [10] * 20, silencio_s=1.0)
        self.assertEqual(d.ultimo_voz, 14)
        self.assertEqual(self.correr([10] * 5 + [4000] * 200, max_s=1.0).estado, "max")

    def test_fin_adaptativo_reserva_mas_tiempo_segun_la_frase(self):
        casos = [
            ([4000] * 8, 6),
            ([4000] * 5 + [10] * 5 + [4000] * 3, 7),
            ([4000] * 30, 10),
        ]
        for frase, espera in casos:
            with self.subTest(bloques=len(frase)):
                d = self.correr([10] * 5 + frase + [10] * 12, fin_adaptativo=True)
                self.assertEqual((d.estado, d.n - d.ultimo_voz), ("fin", espera))

    def test_prerrollo_y_atenuacion_de_ruido_sin_modificar_la_voz(self):
        plan = [bloque(100)] * 15 + [bloque(4000)] * 8 + [bloque(100)] * 10
        sin_filtro = _bucle(iter(plan).__next__, CFG, None, None)
        filtrado = _bucle(iter(plan).__next__, dict(CFG, atenuar_ruido=True), None, None)
        self.assertEqual(sin_filtro.pcm, b"".join(plan[12:26]))
        self.assertEqual(filtrado.pcm, bloque(25) * 3 + bloque(4000) * 8 + bloque(25) * 3)

    def test_cancelacion_durante_lectura_descarta_el_bloque(self):
        cancelacion = Cancelacion()
        estados = []

        def leer():
            cancelacion.cancelar()
            return bloque(100)

        rec = _bucle(leer, CFG, cancelacion, estados.append)
        self.assertEqual((rec.motivo, rec.pcm, estados), ("cancelado", b"", []))

    def test_eco_retrasado_y_ruido_no_abren_un_turno(self):
        rng = random.Random(72)
        referencia = [rng.randrange(-1000, 1000) for _ in range(600)]
        eco = Eco()
        eco.iniciar([x * 16 for x in referencia], 1)

        def pcm(muestras):
            return struct.pack("<1600h", *(x for x in muestras for _ in range(16)))

        repetido = pcm([x // 2 for x in referencia[50:150]])
        voz_nueva = pcm([rng.randrange(-3000, 3000) for _ in range(100)])
        self.assertTrue(eco.coincide(repetido, rms(repetido), 1.31))
        self.assertFalse(eco.coincide(voz_nueva, rms(voz_nueva), 1.31))
        eco.terminar(1.16)
        self.assertTrue(eco.coincide(repetido, rms(repetido), 1.31))
        self.assertFalse(eco.coincide(repetido, rms(repetido), 1.6))

    def test_vad_en_manos_libres_rechaza_zumbido_fuerte_y_abre_con_voz(self):
        zumbido = struct.pack("<1600h", *(int(4800 * math.sin(i * math.tau * 50 / 16000))
                                         for i in range(1600)))
        plan = [bloque(30)] * 5 + [zumbido] * 8 + [bloque(4000)] * 8 + [bloque(30)] * 10
        consumidos = iter(enumerate(plan))
        leidos = []
        estados = []

        def leer():
            i, pcm = next(consumidos)
            leidos.append(i)
            return pcm

        rec = _bucle(leer, dict(CFG, espera_voz_s=None, fin_adaptativo=True), None,
                     lambda estado: estados.append((estado, leidos[-1])),
                     lambda pcm, nivel: False)
        self.assertIn(("hablando", 14), estados)
        self.assertAlmostEqual(rec.fin_voz_s, .3)


def script_audio(pre, habla, post):
    return ("import sys,time,struct\n"
            "b=lambda a:b''.join(struct.pack('<h',a if (i//40)%2 else -a) for i in range(1600))\n"
            f"for x in [b(0)]*{pre}+[b(4000)]*{habla}+[b(0)]*{post}:\n"
            "    sys.stdout.buffer.write(x);sys.stdout.buffer.flush();time.sleep(0.1)\n"
            "time.sleep(30)\n")


def grabadora_falsa(codigo):
    return GrabadoraProceso("falsa", [sys.executable, "-c", codigo], lambda d: [])


class PruebasGrabadoraProceso(unittest.TestCase):
    def test_graba_una_frase_y_corta_en_el_silencio(self):
        t0 = time.monotonic()
        rec = grabadora_falsa(script_audio(5, 8, 30)).grabar(CFG)
        self.assertEqual(rec.motivo, "fin")
        self.assertLess(time.monotonic() - t0, 4)
        self.assertEqual(len(rec.pcm), 14 * BLOQUE_BYTES)  # 0,3 s de margen a cada lado
        self.assertGreater(rms(rec.pcm[5 * BLOQUE_BYTES:8 * BLOQUE_BYTES]), 3000)

    def test_sin_voz(self):
        rec = grabadora_falsa(script_audio(30, 0, 0)).grabar(dict(CFG, espera_voz_s=1.0))
        self.assertEqual((rec.motivo, rec.pcm), ("sin_voz", b""))

    def test_cancelar(self):
        canc = Cancelacion()
        threading.Timer(0.4, canc.cancelar).start()
        t0 = time.monotonic()
        rec = grabadora_falsa(script_audio(60, 0, 0)).grabar(CFG, canc)
        self.assertEqual(rec.motivo, "cancelado")
        self.assertLess(time.monotonic() - t0, 2)

    def test_errores_claros(self):
        with self.assertRaises(ErrorVoz) as cm:
            grabadora_falsa("import sys; sys.stderr.write('boom'); sys.exit(2)").grabar(CFG)
        self.assertIn("boom", str(cm.exception))
        with self.assertRaises(ErrorVoz):
            GrabadoraProceso("x", ["programa_que_no_existe_zzz"], lambda d: []).grabar(CFG)

    def test_avisa_de_los_cambios_de_estado(self):
        estados = []
        grabadora_falsa(script_audio(5, 8, 30)).grabar(CFG, al_estado=estados.append)
        self.assertEqual(estados, ["calibrando", "esperando", "hablando", "fin"])


class SDFalso:
    class PortAudioError(Exception):
        pass

    def __init__(self, dispositivos, tasas=(16000,), plan=None):
        self.dispositivos, self.tasas, self.plan, self.abiertos = dispositivos, tasas, plan or [], []
        self.RawInputStream = self._crear

    def query_devices(self, device=None, kind=None):
        return self.dispositivos if device is None and kind is None else {"default_samplerate": 48000}

    def _crear(self, **kw):
        if kw["samplerate"] not in self.tasas or kw["channels"] != 1:
            raise self.PortAudioError("Invalid sample rate")
        self.abiertos.append(kw)
        plan = self.plan

        class S:
            def start(s):
                def corre():
                    for amp in plan:
                        kw["callback"](bloque(amp, kw["samplerate"]), 0, None, None)
                        time.sleep(0.01)
                threading.Thread(target=corre, daemon=True).start()
            stop = close = lambda s: None
        return S()


USB = [{"name": "HDMI", "max_input_channels": 0}, {"name": "Micrófono USB", "max_input_channels": 1}]


class PruebasSounddevice(unittest.TestCase):
    PLAN = [0] * 5 + [4000] * 8 + [0] * 30

    def test_graba(self):
        sd = SDFalso(USB, plan=self.PLAN)
        rec = GrabadoraSD(sd).grabar(CFG)
        self.assertEqual((rec.motivo, len(rec.pcm)), ("fin", 14 * BLOQUE_BYTES))

    def test_si_16k_no_vale_prueba_la_tasa_del_dispositivo(self):
        sd = SDFalso(USB, tasas=(48000,), plan=self.PLAN)
        rec = GrabadoraSD(sd).grabar(CFG)
        self.assertEqual(sd.abiertos[0]["samplerate"], 48000)
        self.assertEqual((rec.motivo, len(rec.pcm)), ("fin", 14 * BLOQUE_BYTES))

    def test_elegir_microfono_por_nombre_y_error_si_no_existe(self):
        sd = SDFalso(USB, plan=self.PLAN)
        GrabadoraSD(sd).grabar(dict(CFG, microfono="usb"))
        self.assertEqual(sd.abiertos[0]["device"], 1)
        with self.assertRaises(ErrorVoz):
            GrabadoraSD(sd).grabar(dict(CFG, microfono="no existe"))
        self.assertEqual(GrabadoraSD(sd).listar(), [("1", "Micrófono USB")])

    def test_ninguna_tasa_valida(self):
        with self.assertRaises(ErrorVoz):
            GrabadoraSD(SDFalso(USB, tasas=())).grabar(CFG)

    def test_elegir_grabadora(self):
        g, _ = elegir_grabadora({}, sd=SDFalso(USB))
        self.assertEqual(g.nombre, "sounddevice")
        sin = SDFalso([{"name": "HDMI", "max_input_channels": 0}])
        g, notas = elegir_grabadora({}, sd=sin, which=lambda n: None, sistema="linux")
        self.assertIsNone(g)
        self.assertTrue(any("arecord" in n for n in notas))
        g, _ = elegir_grabadora({}, sd=sin, which=lambda n: "/usr/bin/" + n if n == "parec" else None,
                                sistema="linux")
        self.assertEqual((g.nombre, "--rate=16000" in g.comando_base), ("parec", True))
        g, _ = elegir_grabadora({}, sd=sin, which=lambda n: "/usr/bin/arecord" if n == "arecord" else None,
                                sistema="linux")
        self.assertEqual(g.nombre, "arecord")
        g, _ = elegir_grabadora({}, sd=sin, which=lambda n: "/x", sistema="windows")
        self.assertIsNone(g)


FALSO = """import sys, json, os, time
open(os.environ["FAKE_ARGS"], "w").write(json.dumps(sys.argv[1:]))
m = os.environ.get("FAKE_MODO", "ok")
if m == "ok":
    print(" [BLANK_AUDIO] Abre Discord, por favor. ")
elif m == "error":
    sys.stderr.write("modelo corrupto"); sys.exit(3)
else:
    time.sleep(30)
"""


class PruebasWhisper(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.script = self.dir / "fake_whisper.py"
        self.script.write_text(FALSO, encoding="utf-8")
        self.modelo = self.dir / "ggml-small.bin"
        self.modelo.write_bytes(b"x")
        self.args = self.dir / "args.json"
        p = mock.patch.dict(os.environ, {"FAKE_ARGS": str(self.args), "FAKE_MODO": "ok"})
        p.start()
        self.addCleanup(p.stop)

    def rec(self, **kw):
        return ReconocedorWhisper([sys.executable, str(self.script)], self.modelo, hilos=3, **kw)

    def test_comando_y_texto_limpio(self):
        self.assertEqual(self.rec().transcribir("a.wav"), "Abre Discord, por favor.")
        a = json.loads(self.args.read_text())
        self.assertEqual(a, ["-m", str(self.modelo), "-f", "a.wav", "-l", "es", "-nt", "-np",
                             "-t", "3", "-ng"])
        self.rec(gpu=True).transcribir("a.wav")
        self.assertNotIn("-ng", json.loads(self.args.read_text()))

    def test_errores_tiempo_y_cancelacion(self):
        os.environ["FAKE_MODO"] = "error"
        with self.assertRaises(ErrorVoz) as cm:
            self.rec().transcribir("a.wav")
        self.assertIn("código 3", str(cm.exception))
        self.assertIn("modelo corrupto", str(cm.exception))
        os.environ["FAKE_MODO"] = "lento"
        with self.assertRaises(ErrorVoz) as cm:
            self.rec(timeout_s=0.6).transcribir("a.wav")
        self.assertIn("tardó más", str(cm.exception))
        canc = Cancelacion()
        threading.Timer(0.4, canc.cancelar).start()
        t0 = time.monotonic()
        self.assertEqual(self.rec().transcribir("a.wav", canc), "")
        self.assertLess(time.monotonic() - t0, 3)

    def test_sin_modelo(self):
        with self.assertRaises(ErrorVoz):
            ReconocedorWhisper(["x"], self.dir / "no_existe.bin").transcribir("a.wav")

    def test_limpiar_transcripcion(self):
        for vacio in ("[BLANK_AUDIO]", " (música) ", "♪♪", "Subtítulos realizados por la comunidad de Amara.org"):
            self.assertEqual(limpiar_transcripcion(vacio), "", vacio)
        self.assertEqual(limpiar_transcripcion("Hola (risas) qué tal\n"), "Hola qué tal")

    def test_detectar_programa_y_modelo(self):
        (self.dir / "modelos").mkdir()
        for n in ("ggml-base.bin", "ggml-small.bin", "ggml-small.en.bin"):
            (self.dir / "modelos" / n).write_bytes(b"x")
        r, notas = ReconocedorWhisper.detectar({}, self.dir, which=lambda n: "/usr/bin/whisper-cli" if n == "whisper-cli" else None)
        self.assertEqual((r.comando_base, os.path.basename(r.modelo), notas), (["/usr/bin/whisper-cli"], "ggml-small.bin", []))
        r, notas = ReconocedorWhisper.detectar({}, self.dir, which=lambda n: None)
        self.assertIsNone(r)
        self.assertIn("No encuentro whisper-cli (whisper.cpp).", notas)
        (self.dir / "whisper").mkdir()
        (self.dir / "whisper" / "whisper-cli").write_text("x")
        r, _ = ReconocedorWhisper.detectar({}, self.dir, which=lambda n: None)
        self.assertEqual(r.comando_base, [str(self.dir / "whisper" / "whisper-cli")])
        r, notas = ReconocedorWhisper.detectar({"ejecutable": "/no/existe", "modelo": "/no/modelo.bin"}, self.dir, which=lambda n: None)
        self.assertIsNone(r)
        self.assertEqual(len(notas), 2)
        solo_en = self.dir / "solo_en"
        (solo_en / "modelos").mkdir(parents=True)
        (solo_en / "modelos" / "ggml-small.en.bin").write_bytes(b"x")
        r, notas = ReconocedorWhisper.detectar({}, solo_en, which=lambda n: "/x")
        self.assertIsNone(r)  # los modelos .en solo entienden inglés

    def test_detectar_expande_rutas_configuradas_con_tilde(self):
        ejecutable = self.dir / "whisper-cli"
        modelo = self.dir / "ggml-small.bin"
        ejecutable.write_text("x")
        modelo.write_bytes(b"x")
        with mock.patch("rem.voz.whisper.os.path.expanduser",
                        side_effect=lambda ruta: ruta.replace("~/", str(self.dir) + os.sep)):
            r, notas = ReconocedorWhisper.detectar(
                {"ejecutable": "~/whisper-cli", "modelo": "~/ggml-small.bin"},
                self.dir, which=lambda n: None)
        self.assertEqual(r.comando_base, [str(ejecutable)])
        self.assertEqual(r.modelo, str(modelo))
        self.assertEqual(notas, [])


class GrabFalsa:
    nombre = "falsa"

    def __init__(self, rec):
        self.rec = rec

    def grabar(self, cfg, cancelacion=None, al_estado=None):
        return self.rec

    def listar(self):
        return [("0", "Micro A"), ("1", "Micro B")]


class RecFalso:
    def __init__(self, texto="abre discord", error=None):
        self.texto, self.error, self.rutas, self.wav = texto, error, [], None
        self.comando_base, self.modelo, self.idioma, self.hilos, self.gpu = ["w"], "m.bin", "es", 4, False

    def transcribir(self, ruta, cancelacion=None):
        self.rutas.append(ruta)
        with wave.open(ruta) as w:
            self.wav = (w.getframerate(), w.getnchannels(), w.getsampwidth())
        if self.error:
            raise self.error
        return self.texto


CFGV = {"voz": {"microfono": ""}}
PCM = bloque(3000)


class PruebasServicio(unittest.TestCase):
    def test_faster_recibe_pcm_en_memoria_sin_crear_wav(self):
        reconocedor = mock.Mock(spec=["transcribir_pcm"])
        reconocedor.transcribir_pcm.return_value = "Hola, Rem."
        with mock.patch("rem.voz.servicio.tempfile.mkstemp", side_effect=AssertionError("no debe crear audio")):
            escucha = Voz(CFGV, GrabFalsa(Grabacion(PCM, "fin")), reconocedor).escuchar()
        self.assertEqual(escucha.texto, "Hola, Rem.")
        reconocedor.transcribir_pcm.assert_called_once_with(PCM, None)

    def test_no_escucha_mientras_rem_habla(self):
        grabadora = mock.Mock()
        voz = Voz(CFGV, grabadora, RecFalso())
        voz.bloqueo_externo = lambda: True
        with self.assertRaises(ErrorVoz):
            voz.escuchar()
        grabadora.grabar.assert_not_called()

    def test_flujo_normal_y_no_se_conserva_el_audio(self):
        rec = RecFalso()
        e = Voz(CFGV, GrabFalsa(Grabacion(PCM, "fin")), rec).escuchar()
        self.assertEqual((e.texto, e.motivo), ("abre discord", "fin"))
        self.assertEqual(rec.wav, (16000, 1, 2))
        self.assertFalse(os.path.exists(rec.rutas[0]))

    def test_sin_voz_y_cancelado_no_llaman_a_whisper(self):
        rec = RecFalso()
        for motivo in ("sin_voz", "cancelado"):
            e = Voz(CFGV, GrabFalsa(Grabacion(b"", motivo)), rec).escuchar()
            self.assertEqual((e.texto, e.motivo), ("", motivo))
        self.assertEqual(rec.rutas, [])

    def test_errores(self):
        rec = RecFalso(error=ErrorVoz("fallo"))
        with self.assertRaises(ErrorVoz):
            Voz(CFGV, GrabFalsa(Grabacion(PCM)), rec).escuchar()
        self.assertFalse(os.path.exists(rec.rutas[0]))  # tampoco queda si falla
        v = Voz(CFGV, GrabFalsa(Grabacion(PCM)), RecFalso())
        v.bloqueada = True
        with self.assertRaises(ErrorVoz) as cm:
            v.escuchar()
        self.assertIn("hablando", str(cm.exception))
        with self.assertRaises(ErrorVoz) as cm:
            Voz(CFGV, None, None).escuchar()
        self.assertIn("no está lista", str(cm.exception))

    def test_ayuda_de_instalacion(self):
        texto = "\n".join(Voz(CFGV, None, None, ["nota x"], "/home/yo/RemIA").estado_texto())
        for frag in ("NO disponible", "nota x", "sudo pacman -S whisper-cpp", "curl -L -o /home/yo/RemIA/modelos/ggml-small.bin",
                     "huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin", "alsa-utils"):
            self.assertIn(frag, texto)
        ok = Voz(CFGV, GrabFalsa(Grabacion()), RecFalso())
        self.assertTrue(ok.lista)
        self.assertEqual(ok.ayuda_instalacion(), [])


class PruebasInterfazDeVoz(unittest.TestCase):
    def test_precargas_configurables_desactivadas(self):
        cfg = copy.deepcopy(config.PREDETERMINADA)
        cfg['ollama']['precargar'] = False
        cfg['salida'].update(activada=True, precargar=False)
        cliente, registro, cerebro = mock.Mock(), mock.Mock(avisos=[]), mock.Mock(modelo='modelo')
        cliente.nombre_real.return_value = 'modelo'
        hablante = mock.Mock(estado='apagada')
        hablante.esperando.return_value = False
        with mock.patch('builtins.input', return_value='/salir'), \
             mock.patch('rem.cli.Sesion', return_value=mock.Mock()), mock.patch('rem.cli._precargar') as precargar, \
             mock.patch('rem.cli._comando', return_value=False), contextlib.redirect_stdout(io.StringIO()):
            cli._consola(cfg, [], cerebro, cliente, registro, None, None, None,
                         Voz(cfg, None, None), hablante, {'voz': False, 'micro': True})
        precargar.assert_not_called()
        hablante.activar.assert_not_called()

    def test_manoslibres_se_activa_y_desactiva_solo_con_pcm(self):
        rec = mock.Mock(spec=["transcribir_pcm"])
        voz = Voz(CFGV, GrabFalsa(Grabacion()), rec)
        _, _, estado, _, _ = self.ejecutar('/manoslibres on', voz)
        self.assertTrue(estado['manoslibres'])
        _, _, estado, _, _ = self.ejecutar('/manoslibres off', voz, estado=estado)
        self.assertFalse(estado['manoslibres'])
        _, _, estado, _, _ = self.ejecutar('/manoslibres on', Voz(CFGV, GrabFalsa(Grabacion()), RecFalso()))
        self.assertNotIn('manoslibres', estado)

    def test_manoslibres_escucha_turno_y_vuelve_al_modo_manual(self):
        cfg = copy.deepcopy(config.PREDETERMINADA)
        cfg['salida']['activada'] = False
        voz = Voz(cfg, GrabFalsa(Grabacion()), mock.Mock(spec=['transcribir_pcm']))
        hablante = mock.Mock(estado='lista')
        hablante.esperando.return_value = False
        cliente, registro, cerebro, sesion = mock.Mock(), mock.Mock(avisos=[]), mock.Mock(modelo='modelo'), mock.Mock()
        cliente.nombre_real.return_value = 'modelo'
        resultado = {'r': {'texto': 'respuesta', 'cancelado': False, 'metricas': {}}}
        estado = {'voz': False, 'micro': True}
        with mock.patch('builtins.input', side_effect=['/manoslibres on', '/salir']), \
             mock.patch('rem.cli.Sesion', return_value=sesion), mock.patch('rem.cli._precargar'), \
             mock.patch('rem.cli._escuchar', side_effect=[(Escucha('hola'), None), (None, None)]) as escucha, \
             mock.patch('rem.cli._turno', return_value=resultado) as turno, \
             mock.patch('rem.cli._comando', return_value=False), contextlib.redirect_stdout(io.StringIO()):
            cli._consola(cfg, [], cerebro, cliente, registro, None, None, None, voz, hablante, estado)
        self.assertEqual(escucha.call_count, 2)
        self.assertEqual(turno.call_args.args[1], 'hola')
        self.assertFalse(estado['manoslibres'])

    def ejecutar(self, linea, voz, estado=None, cfg=None):
        estado = {"voz": False} if estado is None else estado
        cfg = cfg or {"voz": {"microfono": ""}}
        guardados = []
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            manejado = cli._cmd_voz(linea, voz, cfg, estado, guardar=guardados.append)
        return manejado, salida.getvalue(), estado, cfg, guardados

    def test_modo_voz_solo_si_esta_lista(self):
        _, texto, estado, *_ = self.ejecutar("/voz on", Voz(CFGV, None, None))
        self.assertFalse(estado["voz"])
        self.assertIn("pacman", texto)
        _, texto, estado, *_ = self.ejecutar("/voz on", Voz(CFGV, GrabFalsa(Grabacion()), RecFalso()))
        self.assertTrue(estado["voz"])
        _, _, estado, *_ = self.ejecutar("/voz off", Voz(CFGV, None, None), {"voz": True})
        self.assertFalse(estado["voz"])

    def test_micros_y_micro(self):
        v = Voz(CFGV, GrabFalsa(Grabacion()), RecFalso())
        self.assertIn("1: Micro B", self.ejecutar("/micros", v)[1])
        manejado, texto, _, cfg, guardados = self.ejecutar("/micro 1", v)
        self.assertEqual((cfg["voz"]["microfono"], len(guardados)), ("1", 1))
        self.assertEqual(self.ejecutar("/micro auto", v, cfg=cfg)[3]["voz"]["microfono"], "")
        self.assertFalse(self.ejecutar("/nombre", v)[0])  # no es un comando de voz

    def test_micro_on_off_no_cambia_el_dispositivo(self):
        v = Voz(CFGV, GrabFalsa(Grabacion()), RecFalso())
        cfg = {"voz": {"microfono": "1"}}
        _, _, estado, _, _ = self.ejecutar("/micro on", v, cfg=cfg)
        self.assertTrue(estado["micro"] and estado["voz"])
        _, _, estado, cfg, guardados = self.ejecutar("/micro off", v, estado=estado, cfg=cfg)
        self.assertFalse(estado["micro"] or estado["voz"])
        self.assertEqual(cfg["voz"]["microfono"], "1")
        self.assertEqual(guardados, [])

    def test_micro_off_bloquea_hablar_pero_permite_chat_escrito(self):
        cfg = copy.deepcopy(config.PREDETERMINADA)
        cfg["salida"]["activada"] = False
        voz = Voz(cfg, GrabFalsa(Grabacion()), RecFalso())
        hablante = mock.Mock(estado="apagada")
        hablante.esperando.return_value = False
        registro = mock.Mock(avisos=[])
        cliente = mock.Mock()
        cliente.nombre_real.return_value = "modelo"
        cerebro = mock.Mock(modelo="modelo")
        sesion = mock.Mock()
        respuesta = {"r": {"texto": "respuesta", "cancelado": False, "metricas": {}}}
        with mock.patch("builtins.input", side_effect=["/micro off", "/hablar", "hola por escrito", "/salir"]), \
             mock.patch("rem.cli.Sesion", return_value=sesion), mock.patch("rem.cli._precargar"), \
             mock.patch("rem.cli._escuchar") as escuchar, mock.patch("rem.cli._turno", return_value=respuesta) as turno, \
             mock.patch("rem.cli._comando", return_value=False), contextlib.redirect_stdout(io.StringIO()):
            cli._consola(cfg, [], cerebro, cliente, registro, None, None, None, voz, hablante,
                         {"voz": False, "micro": True})
        escuchar.assert_not_called()
        self.assertEqual(turno.call_args.args[1], "hola por escrito")

        hablante.esperando.side_effect = [True, False]
        with mock.patch("builtins.input", side_effect=["/hablar", "/salir"]), \
             mock.patch("rem.cli.Sesion", return_value=sesion), mock.patch("rem.cli._precargar"), \
             mock.patch("rem.cli._escuchar") as escuchar, mock.patch("rem.cli._comando", return_value=False), \
             contextlib.redirect_stdout(io.StringIO()):
            cli._consola(cfg, [], cerebro, cliente, registro, None, None, None, voz, hablante,
                         {"voz": False, "micro": True})
        escuchar.assert_not_called()
        hablante.silenciar.assert_not_called()


class PruebasFaster(unittest.TestCase):
    def test_worker_persistente_reutiliza_proceso_y_caduca(self):
        import io

        proc = mock.Mock()
        proc.poll.return_value = None
        proc.stdin = io.BytesIO()
        proc.stdout = io.BytesIO(b'{"texto":"uno"}\n{"texto":"dos"}\n{"texto":"tres"}\n')
        rec = ReconocedorFaster("python", "modelo")
        rec.retener_s = 120
        with mock.patch("rem.voz.faster.subprocess.Popen", return_value=proc) as lanzar:
            rec.preparar()
            self.assertEqual(proc.stdin.getvalue(), b"")
            self.assertEqual(rec.transcribir_pcm(b"\x01\x00"), "uno")
            self.assertEqual(rec.transcribir_pcm(b"\x02\x00"), "dos")
            self.assertEqual(rec.transcribir_pcm(b"\x03\x00", palabra="Rém"), "tres")
            lanzar.assert_called_once()
        self.assertEqual(proc.stdin.getvalue(), b"\x02\x00\x00\x00\x01\x00\x02\x00\x00\x00\x02\x00"
                         b"\x02\x00\x00\x80\x04R\xc3\xa9m\x03\x00")
        rec.retener_s = 0
        rec.caducar()
        self.assertFalse(rec.residente)
        self.assertTrue(proc.stdin.closed and proc.stdout.closed)

    def test_envia_pcm_por_stdin_y_limpia_texto(self):
        proc = mock.Mock(returncode=0)
        proc.communicate.return_value = (b'{"texto":"Hola [ruido] Rem"}', b"")
        rec = ReconocedorFaster("python", "modelo")
        with mock.patch("rem.voz.faster.subprocess.Popen", return_value=proc):
            self.assertEqual(rec.transcribir_pcm(b"\x01\x00"), "Hola Rem")
        proc.communicate.assert_called_once_with(input=b"\x01\x00", timeout=0.2)

    def test_cancelar_termina_el_proceso_de_reconocimiento(self):
        proc = mock.Mock(pid=123, returncode=None)
        proc.poll.return_value = None
        proc.communicate.side_effect = [subprocess.TimeoutExpired("stt", 0.2), (b"", b"")]
        canc = Cancelacion()
        canc.cancelar()
        with mock.patch("rem.voz.faster.subprocess.Popen", return_value=proc), \
             mock.patch("rem.voz.faster.subprocess.run"):
            self.assertEqual(ReconocedorFaster("python", "modelo").transcribir_pcm(PCM, canc), "")
        proc.kill.assert_called_once()

    def test_escuchar_devuelve_texto_o_error(self):
        class V:
            def __init__(self, r=None, e=None):
                self.r, self.e = r, e

            def escuchar(self, canc, aviso):
                aviso("esperando")
                if self.e:
                    raise self.e
                return self.r
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli._escuchar(V(Escucha("hola")))[0].texto, "hola")
            self.assertEqual(cli._escuchar(V(e=ErrorVoz("sin micro")))[1], "sin micro")


if __name__ == "__main__":
    unittest.main()
