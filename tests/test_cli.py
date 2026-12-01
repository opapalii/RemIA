import contextlib
import copy
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from rem import cli, config
from rem.herramientas import Registro
from rem.rutinas import Almacen, Rutina

from .falsos import ControlMusicaFalso, PlataformaFalsa, app_instalada

ID = "6habFhsOp2NvshLv26DqMb"


class HablanteFalso:
    def __init__(self, estado="lista", decir_ok=True):
        self.estado, self.dichas, self.llamadas, self.decir_ok = estado, [], [], decir_ok

    def activar(self):
        self.llamadas.append("on")
        return True, "He encendido mi voz; la primera vez tarda unos segundos en cargar."

    def desactivar(self):
        self.llamadas.append("off")
        return True, "He apagado mi voz."

    def silenciar(self):
        self.llamadas.append("silencio")

    def decir(self, t):
        self.dichas.append(t)
        return self.decir_ok

    def detalle(self):
        return ["Estado de mi voz: lista", "Reproductor: pw-play"]


def capturar(f, *a, **k):
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        r = f(*a, **k)
    return r, salida.getvalue()


class PruebasComandosHabla(unittest.TestCase):
    def setUp(self):
        self.cfg, self.h, self.guardados = copy.deepcopy(config.PREDETERMINADA), HablanteFalso(), []

    def cmd(self, linea):
        return capturar(cli._cmd_habla, linea, self.h, self.cfg, lambda c: self.guardados.append(copy.deepcopy(c)))

    def test_encender_y_apagar_se_recuerdan(self):
        ok, t = self.cmd("/habla on")
        self.assertTrue(ok)
        self.assertIn("He encendido mi voz", t)
        self.assertTrue(self.guardados[-1]["salida"]["activada"])
        self.assertIn("apagado", self.cmd("/habla off")[1])
        self.assertFalse(self.guardados[-1]["salida"]["activada"])
        self.assertIn("lista", self.cmd("/habla")[1])

    def test_silencio_decir_y_tts(self):
        self.assertIn("en silencio", self.cmd("/silencio")[1])
        self.assertEqual(self.h.llamadas, ["silencio"])
        self.assertIn("Uso: /decir", self.cmd("/decir")[1])
        self.assertIn("(hablando)", self.cmd("/decir hola mundo")[1])
        self.assertEqual(self.h.dichas, ["hola mundo"])
        self.h.decir_ok = False
        self.assertIn("Ahora no puedo hablar", self.cmd("/decir hola")[1])
        self.assertIn("Reproductor: pw-play", self.cmd("/tts")[1])
        self.assertFalse(self.cmd("/otra")[0])


class PruebasTurnoConVoz(unittest.TestCase):
    def test_la_consola_conserva_simbolos_y_texto_original(self):
        original = '¡Hola! **Qué ilusión** 🐾 12,50 € y 50%.'
        class Cerebro:
            def responder(self, texto, al_texto, al_evento, confirmar, cancelacion):
                al_texto(original)
                return {"texto": original, "cancelado": False, "metricas": {}}
        hablante = HablanteFalso()
        salida = cli.Salida(SimpleNamespace(anotar=lambda t: None))
        resultado, impreso = capturar(cli._turno, Cerebro(), 'hola', salida, hablante)
        self.assertIn(original, impreso)
        self.assertEqual(resultado['r']['texto'], original)
        self.assertEqual(hablante.dichas, [original])

    def test_cada_frase_se_pinta_y_se_dice_y_ctrl_c_calla(self):
        class Cerebro:
            def responder(self, texto, al_texto, al_evento, confirmar, cancelacion):
                al_texto("Hola. ")
                al_texto("Soy Rem. ")
                return {"texto": "Hola. Soy Rem.", "cancelado": False, "metricas": {}}
        h = HablanteFalso()
        salida = cli.Salida(cli.Sesion(None) if False else SimpleNamespace(anotar=lambda t: None))
        res, texto = capturar(cli._turno, Cerebro(), "hola", salida, h)
        self.assertEqual(h.dichas, ["Hola. ", "Soy Rem. "])
        self.assertIn("Rem: Hola. Soy Rem.", texto)
        self.assertEqual(res["r"]["texto"], "Hola. Soy Rem.")

    def test_la_aplicacion_expone_la_voz_al_cerebro(self):
        app = cli.AppRem(HablanteFalso("apagada"))
        self.assertEqual(app.estado_voz(), "apagada")
        self.assertTrue(app.activar_voz()[0])
        self.assertTrue(app.desactivar_voz()[0])


class PruebasComandosProgramar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        d = Path(self._tmp.name)
        self.plat = PlataformaFalsa(instaladas=[app_instalada("Discord", ["/usr/bin/discord"])])
        self.registro = Registro(copy.deepcopy(config.PREDETERMINADA), self.plat, datos_dir=d,
                                 control_musica=ControlMusicaFalso())
        self.almacen = Almacen(d / "rutinas.json")
        self.cerebro = SimpleNamespace(rutinas=self.almacen)

    def ejecutar(self, linea):
        return capturar(cli._cmd_programar, linea, self.cerebro, self.registro)

    def test_rutinas_vacias_enseñan_como_crearlas(self):
        ok, t = self.ejecutar("/rutinas")
        self.assertTrue(ok)
        self.assertIn('Cuando te diga "quiero jugar a Minecraft"', t)

    def test_listar_probar_y_borrar(self):
        self.almacen.guardar(Rutina("minecraft", ["quiero jugar a minecraft"],
                                    [{"herramienta": "abrir_aplicacion", "argumentos": {"nombre": "discord"}}]))
        self.assertIn("minecraft: «quiero jugar a minecraft» -> abrir discord", self.ejecutar("/rutinas")[1])
        self.assertIn("abrir discord: OK, comprobado", self.ejecutar("/rutina probar Minecraft")[1])
        self.assertEqual([o.comando for o in self.plat.lanzados], [["/usr/bin/discord"]])
        self.assertIn("No tengo", self.ejecutar("/rutina probar nada")[1])
        self.assertIn("Rutina borrada", self.ejecutar("/rutina borrar minecraft")[1])
        self.assertEqual(self.almacen.rutinas, {})
        self.assertIn("Uso:", self.ejecutar("/rutina")[1])

    def test_favoritos_de_musica(self):
        self.assertIn("Favoritos: 0", self.ejecutar("/musica")[1])
        t = self.ejecutar(f"/musica añadir mi playlist de gaming https://open.spotify.com/playlist/{ID}?si=x")[1]
        self.assertIn("Guardado: «mi playlist de gaming»", t)
        t = self.ejecutar("/musica")[1]
        self.assertIn("Favoritos: 1: mi playlist de gaming", t)
        self.assertIn("Control de Spotify: falso", t)
        self.assertIn("Favorito borrado", self.ejecutar("/musica borrar mi playlist de gaming")[1])
        self.assertIn("Uso:", self.ejecutar("/musica añadir solo_un_nombre")[1])
        self.assertIn("Uso:", self.ejecutar("/musica añadir nombre https://youtube.com/x")[1])
        self.assertIn("Premium", self.ejecutar("/musica api")[1])

    def test_otros_comandos_no_son_de_este_grupo(self):
        self.assertFalse(self.ejecutar("/nombre")[0])


if __name__ == "__main__":
    unittest.main()
