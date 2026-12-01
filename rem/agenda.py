"""Listas explícitas de RemIA, en tablas separadas de los recuerdos."""
import re
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _zona(zona):
    if zona in ("UTC", "Etc/UTC"):
        return timezone.utc
    if re.fullmatch(r"[+-]\d{2}:\d{2}", zona):
        return datetime.fromisoformat("2000-01-01T00:00" + zona).tzinfo
    return ZoneInfo(zona) if zona else None


def fecha(texto, ahora, zona=""):
    try:
        tz = _zona(zona)
    except ZoneInfoNotFoundError:
        raise ValueError("Zona horaria desconocida o sin datos IANA.") from None
    local = datetime.fromtimestamp(ahora, tz)
    if local.tzinfo:
        local = local.replace(tzinfo=None)
    if m := re.fullmatch(r"(hoy|mañana|pasado mañana)(?: a las)? (\d{1,2})(?::(\d{2}))?", texto, re.I):
        dias = {"hoy": 0, "mañana": 1, "pasado mañana": 2}[m[1].casefold()]
        dia = local.date() + timedelta(days=dias)
        try:
            valor = datetime.combine(dia, datetime.min.time()).replace(hour=int(m[2]), minute=int(m[3] or 0))
        except ValueError:
            raise ValueError("Indica una hora válida.") from None
    else:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?", texto):
                raise ValueError
            valor = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("Usa «mañana a las 9:30» o «2026-12-01 09:30».") from None
    if valor.tzinfo:
        if tz:
            raise ValueError("Indica una zona IANA o un desfase en la fecha.")
        return valor.timestamp()
    instante = valor.replace(tzinfo=tz).timestamp()
    if datetime.fromtimestamp(instante, tz).replace(tzinfo=None) != valor:
        raise ValueError("Esa hora local no existe por el cambio de hora.")
    return instante


