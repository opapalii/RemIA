import copy
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from rem import config, plataforma
from rem.aplicaciones import Catalogo, puntuar
from rem.plataforma import Plataforma, parsear_desktop, parsear_exec, parsear_start_apps
from rem.texto import limpiar_consulta, normalizar

from .falsos import PlataformaFalsa, app_instalada

EN_LINUX = sys.platform.startswith("linux")


def desktop(**campos):
    base = {"Type": "Application", "Name": "Prueba", "Exec": "/usr/bin/prueba"}
    base.update(campos)
    lineas = ["[Desktop Entry]"] + [f"{k}={v}" for k, v in base.items() if v is not None]
    return "\n".join(lineas) + "\n"


class PruebasTexto(unittest.TestCase):
    def test_normalizar(self):
        self.assertEqual(normalizar("Música  & Vídeos!"), "musica videos")

    def test_limpiar_consulta(self):
        self.assertEqual(limpiar_consulta("la app de Discord"), "discord")
        self.assertEqual(limpiar_consulta("el bloc de notas"), "bloc de notas")
        self.assertEqual(limpiar_consulta("la aplicación de Spotify"), "spotify")
        self.assertEqual(limpiar_consulta("abre la app de Discord"), "discord")
        self.assertEqual(limpiar_consulta("  "), "")


class PruebasExec(unittest.TestCase):
    def test_casos_habituales(self):
        self.assertEqual(parsear_exec("/usr/bin/discord"), ["/usr/bin/discord"])
        self.assertEqual(parsear_exec("spotify %U"), ["spotify"])
        self.assertEqual(parsear_exec('env LD_PRELOAD=libcurl.so.4 "/opt/My App/app" --flag %f'),
                         ["env", "LD_PRELOAD=libcurl.so.4", "/opt/My App/app", "--flag"])
        self.assertEqual(parsear_exec("app 100%% %i"), ["app", "100%"])

    def test_flatpak_sin_las_marcas_de_reenvio(self):
        self.assertEqual(
            parsear_exec("/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=spotify "
                         "--file-forwarding com.spotify.Client @@u %U @@"),
            ["/usr/bin/flatpak", "run", "--branch=stable", "--arch=x86_64", "--command=spotify",
             "--file-forwarding", "com.spotify.Client"])

    def test_comillas_sin_cerrar(self):
        self.assertEqual(parsear_exec('app "sin cerrar'), [])
        self.assertEqual(parsear_exec(""), [])


class PruebasDesktop(unittest.TestCase):
    def test_basico(self):
        a = parsear_desktop(desktop(Name="Discord", Exec="/usr/bin/discord"), "discord")
        self.assertEqual(a["nombre"], "Discord")
        self.assertIn("discord", a["alias"])
        self.assertEqual(a["orden"].comando, ["/usr/bin/discord"])
        self.assertIn("discord", a["procesos"])

    def test_se_ignoran_las_que_no_son_aplicaciones_de_escritorio(self):
        for extra in ({"NoDisplay": "true"}, {"Hidden": "true"}, {"Terminal": "true"},
                      {"Type": "Link"}, {"Exec": None}, {"Name": "Uninstall Algo"},
                      {"Name": "Desinstalar Algo"}):
            self.assertIsNone(parsear_desktop(desktop(**extra), "x"), extra)

    def test_nombre_en_espanol_y_alias_en_ambos_idiomas(self):
        a = parsear_desktop(desktop(Name="Files", **{"Name[es]": "Archivos"}), "org.kde.dolphin")
        self.assertEqual(a["nombre"], "Archivos")
        self.assertIn("files", a["alias"])
        self.assertIn("archivos", a["alias"])
        self.assertIn("dolphin", a["alias"])

    def test_solo_cuenta_la_seccion_principal(self):
        texto = desktop(Exec="/usr/bin/principal") + "\n[Desktop Action nueva]\nExec=/usr/bin/otra\nName=x\n"
        self.assertEqual(parsear_desktop(texto, "x")["orden"].comando, ["/usr/bin/principal"])

    def test_filtros_por_escritorio(self):
        solo_gnome = desktop(OnlyShowIn="GNOME;")
        self.assertIsNone(parsear_desktop(solo_gnome, "x", "KDE"))
        self.assertIsNotNone(parsear_desktop(solo_gnome, "x", "GNOME"))
        self.assertIsNotNone(parsear_desktop(solo_gnome, "x", ""))  # sin dato, no se filtra
        self.assertIsNone(parsear_desktop(desktop(NotShowIn="KDE;"), "x", "KDE"))

    def test_nombres_de_proceso_de_flatpak_no_incluyen_al_lanzador(self):
        a = parsear_desktop(desktop(
            Name="Spotify", Exec="/usr/bin/flatpak run --command=spotify com.spotify.Client @@u %U @@"),
            "com.spotify.Client")
        self.assertIn("spotify", a["procesos"])
        self.assertNotIn("flatpak", a["procesos"])
        self.assertNotIn("client", a["procesos"])

    def test_wmclass_y_nombre_del_ejecutable_como_alias(self):
        a = parsear_desktop(desktop(Name="Visual Studio Code", Exec="/usr/bin/code",
                                    StartupWMClass="Code"), "code")
        self.assertIn("code", a["alias"])
        self.assertIn("visual studio code", a["alias"])
        self.assertIn("code", a["procesos"])


