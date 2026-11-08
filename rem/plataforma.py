"""Todo lo que depende del sistema operativo vive aquí (Windows / Linux).

Nada se asume: las aplicaciones se buscan de verdad y, si no aparecen, se dice.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .texto import normalizar


def detectar_sistema():
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    return "otro"


@dataclass
class Orden:
    """Cómo lanzar algo: un comando, o (solo Windows) un destino para os.startfile."""
    comando: list = None
    startfile: str = None


# Procesos que Rem ha lanzado y siguen vivos: se guardan para recogerlos al terminar
# (si no, en Linux quedarían como procesos zombi hasta cerrar Rem).
_HIJOS = []


def _recoger_hijos():
    _HIJOS[:] = [h for h in _HIJOS if h.poll() is None]


# Nombres de proceso con los que se comprueba que la aplicación está en marcha.
PROCESOS = {
    "brave": {"windows": ["brave.exe"], "linux": ["brave", "brave-browser"]},
    "steam": {"windows": ["steam.exe"], "linux": ["steam"]},
}

_XDG = {"documentos": "XDG_DOCUMENTS_DIR", "descargas": "XDG_DOWNLOAD_DIR",
        "escritorio": "XDG_DESKTOP_DIR", "imagenes": "XDG_PICTURES_DIR",
        "musica": "XDG_MUSIC_DIR", "videos": "XDG_VIDEOS_DIR"}


def parsear_user_dirs(texto, home):
    """Lee el contenido de ~/.config/user-dirs.dirs -> {'documentos': Path, ...}."""
    inverso = {v: k for k, v in _XDG.items()}
    res = {}
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = clave.strip()
        if clave in inverso:
            valor = valor.strip().strip('"').replace("$HOME", str(home))
            if valor:
                res[inverso[clave]] = Path(valor)
    return res


_LANZADORES = {"flatpak", "snap", "env", "sh", "bash", "gtk-launch", "gio", "kioclient",
               "kioclient5", "xdg-open", "python", "python3", "java"}
_GENERICOS = {"client", "app", "desktop", "stable", "browser", "main", "application"}
_EXCLUIR = re.compile(r"(uninstall|desinstal|unins\d|^setup$)", re.I)


def parsear_exec(linea):
    """Línea 'Exec' de un .desktop -> lista de argumentos, sin códigos %f %U ni marcas @@ de flatpak."""
    linea = linea.replace("%%", "\0")
    linea = re.sub(r"%[a-zA-Z]", "", linea)
    linea = linea.replace("\0", "%")
    try:
        partes = shlex.split(linea)
    except ValueError:
        return []
    return [p for p in partes if p and p not in ("@@", "@@u", "@@f")]


def _procesos_candidatos(cmd, id_archivo, wmclass):
    """Nombres con los que puede aparecer el proceso de una app (para comprobar que arrancó)."""
    c = set()
    base = os.path.basename(cmd[0]).lower() if cmd else ""
    if base and base not in _LANZADORES:
        c.add(base)
    partes = [x for x in id_archivo.lower().split(".") if x]
    if partes:
        c.add(partes[-1] if len(partes) == 1 or partes[-1] not in _GENERICOS else partes[-2])
        if len(partes) == 1:
            c.add(partes[0])
    if wmclass:
        c.add(wmclass.lower())
    return sorted(x for x in c if len(x) >= 3 and x not in _GENERICOS)


def parsear_desktop(texto, id_archivo, desktop_actual=""):
    """Contenido de un .desktop -> {'nombre','alias','orden','procesos','tryexec'} o None."""
    dentro, datos = False, {}
    for linea in texto.splitlines():
        t = linea.strip()
        if not t or t.startswith("#"):
            continue
        if t.startswith("["):
            if t == "[Desktop Entry]":
                dentro = True
                continue
            if dentro:
                break  # empiezan las [Desktop Action ...]: no nos interesan
            continue
        if dentro and "=" in t:
            k, v = t.split("=", 1)
            datos[k.strip()] = v.strip()
    if datos.get("Type") != "Application":
        return None
    for clave in ("NoDisplay", "Hidden", "Terminal"):
        if datos.get(clave, "").lower() == "true":
            return None
    actual = {x.lower() for x in desktop_actual.split(":") if x}
    solo = {x.lower() for x in datos.get("OnlyShowIn", "").split(";") if x}
    no = {x.lower() for x in datos.get("NotShowIn", "").split(";") if x}
    if actual and ((solo and not solo & actual) or (no & actual)):
        return None
    cmd = parsear_exec(datos.get("Exec", ""))
    if not cmd:
        return None
    nombres = [datos.get("Name", "")] + [v for k, v in datos.items() if k.startswith("Name[es")]
    nombre = next((v for k, v in datos.items() if k.startswith("Name[es")), "") or datos.get("Name", "")
    nombre = nombre or id_archivo
    if _EXCLUIR.search(nombre):
        return None
    alias = {normalizar(n) for n in nombres + [id_archivo] if n}
    ultimo = id_archivo.split(".")[-1]
    if len(ultimo) >= 4 and ultimo.lower() not in _GENERICOS:
        alias.add(normalizar(ultimo))
    base = os.path.basename(cmd[0]).lower()
    if base not in _LANZADORES:
        alias.add(normalizar(base))
    return {"nombre": nombre, "alias": sorted(a for a in alias if a), "orden": Orden(comando=cmd),
            "procesos": _procesos_candidatos(cmd, id_archivo, datos.get("StartupWMClass", "")),
            "tryexec": datos.get("TryExec", "")}


def parsear_start_apps(texto):
    """Salida JSON de PowerShell 'Get-StartApps' -> lista de apps (solo Windows)."""
    try:
        datos = json.loads(texto)
    except ValueError:
        return []
    if isinstance(datos, dict):
        datos = [datos]
    res = []
    for d in datos if isinstance(datos, list) else []:
        nombre, appid = (d.get("Name") or "").strip(), (d.get("AppID") or "").strip()
        if not nombre or not appid or _EXCLUIR.search(nombre):
            continue
        res.append({"nombre": nombre, "alias": [normalizar(nombre)],
                    "orden": Orden(startfile="shell:AppsFolder\\" + appid),
                    "procesos": [normalizar(nombre).replace(" ", "") + ".exe"]})
    return res


def _registro_windows(raiz, subclave, nombre=""):
    try:
        import winreg
        h = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}[raiz]
        with winreg.OpenKey(h, subclave) as k:
            return winreg.QueryValueEx(k, nombre)[0]
    except Exception:
        return None


class Plataforma:
    def __init__(self, sistema=None):
        self.sistema = sistema or detectar_sistema()

    # ------------------------------------------------------ carpetas del usuario
    def carpetas_usuario(self):
        home = Path.home()
        nombres = {"documentos": "Documents", "descargas": "Downloads", "escritorio": "Desktop",
                   "imagenes": "Pictures", "musica": "Music", "videos": "Videos"}
        res = {k: home / v for k, v in nombres.items()}
        if self.sistema == "linux":
            base = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
            try:
                res.update(parsear_user_dirs(
                    (base / "user-dirs.dirs").read_text(encoding="utf-8"), home))
            except OSError:
                pass
        return {k: v for k, v in res.items() if v.is_dir()}

    # ------------------------------------------------- aplicaciones instaladas
    def _dirs_desktop(self):
        home = Path.home()
        base = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
        dirs = [base / "applications"]
        for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"):
            if d:
                dirs.append(Path(d) / "applications")
        dirs += [Path("/var/lib/flatpak/exports/share/applications"),
                 home / ".local" / "share" / "flatpak" / "exports" / "share" / "applications",
                 Path("/var/lib/snapd/desktop/applications")]
        vistos, res = set(), []
        for d in dirs:
            if str(d) not in vistos:
                vistos.add(str(d))
                res.append(d)
        return res

    def aplicaciones_instaladas(self):
        """Lista de apps instaladas: [{'nombre','alias','orden','procesos'}, ...]."""
        try:
            if self.sistema == "linux":
                return self._apps_linux()
            if self.sistema == "windows":
                return self._apps_windows()
        except Exception:  # noqa: BLE001 - el catálogo nunca debe romper a Rem
            return []
        return []

    def _apps_linux(self):
        actual = os.environ.get("XDG_CURRENT_DESKTOP", "")
        res, ids = [], set()
        for d in self._dirs_desktop():
            try:
                archivos = sorted(d.rglob("*.desktop"))
            except OSError:
                continue
            for f in archivos:
                id_ = f.stem
                if id_ in ids:
                    continue  # manda el primero (XDG): el del usuario gana al del sistema
                try:
                    app = parsear_desktop(f.read_text(encoding="utf-8", errors="replace"),
                                          id_, actual)
                except OSError:
                    continue
                ids.add(id_)
                if app is None:
                    continue
                te = app.pop("tryexec", "")
                if te and not (shutil.which(te) or os.path.isfile(te)):
                    continue
                res.append(app)
        return res

    def _apps_windows(self):
        orden = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                 "Get-StartApps | ConvertTo-Json -Compress")
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", orden],
                           capture_output=True, timeout=40,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return parsear_start_apps(r.stdout.decode("utf-8", errors="replace"))

    # -------------------------------------------------------------- aplicaciones
    def procesos(self, nombre):
        return PROCESOS.get(nombre, {}).get(self.sistema, [])

    def _brave(self):
        if self.sistema == "windows":
            cand = []
            for raiz in ("HKLM", "HKCU"):
                ruta = _registro_windows(
                    raiz, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\brave.exe")
                if ruta:
                    cand.append(ruta)
            for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                base = os.environ.get(var)
                if base:
                    cand.append(os.path.join(base, "BraveSoftware", "Brave-Browser",
                                             "Application", "brave.exe"))
            return next((c for c in cand if os.path.isfile(c)), None)
        for n in ("brave", "brave-browser", "brave-browser-stable"):
            exe = shutil.which(n)
            if exe:
                return exe
        return None

    def _steam(self):
        if self.sistema == "windows":
            ruta = _registro_windows("HKCU", r"Software\Valve\Steam", "SteamExe")
            cand = [ruta] if ruta else []
            base = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles")
            if base:
                cand.append(os.path.join(base, "Steam", "steam.exe"))
            return next((os.path.normpath(c) for c in cand if os.path.isfile(c)), None)
        return shutil.which("steam")

    def orden_explorador(self, carpeta=None):
        carpeta = str(carpeta or Path.home())
        if self.sistema == "windows":
            return Orden(startfile=carpeta), ""
        for n in ("dolphin", "xdg-open"):
            exe = shutil.which(n)
            if exe:
                return Orden(comando=[exe, carpeta]), ""
        return None, "No encuentro un explorador de archivos (dolphin o xdg-open)."

    def localizar(self, nombre, ruta_manual=""):
        """Devuelve (Orden | None, detalle)."""
        if ruta_manual:
            exe = ruta_manual if os.path.isfile(ruta_manual) else shutil.which(ruta_manual)
            if exe:
                return Orden(comando=[exe]), ""
            return None, f"La ruta configurada no existe: {ruta_manual}"
        if nombre == "explorador_de_archivos":
            return self.orden_explorador()
        exe = {"brave": self._brave, "steam": self._steam}.get(nombre, lambda: None)()
        if exe:
            return Orden(comando=[exe]), ""
        if nombre == "steam" and self.sistema == "windows":
            return Orden(startfile="steam://open/main"), ""
        return None, ("Puedes indicar su ruta en datos/config.json "
                      "(herramientas > aplicaciones).")

    def navegador_para_urls(self, ruta_manual=""):
        """Orden base del navegador (Brave si existe) o None para usar el predeterminado."""
        orden, _ = self.localizar("brave", ruta_manual)
        return orden if orden is not None and orden.comando else None

    # ------------------------------------------------------------------ procesos
    def proceso_activo(self, nombres):
        nombres = [n.lower() for n in nombres]
        if not nombres:
            return False
        try:
            if self.sistema == "windows":
                for n in nombres:
                    r = subprocess.run(
                        ["tasklist", "/FI", f"IMAGENAME eq {n}", "/FO", "CSV", "/NH"],
                        capture_output=True, text=True, errors="replace", timeout=8,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    if n in (r.stdout or "").lower():
                        return True
                return False
            if self.sistema == "linux":
                validos = set(nombres) | {n[:15] for n in nombres}  # comm se corta a 15 letras
                for d in os.listdir("/proc"):
                    if d.isdigit():
                        try:
                            with open(f"/proc/{d}/comm", encoding="utf-8", errors="replace") as f:
                                if f.read().strip().lower() in validos:
                                    return True
                        except OSError:
                            continue
                return False
        except Exception:
            return False
        return False

    def lanzar(self, orden, procesos=(), espera_s=6.0):
        """Lanza sin bloquear. Devuelve (ok, verificado, mensaje).

        verificado=True solo si se ha visto el proceso en ejecución.
        """
        p = None
        try:
            if orden.startfile:
                os.startfile(orden.startfile)  # solo existe en Windows
            else:
                kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, close_fds=True)
                if self.sistema == "windows":
                    kw["creationflags"] = (getattr(subprocess, "DETACHED_PROCESS", 0x8)
                                           | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200))
                else:
                    kw["start_new_session"] = True
                _recoger_hijos()
                p = subprocess.Popen(orden.comando, **kw)
                _HIJOS.append(p)
        except (OSError, AttributeError, ValueError) as e:
            return False, False, f"No he podido lanzarlo: {e}"
        if p is not None:
            time.sleep(0.4)
            rc = p.poll()
            if rc not in (None, 0):
                return False, False, f"El programa se cerró con error (código {rc})."
        if procesos:
            fin = time.monotonic() + espera_s
            while True:
                if self.proceso_activo(procesos):
                    return True, True, "Está en ejecución (lo he comprobado)."
                if time.monotonic() >= fin:
                    break
                time.sleep(0.3)
            return True, False, ("Lo he lanzado, pero no he podido comprobar que esté en "
                                 "ejecución.")
        return True, False, "Lo he lanzado; no puedo comprobar si la ventana se ha abierto."

    def abrir_carpeta(self, ruta):
        orden, detalle = self.orden_explorador(ruta)
        if orden is None:
            return False, False, detalle
        return self.lanzar(orden)

    def abrir_url(self, url, navegador=None):
        """Abre la URL (ya validada). Devuelve (ok, verificado, mensaje)."""
        if navegador is not None and navegador.comando:
            return self.lanzar(Orden(comando=list(navegador.comando) + [url]),
                               procesos=self.procesos("brave"))
        if self.sistema == "windows":
            return self.lanzar(Orden(startfile=url))
        exe = shutil.which("xdg-open")
        if exe:
            return self.lanzar(Orden(comando=[exe, url]))
        import webbrowser
        ok = webbrowser.open(url)
        return bool(ok), False, ("He pedido al navegador predeterminado que la abra; no puedo "
                                 "comprobar que se haya abierto.")
