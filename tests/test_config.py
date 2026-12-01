import json
import tempfile
import unittest
from pathlib import Path

from rem import config


class PruebasConfig(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self._tmp.name) / "datos" / "config.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_si_falta_se_crea_con_los_valores_por_defecto(self):
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(avisos, [])
        self.assertTrue(self.ruta.exists())
        self.assertEqual(cfg, config.PREDETERMINADA)
        self.assertEqual(json.loads(self.ruta.read_text(encoding="utf-8")), config.PREDETERMINADA)

    def test_los_valores_del_usuario_se_mezclan_con_los_de_por_defecto(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": config.VERSION, "ollama": {"modelo": "otro:7b"}}), encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(avisos, [])
        self.assertEqual(cfg["ollama"]["modelo"], "otro:7b")
        self.assertEqual(cfg["ollama"]["num_ctx"], config.PREDETERMINADA["ollama"]["num_ctx"])

    def test_el_proveedor_llm_predeterminado_es_ollama(self):
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(avisos, [])
        self.assertEqual(cfg["llm"]["provider"], "ollama")

    def test_las_rutas_predeterminadas_de_chatterbox_dependen_del_sistema(self):
        self.assertEqual(
            config._rutas_chatterbox("posix"),
            ("~/entornos/chatterbox/bin/python", "~/chatterbox-es"),
        )
        self.assertEqual(
            config._rutas_chatterbox("nt"),
            ("~/entornos/chatterbox/Scripts/python.exe", "~/chatterbox-es"),
        )
        self.assertFalse(config.PREDETERMINADA["salida"]["activada"])

    def test_el_proveedor_llm_valido_es_ollama(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": config.VERSION, "llm": {"provider": "ollama"}}),
                             encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(avisos, [])
        self.assertEqual(cfg["llm"]["provider"], "ollama")

    def test_proveedor_llm_desconocido_hace_fallback_y_avisa(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({
            "version": config.VERSION,
            "llm": {"provider": "otro"},
            "ollama": {"modelo": "otro:7b"},
        }), encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(len(avisos), 1)
        self.assertIn("'llm.provider'", avisos[0])
        self.assertIn("'ollama'", avisos[0])
        self.assertEqual(cfg["llm"]["provider"], "ollama")
        self.assertEqual(cfg["ollama"]["modelo"], "otro:7b")
        self.assertEqual(cfg["ollama"]["num_ctx"], config.PREDETERMINADA["ollama"]["num_ctx"])

    def test_proveedor_llm_de_tipo_invalido_hace_fallback_y_avisa(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": config.VERSION, "llm": {"provider": 7}}),
                             encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(cfg["llm"]["provider"], "ollama")
        self.assertEqual(len(avisos), 1)
        self.assertIn("'llm.provider'", avisos[0])

    def test_configuracion_antigua_sin_bloque_llm_usa_ollama_y_conserva_opciones(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({
            "version": config.VERSION,
            "ollama": {"modelo": "antiguo:7b", "temperatura": 0.9},
        }), encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(avisos, [])
        self.assertEqual(cfg["llm"]["provider"], "ollama")
        self.assertEqual(cfg["ollama"]["modelo"], "antiguo:7b")
        self.assertEqual(cfg["ollama"]["temperatura"], 0.9)

    def test_archivo_roto_no_se_sobrescribe_y_se_avisa(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text("{esto no es json", encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(cfg, config.PREDETERMINADA)
        self.assertEqual(len(avisos), 1)
        self.assertEqual(self.ruta.read_text(encoding="utf-8"), "{esto no es json")

    def test_tipo_incorrecto_usa_el_valor_por_defecto_y_avisa(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": config.VERSION, "ollama": {"num_ctx": "grande", "pensar": 1}}),
                             encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(cfg["ollama"]["num_ctx"], config.PREDETERMINADA["ollama"]["num_ctx"])
        self.assertIs(cfg["ollama"]["pensar"], False)  # un entero no vale como booleano
        self.assertEqual(len(avisos), 2)

    def test_bloque_que_no_es_bloque_se_corrige(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": config.VERSION, "ollama": "hola"}), encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(cfg["ollama"], config.PREDETERMINADA["ollama"])
        self.assertEqual(len(avisos), 1)

    def test_las_claves_desconocidas_se_conservan(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"mi_extra": {"a": 1}}), encoding="utf-8")
        cfg, _ = config.cargar(self.ruta)
        self.assertEqual(cfg["mi_extra"], {"a": 1})

    def test_aplicaciones_y_tareas_son_libres(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": config.VERSION, "herramientas": {"aplicaciones": {"bloc": "notepad.exe"}}}),
                             encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(avisos, [])
        self.assertEqual(cfg["herramientas"]["aplicaciones"], {"bloc": "notepad.exe"})

    def test_guardar_y_cargar_dan_lo_mismo_sin_dejar_temporales(self):
        cfg, _ = config.cargar(self.ruta)
        cfg["ollama"]["modelo"] = "x:1b"
        config.guardar(cfg, self.ruta)
        nuevo, avisos = config.cargar(self.ruta)
        self.assertEqual(nuevo["ollama"]["modelo"], "x:1b")
        self.assertEqual([p.name for p in self.ruta.parent.iterdir()], ["config.json"])

    def test_valores_nuevos_por_defecto(self):
        cfg, _ = config.cargar(self.ruta)
        self.assertEqual((cfg["version"], cfg["conversacion"]["herramientas"], cfg["ollama"]["temperatura"],
                          cfg["conversacion"]["respuesta_tras_herramienta"]), (config.VERSION, "auto", 0.7, "mixto"))
        self.assertEqual((cfg["ollama"]["top_p"], cfg["ollama"]["top_k"], cfg["ollama"]["presence_penalty"]),
                         (0.8, 20, 1.5))
        for bloque in ("salida", "voz", "musica"):
            self.assertIn(bloque, cfg)
        self.assertFalse(cfg["salida"]["activada"])
        self.assertEqual(cfg["musica"]["client_id"], "")
        self.assertEqual(
            cfg["memoria"],
            {
                "activada": False,
                "ruta": "memoria.sqlite3",
                "max_recuerdos_prompt": 5,
                "max_tokens_prompt": 768,
                "embeddings_python": "",
                "embeddings_modelo": "",
                "recuperar_contexto": True,
            },
        )

    def test_memoria_se_puede_activar_y_configurar(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({
            "version": config.VERSION,
            "memoria": {
                "activada": True,
                "ruta": "privada/rem.sqlite3",
                "max_recuerdos_prompt": 2,
                "max_tokens_prompt": 360,
                "embeddings_python": "python/local",
                "embeddings_modelo": "modelos/minilm",
                "recuperar_contexto": False,
            },
        }), encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(avisos, [])
        self.assertTrue(cfg["memoria"]["activada"])
        self.assertEqual(cfg["memoria"]["max_recuerdos_prompt"], 2)
        self.assertEqual(cfg["memoria"]["max_tokens_prompt"], 360)
        self.assertEqual(cfg["memoria"]["embeddings_python"], "python/local")
        self.assertEqual(cfg["memoria"]["embeddings_modelo"], "modelos/minilm")
        self.assertFalse(cfg["memoria"]["recuperar_contexto"])
        self.assertEqual(config.ruta_memoria(cfg, self.ruta.parent),
                         self.ruta.parent / "privada" / "rem.sqlite3")

    def test_ruta_memoria_absoluta_se_resuelve_sin_reescribirla(self):
        cfg = {"memoria": {"ruta": str(self.ruta.parent / "externa.sqlite3")}}
        self.assertEqual(config.ruta_memoria(cfg), self.ruta.parent / "externa.sqlite3")

    def test_configuracion_antigua_recibe_memoria_desactivada(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": 2, "ollama": {"modelo": "mio:7b"}}),
                             encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual(len(avisos), 1)
        self.assertIn(f"versión {config.VERSION}", avisos[0])
        self.assertFalse(cfg["memoria"]["activada"])
        self.assertEqual(cfg["memoria"]["ruta"], "memoria.sqlite3")

    def test_un_config_antiguo_se_actualiza_solo_donde_seguia_con_lo_de_siempre(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": 2, "ollama": {"temperatura": 0.5, "modelo": "mio:7b"},
                                         "conversacion": {"herramientas": "auto",
                                                          "respuesta_tras_herramienta": "directa"}}),
                             encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual((cfg["ollama"]["temperatura"], cfg["conversacion"]["herramientas"],
                          cfg["conversacion"]["respuesta_tras_herramienta"], cfg["ollama"]["modelo"]),
                         (0.7, "auto", "directa", "mio:7b"))    # lo que elegiste tú («directa») no se toca
        self.assertEqual(len(avisos), 1)
        self.assertIn(f"versión {config.VERSION}", avisos[0])
        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertEqual((guardado["version"], guardado["ollama"]["temperatura"]), (config.VERSION, 0.7))
        self.assertEqual(config.cargar(self.ruta)[1], [])  # la segunda vez ya no avisa

    def test_un_config_de_la_version_1_pasa_por_todas_las_migraciones(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"ollama": {"temperatura": 0.6},
                                         "conversacion": {"herramientas": "siempre",
                                                          "respuesta_tras_herramienta": "directa"}}),
                             encoding="utf-8")
        cfg, _ = config.cargar(self.ruta)
        self.assertEqual((cfg["ollama"]["temperatura"], cfg["conversacion"]["herramientas"],
                          cfg["conversacion"]["respuesta_tras_herramienta"]), (0.7, "auto", "mixto"))

    def test_lo_que_elegiste_tu_no_se_toca(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"ollama": {"temperatura": 0.9},
                                         "conversacion": {"herramientas": "nunca"}}), encoding="utf-8")
        cfg, _ = config.cargar(self.ruta)
        self.assertEqual((cfg["ollama"]["temperatura"], cfg["conversacion"]["herramientas"]), (0.9, "nunca"))

    def test_una_version_actual_no_se_migra(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"version": config.VERSION, "conversacion": {"herramientas": "siempre"}}),
                             encoding="utf-8")
        cfg, avisos = config.cargar(self.ruta)
        self.assertEqual((cfg["conversacion"]["herramientas"], avisos), ("siempre", []))

    def test_historial_anterior_sube_solo_si_conservaba_ocho_mensajes(self):
        self.ruta.parent.mkdir(parents=True)
        for anterior, esperado in ((8, 16), (4, 4), (0, 0), (20, 20)):
            with self.subTest(anterior=anterior):
                self.ruta.write_text(json.dumps({"version": 3, "conversacion": {"max_mensajes": anterior}}),
                                     encoding="utf-8")
                cfg, _ = config.cargar(self.ruta)
                self.assertEqual(cfg["conversacion"]["max_mensajes"], esperado)
                self.assertEqual(config.cargar(self.ruta)[1], [])

    def test_los_valores_por_defecto_no_se_comparten_entre_cargas(self):
        a, _ = config.cargar(self.ruta)
        a["ollama"]["modelo"] = "cambiado"
        b, _ = config.cargar(Path(self._tmp.name) / "otro" / "config.json")
        self.assertNotEqual(b["ollama"]["modelo"], "cambiado")


if __name__ == "__main__":
    unittest.main()
