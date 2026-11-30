"""Consultas HTTPS acotadas. El contenido externo se muestra como datos."""
import http.client
import ipaddress
import json
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit

from .consultas import ConsultaError, Herramienta, esquema, texto
from .herramientas import Resultado

_MAX_BYTES = 512 * 1024
_LOCAL = {"localhost", "127.0.0.1", "::1"}


def _url(url, local=False):
    if len(url) > 2000 or "\\" in url or any(not c.isascii() or not c.isprintable() or c.isspace() for c in url):
        raise ConsultaError("La dirección web no es válida.")
    try:
        p = urlsplit(url)
        puerto = p.port
    except ValueError:
        raise ConsultaError("La dirección web no es válida.")
    if not p.hostname or p.username is not None or p.password is not None:
        raise ConsultaError("Usa una dirección web sin credenciales.")
    if local and p.hostname in _LOCAL and p.scheme in ("http", "https"):
        return p
    if p.scheme != "https" or puerto not in (443, None) or p.hostname in _LOCAL:
        raise ConsultaError("Solo se admiten páginas HTTPS públicas.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z0-9-]+\.?", p.hostname) or p.hostname.endswith((".local", ".internal")):
        raise ConsultaError("Usa un nombre de dominio público.")
    try:
        ipaddress.ip_address(p.hostname)
    except ValueError:
        return p
    raise ConsultaError("Usa un nombre de dominio público.")


def _publica(ip):
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        return (ip.ipv4_mapped is None and ip.sixtofour is None and ip.teredo is None
                and ip not in ipaddress.ip_network("64:ff9b::/96")
                and ip not in ipaddress.ip_network("64:ff9b:1::/48"))
    return True


def descargar(url, comprobar, limite, *, local=False, formato="json"):
    p = _url(url, local)
    es_local = local and p.hostname in _LOCAL
    puerto = p.port or (443 if p.scheme == "https" else 80)
    try:
        ips = {ipaddress.ip_address(r[4][0]) for r in socket.getaddrinfo(
            p.hostname, puerto, type=socket.SOCK_STREAM)}
        if not ips or not all(ip.is_loopback if es_local else _publica(ip) for ip in ips):
            raise ConsultaError("El destino se resolvió a una dirección no permitida.")
        clase = http.client.HTTPSConnection if p.scheme == "https" else http.client.HTTPConnection
        conexion = clase(p.hostname, puerto, timeout=min(4, comprobar()))

        def conectar_ip(_destino, _timeout, origen):
            # La conexión usa las IP ya comprobadas. TLS conserva el nombre original.
            fallo = None
            for ip in sorted(ips, key=lambda x: (x.version, int(x))):
                try:
                    return socket.create_connection((str(ip), puerto), min(4, comprobar()), origen)
                except OSError as error:
                    fallo = error
            raise fallo

        conexion._create_connection = conectar_ip
        limite()
        try:
            ruta = p.path or "/"
            if p.query:
                ruta += "?" + p.query
            conexion.request("GET", ruta, headers={"Accept": "application/json" if formato == "json" else "text/html",
                                                    "User-Agent": "RemIA"})
            with conexion.getresponse() as r:
                if r.status != 200:
                    raise ConsultaError(f"El servicio devolvió HTTP {r.status}.")
                tipo = r.headers.get_content_type()
                if tipo not in ({"application/json"} if formato == "json" else {"text/html", "application/xhtml+xml"}):
                    raise ConsultaError("El servicio devolvió un formato incompatible.")
                contenido = bytearray()
                while len(contenido) <= _MAX_BYTES:
                    comprobar()
                    parte = r.read1(min(16384, _MAX_BYTES + 1 - len(contenido)))
                    if not parte:
                        break
                    contenido.extend(parte)
                if len(contenido) > _MAX_BYTES:
                    raise ConsultaError("La respuesta supera el tamaño permitido.")
                if formato == "json":
                    return json.loads(contenido)
                return contenido.decode(r.headers.get_content_charset() or "utf-8", errors="replace")
        finally:
            conexion.close()
    except (OSError, http.client.HTTPException, ValueError, LookupError) as error:
        if isinstance(error, ConsultaError):
            raise
        raise ConsultaError("No he podido obtener datos actualizados del servicio.")


def endpoint_searxng(url):
    p = _url(url, local=True)
    if p.query or p.fragment:
        raise ConsultaError("Configura la URL base o /search sin parámetros ni fragmentos.")
    return url.rstrip("/") + ("" if p.path.rstrip("/").endswith("/search") else "/search")


