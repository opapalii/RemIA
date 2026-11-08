import unittest

from rem.arquitectura import EventBus, Evento, MemoryService, OllamaProvider
from rem.memoria import SQLiteMemoryService
from rem.secretos import obtener


class PruebasArquitectura(unittest.TestCase):
    def test_event_bus_publica_eventos(self):
        recibidos = []
        bus = EventBus()
        bus.suscribir("estado", recibidos.append)
        bus.publicar("estado", valor="listo")
        self.assertEqual(recibidos, [Evento("estado", {"valor": "listo"})])

    def test_adaptador_ollama_conserva_el_cliente(self):
        cliente = object()
        self.assertIs(OllamaProvider(cliente).cliente, cliente)

    def test_secreto_conserva_compatibilidad_si_no_hay_entorno(self):
        self.assertEqual(obtener("REMIA_VARIABLE_INEXISTENTE", "config"), "config")

    def test_sqlite_memory_service_cumple_el_contrato_ampliado(self):
        servicio = SQLiteMemoryService(":memory:")
        try:
            self.assertIsInstance(servicio, MemoryService)
        finally:
            servicio.close()


if __name__ == "__main__":
    unittest.main()
