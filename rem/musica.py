"""Música en Spotify para Rem.

Spotify cambió su API en febrero de 2026: para buscar canciones por API hace falta una app de
desarrollador cuyo dueño tenga Premium. Por eso hay tres caminos, de más a menos automático:
  1. Favoritos: alias -> enlace/URI de Spotify que guardas tú (/musica añadir ...). Sin API.
  2. API de Spotify (opcional, si pones client_id y client_secret): Rem busca y elige el primer resultado.
  3. Sin nada de lo anterior: abre la búsqueda en Spotify y la canción la pulsas tú.
Rem solo dice «sonando» cuando lo ha comprobado en el propio reproductor.
"""
import base64
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .texto import normalizar
from .secretos import obtener

_ENLACE = re.compile(r"(?:https?://open\.spotify\.com/(?:intl-[a-z]+/)?|spotify:)"
                     r"(track|album|playlist|artist|episode|show)[/:]([A-Za-z0-9]{10,30})")
_GENERICAS = {"spotify", "spotify free", "spotify premium", "spotify - web player", "n/a", ""}
ACCIONES = {"pausar": "Pause", "continuar": "Play", "siguiente": "Next", "anterior": "Previous"}


class ErrorMusica(Exception):
    pass


@dataclass
class RespuestaMusica:
    ok: bool
    mensaje: str
    verificado: bool = False
    directo: str = ""
    datos: dict = None


def uri_spotify(texto):
    """'https://open.spotify.com/track/ID?si=..' o 'spotify:track:ID' -> 'spotify:track:ID' (o None)."""
    m = _ENLACE.search(texto or "")
    return f"spotify:{m.group(1)}:{m.group(2)}" if m else None


def _ejecutar(cmd, espera=8):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=espera,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode, r.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return 1, ""


_RELLENO = {"el", "la", "los", "las", "mi", "mis", "un", "una", "de", "del", "en", "playlist", "cancion", "tema",
            "musica", "lista", "disco", "album", "ponme", "pon", "reproduce", "toca", "spotify", "algo"}


def _clave(texto):
    """'Mi playlist de gaming' y 'ponme la playlist de gaming' -> 'gaming'."""
    return " ".join(p for p in normalizar(texto).split() if p not in _RELLENO)


class Favoritos:
    """datos/musica.json: {"favoritos": {alias_normalizado: {"alias": ..., "uri": ...}}}"""

    def __init__(self, ruta):
        self.ruta, self.datos = Path(ruta), {}
        try:
            d = json.loads(self.ruta.read_text(encoding="utf-8")).get("favoritos", {})
            self.datos = {k: v for k, v in d.items() if isinstance(v, dict) and v.get("uri")}
        except (OSError, ValueError, AttributeError):
            pass

    def _guardar(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.ruta.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"favoritos": self.datos}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.ruta)

    def anadir(self, alias, enlace):
        uri, clave = uri_spotify(enlace), _clave(alias)
        if not uri or not clave:
            return False
        self.datos[clave] = {"alias": alias.strip(), "uri": uri}
        self._guardar()
        return True

    def borrar(self, alias):
        if self.datos.pop(_clave(alias), None) is None:
            return False
        self._guardar()
        return True

    def buscar(self, consulta):
        q = _clave(consulta)
        if not q:
            return None
        if q in self.datos:
            return self.datos[q]
        palabras = q.split()
        mejor = None
        for clave, fav in self.datos.items():
            cp = clave.split()
            if all(p in palabras for p in cp) or all(p in cp for p in palabras):
                if mejor is None or len(clave) > len(mejor[0]):
                    mejor = (clave, fav)
        return mejor[1] if mejor else None


