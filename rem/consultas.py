"""Registro de consultas de solo lectura y enrutamiento independiente del LLM."""
import re
import threading
import time
import unicodedata
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from queue import Empty, Queue

from .herramientas import Resultado, validar
from .texto import sin_acentos


class ConsultaError(ValueError):
    """Error que se puede mostrar al usuario."""


@dataclass(frozen=True)
class Herramienta:
    id: str
    descripcion: str
    esquema: dict
    fuente: str
    ejecutar: object
    segundos: float = 3
    internet: bool = False


def texto(maximo, *opciones):
    regla = {"type": "string", "maxLength": maximo}
    if opciones:
        regla["enum"] = opciones
    return regla


def esquema(requeridos=(), **propiedades):
    return dict(type="object", properties=propiedades, required=list(requeridos),
                additionalProperties=False)


class MotorConsultas:
    def __init__(self, cfg, herramientas):
        self.cfg = cfg
        self.herramientas = {h.id: h for h in herramientas}
        self._historial = deque(maxlen=30)
        self._red = deque()
        self._lock = threading.Lock()
        self._trabajadores = threading.BoundedSemaphore(2)

    def registrar(self, *herramientas):
        for herramienta in herramientas:
            if herramienta.id in self.herramientas:
                raise ValueError(f"Herramienta duplicada: {herramienta.id}")
            self.herramientas[herramienta.id] = herramienta

    @property
    def opciones(self):
        return self.cfg.get("consultas", {})

    def permitido(self, nombre):
        return self.opciones.get("permisos", {}).get(nombre, True) is True

    def historial(self):
        with self._lock:
            return list(reversed(self._historial))

    def limpiar(self):
        with self._lock:
            self._historial.clear()

    def ejecutar(self, nombre, argumentos, cancelacion, *, internet=True):
        h = self.herramientas.get(nombre)
        if h is None:
            return Resultado(False, "La herramienta solicitada no existe.")
        if not isinstance(argumentos, dict) or any(v is None or v == "" for v in argumentos.values()):
            valido, error, args = False, "se requiere un objeto con valores no vacíos", {}
        else:
            valido, error, args = validar(argumentos, h.esquema)
        fuente = None
        if cancelacion.cancelada:
            res = Resultado(False, "Consulta cancelada.")
        elif not self.permitido(nombre):
            res = Resultado(False, "Esta herramienta está desactivada en Ajustes.")
        elif h.internet and not (internet and self.opciones.get("internet", False)):
            res = Resultado(False, "El acceso a Internet está desactivado para esta consulta.")
        elif not valido:
            res = Resultado(False, f"Argumentos no válidos: {error}.")
        else:
            res = self._ejecutar(h, args, cancelacion)
            if res.ok:
                fuente = h.fuente
        fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
        res.fuente = fuente
        res.consultado_en = res.consultado_en or fecha
        with self._lock:
            self._historial.append(dict(herramienta=nombre, fuente=fuente, fecha=fecha, ok=res.ok))
        return res

    def autorizar_red(self):
        ahora = time.monotonic()
        limite = max(1, min(120, self.opciones.get("solicitudes_minuto", 12)))
        with self._lock:
            while self._red and ahora - self._red[0] >= 60:
                self._red.popleft()
            if len(self._red) >= limite:
                raise ConsultaError("Se alcanzó el límite de solicitudes a Internet. Prueba dentro de un minuto.")
            self._red.append(ahora)

    def _ejecutar(self, h, args, cancelacion):
        if not self._trabajadores.acquire(blocking=False):
            return Resultado(False, "Hay consultas pendientes. Prueba dentro de un momento.")
        respuestas = Queue(1)
        plazo = time.monotonic() + h.segundos
        detenido = threading.Event()

        def comprobar():
            if cancelacion.cancelada or detenido.is_set():
                raise ConsultaError("Consulta cancelada.")
            restante = plazo - time.monotonic()
            if restante <= 0:
                raise ConsultaError("Se agotó el tiempo de consulta.")
            return restante

        def trabajo():
            try:
                comprobar()
                res = h.ejecutar(args, comprobar)
                comprobar()
            except ConsultaError as e:
                res = Resultado(False, str(e))
            except Exception:
                res = Resultado(False, "No he podido completar la consulta con datos verificables.")
            finally:
                self._trabajadores.release()
            respuestas.put(res)

        try:
            threading.Thread(target=trabajo, daemon=True).start()
        except RuntimeError:
            self._trabajadores.release()
            return Resultado(False, "No he podido iniciar la consulta.")
        try:
            while True:
                try:
                    return respuestas.get(timeout=min(.05, comprobar()))
                except Empty:
                    continue
        except ConsultaError as e:
            detenido.set()
            return Resultado(False, str(e))


