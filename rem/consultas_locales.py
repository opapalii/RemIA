"""Consultas deterministas al reloj, a los datos del equipo y a SQLite."""
import ast
import math
import operator
import platform
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .consultas import ConsultaError, Herramienta, esquema, texto
from .herramientas import DIAS, MESES, Resultado
from .memoria import SQLiteMemoryService
from .texto import sin_acentos

_ZONAS = {"madrid": "Europe/Madrid", "barcelona": "Europe/Madrid",
          "londres": "Europe/London", "nueva_york": "America/New_York",
          "tokio": "Asia/Tokyo", "utc": "UTC", "local": "local"}
_OPERADORES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
               ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_FUNCIONES = {"sqrt": math.sqrt, "abs": abs, "sin": math.sin, "cos": math.cos,
              "tan": math.tan, "log": math.log10, "ln": math.log, "round": round}
_UNIDADES = {"mm": ("longitud", .001), "cm": ("longitud", .01), "m": ("longitud", 1),
             "km": ("longitud", 1000), "mi": ("longitud", 1609.344), "in": ("longitud", .0254),
             "ft": ("longitud", .3048), "mg": ("masa", .001), "g": ("masa", 1),
             "kg": ("masa", 1000), "lb": ("masa", 453.59237), "ml": ("volumen", .001),
             "l": ("volumen", 1), "s": ("tiempo", 1), "min": ("tiempo", 60), "h": ("tiempo", 3600),
             "km/h": ("velocidad", 1), "m/s": ("velocidad", 3.6), "mph": ("velocidad", 1.609344)}


def _resultado(mensaje, **datos):
    return Resultado(True, mensaje, True, datos)


def _zona(nombre, instante):
    nombre = _ZONAS.get(sin_acentos(nombre).replace(" ", "_"), nombre)
    if nombre == "local":
        return instante.astimezone(), "local"
    if nombre == "UTC":
        return instante, "UTC"
    if m := re.fullmatch(r"UTC([+-])(\d{1,2})(?::([0-5]\d))?", nombre, re.I):
        minutos = int(m[2]) * 60 + int(m[3] or 0)
        if minutos <= 14 * 60:
            zona = timezone(timedelta(minutes=minutos * (-1 if m[1] == "-" else 1)))
            return instante.astimezone(zona), str(zona)
    try:
        return instante.astimezone(ZoneInfo(nombre)), nombre
    except (ZoneInfoNotFoundError, ValueError):
        raise ConsultaError("No puedo resolver esa zona. Usa una zona IANA con tzdata instalado, UTC o un desfase como UTC+02:00.")


