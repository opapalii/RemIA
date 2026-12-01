"""Chat de texto de Rem en la terminal (Fase B). Ejecutar con:  python -m rem"""
import queue
import sys
import threading
import time
from datetime import datetime

from . import __version__, config as cfgmod
from .acciones import RegistroAcciones
from .arquitectura import crear_proveedor
from .cerebro import Cerebro
from .habla import Hablante, MotorChatterbox, Reproductor
from .herramientas import Registro
from .memoria import MemoriaError, SQLiteMemoryService, parece_sensible
from .ollama import Cancelacion, OllamaError
from .perfil import Perfil, limpiar_nombre
from .plataforma import Plataforma
from .rutinas import Almacen, describir_paso, ejecutar as ejecutar_rutina
from .voz import ErrorVoz
from .voz.servicio import Voz

AYUDA = """Comandos:
  /ayuda                 esta ayuda
  /salir                 salir (también Ctrl+D)
  /limpiar               olvidar la conversación actual
  /memoria [on|off]      consultar o cambiar la memoria persistente; «recuerda que…» guarda un dato
  /modelo [nombre]       ver o cambiar el modelo (se guarda en la configuración)
  /pensar on|off         activar o no el modo 'pensar' (más lento, razona mejor)
  /herramientas [modo]   ver las herramientas o cambiar el modo: siempre | auto | nunca
  /apps                  Brave y Steam, y cuántas aplicaciones instaladas conozco
  /apps buscar <texto>   qué aplicaciones instaladas encajan con ese nombre
  /apps recargar         volver a leer las aplicaciones instaladas
  /respuesta [modo]      tras una herramienta: mixto (recomendado) | directa | modelo
  /habla on|off          que Rem te conteste con voz (Chatterbox ES-ES);  /silencio la calla al instante
  /decir <texto>         que Rem diga ese texto en voz alta;  /tts  estado y pasos de instalación de su voz
  /rutinas               tus rutinas: frases que programas y lo que hace Rem al oírlas
  /rutina probar|borrar <nombre>   ejecuta o borra una rutina
  /musica                estado de Spotify, tus favoritos y cómo conectar la API
  /musica añadir <nombre> <enlace de Spotify>   guarda un favorito (y /musica borrar <nombre>)
  /hablar  (o /h)        habla tú: Rem te escucha, te transcribe y te contesta
  /voz [on|off]          estado de la voz; con "on", pulsar Enter sin escribir = hablar
  /micros                lista de micrófonos;  /micro [nº o nombre]  elige uno
  /micro on|off          activa o desactiva el micrófono para hablar
  /manoslibres on|off    conversación automática; Ctrl+C detiene la escucha
  /nombre [tu nombre]    ver o guardar cómo te llamas (también vale decir «me llamo Ana»)
  /olvidar nombre        que Rem olvide tu nombre
  /acciones              últimas acciones ejecutadas
  /estado                modelo, versión de Ollama y tiempos de la última respuesta
Ctrl+C mientras Rem responde: la interrumpe sin cerrar el programa."""


class Sesion:
    """Guarda la sesión en datos/sesion.log (se sobrescribe en cada arranque)."""

    def __init__(self, ruta):
        self.ruta = ruta
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(f"Sesión de Rem {datetime.now():%Y-%m-%d %H:%M} - {__version__}\n",
                            encoding="utf-8")
        except OSError:
            self.ruta = None

    def anotar(self, texto):
        if self.ruta is None:
            return
        try:
            with open(self.ruta, "a", encoding="utf-8") as f:
                if parece_sensible("", texto):
                    texto = "[contenido sensible omitido]"
                f.write(texto.rstrip("\n") + "\n")
        except OSError:
            pass


