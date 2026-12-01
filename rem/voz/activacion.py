"""Filtra localmente la palabra de activación en texto de faster-whisper."""
import re
import time

from ..texto import normalizar

_PALABRA = re.compile(r"[^\W\d_]+")


def nombre_valido(texto):
    return 0 < len(texto) <= 40 and bool(re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+){0,2}", texto))


class Activacion:
    def __init__(self, ajustes, reloj=time.monotonic):
        self.ajustes, self.reloj = ajustes, reloj
        self.cerrar()

    def cerrar(self):
        self.hasta = 0

    @property
    def abierta(self):
        return self.reloj() < self.hasta

    def renovar(self):
        if self.ajustes.get("conversacion_manos_libres", True):
            self.hasta = self.reloj() + 45

    def filtrar(self, texto, manual=False):
        """None en espera, cadena vacía al oír solo la llamada o la orden original."""
        texto = texto.strip()
        if not texto:
            return None
        nombre = self.ajustes.get("palabra_activacion", "Rem").strip()
        nombre = normalizar(nombre if nombre_valido(nombre) else "Rem").split()
        palabras = list(_PALABRA.finditer(texto))
        prefijo = [normalizar(p[0]) for p in palabras[:len(nombre)]]
        # faster-whisper ha transcrito la llamada «Rem» como «Prem» con audio español.
        llamada = prefijo == nombre or (nombre == ["rem"] and prefijo == ["prem"])
        if llamada:
            texto = texto[palabras[len(nombre) - 1].end():].lstrip(" ,;.:!?”»\t\n")
        elif not (manual or self.abierta):
            return None
        self.cerrar()
        if llamada and not texto:
            self.hasta = self.reloj() + 10
        else:
            self.renovar()
        return texto
