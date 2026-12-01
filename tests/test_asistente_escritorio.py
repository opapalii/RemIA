import copy
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rem.agenda import Agenda, fecha
from rem.arquitectura import LLMProvider
from rem.cerebro import Cerebro
from rem.config import PREDETERMINADA
from rem.herramientas import Registro
from rem.ollama import Cancelacion
from rem.plataforma import Orden, Plataforma
from rem.rutinas import Almacen, Rutina


class AsistenteEscritorio(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name)
        self.cfg = copy.deepcopy(PREDETERMINADA)
        self.registro = Registro(self.cfg, Plataforma("windows"), seguro=True, datos_dir=self.ruta)
        self.modelo = Mock(spec=LLMProvider)
        self.almacen = Almacen(self.ruta / "rutinas.json")
        self.cerebro = Cerebro(self.cfg, None, self.registro, proveedor=self.modelo, rutinas=self.almacen)

    def ejecutar(self, nombre, **args):
        return self.registro.ejecutar(nombre, args, confirmar=lambda _: True)

    def test_tarea_explicita_y_recordatorio_recuperado_una_vez(self):
        r = self.cerebro.responder("Crea una tarea: Entregar el informe", confirmar=lambda _: True)
        self.assertIn("Tarea 1 guardada", r["texto"])
        self.assertIn("Entregar el informe", self.ejecutar("tareas", operacion="listar").mensaje)
        self.assertTrue(self.ejecutar("tareas", operacion="editar", id=1, prioridad="alta", proyecto="Web").verificado)
        self.assertIn("prioridad alta · Web", self.ejecutar("tareas", operacion="listar").mensaje)
        self.assertTrue(self.ejecutar("tareas", operacion="completar", id=1).verificado)
        self.assertTrue(self.ejecutar("recordatorios", operacion="crear", texto="Revisar el correo",
                                      cuando="2030-01-10 09:00+00:00").ok)
        self.assertTrue(self.ejecutar("temporizadores", operacion="crear", texto="Té", segundos=30).ok)
        reiniciada = Agenda(self.registro.agenda.ruta, lambda: datetime(2030, 1, 11, tzinfo=timezone.utc).timestamp())
        self.assertEqual({f["texto"] for f in reiniciada.vencidos()}, {"Revisar el correo", "Té"})
        self.assertEqual(reiniciada.vencidos(), [])
        self.modelo.chat.assert_not_called()

    def test_recurrencia_salta_ocurrencias_anteriores(self):
        inicio = datetime(2030, 1, 1, 8, tzinfo=timezone.utc).timestamp()
        self.registro.agenda.reloj = lambda: inicio
        self.assertTrue(self.ejecutar("recordatorios", operacion="crear", texto="Correo",
                                      cuando="2030-01-02 09:00", repetir=1, zona="UTC").ok)
        ahora = datetime(2030, 1, 9, 10, tzinfo=timezone.utc).timestamp()
        agenda = Agenda(self.registro.agenda.ruta, lambda: ahora)
        self.assertEqual(len(agenda.vencidos()), 1)
        self.assertEqual(agenda.listar("recordatorio")[0]["vence"],
                         datetime(2030, 1, 10, 9, tzinfo=timezone.utc).timestamp())
        self.assertEqual(agenda.vencidos(), [])

    def test_planificador_despierta_con_un_temporizador_nuevo(self):
        agenda = self.registro.agenda
        parar, aviso = threading.Event(), threading.Event()
        mensajes = []
        hilo = threading.Thread(target=agenda.vigilar, daemon=True,
                                args=(parar, lambda t: (mensajes.append(t), aviso.set()), mensajes.append))
        hilo.start()
        try:
            self.assertTrue(self.ejecutar("temporizadores", operacion="crear", texto="Té", segundos=1).ok)
            self.assertTrue(aviso.wait(3))
            self.assertEqual(mensajes, ["Temporizador: Té"])
        finally:
            parar.set()
            agenda.cambio.set()
            hilo.join(1)

    def test_validacion_de_hora_y_orden_recurrente(self):
        try:
            ZoneInfo("Europe/Madrid")
        except ZoneInfoNotFoundError:
            with self.assertRaisesRegex(ValueError, "sin datos IANA"):
                fecha("2030-03-31 02:30", 0, "Europe/Madrid")
        else:
            with self.assertRaisesRegex(ValueError, "cambio de hora"):
                fecha("2030-03-31 02:30", 0, "Europe/Madrid")
        self.assertEqual(self.registro.orden_directa("Recuérdame la medicación mañana a las 9 cada semana"),
                         ("recordatorios", {"operacion": "crear", "texto": "la medicación",
                                            "cuando": "mañana a las 9", "repetir": 7}))

    @patch("rem.herramientas_windows.volumen", return_value={"nivel": 40, "silenciado": False})
    def test_cadena_fallo_parcial_e_interruptor(self, volumen):
        self.cfg["herramientas"]["permisos"]["abrir_aplicacion"] = False
        r = self.cerebro.responder("Abre Spotify y baja el volumen al 40 %", confirmar=lambda _: True)
        self.assertEqual([x["ok"] for x in r["acciones"]], [False, True])
        self.assertIn("40 %", r["texto"])
        self.assertEqual(r["metricas"]["llamadas_modelo"], 0)
        volumen.assert_called_once_with("fijar", 40)
        self.cfg["herramientas"]["acciones_activas"] = False
        self.assertFalse(self.ejecutar("volumen", accion="fijar", nivel=50).ok)
        self.assertTrue(self.ejecutar("volumen", accion="consultar").ok)

    def test_destino_con_texto_adicional_no_se_ejecuta_por_parecido(self):
        self.registro.plat.localizar = Mock(return_value=(None, ""))
        self.registro.plat.aplicaciones_instaladas = Mock(return_value=[{
            "nombre": "Editor de prueba", "alias": ["editor de prueba"],
            "orden": Orden(startfile="shell:AppsFolder\\Fabricante.Editor"),
        }])
        self.cfg["herramientas"]["aplicaciones_autorizadas"] = ["Editor de prueba"]
        confirmar = Mock(return_value=True)
        r = self.cerebro.responder("Abre Editor de prueba y modifica el archivo", confirmar=confirmar)
        self.assertIn("nombre exacto", r["texto"])
        confirmar.assert_not_called()

    @patch("rem.herramientas_windows.volumen")
    def test_cancelacion_impide_pasos_pendientes(self, volumen):
        cancelacion = Cancelacion()
        r = self.cerebro.responder("Pon el volumen al 40 y silencia Windows", cancelacion=cancelacion,
                                   confirmar=lambda _: cancelacion.cancelar() or True)
        self.assertTrue(r["cancelado"])
        self.assertIn("Queda un paso sin iniciar", r["texto"])
        volumen.assert_not_called()

    @patch("rem.herramientas_windows.volumen", return_value={"nivel": 40, "silenciado": False})
    def test_rutina_exacta_no_llama_al_modelo(self, volumen):
        self.almacen.guardar(Rutina("programación", ["modo programación"], [
            {"herramienta": "volumen", "argumentos": {"accion": "fijar", "nivel": 40}}]))
        r = self.cerebro.responder("Ejecuta rutina programación", confirmar=lambda _: True)
        self.assertIn("40 %", r["texto"])
        self.assertIsNone(self.almacen.buscar("explica modo programación", exacta=True))
        self.modelo.chat.assert_not_called()

    @patch("rem.herramientas_windows.reproduccion")
    def test_multimedia_solo_afirma_un_estado_observado(self, reproduccion):
        reproduccion.return_value = {"disponible": True, "verificado": False, "titulo": "Prueba"}
        self.assertFalse(self.ejecutar("reproduccion_windows", accion="siguiente").ok)
        reproduccion.return_value = {"disponible": True, "verificado": True, "estado": "Paused", "titulo": "Prueba"}
        self.assertEqual(self.ejecutar("reproduccion_windows", accion="pausar").mensaje, "En pausa · Prueba")

    @patch("rem.herramientas_windows.volumen")
    def test_llamada_del_modelo_no_puede_cambiar_estado(self, volumen):
        self.cfg["conversacion"]["herramientas"] = "siempre"
        with patch.object(self.cerebro, "_vuelta", return_value=("", [
            {"function": {"name": "volumen", "arguments": {"accion": "fijar", "nivel": 40}}}
        ])):
            confirmar = Mock(return_value=True)
            self.cerebro.responder("Comenta el volumen", confirmar=confirmar)
        confirmar.assert_not_called()
        volumen.assert_not_called()
        self.assertNotIn("volumen", {e["function"]["name"] for e in self.registro.esquemas_consulta()})
