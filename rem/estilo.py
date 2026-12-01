"""Estilo de Rem: tono según la conversación y control (en el código) de lo que un modelo pequeño exagera.

La personalidad la pone el prompt; el código solo evita los vicios típicos: coletillas en bucle, el nombre del
usuario en cada frase, acciones/emojis a cascoteo, hablar en masculino y el gatuneo cuando el tema es serio.
También prepara el texto que se pronuncia (sin acciones, emojis ni rutas).
"""
import re
from collections import deque

from .texto import sin_acentos

_FAM = {"nya": r"nya+n?", "miau": r"miau+|miao|meow(?:\s+meow)*", "mrrp": r"mrr+p|prr+|purr+",
        "hmph": r"hmph|hmpf|tsk|mou"}
_RE_MARCA = re.compile(r"\b(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _FAM.items()) + r")\b~*", re.I)
_RE_ACCION = re.compile(r"\*(?!\*)[^*\n]{2,80}\*")
_ETIQUETA_VOZ = re.compile(
    r"(?i)(?:\[(?:alegr[ií]a|feliz|triste|sorpresa|enfadad[oa]|neutr[oa]|pausa|risa|suspiro|"
    r"happy|sad|neutral|laugh|sigh|whisper|pause)\]|</?(?:emotion|prosody|break)\b[^>]*>)")
_RE_ACCION_MD = re.compile(r"(?<!\*)\*(?![\s*])[^*\n]{2,80}(?<!\s)\*(?!\*)")
_RE_NEGRITA = re.compile(r"\*\*([^*\n]+)\*\*")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF][\uFE0F\u200d]*")
_EMOJI_FELINO = frozenset("🐱🐈🐾😺😸😹😻😼😽🙀😿😾")
_FIN_FRASE = re.compile(r"[.!?…]+[\"»”')\]]*\s+|\n+")
_FIN_FRASE_MD = re.compile(r"(?<!\d)[.!?…]+[\"»”')\]*_`]*(?:[ \t]+|\n+)|\n+")
_CERCA = re.compile(r"^ {0,3}(`{3,}|~{3,})[^\n]*(?:\n|$)")
_VINETA = re.compile(r"^ {0,3}\*[ \t]")
_CODIGO_EN_LINEA = re.compile(r"(`+[^`\n]+`+)")
_SALUDO_INICIAL = re.compile(
    r"^(?:hola|hey|ey|buenas(?: tardes| noches)?|buenos d[ií]as)(?=[\s!.,¿?]|$)", re.I
)
_SALUDO_DE_RELLENO = re.compile(
    r"^\s*¡?(?:hola|hey|ey|buenas)[!.…]+\s*"
    r"(?:¿(?:qu[eé] tal|c[oó]mo est[aá]s)\?\s*)?",
    re.I,
)
_PREGUNTA_DE_SALUDO = re.compile(r"^\s*¿(?:qu[eé] tal|c[oó]mo est[aá]s)\?\s*", re.I)
_BORRAR = "\0"
_ADJ = ("listo cansado contento preparado seguro ocupado encantado agradecido sorprendido nervioso "
        "emocionado confundido enfadado harto agotado tranquilo despierto dispuesto animado asustado "
        "avergonzado equivocado convencido decidido orgulloso aburrido molesto ilusionado tonto bobo "
        "perdido preocupado").split()
_RE_FEM = re.compile(
    r"\b(estoy|estaba|estuve|estaré|me siento|me sentía|me quedo|quedé|me puse|me pongo|soy|era|seré)"
    r"\s+((?:muy|bastante|un poco|tan|súper|super|demasiado|algo|medio)\s+)?(" + "|".join(_ADJ) + r")\b", re.I)

# (marcas gatunas, acciones, emojis) permitidos por respuesta según el tono
LIMITES = {"normal": (2, 1, 2), "jugueton": (2, 1, 2), "emocionada": (2, 1, 2),
           "tecnico": (1, 0, 1), "carinoso": (0, 0, 1), "serio": (0, 0, 0)}