class Salida:
    """Pinta en pantalla lo que Rem va diciendo y las herramientas que usa."""

    def __init__(self, sesion):
        self.sesion = sesion
        self._linea_abierta = False
        self._acumulado = []
        self.turno_privado = False

    def texto(self, s):
        if not self._linea_abierta:
            print("Rem: ", end="")
        print(s, end="", flush=True)
        self._linea_abierta = True
        self._acumulado.append(s)

    def _cerrar_linea(self):
        if self._linea_abierta:
            print()
            self._linea_abierta = False

    def evento(self, ev):
        self._cerrar_linea()
        if ev.get("privado"):
            self.turno_privado = True
            if ev["tipo"] in ("herramienta", "consulta_inicio"):
                print("  [herramienta] " + "".join(c for c in ev["nombre"] if c.isalnum() or c == "_")[:40])
            elif ev["tipo"] == "consulta_fin" and ev["resultado"].fuente:
                print("  [fuente] " + ev["resultado"].fuente)
            return
        if ev["tipo"] == "recuerdo":
            print(f"  [recuerdo] {ev['texto']}")
            self.sesion.anotar(f"[recuerdo] {ev['texto']}")
        elif ev["tipo"] == "aviso":
            print(f"  [aviso] {ev['texto']}")
            self.sesion.anotar(f"[aviso] {ev['texto']}")
        elif ev["tipo"] == "herramienta":
            args = ", ".join(f"{k}={v}" for k, v in (ev["argumentos"] or {}).items())
            print(f"  [herramienta] {ev['nombre']}({args})")
            self.sesion.anotar(f"[herramienta] {ev['nombre']}({args})")
        else:
            r = ev["resultado"]
            estado = ("OK, comprobado" if r.verificado else "OK, sin comprobar") if r.ok else "ERROR"
            print(f"  [resultado] {estado}: {r.mensaje}")
            self.sesion.anotar(f"[resultado] {estado}: {r.mensaje}")

    def fin(self):
        self._cerrar_linea()
        texto = "".join(self._acumulado)
        self._acumulado = []
        return texto


def _preguntar(texto):
    print(f"\n  ? {texto}")
    try:
        r = input("  ¿Lo autorizas? (s/n): ").strip().lower()
    except EOFError:
        return False
    return r in ("s", "si", "sí", "y", "yes")


class AppRem:
    """Lo que el cerebro puede hacer con la voz de Rem (preguntar su estado, encenderla y apagarla)."""

    def __init__(self, hablante):
        self.h = hablante

    def estado_voz(self):
        return self.h.estado

    def activar_voz(self):
        return self.h.activar()

    def desactivar_voz(self):
        return self.h.desactivar()


def _turno(cerebro, texto, salida, hablante=None):
    """Ejecuta un turno en un hilo para poder interrumpirlo con Ctrl+C y pedir confirmaciones."""
    cancelacion = Cancelacion()
    cola = queue.Queue()
    caja_res = {}

    def confirmar(texto_confirmacion):
        evento, caja = threading.Event(), {}
        cola.put((texto_confirmacion, evento, caja))
        evento.wait()
        return caja.get("ok", False)

    def trabajo():
        try:
            voz_consulta = None

            def al_evento(evento):
                nonlocal voz_consulta
                if evento["tipo"] == "consulta_fin":
                    voz_consulta = evento["resultado"].voz
                salida.evento(evento)

            def al_texto(s):
                salida.texto(s)
                if hablante:
                    hablante.decir(voz_consulta or s)
            caja_res["r"] = cerebro.responder(texto, al_texto=al_texto,
                                              al_evento=al_evento, confirmar=confirmar,
                                              cancelacion=cancelacion)
        except OllamaError as e:
            caja_res["e"] = str(e)
        except Exception as e:  # noqa: BLE001
            caja_res["e"] = f"Error inesperado: {type(e).__name__}: {e}"

    hilo = threading.Thread(target=trabajo, daemon=True)
    hilo.start()
    pendiente = None
    try:
        while hilo.is_alive():
            try:
                pendiente = cola.get(timeout=0.1)
            except queue.Empty:
                continue
            pendiente[2]["ok"] = _preguntar(pendiente[0])
            pendiente[1].set()
            pendiente = None
    except KeyboardInterrupt:
        cancelacion.cancelar()
        if hablante:
            hablante.silenciar()
        if pendiente:
            pendiente[2]["ok"] = False
            pendiente[1].set()
        while not cola.empty():
            _, ev, caja = cola.get()
            caja["ok"] = False
            ev.set()
        hilo.join(5)
        caja_res.setdefault("r", {"cancelado": True, "metricas": {}, "texto": ""})
    salida.fin()
    return caja_res


