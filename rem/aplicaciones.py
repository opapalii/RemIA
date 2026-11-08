"""Catálogo de aplicaciones que Rem puede abrir y búsqueda por nombre.

Orígenes (de más a menos prioridad):
  config     las que defines tú en datos/config.json (herramientas > aplicaciones)
  integrada  Brave y Steam (con su detección propia)
  instalada  todo lo que el sistema muestra en su menú de aplicaciones
             (Linux: lanzadores .desktop, también Flatpak/Snap; Windows: menú Inicio)

Rem nunca abre rutas inventadas: solo lo que está en este catálogo.
"""
import difflib
import os
import shutil
import threading
from dataclasses import dataclass, field

from .plataforma import Orden
from .texto import limpiar_consulta, normalizar

PRIORIDAD = {"config": 0, "integrada": 1, "instalada": 2}


@dataclass
class Entrada:
    nombre: str
    alias: list
    orden: Orden
    procesos: list = field(default_factory=list)
    origen: str = "instalada"


@dataclass
class Resolucion:
    entrada: Entrada = None
    candidatas: list = field(default_factory=list)
    motivo: str = ""


def puntuar(q, alias):
    """Cuánto encaja la consulta q con un alias (ambos ya normalizados). 0 = nada."""
    if alias == q:
        return 100
    if len(q) < 3:
        return 0
    if alias.startswith(q):
        return 85
    if len(alias) >= 4 and q.startswith(alias):
        return 75
    palabras = alias.split()
    if all(w in palabras for w in q.split()):
        return 70
    if q in alias:
        return 50
    return 0


def _clave_orden(o):
    return tuple(o.comando) if o.comando else o.startfile


class Catalogo:
    def __init__(self, plat, cfg_herramientas):
        self.plat = plat
        self.cfg = cfg_herramientas
        self._entradas = None
        self._lock = threading.Lock()

    def recargar(self):
        with self._lock:
            self._entradas = None

    def entradas(self):
        with self._lock:
            if self._entradas is None:
                self._entradas = self._construir()
            return self._entradas

    def _construir(self):
        manuales = self.cfg.get("aplicaciones", {}) or {}
        res = []
        for clave, valor in manuales.items():  # definidas por el usuario
            if clave in ("brave", "steam") or not valor:
                continue
            exe = valor if os.path.isfile(valor) else shutil.which(valor)
            if exe:
                nombre = clave.replace("_", " ").title()
                res.append(Entrada(nombre, [normalizar(clave)], Orden(comando=[exe]),
                                   [os.path.basename(exe).lower()], "config"))
        for clave, alias, nombre in (("brave", ["brave", "navegador", "navegador web", "brave browser"], "Brave"),
                                     ("steam", ["steam"], "Steam")):
            orden, _ = self.plat.localizar(clave, manuales.get(clave, ""))
            if orden is not None:
                res.append(Entrada(nombre, alias, orden, self.plat.procesos(clave), "integrada"))
        for app in self.plat.aplicaciones_instaladas():
            res.append(Entrada(app["nombre"], list(app["alias"]), app["orden"],
                               list(app.get("procesos", [])), "instalada"))
        return res

    def buscar(self, texto, limite=10):
        """Entradas que encajan con el texto, de más a menos parecidas: [(puntos, Entrada)]."""
        q = limpiar_consulta(texto)
        if not q:
            return []
        puntos = []
        for e in self.entradas():
            s = max((puntuar(q, a) for a in e.alias), default=0)
            if s:
                puntos.append((s, e))
        puntos.sort(key=lambda x: (-x[0], PRIORIDAD[x[1].origen], x[1].nombre.lower()))
        return puntos[:limite]

    def resolver(self, texto):
        q = limpiar_consulta(texto)
        if not q:
            return Resolucion(motivo="Dime qué aplicación quieres abrir.")
        puntos = [(s, e) for s, e in self.buscar(texto, limite=1000) if s >= 50]
        if puntos:
            mejor = puntos[0][0]
            top = [e for s, e in puntos if s == mejor]
            prio = min(PRIORIDAD[e.origen] for e in top)
            top = [e for e in top if PRIORIDAD[e.origen] == prio]
            distintas = {}
            for e in top:  # dos lanzadores iguales son la misma aplicación
                distintas.setdefault(_clave_orden(e.orden), e)
            if len(distintas) == 1:
                return Resolucion(entrada=top[0])
            nombres = sorted({e.nombre for e in distintas.values()}, key=str.lower)[:6]
            return Resolucion(candidatas=nombres, motivo=(
                f"Hay varias aplicaciones que encajan con «{texto}»: {', '.join(nombres)}. "
                "Dime cuál."))
        todos = {a: e.nombre for e in self.entradas() for a in e.alias}
        parecidos = difflib.get_close_matches(q, list(todos), n=3, cutoff=0.6)
        sugeridas = list(dict.fromkeys(todos[c] for c in parecidos))
        motivo = f"No encuentro ninguna aplicación llamada «{texto}» en este equipo."
        if sugeridas:
            motivo += f" ¿Quizá {' o '.join(sugeridas)}?"
        return Resolucion(candidatas=sugeridas, motivo=motivo)
