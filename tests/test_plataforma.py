import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from rem import plataforma
from rem.plataforma import Plataforma, parsear_user_dirs

EN_LINUX = sys.platform.startswith("linux")
EN_WINDOWS = sys.platform.startswith("win")
PYTHON = os.path.basename(sys.executable)


class PruebasParseo(unittest.TestCase):
    def test_parsear_user_dirs(self):
        texto = ('# comentario\nXDG_DOCUMENTS_DIR="$HOME/Documentos"\n'
                 'XDG_DOWNLOAD_DIR="$HOME/Descargas"\nXDG_OTRA_DIR="$HOME/Otra"\n\nXDG_MUSIC_DIR=""\n')
        res = parsear_user_dirs(texto, "/home/yo")
        self.assertEqual(res, {"documentos": Path("/home/yo/Documentos"),
                               "descargas": Path("/home/yo/Descargas")})


class PruebasProcesos(unittest.TestCase):
    """Usan procesos reales y portables (el propio Python y el shell)."""

    def setUp(self):
        self.p = Plataforma()
        self.addCleanup(self._esperar_hijos)

    @staticmethod
    def _esperar_hijos():
        fin = time.monotonic() + 8
        while plataforma._HIJOS and time.monotonic() < fin:
            plataforma._recoger_hijos()
            time.sleep(0.1)

    def test_ve_un_proceso_que_esta_en_marcha(self):
        self.assertTrue(self.p.proceso_activo([PYTHON]))

    def test_no_ve_un_proceso_que_no_existe(self):
        self.assertFalse(self.p.proceso_activo(["no_existe_zzz_rem"]))
        self.assertFalse(self.p.proceso_activo([]))

    def test_lanzar_sin_poder_comprobar_no_dice_que_esta_comprobado(self):
        ok, ver, msg = self.p.lanzar(
            _orden([sys.executable, "-c", "import time; time.sleep(2)"]))
        self.assertTrue(ok)
        self.assertFalse(ver)
        self.assertIn("no puedo comprobar", msg)

    def test_lanzar_y_comprobar_el_proceso(self):
        ok, ver, _ = self.p.lanzar(
            _orden([sys.executable, "-c", "import time; time.sleep(3)"]), procesos=[PYTHON])
        self.assertTrue(ok)
        self.assertTrue(ver)

    def test_lanzar_con_proceso_que_nunca_aparece(self):
        ok, ver, msg = self.p.lanzar(
            _orden([sys.executable, "-c", "import time; time.sleep(2)"]),
            procesos=["no_existe_zzz_rem"], espera_s=0.5)
        self.assertTrue(ok)
        self.assertFalse(ver)
        self.assertIn("no he podido comprobar", msg)

    def test_lanzar_detecta_que_el_programa_falla_enseguida(self):
        cmd = ["cmd", "/c", "exit", "3"] if EN_WINDOWS else ["sh", "-c", "exit 3"]
        ok, ver, msg = self.p.lanzar(_orden(cmd))
        self.assertFalse(ok)
        self.assertIn("código 3", msg)

    def test_lanzar_un_programa_que_no_existe(self):
        ok, ver, msg = self.p.lanzar(_orden(["programa_que_no_existe_zzz_rem"]))
        self.assertFalse(ok)
        self.assertIn("No he podido lanzarlo", msg)


class PruebasLocalizar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_ruta_manual_existente_o_no(self):
        p = Plataforma()
        orden, _ = p.localizar("brave", sys.executable)
        self.assertEqual(orden.comando, [sys.executable])
        orden, detalle = p.localizar("brave", str(self.dir / "no_existe"))
        self.assertIsNone(orden)
        self.assertIn("no existe", detalle)

    def test_aplicacion_desconocida(self):
        orden, _ = Plataforma().localizar("nada_raro")
        self.assertIsNone(orden)

    def _ejecutable_falso(self, nombre):
        f = self.dir / nombre
        f.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return f

    @unittest.skipUnless(EN_LINUX, "solo Linux")
    def test_linux_encuentra_brave_steam_y_explorador_en_el_path(self):
        brave, steam, dolphin = (self._ejecutable_falso(n) for n in ("brave", "steam", "dolphin"))
        with mock.patch.dict(os.environ, {"PATH": str(self.dir)}):
            p = Plataforma("linux")
            self.assertEqual(p.localizar("brave")[0].comando, [str(brave)])
            self.assertEqual(p.localizar("steam")[0].comando, [str(steam)])
            self.assertEqual(p.localizar("explorador_de_archivos")[0].comando[0], str(dolphin))
            self.assertEqual(p.orden_explorador("/tmp")[0].comando, [str(dolphin), "/tmp"])
            self.assertEqual(p.navegador_para_urls().comando, [str(brave)])

    @unittest.skipUnless(EN_LINUX, "solo Linux")
    def test_linux_sin_las_aplicaciones_no_las_inventa(self):
        vacio = self.dir / "vacio"
        vacio.mkdir()
        with mock.patch.dict(os.environ, {"PATH": str(vacio)}):
            p = Plataforma("linux")
            self.assertIsNone(p.localizar("brave")[0])
            self.assertIsNone(p.localizar("steam")[0])
            self.assertIsNone(p.localizar("explorador_de_archivos")[0])
            self.assertIsNone(p.navegador_para_urls())

    @unittest.skipUnless(EN_LINUX, "solo Linux")
    def test_linux_carpetas_del_usuario_en_espanol(self):
        (self.dir / "Documentos").mkdir()
        (self.dir / "Descargas").mkdir()
        (self.dir / ".config").mkdir()
        (self.dir / ".config" / "user-dirs.dirs").write_text(
            'XDG_DOCUMENTS_DIR="$HOME/Documentos"\nXDG_DOWNLOAD_DIR="$HOME/Descargas"\n',
            encoding="utf-8")
        with mock.patch.dict(os.environ, {"HOME": str(self.dir),
                                          "XDG_CONFIG_HOME": str(self.dir / ".config")}):
            carpetas = Plataforma("linux").carpetas_usuario()
        self.assertEqual(carpetas, {"documentos": self.dir / "Documentos",
                                    "descargas": self.dir / "Descargas"})


def _orden(comando):
    from rem.plataforma import Orden
    return Orden(comando=comando)


if __name__ == "__main__":
    unittest.main()