DIRECTIVAS = {
    "normal": "cálido, cercano y ligeramente travieso; responde breve si basta con una frase.",
    "jugueton": "Usa humor ligero cuando encaje con lo que pide el usuario.",
    "emocionada": "entusiasta; das opiniones concretas con argumentos y desarrollas lo necesario.",
    "tecnico": "compañera técnica clara y precisa; explica los pasos necesarios y, como mucho, una broma suave.",
    "carinoso": "cariñosa, tranquila y comprensiva; dedica espacio a lo importante, sin bromas ni gatuneo.",
    "serio": "serio y maduro; responde con tacto y claridad, sin bromas, sin gatuneo y sin emojis."}
_SERIO = ("murio", "ha muerto", "han muerto", "ha fallecido", "muerte de", "fallecio", "funeral", "cancer", "hospital", "suicid", "depresion", "ansiedad",
          "ataque de panico", "accidente", "violencia", "abuso", "emergencia", "urgente", "diagnostico",
          "luto", "duelo", "tema serio", "hablar en serio", "quiero morir")
_ANIMO = ("mal dia", "estoy mal", "me siento mal", "triste", "agobiad", "estresad", "frustrad", "harto",
          "no puedo mas", "me ha salido mal", "no me sale", "estoy fatal", "de bajon", "llorar", "lloro",
          "rabia", "cabread", "enfadad", "me siento solo", "estoy cansad", "mal rato")
_TECNICO = ("python", "codigo", "error", " bug", "funcion", "script", "terminal", "compil", "traceback",
            "excepcion", "variable", "git ", "linux", "pacman", "driver", "gpu", "programa", "instal",
            "config", "json", " api")
_JUEGO = ("juego", "jugar", "partida", "build", "cyberpunk", "steam", "videojuego", "consola", "mision",
          "personaje", "boss", "gamer")
_BROMA = ("me aburro", "aburrid", "chiste", "gracios", "divertid", "jaja", "jeje", "jiji", "xd", "lol")


def detectar_tono(texto, anterior="normal", restantes=0):
    """Tono de la respuesta según lo que dice el usuario. Devuelve (tono, turnos_que_se_mantiene)."""
    t = " " + sin_acentos(texto) + " "
    if any(k in t for k in _SERIO):
        return "serio", 3
    if any(k in t for k in _ANIMO):
        return "carinoso", 2
    if restantes > 0 and not any(k in t for k in _BROMA):
        return anterior, restantes - 1   # un tema serio no se deja de golpe
    if any(k in t for k in _TECNICO):
        return "tecnico", 0
    if any(k in t for k in _BROMA):
        return "jugueton", 0
    if any(k in t for k in _JUEGO):
        return "emocionada", 0
    return "normal", 0


class Segmentador:
    """Convierte el texto que llega a trozos en frases completas (sin cortar *acciones*)."""

    def __init__(self, markdown=False):
        self.buf = ""
        self.markdown = markdown

    def alimentar(self, trozo):
        self.buf += trozo
        if self.markdown:
            return self._alimentar_markdown()
        frases = []
        while True:
            fin = next((m.end() for m in _FIN_FRASE.finditer(self.buf)
                        if self.buf.count("*", 0, m.start()) % 2 == 0), None)
            if fin is None:
                break
            frases.append(self.buf[:fin].strip())
            self.buf = self.buf[fin:]
        return [f for f in frases if f]

    def _alimentar_markdown(self):
        trozos = []
        while self.buf:
            cerca = _CERCA.match(self.buf)
            if cerca:
                cierre = re.search(r"(?m)^ {0,3}" + cerca[1][0] + r"{%d,}[ \t]*(?:\n|$)" % len(cerca[1]),
                                   self.buf[cerca.end():])
                if not cierre:
                    break
                fin = cerca.end() + cierre.end()
            else:
                inicio = _VINETA.match(self.buf)
                offset = inicio.end() if inicio else 0
                fin = next((m.end() for m in _FIN_FRASE_MD.finditer(self.buf)
                            if m[0].endswith("\n") or
                            (self.buf.count("*", offset, m.end()) % 2 == 0
                             and self.buf.count("`", offset, m.end()) % 2 == 0)), None)
                if fin is None:
                    break
            trozos.append(self.buf[:fin])
            self.buf = self.buf[fin:]
        return trozos

    def resto(self):
        r, self.buf = self.buf if self.markdown else self.buf.strip(), ""
        return r