class PruebasStartApps(unittest.TestCase):
    def test_lista_de_aplicaciones(self):
        texto = ('[{"Name":"Spotify","AppID":"SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"},'
                 '{"Name":"Configuración","AppID":"windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel"},'
                 '{"Name":"Uninstall Discord","AppID":"x"},{"Name":"","AppID":"y"},{"Name":"SinId"}]')
        apps = parsear_start_apps(texto)
        self.assertEqual([a["nombre"] for a in apps], ["Spotify", "Configuración"])
        self.assertEqual(apps[0]["orden"].startfile,
                         "shell:AppsFolder\\SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")
        self.assertEqual(apps[0]["alias"], ["spotify"])
        self.assertEqual(apps[0]["procesos"], ["spotify.exe"])
        self.assertEqual(apps[1]["alias"], ["configuracion"])

    def test_una_sola_aplicacion_llega_como_objeto(self):
        apps = parsear_start_apps('{"Name":"Discord","AppID":"com.squirrel.Discord.Discord"}')
        self.assertEqual([a["nombre"] for a in apps], ["Discord"])

    def test_entrada_invalida(self):
        self.assertEqual(parsear_start_apps("esto no es json"), [])
        self.assertEqual(parsear_start_apps("42"), [])
        self.assertEqual(parsear_start_apps(""), [])

    @unittest.skipIf(sys.platform.startswith("win"), "en Windows sí existe PowerShell")
    def test_windows_sin_powershell_devuelve_lista_vacia(self):
        self.assertEqual(Plataforma("windows").aplicaciones_instaladas(), [])