class Agenda:
    def __init__(self, ruta, reloj):
        self.ruta, self.reloj = Path(ruta), reloj
        self.cambio = threading.Event()

    def _conexion(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.ruta, timeout=1)
        try:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS agenda (
                id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, texto TEXT NOT NULL,
                vence REAL, zona TEXT NOT NULL DEFAULT '', repetir INTEGER NOT NULL DEFAULT 0,
                prioridad TEXT NOT NULL DEFAULT 'normal', proyecto TEXT NOT NULL DEFAULT '',
                estado TEXT NOT NULL DEFAULT 'pendiente')""")
        except sqlite3.Error:
            db.close()
            raise
        return db

    def listar(self, tipo):
        if not self.ruta.is_file():
            return []
        with closing(self._conexion()) as db:
            return [dict(f) for f in db.execute(
                """SELECT * FROM agenda WHERE tipo=? AND estado='pendiente'
                   ORDER BY vence IS NULL, vence, id LIMIT 100""", (tipo,))]

    def cambiar(self, tipo, a, vigente):
        op = a["operacion"]
        if op == "listar":
            if len(a) != 1:
                raise ValueError("La lista no admite argumentos adicionales.")
            return self.listar(tipo)
        if op == "crear" and "id" in a:
            raise ValueError("La agenda asigna el número de la entrada.")
        campos = {c: a[c] for c in ("texto", "prioridad", "proyecto", "zona", "repetir") if c in a}
        ahora = self.reloj()
        if "cuando" in a and "segundos" in a:
            raise ValueError("Indica una fecha o un intervalo.")
        if "cuando" in a:
            campos["vence"] = fecha(a["cuando"], ahora, a.get("zona", ""))
            offset = re.search(r"(Z|[+-]\d{2}:\d{2})$", a["cuando"])
            zona = offset[1].replace("Z", "UTC") if offset else ""
            campos.setdefault("zona", zona)
        if "segundos" in a:
            campos["vence"] = ahora + a["segundos"]
        if "zona" in campos and "cuando" not in a:
            raise ValueError("Indica también la fecha al cambiar la zona.")
        if tipo != "tarea" and "vence" in campos and campos["vence"] <= ahora:
            raise ValueError("Indica una fecha futura.")
        if op == "crear" and ("texto" not in campos or (tipo != "tarea" and "vence" not in campos)):
            raise ValueError("Indica el texto y, para un aviso, cuándo debe sonar.")
        if op != "crear" and "id" not in a:
            raise ValueError("Indica el número de la entrada.")
        if op == "editar" and not campos:
            raise ValueError("Indica algún cambio.")
        if op in ("cancelar", "completar", "eliminar") and campos:
            raise ValueError("Esta operación solo acepta el número de la entrada.")

        with closing(self._conexion()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not vigente():
                raise ValueError("Acción cancelada.")
            if op == "crear":
                campos["tipo"] = tipo
                columnas = ", ".join(campos)
                marcas = ", ".join("?" for _ in campos)
                id_ = db.execute(f"INSERT INTO agenda ({columnas}) VALUES ({marcas})", tuple(campos.values())).lastrowid
            else:
                id_ = a["id"]
                filtro = " WHERE id=? AND tipo=? AND estado='pendiente'"
                if op in ("cancelar", "eliminar"):
                    cursor = db.execute("DELETE FROM agenda" + filtro, (id_, tipo))
                else:
                    if op == "completar":
                        campos = {"estado": "completada"}
                    asignaciones = ", ".join(f"{c}=?" for c in campos)
                    cursor = db.execute("UPDATE agenda SET " + asignaciones + filtro, (*campos.values(), id_, tipo))
                if not cursor.rowcount:
                    raise ValueError("No encuentro una entrada pendiente con ese número.")
        self.cambio.set()
        return id_

    def vencidos(self, *, proximo=False):
        """Reclama avisos en una transacción para que dos procesos no los dupliquen."""
        if not self.ruta.is_file():
            return ([], None) if proximo else []
        ahora = self.reloj()
        with closing(self._conexion()) as db, db:
            consulta = "SELECT min(vence) FROM agenda WHERE estado='pendiente' AND tipo!='tarea'"
            siguiente = db.execute(consulta).fetchone()[0]
            if siguiente is None or siguiente > ahora:
                return ([], siguiente) if proximo else []
            db.execute("BEGIN IMMEDIATE")
            filas = db.execute("""SELECT * FROM agenda WHERE estado='pendiente' AND tipo!='tarea' AND vence<=?
                                 ORDER BY vence, id LIMIT 20""", (ahora,)).fetchall()
            for f in filas:
                if not f["repetir"]:
                    db.execute("UPDATE agenda SET estado='avisado' WHERE id=?", (f["id"],))
                    continue
                tz = _zona(f["zona"])
                anterior = datetime.fromtimestamp(f["vence"], tz).replace(tzinfo=None)
                local = datetime.fromtimestamp(ahora, tz).replace(tzinfo=None)
                saltos = max(1, (local.date() - anterior.date()).days // f["repetir"])
                siguiente = anterior + timedelta(days=saltos * f["repetir"])
                instante = siguiente.replace(tzinfo=tz).timestamp()
                while instante <= ahora or datetime.fromtimestamp(instante, tz).replace(tzinfo=None) != siguiente:
                    siguiente += timedelta(days=f["repetir"])
                    instante = siguiente.replace(tzinfo=tz).timestamp()
                db.execute("UPDATE agenda SET vence=? WHERE id=?", (instante, f["id"]))
            vencidos = [dict(f) for f in filas]
            return (vencidos, db.execute(consulta).fetchone()[0]) if proximo else vencidos

    def vigilar(self, parar, avisar, error):
        while not parar.is_set():
            self.cambio.clear()
            try:
                filas, proximo = self.vencidos(proximo=True)
                for fila in filas:
                    avisar(f"{fila['tipo'].capitalize()}: {fila['texto']}")
                espera = 5 if proximo is None else min(5, max(.05, proximo - self.reloj()))
            except (OSError, sqlite3.Error, ValueError, ZoneInfoNotFoundError):
                error("No se pudo leer la agenda. Se volverá a intentar.")
                espera = 60
            if not parar.is_set():
                self.cambio.wait(espera)
