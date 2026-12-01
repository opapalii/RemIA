"""Configuración de Rem.

Se guarda en datos/config.json (junto al proyecto). Si falta, se crea con los valores por defecto. Si el archivo
está roto, NO se sobrescribe: se avisa y se usan los valores por defecto.
"""
import copy
import json
import os
import tempfile
from pathlib import Path

from .expresion import PREDETERMINADA as EXPRESION

RAIZ = Path(__file__).resolve().parent.parent
DIR_DATOS = Path(os.environ["REMIA_DATOS"]).resolve() if os.environ.get("REMIA_DATOS") else RAIZ / "datos"
RAIZ_RECURSOS = (Path(os.environ["REMIA_RECURSOS"]).resolve()
                 if os.environ.get("REMIA_RECURSOS") else RAIZ)
RUTA_CONFIG = DIR_DATOS / "config.json"
VERSION = 4
MAX_MENSAJES = 16


def _rutas_chatterbox(sistema=None):
    """Devuelve las rutas predeterminadas del entorno de voz según el sistema."""
    windows = (sistema or os.name) == "nt"
    python = "~/entornos/chatterbox/Scripts/python.exe" if windows else "~/entornos/chatterbox/bin/python"
    return python, "~/chatterbox-es"


_CHATTERBOX_PYTHON, _CHATTERBOX_CODIGO = _rutas_chatterbox()

