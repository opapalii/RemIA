import json
import os
import stat
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from rem import musica
from rem.musica import (ClienteSpotify, ControlLinux, ErrorMusica, Favoritos, Musica, estado_de_titulo_ventana,
                        parsear_estado_mpris, uri_spotify)

from .falsos import ControlMusicaFalso, suena

ID = "6habFhsOp2NvshLv26DqMb"
MPRIS_ESTADO = 'method return time=1.1 sender=:1.5 -> destination=:1.9 serial=7 reply_serial=2\n   variant       string "Playing"\n'
MPRIS_META = f'''method return time=1.2 sender=:1.5 -> destination=:1.9 serial=8 reply_serial=2
   variant       array [
         dict entry(
            string "mpris:trackid"
            variant                object path "/com/spotify/track/{ID}"
         )
         dict entry(
            string "xesam:title"
            variant                string "Levitating"
         )
         dict entry(
            string "xesam:artist"
            variant                array [
                  string "Dua Lipa"
               ]
         )
      ]
'''


class PruebasEnlaces(unittest.TestCase):
    def test_enlaces_y_uris(self):
        for t in (f"https://open.spotify.com/track/{ID}?si=abc123", f"https://open.spotify.com/intl-es/track/{ID}",
                  f"spotify:track:{ID}", f"mira esto: https://open.spotify.com/track/{ID}"):
            self.assertEqual(uri_spotify(t), f"spotify:track:{ID}", t)
        self.assertEqual(uri_spotify(f"https://open.spotify.com/playlist/{ID}"), f"spotify:playlist:{ID}")
        for malo in ("", "hola", "https://youtube.com/watch?v=1", "spotify:foo:bar", None):
            self.assertIsNone(uri_spotify(malo))

    def test_lectura_de_mpris_y_de_la_ventana_de_windows(self):
        e = parsear_estado_mpris(MPRIS_ESTADO, MPRIS_META)
        self.assertEqual(e, {"estado": "Playing", "titulo": "Levitating", "artista": "Dua Lipa", "trackid": ID})
        self.assertEqual(parsear_estado_mpris("", "")["estado"], "")
        self.assertEqual(estado_de_titulo_ventana("Dua Lipa - Levitating"),
                         {"estado": "Playing", "titulo": "Levitating", "artista": "Dua Lipa", "trackid": ""})
        self.assertEqual(estado_de_titulo_ventana("Spotify Premium")["estado"], "Paused")


class PruebasFavoritos(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ruta = Path(self._tmp.name) / "musica.json"

    def test_anadir_buscar_persistir_y_borrar(self):
        f = Favoritos(self.ruta)
        self.assertTrue(f.anadir("Mi playlist de gaming", f"https://open.spotify.com/playlist/{ID}?si=x"))
        self.assertTrue(f.anadir("Levitating", f"spotify:track:{ID}"))
        self.assertFalse(f.anadir("mala", "https://youtube.com/x"))
        f2 = Favoritos(self.ruta)               # persiste
        self.assertEqual(f2.buscar("ponme mi playlist de gaming")["uri"], f"spotify:playlist:{ID}")
        self.assertEqual(f2.buscar("la canción levitating")["alias"], "Levitating")
        self.assertIsNone(f2.buscar("otra cosa distinta"))
        self.assertTrue(f2.borrar("gaming"))
        self.assertIsNone(Favoritos(self.ruta).buscar("gaming"))
        self.assertFalse(f2.borrar("no existe"))

    def test_archivo_roto(self):
        self.ruta.write_text("{roto", encoding="utf-8")
        self.assertEqual(Favoritos(self.ruta).datos, {})


class PruebasApi(unittest.TestCase):
    def test_token_cacheado_y_busqueda(self):
        llamadas = []

        def http(url, cab, datos=None):
            llamadas.append(url)
            if "token" in url:
                return {"access_token": "T", "expires_in": 3600}
            self.assertEqual(cab["Authorization"], "Bearer T")
            return {"tracks": {"items": [{"name": "Levitating", "uri": f"spotify:track:{ID}",
                                          "artists": [{"name": "Dua Lipa"}, {"name": "DaBaby"}]}]}}
        c = ClienteSpotify("id", "secreto", "ES", http)
        self.assertTrue(c.configurado)
        r = c.buscar("levitating")
        self.assertEqual(r, [{"nombre": "Levitating", "artistas": "Dua Lipa, DaBaby", "uri": f"spotify:track:{ID}"}])
        c.buscar("otra")
        self.assertEqual(sum("token" in u for u in llamadas), 1)
        self.assertIn("market=ES", llamadas[1])
        self.assertFalse(ClienteSpotify().configurado)

    def test_errores_comprensibles(self):
        for codigo, frag in ((403, "Premium"), (429, "demasiadas"), (500, "500")):
            err = urllib.error.HTTPError("u", codigo, "x", {}, None)
            with mock.patch("urllib.request.urlopen", side_effect=err):
                with self.assertRaises(ErrorMusica) as cm:
                    musica._http_json("https://x", {})
            self.assertIn(frag, str(cm.exception))
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("sin red")):
            with self.assertRaises(ErrorMusica):
                musica._http_json("https://x", {})


