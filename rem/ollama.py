"""Cliente mínimo de Ollama (solo librería estándar).

- chat() va devolviendo el texto a medida que llega (streaming) y las llamadas a herramientas.
- Se puede cancelar en cualquier momento desde otro hilo (Cancelacion.cancelar()).
- Los errores se convierten en mensajes que se entienden.
"""
import http.client
import ipaddress
import json
import queue
import socket
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit


class OllamaError(Exception):
    pass


class OllamaNoDisponible(OllamaError):
    pass


class ModeloNoEncontrado(OllamaError):
    pass


class SinHerramientas(OllamaError):
    pass


class Cancelado(Exception):
    pass


class Cancelacion:
    """Interruptor compartido entre hilos: al cancelar cierra la conexión abierta."""

    def __init__(self):
        self._evento = threading.Event()
        self._cierres = []
        self._lock = threading.Lock()

    @property
    def cancelada(self):
        return self._evento.is_set()

    def registrar(self, cierre):
        with self._lock:
            if not self._evento.is_set():
                self._cierres.append(cierre)
                return
        _llamar(cierre)

    def quitar(self, cierre):
        with self._lock:
            if cierre in self._cierres:
                self._cierres.remove(cierre)

    def cancelar(self):
        self._evento.set()
        with self._lock:
            cierres, self._cierres = self._cierres, []
        for c in cierres:
            _llamar(c)


def _llamar(f):
    try:
        f()
    except Exception:
        pass


