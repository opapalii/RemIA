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