def _linea_metricas(m):
    partes = []
    if m.get("primer_token_s") is not None:
        partes.append(f"{m['primer_token_s']:.1f} s hasta la primera palabra")
    if m.get("tokens_s"):
        partes.append(f"{m['tokens_s']:.0f} tok/s")
    if m.get("llamadas_modelo"):
        partes.append(f"{m['llamadas_modelo']} llamada(s) al modelo")
    if m.get("total_s") is not None:
        partes.append(f"{m['total_s']:.1f} s en total")
    return "  (" + " · ".join(partes) + ")" if partes else ""


def _escuchar(voz):
    """Escucha una frase en un hilo (Ctrl+C la cancela). Devuelve (Escucha | None, error | None)."""
    cancelacion, caja = Cancelacion(), {}

    def aviso(estado):
        if estado == "esperando":
            print("  Escuchando... habla cuando quieras (Ctrl+C cancela).")
        elif estado == "hablando":
            print("  Te oigo...")
        elif estado == "procesando":
            print("  Procesando audio...")

    def trabajo():
        try:
            caja["r"] = voz.escuchar(cancelacion, aviso)
        except ErrorVoz as e:
            caja["e"] = str(e)
        except Exception as e:  # noqa: BLE001
            caja["e"] = f"Error inesperado: {type(e).__name__}: {e}"
    hilo = threading.Thread(target=trabajo, daemon=True)
    hilo.start()
    try:
        while hilo.is_alive():
            hilo.join(0.1)
    except KeyboardInterrupt:
        cancelacion.cancelar()
        hilo.join(5)
        print("  (cancelado)")
        return None, None
    return caja.get("r"), caja.get("e")


def _cmd_voz(linea, voz, cfg, estado, guardar=cfgmod.guardar):
    """Comandos de voz. Devuelve True si el comando era de voz."""
    partes = linea.split(maxsplit=1)
    cmd, arg = partes[0].lower(), (partes[1].strip() if len(partes) > 1 else "")
    if cmd == "/voz":
        if arg.lower() == "on":
            if voz.lista:
                estado["micro"] = True
                estado["voz"] = True
                print("Modo voz activado: pulsa Enter sin escribir nada para hablar.")
            else:
                print("La voz no está lista todavía:")
                print("\n".join(voz.ayuda_instalacion()))
        elif arg.lower() == "off":
            estado["voz"] = False
            print("Modo voz desactivado.")
        else:
            print("\n".join(voz.estado_texto()))
            print(f"Modo voz: {'on' if estado['voz'] else 'off'}   (/hablar para una frase)")
    elif cmd == "/micros":
        try:
            micros = voz.grabadora.listar() if voz.grabadora else []
        except ErrorVoz as e:
            print(e)
            micros = []
        print("\n".join(f"  {i}: {n}" for i, n in micros) if micros else "No veo ningún micrófono.")
    elif cmd == "/manoslibres":
        if arg.lower() == "on":
            if voz.lista and hasattr(voz.reconocedor, "transcribir_pcm"):
                estado["manoslibres"], estado["micro"] = True, True
                print("Manos libres activado. Ctrl+C detiene la escucha.")
            else:
                print("Manos libres requiere un micrófono y reconocimiento en memoria disponibles.")
        elif arg.lower() == "off":
            estado["manoslibres"] = False
            print("Manos libres desactivado.")
        else:
            print("Uso: /manoslibres on|off")
    elif cmd == "/micro":
        if not arg:
            print(f"Micrófono elegido: {cfg['voz'].get('microfono') or 'el predeterminado'}")
        elif arg.lower() == "on":
            if voz.lista:
                estado["micro"], estado["voz"] = True, True
                print("Micrófono activado: pulsa Enter sin escribir para hablar.")
            else:
                print("La voz no está lista todavía:")
                print("\n".join(voz.ayuda_instalacion()))
        elif arg.lower() == "off":
            estado["micro"], estado["voz"] = False, False
            estado["manoslibres"] = False
            print("Micrófono desactivado.")
        else:
            cfg["voz"]["microfono"] = "" if arg.lower() in ("auto", "predeterminado") else arg
            guardar(cfg)
            print(f"Micrófono: {cfg['voz']['microfono'] or 'el predeterminado'} (guardado).")
    else:
        return False
    return True