DBUS_FALSO = f'''#!{sys.executable}
import json, os, sys
estado = os.environ["FAKE_DBUS"]
d = json.load(open(estado)) if os.path.exists(estado) else {{"corriendo": True, "estado": "Stopped", "uri": ""}}
a = " ".join(sys.argv[1:])
if "ListNames" in a:
    print('method return\\n   array [\\n      string "org.freedesktop.DBus"' + ('\\n      string "org.mpris.MediaPlayer2.spotify"' if d["corriendo"] else "") + "\\n   ]")
elif "OpenUri" in a:
    d.update(estado="Playing", uri=[x for x in sys.argv if x.startswith("string:spotify")][0][7:]); print("method return")
elif "Properties.Get" in a and "PlaybackStatus" in a:
    print('method return\\n   variant       string "%s"' % d["estado"])
elif "Properties.Get" in a and "Metadata" in a:
    print({json.dumps(MPRIS_META)})
elif any(m in a for m in (".Pause", ".Play", ".Next", ".Previous")):
    d["estado"] = "Paused" if ".Pause" in a else "Playing"; print("method return")
json.dump(d, open(estado, "w"))
'''


@unittest.skipUnless(sys.platform.startswith("linux"), "solo Linux")
class PruebasControlLinuxConDbusFalso(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        d = Path(self._tmp.name)
        f = d / "dbus-send"
        f.write_text(DBUS_FALSO, encoding="utf-8")
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
        x = d / "xdg-open"
        x.write_text(f"#!/bin/sh\necho \"$1\" >> {d}/xdg.log\n", encoding="utf-8")
        x.chmod(x.stat().st_mode | stat.S_IXUSR)
        self.estado = d / "estado.json"
        p = mock.patch.dict(os.environ, {"PATH": f"{d}:{os.environ['PATH']}", "FAKE_DBUS": str(self.estado)})
        p.start()
        self.addCleanup(p.stop)
        self.c, self.dir = ControlLinux(), d

    def test_abrir_una_cancion_y_leer_lo_que_suena(self):
        self.assertTrue(self.c.disponible)
        self.assertTrue(self.c.corriendo())
        self.assertTrue(self.c.abrir_uri(f"spotify:track:{ID}"))
        self.assertEqual(json.loads(self.estado.read_text())["uri"], f"spotify:track:{ID}")
        e = self.c.estado()
        self.assertEqual((e["estado"], e["titulo"], e["artista"], e["trackid"]), ("Playing", "Levitating", "Dua Lipa", ID))
        self.assertTrue(self.c.accion("pausar"))
        self.assertEqual(self.c.estado()["estado"], "Paused")

    def test_la_busqueda_usa_xdg_open_y_sin_spotify_no_hay_estado(self):
        self.assertTrue(self.c.abrir_uri("spotify:search:hola%20mundo"))
        self.assertIn("spotify:search:hola%20mundo", (self.dir / "xdg.log").read_text())
        self.estado.write_text(json.dumps({"corriendo": False, "estado": "", "uri": ""}))
        self.assertFalse(self.c.corriendo())
        self.assertEqual(self.c.estado()["estado"], "")
        self.assertFalse(self.c.accion("pausar"))


class PruebasMusica(unittest.TestCase):
    def test_credenciales_de_entorno_tienen_prioridad(self):
        with mock.patch.dict(os.environ, {
            "REMIA_SPOTIFY_CLIENT_ID": "id-entorno",
            "REMIA_SPOTIFY_CLIENT_SECRET": "secreto-entorno",
        }):
            with tempfile.TemporaryDirectory() as d:
                m = Musica({"client_id": "id-config", "client_secret": "secreto-config"},
                           lambda: True, d, ControlMusicaFalso())
                credenciales = (m.api.client_id, m.api.client_secret)
        self.assertEqual(credenciales, ("id-entorno", "secreto-entorno"))

    def preparar(self, control=None, cliente=None, cfg=None):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.abierto = []
        self.control = control or ControlMusicaFalso(al_abrir=suena())
        return Musica(dict({"verificar_s": 0.3, "esperar_s": 1}, **(cfg or {})), lambda: self.abierto.append(1) or True,
                      self._tmp.name, self.control, cliente or ClienteSpotify(), dormir=lambda s: time.sleep(0.01))

    def test_favorito_se_pone_y_se_comprueba(self):
        m = self.preparar()
        m.favoritos.anadir("levitating", f"spotify:track:{ID}")
        r = m.reproducir("ponme levitating")
        self.assertEqual(self.control.abiertos, [f"spotify:track:{ID}"])
        self.assertTrue(r.ok and r.verificado)
        self.assertEqual(r.directo, "Sonando: Levitating – Dua Lipa.")

    def test_si_suena_otra_cosa_no_se_dice_que_es_la_pedida(self):
        m = self.preparar(ControlMusicaFalso(al_abrir=suena("Otra", "Alguien", "OTROID123456789")))
        m.favoritos.anadir("levitating", f"spotify:track:{ID}")
        r = m.reproducir("levitating")
        self.assertTrue(r.ok)
        self.assertFalse(r.verificado)
        self.assertIn("no he podido comprobar", r.mensaje)

    def test_por_api_elige_el_primer_resultado_y_lo_comprueba_por_titulo(self):
        class Api:
            configurado = True

            def buscar(self, q, limite=5):
                return [{"nombre": "Levitating", "artistas": "Dua Lipa", "uri": f"spotify:track:{ID}"}]
        m = self.preparar(cliente=Api())
        r = m.reproducir("la de dua lipa")
        self.assertEqual(self.control.abiertos, [f"spotify:track:{ID}"])
        self.assertTrue(r.verificado)

    def test_si_la_api_falla_se_abre_la_busqueda_y_se_avisa(self):
        class Api:
            configurado = True

            def buscar(self, q, limite=5):
                raise ErrorMusica("Spotify rechaza las credenciales (recuerda: el dueño de la app necesita Premium).")
        m = self.preparar(ControlMusicaFalso(), Api())
        r = m.reproducir("levitating")
        self.assertEqual(self.control.abiertos, ["spotify:search:levitating"])
        self.assertTrue(r.ok and not r.verificado)
        self.assertIn("Premium", r.mensaje)

    def test_sin_favorito_ni_api_solo_abre_la_busqueda_y_lo_dice(self):
        m = self.preparar(ControlMusicaFalso())
        r = m.reproducir("Bohemian Rhapsody")
        self.assertEqual(self.control.abiertos, ["spotify:search:Bohemian%20Rhapsody"])
        self.assertFalse(r.verificado)
        self.assertIn("dale tú al play", r.directo)
        self.assertIn("/musica", r.directo)

    def test_si_spotify_esta_cerrado_lo_abre_y_espera(self):
        m = self.preparar(ControlMusicaFalso(arranca_tras=3, al_abrir=suena()))
        m.favoritos.anadir("levitating", f"spotify:track:{ID}")
        r = m.reproducir("levitating")
        self.assertEqual(self.abierto, [1])
        self.assertTrue(r.verificado)

    def test_si_spotify_no_arranca(self):
        m = self.preparar(ControlMusicaFalso(arranca_tras=10 ** 6))
        r = m.reproducir("levitating")
        self.assertFalse(r.ok)
        self.assertEqual(r.directo, "No he podido abrir Spotify.")

    def test_si_no_se_le_puede_pasar_la_cancion(self):
        m = self.preparar(ControlMusicaFalso(abre_ok=False))
        m.favoritos.anadir("levitating", f"spotify:track:{ID}")
        self.assertFalse(m.reproducir("levitating").ok)

    def test_consulta_vacia_y_sin_control(self):
        self.assertFalse(self.preparar().reproducir("  ").ok)
        c = ControlMusicaFalso()
        c.disponible = False
        self.assertIn("dbus-send", self.preparar(c).reproducir("x").mensaje)

    def test_controles(self):
        c = ControlMusicaFalso()
        c.est["estado"] = "Playing"
        m = self.preparar(c)
        r = m.controlar("pausar")
        self.assertTrue(r.ok and r.verificado)
        self.assertEqual(r.directo, "Música en pausa.")
        self.assertTrue(m.controlar("continuar").verificado)
        self.assertFalse(m.controlar("bailar").ok)
        self.assertFalse(self.preparar(ControlMusicaFalso(arranca_tras=10 ** 6)).controlar("pausar").ok)
        c.est = {"estado": "Playing", "titulo": "Siguiente", "artista": "X", "trackid": "1"}
        self.assertEqual(m.controlar("siguiente").directo, "Ahora: Siguiente.")


if __name__ == "__main__":
    unittest.main()