def intencion_consulta(frase, anterior=None):
    """Devuelve una llamada exacta, un grupo de candidatos o None."""
    t = unicodedata.normalize("NFC", ' '.join(frase.strip(" ¿¡!?\t\n").split())).rstrip(".")
    n = sin_acentos(t)
    if m := re.fullmatch(r"(?:lee|consulta|resume)(?: la pagina)? (https?://\S+)", n):
        return "pagina_web", {"url": t[m.start(1):]}
    if m := re.fullmatch(r"(?:busca|buscar|buscame) (?:(?:en internet|en la web) |informacion (?:actualizada )?sobre )(.+)", n):
        return "buscar_web", {"consulta": t[m.start(1):], "periodo": "mes" if "actualizada" in n[:m.start(1)] else "todo"}
    if m := re.fullmatch(r"(?:ultimas noticias|que noticias hay) (?:de|sobre) (.+)", n):
        return "buscar_web", {"consulta": t[m.start(1):], "periodo": "mes"}
    if n in {"que proyectos tengo pendientes", "que tareas tengo pendientes", "mis proyectos pendientes"}:
        return "consultar_memoria", {"categoria": "pendiente"}
    if n in {"que preferencias recuerdas", "cuales son mis preferencias", "mis preferencias"}:
        return "consultar_memoria", {"categoria": "preferencia"}
    if re.fullmatch(r"(?:que|cuales) (?:aplicaciones|ventanas) (?:tengo abiertas|estan abiertas|hay abiertas)", n) or n == "aplicaciones abiertas":
        return "aplicaciones_abiertas", {}
    for campo, patron in (
        ("ram", r"cuanta (?:ram|memoria ram)\b"),
        ("gpu", r"(?:que (?:tarjeta grafica|gpu)|cual es mi (?:tarjeta grafica|gpu)|cuanta vram|uso de gpu)\b"),
        ("cpu", r"(?:que (?:procesador|cpu)|cual es mi (?:procesador|cpu)|uso (?:de cpu|del procesador))\b"),
        ("discos", r"(?:cuanto espacio (?:libre|en disco)|espacio en disco)\b"),
        ("bateria", r"(?:cuanta bateria|estado de (?:la )?bateria)\b"),
        ("actividad", r"(?:cuanto tiempo lleva encendido|tiempo de actividad)\b"),
        ("temperaturas", r"temperaturas? (?:del equipo|de la gpu|del procesador)\b"),
        ("sistema", r"(?:que sistema operativo|cual es mi sistema operativo)\b"),
        ("todo", r"(?:informacion (?:del sistema|de mi equipo)|estado del hardware|"
                 r"rendimiento (?:del equipo|del sistema)|recursos del equipo)$"),
    ):
        if re.match(patron, n):
            return "informacion_sistema", {"campo": campo}
    if m := re.fullmatch(r"(?:cuanto (?:tiempo )?falta(?: para| hasta)|tiempo restante hasta) (\d{4}-\d{2}-\d{2})", n):
        return "fecha_hora", {"hasta": m[1]}
    if m := re.fullmatch(r"(?:que (?:hora es|hora hay)|hora) en ([\w/+:_ -]+)", n):
        return "fecha_hora", {"zona": t[m.start(1):]}
    if m := re.fullmatch(r"diferencia(?: horaria| de hora)? entre ([\w/+:_ -]+?) y ([\w/+:_ -]+)", n):
        return "fecha_hora", {"zona": t[m.start(1):m.end(1)], "otra_zona": t[m.start(2):]}
    if n in {"que hora es", "dime la hora", "hora actual", "fecha actual", "que dia es hoy",
             "que fecha es hoy", "que dia es", "que dia de la semana es", "cual es mi zona horaria",
             "en que zona horaria estoy", "fecha y hora"}:
        modo = "zona" if "zona" in n else "ambas" if n == "fecha y hora" else "fecha" if "dia" in n or "fecha" in n else "hora"
        return "fecha_hora", {"modo": modo}
    if m := re.fullmatch(r"(?:calcula(?:r)?|cuanto (?:es|son|da)|convierte|convertir) (?:el )?(.+)", n):
        expresion = t[m.start(1):]
        if n.startswith(("calcula ", "calcular ", "convierte ", "convertir ")) or (
                re.search(r"\d", expresion) and re.match(r"^[\d(.+√-]|^(?:raiz|sqrt|abs|sin|cos|log)\b", m[1])):
            return "calculadora", {"expresion": expresion}
    if re.fullmatch(r"[\d\s.,()+*/^%×÷−-]+", t) and re.search(r"\d.*[+*/^%×÷−-].*\d", t):
        return "calculadora", {"expresion": t}
    meteo = re.match(r"^(?:(?:(?:dime |consulta )la |que |cuanta |cual es la )(?:temperatura|humedad|sensacion termica)"
                     r"(?= (?:actual|ahora|hace|hay|en|tiene|tenemos|exterior|de hoy)\b|$)|"
                     r"que tiempo (?:hace|hara|va a hacer)|"
                     r"(?:va a llover|llovera|hay lluvia|hace viento|hace frio|hace calor|esta lloviendo)|"
                     r"(?:tiempo|pronostico|prevision)(?: meteorologic[oa])? (?:en|de|para|por horas)|"
                     r"(?:que|cuanto|a que velocidad) (?:viento|sopla el viento)|"
                     r"como (?:esta|estara) el (?:clima|tiempo))\b", n)
    if meteo and n.startswith(("hace", "esta lloviendo", "hay lluvia")) and "?" not in frase:
        meteo = None
    continuacion = anterior and re.fullmatch(
        r"(?:y )?(?:manana|por horas|los proximos dias|ahora|alli (?:llovera|va a llover)(?: manana)?)(?: en .+)?", n)
    if meteo or continuacion:
        pronostico = re.search(r"\b(?:pronostico|prevision|hara|va a hacer|va a llover|llovera|estara)\b", n)
        modo = ("horas" if "por hora" in n else "dias" if re.search(r"\b(?:dias|esta semana)\b", n)
                else "manana" if re.search(r"\bmanana\b", n) else "hoy" if pronostico else "actual")
        dia = re.search(r"\b(?:el |para )(lunes|martes|miercoles|jueves|viernes|sabado|domingo|\d{4}-\d{2}-\d{2})\b", n)
        ciudad = re.search(r"\ben (.+?)(?= (?:ahora|hoy|manana|por horas|los proximos dias|esta semana|el (?:lunes|martes|"
                           r"miercoles|jueves|viernes|sabado|domingo|\d{4}-\d{2}-\d{2}))\b|$)", n)
        args = {"modo": modo}
        if dia:
            args["dia"] = dia[1]
        if ciudad:
            args["ciudad"] = t[ciudad.start(1):ciudad.end(1)]
        elif anterior:
            args["ciudad"] = anterior
        return "meteorologia", args
    if len(n) <= 400 and re.match(r"^(?:me dices|dime|sabes|puedes (?:averiguar|mirar)|cual es|que)\b", n):
        if re.search(r"\b(?:meteorologico|meteorologica|prevision|temperatura exterior|pronostico)\b", n):
            return ("meteorologia",)
        if re.search(r"\b(?:hora local|zona horaria|fecha de hoy)\b", n):
            return ("fecha_hora",)
    if re.match(r"^(?:busca|consulta|investiga|mira)\b", n) and re.search(r"\b(?:internet|web|noticias|actualizad[oa])\b", n):
        return ("buscar_web", "pagina_web")
    if len(n) <= 250 and re.match(r"^(?:quien es actualmente|cual es el precio actual de|que ha pasado hoy con)\b", n):
        return "buscar_web", {"consulta": t, "periodo": "todo"}
    return None
