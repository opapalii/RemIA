"""Qué hace el CÓDIGO con lo que escribes antes de que hable el modelo.

El código decide, ejecuta y comprueba; el modelo solo lo cuenta con su personalidad. Por eso aquí no hay frases
prefabricadas: se calculan «datos reales» que el modelo recibe como ciertos.
"""
import re
from dataclasses import dataclass, field

from .texto import sin_acentos

_TECNICO = re.compile(
    r"^\s*(?:--?[a-z]\S*|(?:sudo|python3?|pip3?|git|cd|ls|rm|mv|cp|curl|wget|uv|pacman|yay|paru|ollama|"
    r"unzip|chmod|cat|nano)\s|~/|/home/|\./|[\w./-]+\.(?:py|sh|bat|json|log)\b)", re.I)
_TECNICO_DENTRO = re.compile(r"\s--[a-z][\w-]+|\bpython3?\s+\S+\.py\b|~/\S+|/home/\S+", re.I)
_VOZ_PREGUNTA = re.compile(
    r"\b(?:puedes|sabes|podrias|eres capaz de) hablar\b|\bhablas\b|\btienes voz\b|\bme (?:oyes|escuchas)\b|"
    r"\bcomo (?:hago|puedo|logro)(?: que)? (?:hables|te hable|hablar contigo|oirte|escucharte)\b|"
    r"\bcomo (?:activo|enciendo|pongo) (?:tu|la) voz\b|\b(?:ejecuta|inicia|lanza)(?:r)? (?:el )?modo (?:de )?voz\b")
_VOZ_ON = re.compile(r"\b(?:activa|enciende|habilita|pon)(?:me)? (?:la|tu) voz\b|\bponte a hablar\b|"
                     r"\bhabla(?:me)? en voz alta\b|\bquiero (?:oirte|escucharte)\b|"
                     r"\b(?:ejecuta|inicia|lanza|activa)(?:r)? (?:el )?modo (?:de )?voz\b")
_VOZ_OFF = re.compile(r"\b(?:desactiva|apaga|quita|silencia)(?:r)? (?:la|tu) voz\b|\bcallate\b|\bno hables\b|"
                      r"^\W*silencio\W*$")
_YA = re.compile(r"^\W*ya\W*$")
_NOMBRE = re.compile(r"\b(?:como me llamo|cual es mi nombre|sabes (?:como me llamo|mi nombre)|"
                     r"recuerdas (?:como me llamo|mi nombre)|dime mi nombre)\b")
_MUS_VERBO = re.compile(r"^\W*(ponme|pon|pones|reproduce|reproduceme|reproducir|toca|tocame)\s+(?P<q>.+?)\W*$")
_MUS_CUE = re.compile(r"\bspotify\b|\b(?:cancion|canciones|tema|musica|playlist|disco|album|lista de reproduccion)\b")
_MUS_CONTROL = (
    ("pausar", re.compile(r"\b(?:pausa|pausar|pon en pausa|para|parar|deten|detener|calla|quita)\b.*\b(?:musica|cancion|spotify)\b|"
                          r"^\W*(?:pausa|pausar)\W*$")),
    ("continuar", re.compile(r"\b(?:continua|continuar|sigue|seguir|reanuda|reanudar|dale al play|quita la pausa)\b.*\b(?:musica|cancion|spotify)\b|"
                             r"^\W*(?:dale al play|reanuda|continua con la musica)\W*$")),
    ("siguiente", re.compile(r"\b(?:siguiente|salta|saltar|pasa|cambia)\b.*\b(?:cancion|tema)\b|^\W*siguiente\W*$")),
    ("anterior", re.compile(r"\b(?:anterior|vuelve|atras)\b.*\b(?:cancion|tema)\b")))

_VOZ = {
    "lista": ("Tu voz de salida está activa y funcionando: el usuario ya puede oírte.", []),
    "hablando": ("Tu voz de salida está activa y funcionando: el usuario ya puede oírte.", []),
    "cargando": ("Tu voz de salida se está cargando; la primera vez tarda unos segundos.", []),
    "apagada": ("Tienes voz de salida preparada pero apagada. Se enciende escribiendo /habla on "
                "(o pidiéndotelo).", [("/habla on", "Para activarla, escribe /habla on.")]),
    "error": ("Tu voz de salida ha dado un error. El usuario puede escribir /tts para ver cuál.",
              [("/tts", "Escribe /tts para ver cuál.")]),
    "no_instalada": ("Tu voz de salida todavía no está preparada. El usuario puede escribir /tts para ver qué "
                     "falta.", [("/tts", "Escribe /tts para ver qué falta.")]),
}