def _http_json(url, cabeceras, datos=None):
    req = urllib.request.Request(url, data=datos, headers=cabeceras, method="POST" if datos else "GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ErrorMusica("Spotify rechaza las credenciales (recuerda: el dueño de la app necesita Premium).") from e
        if e.code == 429:
            raise ErrorMusica("Spotify dice que he hecho demasiadas peticiones; prueba en un rato.") from e
        raise ErrorMusica(f"Spotify respondió con el error {e.code}.") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ErrorMusica("No he podido hablar con Spotify (¿hay internet?).") from e


class ClienteSpotify:
    def __init__(self, client_id="", client_secret="", mercado="ES", http=_http_json):
        self.client_id, self.client_secret, self.mercado, self.http = client_id, client_secret, mercado, http
        self._token, self._caduca = None, 0.0

    @property
    def configurado(self):
        return bool(self.client_id and self.client_secret)

    def _bearer(self):
        if self._token and time.time() < self._caduca - 30:
            return self._token
        auth = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        r = self.http("https://accounts.spotify.com/api/token",
                      {"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
                      b"grant_type=client_credentials")
        self._token, self._caduca = r["access_token"], time.time() + float(r.get("expires_in", 3600))
        return self._token

    def buscar(self, consulta, limite=5):
        q = urllib.parse.urlencode({"q": consulta, "type": "track", "limit": limite, "market": self.mercado})
        r = self.http(f"https://api.spotify.com/v1/search?{q}", {"Authorization": f"Bearer {self._bearer()}"})
        return [{"nombre": t["name"], "artistas": ", ".join(a["name"] for a in t.get("artists", [])),
                 "uri": t["uri"]} for t in (r.get("tracks", {}).get("items") or [])]


def parsear_estado_mpris(estado_txt, metadatos_txt):
    """Salida de dbus-send (PlaybackStatus y Metadata) -> {'estado','titulo','artista','trackid'}."""
    e = re.search(r'string "(\w+)"', estado_txt or "")
    t = re.search(r'string "xesam:title"\s+variant\s+string "(.*?)"\s*\)', metadatos_txt or "", re.S)
    a = re.search(r'string "xesam:artist"\s+variant\s+array \[\s*string "(.*?)"', metadatos_txt or "", re.S)
    i = re.search(r'string "mpris:trackid"\s+variant\s+(?:object path|string) "(.*?)"', metadatos_txt or "", re.S)
    return {"estado": e.group(1) if e else "", "titulo": t.group(1) if t else "",
            "artista": a.group(1) if a else "", "trackid": i.group(1).split("/")[-1].split(":")[-1] if i else ""}


def estado_de_titulo_ventana(titulo):
    """Windows: Spotify pone «Artista - Canción» en su ventana mientras suena."""
    t = (titulo or "").strip()
    if t.lower() in _GENERICAS:
        return {"estado": "Paused", "titulo": "", "artista": "", "trackid": ""}
    artista, _, cancion = t.partition(" - ")
    return {"estado": "Playing", "titulo": cancion or t, "artista": artista if cancion else "", "trackid": ""}


class ControlLinux:
    """Habla con Spotify por D-Bus (MPRIS) usando dbus-send, que ya trae el sistema."""
    nombre = "MPRIS (dbus-send)"
    RUTA, IFACE = "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player"

    def __init__(self, ejecutar=_ejecutar, which=shutil.which):
        self.ejecutar, self.which = ejecutar, which

    @property
    def disponible(self):
        return self.which("dbus-send") is not None

    def _dbus(self, destino, ruta, metodo, *args):
        return self.ejecutar(["dbus-send", "--session", "--print-reply", f"--dest={destino}", ruta, metodo, *args])

    def nombre_bus(self):
        rc, out = self._dbus("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames")
        m = re.search(r'string "(org\.mpris\.MediaPlayer2\.spotify[^"]*)"', out)
        return m.group(1) if m else None

    def corriendo(self):
        return self.nombre_bus() is not None

    def abrir_uri(self, uri):
        bus = self.nombre_bus()
        if bus and uri.split(":")[1] != "search":
            rc, _ = self._dbus(bus, self.RUTA, f"{self.IFACE}.OpenUri", f"string:{uri}")
            if rc == 0:
                return True
        exe = self.which("xdg-open")
        return bool(exe) and self.ejecutar([exe, uri])[0] == 0

    def estado(self):
        bus = self.nombre_bus()
        if not bus:
            return {"estado": "", "titulo": "", "artista": "", "trackid": ""}
        get = "org.freedesktop.DBus.Properties.Get"
        _, st = self._dbus(bus, self.RUTA, get, f"string:{self.IFACE}", "string:PlaybackStatus")
        _, md = self._dbus(bus, self.RUTA, get, f"string:{self.IFACE}", "string:Metadata")
        return parsear_estado_mpris(st, md)

    def accion(self, nombre):
        bus = self.nombre_bus()
        return bool(bus) and self._dbus(bus, self.RUTA, f"{self.IFACE}.{ACCIONES[nombre]}")[0] == 0


class ControlWindows:
    """Windows: abre spotify:... con el sistema, lee el título de la ventana y usa las teclas multimedia."""
    nombre = "protocolo spotify: y teclas multimedia"
    disponible = True
    _TECLAS = {"pausar": 0xB3, "continuar": 0xB3, "siguiente": 0xB0, "anterior": 0xB1}

    def __init__(self, ejecutar=_ejecutar):
        self.ejecutar = ejecutar

    def _titulo(self):
        rc, out = self.ejecutar(["tasklist", "/v", "/fo", "csv", "/nh", "/fi", "IMAGENAME eq Spotify.exe"])
        titulos = [fila[-1] for fila in csv.reader(io.StringIO(out)) if len(fila) >= 9]
        return next((t for t in titulos if t.strip().lower() not in _GENERICAS), titulos[0] if titulos else None)

    def corriendo(self):
        return self._titulo() is not None

    def abrir_uri(self, uri):
        try:
            os.startfile(uri)  # solo existe en Windows
            return True
        except (OSError, AttributeError):
            return False

    def estado(self):
        t = self._titulo()
        return estado_de_titulo_ventana(t) if t is not None else {"estado": "", "titulo": "", "artista": "", "trackid": ""}

    def accion(self, nombre):
        try:
            import ctypes
            u = ctypes.windll.user32
            u.keybd_event(self._TECLAS[nombre], 0, 0, 0)
            u.keybd_event(self._TECLAS[nombre], 0, 2, 0)
            return True
        except (OSError, AttributeError):
            return False


class Musica:
    def __init__(self, cfg, abrir_spotify, datos_dir, control=None, cliente=None, dormir=time.sleep):
        """abrir_spotify(): lanza la app (devuelve bool). control: ControlLinux/ControlWindows."""
        self.cfg, self.abrir_spotify, self.dormir = cfg, abrir_spotify, dormir
        self.favoritos = Favoritos(Path(datos_dir) / "musica.json")
        self.api = cliente or ClienteSpotify(obtener("REMIA_SPOTIFY_CLIENT_ID", cfg.get("client_id", "")),
                                             obtener("REMIA_SPOTIFY_CLIENT_SECRET", cfg.get("client_secret", "")),
                                             cfg.get("mercado", "ES"))
        self.control = control or (ControlWindows() if sys.platform.startswith("win") else ControlLinux())

    def _esperar(self, condicion, segundos):
        fin = time.monotonic() + segundos
        while True:
            if condicion():
                return True
            if time.monotonic() >= fin:
                return False
            self.dormir(0.4)

    def _asegurar_spotify(self):
        if self.control.corriendo():
            return True
        if self.abrir_spotify() is False:
            return False
        return self._esperar(self.control.corriendo, float(self.cfg.get("esperar_s", 12)))

    def reproducir(self, consulta, vigente=lambda: True):
        q = (consulta or "").strip()
        if not q:
            return RespuestaMusica(False, "Dime qué quieres escuchar.", directo="Dime qué quieres escuchar.")
        if not self.control.disponible:
            m = "No encuentro cómo controlar Spotify en este sistema (falta dbus-send)."
            return RespuestaMusica(False, m, directo=m)
        objetivo, aviso = None, ""
        fav = self.favoritos.buscar(q)
        if fav:
            objetivo = {"uri": fav["uri"], "titulo": "", "nombre": fav["alias"]}
        elif self.api.configurado:
            try:
                res = self.api.buscar(q)
                if res:
                    objetivo = {"uri": res[0]["uri"], "titulo": res[0]["nombre"],
                                "nombre": f"{res[0]['nombre']} – {res[0]['artistas']}"}
                else:
                    aviso = "Spotify no ha encontrado nada con ese nombre."
            except ErrorMusica as e:
                aviso = str(e)
        if not self._asegurar_spotify():
            m = "No he podido abrir Spotify."
            return RespuestaMusica(False, m, directo=m)
        if not vigente():
            return RespuestaMusica(False, "Acción cancelada.", directo="Acción cancelada.")
        if objetivo is None:   # camino 3: solo la búsqueda; la canción la pulsas tú
            ok = self.control.abrir_uri("spotify:search:" + urllib.parse.quote(q))
            m = (f"He abierto la búsqueda de «{q}» en Spotify; dale tú al play. " + aviso
                 + " Con /musica puedes guardar favoritos o conectar la API para que la ponga sola.").strip()
            return RespuestaMusica(ok, m, False, m if ok else "No he podido abrir Spotify.")
        antes = self.control.estado()
        if not vigente():
            return RespuestaMusica(False, "Acción cancelada.", directo="Acción cancelada.")
        if not self.control.abrir_uri(objetivo["uri"]):
            m = "No he podido pasarle la canción a Spotify."
            return RespuestaMusica(False, m, directo=m)
        tipo, ident = objetivo["uri"].split(":")[1], objetivo["uri"].split(":")[-1]

        def suena():
            e = self.control.estado()
            if e["estado"] != "Playing":
                return False
            if objetivo["titulo"]:
                a, b = normalizar(objetivo["titulo"]), normalizar(e["titulo"])
                return bool(a) and (a in b or b in a)
            if tipo == "track" and e["trackid"]:
                return e["trackid"] == ident
            return e["trackid"] != antes.get("trackid") or antes.get("estado") != "Playing" or not e["trackid"]
        if self._esperar(suena, float(self.cfg.get("verificar_s", 7))):
            e = self.control.estado()
            sonando = f"{e['titulo']} – {e['artista']}" if e["artista"] else (e["titulo"] or objetivo["nombre"])
            m = f"Sonando: {sonando}"
            return RespuestaMusica(True, m, True, f"{m}.", {"uri": objetivo["uri"]})
        m = f"He pedido «{objetivo['nombre']}» a Spotify, pero no he podido comprobar que esté sonando."
        return RespuestaMusica(True, m, False, m, {"uri": objetivo["uri"]})

    def controlar(self, accion, vigente=lambda: True):
        if accion not in ACCIONES:
            m = f"No sé hacer «{accion}» con la música."
            return RespuestaMusica(False, m, directo=m)
        if not self.control.disponible or not self.control.corriendo():
            m = "Spotify no está abierto, así que no hay nada que controlar."
            return RespuestaMusica(False, m, directo=m)
        if not vigente():
            return RespuestaMusica(False, "Acción cancelada.", directo="Acción cancelada.")
        if not self.control.accion(accion):
            m = "No he podido enviarle esa orden a Spotify."
            return RespuestaMusica(False, m, directo=m)
        esperado = "Paused" if accion == "pausar" else "Playing"
        if accion in ("pausar", "continuar") and self._esperar(
                lambda: self.control.estado()["estado"] == esperado, float(self.cfg.get("verificar_s", 3))):
            m = {"pausar": "Música en pausa", "continuar": "Música en marcha"}[accion]
            return RespuestaMusica(True, m, True, m + ".")
        if accion in ("siguiente", "anterior"):
            e = self.control.estado()
            m = f"Ahora: {e['titulo']}" if e["titulo"] else "Orden enviada a Spotify"
            return RespuestaMusica(True, m, bool(e["titulo"]), m + ".")
        m = "He enviado la orden, pero no he podido comprobar el resultado."
        return RespuestaMusica(True, m, False, m)
