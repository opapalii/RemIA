"""Pautas interpretativas para el texto de RemIA. No describen estados internos."""
from dataclasses import dataclass
import re

from .estilo import detectar_tono
from .texto import sin_acentos


PREDETERMINADA = dict(activada=True, intensidad=55, pitch=100, velocidad=100, pausas=100)

# Semitonos, variación relativa de velocidad y silencio al final de una frase.
_PROSODIA = {
    "neutral": (0, 0, 0),
    "alegria": (.8, .055, 35),
    "curiosidad": (.35, -.025, 80),
    "sorpresa": (.95, .035, 105),
    "preocupacion": (-.5, -.065, 135),
    "concentracion": (-.2, -.045, 100),
    "diversion": (.65, .065, 65),
}
_PAUSA = {".": 50, "?": 65, "!": 40, "…": 105, ":": 75, ";": 70}
_EXAGERACION = {"alegria": .14, "sorpresa": .18, "diversion": .16,
                "preocupacion": -.12, "concentracion": -.08}
_MARCAS = [(estado, re.compile(patron)) for estado, patron in (
    ("preocupacion", r"\b(?:lo siento|siento mucho|lamento|que dificil|preocupante|entiendo que (?:duela|sea dificil))\b"),
    ("diversion", r"\b(?:jaj[ae]\w*|jej[ae]\w*|que gracioso|me hizo gracia|es broma)\b"),
    ("sorpresa", r"\b(?:vaya|que sorpresa|no me lo esperaba|increible)\b"),
    ("alegria", r"\b(?:enhorabuena|felicidades|que bien|genial|me alegra|estupendo|lo lograste)\b"),
    ("concentracion", r"\b(?:paso a paso|primero|comprueba|revisa|verifica|vamos por partes)\b"),
)]
_NEGACION = re.compile(r"\b(?:no|tampoco|nunca)\s+(?:es\s+|me\s+)?$")


@dataclass(frozen=True)
class Pauta:
    estado: str
    intensidad: float
    pitch: float
    velocidad: float
    pausa_ms: int
    exageracion: float = 0.


class Expresion:
    def __init__(self, ajustes, consulta, modo="normal", tono="normal", restantes=0):
        self.ajustes = {
            clave: max(0, min(100, ajustes.get(clave, defecto)))
            for clave, defecto in PREDETERMINADA.items() if clave != "activada"
        }
        self.activa = ajustes.get("activada", PREDETERMINADA["activada"]) is True
        self.modo = modo
        self.tono, _ = detectar_tono(consulta, tono, restantes)
        self.seria = self.activa and self.tono in ("serio", "carinoso")

    def interpretar(self, texto):
        intensidad = self.ajustes["intensidad"] / 100
        if not self.activa or not intensidad:
            return None
        t = sin_acentos(texto).strip()
        estado = "neutral"
        for candidato, patron in _MARCAS:
            coincidencia = patron.search(t)
            if coincidencia and not _NEGACION.search(t[:coincidencia.start()]):
                estado = candidato
                break
        if estado == "neutral":
            if "?" in t or "¿" in t:
                estado = "curiosidad"
            elif self.tono == "tecnico":
                estado = "concentracion"
        if self.seria:
            estado = "preocupacion" if self.tono == "carinoso" or estado == "preocupacion" else "neutral"
            intensidad = min(intensidad, .55)
        if self.modo in ("gaming", "concentracion"):
            intensidad = min(intensidad, .3 if self.modo == "gaming" else .4)
            if estado in ("diversion", "sorpresa"):
                estado = "neutral"
        pitch, velocidad, pausa = _PROSODIA[estado]
        final = t.rstrip('»”"\')]*_')
        pausa_final = _PAUSA.get(final[-1:], 0)
        return Pauta(estado, intensidad, pitch * intensidad * self.ajustes["pitch"] / 100,
                     velocidad * intensidad * self.ajustes["velocidad"] / 100,
                     round(max(pausa, pausa_final) * intensidad * self.ajustes["pausas"] / 100)
                     if pausa_final else 0, _EXAGERACION.get(estado, 0.) * intensidad)