def _cmd_habla(linea, hablante, cfg, guardar=cfgmod.guardar):
    """Voz de salida de Rem. Devuelve True si el comando era de este grupo."""
    partes = linea.split(maxsplit=1)
    cmd, arg = partes[0].lower(), (partes[1].strip() if len(partes) > 1 else "")
    if cmd == "/habla":
        if arg.lower() == "on":
            ok, msg = hablante.activar()
            print(msg)
            if ok:
                cfg["salida"]["activada"] = True
                guardar(cfg)
        elif arg.lower() == "off":
            print(hablante.desactivar()[1])
            cfg["salida"]["activada"] = False
            guardar(cfg)
        else:
            print(f"Mi voz: {hablante.estado}. Usa /habla on|off  (y /tts para ver los detalles)")
    elif cmd == "/silencio":
        hablante.silenciar()
        print("(en silencio)")
    elif cmd == "/decir":
        if not arg:
            print("Uso: /decir <texto>")
        elif hablante.decir(arg):
            print("(hablando)")
        else:
            print(f"Ahora no puedo hablar (mi voz está {hablante.estado}). Mira /tts.")
    elif cmd == "/tts":
        print("\n".join(hablante.detalle()))
    else:
        return False
    return True


EJEMPLO_RUTINA = ('Enséñame hablando, por ejemplo:\n  Cuando te diga "quiero jugar a Minecraft" abre Modrinth y Discord '
                  'y ponme música de Dua Lipa en Spotify\n(te diré lo que he entendido y solo la guardo si me dices que sí)')


def _cmd_programar(linea, cerebro, registro):
    """Rutinas y música: lo que tú programas. Devuelve True si el comando era de este grupo."""
    partes = linea.split(maxsplit=1)
    cmd, arg = partes[0].lower(), (partes[1].strip() if len(partes) > 1 else "")
    almacen = getattr(cerebro, "rutinas", None)
    if cmd == "/rutinas":
        if not almacen or not almacen.rutinas:
            print("Aún no tienes rutinas.\n" + EJEMPLO_RUTINA)
        for r in (almacen.rutinas.values() if almacen else ()):
            print(f"  {r.nombre}: «{' / '.join(r.frases)}» -> " + "; ".join(describir_paso(p) for p in r.pasos))
        if almacen:
            print(f"(se guardan en {almacen.ruta}; puedes editarlo a mano)")
    elif cmd == "/rutina":
        sub, _, nombre = arg.partition(" ")
        clave = next((n for n in (almacen.rutinas if almacen else {}) if n.lower() == nombre.strip().lower()), None)
        if sub.lower() == "borrar" and nombre:
            print("Rutina borrada." if almacen and almacen.borrar(nombre) else "No tengo ninguna rutina con ese nombre.")
        elif sub.lower() == "probar" and nombre:
            if clave is None:
                print("No tengo ninguna rutina con ese nombre. Mira /rutinas.")
            else:
                for x in ejecutar_rutina(almacen.rutinas[clave], lambda h, a: registro.ejecutar(h, a, confirmar=_preguntar)):
                    estado = ("OK, comprobado" if x["verificado"] else "OK, sin comprobar") if x["ok"] else "ERROR"
                    print(f"  {describir_paso(x['paso'])}: {estado} - {x['mensaje']}")
        else:
            print("Uso: /rutina probar <nombre>  |  /rutina borrar <nombre>   (y /rutinas para verlas)")
    elif cmd == "/musica":
        m = registro.musica
        sub, _, resto = arg.partition(" ")
        if sub.lower() in ("añadir", "anadir", "add") and resto:
            trozos = resto.split()
            if len(trozos) >= 2 and m.favoritos.anadir(" ".join(trozos[:-1]), trozos[-1]):
                print(f"Guardado: «{' '.join(trozos[:-1])}». Ahora puedes decir «ponme {' '.join(trozos[:-1])}».")
            else:
                print("Uso: /musica añadir <nombre> <enlace de Spotify>   (en Spotify: Compartir > Copiar enlace)")
        elif sub.lower() in ("borrar", "quitar") and resto:
            print("Favorito borrado." if m.favoritos.borrar(resto) else "No tengo ese favorito.")
        elif sub.lower() == "api":
            print("API de Spotify (opcional, para que Rem elija y ponga sola cualquier canción):\n"
                  "  1) developer.spotify.com/dashboard > Create app (redirect URI: http://127.0.0.1:8888/callback)\n"
                  "  2) copia client_id y client_secret en datos/config.json > musica\n"
                  "  Ojo: según su guía de febrero de 2026, Spotify exige Premium al dueño de la app. Sin API, usa "
                  "favoritos o la búsqueda.")
        else:
            print(f"Control de Spotify: {m.control.nombre if m.control.disponible else 'NO disponible (falta dbus-send)'}"
                  f" · abierto ahora: {'sí' if m.control.disponible and m.control.corriendo() else 'no'}"
                  f" · API: {'configurada' if m.api.configurado else 'sin configurar'}")
            favs = [f["alias"] for f in m.favoritos.datos.values()]
            print(f"Favoritos: {len(favs)}" + (": " + ", ".join(favs) if favs else "")
                  + "\n  /musica añadir <nombre> <enlace>  ·  /musica borrar <nombre>  ·  /musica api")
    else:
        return False
    return True


