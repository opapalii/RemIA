"""Geocodificación de ciudades y pronósticos métricos de Open-Meteo."""
import math
import re
import threading
import time
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from .consultas import ConsultaError, Herramienta, esquema, texto
from .consultas_web import descargar
from .herramientas import DIAS, Resultado
from .texto import sin_acentos

GEO = "https://geocoding-api.open-meteo.com/v1/search"
PRONOSTICO = "https://api.open-meteo.com/v1/forecast"
VARIABLES = ("temperature_2m", "apparent_temperature", "precipitation", "relative_humidity_2m",
             "wind_speed_10m", "wind_direction_10m")
DIARIAS = ("temperature_2m_min", "temperature_2m_max", "precipitation_sum", "precipitation_probability_max")
HORARIAS = ("temperature_2m", "precipitation", "precipitation_probability")


def _medida(v, minimo, maximo):
    return v if type(v) in (float, int) and math.isfinite(v) and minimo <= v <= maximo else None


def _serie(datos, nombres, seleccion):
    tiempos = datos.get("time", [])
    for i in seleccion:
        fila = {"hora": tiempos[i]}
        for n in nombres:
            lista = datos.get(n, [])
            fila[n] = _medida(lista[i], -150, 5000) if i < len(lista) else None
        yield fila


def _mostrar(v, unidad):
    return f"{v}{unidad}" if v is not None else "sin dato"


