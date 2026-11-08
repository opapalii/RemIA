import unittest

from rem.arquitectura import (
    EventBus,
    Evento,
    LLMCancelled,
    LLMCompletionMetrics,
    LLMError,
    LLMFinishedEvent,
    LLMProvider,
    LLMTextEvent,
    LLMToolCallsEvent,
    LLMToolsUnsupported,
    MemoryService,
    OllamaProvider,
    crear_proveedor,
)
from rem.memoria import SQLiteMemoryService
from rem.ollama import Cancelado, OllamaError, SinHerramientas
from rem.secretos import obtener


class PruebasArquitectura(unittest.TestCase):
    def test_fabrica_ollama_construye_cliente_y_proveedor_sin_conectar(self):
        cfg = {
            "llm": {"provider": "ollama"},
            "ollama": {"host": "http://127.0.0.1:1", "timeout_s": 17},
        }

        cliente, proveedor = crear_proveedor(cfg)

        self.assertEqual(cliente.host, "http://127.0.0.1:1")
        self.assertEqual(cliente.timeout_s, 17)
        self.assertIsInstance(proveedor, OllamaProvider)
        self.assertIs(proveedor.cliente, cliente)

    def test_fabrica_rechaza_un_proveedor_no_soportado(self):
        cfg = {
            "llm": {"provider": "otro"},
            "ollama": {"host": "http://127.0.0.1:1", "timeout_s": 17},
        }

        with self.assertRaisesRegex(ValueError, "no soportado"):
            crear_proveedor(cfg)

    def test_event_bus_publica_eventos(self):
        recibidos = []
        bus = EventBus()
        bus.suscribir("estado", recibidos.append)
        bus.publicar("estado", valor="listo")
        self.assertEqual(recibidos, [Evento("estado", {"valor": "listo"})])

    def test_adaptador_ollama_conserva_el_cliente(self):
        cliente = object()
        proveedor = OllamaProvider(cliente)
        self.assertIs(proveedor.cliente, cliente)
        self.assertIsInstance(proveedor, LLMProvider)

    def test_adaptador_ollama_traduce_eventos_y_metricas(self):
        cliente = _ClienteFalso([
            ("texto", "Hola"),
            ("llamadas", [{"function": {"name": "hora_actual"}}]),
            ("fin", {"eval_count": 20, "eval_duration": 500_000_000, "done": True}),
        ])

        eventos = list(OllamaProvider(cliente).chat("modelo", []))

        self.assertEqual(eventos[:2], [
            LLMTextEvent("Hola"),
            LLMToolCallsEvent([{"function": {"name": "hora_actual"}}]),
        ])
        self.assertEqual(eventos[2], LLMFinishedEvent(LLMCompletionMetrics(
            tokens=20,
            duracion_s=0.5,
            crudas={"eval_count": 20, "eval_duration": 500_000_000, "done": True},
        )))

    def test_adaptador_ollama_traduce_errores_comunes(self):
        casos = (
            (OllamaError("fallo"), LLMError),
            (Cancelado(), LLMCancelled),
            (SinHerramientas("sin tools"), LLMToolsUnsupported),
        )
        for error, esperado in casos:
            with self.subTest(esperado=esperado):
                with self.assertRaises(esperado) as capturado:
                    list(OllamaProvider(_ClienteFalso(error)).chat("modelo", []))
                self.assertIs(capturado.exception.__cause__, error)

    def test_secreto_conserva_compatibilidad_si_no_hay_entorno(self):
        self.assertEqual(obtener("REMIA_VARIABLE_INEXISTENTE", "config"), "config")

    def test_sqlite_memory_service_cumple_el_contrato_ampliado(self):
        servicio = SQLiteMemoryService(":memory:")
        try:
            self.assertIsInstance(servicio, MemoryService)
        finally:
            servicio.close()


class _ClienteFalso:
    def __init__(self, eventos):
        self.eventos = eventos

    def chat(self, *args, **kwargs):
        if isinstance(self.eventos, Exception):
            raise self.eventos
        yield from self.eventos


if __name__ == "__main__":
    unittest.main()