def bloque_codigo(texto):
    return _CERCA.match(texto) is not None


def empieza_con_saludo(texto):
    return bool(_SALUDO_INICIAL.match(texto.lstrip("¡ \t\r\n")))


def separar_saludo(texto, tras_saludo=False):
    coincidencia = _SALUDO_DE_RELLENO.match(texto)
    if tras_saludo and coincidencia is None:
        coincidencia = _PREGUNTA_DE_SALUDO.match(texto)
    if coincidencia is None:
        return "", texto
    return coincidencia[0], texto[coincidencia.end():]


def feminizar(texto):
    """'estoy listo' -> 'estoy lista' (solo cuando habla de sí misma)."""
    return _RE_FEM.sub(lambda m: f"{m.group(1)} {m.group(2) or ''}{m.group(3)[:-1]}a", texto)


def _mayuscula_inicial(t):
    for i, c in enumerate(t):
        if c.isalpha():
            return t[:i] + c.upper() + t[i + 1:]
    return t


def _tidy(t):
    t = re.sub(r"\s{2,}", " ", t)
    return re.sub(r"\s+([,.;!?…])", r"\1", t).strip(" ,;")


class Gobernador:
    """Aplica los límites de estilo frase a frase. 'correcciones' cuenta lo que ha tenido que arreglar."""

    def __init__(self, nombre_fn=None):
        self.nombre_fn = nombre_fn or (lambda: "")
        self.con_marca = deque(maxlen=2)
        self.fams_prev, self.accion_prev = set(), False
        self.hmph_hace = self.sin_nombre = 99
        self.correcciones = 0
        self.nueva_respuesta()

    def nueva_respuesta(self, tono="normal", permitir_nombre=False, *, felino=True):
        self.tono, self.permitir_nombre = tono, permitir_nombre
        self.felino = felino
        self.max_marcas, self.max_acc, self.max_emo = LIMITES.get(tono, LIMITES["normal"])
        if not felino:
            self.max_marcas = self.max_acc = 0
        if len(self.con_marca) == 2 and all(self.con_marca):
            self.max_marcas = min(self.max_marcas, 1)   # no gatunear en todas las respuestas seguidas
        self._nm = self._na = self._ne = 0
        self._fams, self._n = set(), False

    def cerrar_respuesta(self):
        self.con_marca.append(self._nm > 0)
        self.fams_prev, self.accion_prev = set(self._fams), self._na > 0
        self.hmph_hace = 0 if "hmph" in self._fams else self.hmph_hace + 1
        self.sin_nombre = 0 if self._n else self.sin_nombre + 1

    def registrar(self, texto):
        """Anota una respuesta con frases fijas que no pasó por aquí."""
        self.nueva_respuesta()
        self._n = bool(self.nombre_fn() and re.search(re.escape(self.nombre_fn()), texto, re.I))
        self.cerrar_respuesta()

    def frase(self, f, markdown=False):
        antes = f
        if markdown:
            if bloque_codigo(f) or not f.strip():
                return f
            izquierda, derecha = len(f) - len(f.lstrip()), len(f.rstrip())
            partes = _CODIGO_EN_LINEA.split(f[izquierda:derecha])
            prosa = "".join(p if i % 2 else self._gobernar_prosa(p, markdown)
                            for i, p in enumerate(partes))
            f = antes[:izquierda] + prosa + antes[derecha:]
        else:
            f = _tidy(self._gobernar_prosa(_RE_NEGRITA.sub(r"\1", f), markdown))
            if not re.search(r"[A-Za-zÁÉÍÓÚáéíóúÑñÜü0-9]", f):
                f = ""
        if f != antes:
            self.correcciones += 1
        return f

    def _gobernar_prosa(self, f, markdown):
        return self._nombre(self._emojis(self._acciones(self._marcas(feminizar(f)), markdown)))

    def _marcas(self, f):
        en_frase = {"hay": False}

        def sust(m):
            fam = m.lastgroup
            if (self._nm < self.max_marcas and not en_frase["hay"] and fam not in self.fams_prev
                    and fam not in self._fams and (fam != "hmph" or self.hmph_hace >= 4)):
                self._nm += 1
                self._fams.add(fam)
                en_frase["hay"] = True
                return m.group(0)
            return _BORRAR
        f = _RE_MARCA.sub(sust, f)
        if _BORRAR not in f:
            return f
        inicio = re.match(rf"\s*(?:[¡!]\s*)?{_BORRAR}", f) is not None
        f = re.sub(rf"^\s*(?:[¡!]\s*)?{_BORRAR}[!,.…\s]*", "", f)
        f = re.sub(rf"\s*,?\s*(?:[¡!]\s*)?{_BORRAR}", "", f)
        return _mayuscula_inicial(f) if inicio else f

    def _acciones(self, f, markdown=False):
        def sust(m):
            if self._na < self.max_acc and not self.accion_prev:
                self._na += 1
                return m.group(0)
            return ""
        return (_RE_ACCION_MD if markdown else _RE_ACCION).sub(sust, f)

    def _emojis(self, f):
        en_frase = {"n": 0}

        def sust(m):
            if not self.felino and m.group(0)[0] in _EMOJI_FELINO:
                return ""
            if self._ne < self.max_emo and en_frase["n"] == 0:
                self._ne += 1
                en_frase["n"] += 1
                return m.group(0)
            return ""
        return _EMOJI.sub(sust, f)

    def _nombre(self, f):
        n = self.nombre_fn()
        if not n:
            return f
        e = re.escape(n)
        fin = re.compile(rf",\s*{e}(?=\s*[.!?…]*\s*$)", re.I)
        ini = re.compile(rf"^\s*{e}\s*,\s*", re.I)
        med = re.compile(rf",\s*{e}\s*(?=,)", re.I)
        if not any(p.search(f) for p in (fin, ini, med)):
            return f
        if self.permitir_nombre and not self._n and self.sin_nombre >= 3:
            self._n = True
            return f
        return _mayuscula_inicial(ini.sub("", med.sub("", fin.sub("", f))))