def _abrir_memoria(cfg):
    from .embeddings import MiniLM

    opciones = cfg["memoria"]
    python, ruta = opciones.get("embeddings_python"), opciones.get("embeddings_modelo")
    proveedor = MiniLM(python, ruta) if python and ruta else None
    return SQLiteMemoryService(cfgmod.ruta_memoria(cfg, cfgmod.DIR_DATOS), embeddings=proveedor)


def _cmd_memoria(arg, cerebro, cfg):
    opcion = arg.lower()
    if opcion not in ("on", "off"):
        estado = "activa" if cerebro.memoria is not None else "inactiva"
        print(f"Memoria persistente {estado}. Usa /memoria on|off.")
        return
    activar = opcion == "on"
    anterior = cerebro.memoria
    nueva = anterior
    try:
        if activar and anterior is None:
            nueva = _abrir_memoria(cfg)
        bloque = dict(cfg["memoria"], activada=activar)
        cfgmod.guardar(dict(cfg, memoria=bloque))
    except (MemoriaError, OSError) as error:
        if nueva is not anterior:
            nueva.close()
        print(f"No he podido cambiar la memoria: {error}")
        return
    cfg["memoria"] = bloque
    cerebro.memoria = nueva if activar else None
    if not activar:
        cerebro.reiniciar()
        if anterior is not None:
            anterior.close()
    print("Memoria persistente activada." if activar else "Memoria persistente desactivada.")


