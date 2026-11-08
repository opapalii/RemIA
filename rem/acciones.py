"""Historial de acciones que Rem ha ejecutado (datos/acciones.log, una línea JSON por acción).

No guarda contraseñas ni claves: las URLs se registran sin parámetros y cualquier campo con
nombre sospechoso se tapa.
"""
import json
import re
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

_SECRETO = re.compile(r"(clave|contrase|password|passwd|token|secret|api[_-]?key)", re.I)


def limpiar(valor, clave=""):
    if clave and _SECRETO.search(clave):
        return "***"
    if isinstance(valor, str):
        if valor.lower().startswith(("http://", "https://")):
            p = urlsplit(valor)
            return f"{p.scheme}://{p.hostname or ''}{p.path}"
        return valor[:200]
    if isinstance(valor, dict):
        return {k: limpiar(v, k) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [limpiar(v) for v in valor][:20]
    return valor


class RegistroAcciones:
    def __init__(self, ruta, activo=True, max_bytes=1_000_000):
        self.ruta = Path(ruta)
        self.activo = activo
        self.max_bytes = max_bytes
        self._lock = threading.Lock()

    def anotar(self, herramienta, argumentos, resultado):
        if not self.activo:
            return
        linea = json.dumps({
            "fecha": datetime.now().astimezone().isoformat(timespec="seconds"),
            "herramienta": herramienta,
            "argumentos": limpiar(argumentos if isinstance(argumentos, dict) else {}),
            "ok": bool(resultado.ok),
            "comprobado": bool(resultado.verificado),
            "mensaje": str(resultado.mensaje)[:300],
        }, ensure_ascii=False)
        with self._lock:
            try:
                self.ruta.parent.mkdir(parents=True, exist_ok=True)
                self._recortar()
                with open(self.ruta, "a", encoding="utf-8") as f:
                    f.write(linea + "\n")
            except OSError:
                pass  # el registro nunca debe romper una acción

    def _recortar(self):
        if self.ruta.exists() and self.ruta.stat().st_size > self.max_bytes:
            lineas = self.ruta.read_text(encoding="utf-8", errors="replace").splitlines()
            self.ruta.write_text("\n".join(lineas[len(lineas) // 2:]) + "\n", encoding="utf-8")

    def ultimas(self, n=10):
        try:
            lineas = self.ruta.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        return lineas[-n:]