def fecha_hora(a, comprobar, reloj=lambda: datetime.now(timezone.utc)):
    instante = reloj().astimezone(timezone.utc)
    ahora, zona = _zona(a.get("zona", "local"), instante)
    fecha = f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}"
    offset = ahora.strftime("%z")
    zona_visible = f"{ahora.tzname() or zona} (UTC{offset[:3]}:{offset[3:]})" if zona == "local" else zona
    datos = dict(instante=ahora.isoformat(timespec="seconds"), zona=zona, dia=DIAS[ahora.weekday()])
    if "hasta" in a:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a["hasta"]):
                raise ValueError
            destino = date.fromisoformat(a["hasta"])
        except ValueError:
            raise ConsultaError("Indica una fecha válida en formato AAAA-MM-DD.")
        dias = (destino - ahora.date()).days
        mensaje = f"Faltan {dias} días naturales para el {destino}." if dias > 0 else (
            f"El {destino} es hoy." if dias == 0 else f"El {destino} fue hace {-dias} días naturales.")
        return _resultado(mensaje, **datos, dias=dias, destino=destino.isoformat())
    if "otra_zona" in a:
        otro, otra = _zona(a["otra_zona"], instante)
        minutos = int((otro.utcoffset() - ahora.utcoffset()).total_seconds() // 60)
        h, m = divmod(abs(minutos), 60)
        signo = "−" if minutos < 0 else "+"
        return _resultado(f"En {zona} son las {ahora:%H:%M} y en {otra} las {otro:%H:%M}. "
                          f"Diferencia de {otra} respecto a {zona} ahora: {signo}{h}:{m:02d}.",
                          **datos, otra_zona=otra, otro_instante=otro.isoformat(), diferencia_min=minutos)
    modo = a.get("modo", "hora")
    mensaje = {"fecha": f"Hoy es {fecha}.", "zona": f"La zona horaria es {zona_visible}.",
               "ambas": f"Hoy es {fecha} y son las {ahora:%H:%M} ({zona_visible}).",
               "hora": f"En {zona_visible} son las {ahora:%H:%M}."}[modo]
    return _resultado(mensaje, **datos, desfase_utc=offset)


def _numero(valor):
    if type(valor) not in (int, float) or not -1e100 <= valor <= 1e100:
        raise ConsultaError("El resultado está fuera del rango de la calculadora.")
    return valor


def _operar(nodo):
    if isinstance(nodo, ast.Constant):
        return _numero(nodo.value)
    if isinstance(nodo, ast.Name) and nodo.id in {"pi", "e"}:
        return getattr(math, nodo.id)
    if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, (ast.UAdd, ast.USub)):
        valor = _operar(nodo.operand)
        return -valor if isinstance(nodo.op, ast.USub) else valor
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPERADORES:
        izq, der = _operar(nodo.left), _operar(nodo.right)
        if isinstance(nodo.op, ast.Pow) and abs(der) > 100:
            raise ConsultaError("La potencia admite exponentes entre −100 y 100.")
        return _numero(_OPERADORES[type(nodo.op)](izq, der))
    if (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and nodo.func.id in _FUNCIONES
            and len(nodo.args) == 1 and not nodo.keywords):
        return _numero(_FUNCIONES[nodo.func.id](_operar(nodo.args[0])))
    raise ConsultaError("La expresión contiene una operación que la calculadora no admite.")


def calcular(a, comprobar):
    original = a["expresion"]
    exp = sin_acentos(original).replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    exp = re.sub(r"(?<=\d),(?=\d)", ".", exp)
    numero = r"[+-]?\d+(?:\.\d+)?"
    if m := re.fullmatch(rf"({numero})\s*([a-z°/]+)\s+(?:a|en)\s+([a-z°/]+)", exp):
        valor, origen, destino = float(m[1]), m[2], m[3]
        origen, destino = origen.lstrip("°"), destino.lstrip("°")
        if origen in {"c", "f", "k"} and destino in {"c", "f", "k"}:
            c = {"c": valor, "f": (valor - 32) * 5 / 9, "k": valor - 273.15}[origen]
            if c < -273.15:
                raise ConsultaError("La temperatura está por debajo del cero absoluto.")
            valor = {"c": c, "f": c * 9 / 5 + 32, "k": c + 273.15}[destino]
            destino = "K" if destino == "k" else "°" + destino.upper()
        elif origen in _UNIDADES and destino in _UNIDADES and _UNIDADES[origen][0] == _UNIDADES[destino][0]:
            valor = valor * _UNIDADES[origen][1] / _UNIDADES[destino][1]
        else:
            raise ConsultaError("Las unidades son incompatibles o no están disponibles.")
        return _resultado(f"El resultado es {_numero(valor):.12g} {destino}.", valor=valor, unidad=destino)
    if m := re.fullmatch(rf"({numero})\s*(?:%|por ciento)\s+de\s+({numero})", exp):
        exp = f"({m[1]}/100)*({m[2]})"
    elif m := re.fullmatch(r"(?:raiz(?: cuadrada)? de |√\s*)(.+)", exp):
        exp = f"sqrt({m[1]})"
    try:
        arbol = ast.parse(exp.strip(), mode="eval")
        if sum(1 for _ in ast.walk(arbol)) > 64:
            raise ConsultaError("La expresión es demasiado larga.")
        valor = _operar(arbol.body)
    except ConsultaError:
        raise
    except (ArithmeticError, SyntaxError, ValueError):
        raise ConsultaError("No puedo calcular esa expresión. Revisa la sintaxis y los valores.")
    visible = str(valor) if isinstance(valor, int) else f"{valor:.12g}"
    return _resultado(f"El resultado es {visible}.", valor=valor)