def _limpio(valor, longitud):
    if not isinstance(valor, str):
        return ""
    seguro = "".join(c if c.isprintable() or c.isspace() else " " for c in valor)
    return " ".join(seguro.split())[:longitud]


class _Pagina(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.etiqueta = None
        self.ignorar = None
        self.titulo = ""
        self.parrafos = []
        self.principales = []
        self.principal = 0
        self.partes = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "noscript"} and self.ignorar is None:
            self.ignorar = tag
        elif tag in {"main", "article"} and self.ignorar is None:
            self.principal += 1
        elif tag in {"title", "p", "h1", "h2"} and self.ignorar is None:
            self.etiqueta = tag
            self.partes = []

    def handle_endtag(self, tag):
        if tag == self.ignorar:
            self.ignorar = None
        elif tag in {"main", "article"} and self.ignorar is None:
            self.principal = max(0, self.principal - 1)
        elif tag == self.etiqueta and self.ignorar is None:
            linea = _limpio("".join(self.partes), 340)
            if tag == "title":
                self.titulo = linea
            elif linea:
                grupo = self.principales if self.principal else self.parrafos
                if len(grupo) < 6 and linea not in grupo:
                    grupo.append(linea)
            self.etiqueta = None

    def handle_data(self, data):
        if self.etiqueta and not self.ignorar:
            self.partes.append(data)


def buscar(args, comprobar, motor):
    base = motor.opciones.get("searxng", "").strip()
    if not base:
        raise ConsultaError("No hay proveedor de búsqueda configurado. Puedes indicar una instancia SearXNG en Ajustes.")
    periodo = args.get("periodo", "todo")
    parametros = dict(q=args["consulta"], format="json", language="es", safesearch=2)
    if periodo != "todo":
        parametros["time_range"] = {"dia": "day", "mes": "month", "ano": "year"}[periodo]
    respuesta = descargar(endpoint_searxng(base) + "?" + urlencode(parametros), comprobar,
                          motor.autorizar_red, local=True)
    resultados = []
    for r in respuesta.get("results", [])[:20]:
        if not isinstance(r, dict):
            continue
        url = r.get("url")
        if not isinstance(url, str):
            continue
        try:
            _url(url)
        except ConsultaError:
            continue
        titulo = _limpio(r.get("title"), 150)
        if not titulo:
            continue
        fecha = r.get("publishedDate")
        if not isinstance(fecha, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[T ][\d:+.Z-]+)?", fecha):
            fecha = None
        resultados.append(dict(titulo=titulo, url=url, fragmento=_limpio(r.get("content"), 300), fecha=fecha))
        if len(resultados) == 4:
            break
    if not resultados:
        return Resultado(True, "La búsqueda no devolvió resultados utilizables.", True, {"resultados": []})
    lineas = [f"• {r['titulo']} ({r['fecha'] or 'fecha sin confirmar'})\n{r['fragmento']}\n{r['url']}"
              for r in resultados]
    enc = "Resultados de SearXNG." if periodo == "todo" else "Resultados de SearXNG con filtro de fecha solicitado."
    return Resultado(True, enc + "\n\n" + "\n\n".join(lineas), True, {"resultados": resultados},
                     voz="Te dejo las fuentes de la búsqueda en el diálogo.")


def leer_pagina(args, comprobar, motor):
    url = args["url"]
    pagina = _Pagina()
    pagina.feed(descargar(url, comprobar, motor.autorizar_red, formato="html"))
    parrafos = pagina.principales or pagina.parrafos
    if not parrafos:
        raise ConsultaError("La página no ofreció texto en un formato que pueda consultar.")
    limite = parrafos[:3]
    encabezado = f"Extracto de {pagina.titulo or _url(url).hostname}."
    return Resultado(True, encabezado + "\n\n" + "\n\n".join(limite) + "\n\n" + url,
                     True, dict(url=url, titulo=pagina.titulo, extractos=limite),
                     voz="Te dejo el enlace y un extracto en el diálogo.")


def herramientas_web(motor):
    return [
        Herramienta("buscar_web", "Busca información pública. Para actualidad especifica dia, mes o ano.",
                    esquema(("consulta",), consulta=texto(250), periodo=texto(4, "todo", "dia", "mes", "ano")),
                    "SearXNG", lambda a, c: buscar(a, c, motor), 9, True),
        Herramienta("pagina_web", "Extrae texto de una página pública HTTPS indicada por el usuario.",
                    esquema(("url",), url=texto(2000)), "Página pública", lambda a, c: leer_pagina(a, c, motor), 9, True),
    ]
