"""Herramientas que Rem puede usar.

Reglas de seguridad:
  - Rem nunca ejecuta texto libre como comando: solo estas herramientas, con argumentos validados.
  - Las acciones sensibles piden confirmación (config: herramientas > confirmar).
  - Cada herramienta devuelve un Resultado honesto: 'verificado' solo es True si se ha comprobado.
"""
import json
import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from .aplicaciones import Catalogo
from .config import DIR_DATOS
from .musica import Musica
from .texto import limpiar_consulta, sin_acentos

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre")
ALIAS = {"documento": "documentos", "documentos": "documentos", "descarga": "descargas",
         "descargas": "descargas", "escritorio": "escritorio", "imagen": "imagenes",
         "imagenes": "imagenes", "foto": "imagenes", "fotos": "imagenes", "musica": "musica",
         "video": "videos", "videos": "videos", "pelicula": "videos", "peliculas": "videos"}
IGNORAR = {"node_modules", "__pycache__", "$recycle.bin", "system volume information", "appdata"}
EXPLORADOR = {"explorador de archivos", "explorador", "gestor de archivos",
              "administrador de archivos", "archivos"}
_NOMBRE_OK = re.compile(r"[a-z0-9_]{1,40}")


@dataclass
class Resultado:
    ok: bool
    mensaje: str
    verificado: bool = False
    datos: dict = None
    directo: str = None  # frase corta para el usuario (evita una segunda llamada al modelo)

    def para_modelo(self):
        d = {"ok": self.ok, "comprobado": self.verificado, "mensaje": self.mensaje}
        if self.datos:
            d["datos"] = self.datos
        return json.dumps(d, ensure_ascii=False)[:1500]


def validar(argumentos, esquema):
    """Comprueba los argumentos contra un esquema sencillo. Devuelve (ok, error, limpio).

    Los argumentos que no están en el esquema se ignoran.
    """
    if isinstance(argumentos, str):
        try:
            argumentos = json.loads(argumentos or "{}")
        except ValueError:
            return False, "los argumentos no son un JSON válido", {}
    if argumentos is None:
        argumentos = {}
    if not isinstance(argumentos, dict):
        return False, "los argumentos deben ser un objeto", {}
    limpio = {}
    for nombre, regla in esquema.get("properties", {}).items():
        v = argumentos.get(nombre)
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        tipo = regla.get("type", "string")
        if tipo == "string":
            if not isinstance(v, str):
                return False, f"'{nombre}' debe ser texto", {}
            v = v.strip()
            if len(v) > regla.get("maxLength", 500):
                return False, f"'{nombre}' es demasiado largo", {}
            enum = regla.get("enum")
            if enum:
                canon = next((e for e in enum if e.lower() == v.lower()), None)
                if canon is None:
                    return False, f"'{nombre}' debe ser uno de: {', '.join(enum)}", {}
                v = canon
        elif tipo == "integer":
            if isinstance(v, str) and v.strip().lstrip("-").isdigit():
                v = int(v)
            if isinstance(v, bool) or not isinstance(v, int):
                return False, f"'{nombre}' debe ser un número entero", {}
            if not regla.get("minimum", v) <= v <= regla.get("maximum", v):
                return False, f"'{nombre}' está fuera de rango", {}
        elif tipo == "boolean":
            if isinstance(v, str) and v.lower() in ("true", "false"):
                v = v.lower() == "true"
            if not isinstance(v, bool):
                return False, f"'{nombre}' debe ser verdadero o falso", {}
        limpio[nombre] = v
    for nombre in esquema.get("required", []):
        if nombre not in limpio:
            return False, f"falta el argumento obligatorio '{nombre}'", {}
    return True, "", limpio


def normalizar_url(texto):
    """Devuelve (url | None, error). Solo http/https, sin usuario ni contraseña."""
    t = (texto or "").strip()
    if not t or len(t) > 2000 or re.search(r"\s", t) or any(ord(c) < 32 for c in t):
        return None, "La dirección está vacía, tiene espacios o es demasiado larga."
    if "://" not in t:
        if re.match(r"^[a-z][a-z0-9+.-]*:", t, re.I) and not re.match(r"^[^/]+:\d+(/|$)", t):
            return None, "Solo se permiten direcciones http o https."
        t = "https://" + t
    try:
        p = urlsplit(t)
        puerto = p.port  # puede lanzar ValueError
    except ValueError:
        return None, "La dirección no es válida."
    if p.scheme.lower() not in ("http", "https"):
        return None, "Solo se permiten direcciones http o https."
    if p.username or p.password:
        return None, "No se permiten direcciones con usuario o contraseña."
    host = p.hostname or ""
    if not host or ("." not in host and host != "localhost"):
        return None, "No parece una dirección web válida (¿falta el dominio?)."
    del puerto
    return t, ""