@unittest.skipUnless(EN_LINUX, "solo Linux")
class PruebasLinux(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.local = self.dir / "local"
        self.sistema = self.dir / "sistema"
        for d in (self.local, self.sistema):
            d.mkdir()
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(self._esperar_hijos)

    @staticmethod
    def _esperar_hijos():
        fin = time.monotonic() + 8
        while plataforma._HIJOS and time.monotonic() < fin:
            plataforma._recoger_hijos()
            time.sleep(0.1)

    def escribir(self, carpeta, nombre, **campos):
        (carpeta / nombre).write_text(desktop(**campos), encoding="utf-8")

    def test_lee_los_lanzadores_y_filtra_los_que_no_valen(self):
        self.escribir(self.sistema, "discord.desktop", Name="Discord Rem", Exec="/usr/bin/discord")
        self.escribir(self.sistema, "spotify.desktop", Name="Spotify Rem", Exec="spotify %U")
        self.escribir(self.sistema, "terminal.desktop", Name="Solo Terminal", Terminal="true")
        self.escribir(self.sistema, "oculta.desktop", Name="Oculta", NoDisplay="true")
        self.escribir(self.sistema, "desinstalada.desktop", Name="Desinstalada Rem",
                      TryExec="/no/existe/nada")
        (self.sistema / "roto.desktop").write_bytes(b"\xff\xfe basura \x00")
        (self.sistema / "no_es_desktop.txt").write_text("hola", encoding="utf-8")
        # el lanzador del usuario manda sobre el del sistema (mismo identificador)
        self.escribir(self.local, "discord.desktop", Name="Discord Local Rem", Exec="/home/yo/discord")
        with mock.patch.object(Plataforma, "_dirs_desktop", lambda s: [self.local, self.sistema]):
            nombres = sorted(a["nombre"] for a in Plataforma("linux").aplicaciones_instaladas())
        self.assertEqual(nombres, ["Discord Local Rem", "Spotify Rem"])

    def test_los_directorios_de_busqueda_incluyen_xdg_y_flatpak(self):
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.local),
                                          "XDG_DATA_DIRS": f"{self.sistema}:/otra/ruta"}):
            dirs = [str(d) for d in Plataforma("linux")._dirs_desktop()]
        self.assertIn(str(self.local / "applications"), dirs)
        self.assertIn(str(self.sistema / "applications"), dirs)
        self.assertIn("/otra/ruta/applications", dirs)
        self.assertIn("/var/lib/flatpak/exports/share/applications", dirs)
        self.assertEqual(len(dirs), len(set(dirs)))

    def test_abrir_una_aplicacion_instalada_de_verdad_y_comprobar_que_arranca(self):
        script = self.dir / "rem_app_falsa"
        script.write_text("#!/bin/sh\nsleep 3\n", encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        self.escribir(self.sistema, "rem_app_falsa.desktop", Name="Rem App Falsa", Exec=str(script))
        with mock.patch.object(Plataforma, "_dirs_desktop", lambda s: [self.sistema]):
            plat = Plataforma("linux")
            cat = Catalogo(plat, copy.deepcopy(config.PREDETERMINADA)["herramientas"])
            r = cat.resolver("la app rem app falsa")
        self.assertIsNotNone(r.entrada, r.motivo)
        ok, verificado, msg = plat.lanzar(r.entrada.orden, procesos=r.entrada.procesos)
        self.assertTrue(ok, msg)
        self.assertTrue(verificado, msg)


class PruebasCatalogo(unittest.TestCase):
    def setUp(self):
        self.plat = PlataformaFalsa(instaladas=[
            app_instalada("Discord", ["/usr/bin/discord"], ["discord"]),
            app_instalada("Spotify", ["/usr/bin/spotify"], ["spotify"]),
            app_instalada("OBS Studio", ["/usr/bin/obs"], ["obs"]),
            app_instalada("Visual Studio Code", ["/usr/bin/code"], ["code"]),
            app_instalada("Firefox", ["/usr/bin/firefox"], ["firefox"]),
            app_instalada("Firefox Developer Edition", ["/usr/bin/firefox-dev"]),
            app_instalada("Telegram Desktop", ["/usr/bin/telegram"]),
            app_instalada("Telegram X", ["/usr/bin/telegram-x"]),
            app_instalada("Calculadora", ["/usr/bin/calc"]),
            app_instalada("Calculadora", ["/usr/bin/calc"]),  # el mismo lanzador dos veces
        ])
        self.cfg = copy.deepcopy(config.PREDETERMINADA)["herramientas"]
        self.cat = Catalogo(self.plat, self.cfg)

    def nombre(self, consulta):
        r = self.cat.resolver(consulta)
        return r.entrada.nombre if r.entrada else None

    def test_discord_y_spotify(self):
        self.assertEqual(self.nombre("discord"), "Discord")
        self.assertEqual(self.nombre("Discord"), "Discord")
        self.assertEqual(self.nombre("la app de Spotify"), "Spotify")
        self.assertEqual(self.nombre("abre spotify"), "Spotify")  # por si el modelo incluye el verbo

    def test_coincidencia_por_palabra_o_por_inicio(self):
        self.assertEqual(self.nombre("obs"), "OBS Studio")
        self.assertEqual(self.nombre("code"), "Visual Studio Code")
        self.assertEqual(self.nombre("visual studio"), "Visual Studio Code")
        self.assertEqual(self.nombre("studio code"), "Visual Studio Code")

    def test_la_coincidencia_exacta_gana_a_la_parcial(self):
        self.assertEqual(self.nombre("firefox"), "Firefox")

    def test_si_es_ambiguo_no_adivina(self):
        r = self.cat.resolver("telegram")
        self.assertIsNone(r.entrada)
        self.assertEqual(r.candidatas, ["Telegram Desktop", "Telegram X"])
        self.assertIn("Hay varias", r.motivo)

    def test_el_mismo_lanzador_repetido_no_es_ambiguo(self):
        self.assertEqual(self.nombre("calculadora"), "Calculadora")

    def test_no_existe_y_sugerencia_por_parecido(self):
        r = self.cat.resolver("zoom")
        self.assertIsNone(r.entrada)
        self.assertIn("No encuentro", r.motivo)
        r = self.cat.resolver("discrod")
        self.assertEqual(r.candidatas, ["Discord"])
        self.assertIn("¿Quizá Discord?", r.motivo)

    def test_consultas_demasiado_cortas_o_vacias(self):
        self.assertIsNone(self.nombre("ob"))
        self.assertIn("Dime", self.cat.resolver("").motivo)
        self.assertIn("Dime", self.cat.resolver("la app").motivo)

    def test_las_integradas_mandan_sobre_las_instaladas(self):
        self.plat.instaladas.append(app_instalada("Brave Web Browser", ["/usr/bin/otro-brave"]))
        self.cat.recargar()
        r = self.cat.resolver("brave")
        self.assertEqual(r.entrada.origen, "integrada")
        self.assertEqual(r.entrada.orden.comando, ["/falso/brave"])
        self.assertEqual(self.nombre("navegador"), "Brave")

    def test_lo_que_defines_en_la_configuracion_manda_sobre_todo(self):
        self.cfg["aplicaciones"]["discord"] = sys.executable
        self.cat.recargar()
        r = self.cat.resolver("discord")
        self.assertEqual(r.entrada.origen, "config")
        self.assertEqual(r.entrada.orden.comando, [sys.executable])

    def test_una_ruta_de_configuracion_que_no_existe_se_ignora(self):
        self.cfg["aplicaciones"]["mi_juego"] = "/no/existe/juego"
        self.cat.recargar()
        self.assertEqual(self.cat.resolver("mi juego").candidatas, [])

    def test_recargar_vuelve_a_leer_el_sistema(self):
        self.assertIsNone(self.nombre("gimp"))
        self.plat.instaladas.append(app_instalada("GIMP", ["/usr/bin/gimp"]))
        self.assertIsNone(self.nombre("gimp"))  # aún en caché
        self.cat.recargar()
        self.assertEqual(self.nombre("gimp"), "GIMP")

    def test_buscar_ordena_de_mejor_a_peor(self):
        nombres = [e.nombre for _, e in self.cat.buscar("telegram")]
        self.assertEqual(nombres, ["Telegram Desktop", "Telegram X"])
        self.assertEqual(self.cat.buscar("firefox")[0][1].nombre, "Firefox")

    def test_puntuacion(self):
        self.assertEqual(puntuar("discord", "discord"), 100)
        self.assertEqual(puntuar("disc", "discord"), 85)
        self.assertEqual(puntuar("discord app", "discord"), 75)
        self.assertEqual(puntuar("code", "visual studio code"), 70)
        self.assertEqual(puntuar("cord", "discord"), 50)
        self.assertEqual(puntuar("xy", "xylophone"), 0)
        self.assertEqual(puntuar("zzz", "discord"), 0)


if __name__ == "__main__":
    unittest.main()