@dataclass
class Intencion:
    tipo: str
    hechos: list = field(default_factory=list)      # datos reales que el modelo recibe
    mencionar: list = field(default_factory=list)   # [(texto que debe aparecer, frase a añadir si falta)]
    fallback: str = ""                              # frase por si el modelo no puede responder
    anexo: str = ""                                 # frase fija que se añade siempre (fallos, avisos honestos)
    guardar_historial: bool = True


def parsear_musica(texto):
    """('reproducir', consulta) | ('control', accion) | None. Solo con señales claras de que es música."""
    t = sin_acentos(texto)
    for accion, rx in _MUS_CONTROL:
        if rx.search(t):
            return ("control", accion)
    m = _MUS_VERBO.match(t)
    if not m:
        return None
    fuerte = m.group(1).startswith(("reprodu", "toca"))
    if not (fuerte or _MUS_CUE.search(t)):
        return None
    q = re.sub(r"\s+en\s+spotify$", "", m.group("q")).strip()
    q = re.sub(r"^(?:la\s+cancion\s+|el\s+tema\s+|el\s+disco\s+|el\s+album\s+|la\s+playlist\s+|mi\s+playlist\s+|"
               r"musica\s+de\s+|algo\s+de\s+|la\s+musica\s+de\s+|de\s+)", "", q)
    return ("reproducir", re.sub(r"\s+por\s+favor$", "", q).strip())


def analizar(texto, estado_voz, nombre="", acciones=None):
    """Devuelve una Intencion o None si es conversación normal."""
    acciones = acciones or {}
    if _TECNICO.match(texto) or _TECNICO_DENTRO.search(texto):
        return Intencion(
            "tecnico", ["El usuario ha escrito algo que parece un comando u opción de terminal. Tú no "
                        "ejecutas lo que se pega en el chat. Dile con tus palabras, en una o dos frases, "
                        "que eso es para la terminal y que en el chat se activa la voz con /habla on."],
            [("/habla on", "En el chat, la voz se activa con /habla on.")],
            fallback="Eso es para la terminal; en el chat usa /habla on.", guardar_historial=False)
    t = sin_acentos(texto)
    if _VOZ_OFF.search(t) and "voz_off" in acciones:
        ok, msg = acciones["voz_off"]()
        return Intencion("voz_off", [f"El usuario te ha pedido apagar la voz. Resultado REAL: {msg}"], fallback=msg)
    if _VOZ_ON.search(t) and "voz_on" in acciones:
        ok, msg = acciones["voz_on"]()
        return Intencion("voz_on", [f"El usuario te ha pedido activar la voz. Resultado REAL: {msg} "
                                    "No digas que ya estás hablando si el resultado dice que se está cargando."],
                         fallback=msg)
    if _VOZ_PREGUNTA.search(t):
        hecho, mencionar = _VOZ.get(estado_voz, _VOZ["no_instalada"])
        return Intencion("voz_pregunta", [hecho], mencionar,
                         fallback=hecho.replace("Tu voz", "Mi voz").replace("Tienes", "Tengo"))
    if _NOMBRE.search(t):
        hecho = (f"El usuario se llama {nombre}." if nombre else
                 "Todavía no sabes cómo se llama el usuario: pregúntaselo con cariño.")
        return Intencion("nombre", [hecho], [(nombre, f"Te llamas {nombre}.")] if nombre else [],
                         fallback=f"Te llamas {nombre}." if nombre else "Aún no me has dicho cómo te llamas.")
    if _YA.match(t):
        if estado_voz == "cargando":
            hecho = "El usuario pregunta «¿ya?». Lo más probable: tu voz sigue cargándose; dile que casi está."
        elif estado_voz in ("lista", "hablando"):
            hecho = "El usuario pregunta «¿ya?». Tu voz ya está lista: díselo."
        else:
            hecho = "El usuario solo ha escrito «ya» y no sabes a qué se refiere: pregúntale brevemente a qué."
        return Intencion("ya", [hecho])
    return None
