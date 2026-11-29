import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from rem.acciones import RegistroAcciones
from rem.cerebro import Cerebro
from rem.config import PREDETERMINADA
from rem.herramientas import Registro, normalizar_url
from rem.ollama import Cancelacion
from rem.plataforma import Orden, Plataforma


class ToolsWindows(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(PREDETERMINADA)
        self.plat = Mock(spec=Plataforma("windows"))
        self.plat.sistema = "windows"
        self.reg = Registro(self.cfg, self.plat, seguro=True)

    @patch("rem.herramientas_windows.volumen", return_value={"nivel": 35, "silenciado": False})
    def test_confirmacion_obligatoria_y_nivel(self, volumen):
        fijar = {"accion": "fijar", "nivel": 35}
        self.assertFalse(self.reg.ejecutar("volumen", fijar, confirmada=True).ok)
        self.assertFalse(self.reg.ejecutar("volumen", dict(fijar, nivel=101), confirmar=lambda _: True).ok)
        self.assertFalse(self.reg.ejecutar("volumen", dict(fijar, extra=3), confirmar=lambda _: True).ok)
        volumen.assert_not_called()
        visto = []
        r = self.reg.ejecutar("volumen", fijar, confirmar=lambda q: visto.append(q) or True)
        self.assertTrue(r.verificado)
        self.assertIn("35 %", visto[0])
        volumen.assert_called_once_with("fijar", 35)

    @patch("rem.herramientas_windows.volumen")
    def test_revocar_o_cancelar_antes_de_despachar(self, volumen):
        a = {"accion": "silenciar"}
        cancelar = Cancelacion()

        def revocar(_):
            self.cfg["herramientas"]["permisos"]["volumen"] = False
            return True

        self.assertFalse(self.reg.ejecutar("volumen", a, confirmar=revocar).ok)
        self.assertNotIn("volumen", {e["function"]["name"] for e in self.reg.esquemas()})
        self.assertFalse(self.reg.ejecutar("volumen", {"accion": "consultar"}).ok)
        self.cfg["herramientas"]["permisos"].clear()
        self.assertFalse(self.reg.ejecutar("volumen", a, confirmar=lambda _: cancelar.cancelar() or True,
                                          cancelacion=cancelar).ok)
        volumen.assert_not_called()

    def test_url_valida_y_registro_privado(self):
        self.plat.abrir_url.return_value = True, False, "Enviada"
        for direccion in ("file:///C:/Windows", "https://@example.org", "https://example.org\\@host"):
            self.assertIsNone(normalizar_url(direccion)[0])
        with tempfile.TemporaryDirectory() as tmp:
            self.reg.acciones = RegistroAcciones(Path(tmp) / "acciones.log", privado=True)
            url = "https://example.org/ruta_privada?token=oculto"
            d = self.reg.ejecutar("abrir_url", {"url": url}, confirmar=lambda _: True)
            self.assertTrue(d.ok)
            self.plat.abrir_url.assert_called_once_with(url, None)
            linea, = self.reg.acciones.ultimas()
            self.assertNotIn("privada", linea)
            self.assertNotIn("oculto", linea)
            self.assertEqual(json.loads(linea)["estado"], "enviada")

    @patch("rem.herramientas_windows.multimedia")
    def test_multimedia_envia_solo_accion_validada_y_confirmada(self, multimedia):
        a = {"accion": "siguiente"}
        self.assertFalse(self.reg.ejecutar("control_multimedia", a, confirmar=lambda _: False).ok)
        self.assertFalse(self.reg.ejecutar("control_multimedia", {"accion": "tecla libre"},
                                          confirmar=lambda _: True).ok)
        multimedia.assert_not_called()
        r = self.reg.ejecutar("control_multimedia", a, confirmar=lambda _: True)
        self.assertTrue(r.ok)
        self.assertFalse(r.verificado)
        multimedia.assert_called_once_with("siguiente")

    def test_terminal_bloqueada_aunque_este_en_catalogo(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "cmd.exe"
            exe.touch()
            self.plat.localizar.return_value = None, ""
            self.plat.aplicaciones_instaladas.return_value = [{
                "nombre": "Terminal de prueba", "alias": ["terminal de prueba"],
                "orden": Orden(comando=[str(exe)]),
            }]
            confirmar = Mock(return_value=True)
            r = self.reg.ejecutar("abrir_aplicacion", {"nombre": "Terminal de prueba"}, confirmar=confirmar)
            self.assertFalse(r.ok)
            confirmar.assert_not_called()
            self.plat.lanzar.assert_not_called()

    def test_busqueda_requiere_raiz_y_filtra_nombres(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            raiz = Path(tmp)
            (raiz / "prueba.txt").write_text("contenido", encoding="utf-8")
            (raiz / "prueba.key").touch()
            self.assertFalse(self.reg.ejecutar("buscar_archivos", {"texto": "prueba"}).ok)
            self.cfg["herramientas"]["carpetas_permitidas"] = [str(raiz)]
            d = self.reg.ejecutar("buscar_archivos", {"texto": "prueba"})
            self.assertEqual([Path(v["ruta"]).name for v in d.datos["resultados"]], ["prueba.txt"])

    @patch("rem.herramientas_windows.ventanas")
    @patch("rem.herramientas_windows.cambiar_ventana")
    def test_ventana_exacta_y_sin_ambiguedad(self, cambiar, ventanas):
        ventana = {"id": 20, "pid": 3, "titulo": "Documento", "aplicacion": "bloc"}
        ventanas.return_value = [ventana, dict(ventana, id=21, titulo="Otro")]
        a = {"accion": "minimizar", "objetivo": "bloc"}
        self.assertFalse(self.reg.ejecutar("gestionar_ventana", a, confirmar=lambda _: True).ok)
        cambiar.assert_not_called()
        cambiar.return_value = True, True, "Verificado"
        self.assertTrue(self.reg.ejecutar("gestionar_ventana", dict(a, objetivo="Documento"),
                                          confirmar=lambda q: "Documento" in q).verificado)
        cambiar.assert_called_once_with(ventana, "minimizar")

    @patch("rem.herramientas_windows.volumen", return_value={"nivel": 35, "silenciado": False})
    def test_cerebro_resuelve_orden_simple_sin_ollama(self, volumen):
        cerebro = Cerebro(self.cfg, Mock(), self.reg)
        emitir = Mock()
        r = cerebro.responder("Pon el volumen al 35 por ciento.", al_texto=emitir,
                              confirmar=lambda _: True)
        self.assertEqual(r["metricas"]["llamadas_modelo"], 0)
        self.assertEqual(r["acciones"][0]["datos"]["nivel"], 35)
        emitir.assert_called_once_with(r["texto"])
        volumen.assert_called_once_with("fijar", 35)

    @patch("rem.herramientas_windows.volumen", return_value={"nivel": 35, "silenciado": False})
    def test_gaming_bloquea_escritura_y_permite_consulta(self, volumen):
        cerebro = Cerebro(self.cfg, Mock(), self.reg)
        cerebro.en_juego = True
        confirmar = Mock()
        r = cerebro.responder("Pon el volumen al 35%", confirmar=confirmar)
        self.assertFalse(r["acciones"][0]["ok"])
        confirmar.assert_not_called()
        volumen.assert_not_called()
        r = cerebro.responder("Volumen actual")
        self.assertTrue(r["acciones"][0]["ok"])
        volumen.assert_called_once_with("consultar", None)
