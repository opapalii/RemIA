"""Lectura de secretos sin obligar a instalar un gestor adicional.

Las variables de entorno permiten sacar credenciales de ``config.json`` hoy.
Un almacén nativo del sistema puede sustituir este módulo posteriormente.
"""
import os


def obtener(nombre: str, valor_configurado: str = "") -> str:
    """Devuelve la variable de entorno si existe; si no, conserva compatibilidad."""
    return os.environ.get(nombre, valor_configurado or "")
