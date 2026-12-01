"""Herramientas que Rem puede usar.

Reglas de seguridad:
  - Rem nunca ejecuta texto libre como comando: solo estas herramientas, con argumentos validados.
  - Las acciones sensibles piden confirmación (config: herramientas > confirmar).
  - Cada herramienta devuelve un Resultado honesto: 'verificado' solo es True si se ha comprobado.
"""
import json
import os
import re
import stat
import threading
import time
from collections import deque
from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from .agenda import Agenda
from .aplicaciones import Catalogo
from .config import DIR_DATOS, guardar, ruta_memoria
from .musica import Musica
from .plataforma import Orden
from .texto import limpiar_consulta, sin_acentos
from . import herramientas_windows as windows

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
_TURNO = ContextVar("turno_herramienta", default=(None, None))
_SOLO_LECTURA = {"hora_actual", "buscar_archivos", "informacion_sistema", "aplicaciones_abiertas",
                 "aplicaciones_instaladas", "aplicacion_activa"}


def consulta_local(nombre, argumentos):
    if nombre == "reproduccion_windows":
        return isinstance(argumentos, dict) and argumentos.get("accion") == "consultar"
    if nombre in ("recordatorios", "temporizadores", "tareas"):
        return isinstance(argumentos, dict) and argumentos.get("operacion") == "listar"
    return nombre in _SOLO_LECTURA or (nombre == "volumen" and isinstance(argumentos, dict)
                                      and argumentos.get("accion") == "consultar")


def riesgo(nombre, argumentos):
    if nombre in ("aplicaciones_abiertas", "aplicacion_activa"):
        return "privacidad"
    if consulta_local(nombre, argumentos):
        return "consulta"
    if nombre == "gestionar_ventana" and argumentos.get("accion") == "cerrar":
        return "sensible"
    if nombre in ("abrir_url", "ejecutar_tarea") or argumentos.get("operacion") in ("cancelar", "eliminar"):
        return "sensible"
    return "reversible"


_BLOQUEADOS = re.compile(
    r"^(?:cmd|powershell.*|pwsh|wt|windowsterminal|conhost|wscript|cscript|mshta|rundll32|regsvr32|"
    r"runas|mmc|regedit|winget|bash|wsl|python.*|py|node|dotnet|msbuild|msiexec|.*setup.*|.*unins.*)$", re.I)
_PRIVADOS = re.compile(r"credencial|credential|password|passwd|contrase|secret|(?:^|[._ -])tokens?(?:$|[._ -])|"
                       r"^id_(?:rsa|dsa|ecdsa|ed25519)|\.(?:pem|key|pfx|p12|kdbx|ppk)$", re.I)
_APPS_WINDOWS = {"calculadora": ("Calculadora", "calc.exe"), "bloc de notas": ("Bloc de notas", "notepad.exe"),
                 "paint": ("Paint", "mspaint.exe")}
_PAQUETES = re.compile(r"(?:Microsoft\.(?:WindowsCalculator|WindowsNotepad|Paint|MSPaint)_8wekyb3d8bbwe|"
                      r"SpotifyAB\.SpotifyMusic_zpdnekdrzrea0)![\w.-]+", re.I)


@dataclass
class Resultado:
    ok: bool
    mensaje: str
    verificado: bool = False
    datos: dict = None
    directo: str = None  # frase corta para el usuario (evita una segunda llamada al modelo)
    fuente: str = None
    consultado_en: str = None
    voz: str = None

    def para_modelo(self):
        d = {"ok": self.ok, "comprobado": self.verificado, "mensaje": self.mensaje}
        if self.datos:
            d["datos"] = self.datos
        salida = json.dumps(d, ensure_ascii=False)
        if len(salida) <= 1500:
            return salida
        return json.dumps({"ok": self.ok, "comprobado": self.verificado,
                           "mensaje": self.mensaje[:600], "datos_recortados": True}, ensure_ascii=False)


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
    if esquema.get("additionalProperties") is False and argumentos.keys() - esquema["properties"].keys():
        return False, "hay argumentos no reconocidos", {}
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
            if esquema.get("additionalProperties") is False and not v.isprintable():
                return False, f"'{nombre}' contiene caracteres de control", {}
            if len(v) > regla.get("maxLength", 500):
                return False, f"'{nombre}' es demasiado largo", {}
            enum = regla.get("enum")
            if enum:
                canon = next((e for e in enum if e.lower() == v.lower()), None)
                if canon is None:
                    return False, f"'{nombre}' debe ser uno de: {', '.join(enum)}", {}
                v = canon
        elif tipo == "integer":
            if isinstance(v, str) and re.fullmatch(r"-?[0-9]{1,12}", v.strip()):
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
    if not t or len(t) > 2000 or "\\" in t or re.search(r"[\s\x00-\x1f\x7f]", t):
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
    if p.username is not None or p.password is not None:
        return None, "No se permiten direcciones con usuario o contraseña."
    host = p.hostname or ""
    if not host or ("." not in host and host != "localhost"):
        return None, "No parece una dirección web válida (¿falta el dominio?)."
    del puerto
    return t, ""