def memoria_guardada(a, servicio, cfg):
    if servicio is None or not cfg.get("memoria", {}).get("activada"):
        raise ConsultaError("Activa la memoria en Ajustes para consultar tus recuerdos.")
    categoria = a["categoria"]
    sqlite = isinstance(servicio, SQLiteMemoryService)
    if sqlite and categoria in servicio.categorias_desactivadas():
        return _resultado("Esa categoría está desactivada en el chat.", recuerdos=[])
    filtros = {"excluir_desactivadas": True} if sqlite else {}
    recuerdos = servicio.buscar_recuerdos(categoria, categorias=[categoria], limite=6,
                                          incluir_episodios=cfg.get("personaje", {}).get("episodios", False),
                                          **filtros)
    if categoria == "preferencia" and not recuerdos:
        recuerdos = servicio.listar_recuerdos(tipo="preference", incluir_episodios=False,
                                              **filtros)[:6]
    if not recuerdos:
        return _resultado("No encuentro recuerdos guardados de ese tipo.", recuerdos=[])
    datos = []
    for r in recuerdos:
        dia = datetime.fromisoformat(r.actualizado_en).date()
        antiguo = (datetime.now(timezone.utc).date() - dia).days >= 30
        datos.append(dict(texto=r.valor, fecha=dia.isoformat(), posiblemente_desactualizado=antiguo,
                          id=getattr(r, "id", None), actualizado_en=r.actualizado_en))
    lineas = [f"• {r['texto']} (guardado el {r['fecha']}"
              + (", puede estar desactualizado" if r["posiblemente_desactualizado"] else "") + ")." for r in datos]
    return _resultado("En tus recuerdos guardados figura lo siguiente.\n" + "\n".join(lineas), recuerdos=datos)