def _comando(linea, cerebro, cliente, plat, registro, acciones, cfg, perfil):
    """Procesa un /comando. Devuelve False si hay que salir."""
    partes = linea.split(maxsplit=1)
    cmd, arg = partes[0].lower(), (partes[1].strip() if len(partes) > 1 else "")
    if cmd in ("/salir", "/exit", "/quit"):
        return False
    if cmd == "/ayuda":
        print(AYUDA)
    elif cmd == "/limpiar":
        cerebro.reiniciar()
        print("Conversación reiniciada.")
    elif cmd == "/memoria":
        _cmd_memoria(arg, cerebro, cfg)
    elif cmd == "/modelo":
        try:
            if not arg:
                print(f"Modelo actual: {cerebro.modelo}")
                print("Instalados: " + (", ".join(cliente.modelos()) or "ninguno"))
            else:
                real = cliente.nombre_real(arg)
                if real is None:
                    print(f"'{arg}' no está descargado. Descárgalo con: ollama pull {arg}")
                else:
                    cfg["ollama"]["modelo"] = real
                    cfgmod.guardar(cfg)
                    cerebro.reiniciar()
                    print(f"Modelo cambiado a {real} (guardado en la configuración).")
        except OllamaError as e:
            print(e)
    elif cmd == "/pensar":
        if arg.lower() in ("on", "off"):
            cfg["ollama"]["pensar"] = arg.lower() == "on"
            print(f"Modo pensar: {arg.lower()} (solo en esta sesión).")
        else:
            print(f"Modo pensar: {'on' if cfg['ollama']['pensar'] else 'off'}. Usa /pensar on|off")
    elif cmd == "/herramientas":
        if arg.lower() in ("siempre", "auto", "nunca"):
            cerebro.modo_herramientas = arg.lower()
            print(f"Modo de herramientas: {arg.lower()} (solo en esta sesión).")
        else:
            print(f"Modo: {cerebro.modo_herramientas}. Herramientas: {', '.join(registro.nombres())}")
    elif cmd == "/apps":
        sub, _, resto = arg.partition(" ")
        if sub.lower() == "recargar":
            registro.apps.recargar()
            print(f"Catálogo recargado: {len(registro.apps.entradas())} aplicaciones.")
        elif sub.lower() == "buscar":
            encontradas = registro.apps.buscar(resto.strip(), limite=10)
            if not encontradas:
                print("  Ninguna aplicación instalada encaja con ese nombre.")
            for puntos, e in encontradas:
                print(f"  {e.nombre}  [{e.origen}, encaje {puntos}]")
        else:
            manual = cfg["herramientas"].get("aplicaciones", {})
            for nombre in ("brave", "steam", "explorador_de_archivos"):
                orden, detalle = plat.localizar(nombre, manual.get(nombre, ""))
                if orden is None:
                    print(f"  {nombre}: NO encontrado. {detalle}")
                else:
                    print(f"  {nombre}: {orden.comando[0] if orden.comando else orden.startfile}")
            instaladas = [e for e in registro.apps.entradas() if e.origen == "instalada"]
            print(f"  + {len(instaladas)} aplicaciones instaladas que puedo abrir "
                  "(prueba: /apps buscar discord)")
    elif cmd == "/acciones":
        lineas = acciones.resumen(10)
        print("\n".join(lineas) if lineas else "Todavía no he ejecutado ninguna acción.")
    elif cmd == "/nombre":
        if not arg:
            print(f"Te llamas {perfil.nombre}." if perfil.nombre
                  else "Todavía no sé cómo te llamas. Usa /nombre Tu Nombre o dime «me llamo ...».")
        elif perfil.guardar_nombre(arg):
            print(f"Vale, te llamarás {perfil.nombre} para mí.")
        else:
            print("Eso no parece un nombre (usa solo letras, hasta 3 palabras).")
    elif cmd == "/olvidar":
        if arg.lower() == "nombre":
            print("He olvidado tu nombre." if perfil.olvidar_nombre() else "No tenía tu nombre guardado.")
        else:
            print("Uso: /olvidar nombre")
    elif cmd == "/respuesta":
        if arg.lower() in ("mixto", "directa", "modelo"):
            cfg["conversacion"]["respuesta_tras_herramienta"] = arg.lower()
            print(f"Respuesta tras herramientas: {arg.lower()} (solo en esta sesión).")
        else:
            print("Respuesta tras herramientas: "
                  f"{cfg['conversacion']['respuesta_tras_herramienta']}. Usa /respuesta mixto|directa|modelo")
    elif cmd == "/estado":
        try:
            print(f"Ollama {cliente.version()} · modelo {cerebro.modelo} · pensar "
                  f"{'on' if cfg['ollama']['pensar'] else 'off'} · herramientas {cerebro.modo_herramientas}")
        except OllamaError as e:
            print(e)
        print(_linea_metricas(cerebro.ultima).strip() or "Aún no hay respuestas medidas.")
    else:
        print("No conozco ese comando. Escribe /ayuda.")
    return True


