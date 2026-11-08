"""Dobles de prueba: una Plataforma que no abre nada de verdad y solo apunta lo que le piden."""
from rem.plataforma import Orden


class PlataformaFalsa:
    sistema = "linux"

    def __init__(self, carpetas=None, apps=None, instaladas=None):
        self.instaladas = list(instaladas or [])
        self.carpetas = dict(carpetas or {})
        self.apps = {"brave": Orden(comando=["/falso/brave"]),
                     "steam": Orden(comando=["/falso/steam"])} if apps is None else dict(apps)
        self.lanzados = []
        self.urls = []
        self.carpetas_abiertas = []
        self.resultado_lanzar = (True, True, "Está en ejecución (lo he comprobado).")

    def aplicaciones_instaladas(self):
        return list(self.instaladas)

    def carpetas_usuario(self):
        return dict(self.carpetas)

    def procesos(self, nombre):
        return [nombre + ".exe"]

    def localizar(self, nombre, manual=""):
        if manual:
            return Orden(comando=[manual]), ""
        orden = self.apps.get(nombre)
        return (orden, "") if orden else (None, "no está instalado")

    def lanzar(self, orden, procesos=(), espera_s=6.0):
        self.lanzados.append(orden)
        self.procesos_pedidos = list(procesos)
        return self.resultado_lanzar

    def navegador_para_urls(self, manual=""):
        return self.apps.get("brave")

    def abrir_url(self, url, navegador=None):
        self.urls.append((url, navegador))
        return True, True, "Está en ejecución (lo he comprobado)."

    def abrir_carpeta(self, ruta):
        self.carpetas_abiertas.append(ruta)
        return True, False, "He pedido abrirla; no puedo comprobar que aparezca."


def app_instalada(nombre, comando, procesos=None):
    """Una aplicación 'instalada' falsa, como las que devuelve Plataforma.aplicaciones_instaladas()."""
    from rem.texto import normalizar
    return {"nombre": nombre, "alias": [normalizar(nombre)], "orden": Orden(comando=list(comando)),
            "procesos": list(procesos or [normalizar(nombre).replace(" ", "")])}


class AppFalsa:
    """Lo que el Cerebro ve de la aplicación: el estado de la voz y dos acciones."""

    def __init__(self, estado="apagada"):
        self.estado, self.llamadas = estado, []

    def estado_voz(self):
        return self.estado

    def activar_voz(self):
        self.llamadas.append("on")
        self.estado = "cargando"
        return True, "He encendido mi voz; la primera vez tarda unos segundos en cargar."

    def desactivar_voz(self):
        self.llamadas.append("off")
        self.estado = "apagada"
        return True, "He apagado mi voz."


class ControlMusicaFalso:
    """Un Spotify de mentira: apunta lo que le piden y cambia de estado como el real."""
    nombre, disponible = "falso", True

    def __init__(self, arranca_tras=0, abre_ok=True, al_abrir=None):
        self.llamadas, self.arranca_tras, self.abre_ok, self.al_abrir = 0, arranca_tras, abre_ok, al_abrir
        self.est = {"estado": "", "titulo": "", "artista": "", "trackid": ""}
        self.abiertos, self.acciones = [], []

    def corriendo(self):
        self.llamadas += 1
        return self.llamadas > self.arranca_tras

    def abrir_uri(self, uri):
        self.abiertos.append(uri)
        if self.al_abrir:
            self.est = self.al_abrir(uri)
        return self.abre_ok

    def estado(self):
        return dict(self.est)

    def accion(self, nombre):
        self.acciones.append(nombre)
        if nombre in ("pausar", "continuar"):
            self.est["estado"] = "Paused" if nombre == "pausar" else "Playing"
        return True


def suena(titulo="Levitating", artista="Dua Lipa", trackid="6habFhsOp2NvshLv26DqMb"):
    return lambda uri: {"estado": "Playing", "titulo": titulo, "artista": artista, "trackid": trackid}
