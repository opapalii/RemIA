import copy
import tempfile
import unittest
from pathlib import Path

import evaluar_conversacion as ev
from rem import config
from rem.arquitectura import LLMCompletionMetrics, LLMFinishedEvent, LLMTextEvent
from rem.ollama import Cliente

from .ollama_falso import OllamaFalso


class PruebasEvaluar(unittest.TestCase):
    def test_evaluar_usa_el_proveedor_inyectado(self):
        cfg = copy.deepcopy(config.PREDETERMINADA)
        proveedor = _ProveedorFalso([
            LLMTextEvent("Vale."),
            LLMFinishedEvent(LLMCompletionMetrics()),
        ])

        res = ev.evaluar(cfg, object(), ["hola"], proveedor=proveedor)

        self.assertEqual(res[0]["salida"], "Vale.")
        self.assertEqual(proveedor.llamadas, 1)

    def test_pasa_las_frases_por_el_camino_real_y_detecta_problemas(self):
        guion = [{"texto": "Claro que sí. Dime más. Y qué más. Cuéntame todo. Vale."}] * len(ev.FRASES)
        with OllamaFalso(guion) as srv:
            cfg = copy.deepcopy(config.PREDETERMINADA)
            cfg["ollama"].update(modelo="modelo-falso:1b", host=srv.url)
            res = ev.evaluar(cfg, Cliente(srv.url, 5))
        self.assertEqual(len(res), 15)
        self.assertTrue(all(r["error"] is None for r in res))
        avisos = "\n".join(ev.problemas(res))
        self.assertIn("respuesta larga", avisos)
        self.assertIn("ninguna respuesta tiene toque gatuno", avisos)

    def test_respuestas_buenas_no_dan_avisos(self):
        salidas = ["¡Nya~! Aquí estoy.", "Claro, dime.", "Vale, vamos allá.", "Uy, qué bien."]
        res = [{"entrada": f"p{i}", "salida": s, "segundos": 1, "tono": "normal", "error": None}
               for i, s in enumerate(salidas)]
        self.assertEqual(ev.problemas(res), [])

    def test_detecta_masculino_aperturas_repetidas_y_fugas(self):
        res = [{"entrada": "hola", "salida": "Hola amigo, estoy listo. Mira /habla on.", "segundos": 1, "tono": "n", "error": None},
               {"entrada": "x", "salida": "Hola amigo. 🐱", "segundos": 1, "tono": "n", "error": None},
               {"entrada": "y", "salida": "Hola amigo, ¿en qué puedo ayudarte?", "segundos": 1, "tono": "n", "error": None}]
        a = "\n".join(ev.problemas(res))
        for frag in ("en masculino", "técnicas", "pregunta genérica", "empiezan igual"):
            self.assertIn(frag, a)

    def test_si_el_modelo_falla_se_anota_y_se_para(self):
        with OllamaFalso([{"error": (500, "sin memoria")}]) as srv:
            cfg = copy.deepcopy(config.PREDETERMINADA)
            cfg["ollama"].update(modelo="modelo-falso:1b", host=srv.url)
            res = ev.evaluar(cfg, Cliente(srv.url, 5), ["hola", "otra"])
        self.assertEqual(len(res), 1)
        self.assertIn("error del modelo", "\n".join(ev.problemas(res)))


class _ProveedorFalso:
    def __init__(self, eventos):
        self.eventos = eventos
        self.llamadas = 0

    def chat(self, *args, **kwargs):
        self.llamadas += 1
        yield from self.eventos


if __name__ == "__main__":
    unittest.main()