def _precargar(cliente, cfg, sesion):
    def trabajo():
        t0 = time.perf_counter()
        try:
            cliente.precargar(cfg["ollama"]["modelo"], cfg["ollama"]["keep_alive"])
            msg = f"(Modelo listo en {time.perf_counter() - t0:.1f} s)"
        except OllamaError as e:
            msg = f"(No he podido cargar el modelo: {e})"
        print("\n" + msg)
        sesion.anotar(msg)
    threading.Thread(target=trabajo, daemon=True).start()


def main(argv=None):
    cfg, avisos = cfgmod.cargar()
    plat = Plataforma()
    acciones = RegistroAcciones(cfgmod.DIR_DATOS / "acciones.log",
                                activo=cfg["registro"].get("acciones", True), privado=True)
    registro = Registro(cfg, plat, acciones, datos_dir=cfgmod.DIR_DATOS, seguro=True,
                        guardar_config=lambda nueva: cfgmod.guardar(nueva, cfgmod.RUTA_CONFIG))
    cliente, proveedor = crear_proveedor(cfg)
    try:
        voz = Voz.crear(cfg, cfgmod.RAIZ)
    except Exception as e:  # noqa: BLE001 - la voz es opcional: nunca debe impedir arrancar
        voz = Voz(cfg, None, None, [f"No he podido preparar la voz: {e}"], cfgmod.RAIZ)
    estado = {"voz": False, "micro": True}
    estado["avisos_voz"] = queue.SimpleQueue()
    perfil = Perfil(cfgmod.DIR_DATOS / "perfil.json")
    hablante = Hablante(cfg["salida"], MotorChatterbox(cfg["salida"], cfgmod.RAIZ), Reproductor())
    voz.bloqueo_externo = hablante.esperando    # no te escucha mientras Rem habla
    rutinas = Almacen(cfgmod.DIR_DATOS / "rutinas.json")
    avisos += rutinas.avisos
    cerebro = Cerebro(cfg, cliente, registro, perfil, app=AppRem(hablante), rutinas=rutinas,
                      proveedor=proveedor)
    parar_agenda = threading.Event()

    def avisar(texto):
        print(f"\n{texto}", flush=True)
        if not cfg["personaje"].get("silencio", False):
            if estado.get("manoslibres"):
                estado["avisos_voz"].put(texto)
            else:
                hablante.decir(texto)

    agenda = threading.Thread(target=registro.agenda.vigilar, daemon=True,
                              args=(parar_agenda, avisar, lambda t: print(t, flush=True)))
    agenda.start()
    try:
        if cfg["memoria"]["activada"]:
            try:
                cerebro.memoria = _abrir_memoria(cfg)
            except MemoriaError as error:
                avisos.append(str(error))
        return _consola(cfg, avisos, cerebro, cliente, registro, acciones, plat, perfil,
                        voz, hablante, estado)
    finally:
        parar_agenda.set()
        registro.agenda.cambio.set()
        agenda.join(timeout=1.5)
        if cerebro.memoria is not None:
            cerebro.memoria.close()
        hablante.cerrar()


