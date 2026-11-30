"""Consultas deterministas al reloj, a los datos del equipo y a SQLite."""
import ast
import math
import operator
import platform
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .consultas import ConsultaError, Herramienta, esquema, texto
from .herramientas import DIAS, MESES, Resultado
from .texto import sin_acentos

_ZONAS = {"madrid": "Europe/Madrid", "barcelona": "Europe/Madrid",
          "londres": "Europe/London", "nueva_york": "America/New_York",
          "tokio": "Asia/Tokyo", "utc": "UTC", "local": "local"}
_OPERADORES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
               ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_FUNCIONES = {"sqrt": math.sqrt, "abs": abs, "sin": math.sin, "cos": math.cos,
              "tan": math.tan, "log": math.log10, "ln": math.log, "round": round}
_UNIDADES = {"mm": ("longitud", .001), "cm": ("longitud", .01), "m": ("longitud", 1),
             "km": ("longitud", 1000), "mi": ("longitud", 1609.344), "in": ("longitud", .0254),
             "ft": ("longitud", .3048), "mg": ("masa", .001), "g": ("masa", 1),
             "kg": ("masa", 1000), "lb": ("masa", 453.59237), "ml": ("volumen", .001),
             "l": ("volumen", 1), "s": ("tiempo", 1), "min": ("tiempo", 60), "h": ("tiempo", 3600),
             "km/h": ("velocidad", 1), "m/s": ("velocidad", 3.6), "mph": ("velocidad", 1.609344)}


def _resultado(mensaje, **datos):
    return Resultado(True, mensaje, True, datos)


def _zona(nombre, instante):
    nombre = _ZONAS.get(sin_acentos(nombre).replace(" ", "_"), nombre)
    if nombre == "local":
        return instante.astimezone(), "local"
    if nombre == "UTC":
        return instante, "UTC"
    if m := re.fullmatch(r"UTC([+-])(\d{1,2})(?::([0-5]\d))?", nombre, re.I):
        minutos = int(m[2]) * 60 + int(m[3] or 0)
        if minutos <= 14 * 60:
            zona = timezone(timedelta(minutes=minutos * (-1 if m[1] == "-" else 1)))
            return instante.astimezone(zona), str(zona)
    try:
        return instante.astimezone(ZoneInfo(nombre)), nombre
    except (ZoneInfoNotFoundError, ValueError):
        raise ConsultaError("No puedo resolver esa zona. Usa una zona IANA con tzdata instalado, UTC o un desfase como UTC+02:00.")


