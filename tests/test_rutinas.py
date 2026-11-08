import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from rem import config
from rem.aplicaciones import Catalogo
from rem.rutinas import Almacen, Resolutor, Rutina, describir_paso, ejecutar, proponer

from .falsos import PlataformaFalsa, app_instalada

FRASE = 'Cuando te diga "quiero jugar a Minecraft" abre Modrinth y Discord'


def resolutor(*apps):
    plat = PlataformaFalsa(instaladas=[app_instalada(n, ["/usr/bin/" + n.split()[0].lower()]) for n in apps])
    return Resolutor(Catalogo(plat, copy.deepcopy(config.PREDETERMINADA)["herramientas"]))


class PruebasEnsenar(unittest.TestCase):
    def test_enseñar_abrir_modrinth_y_discord(self):
        p = proponer(FRASE, resolutor("Discord", "Modrinth App"))
        self.assertEqual((p.frase, p.nombre), ("quiero jugar a Minecraft", "minecraft"))
        self.assertEqual([x["herramienta"] for x in p.pasos], ["abrir_aplicacion"] * 2)
        self.assertEqual([x["argumentos"]["nombre"] for x in p.pasos], ["modrinth", "discord"])
        self.assertEqual(p.resumen, ["abrir Modrinth App (aplicación)", "abrir Discord (aplicación)"])
        self.assertEqual(p.sin_resolver, [])
        self.assertIn("quiero jugar a Minecraft", p.texto())

    def test_si_no_esta_la_app_usa_la_web_conocida(self):
        p = proponer(FRASE, resolutor("Discord"))
        self.assertEqual(p.pasos[0], {"herramienta": "abrir_url", "argumentos": {"url": "https://modrinth.com"}})
        self.assertIn("modrinth.com (web)", p.resumen[0])

    def test_con_musica_y_sin_comillas(self):
        p = proponer("aprende que cuando te diga vamos a jugar, abre discord, y ponme música de Fito y Fitipaldis en Spotify",
                     resolutor("Discord"))
        self.assertEqual(p.frase, "vamos a jugar")
        self.assertEqual(p.pasos[0]["herramienta"], "abrir_aplicacion")
        self.assertEqual(p.pasos[-1], {"herramienta": "reproducir_musica", "argumentos": {"cancion": "Fito y Fitipaldis"}})
        self.assertEqual(len(p.pasos), 2)   # el «y» de Fito y Fitipaldis no parte la canción

    def test_lo_que_no_encuentra_se_dice(self):
        p = proponer('Cuando te diga "a editar" abre photoshop y discord', resolutor("Discord"))
        self.assertEqual(p.sin_resolver, ["photoshop"])
        self.assertEqual(len(p.pasos), 1)
        self.assertIn("No he encontrado: photoshop", p.texto())

    def test_direcciones_web_directas(self):
        p = proponer('Cuando te diga "a estudiar" abre wikipedia y example.com', resolutor())
        self.assertEqual([x["argumentos"]["url"] for x in p.pasos], ["https://es.wikipedia.org", "https://example.com"])

    def test_lo_que_no_es_enseñar_no_se_toma_por_enseñar(self):
        r = resolutor("Discord")
        for t in ("abre discord", "cuando llegue a casa me avisas", "si te digo la verdad no lo sé", "hola"):
            self.assertIsNone(proponer(t, r), t)


class PruebasAlmacen(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ruta = Path(self._tmp.name) / "datos" / "rutinas.json"
        self.a = Almacen(self.ruta)
        self.a.guardar(Rutina("minecraft", ["quiero jugar a minecraft", "vamos a jugar a minecraft"],
                              [{"herramienta": "abrir_aplicacion", "argumentos": {"nombre": "discord"}}]))

    def test_se_recuerda_entre_sesiones(self):
        b = Almacen(self.ruta)
        self.assertEqual(list(b.rutinas), ["minecraft"])
        self.assertEqual(b.rutinas["minecraft"].frases[1], "vamos a jugar a minecraft")
        self.assertEqual([f.name for f in self.ruta.parent.iterdir()], ["rutinas.json"])

    def test_buscar_por_frase(self):
        for dicho in ("quiero jugar a minecraft", "Quiero jugar a Minecraft!", "oye, quiero jugar a minecraft ya",
                      "quiero jugar a minecaft", "VAMOS a jugar a minecraft"):
            self.assertEqual(self.a.buscar(dicho).nombre, "minecraft", dicho)

    def test_no_se_dispara_con_negaciones_ni_con_otra_cosa(self):
        for dicho in ("no quiero jugar a minecraft", "nunca quiero jugar a minecraft", "quiero jugar a otra cosa",
                      "hola", "minecraft", ""):
            self.assertIsNone(self.a.buscar(dicho), dicho)

    def test_borrar_y_archivo_mal_formado(self):
        self.assertTrue(self.a.borrar("Minecraft"))
        self.assertEqual(Almacen(self.ruta).rutinas, {})
        self.assertFalse(self.a.borrar("nada"))
        self.ruta.write_text('{"rutinas": {"mala": {"frases": [], "pasos": []}, "peligro": {"frases": ["x"], '
                             '"pasos": [{"herramienta": "rm_rf", "argumentos": {}}]}}}', encoding="utf-8")
        b = Almacen(self.ruta)
        self.assertEqual(b.rutinas, {})
        self.assertEqual(len(b.avisos), 2)    # un paso con una herramienta que no existe se rechaza
        self.ruta.write_text("{roto", encoding="utf-8")
        self.assertEqual(Almacen(self.ruta).rutinas, {})


class PruebasEjecutar(unittest.TestCase):
    def test_pasos_en_orden_pausas_y_decir(self):
        r = Rutina("x", ["x"], [{"herramienta": "abrir_aplicacion", "argumentos": {"nombre": "discord"}},
                                {"herramienta": "esperar", "argumentos": {"segundos": 99}},
                                {"herramienta": "decir", "argumentos": {"texto": "¡A jugar!"}},
                                {"herramienta": "reproducir_musica", "argumentos": {"cancion": "queen"}}])
        llamadas, pausas = [], []

        def herramienta(h, a):
            llamadas.append((h, a))
            return SimpleNamespace(ok=h != "reproducir_musica", verificado=True, mensaje="m", directo="No he podido")
        res = ejecutar(r, herramienta, pausas.append)
        self.assertEqual([h for h, _ in llamadas], ["abrir_aplicacion", "reproducir_musica"])
        self.assertEqual(pausas, [30.0])                 # las esperas tienen tope
        self.assertEqual([x["ok"] for x in res], [True, True, False])
        self.assertEqual(res[1]["mensaje"], "¡A jugar!")

    def test_describir_pasos(self):
        self.assertEqual(describir_paso({"herramienta": "reproducir_musica", "argumentos": {"cancion": "queen"}}),
                         "poner «queen» en Spotify")


if __name__ == "__main__":
    unittest.main()
