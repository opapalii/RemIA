"""Rutinas que TÚ programas: frases que dices -> pasos que Rem ejecuta, y las recuerda siempre.

Se guardan en datos/rutinas.json (puedes abrirlo y editarlo a mano). Se crean hablando con Rem:
    «Cuando te diga "quiero jugar a Minecraft" abre Modrinth y Discord y ponme música de Dua Lipa»
Rem te enseña lo que ha entendido y solo la guarda si le dices que sí.
"""
import difflib
import json
import re
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .config import guardar
from .texto import limpiar_consulta, normalizar

PASOS = ("abrir_aplicacion", "abrir_url", "abrir_carpeta", "reproducir_musica", "control_musica",
         "gestionar_ventana", "volumen", "reproduccion_windows", "no_molestar", "perfil_avatar")
PSEUDOPASOS = ("esperar", "decir")
SITIOS = {"modrinth": "https://modrinth.com", "curseforge": "https://www.curseforge.com/minecraft",
          "youtube": "https://www.youtube.com", "twitch": "https://www.twitch.tv", "github": "https://github.com",
          "reddit": "https://www.reddit.com", "wikipedia": "https://es.wikipedia.org",
          "gmail": "https://mail.google.com"}
_ABRIR = r"(?:abre|abres|abrir|abriras|abreme|lanza|inicia|ejecuta)"
_MUSICA = r"(?:pon|ponme|pones|pondras|reproduce|reproduceme|reproduces|toca|tocame)"
_ENSENAR = re.compile(
    rf"^\W*(?:(?:aprende|recuerda|memoriza|guarda|apunta)\s+(?:que\s+)?)?(?:cuando|si)\s+(?:te\s+)?(?:diga|digo)\s+"
    rf"(?P<frase>.+?)\s*[,:]?\s+(?:quiero\s+que\s+|tienes\s+que\s+|debes\s+)?(?:me\s+)?"
    rf"(?P<acc>(?:{_ABRIR}|{_MUSICA})\b.+)$", re.I | re.S)
_RUIDO = {"quiero", "jugar", "vamos", "a", "de", "la", "el", "los", "las", "un", "una", "me", "voy", "que", "con", "al", "hora", "es"}


@dataclass
class Rutina:
    nombre: str
    frases: list
    pasos: list
    descripcion: str = ""
    creada: str = field(default_factory=lambda: date.today().isoformat())


def _paso_valido(p):
    return (isinstance(p, dict) and p.get("herramienta") in PASOS + PSEUDOPASOS
            and isinstance(p.get("argumentos", {}), dict))


class Almacen:
    def __init__(self, ruta):
        self.ruta, self.rutinas, self.avisos = Path(ruta), {}, []
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8")).get("rutinas", {})
        except (OSError, ValueError, AttributeError):
            return
        for nombre, r in datos.items():
            if (isinstance(r, dict) and isinstance(r.get("frases"), list) and r["frases"]
                    and isinstance(r.get("pasos"), list) and all(_paso_valido(p) for p in r["pasos"])):
                self.rutinas[nombre] = Rutina(nombre, [str(f) for f in r["frases"]], r["pasos"],
                                              str(r.get("descripcion", "")), str(r.get("creada", "")))
            else:
                self.avisos.append(f"Ignoro la rutina «{nombre}» de rutinas.json: está mal formada.")

    def _escribir(self):
        guardar({"rutinas": {n: {"descripcion": r.descripcion, "frases": r.frases, "pasos": r.pasos,
                                 "creada": r.creada} for n, r in self.rutinas.items()}}, self.ruta)

    def guardar(self, rutina, anterior_nombre=None):
        anterior = self.rutinas.copy()
        if anterior_nombre is not None and anterior_nombre != rutina.nombre:
            self.rutinas.pop(anterior_nombre, None)
        self.rutinas[rutina.nombre] = rutina
        try:
            self._escribir()
        except OSError:
            self.rutinas = anterior
            raise

    def borrar(self, nombre):
        clave = next((n for n in self.rutinas if normalizar(n) == normalizar(nombre)), None)
        if clave is None:
            return False
        anterior = self.rutinas.copy()
        del self.rutinas[clave]
        try:
            self._escribir()
        except OSError:
            self.rutinas = anterior
            raise
        return True

    def buscar(self, texto, exacta=False):
        """La rutina cuya frase dices (con tolerancia a erratas; «no quiero jugar» no cuenta)."""
        t = normalizar(texto)
        for r in self.rutinas.values():
            for frase in r.frases:
                f = normalizar(frase)
                if not f or not t:
                    continue
                if exacta:
                    if t == f or t == "ejecuta rutina " + normalizar(r.nombre):
                        return r
                    continue
                m = re.search(rf"(?<!\w){re.escape(f)}(?!\w)", t)
                if m:
                    if not any(p in ("no", "nunca", "tampoco", "ni", "sin") for p in t[:m.start()].split()[-3:]):
                        return r
                elif len(f) >= 8 and difflib.SequenceMatcher(None, f, t).ratio() >= 0.88:
                    return r
        return None


