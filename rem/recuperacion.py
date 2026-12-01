"""Relevancia para consultar recuerdos, independiente de su persistencia."""
from datetime import datetime, timezone
from functools import lru_cache
from math import exp
import math
from operator import mul
import re
import unicodedata


_PALABRAS = re.compile(r"[^\W\d_]{2,}|\d+", re.UNICODE)
_PARADA = frozenset("""
    ademas ahora ahi algo algun alguna algun antes aqui asi ayer bien buenas bueno buenos casi
    cada como con cual cuales cuando cuanto dar del desde desea diga dime donde dos durante
    ella ellas ello ellos era eres esa esas ese eso esos esta estaba estas este esto estos
    fue gracias gusta gustaria hace hacer haces hablar hasta hay hola hoy igual luego mas
    manera manana mejor menos mientras mis mismo mucho muy nada noche nos otra otras otro otros
    para parte parece pero poca poco puede puedes pues que queda quiero sabes salvo sea segun
    ser si sido siempre sin sobre solas solo sola son soy tal tambien tampoco tan tanta tanto
    tarde te tenemos tener tenga tengo tiempo tiene tienes toda todas todo todos tras tres tus
    una unas uno unos usted vale vamos ver vez voy ya yo recordar recuerdas recuerdo recuerdos
    al de el en es la las le lo los me mi ni no por se su sus tu un y charlar prefiero
    hablame cuentame muestrame explica describe
""".split())
_REFERENCIA = re.compile(r"^\W*(?:y\s+|entonces\s+)?(?:ese|esa|eso|aquel|aquella|lo anterior)\b")
_NOMBRE = re.compile(r"(?<!\w)[A-ZÁÉÍÓÚÜÑ][\w-]{1,}(?!\w)")
_ETIQUETA = re.compile(
    r"\b(?:mascota|gato|gata|perro|perra|amigo|amiga|persona|juego|videojuego|proyecto|"
    r"aplicaci[oó]n|programa)\s+(?:se llama\s+|llamad[oa]\s+)?"
    r"[«\"]([^»\"\n]{2,100})[»\"]", re.I,
)
_SUMA_PRODUCTOS = getattr(math, "sumprod", lambda a, b: sum(map(mul, a, b)))


@lru_cache(maxsize=8192)
def terminos(texto):
    normalizado = unicodedata.normalize("NFD", texto.casefold())
    normalizado = "".join(c for c in normalizado if unicodedata.category(c) != "Mn")
    return frozenset(_PALABRAS.findall(normalizado)) - _PARADA


@lru_cache(maxsize=8192)
def entidades(texto):
    """Nombres escritos y menciones entre comillas junto a un tipo de entidad."""
    nombres = [m.group(1).strip() for m in _ETIQUETA.finditer(texto)]
    nombres.extend(m.group() for m in _NOMBRE.finditer(texto) if terminos(m.group()))
    return tuple(dict.fromkeys(nombres))


def expandir_alias(texto, alias):
    normalizado = unicodedata.normalize("NFC", texto.casefold())
    return " ".join(
        nombre for clave, nombre in alias
        if re.search(r"(?<!\w)" + re.escape(unicodedata.normalize("NFC", clave.casefold())) + r"(?!\w)", normalizado)
    )


def consulta_contextual(texto, historial):
    if len(terminos(texto)) <= 2 and _REFERENCIA.match(texto.casefold()):
        anterior = next((m["content"] for m in reversed(historial) if m["role"] == "user"), "")
        if terminos(anterior):
            return (anterior[-700:] + "\n" + texto)[:4000]
    return texto[:4000]


def relevancia(fila, consulta, nombres, vector, documento, ahora):
    clave = fila["key"]
    texto = fila["value"] + " " + (clave[5:] if clave.startswith("dato:") else clave.partition(":")[0])
    comunes = consulta & terminos(texto)
    propios = {nombre.casefold() for nombre in entidades(fila["value"])}
    entidad = bool(nombres & propios)
    if nombres and propios and not entidad and fila["category"] in (
        "hecho", "preferencia", "proyecto", "conversación", "acontecimiento",
    ):
        return 0
    similitud = _SUMA_PRODUCTOS(vector, documento) if vector and documento else 0
    umbral = 0.65 if len(consulta) == 1 else 0.46
    coincidencia = len(comunes) / len(consulta)
    if not entidad and similitud < umbral and not (coincidencia >= 0.25 or comunes and similitud >= 0.45):
        return 0
    try:
        edad = max(0, (ahora - datetime.fromisoformat(fila["updated_at"])).days)
    except (ValueError, TypeError):
        edad = 365
    return (0.50 * coincidencia + 0.43 * max(0, similitud) + 0.24 * entidad
            + 0.04 * (fila["importance"] - 1) / 4 + 0.03 * exp(-edad / 90))