def sistema(registro, comprobar, campo):
    datos = {}
    if "informacion_sistema" in registro.nombres():
        res = registro.ejecutar("informacion_sistema", {})
        if not res.ok:
            return res
        datos.update(res.datos or {})
        mensaje = res.mensaje
        if datos.get("ram_disponible_mib") is not None and datos.get("ram_total_mib") is not None:
            usada = datos["ram_total_mib"] - datos["ram_disponible_mib"]
            datos["ram_usada_mib"] = usada
            mensaje += f" RAM en uso: {usada / 1024:.1f} GiB."
    else:
        mensaje = f"CPU: {platform.processor() or 'sin identificar'}. GPU sin lectura."
    comprobar()
    datos["sistema_operativo"] = platform.platform()
    mensaje += f" Sistema operativo: {datos['sistema_operativo']}."
    try:
        import psutil
    except ImportError:
        psutil = None
    if psutil is not None:
        memoria = psutil.virtual_memory()
        datos.setdefault("ram_usada_mib", (memoria.total - memoria.available) // 2**20)
        datos.setdefault("ram_total_mib", memoria.total // 2**20)
        if "ram_disponible_mib" not in datos:
            mensaje += f" RAM: {datos['ram_usada_mib'] / 1024:.1f} de {datos['ram_total_mib'] / 1024:.1f} GiB en uso."
        bateria = getattr(psutil, "sensors_battery", lambda: None)()
        if bateria is not None:
            datos["bateria_pct"] = bateria.percent
        if datos.get("cpu_carga_pct") is None:
            datos["cpu_carga_pct"] = psutil.cpu_percent(interval=.1)
            mensaje += f" CPU al {datos['cpu_carga_pct']:g} %."
        datos.setdefault("actividad_s", max(0, int((datetime.now().timestamp() - psutil.boot_time()))))
    bateria = datos.get("bateria_pct")
    actividad = datos.get("actividad_s")
    bateria_texto = f"Batería al {bateria:g} %." if bateria is not None else "No hay lectura de batería."
    actividad_texto = (f"El equipo lleva {actividad // 3600} h {(actividad // 60) % 60} min encendido."
                       if actividad is not None else "No hay lectura del tiempo de actividad.")
    if campo == "ram":
        total, usada = datos.get("ram_total_mib"), datos.get("ram_usada_mib")
        mensaje = (f"Estás usando {usada / 1024:.1f} GiB de {total / 1024:.1f} GiB de RAM."
                   if total is not None and usada is not None else "No hay lectura de RAM.")
    elif campo == "gpu":
        nombres = ", ".join(datos.get("gpu", []))
        lineas = [f"{g['gpu']} al {g['carga_pct']} % de uso, con {g['vram_usada_mib']} de {g['vram_mib']} MiB de VRAM en uso."
                  for g in datos.get("temperaturas_gpu", [])
                  if all(g.get(k) is not None for k in ("carga_pct", "vram_usada_mib", "vram_mib"))]
        mensaje = f"El sistema detecta {nombres}. " if nombres else "El sistema no identificó la GPU. "
        mensaje += " ".join(lineas) if lineas else "No hay lectura de uso de GPU o VRAM."
    elif campo == "cpu":
        nombres = ", ".join(datos.get("cpu", [])) or platform.processor()
        carga = datos.get("cpu_carga_pct")
        mensaje = f"Procesador: {nombres or 'sin identificar'}."
        if carga is not None:
            mensaje += f" Uso de CPU: {carga:g} %."
    elif campo == "discos":
        unidades = [f"{d['unidad']} tiene {d['libre_gib']:g} GiB libres de {d['total_gib']:g} GiB."
                    for d in datos.get("discos", [])]
        mensaje = " ".join(unidades) or "No hay lectura de almacenamiento."
    elif campo == "temperaturas":
        lecturas = [f"{g['gpu']} a {g['c']:g} °C." for g in datos.get("temperaturas_gpu", [])]
        lecturas += [f"Zona ACPI a {c:g} °C." for c in datos.get("zonas_acpi_c", [])]
        mensaje = " ".join(lecturas) or "El equipo no ofrece lecturas de temperatura."
    elif campo == "bateria":
        mensaje = bateria_texto
    elif campo == "actividad":
        mensaje = actividad_texto
    elif campo == "sistema":
        mensaje = f"El sistema operativo es {datos['sistema_operativo']}."
    else:
        mensaje += f" {bateria_texto} {actividad_texto}"
    return _resultado(mensaje, **datos)


def herramientas_locales(cfg, registro, memoria):
    return [
        Herramienta("fecha_hora", "Consulta la fecha y hora del reloj. Para comparar, pasa dos zonas IANA.",
                    esquema(modo=texto(8, "hora", "fecha", "ambas", "zona"), zona=texto(80),
                            otra_zona=texto(80), hasta=texto(10)), "Reloj del sistema", fecha_hora),
        Herramienta("calculadora", "Evalúa aritmética o conversiones de unidades.",
                    esquema(("expresion",), expresion=texto(160)), "Calculadora local", calcular),
        Herramienta("consultar_memoria", "Lee preferencias o pendientes de SQLite.",
                    esquema(("categoria",), categoria=texto(12, "preferencia", "pendiente", "proyecto")),
                    "Memoria SQLite", lambda a, _: memoria_guardada(a, memoria(), cfg)),
        Herramienta("informacion_sistema", "Lee recursos, hardware y estado del equipo.",
                    esquema(campo=texto(12, "todo", "ram", "gpu", "cpu", "discos", "bateria", "actividad",
                                        "temperaturas", "sistema")),
                    "Sistema operativo", lambda a, c: sistema(registro, c, a.get("campo", "todo")), 18),
    ]