def describir_paso(p):
    a = p.get("argumentos", {})
    h = p["herramienta"]
    return {"abrir_aplicacion": lambda: f"abrir {a.get('nombre', '?')}", "abrir_url": lambda: f"abrir {a.get('url', '?')}",
            "abrir_carpeta": lambda: f"abrir la carpeta {a.get('carpeta', '?')}",
            "reproducir_musica": lambda: f"poner «{a.get('cancion', '?')}» en Spotify",
            "control_musica": lambda: f"música: {a.get('accion', '?')}", "esperar": lambda: f"esperar {a.get('segundos', 1)} s",
            "decir": lambda: f"decir «{a.get('texto', '')}»"}.get(h, lambda: h.replace("_", " "))()


@dataclass
class Propuesta:
    nombre: str
    frase: str
    pasos: list
    resumen: list
    sin_resolver: list

    def texto(self):
        t = (f"Voy a recordar esta rutina: cuando digas «{self.frase}», haré: " + "; ".join(self.resumen) + ".")
        return t + (f" No he encontrado: {', '.join(self.sin_resolver)}." if self.sin_resolver else "")


class Resolutor:
    """Decide si un nombre es una app instalada, una web conocida o una dirección."""

    def __init__(self, catalogo, sitios=SITIOS):
        self.catalogo, self.sitios = catalogo, sitios

    def destino(self, nombre, bruto=None):
        r = self.catalogo.resolver(nombre)
        if r.entrada is not None:
            return {"herramienta": "abrir_aplicacion", "argumentos": {"nombre": limpiar_consulta(nombre)}}, \
                f"abrir {r.entrada.nombre} (aplicación)"
        clave = limpiar_consulta(nombre).replace(" ", "")
        if clave in self.sitios:
            return {"herramienta": "abrir_url", "argumentos": {"url": self.sitios[clave]}}, \
                f"abrir {self.sitios[clave].split('//')[1]} (web)"
        web = (bruto or nombre).strip().lower()
        if re.fullmatch(r"https?://\S+", web):
            return {"herramienta": "abrir_url", "argumentos": {"url": web}}, f"abrir {web.split('//')[1]} (web)"
        if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?", web):
            return {"herramienta": "abrir_url", "argumentos": {"url": "https://" + web}}, f"abrir {web} (web)"
        return None, (r.motivo if r.candidatas and "varias" in r.motivo else nombre)


def _nombre_rutina(frase):
    palabras = [p for p in normalizar(frase).split() if p not in _RUIDO]
    return max(palabras, key=len) if palabras else (normalizar(frase).replace(" ", "_")[:20] or "rutina")


def proponer(texto, resolutor):
    """Si el texto enseña una rutina («cuando te diga X, abre Y...»), devuelve una Propuesta."""
    m = _ENSENAR.match(texto.strip())
    if not m:
        return None
    frase = m.group("frase").strip().strip("\"“”«»'‘’ ").strip()
    acc = m.group("acc")
    mus = re.search(rf"(?<!\w){_MUSICA}\b", acc, re.I)
    apps, musica = (acc[:mus.start()], acc[mus.start():]) if mus else (acc, "")
    pasos, resumen, faltan = [], [], []
    for trozo in re.split(r"\s*(?:,|\s\by\b\s|\s\be\b\s|\bademás\b|\bluego\b|\bdespués\b)\s*", apps, flags=re.I):
        nombre = limpiar_consulta(trozo)
        if not nombre:
            continue
        bruto = re.sub(rf"^\W*(?:{_ABRIR}\s+)?(?:(?:el|la|los|las|mi)\s+)?", "", trozo.strip(), flags=re.I)
        paso, texto_paso = resolutor.destino(nombre, bruto)
        if paso:
            pasos.append(paso)
            resumen.append(texto_paso)
        else:
            faltan.append(texto_paso)
    if musica:
        q = re.sub(rf"^{_MUSICA}\s+", "", musica.strip(), flags=re.I)
        q = re.sub(r"\s+en\s+spotify\W*$", "", q, flags=re.I)
        q = re.sub(r"^(?:la\s+canci[oó]n|el\s+tema|m[uú]sica\s+de|la\s+m[uú]sica\s+de)\s+", "", q, flags=re.I).strip(" .,!")
        if q:
            pasos.append({"herramienta": "reproducir_musica", "argumentos": {"cancion": q}})
            resumen.append(f"poner «{q}» en Spotify")
    if not frase:
        return None
    return Propuesta(_nombre_rutina(frase), frase, pasos, resumen, faltan)


def ejecutar(rutina, ejecutar_herramienta, pausa=time.sleep, cancelar=None):
    """Ejecuta los pasos en orden. Devuelve una lista de dicts: paso, ok, verificado, mensaje, directo."""
    salida = []
    for paso in rutina.pasos:
        if cancelar and cancelar.cancelada:
            break
        h, a = paso["herramienta"], paso.get("argumentos", {})
        if h == "esperar":
            segundos = max(0.0, min(float(a.get("segundos", 1)), 30.0))
            if cancelar:
                fin = time.monotonic() + segundos
                while not cancelar.cancelada and time.monotonic() < fin:
                    pausa(max(0, min(.1, fin - time.monotonic())))
            else:
                pausa(segundos)
            continue
        if h == "decir":
            salida.append({"paso": paso, "ok": True, "verificado": True, "mensaje": str(a.get("texto", "")),
                           "directo": ""})
            continue
        r = ejecutar_herramienta(h, a)
        salida.append({"paso": paso, "ok": r.ok, "verificado": r.verificado, "mensaje": r.mensaje,
                       "directo": r.directo or ""})
    return salida