def _con_limite(funcion, segundos):
    """Ejecuta la función en un hilo con tiempo máximo; los errores no tumban a Rem."""
    caja = {}

    def trabajo():
        try:
            caja["r"] = funcion()
        except Exception as e:  # noqa: BLE001 - cualquier fallo se convierte en un Resultado
            caja["e"] = e

    t = threading.Thread(target=trabajo, daemon=True)
    t.start()
    t.join(segundos)
    if t.is_alive():
        return Resultado(False, f"La acción tardó más de {segundos:g} s; sigue en segundo plano "
                                "y no puedo asegurar que termine bien.",
                         directo="Esto está tardando demasiado y no puedo asegurar que termine bien.")
    if "e" in caja:
        return Resultado(False, f"Error inesperado: {type(caja['e']).__name__}: {caja['e']}",
                         directo="Ha fallado algo inesperado y no he podido hacerlo.")
    return caja["r"]


class Registro:
    def __init__(self, cfg, plat, acciones=None, reloj=None, datos_dir=None, control_musica=None):
        self.cfg = cfg
        self.plat = plat
        self.acciones = acciones
        self.reloj = reloj or datetime.now
        self.avisos = []
        self.limite_busqueda_s = 5.0
        self.max_resultados = 10
        self.max_entradas = 60000
        self._tools = {}
        self._tareas = {}
        self.apps = Catalogo(plat, cfg["herramientas"])
        self.musica = Musica(cfg.get("musica", {}), self._abrir_spotify, datos_dir or DIR_DATOS, control_musica)
        self._registrar_basicas()
        self._registrar_tareas()

    @property
    def _h(self):
        return self.cfg["herramientas"]

    # ------------------------------------------------------------ registro
    def _anadir(self, nombre, descripcion, propiedades, requeridos, funcion):
        self._tools[nombre] = {
            "descripcion": descripcion, "funcion": funcion,
            "esquema": {"type": "object", "properties": propiedades, "required": requeridos}}

    def nombres(self):
        return list(self._tools)

    def esquemas(self):
        """Lista de herramientas en el formato que entiende Ollama."""
        return [{"type": "function", "function": {
            "name": n, "description": t["descripcion"], "parameters": t["esquema"]}}
            for n, t in self._tools.items()]

    def _registrar_basicas(self):
        for n, v in self._h.get("aplicaciones", {}).items():
            if n not in ("brave", "steam") and v and not _NOMBRE_OK.fullmatch(str(n)):
                self.avisos.append(f"Ignoro la aplicación '{n}': usa solo minúsculas, números y _.")
        self._anadir("abrir_aplicacion",
                     "Abre una aplicación instalada por su nombre, por ejemplo: discord, spotify, "
                     "brave, steam, explorador de archivos.",
                     {"nombre": {"type": "string", "maxLength": 80}}, ["nombre"],
                     self._abrir_aplicacion)
        self._anadir("abrir_url", "Abre una dirección web http/https en el navegador.",
                     {"url": {"type": "string", "maxLength": 2000}}, ["url"], self._abrir_url)
        self._anadir("abrir_carpeta",
                     "Abre una carpeta en el explorador de archivos: documentos, descargas, "
                     "escritorio, imagenes, musica, videos o una ruta permitida.",
                     {"carpeta": {"type": "string"}}, ["carpeta"], self._abrir_carpeta)
        self._anadir("buscar_archivos",
                     "Busca archivos o carpetas por nombre en las carpetas permitidas.",
                     {"texto": {"type": "string", "maxLength": 100},
                      "carpeta": {"type": "string"}}, ["texto"], self._buscar_archivos)
        self._anadir("hora_actual",
                     "Dice la hora o la fecha actuales. 'que': 'hora' (por defecto), 'fecha' o 'ambas'.",
                     {"que": {"type": "string", "maxLength": 20}}, [], self._hora_actual)
        self._anadir("reproducir_musica",
                     "Pone una canción, artista, álbum o lista en Spotify (nombre libre o un favorito guardado).",
                     {"cancion": {"type": "string", "maxLength": 150}}, ["cancion"], self._reproducir_musica)
        self._anadir("control_musica", "Controla Spotify: pausar, continuar, siguiente o anterior.",
                     {"accion": {"type": "string", "enum": ["pausar", "continuar", "siguiente", "anterior"]}},
                     ["accion"], self._control_musica)

    def _registrar_tareas(self):
        for nombre, t in (self._h.get("tareas") or {}).items():
            pasos = t.get("pasos") if isinstance(t, dict) else None
            motivo = None
            if not _NOMBRE_OK.fullmatch(str(nombre)):
                motivo = "nombre no válido (minúsculas, números y _)"
            elif not isinstance(pasos, list) or not pasos:
                motivo = "no tiene pasos"
            else:
                for p in pasos:
                    h = p.get("herramienta") if isinstance(p, dict) else None
                    if h not in self._tools or h == "ejecutar_tarea":
                        motivo = f"usa una herramienta no permitida ({h})"
                        break
                    ok, error, _ = validar(p.get("argumentos", {}), self._tools[h]["esquema"])
                    if not ok:
                        motivo = f"paso con argumentos no válidos ({error})"
                        break
            if motivo:
                self.avisos.append(f"Ignoro la tarea '{nombre}': {motivo}.")
                continue
            self._tareas[nombre] = {"descripcion": str(t.get("descripcion", ""))[:80],
                                    "pasos": pasos}
        if self._tareas:
            lista = "; ".join(f"{n} ({t['descripcion']})" if t["descripcion"] else n
                              for n, t in self._tareas.items())
            self._anadir("ejecutar_tarea", f"Ejecuta una tarea predefinida: {lista}.",
                         {"nombre": {"type": "string", "enum": list(self._tareas)}},
                         ["nombre"], self._ejecutar_tarea)

    # ----------------------------------------------------------- ejecución
    def describir(self, nombre, a):
        """Frase para pedir confirmación al usuario."""
        if nombre == "ejecutar_tarea":
            t = self._tareas.get(a.get("nombre"), {})
            pasos = "; ".join(
                f"{p['herramienta']}({', '.join(f'{k}={v}' for k, v in p.get('argumentos', {}).items())})"
                for p in t.get("pasos", []))
            return (f"Rem quiere ejecutar la tarea «{a.get('nombre')}» "
                    f"({t.get('descripcion', '')}). Pasos: {pasos}")
        return f"Rem quiere usar «{nombre}»({', '.join(f'{k}={v}' for k, v in a.items())})"

    def _fin(self, nombre, argumentos, res):
        if self.acciones is not None:
            self.acciones.anotar(nombre, argumentos, res)
        return res

    def _limite(self, nombre, a):
        base = float(self._h.get("tiempo_max_s", 25))
        if nombre in ("reproducir_musica", "control_musica"):
            return max(base * 2, 45.0)   # puede tener que arrancar Spotify
        if nombre == "ejecutar_tarea":
            return base * max(1, len(self._tareas.get(a.get("nombre"), {}).get("pasos", [])))
        return base

    def ejecutar(self, nombre, argumentos, confirmar=None, confirmada=False):
        t = self._tools.get(nombre)
        if t is None:
            return self._fin(nombre, argumentos, Resultado(
                False, f"No existe la herramienta '{nombre}'. Disponibles: "
                       f"{', '.join(self._tools)}."))
        ok, error, a = validar(argumentos, t["esquema"])
        if not ok:
            return self._fin(nombre, argumentos,
                             Resultado(False, f"Argumentos no válidos: {error}."))
        if nombre in self._h.get("confirmar", []) and not confirmada:
            if confirmar is None:
                return self._fin(nombre, a, Resultado(
                    False, "Esta acción necesita la confirmación del usuario y no se pudo "
                           "pedir; no se ha hecho nada.",
                    directo="No he podido pedirte confirmación, así que no lo hago."))
            try:
                autorizado = bool(confirmar(self.describir(nombre, a)))
            except Exception:  # noqa: BLE001
                autorizado = False
            if not autorizado:
                return self._fin(nombre, a, Resultado(
                    False, "El usuario no ha autorizado la acción; no se ha hecho nada.",
                    directo="Vale, no lo hago."))
        res = _con_limite(lambda: t["funcion"](a), self._limite(nombre, a))
        return self._fin(nombre, a, res)

    # ------------------------------------------------------ carpetas permitidas
    def _raices(self):
        manual = self._h.get("carpetas_permitidas") or []
        if manual:
            return [Path(p).expanduser() for p in manual]
        return list(self.plat.carpetas_usuario().values())

    def _dentro(self, ruta):
        try:
            r = Path(ruta).expanduser().resolve()
        except (OSError, RuntimeError):
            return False
        for base in self._raices():
            try:
                b = base.resolve()
            except (OSError, RuntimeError):
                continue
            if r == b or b in r.parents:
                return True
        return False

    def _resolver_carpeta(self, texto):
        """Devuelve (Path | None, error). Acepta alias (descargas...) o una ruta permitida."""
        t = texto.strip()
        if any(c in t for c in "/\\:") or t.startswith("~"):
            p = Path(t).expanduser()
            if not self._dentro(p):
                return None, "Esa carpeta no está entre las permitidas."
            if not p.is_dir():
                return None, "Esa carpeta no existe."
            return p.resolve(), ""
        alias = next((ALIAS[w] for w in re.findall(r"[a-z0-9]+", sin_acentos(t))
                      if w in ALIAS), None)
        carpetas = self.plat.carpetas_usuario()
        if alias and alias in carpetas and self._dentro(carpetas[alias]):
            return carpetas[alias], ""
        return None, "No reconozco esa carpeta. Opciones: " + ", ".join(sorted(carpetas)) + "."

    # ---------------------------------------------------------- herramientas
    def _abrir_aplicacion(self, a):
        consulta = a["nombre"]
        if limpiar_consulta(consulta) in EXPLORADOR:
            ok, ver, msg = self.plat.abrir_carpeta(None)
            return Resultado(ok, f"Explorador de archivos: {msg}", ver,
                             directo=_directo_abrir(ok, ver, "el explorador de archivos", msg))
        r = self.apps.resolver(consulta)
        if r.entrada is None:
            return Resultado(False, r.motivo, directo=r.motivo)
        e = r.entrada
        ok, ver, msg = self.plat.lanzar(e.orden, procesos=e.procesos)
        return Resultado(ok, f"{e.nombre}: {msg}", ver, directo=_directo_abrir(ok, ver, e.nombre, msg))

    def _abrir_url(self, a):
        url, error = normalizar_url(a["url"])
        if url is None:
            return Resultado(False, error, directo=f"No puedo abrir esa dirección: {error}")
        host = urlsplit(url).hostname
        navegador = self.plat.navegador_para_urls(self._h.get("aplicaciones", {}).get("brave", ""))
        ok, ver, msg = self.plat.abrir_url(url, navegador)
        if ok and ver:
            directo = f"Abriendo {host}."
        elif ok:
            directo = f"He pedido abrir {host}, pero no puedo comprobar que se haya abierto."
        else:
            directo = f"No he podido abrir {host}. {msg}"
        return Resultado(ok, f"{host}: {msg}", ver, directo=directo)

    def _abrir_carpeta(self, a):
        p, error = self._resolver_carpeta(a["carpeta"])
        if p is None:
            return Resultado(False, error, directo=error)
        ok, ver, msg = self.plat.abrir_carpeta(p)
        nombre = p.name or str(p)
        directo = (f"He pedido abrir la carpeta {nombre}; no puedo comprobar que aparezca."
                   if ok else f"No he podido abrir la carpeta {nombre}. {msg}")
        return Resultado(ok, f"Carpeta {nombre}: {msg}", ver, directo=directo)

    def _buscar_archivos(self, a):
        palabras = sin_acentos(a["texto"]).split()
        if not palabras:
            return Resultado(False, "Dime qué nombre buscar.", directo="Dime qué nombre buscar.")
        if a.get("carpeta"):
            p, error = self._resolver_carpeta(a["carpeta"])
            if p is None:
                return Resultado(False, error, directo=error)
            raices = [p]
        else:
            raices = [r for r in self._raices() if r.is_dir()]
        if not raices:
            msg = "No hay carpetas permitidas disponibles para buscar."
            return Resultado(False, msg, directo=msg)
        res, truncado = self._recorrer(raices, palabras)
        if not res:
            corte = " (La búsqueda se cortó por tiempo.)" if truncado else ""
            return Resultado(True, "No he encontrado nada con ese nombre." + corte, True,
                             {"resultados": []}, directo="No he encontrado nada con ese nombre." + corte)
        mas = " (puede haber más)" if truncado else ""
        if len(res) == 1:
            directo = f"Está en {res[0]['ruta']}."
        else:
            nombres = ", ".join(Path(x["ruta"]).name for x in res[:5])
            directo = (f"He encontrado {len(res)}{mas}: {nombres}. "
                       f"La primera está en {Path(res[0]['ruta']).parent}.")
        return Resultado(True, f"He encontrado {len(res)} resultado(s){mas}.", True,
                         {"resultados": res}, directo=directo)

    def _recorrer(self, raices, palabras):
        """Búsqueda por nombre, de lo más cercano a lo más profundo. Solo lectura."""
        inicio = time.monotonic()
        res, vistos, truncado = [], 0, False
        cola = deque(raices)
        while cola and not truncado:
            carpeta = cola.popleft()
            try:
                with os.scandir(carpeta) as it:
                    entradas = list(it)
            except OSError:
                continue
            for e in entradas:
                vistos += 1
                if vistos > self.max_entradas or time.monotonic() - inicio > self.limite_busqueda_s:
                    truncado = True
                    break
                nombre = e.name
                if nombre.startswith(".") or nombre.lower() in IGNORAR:
                    continue
                try:
                    es_dir = e.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if es_dir:
                    cola.append(Path(e.path))
                limpio = sin_acentos(nombre)
                if all(p in limpio for p in palabras):
                    res.append({"ruta": e.path, "tipo": "carpeta" if es_dir else "archivo"})
                    if len(res) >= self.max_resultados:
                        truncado = True
                        break
        return res, truncado

    def _abrir_spotify(self):
        return self.ejecutar("abrir_aplicacion", {"nombre": "spotify"}, confirmada=True).ok

    def _reproducir_musica(self, a):
        r = self.musica.reproducir(a["cancion"])
        return Resultado(r.ok, r.mensaje, r.verificado, r.datos, directo=r.directo or r.mensaje)

    def _control_musica(self, a):
        r = self.musica.controlar(a["accion"])
        return Resultado(r.ok, r.mensaje, r.verificado, r.datos, directo=r.directo or r.mensaje)

    def _hora_actual(self, a):
        ahora = self.reloj()
        if ahora.tzinfo is None:
            ahora = ahora.astimezone()
        q = sin_acentos(str(a.get("que", "hora")))
        fecha = f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}"
        hora = f"{ahora:%H:%M}"
        inicio = "Es la" if ahora.hour == 1 else "Son las"
        if any(p in q for p in ("ambas", "todo", "dos")):
            return Resultado(True, f"{fecha}, {hora}", True,
                             directo=f"{inicio} {hora} del {fecha}.")
        if "fecha" in q or "dia" in q:
            return Resultado(True, fecha, True, directo=f"Hoy es {fecha}.")
        return Resultado(True, hora, True, directo=f"{inicio} {hora}.")

    def _ejecutar_tarea(self, a):
        nombre = a["nombre"]
        t = self._tareas[nombre]
        partes, todos_verificados = [], True
        for i, paso in enumerate(t["pasos"], 1):
            r = self.ejecutar(paso["herramienta"], paso.get("argumentos", {}), confirmada=True)
            partes.append(f"{i}. {paso['herramienta']}: {'OK' if r.ok else 'ERROR'} - {r.mensaje}")
            todos_verificados = todos_verificados and r.verificado
            if not r.ok:
                return Resultado(False, f"La tarea se detuvo en el paso {i}. " + " | ".join(partes),
                                 directo=f"La tarea «{nombre}» se detuvo en el paso {i}: {r.mensaje}")
        return Resultado(True, "Tarea completada. " + " | ".join(partes), todos_verificados,
                         directo=f"Tarea «{nombre}» completada."
                                 + ("" if todos_verificados else " No he podido comprobar todos los pasos."))


def _directo_abrir(ok, verificado, nombre, msg):
    if ok and verificado:
        return f"Listo, {nombre} está abierto."
    if ok:
        return f"He lanzado {nombre}, pero no he podido comprobar que se haya abierto."
    return f"No he podido abrir {nombre}. {msg}"