class Meteorologia:
    def __init__(self, motor, transporte=descargar):
        self.motor = motor
        self.transporte = transporte
        self._cache = OrderedDict()
        self._lock = threading.Lock()

    def herramienta(self):
        return Herramienta(
            "meteorologia", "Consulta el tiempo de una ciudad. Usa actual, hoy, manana, horas o dias.",
            esquema(ciudad=texto(90), modo=texto(8, "actual", "hoy", "manana", "horas", "dias"), dia=texto(10)),
            "Open-Meteo y GeoNames", self.consultar, 10, True)

    def _pedir(self, url, parametros, ttl, comprobar):
        destino = url + "?" + urlencode(parametros)
        with self._lock:
            entrada = self._cache.get(destino)
            if entrada and time.monotonic() < entrada[0]:
                self._cache.move_to_end(destino)
                return entrada[1], entrada[2], True
        datos = self.transporte(destino, comprobar, self.motor.autorizar_red)
        comprobar()
        if not isinstance(datos, dict) or datos.get("error"):
            raise ConsultaError("Open-Meteo no devolvió información meteorológica utilizable.")
        recibido = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock:
            self._cache[destino] = time.monotonic() + ttl, datos, recibido
            self._cache.move_to_end(destino)
            if len(self._cache) > 48:
                self._cache.popitem(last=False)
        return datos, recibido, False

    def consultar(self, a, comprobar):
        ciudad = a.get("ciudad") or self.motor.opciones.get("ciudad", "").strip()
        if not 2 <= len(ciudad) <= 90 or not re.fullmatch(r"[\w .,'’()-]+", ciudad):
            raise ConsultaError("Indica una ciudad, por ejemplo Barcelona, o guarda una en Ajustes.")
        nombre, _, pais = ciudad.partition(",")
        parametros = dict(name=nombre.strip(), count=10, language="es")
        if re.fullmatch(r"[A-Za-z]{2}", pais.strip()):
            parametros["countryCode"] = pais.strip().upper()
        geocodificacion, _, _ = self._pedir(GEO, parametros, 86400, comprobar)
        lugares = geocodificacion.get("results") or []
        if pais and "countryCode" not in parametros:
            lugares = [l for l in lugares if sin_acentos(l.get("country", "")) == sin_acentos(pais.strip())]
        if not lugares:
            raise ConsultaError("No encontré esa ciudad. Puedes indicar también el país, por ejemplo Barcelona, ES.")
        lugar = lugares[0]
        lat, lon = _medida(lugar.get("latitude"), -90, 90), _medida(lugar.get("longitude"), -180, 180)
        if lat is None or lon is None or not isinstance(lugar.get("name"), str):
            raise ConsultaError("No pude verificar la ubicación de esa ciudad.")
        sitio = ", ".join(str(lugar[k]) for k in ("name", "admin1", "country") if lugar.get(k))
        datos, recibido, cache = self._pedir(PRONOSTICO, dict(latitude=lat, longitude=lon, timezone="auto",
                                           current=",".join(VARIABLES), hourly=",".join(HORARIAS),
                                           daily=",".join(DIARIAS), forecast_days=7,
                                           temperature_unit="celsius", wind_speed_unit="kmh",
                                           precipitation_unit="mm"), 300, comprobar)
        actual = datos.get("current", {})
        try:
            desfase = timezone(timedelta(seconds=datos["utc_offset_seconds"]))
            momento = datetime.fromisoformat(actual["time"]).replace(tzinfo=desfase)
            edad = datetime.now(timezone.utc) - momento
            if not timedelta(minutes=-30) <= edad <= timedelta(hours=2):
                raise ValueError
            zona = datos["timezone"]
            if not isinstance(zona, str) or not re.fullmatch(r"[A-Za-z0-9_+/-]{1,80}", zona):
                raise ValueError
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ConsultaError("No dispongo de datos meteorológicos actualizados para esa ciudad.")
        modo = a.get("modo", "actual")
        dia = a.get("dia")
        if dia:
            semana = [sin_acentos(d) for d in DIAS]
            try:
                objetivo = (momento.date() + timedelta(days=(semana.index(dia) - momento.weekday()) % 7)
                            if dia in semana else date.fromisoformat(dia))
            except ValueError:
                raise ConsultaError("Indica un día de la semana o una fecha válida en formato AAAA-MM-DD.")
            if not 0 <= (objetivo - momento.date()).days <= 6:
                raise ConsultaError("La previsión disponible cubre hoy y los próximos seis días.")
            modo = "dia"
        base = dict(ciudad=ciudad, ubicacion=sitio, zona=zona, instante=momento.isoformat(), modo=modo, cache=cache)
        if modo == "actual":
            rangos = [(-150, 100), (-150, 100), (0, 1000), (0, 100), (0, 500), (0, 360)]
            valores = {k: _medida(actual.get(k), *r) for k, r in zip(VARIABLES, rangos)}
            temp, sensacion, lluvia, humedad, viento, direccion = valores.values()
            if all(v is None for v in valores.values()):
                raise ConsultaError("Open-Meteo no devolvió mediciones actuales para esa ciudad.")
            msg = (f"En {sitio}, a las {momento:%H:%M} ({zona}), la temperatura es "
                   f"{_mostrar(temp, ' °C')} y la sensación térmica {_mostrar(sensacion, ' °C')}. "
                   f"Precipitación {_mostrar(lluvia, ' mm')}, humedad {_mostrar(humedad, ' %')} y "
                   f"viento {_mostrar(viento, ' km/h')} (dirección {_mostrar(direccion, '°')}).")
            return Resultado(True, msg, True, dict(base, valores=valores), consultado_en=recibido)
        hora = modo == "horas"
        serie = datos.get("hourly" if hora else "daily", {})
        tiempos = serie.get("time", [])
        if hora:
            desde = momento.strftime("%Y-%m-%dT%H")
            indices = [i for i, t in enumerate(tiempos) if t[:13] >= desde][:8]
        elif modo in {"hoy", "manana", "dia"}:
            if modo != "dia":
                objetivo = momento.date() + timedelta(days=int(modo == "manana"))
            indices = [i for i, t in enumerate(tiempos) if t == objetivo.isoformat()][:1]
        else:
            indices = [i for i, t in enumerate(tiempos) if t >= momento.date().isoformat()][:7]
        filas = list(_serie(serie, HORARIAS if hora else DIARIAS, indices))
        if not filas or not any(v is not None for f in filas for k, v in f.items() if k != "hora"):
            raise ConsultaError("No tengo previsión disponible para ese período.")
        lineas = []
        for fila in filas:
            lluvia = _mostrar(fila["precipitation" if hora else "precipitation_sum"], " mm")
            prob = _mostrar(fila["precipitation_probability" if hora else "precipitation_probability_max"], " %")
            rango = _mostrar(fila["temperature_2m"], " °C") if hora else (
                f"mín. {_mostrar(fila['temperature_2m_min'], ' °C')}, máx. {_mostrar(fila['temperature_2m_max'], ' °C')}")
            lineas.append(f"• {fila['hora'].replace('T', ' ')} · {rango} · precipitación {lluvia} (prob. {prob}).")
        return Resultado(True, f"Previsión para {sitio} ({zona}).\n" + "\n".join(lineas),
                         True, dict(base, pronostico=filas), consultado_en=recibido)