def limpiar_para_voz(texto, interjecciones=False):
    """Solo lo que se debe pronunciar: sin código, rutas, opciones de terminal, acciones ni emojis."""
    t = re.sub(r"```.*?```", " ", texto or "", flags=re.S)
    t = re.sub(r"`[^`]*`", " ", t)
    t = re.sub(r"\[([^\]\n]+)\]\(https?://[^)\n]+\)", r"\1", t)
    t = _ETIQUETA_VOZ.sub(" ", t)
    t = re.sub(r"https?://\S+|www\.\S+", " ", t)
    t = re.sub(r"(?<![\w/])(?:~|\.{1,2})?/(?:[\w.\-]+/)+[\w.\-]*|\b[A-Za-z]:\\\S+", " ", t)
    t = re.sub(r"(?<!\S)--?[A-Za-z][\w-]*(?:=\S+)?", " ", t)
    t = _RE_ACCION.sub(" ", _RE_NEGRITA.sub(r"\1", t))
    t = _EMOJI.sub(" ", t)
    t = _RE_MARCA.sub(lambda m: m.group(0).replace("~", "") if interjecciones else " ", t)
    t = re.sub(r"[*_#<>~|•]+", " ", t)
    t = re.sub(r"[¡¿]\s*(?=[!?.,;]|$)", "", _tidy(t))
    t = re.sub(r"^[!?.,;\s]+", "", t)
    return t if re.search(r"[A-Za-zÁÉÍÓÚáéíóúÑñÜü0-9]", t) else ""


def trocear_para_voz(texto, max_chars=220):
    """Frases de longitud adecuada para hablar. La primera va sola (para empezar cuanto antes)."""
    seg = Segmentador()
    frases = seg.alimentar(texto + " ")
    resto = seg.resto()
    piezas = []
    for f in frases + ([resto] if resto else []):
        while len(f) > max_chars:
            corte = max(f.rfind(sep, 0, max_chars) for sep in (", ", "; ", ": ", " "))
            corte = corte if corte > 20 else max_chars
            piezas.append(f[:corte].strip(" ,;"))
            f = f[corte:].strip(" ,;")
        if f:
            piezas.append(f)
    trozos = []
    for p in piezas:
        if len(trozos) >= 2 and len(trozos[-1]) + 1 + len(p) <= min(max_chars, 120):
            trozos[-1] += " " + p
        else:
            trozos.append(p)
    return trozos