def _consola(cfg, avisos, cerebro, cliente, registro, acciones, plat, perfil, voz, hablante, estado):
    sesion = Sesion(cfgmod.DIR_DATOS / "sesion.log")
    if hasattr(hablante, "oyentes"):
        hablante.oyentes.append(lambda e: print("  Reproduciendo...")
                                if estado.get("manoslibres") and e.get("tipo") == "inicio" else None)

    print(f"Rem · {__version__}")
    for a in avisos + registro.avisos:
        print(f"Aviso: {a}")
    threading.Thread(target=registro.apps.entradas, daemon=True).start()  # lee las apps instaladas
    try:
        version = cliente.version()
        nombre = cliente.nombre_real(cfg["ollama"]["modelo"])
        print(f"Ollama {version} · modelo: {cerebro.modelo}")
        if nombre is None:
            print(f"Ese modelo no está descargado. Descárgalo con: ollama pull {cerebro.modelo}")
        else:
            cfg["ollama"]["modelo"] = nombre
            if cfg["ollama"].get("precargar", True):
                print("(Cargando el modelo en segundo plano; puedes empezar a escribir.)")
                _precargar(cliente, cfg, sesion)
    except OllamaError as e:
        print(e)
    print("Voz (tú): " + ("lista, escribe /hablar" if voz.lista else "no está lista, escribe /voz para ver qué falta"))
    if cfg["salida"].get("activada") and cfg["salida"].get("precargar", True) and hablante.estado != "no_instalada":
        print("Voz (Rem): " + hablante.activar()[1])
    else:
        print(f"Voz (Rem): {hablante.estado} (escribe /habla on; /tts para los detalles)")
    print("Escribe /ayuda para ver los comandos.\n")

    while True:
        automatico = estado.get("manoslibres", False)
        if automatico:
            try:
                if hablante.estado == "apagada":
                    hablante.activar()
                while hablante.estado == "cargando":
                    time.sleep(0.1)
                if hablante.estado in ("error", "no_instalada", "apagada"):
                    print("No puedo activar la voz de salida; manos libres desactivado.")
                    estado["manoslibres"] = False
                    continue
                avisos_voz = estado.get("avisos_voz")
                if avisos_voz is not None:
                    while not avisos_voz.empty():
                        aviso = avisos_voz.get_nowait()
                        if not cfg["personaje"].get("silencio", False):
                            hablante.decir(aviso)
                while hablante.esperando():
                    time.sleep(0.1)
            except KeyboardInterrupt:
                hablante.silenciar()
                estado["manoslibres"] = False
                print("Manos libres desactivado.")
                continue
            linea = "/hablar"
        else:
            try:
                linea = input("Tú: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
        hablar = automatico or linea.lower() in ("/hablar", "/h") or (not linea and estado["voz"])
        if hablar and not estado.get("micro", True):
            print("El micrófono está desactivado; usa /micro on.")
            continue
        if hablante.esperando():
            if hablar:
                print("Estoy hablando; espera a que termine o usa /silencio.")
                continue
            hablante.silenciar()
        if hablar:
            r, err = _escuchar(voz)
            if err:
                print(err)
                if automatico:
                    estado["manoslibres"] = False
                continue
            if r is None or r.motivo == "cancelado":
                if automatico:
                    estado["manoslibres"] = False
                    print("Manos libres desactivado.")
                continue
            if not r.texto:
                print("  No te he entendido (o no he oído nada).")
                continue
            print(f"Tú (voz): {r.texto}")
            print(f"  ({r.grabacion_s:.1f} s grabando · {r.reconocimiento_s:.1f} s reconociendo)")
            linea = r.texto
        elif not linea:
            continue
        if linea.startswith("/") and not hablar:
            sesion.anotar(f"Tú: {linea}")
            if (_cmd_voz(linea, voz, cfg, estado) or _cmd_habla(linea, hablante, cfg)
                    or _cmd_programar(linea, cerebro, registro)):
                continue
            if not _comando(linea, cerebro, cliente, plat, registro, acciones, cfg, perfil):
                break
            continue
        salida = Salida(sesion)
        if automatico:
            print("  Procesando respuesta...")
        res = _turno(cerebro, linea, salida, hablante)
        if not salida.turno_privado:
            sesion.anotar(f"Tú: {linea}")
        if "e" in res:
            print(res["e"])
            sesion.anotar(f"[error] {res['e']}")
            continue
        r = res["r"]
        if r.get("cancelado"):
            if automatico:
                estado["manoslibres"] = False
            print("  (interrumpido)")
            sesion.anotar("[interrumpido]")
        elif not r["texto"]:
            print("Rem: (no ha dicho nada)")
        if not salida.turno_privado:
            sesion.anotar(f"Rem: {r['texto']}")
        linea_m = _linea_metricas(r["metricas"])
        if linea_m:
            print(linea_m)
            sesion.anotar(linea_m.strip())
    print("¡Hasta luego!")
    return 0
