"""Lo que Rem sabe de ti (datos/perfil.json). Por ahora, tu nombre.

Es un archivo de texto que puedes abrir, cambiar o borrar cuando quieras. Rem lo guarda cuando
dices «me llamo X» / «mi nombre es X» / «llámame X», o con el comando /nombre.
"""
import json
import os
import re
import tempfile
from pathlib import Path

_PALABRA = r"[^\W\d_](?:[^\W\d_]|['’-])*"
_DICHO = re.compile(
    rf"\b(?:me\s+llamo|mi\s+nombre\s+es|ll[aá]mame)\s+({_PALABRA}(?:\s+{_PALABRA}){{0,2}})", re.I)
_PREGUNTA = re.compile(r"[¿?]|\b(?:c[oó]mo|qu[eé]|cu[aá]l|sabes|recuerdas|dime)\b|\bno\s+me\s+llamo\b", re.I)
_CORTE = {"y", "e", "o", "pero", "porque", "que", "por", "para", "si", "no", "con", "de", "en",
          "ya", "aunque", "cuando", "soy", "tengo", "vivo", "trabajo", "estoy", "mal", "bien",
          "mucho", "poco", "fatal", "regular", "asi", "así"}


def limpiar_nombre(texto):
    """Devuelve el nombre en limpio o '' si no parece un nombre."""
    palabras = []
    for p in (texto or "").strip(" \t\"'“”«».,;:!").split():
        if p.lower() in _CORTE:
            break
        palabras.append(p)
    palabras = palabras[:3]
    nombre = " ".join(palabras)
    if not nombre or len(nombre) > 40 or not re.fullmatch(rf"{_PALABRA}(?:\s+{_PALABRA})*", nombre):
        return ""
    return " ".join(p.capitalize() if p.islower() else p for p in nombre.split())


def detectar_nombre(texto):
    """Si el usuario dice cómo se llama ('me llamo Ana'), devuelve el nombre; si no, ''."""
    if _PREGUNTA.search(texto or ""):
        return ""
    m = _DICHO.search(texto or "")
    return limpiar_nombre(m.group(1)) if m else ""


class Perfil:
    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.datos = {}
        try:
            d = json.loads(self.ruta.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                self.datos = {k: v for k, v in d.items() if isinstance(v, str)}
        except (OSError, ValueError):
            pass

    @property
    def nombre(self):
        return self.datos.get("nombre", "")

    def _guardar(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.ruta.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.datos, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.ruta)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def guardar_nombre(self, texto):
        """Guarda el nombre (ya limpio). Devuelve el nombre guardado o '' si no era válido."""
        nombre = limpiar_nombre(texto)
        if nombre:
            self.datos["nombre"] = nombre
            self._guardar()
        return nombre

    def olvidar_nombre(self):
        if "nombre" in self.datos:
            del self.datos["nombre"]
            self._guardar()
            return True
        return False
