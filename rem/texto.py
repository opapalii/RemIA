"""Utilidades de texto compartidas."""
import re
import unicodedata


def sin_acentos(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.casefold())
                   if unicodedata.category(c) != "Mn")


def normalizar(texto):
    """Minúsculas, sin acentos y solo letras y números separados por un espacio."""
    return re.sub(r"[^a-z0-9]+", " ", sin_acentos(texto)).strip()


_RELLENO = {"el", "la", "los", "las", "mi", "mis", "un", "una", "app", "aplicacion", "programa"}
_VERBOS = {"abre", "abrir", "abreme", "abrime", "lanza", "lanzar", "inicia", "iniciar",
           "ejecuta", "ejecutar", "arranca", "arrancar"}


def limpiar_consulta(texto):
    """'la app de Discord' -> 'discord'. Quita artículos y palabras de relleno."""
    palabras = normalizar(texto).split()
    while palabras and palabras[0] in _VERBOS:
        palabras.pop(0)
    palabras = [p for p in palabras if p not in _RELLENO]
    while palabras and palabras[0] in ("de", "del"):
        palabras.pop(0)
    return " ".join(palabras)