PREDETERMINADA = {
    "version": VERSION,
    "avatar": {"modelo": "", "runtime": "", "fps": 30},
    "vestuario": {"modelos": [], "seleccionado": "", "automatico": False, "por_modo": {}, "horarios": []},
    "rendimiento": {"perfil": "equilibrado"},
    "expresion": dict(EXPRESION),
    "personaje": {"escena": True, "escena_elegida": False, "mirada": True, "gestos": True,
                  "iniciativa": False, "silencio": False, "reloj": False, "equipo": False,
                  "ventana_activa": False, "reposo_windows": False, "episodios": False, "felino": True},
    "vision": {"ventana": False, "pantalla": False, "imagen": False, "perfil": "equilibrado",
               "resolucion": 1280, "intervalo": 15, "idioma": "es", "excluidas": "",
               "modelo": "", "juego": False, "periodico": False},
    "gaming": {"activado": False, "atajo": "Ctrl+Alt+F9", "perfiles": []},
    "mascota": {"activa": True, "siempre": True, "ancho": 236, "paseo": True,
                "posicion": [], "monitor": "", "atravesable": False,
                "bocadillos": True, "ahorro": False, "pantalla_completa": True,
                "modo": "normal", "frecuencia_movimiento": "normal", "frecuencia_interacciones": "normal"},
    "llm": {
        "provider": "ollama",
    },
    "ollama": {
        "host": "http://127.0.0.1:11434",
        "modelo": "huihui_ai/qwen3.5-abliterated:4b",
        "num_ctx": 4096,
        "temperatura": 0.7,       # muestreo recomendado por Qwen para charla sin «pensar»
        "top_p": 0.8,
        "top_k": 20,
        "presence_penalty": 1.5,  # evita que repita coletillas y frases
        "max_tokens_respuesta": 400,
        "pensar": False,
        "keep_alive": "30m",
        "timeout_s": 180,
        "precargar": True,
    },
    "conversacion": {
        "max_mensajes": MAX_MENSAJES,
        "max_vueltas_herramientas": 4,
        "herramientas": "auto",  # auto (solo si parece una acción) | siempre | nunca
        # Qué dice Rem tras usar una herramienta:
        #   mixto  (recomendado) habla el modelo (con su personalidad) cuando todo ha ido bien;
        #          si algo falla o no se pudo comprobar, frase fija y honesta.
        #   directa  siempre una frase corta y fija (la más rápida).
        #   modelo   siempre habla el modelo.
        "respuesta_tras_herramienta": "mixto",
    },
    "memoria": {
        "activada": False,
        "ruta": "memoria.sqlite3",
        "max_recuerdos_prompt": 5,
        "max_tokens_prompt": 768,
        "embeddings_python": "",
        "embeddings_modelo": "",
        "recuperar_contexto": True,
    },
    "herramientas": {
        "acciones_activas": True,
        "alias_aplicaciones": {},
        "alias_carpetas": {},
        "aplicaciones_autorizadas": [],
        # En Windows, no se busca hasta que el usuario autorice carpetas explícitamente.
        "carpetas_permitidas": [],
        "permisos": {},
        # Aplicaciones que Rem puede abrir. "" = detectar solo; o una ruta/comando manual.
        "aplicaciones": {"brave": "", "steam": ""},
        # Herramientas que piden confirmación antes de ejecutarse.
        "confirmar": ["ejecutar_tarea"],
        "tiempo_max_s": 25,
        # Tareas predefinidas: solo pueden combinar las herramientas de Rem (nada de comandos libres).
        "tareas": {
            "abrir_steam": {
                "descripcion": "Abre Steam",
                "pasos": [{"herramienta": "abrir_aplicacion", "argumentos": {"nombre": "steam"}}],
            }
        },
    },
    "consultas": {"internet": False, "ciudad": "", "searxng": "", "solicitudes_minuto": 12,
                  "permisos": {}},
    "registro": {"acciones": True},
    "musica": {   # Spotify. La API es OPCIONAL (desde feb-2026 exige Premium al dueño de la app)
        "client_id": "",
        "client_secret": "",
        "mercado": "ES",
        "esperar_s": 12,      # segundos que espera a que Spotify arranque
    },
    "salida": {   # voz de Rem (Chatterbox ES-ES en un proceso aparte con su propio Python)
        "activada": False,                              # arrancar con la voz de Rem encendida
        "precargar": True,
        "proveedor": "kokoro",                          # kokoro | chatterbox
        "python_kokoro": str(RAIZ_RECURSOS / ".venv" / "kokoro" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")),
        "kokoro_pitch": 4.0,                            # semitonos, 0 conserva la voz original
        "kokoro_velocidad": 1.1,                        # 1 = velocidad original
        "kokoro_rubberband": (str(RAIZ_RECURSOS / ".venv" / "rubberband" / "rubberband-4.0.0-gpl-executable-windows" / "rubberband.exe")
                               if os.name == "nt" else "rubberband"),
        "python": _CHATTERBOX_PYTHON,                   # Python del entorno de Chatterbox
        "codigo": _CHATTERBOX_CODIGO,                   # código de la demo oficial ES-ES
        "dispositivo": "auto",                          # auto (GPU y, si no cabe, CPU) | cuda | cpu
        "referencia": "",                               # wav opcional tuyo o autorizado para fijar la voz
        "exageracion": 0.5,
        "temperatura": 0.8,
        "cfg_weight": 0.5,
        "max_caracteres": 220,
        "timeout_s": 120,
        "pronunciar_interjecciones": False,             # True: la voz también dice «nya», «miau»...
    },
    "voz": {
        "microfono": "",        # "" = el predeterminado; un número o parte del nombre (mira /micros)
        "idioma": "es",
        "stt_proveedor": "faster-whisper",  # faster-whisper | whisper.cpp
        "faster_python": str(RAIZ_RECURSOS / ".venv" / "stt" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")),
        "faster_modelo": str(RAIZ_RECURSOS / ".venv" / "stt-modelo" / "base"),
        "umbral": 0,            # 0 = automático (ruido de fondo x 3)
        "silencio_s": 1.0,      # pausa máxima para dar la frase por terminada
        "fin_adaptativo": True,
        "atenuar_ruido": False, # atenúa los bloques bajos; desactivado por defecto
        "palabra_activacion": "Rem",
        "conversacion_manos_libres": True,
        "espera_voz_s": 8.0,    # máximo esperando a que empieces a hablar
        "max_s": 20.0,          # duración máxima de una frase
        "whisper": {
            "ejecutable": "",   # "" = buscar whisper-cli en el PATH y en RemIA/whisper
            "modelo": "",       # "" = buscar ggml-*.bin en RemIA/modelos
            "hilos": 0,         # 0 = automático
            "gpu": False,       # False = solo CPU (deja la GPU libre para el modelo de lenguaje)
            "timeout_s": 60,
        },
    },
}

_LIBRES = {"aplicaciones", "tareas"}   # diccionarios cuyo contenido es libre
_PROVEEDORES_LLM = {"ollama"}


def ruta_memoria(cfg, dir_datos=DIR_DATOS):
    """Resuelve la ruta configurada de SQLite de forma multiplataforma.

    Las rutas relativas se interpretan dentro de ``dir_datos``; las absolutas
    se respetan para permitir una ubicación externa elegida por el usuario.
    """
    ruta = Path(cfg.get("memoria", {}).get("ruta", "memoria.sqlite3")).expanduser()
    if ruta.is_absolute():
        return ruta
    return Path(dir_datos) / ruta


def _tipo_ok(valor, modelo):
    if isinstance(modelo, bool):
        return isinstance(valor, bool)
    if isinstance(modelo, (int, float)):
        return isinstance(valor, (int, float)) and not isinstance(valor, bool)
    return isinstance(valor, type(modelo))


def _fusionar(base, extra, avisos, ruta=""):
    """Devuelve base con los valores válidos de extra encima (conserva claves desconocidas)."""
    res = copy.deepcopy(base)
    for clave, valor in extra.items():
        donde = f"{ruta}{clave}"
        if clave not in base:
            res[clave] = valor
        elif isinstance(base[clave], dict) and clave not in _LIBRES:
            if isinstance(valor, dict):
                res[clave] = _fusionar(base[clave], valor, avisos, donde + ".")
            else:
                avisos.append(f"'{donde}' debe ser un bloque; uso el valor por defecto.")
        elif _tipo_ok(valor, base[clave]):
            res[clave] = valor
        else:
            avisos.append(f"'{donde}' tiene un tipo no válido; uso el valor por defecto.")
    return res


def _validar_llm(cfg, avisos):
    proveedor = cfg["llm"]["provider"]
    if proveedor not in _PROVEEDORES_LLM:
        avisos.append(
            f"'llm.provider' no es válido ({proveedor!r}); uso explícitamente 'ollama'."
        )
        cfg["llm"]["provider"] = "ollama"


# Valores por defecto que cambiaron. Solo se actualizan si siguen siendo los de la versión anterior.
_MIGRACIONES = ((2, "conversacion", "herramientas", "siempre", "auto"),
                (2, "ollama", "temperatura", 0.6, 0.5),
                (2, "conversacion", "respuesta_tras_herramienta", "directa", "mixto"),
                (3, "ollama", "temperatura", 0.5, 0.7),
                (4, "conversacion", "max_mensajes", 8, MAX_MENSAJES))


def _migrar(extra, cfg, avisos):
    """Pone al día un config.json antiguo sin pisar lo que hayas cambiado tú."""
    previa = extra.get("version", 1)
    if isinstance(previa, int) and previa >= VERSION:
        return False
    previa = previa if isinstance(previa, int) else 1
    cambios = []
    for destino, bloque, clave, viejo, nuevo in _MIGRACIONES:
        if destino > previa and isinstance(cfg.get(bloque), dict) and cfg[bloque].get(clave) == viejo:
            cfg[bloque][clave] = nuevo
            cambios.append(f"{clave}={nuevo}")
    cfg["version"] = VERSION
    avisos.append(f"He actualizado datos/config.json a la versión {VERSION}"
                  + (f" ({', '.join(cambios)})." if cambios else "."))
    return True


def guardar(cfg, ruta=RUTA_CONFIG):
    """Escritura atómica: o queda el archivo nuevo completo o el anterior intacto."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ruta.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, ruta)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def cargar(ruta=RUTA_CONFIG):
    """Devuelve (configuración, lista_de_avisos)."""
    ruta = Path(ruta)
    avisos = []
    if not ruta.exists():
        cfg = copy.deepcopy(PREDETERMINADA)
        try:
            guardar(cfg, ruta)
        except OSError as e:
            avisos.append(f"No he podido crear {ruta}: {e}")
        return cfg, avisos
    try:
        extra = json.loads(ruta.read_text(encoding="utf-8"))
        if not isinstance(extra, dict):
            raise ValueError("el archivo no contiene un objeto JSON")
    except (OSError, ValueError) as e:
        avisos.append(f"{ruta.name} no es válido ({e}). Uso los valores por defecto y NO lo "
                      "he modificado: arréglalo o bórralo para que se cree uno nuevo.")
        return copy.deepcopy(PREDETERMINADA), avisos
    cfg = _fusionar(PREDETERMINADA, extra, avisos)
    _validar_llm(cfg, avisos)
    if _migrar(extra, cfg, avisos):
        try:
            guardar(cfg, ruta)
        except OSError as e:
            avisos.append(f"No he podido guardar la actualización de la configuración: {e}")
    return cfg, avisos
