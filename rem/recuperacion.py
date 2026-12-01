"""Relevancia para consultar recuerdos, independiente de su persistencia."""
from datetime import datetime, timezone
from math import exp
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
    al de el en es la las le lo los me mi ni no or por se su sus tu un y charlar prefiero
""".split())
_REFERENCIA = re.compile(r"^\W*(?:y\s+|entonces\s+)?(?:ese|esa|eso|aquel|aquella|lo anterior)\b")


def terminos(texto):
    normalizado = unicodedata.normalize("NFD", texto.casefold())
    normalizado = "".join(c for c in normalizado if unicodedata.category(c) != "Mn")
    return frozenset(_PALABRAS.findall(normalizado)) - _PARADA


def consulta_contextual(texto, historial):
    if len(terminos(texto)) <= 2 and _REFERENCIA.match(texto.casefold()):
        anterior = next((m["content"] for m in reversed(historial) if m["role"] == "user"), "")
        if terminos(anterior):
            return (anterior[-700:] + "\n" + texto)[:4000]
    return texto[:4000]


def relevancia(fila, consulta, vector, documento, ahora):
    texto = fila["value"] + " " + fila["key"].partition(":")[0]
    comunes = consulta & terminos(texto)
    similitud = sum(map(mul, vector, documento)) if vector and documento else 0
    umbral = 0.72 if len(consulta) == 1 else 0.60
    if not comunes and similitud < umbral:
        return 0
    coincidencia = len(comunes) / len(consulta)
    try:
        edad = max(0, (ahora - datetime.fromisoformat(fila["updated_at"])).days)
    except (ValueError, TypeError):
        edad = 365
    return (0.50 * coincidencia + 0.43 * max(0, similitud)
            + 0.04 * (fila["importance"] - 1) / 4 + 0.03 * exp(-edad / 90))