def _con_limite(funcion, segundos, privado=False):
    """Ejecuta la función en un hilo con tiempo máximo; los errores no tumban a Rem."""
    caja = {}

    def trabajo():
        try:
            caja["r"] = funcion()
        except Exception as e:  # noqa: BLE001 - cualquier fallo se convierte en un Resultado
            caja["e"] = e

    contexto = copy_context()
    t = threading.Thread(target=lambda: contexto.run(trabajo), daemon=True)
    t.start()
    t.join(segundos)
    if t.is_alive():
        return Resultado(False, f"La acción tardó más de {segundos:g} s; sigue en segundo plano "
                                "y no puedo asegurar que termine bien.",
                         directo="Esto está tardando demasiado y no puedo asegurar que termine bien.")
    if "e" in caja:
        if privado:
            return Resultado(False, "Windows o la aplicación no pudo completar la consulta.",
                             directo="No he podido completar la consulta.")
        return Resultado(False, f"Error inesperado: {type(caja['e']).__name__}: {caja['e']}",
                         directo="Ha fallado algo inesperado y no he podido hacerlo.")
    return caja["r"]


class Registro:
    def __init__(self, cfg, plat, acciones=None, reloj=None, datos_dir=None, control_musica=None, *,
                 seguro=None, guardar_config=guardar):
        self.cfg = cfg
        self.plat = plat
        self.acciones = acciones
        self.seguro = plat.sistema == "windows" if seguro is None else seguro
        self.guardar_config = guardar_config
        self.reloj = reloj or datetime.now
        self.avisos = []
        self.limite_busqueda_s = 5.0
        self.max_resultados = 10
        self.max_entradas = 60000
        self._tools = {}
        self._tareas = {}
        self.apps = Catalogo(plat, cfg["herramientas"])
        self.agenda = Agenda(ruta_memoria(cfg, datos_dir or DIR_DATOS), lambda: self.reloj().timestamp())
        self.musica = Musica(cfg.get("musica", {}), self._abrir_spotify, datos_dir or DIR_DATOS, control_musica)
        self._registrar_basicas()
        if self.seguro and plat.sistema == "windows":
            self._registrar_windows()
        if self.seguro:
            self._registrar_agenda()
            self._anadir("no_molestar", "Activa o desactiva el silencio de RemIA.",
                         {"activo": {"type": "boolean"}}, ["activo"], self._no_molestar)
            self._anadir("perfil_avatar", "Cambia el perfil de rendimiento de RemIA.",
                         {"perfil": {"enum": ["equilibrado", "gaming", "bajo"]}}, ["perfil"],
                         self._perfil_avatar)
        self._registrar_tareas()

    @property
    def _h(self):
        return self.cfg["herramientas"]

    # ------------------------------------------------------------ registro
    def _anadir(self, nombre, descripcion, propiedades, requeridos, funcion):
        esquema = {"type": "object", "properties": propiedades, "required": requeridos}
        if self.seguro:
            esquema["additionalProperties"] = False
        self._tools[nombre] = {
            "descripcion": descripcion, "funcion": funcion,
            "esquema": esquema}

    def permitido(self, nombre):
        return self._h.get("permisos", {}).get(nombre, True) is True

    def nombres(self):
        return list(self._tools)

    def validar_paso(self, nombre, argumentos):
        herramienta = self._tools.get(nombre)
        if herramienta is None:
            return False
        return validar(argumentos, herramienta["esquema"])[0]

    def _no_molestar(self, a):
        personaje = dict(self.cfg["personaje"], silencio=a["activo"])
        self.guardar_config(dict(self.cfg, personaje=personaje))
        self.cfg["personaje"] = personaje
        return Resultado(True, "Modo no molestar de RemIA " + ("activado." if a["activo"] else "desactivado."), True)

    def _perfil_avatar(self, a):
        rendimiento = dict(self.cfg["rendimiento"], perfil=a["perfil"])
        self.guardar_config(dict(self.cfg, rendimiento=rendimiento))
        self.cfg["rendimiento"] = rendimiento
        return Resultado(True, f"Perfil de rendimiento cambiado a {a['perfil'].replace('_', ' ')}.", True)

    def esquemas_consulta(self):
        return [e for e in self.esquemas() if consulta_local(e["function"]["name"], {})]

    def ordenes_directas(self, texto):
        if not self.seguro or len(texto) > 1600:
            return []
        partes = re.split(r"\s+(?:y\s+luego|y\s+después|y|luego|después)\s+(?=(?:abre|cierra|minimiza|maximiza|restaura|"
                          r"baja|sube|pon|fija|ajusta|silencia|pausa|reanuda|activa|desactiva|"
                          r"reproduce|siguiente|crea|completa|cancela)\b)", texto.strip(), flags=re.I)
        if len(partes) > 8:
            return []
        ordenes = [self.orden_directa(p) for p in partes]
        return ordenes if all(ordenes) else []

    def esquemas(self):
        """Lista de herramientas en el formato que entiende Ollama."""
        return [{"type": "function", "function": {
            "name": n, "description": t["descripcion"], "parameters": t["esquema"]}}
            for n, t in self._tools.items() if not self.seguro or self.permitido(n)]

    def _registrar_windows(self):
        def opciones(*valores):
            return {"type": "string", "enum": list(valores)}

        self._anadir("informacion_sistema", "Consulta hardware local: CPU, GPU, RAM, temperaturas y discos.",
                     {}, [], self._informacion_sistema)
        self._anadir("aplicaciones_abiertas", "Enumera aplicaciones con ventanas abiertas, con autorización.",
                     {}, [], self._aplicaciones_abiertas)
        self._anadir("gestionar_ventana", "Minimiza, maximiza o restaura una ventana por título o aplicación exactos.",
                     {"accion": opciones("minimizar", "maximizar", "restaurar", "cerrar"),
                      "objetivo": {"type": "string", "maxLength": 256}},
                     ["accion", "objetivo"], self._gestionar_ventana)
        self._anadir("volumen", "Consulta o cambia el volumen maestro de Windows, de 0 a 100.",
                     {"accion": opciones("consultar", "fijar", "silenciar", "activar", "subir", "bajar"),
                      "nivel": {"type": "integer", "minimum": 0, "maximum": 100}}, ["accion"], self._volumen)
        self._anadir("control_multimedia", "Envía una tecla multimedia de Windows al reproductor actual.",
                     {"accion": opciones("alternar", "siguiente", "anterior")}, ["accion"], self._multimedia)
        self._anadir("reproduccion_windows", "Controla y verifica la sesión multimedia actual de Windows.",
                     {"accion": opciones("consultar", "reproducir", "pausar", "siguiente", "anterior")},
                     ["accion"], self._reproduccion)
        self._anadir("aplicacion_activa", "Identifica la aplicación con foco.", {}, [], self._aplicacion_activa)
        self._anadir("aplicaciones_instaladas", "Muestra aplicaciones del catálogo local.", {}, [],
                     self._aplicaciones_instaladas)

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

    def _registrar_agenda(self):
        for nombre, tipo, operaciones, extra in (
            ("tareas", "tarea", ["crear", "editar", "listar", "completar", "eliminar"], {
                "cuando": {"maxLength": 40}, "zona": {"maxLength": 80},
                "prioridad": {"enum": ["baja", "normal", "alta"]}, "proyecto": {"maxLength": 80},
            }),
            ("recordatorios", "recordatorio", ["crear", "editar", "listar", "cancelar"], {
                "cuando": {"maxLength": 40}, "zona": {"maxLength": 80},
                "segundos": {"type": "integer", "minimum": 1, "maximum": 604800},
                "repetir": {"type": "integer", "minimum": 0, "maximum": 365},
            }),
            ("temporizadores", "temporizador", ["crear", "editar", "listar", "cancelar"], {
                "segundos": {"type": "integer", "minimum": 1, "maximum": 604800},
            }),
        ):
            props = {"operacion": {"enum": operaciones}, "texto": {"maxLength": 200},
                     "id": {"type": "integer", "minimum": 1, "maximum": 2**63 - 1}, **extra}
            self._anadir(nombre, f"Gestiona {nombre} en la agenda local.", props, ["operacion"],
                         lambda a, n=nombre, t=tipo: self._cambiar_agenda(n, t, a))

    def _cambiar_agenda(self, nombre, tipo, a):
        try:
            dato = self.agenda.cambiar(tipo, a, lambda: self._vigente(nombre))
        except ValueError as e:
            return Resultado(False, str(e))
        if a["operacion"] == "listar":
            lineas = []
            for f in dato:
                vence = f["vence"]
                fecha = f" · {datetime.fromtimestamp(vence):%d/%m/%Y %H:%M:%S}" if vence is not None else ""
                detalle = f" · prioridad {f['prioridad']}" if tipo == "tarea" else ""
                proyecto = f" · {f['proyecto']}" if f["proyecto"] else ""
                lineas.append(f"{f['id']}. {f['texto']}{fecha}{detalle}{proyecto}")
            msg = "\n".join(lineas) or f"No hay {nombre} pendientes."
            return Resultado(True, msg, True, {"entradas": dato})
        verbo = dict(crear="guardado", editar="actualizado", cancelar="cancelado",
                     completar="completado", eliminar="eliminado")[a["operacion"]]
        msg = f"{tipo.capitalize()} {dato} {verbo if tipo != 'tarea' else verbo[:-1] + 'a'}."
        if tipo != "tarea" and a["operacion"] == "crear":
            msg += " Si RemIA está cerrada o el equipo apagado, el aviso se recuperará al volver a abrirla."
        return Resultado(True, msg, True, {"id": dato})

    @staticmethod
    def _orden_agenda(t):
        if m := re.fullmatch(r"(?:lista|muestra|consulta) (?:los |las )?(recordatorios|temporizadores|tareas)(?: pendientes)?", t, re.I):
            return m[1].casefold(), {"operacion": "listar"}
        if m := re.fullmatch(r"(cancela|completa|elimina) (?:el |la )?(recordatorio|temporizador|tarea) #?(\d{1,18})", t, re.I):
            op = {"cancela": "cancelar", "completa": "completar", "elimina": "eliminar"}[m[1].casefold()]
            return m[2].casefold() + "s", {"operacion": op, "id": int(m[3])}
        if m := re.fullmatch(r"(?:edita|cambia) (?:el |la )?(recordatorio|temporizador|tarea) #?(\d{1,18})[: ]+(.{1,360})", t, re.I):
            nombre = m[1].casefold() + "s"
            campos = {}
            for campo in re.split(r"\s*;\s*", m[3]):
                clave, separador, dato = campo.partition("=")
                clave, dato = clave.strip().casefold(), dato.strip()
                if separador != "=" or clave in campos or not dato:
                    return nombre, {"operacion": "editar", "id": int(m[2]), "invalido": True}
                campos[clave] = dato
            return nombre, dict(campos, operacion="editar", id=int(m[2]))
        if m := re.fullmatch(r"(?:crea|pon|inicia) (?:un )?temporizador (?:de |en )?(\d{1,7}) (segundos?|minutos?|horas?)(?: para (.{1,200}))?", t, re.I):
            escala = {"s": 1, "m": 60, "h": 3600}[m[2][0].casefold()]
            return "temporizadores", {"operacion": "crear", "segundos": int(m[1]) * escala,
                                      "texto": m[3] or "Temporizador"}
        if m := re.fullmatch(r"recu[eé]rdame (.{1,200}?) en (\d{1,7}) (segundos?|minutos?|horas?)", t, re.I):
            escala = {"s": 1, "m": 60, "h": 3600}[m[3][0].casefold()]
            return "recordatorios", {"operacion": "crear", "texto": m[1], "segundos": int(m[2]) * escala}
        if m := re.fullmatch(r"(?:recuérdame|recuerdame) (.{1,200}?) ((?:hoy |mañana |pasado mañana |\d{4}-\d{2}-\d{2}[T ]).+?)"
                             r"(?: zona ([\w/+-]{1,80}))?(?: (cada día|cada semana))?", t, re.I):
            argumentos = {"operacion": "crear", "texto": m[1], "cuando": m[2],
                          "repetir": {"cada día": 1, "cada semana": 7}.get((m[4] or "").casefold(), 0)}
            if m[3]:
                argumentos["zona"] = m[3]
            return "recordatorios", argumentos
        if m := re.fullmatch(r"(?:crea|añade|agrega) (?:una )?tarea[: ]+(.{1,200}?)"
                             r"(?: ; proyecto (.{1,80}?))?(?: ; prioridad (alta|normal|baja))?(?: ; (?:para )?(.{1,40}))?", t, re.I):
            return "tareas", {k: v for k, v in zip(("operacion", "texto", "proyecto", "prioridad", "cuando"),
                                                   ("crear", *m.groups())) if v is not None}
        return None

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
        if self.seguro:
            if nombre == "abrir_aplicacion":
                return f"¿Abrir {a['destino'][0]}?"
            if nombre == "gestionar_ventana":
                v = a["ventana"]
                pregunta = f"¿{a['accion'].capitalize()} la ventana «{v['titulo']}» ({v['aplicacion']})?"
                return pregunta + (" Comprueba si hay cambios sin guardar." if a["accion"] == "cerrar" else "")
            if nombre == "abrir_url":
                return f"¿Abrir esta dirección en el navegador?\n{a['url']}"
            if nombre == "volumen":
                if a["accion"] == "fijar":
                    return f"¿Cambiar el volumen de Windows al {a['nivel']} %?"
                if a["accion"] in ("subir", "bajar"):
                    return f"¿{a['accion'].capitalize()} el volumen de Windows 10 puntos?"
                return "¿Silenciar Windows?" if a["accion"] == "silenciar" else "¿Reactivar el sonido de Windows?"
            if nombre == "ejecutar_tarea":
                return f"¿Iniciar la tarea «{a['nombre']}»? Podrás confirmar cada acción por separado."
        if nombre == "ejecutar_tarea":
            t = self._tareas.get(a.get("nombre"), {})
            pasos = "; ".join(
                f"{p['herramienta']}({', '.join(f'{k}={v}' for k, v in p.get('argumentos', {}).items())})"
                for p in t.get("pasos", []))
            return (f"Rem quiere ejecutar la tarea «{a.get('nombre')}» "
                    f"({t.get('descripcion', '')}). Pasos: {pasos}")
        return f"Rem quiere usar «{nombre}»({', '.join(f'{k}={v}' for k, v in a.items())})"

    def orden_directa(self, texto):
        if not self.seguro:
            return None
        t = texto.strip().lstrip("¿¡").strip()
        t = re.sub(r"(?:,? por favor)[.!?]*$", "", t, flags=re.I)
        if re.fullmatch(r"(?:abre|abrir) https?://\S+", t, re.I):
            return "abrir_url", {"url": t.split(maxsplit=1)[1]}
        t = t.rstrip(".!?").rstrip()
        if m := re.fullmatch(r"(?:abre|abrir) ((?:[\w-]+\.)+[a-z]{2,}(?:/\S*)?)", t, re.I):
            if not m[1].casefold().endswith((".exe", ".lnk", ".cmd", ".bat", ".ps1", ".msi")):
                return "abrir_url", {"url": m[1]}
        if agenda := self._orden_agenda(t):
            return agenda
        n = sin_acentos(t)
        if m := re.fullmatch(r"ejecuta (?:la )?tarea ([a-z0-9_]{1,40})", n):
            if m[1] in self._tareas:
                return "ejecutar_tarea", {"nombre": m[1]}
        if m := re.fullmatch(r"(activa|desactiva) (?:el modo )?no molestar", n):
            return "no_molestar", {"activo": m[1] == "activa"}
        if m := re.fullmatch(r"(?:activa|pon) (?:el )?perfil (equilibrado|gaming|bajo consumo)", n):
            return "perfil_avatar", {"perfil": m[1].split()[0]}
        if m := re.fullmatch(r"(?:busca|buscar) (?:el )?archivo (.{1,100}?)(?: en (documentos|descargas|escritorio|imágenes|música|vídeos))?", t, re.I):
            return "buscar_archivos", dict(texto=m[1], **({"carpeta": m[2]} if m[2] else {}))
        if m := re.fullmatch(r"(?:abre|abrir) (?:mi |la )?carpeta(?: de)? (.{1,260})", t, re.I):
            return "abrir_carpeta", {"carpeta": m[1]}
        if m := re.fullmatch(r"(?:abre|abrir) (?:(?:mis|mi|las|los|el) )?([\w-]{1,40})", t, re.I):
            carpeta = sin_acentos(m[1])
            if carpeta in ALIAS or carpeta in self._h.get("alias_carpetas", {}):
                return "abrir_carpeta", {"carpeta": m[1]}
        if m := re.fullmatch(r"(?:abre|abrir) (?:la |el )?([\w. +()-]{1,80})", t, re.I):
            return "abrir_aplicacion", {"nombre": m[1]}
        if self.plat.sistema != "windows":
            return None
        if n in {"aplicacion activa", "que aplicacion esta activa", "que ventana esta activa"}:
            return "aplicacion_activa", {}
        if n in {"aplicaciones instaladas", "lista las aplicaciones instaladas", "muestra las aplicaciones instaladas"}:
            return "aplicaciones_instaladas", {}
        if n in {"informacion del sistema", "estado del hardware", "informacion de mi equipo",
                 "rendimiento del equipo", "recursos del equipo", "rendimiento del sistema",
                 "temperaturas del equipo", "cuanta ram tengo", "espacio en disco"}:
            return "informacion_sistema", {}
        if n in {"aplicaciones abiertas", "que aplicaciones estan abiertas", "lista las aplicaciones abiertas",
                 "muestra las ventanas abiertas", "que ventanas estan abiertas"}:
            return "aplicaciones_abiertas", {}
        if n in {"que volumen tengo", "volumen actual", "cual es el volumen", "consulta el volumen"}:
            return "volumen", {"accion": "consultar"}
        if m := re.fullmatch(r"(?:pon|fija|ajusta|sube|baja) (?:el )?volumen (?:de windows )?(?:al? )?(\d{1,3})(?:\s*(?:%|por ciento))?", n):
            return "volumen", {"accion": "fijar", "nivel": int(m[1])}
        if m := re.fullmatch(r"(sube|baja) (?:el )?volumen", n):
            return "volumen", {"accion": "subir" if m[1] == "sube" else "bajar"}
        if n in {"silencia windows", "silencia el volumen", "activa el sonido de windows", "reactiva el sonido"}:
            return "volumen", {"accion": "silenciar" if n.startswith("silencia") else "activar"}
        if m := re.fullmatch(r"(minimiza|maximiza|restaura|cierra) (?:la )?ventana (?:de )?(.{1,256})", t, re.I):
            if m[1].casefold() == "cierra":
                return "gestionar_ventana", {"accion": "cerrar", "objetivo": m[2].strip(' «»"')}
            return "gestionar_ventana", {"accion": m[1].lower() + "r", "objetivo": m[2].strip(' «»"')}
        if m := re.fullmatch(r"cierra ([\w. +()-]{1,80})", t, re.I):
            return "gestionar_ventana", {"accion": "cerrar", "objetivo": m[1]}
        if n in {"pausa o reanuda la reproduccion", "alterna la reproduccion"}:
            return "control_multimedia", {"accion": "alternar"}
        for accion, frases in {
            "reproducir": {"reproduce", "reanuda", "reanuda la reproduccion", "continua la reproduccion"},
            "pausar": {"pausa", "pausa la reproduccion"},
            "siguiente": {"siguiente cancion", "siguiente pista"},
            "anterior": {"cancion anterior", "pista anterior"},
            "consultar": {"que esta sonando", "que suena", "reproduccion actual"},
        }.items():
            if n in frases:
                return "reproduccion_windows", {"accion": accion}
        return None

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

    def ejecutar(self, nombre, argumentos, confirmar=None, confirmada=False, cancelacion=None):
        t = self._tools.get(nombre)
        if t is None:
            return self._fin(nombre, argumentos, Resultado(
                False, f"No existe la herramienta '{nombre}'. Disponibles: "
                       f"{', '.join(self._tools)}."))
        ok, error, a = validar(argumentos, t["esquema"])
        if not ok:
            return self._fin(nombre, argumentos,
                             Resultado(False, f"Argumentos no válidos: {error}."))
        if self.seguro:
            return self._fin(nombre, a, self._ejecutar_seguro(nombre, a, t["funcion"], confirmar, cancelacion))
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

    def _ejecutar_seguro(self, nombre, a, funcion, confirmar, cancelacion):
        denegado = Resultado(False, "Permiso desactivado para esta herramienta.",
                             directo="Esta herramienta está desactivada en Ajustes.")
        cancelado = Resultado(False, "Acción cancelada.", directo="Acción cancelada.")
        lectura = consulta_local(nombre, a)

        def bloqueo():
            if cancelacion and cancelacion.cancelada:
                return cancelado
            if not self.permitido(nombre):
                return denegado
            if not lectura and self._h.get("acciones_activas", True) is not True:
                return Resultado(False, "Las acciones de escritorio están desactivadas en Ajustes.")
            return None

        if res := bloqueo():
            return res
        if nombre == "volumen" and ((a["accion"] == "fijar") != ("nivel" in a)):
            return Resultado(False, "El nivel de 0 a 100 solo se indica al fijar el volumen.",
                             directo="Para fijar el volumen, dime un número entre 0 y 100.")
        if nombre == "abrir_url":
            url, error = normalizar_url(a["url"])
            if not url:
                return Resultado(False, error, directo=error)
            a = {"url": url}
        if nombre == "abrir_carpeta":
            ruta, error = self._resolver_carpeta(a["carpeta"], abrir=True)
            if ruta is None:
                return Resultado(False, error, directo=error)
            a = {"carpeta": str(ruta)}
        if nombre == "gestionar_ventana":
            objetivo = a["objetivo"].casefold()
            halladas = _con_limite(lambda: [v for v in windows.ventanas()
                                           if objetivo in (v["titulo"].casefold(), v["aplicacion"].casefold())],
                                   3, privado=True)
            if isinstance(halladas, Resultado):
                return halladas
            if len(halladas) != 1:
                msg = ("Hay varias ventanas. Indica el título exacto." if halladas
                       else "No encuentro esa ventana. Pide la lista de aplicaciones abiertas.")
                return Resultado(False, msg, directo=msg)
            a = dict(a, ventana=halladas[0])
        if nombre == "abrir_aplicacion":
            destino = _con_limite(lambda: self._destino_aplicacion(a["nombre"]), self._limite(nombre, a), privado=True)
            if isinstance(destino, Resultado):
                return destino
            a = dict(a, destino=destino)
        if riesgo(nombre, a) != "consulta" or nombre in self._h.get("confirmar", []):
            if res := bloqueo():
                return res
            try:
                autorizado = confirmar is not None and confirmar(self.describir(nombre, a)) is True
            except Exception:
                autorizado = False
            if not autorizado:
                return cancelado

        def ejecutar():
            if res := bloqueo():
                return res
            return funcion(a)

        contexto = _TURNO.set((confirmar, cancelacion))
        try:
            # Los pasos de una tarea tienen sus propias confirmaciones y tiempos.
            if nombre == "ejecutar_tarea":
                return ejecutar()
            return _con_limite(ejecutar, self._limite(nombre, a), privado=True)
        finally:
            _TURNO.reset(contexto)

    # ------------------------------------------------------ carpetas permitidas
    def _raices(self):
        manual = self._h.get("carpetas_permitidas") or []
        if self.seguro:
            raices = [Path(p) for p in manual if isinstance(p, str)]
            if self.plat.sistema != "windows" and not raices:
                return list(self.plat.carpetas_usuario().values())
            return [p for p in raices if self.raiz_valida(p)]
        if manual:
            return [Path(p).expanduser() for p in manual]
        return list(self.plat.carpetas_usuario().values())

    @staticmethod
    def raiz_valida(ruta):
        try:
            if not ruta.is_absolute() or str(ruta).startswith(("//", "\\\\")) or ruta == Path(ruta.anchor):
                return False
            real = ruta.resolve(strict=True)
            return (real == ruta and real.is_dir()
                    and all(not p.startswith(".") and p.lower() not in IGNORAR | {"windows", "programdata"}
                            and not _PRIVADOS.search(p) for p in real.parts[1:]))
        except (OSError, ValueError, RuntimeError):
            return False

    def _dentro(self, ruta, raices=None):
        try:
            r = Path(ruta).expanduser().resolve()
        except (OSError, RuntimeError):
            return False
        for base in self._raices() if raices is None else raices:
            try:
                b = base.resolve()
            except (OSError, RuntimeError):
                continue
            if r == b or b in r.parents:
                return True
        return False

    def _resolver_carpeta(self, texto, abrir=False):
        """Devuelve (Path | None, error). Acepta alias (descargas...) o una ruta permitida."""
        t = texto.strip()
        alias_personal = self._h.get("alias_carpetas", {}).get(sin_acentos(t))
        if isinstance(alias_personal, str):
            t = alias_personal
        carpetas = self.plat.carpetas_usuario()
        raices = self._raices()
        if abrir and self.seguro and not alias_personal and not self._h.get("carpetas_permitidas"):
            raices = [p for p in carpetas.values() if self.raiz_valida(p)]
        if any(c in t for c in "/\\:") or t.startswith("~"):
            p = Path(t).expanduser()
            if not self._dentro(p, raices):
                return None, "Esa carpeta no está entre las permitidas."
            if not p.is_dir():
                return None, "Esa carpeta no existe."
            return p.resolve(), ""
        alias = next((ALIAS[w] for w in re.findall(r"[a-z0-9]+", sin_acentos(t))
                      if w in ALIAS), None)
        if alias and alias in carpetas and self._dentro(carpetas[alias], raices):
            return carpetas[alias], ""
        return None, "No reconozco esa carpeta. Opciones: " + ", ".join(sorted(carpetas)) + "."

    # ---------------------------------------------------------- herramientas
    def _destino_aplicacion(self, consulta):
        clave = limpiar_consulta(consulta)
        consulta = self._h.get("alias_aplicaciones", {}).get(clave, consulta)
        clave = limpiar_consulta(consulta)
        if clave in EXPLORADOR:
            return "el Explorador de archivos", None, ()
        if self.plat.sistema == "windows" and clave in _APPS_WINDOWS:
            nombre, exe = _APPS_WINDOWS[clave]
            ruta = windows._sistema() / exe
            if ruta.is_file():
                procesos = {"calc.exe": ("calculatorapp.exe", "calculator.exe", "win32calc.exe"),
                            "mspaint.exe": ("paintapp.exe",)}.get(exe, ())
                return nombre, Orden(comando=[str(ruta)]), procesos + (exe,)
        if self.plat.sistema == "windows" and clave in {"discord", "spotify"} and os.environ.get("LOCALAPPDATA"):
            local = Path(os.environ["LOCALAPPDATA"])
            if clave == "discord":
                rutas = sorted((local / "Discord").glob("app-*/Discord.exe"), reverse=True)
            else:
                rutas = [Path(os.environ.get("APPDATA", str(local))) / "Spotify/Spotify.exe"]
            ruta = next((p for p in rutas if p.is_file()), None)
            if ruta:
                return clave.capitalize(), Orden(comando=[str(ruta)]), (ruta.name,)
        r = self.apps.resolver(consulta)
        if r.entrada is None:
            return Resultado(False, r.motivo, directo=r.motivo)
        e = r.entrada
        if clave != limpiar_consulta(e.nombre) and not any(clave == limpiar_consulta(a) for a in e.alias):
            msg = "Indica el nombre exacto de la aplicación o un alias autorizado."
            return Resultado(False, msg, directo=msg)
        if self.plat.sistema == "windows":
            orden = e.orden
            destino = orden.startfile or ""
            appid = destino.removeprefix("shell:AppsFolder\\")
            reconocido = (appid != destino and _PAQUETES.fullmatch(appid)) or destino == "steam://open/main"
            permitidas = {limpiar_consulta(n) for n in self._h.get("aplicaciones_autorizadas", [])
                          if isinstance(n, str)}
            nombre_exacto = limpiar_consulta(e.nombre)
            if (appid != destino and clave == nombre_exacto and nombre_exacto in permitidas
                    and re.fullmatch(r"[a-z0-9][a-z0-9_.!{}-]{0,255}", appid, re.I)
                    and not _BLOQUEADOS.fullmatch(nombre_exacto.replace(" ", ""))
                    and not any(_BLOQUEADOS.fullmatch(p) for p in re.split(r"[.!]", appid))):
                reconocido = True
            if orden.comando and len(orden.comando) == 1:
                p = Path(orden.comando[0]).resolve()
                reconocido = (p.is_file() and p.suffix.lower() == ".exe"
                               and not str(p).startswith(("//", "\\\\")) and not _BLOQUEADOS.fullmatch(p.stem))
                if reconocido:
                    orden = Orden(comando=[str(p)])
            if not reconocido:
                msg = "Ese lanzador no está autorizado. Puedes configurar la ruta directa al .exe de una aplicación conocida."
                return Resultado(False, msg, directo=msg)
            return e.nombre, orden, tuple(e.procesos)
        return e.nombre, e.orden, tuple(e.procesos)

    def _abrir_aplicacion(self, a):
        if self.seguro:
            nombre, orden, procesos = a["destino"]
            ok, ver, msg = (self.plat.lanzar(orden, procesos=procesos) if orden
                            else self.plat.abrir_carpeta(None))
            return Resultado(ok, f"{nombre}: {msg}", ver, directo=_directo_abrir(ok, ver, nombre, msg))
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
        navegador = (None if self.seguro else
                     self.plat.navegador_para_urls(self._h.get("aplicaciones", {}).get("brave", "")))
        ok, ver, msg = self.plat.abrir_url(url, navegador)
        if ok and ver:
            directo = f"Abriendo {host}."
        elif ok:
            directo = f"He pedido abrir {host}, pero no puedo comprobar que se haya abierto."
        else:
            directo = f"No he podido abrir {host}. {msg}"
        return Resultado(ok, f"{host}: {msg}", ver, directo=directo)

    def _abrir_carpeta(self, a):
        p, error = self._resolver_carpeta(a["carpeta"], abrir=True)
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
        _, cancelacion = _TURNO.get()
        if cancelacion and cancelacion.cancelada:
            return Resultado(False, "Acción cancelada.", directo="Acción cancelada.")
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
        res, vistos = [], 0
        cola = deque(raices)
        _, cancelacion = _TURNO.get()
        while cola:
            carpeta = cola.popleft()
            if self.seguro and not self._dentro(carpeta):
                continue
            try:
                with os.scandir(carpeta) as it:
                    for e in it:
                        vistos += 1
                        if (vistos > self.max_entradas or time.monotonic() - inicio > self.limite_busqueda_s
                                or (cancelacion and cancelacion.cancelada)):
                            return res, True
                        nombre = e.name
                        if nombre.startswith(".") or nombre.lower() in IGNORAR:
                            continue
                        try:
                            if self.seguro:
                                info = e.stat(follow_symlinks=False)
                                if (_PRIVADOS.search(nombre) or stat.S_ISLNK(info.st_mode)
                                        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                                    continue
                                es_dir = stat.S_ISDIR(info.st_mode)
                            else:
                                es_dir = e.is_dir(follow_symlinks=False)
                        except OSError:
                            continue
                        if es_dir:
                            cola.append(Path(e.path))
                        if all(p in sin_acentos(nombre) for p in palabras):
                            res.append({"ruta": e.path, "tipo": "carpeta" if es_dir else "archivo"})
                            if len(res) >= self.max_resultados:
                                return res, True
            except OSError:
                continue
        return res, False

    def _abrir_spotify(self):
        if self.seguro:
            confirmar, cancelacion = _TURNO.get()
            return self.ejecutar("abrir_aplicacion", {"nombre": "spotify"},
                                 confirmar=confirmar, cancelacion=cancelacion).ok
        return self.ejecutar("abrir_aplicacion", {"nombre": "spotify"}, confirmada=True).ok

    def _informacion_sistema(self, a):
        d = windows.inventario()
        cpu = ", ".join(d["cpu"]) or "sin identificar"
        gpu = ", ".join(d["gpu"]) or "sin identificar"
        discos = ", ".join(f"{u['unidad']} {u['libre_gib']:g} de {u['total_gib']:g} GiB libres" for u in d["discos"])
        grados = ", ".join(f"{g['gpu']} a {g['c']:g} °C"
                           + (f", {g['carga_pct']} % de uso" if g["carga_pct"] is not None else "")
                           + (f", {g['vram_usada_mib']} de {g['vram_mib']} MiB de VRAM usados"
                              if g["vram_usada_mib"] is not None and g["vram_mib"] is not None else "")
                           for g in d["temperaturas_gpu"])
        zonas = ", ".join(f"{c:g} °C" for c in d["zonas_acpi_c"])
        carga = f" ({d['cpu_carga_pct']:g} % de uso)" if d["cpu_carga_pct"] is not None else ""
        msg = (f"CPU: {cpu}{carga}. GPU: {gpu}. "
               f"RAM: {d['ram_disponible_mib'] / 1024:.1f} de {d['ram_total_mib'] / 1024:.1f} GiB disponibles. "
               f"Discos: {discos or 'sin datos'}. Temperaturas: {grados or 'GPU sin lectura'}; "
               f"CPU sin lectura directa{f', zonas ACPI {zonas}' if zonas else ''}.")
        return Resultado(True, msg, True, d, directo=msg)

    def _aplicaciones_abiertas(self, a):
        encontradas = windows.ventanas()
        nombres = sorted({v["aplicacion"] for v in encontradas}, key=str.casefold)
        apps = ", ".join(nombres[:20])
        msg = f"Aplicaciones con ventanas abiertas: {apps}." if apps else "No hay otras aplicaciones con ventanas abiertas."
        if len(nombres) > 20:
            msg += " Hay más aplicaciones."
        return Resultado(True, msg, True, {"aplicaciones": nombres}, directo=msg)

    def _gestionar_ventana(self, a):
        ok, verificado, msg = windows.cambiar_ventana(a["ventana"], a["accion"])
        return Resultado(ok, msg, verificado, {"accion": a["accion"], "titulo": a["ventana"]["titulo"]}, directo=msg)

    def _aplicacion_activa(self, a):
        hwnd = windows.ventana_activa()
        v = next((v for v in windows.ventanas() if v["id"] == hwnd), None)
        if not v:
            return Resultado(False, "No identifico una aplicación compatible en primer plano.")
        return Resultado(True, f"La aplicación activa es {v['aplicacion']}.", True)

    def _aplicaciones_instaladas(self, a):
        nombres = sorted({e.nombre for e in self.apps.entradas()}, key=str.casefold)
        msg = ", ".join(nombres[:30]) or "No se encontraron aplicaciones."
        if len(nombres) > 30:
            msg += f" y {len(nombres) - 30} más"
        return Resultado(True, msg, True, {"aplicaciones": nombres})

    def _volumen(self, a):
        accion, nivel = a["accion"], a.get("nivel")
        if accion in ("subir", "bajar"):
            valor = windows.volumen("consultar")["nivel"]
            accion, nivel = "fijar", max(0, min(100, valor + (10 if accion == "subir" else -10)))
            if not self._vigente("volumen"):
                return Resultado(False, "Acción cancelada.")
        d = windows.volumen(accion, nivel)
        msg = f"El volumen de Windows está al {d['nivel']} %" + (" y está silenciado." if d["silenciado"] else ".")
        ver = (d["nivel"] == nivel if accion == "fijar"
               else d["silenciado"] == (accion == "silenciar") if accion != "consultar" else True)
        return Resultado(ver, msg, ver, d, directo=msg)

    def _multimedia(self, a):
        windows.multimedia(a["accion"])
        msg = "He enviado la tecla multimedia. Windows no confirmó el estado del reproductor."
        return Resultado(True, msg, False, {"accion": a["accion"]}, directo=msg)

    def _reproduccion(self, a):
        d = windows.reproduccion(a["accion"])
        if not d.get("disponible"):
            return Resultado(False, "Windows no muestra una sesión multimedia compatible.")
        if not d.get("verificado"):
            return Resultado(False, "El reproductor no confirmó el cambio.")
        estado = {"Playing": "En reproducción", "Paused": "En pausa", "Stopped": "Detenida",
                  "Closed": "Cerrada", "Opened": "Abierta", "Changing": "Cambiando"}.get(d.get("estado"))
        pista = " · ".join(" ".join(v.split())[:150] for k in ("titulo", "artista")
                           if isinstance(v := d.get(k), str) and v.strip())
        msg = " · ".join(v for v in (estado, pista) if v) or "Windows no informa del estado ni del título."
        return Resultado(True, msg, True, d)

    def _reproducir_musica(self, a):
        r = self.musica.reproducir(a["cancion"], lambda: self._vigente("reproducir_musica"))
        return Resultado(r.ok, r.mensaje, r.verificado, r.datos, directo=r.directo or r.mensaje)

    def _control_musica(self, a):
        r = self.musica.controlar(a["accion"], lambda: self._vigente("control_musica"))
        return Resultado(r.ok, r.mensaje, r.verificado, r.datos, directo=r.directo or r.mensaje)

    def _vigente(self, nombre):
        _, cancelacion = _TURNO.get()
        return not self.seguro or (self._h.get("acciones_activas", True) is True and self.permitido(nombre)
                                   and not (cancelacion and cancelacion.cancelada))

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
            confirmar, cancelacion = _TURNO.get()
            r = self.ejecutar(paso["herramienta"], paso.get("argumentos", {}), confirmada=True,
                              confirmar=confirmar, cancelacion=cancelacion)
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