def fecha_hora(a, comprobar, reloj=lambda: datetime.now(timezone.utc)):
    instante = reloj().astimezone(timezone.utc)
    ahora, zona = _zona(a.get("zona", "local"), instante)
    fecha = f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}"
    offset = ahora.strftime("%z")
    zona_visible = f"{ahora.tzname() or zona} (UTC{offset[:3]}:{offset[3:]})" if zona == "local" else zona
    datos = dict(instante=ahora.isoformat(timespec="seconds"), zona=zona, dia=DIAS[ahora.weekday()])
    if "hasta" in a:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a["hasta"]):
                raise ValueError
            destino = date.fromisoformat(a["hasta"])
        except ValueError:
            raise ConsultaError("Indica una fecha válida en formato AAAA-MM-DD.")
        dias = (destino - ahora.date()).days
        mensaje = f"Faltan {dias} días naturales para el {destino}." if dias > 0 else (
            f"El {destino} es hoy." if dias == 0 else f"El {destino} fue hace {-dias} días naturales.")
        return _resultado(mensaje, **datos, dias=dias, destino=destino.isoformat())
    if "otra_zona" in a:
        otro, otra = _zona(a["otra_zona"], instante)
        minutos = int((otro.utcoffset() - ahora.utcoffset()).total_seconds() // 60)
        h, m = divmod(abs(minutos), 60)
        signo = "−" if minutos < 0 else "+"
        return _resultado(f"En {zona} son las {ahora:%H:%M} y en {otra} las {otro:%H:%M}. "
                          f"Diferencia de {otra} respecto a {zona} ahora: {signo}{h}:{m:02d}.",
                          **datos, otra_zona=otra, otro_instante=otro.isoformat(), diferencia_min=minutos)
    modo = a.get("modo", "hora")
    mensaje = {"fecha": f"Hoy es {fecha}.", "zona": f"La zona horaria es {zona_visible}.",
               "ambas": f"Hoy es {fecha} y son las {ahora:%H:%M} ({zona_visible}).",
               "hora": f"En {zona_visible} son las {ahora:%H:%M}."}[modo]
    return _resultado(mensaje, **datos, desfase_utc=offset)


def _numero(valor):
    if type(valor) not in (int, float) or not -1e100 <= valor <= 1e100:
        raise ConsultaError("El resultado está fuera del rango de la calculadora.")
    return valor


def _operar(nodo):
    if isinstance(nodo, ast.Constant):
        return _numero(nodo.value)
    if isinstance(nodo, ast.Name) and nodo.id in {"pi", "e"}:
        return getattr(math, nodo.id)
    if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, (ast.UAdd, ast.USub)):
        valor = _operar(nodo.operand)
        return -valor if isinstance(nodo.op, ast.USub) else valor
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPERADORES:
        izq, der = _operar(nodo.left), _operar(nodo.right)
        if isinstance(nodo.op, ast.Pow) and abs(der) > 100:
            raise ConsultaError("La potencia admite exponentes entre −100 y 100.")
        return _numero(_OPERADORES[type(nodo.op)](izq, der))
    if (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and nodo.func.id in _FUNCIONES
            and len(nodo.args) == 1 and not nodo.keywords):
        return _numero(_FUNCIONES[nodo.func.id](_operar(nodo.args[0])))
    raise ConsultaError("La expresión contiene una operación que la calculadora no admite.")


def calcular(a, comprobar):
    original = a["expresion"]
    exp = sin_acentos(original).replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    exp = re.sub(r"(?<=\d),(?=\d)", ".", exp)
    numero = r"[+-]?\d+(?:\.\d+)?"
    if m := re.fullmatch(rf"({numero})\s*([a-z°/]+)\s+(?:a|en)\s+([a-z°/]+)", exp):
        valor, origen, destino = float(m[1]), m[2], m[3]
        origen, destino = origen.lstrip("°"), destino.lstrip("°")
        if origen in {"c", "f", "k"} and destino in {"c", "f", "k"}:
            c = {"c": valor, "f": (valor - 32) * 5 / 9, "k": valor - 273.15}[origen]
            if c < -273.15:
                raise ConsultaError("La temperatura está por debajo del cero absoluto.")
            valor = {"c": c, "f": c * 9 / 5 + 32, "k": c + 273.15}[destino]
            destino = "K" if destino == "k" else "°" + destino.upper()
        elif origen in _UNIDADES and destino in _UNIDADES and _UNIDADES[origen][0] == _UNIDADES[destino][0]:
            valor = valor * _UNIDADES[origen][1] / _UNIDADES[destino][1]
        else:
            raise ConsultaError("Las unidades son incompatibles o no están disponibles.")
        return _resultado(f"El resultado es {_numero(valor):.12g} {destino}.", valor=valor, unidad=destino)
    if m := re.fullmatch(rf"({numero})\s*(?:%|por ciento)\s+de\s+({numero})", exp):
        exp = f"({m[1]}/100)*({m[2]})"
    elif m := re.fullmatch(r"(?:raiz(?: cuadrada)? de |√\s*)(.+)", exp):
        exp = f"sqrt({m[1]})"
    try:
        arbol = ast.parse(exp.strip(), mode="eval")
        if sum(1 for _ in ast.walk(arbol)) > 64:
            raise ConsultaError("La expresión es demasiado larga.")
        valor = _operar(arbol.body)
    except ConsultaError:
        raise
    except (ArithmeticError, SyntaxError, ValueError):
        raise ConsultaError("No puedo calcular esa expresión. Revisa la sintaxis y los valores.")
    visible = str(valor) if isinstance(valor, int) else f"{valor:.12g}"
    return _resultado(f"El resultado es {visible}.", valor=valor)