def _mensaje_http(e):
    try:
        cuerpo = e.read().decode("utf-8", errors="replace")
        try:
            return str(json.loads(cuerpo).get("error", cuerpo))
        except ValueError:
            return cuerpo
    except Exception:
        return str(e)


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Cliente:
    def __init__(self, host="http://127.0.0.1:11434", timeout_s=180):
        self.host = host.rstrip("/")
        self.timeout_s = timeout_s
        self._sin_think = set()  # modelos que rechazan el parámetro 'think'
        try:
            local = ipaddress.ip_address(urlsplit(self.host).hostname).is_loopback
        except ValueError:
            local = False
        self._abrir = (urllib.request.build_opener(urllib.request.ProxyHandler({}), _SinRedireccion()).open
                       if local else urllib.request.urlopen)

    # ------------------------------------------------------------ utilidades
    def _peticion(self, ruta, datos=None):
        return urllib.request.Request(
            self.host + ruta, method="GET" if datos is None else "POST",
            data=None if datos is None else json.dumps(datos).encode("utf-8"),
            headers={"Content-Type": "application/json"})

    def _json(self, ruta, datos=None, espera=10):
        try:
            with self._abrir(self._peticion(ruta, datos), timeout=espera) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            raise OllamaError(_mensaje_http(e)) from None
        except urllib.error.URLError as e:
            raise OllamaNoDisponible(self._texto_no_disponible()) from e
        except TimeoutError as e:
            raise OllamaError("Ollama no responde (tiempo agotado).") from e

    def _texto_no_disponible(self):
        return (f"No encuentro Ollama en {self.host}. Ábrelo (icono de la llama en la bandeja "
                "de Windows, o 'ollama serve') y vuelve a intentarlo.")

    # --------------------------------------------------------------- consultas
    def version(self):
        return self._json("/api/version").get("version", "?")

    def informacion(self, modelo):
        return self._json("/api/show", {"model": modelo})

    def residentes(self):
        return self._json("/api/ps", espera=3).get("models", [])

    def modelos(self):
        return [m.get("name", "") for m in self._json("/api/tags").get("models", [])]

    def nombre_real(self, modelo):
        """Nombre tal y como lo guarda Ollama (ignora mayúsculas), o None si no está."""
        for n in self.modelos():
            if n.lower() == modelo.lower():
                return n
        return None

    def precargar(self, modelo, keep_alive="30m"):
        """Carga el modelo en memoria sin generar texto (evita la espera en la 1.ª respuesta)."""
        self._json("/api/generate", {"model": modelo, "keep_alive": keep_alive},
                   espera=self.timeout_s)

    def descargar(self, modelo):
        try:
            self._json("/api/generate", {"model": modelo, "keep_alive": 0}, espera=30)
        except OllamaError:
            pass

    # -------------------------------------------------------------------- chat
    def chat(self, modelo, mensajes, herramientas=None, opciones=None, pensar=False,
             keep_alive="30m", cancelacion=None):
        """Generador: ('texto', str) | ('llamadas', [..]) | ('fin', {estadísticas})."""
        usar_think = modelo not in self._sin_think
        emitido = False
        try:
            for evento in self._chat(modelo, mensajes, herramientas, opciones,
                                     pensar if usar_think else None, keep_alive, cancelacion):
                emitido = True
                yield evento
        except OllamaError as e:
            if usar_think and not emitido and "think" in str(e).lower():
                self._sin_think.add(modelo)  # este modelo no admite 'think': reintento sin él
                yield from self._chat(modelo, mensajes, herramientas, opciones, None,
                                      keep_alive, cancelacion)
            else:
                raise

    def _conexion(self):
        p = urlsplit(self.host)
        https = p.scheme == "https"
        cls = http.client.HTTPSConnection if https else http.client.HTTPConnection
        return cls(p.hostname, p.port or (443 if https else 80), timeout=self.timeout_s)

    def _chat(self, modelo, mensajes, herramientas, opciones, pensar, keep_alive, cancelacion):
        """Consume la red en segundo plano para que cancelar nunca dependa de recv()."""
        if cancelacion is not None and cancelacion.cancelada:
            raise Cancelado()
        eventos = queue.Queue()

        def trabajo():
            try:
                for evento in self._chat_bloqueante(modelo, mensajes, herramientas, opciones,
                                                    pensar, keep_alive, cancelacion):
                    eventos.put(("evento", evento))
            except BaseException as e:  # se propaga en el hilo consumidor
                eventos.put(("error", e))
            finally:
                eventos.put(("fin", None))

        threading.Thread(target=trabajo, daemon=True).start()
        while True:
            if cancelacion is not None and cancelacion.cancelada:
                raise Cancelado()
            try:
                tipo, valor = eventos.get(timeout=0.05)
            except queue.Empty:
                continue
            if tipo == "evento":
                yield valor
            elif tipo == "error":
                raise valor
            else:
                return

    def _chat_bloqueante(self, modelo, mensajes, herramientas, opciones, pensar, keep_alive, cancelacion):
        cuerpo = {"model": modelo, "messages": mensajes, "stream": True,
                  "keep_alive": keep_alive, "options": opciones or {}}
        if pensar is not None:
            cuerpo["think"] = bool(pensar)
        if herramientas:
            cuerpo["tools"] = herramientas
        cancelada = (lambda: cancelacion is not None and cancelacion.cancelada)
        if cancelada():
            raise Cancelado()
        conn = self._conexion()
        estado = {"sock": None, "respuesta": None}
        cierre = (lambda: _cortar(conn, estado))
        if cancelacion is not None:
            cancelacion.registrar(cierre)
        try:
            try:
                conn.request("POST", "/api/chat", body=json.dumps(cuerpo).encode("utf-8"),
                             headers={"Content-Type": "application/json"})
                estado["sock"] = conn.sock
                if conn.sock is not None:
                    conn.sock.settimeout(0.2)
                limite_respuesta = time.monotonic() + self.timeout_s
                while True:
                    try:
                        resp = conn.getresponse()
                        break
                    except socket.timeout:
                        if cancelada():
                            raise Cancelado()
                        if time.monotonic() >= limite_respuesta:
                            raise OllamaError(f"Ollama no responde (más de {self.timeout_s} s). "
                                              "¿Se está cargando el modelo?")
                if conn.sock is not None:
                    conn.sock.settimeout(self.timeout_s)
                estado["respuesta"] = resp
            except (ConnectionRefusedError, socket.gaierror) as e:
                if cancelada():
                    raise Cancelado() from e
                raise OllamaNoDisponible(self._texto_no_disponible()) from e
            if resp.status != 200:
                texto = resp.read().decode("utf-8", errors="replace")
                try:
                    texto = str(json.loads(texto).get("error", texto))
                except ValueError:
                    pass
                if resp.status == 400 and "does not support tools" in texto:
                    raise SinHerramientas(f"El modelo '{modelo}' no admite herramientas.")
                if resp.status == 404:
                    raise ModeloNoEncontrado(
                        f"El modelo '{modelo}' no está descargado. Descárgalo con: "
                        f"ollama pull {modelo}")
                raise OllamaError(texto)
            while True:
                crudo = resp.readline()
                if not crudo:  # fin de los datos
                    break
                linea = crudo.strip()
                if not linea:
                    continue
                trozo = json.loads(linea.decode("utf-8"))
                if trozo.get("error"):
                    raise OllamaError(str(trozo["error"]))
                msg = trozo.get("message") or {}
                if msg.get("content"):
                    yield "texto", msg["content"]
                if msg.get("tool_calls"):
                    yield "llamadas", msg["tool_calls"]
                if trozo.get("done"):
                    yield "fin", trozo
                    return
            if cancelada():
                raise Cancelado()
            raise OllamaError("Ollama cerró la conexión antes de terminar la respuesta.")
        except (OSError, ValueError, AttributeError, http.client.HTTPException) as e:
            if cancelada():
                raise Cancelado() from e
            if isinstance(e, (TimeoutError, socket.timeout)):
                raise OllamaError(f"Ollama no responde (más de {self.timeout_s} s). "
                                  "¿Se está cargando el modelo?") from e
            raise OllamaError(f"Error de comunicación con Ollama: {e}") from e
        finally:
            if cancelacion is not None:
                cancelacion.quitar(cierre)
            _llamar(conn.close)


def _cortar(conn, estado):
    """Corta la conexión aunque otro hilo esté esperando datos (shutdown despierta el recv)."""
    conn.auto_open = 0  # si se cancela antes de conectar, que no vuelva a abrirse
    sock = estado.get("sock") or conn.sock
    respuesta = estado.get("respuesta")
    if respuesta is not None:
        _llamar(respuesta.close)
    if sock is not None:
        try:
            sock.settimeout(0.1)
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    _llamar(conn.close)
