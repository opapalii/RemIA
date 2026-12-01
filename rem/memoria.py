"""Almacenamiento persistente y local de memoria mediante SQLite.

Este módulo no captura conversaciones ni decide cuándo guardar información:
solo persiste datos que el llamador proporciona explícitamente.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import wraps
from array import array
from pathlib import Path
from threading import Event, RLock, Thread
import hashlib
import json
import re
import sqlite3
from typing import List, Optional, Sequence

from .embeddings import EmbeddingError, normalizar_vector
from .recuperacion import relevancia, terminos


class MemoriaError(Exception):
    """Error base del servicio de memoria."""


class MemoriaCerradaError(MemoriaError):
    """Se intentó usar un servicio cuyo cierre ya se realizó."""


class MemoriaDatoInvalidoError(MemoriaError):
    """Los datos no cumplen las reglas de almacenamiento."""


class MemoriaSensibleError(MemoriaDatoInvalidoError):
    """El dato parece contener información sensible no autorizada."""


class MemoriaBaseDatosError(MemoriaError):
    """Error de lectura, escritura o inicialización de SQLite."""


@dataclass(frozen=True)
class Recuerdo:
    id: int
    tipo: str
    clave: str
    valor: str
    categoria: str
    origen: str
    importancia: int
    confianza: float
    creado_en: str
    actualizado_en: str
    usado_en: Optional[str]


@dataclass(frozen=True)
class Resumen:
    id: int
    sesion_id: str
    resumen: str
    inicio: str
    fin: str
    mensajes: int
    importancia: int
    creado_en: str
    actualizado_en: str


_PATRONES_CLAVE_SENSIBLE = (
    re.compile(
        r"\b(?:pass(?:word|wd)?s?|contrase(?:ña|na)s?|secret|secretos?|"
        r"tokens?|api[\s_-]*key|access[\s_-]*tokens?|refresh[\s_-]*tokens?|"
        r"client[\s_-]*secrets?|credentials?|credencial(?:es)?|tarjeta|iban|cookie)\b",
        re.IGNORECASE,
    ),
)
_PATRONES_SENSIBLES = (
    re.compile(r"\b(?:sk|ghp|github_pat)_[A-Za-z0-9_-]{12,}\b", re.IGNORECASE),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{12,}\b", re.IGNORECASE),
    re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
)
_MAX_CLAVE = 200
_MAX_VALOR = 4000
_MAX_CATEGORIA = 100
_MAX_ORIGEN = 100
_MAX_RESUMEN = 12000


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


def clave_explicita(contenido: str) -> str:
    normalizado = " ".join(contenido.casefold().split()).rstrip(".!")
    atributo = re.fullmatch(r"mi ([\w -]{1,60}? favorit[oa]) es .+", normalizado)
    if atributo:
        return "dato:" + atributo.group(1)
    if re.fullmatch(r"vivo en [\w -]+", normalizado):
        return "dato:residencia"
    return "hecho:" + hashlib.sha256(normalizado.encode("utf-8")).hexdigest()


CATEGORIAS_EPISODIO = ('proyecto', 'pendiente', 'acontecimiento', 'preferencia', 'conversación')


def clave_episodio(categoria, texto):
    normalizado = ' '.join(texto.casefold().split()).rstrip('.!?')
    return categoria + ':' + hashlib.sha256(normalizado.encode('utf-8')).hexdigest()


def parece_sensible(clave: str, valor: str) -> bool:
    texto = f"{clave} {valor}".lower()
    return (
        any(patron.search(texto) for patron in _PATRONES_CLAVE_SENSIBLE)
        or any(patron.search(texto) for patron in _PATRONES_SENSIBLES)
    )


def _fila_recuerdo(fila: sqlite3.Row) -> Recuerdo:
    return Recuerdo(
        id=fila["id"],
        tipo=fila["kind"],
        clave=fila["key"],
        valor=fila["value"],
        categoria=fila["category"],
        origen=fila["source"],
        importancia=fila["importance"],
        confianza=fila["confidence"],
        creado_en=fila["created_at"],
        actualizado_en=fila["updated_at"],
        usado_en=fila["last_used_at"],
    )


def _fila_resumen(fila: sqlite3.Row) -> Resumen:
    return Resumen(
        id=fila["id"],
        sesion_id=fila["session_id"],
        resumen=fila["summary"],
        inicio=fila["start_at"],
        fin=fila["end_at"],
        mensajes=fila["message_count"],
        importancia=fila["importance"],
        creado_en=fila["created_at"],
        actualizado_en=fila["updated_at"],
    )


def _serializar(operacion):
    """Una transacción completa por turno, incluso si la consola cancela o cierra."""
    @wraps(operacion)
    def ejecutar(self, *args, **kwargs):
        with self._lock:
            return operacion(self, *args, **kwargs)
    return ejecutar


class SQLiteMemoryService:
    """Servicio de memoria local, explícito y persistente."""

    def __init__(self, ruta: str, *, embeddings=None) -> None:
        self._lock = RLock()
        self.embeddings = embeddings
        self._pendientes = Event()
        self._parar_indice = Event()
        self.error_indice = ""
        self.ruta = str(Path(ruta)) if ruta != ":memory:" else ruta
        self._conexion: Optional[sqlite3.Connection] = None
        try:
            if self.ruta != ":memory:":
                Path(self.ruta).parent.mkdir(parents=True, exist_ok=True)
            self._conexion = sqlite3.connect(self.ruta, check_same_thread=False)
            self._conexion.row_factory = sqlite3.Row
            self._conexion.execute("PRAGMA foreign_keys = ON")
            self._crear_esquema()
            self._migrar_claves_explicitas()
        except (OSError, sqlite3.Error) as error:
            try:
                self.close()
            except MemoriaBaseDatosError:
                pass
            raise MemoriaBaseDatosError(
                f"No se pudo inicializar la base de memoria: {error}"
            ) from error
        if embeddings is not None:
            self._pendientes.set()
            Thread(target=self._indexar, name="RemIA memoria", daemon=True).start()

    def _conexion_activa(self) -> sqlite3.Connection:
        if self._conexion is None:
            raise MemoriaCerradaError("El servicio de memoria está cerrado.")
        return self._conexion

    def _crear_esquema(self) -> None:
        conexion = self._conexion_activa()
        conexion.executescript(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL CHECK(kind IN ('explicit', 'preference')),
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general',
                source TEXT NOT NULL DEFAULT 'user',
                importance INTEGER NOT NULL DEFAULT 3
                    CHECK(importance BETWEEN 1 AND 5),
                confidence REAL NOT NULL DEFAULT 1.0
                    CHECK(confidence >= 0 AND confidence <= 1),
                active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_used_at TEXT,
                UNIQUE(kind, key)
            );

            CREATE TABLE IF NOT EXISTS conversation_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                summary TEXT NOT NULL,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0
                    CHECK(message_count >= 0),
                importance INTEGER NOT NULL DEFAULT 2
                    CHECK(importance BETWEEN 1 AND 5),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS character_state (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                state TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS memory_embeddings (
                memory_id INTEGER PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
                model TEXT NOT NULL,
                vector BLOB NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS invalidate_memory_embedding
                AFTER UPDATE OF value ON memories WHEN NEW.value != OLD.value
                BEGIN DELETE FROM memory_embeddings WHERE memory_id = OLD.id; END;

            CREATE INDEX IF NOT EXISTS idx_memories_kind_active
                ON memories(kind, active);
            CREATE INDEX IF NOT EXISTS idx_memories_category
                ON memories(category);
            CREATE INDEX IF NOT EXISTS idx_memories_updated
                ON memories(updated_at);
            CREATE INDEX IF NOT EXISTS idx_summaries_session
                ON conversation_summaries(session_id);
            CREATE INDEX IF NOT EXISTS idx_summaries_dates
                ON conversation_summaries(start_at, end_at);
            """
        )
        conexion.commit()

    def _indexar(self):
        proveedor = self.embeddings
        while not self._parar_indice.is_set():
            self._pendientes.wait()
            self._pendientes.clear()
            codifico = False
            try:
                while not self._parar_indice.is_set():
                    with self._lock:
                        filas = self._conexion_activa().execute(
                            """SELECT m.id, m.value FROM memories m
                               LEFT JOIN memory_embeddings e ON e.memory_id = m.id AND e.model = ?
                               WHERE m.active = 1 AND e.memory_id IS NULL ORDER BY m.id LIMIT 8""",
                            (proveedor.modelo,),
                        ).fetchall()
                    if not filas:
                        if not codifico:
                            proveedor.codificar(["Preparación local"])
                        self.error_indice = ""
                        break
                    vectores = proveedor.codificar([fila["value"] for fila in filas])
                    if len(vectores) != len(filas):
                        raise EmbeddingError("El lote de embeddings está incompleto.")
                    datos = [
                        (f["id"], proveedor.modelo, array("f", normalizar_vector(v, proveedor.dimension)).tobytes(),
                         f["id"], f["value"])
                        for f, v in zip(filas, vectores)
                    ]
                    with self._lock:
                        if self._parar_indice.is_set():
                            break
                        conexion = self._conexion_activa()
                        with conexion:
                            conexion.executemany(
                                """INSERT OR REPLACE INTO memory_embeddings
                                   SELECT ?, ?, ? WHERE EXISTS (
                                       SELECT 1 FROM memories WHERE id = ? AND value = ? AND active = 1
                                   )""",
                                datos,
                            )
                    codifico = True
            except (EmbeddingError, MemoriaCerradaError, sqlite3.Error) as error:
                self.error_indice = str(error)

    @_serializar
    def estado_personaje(self):
        fila = self._conexion_activa().execute("SELECT state FROM character_state WHERE id=1").fetchone()
        try:
            return json.loads(fila[0]) if fila else {}
        except ValueError:
            return {}

    @_serializar
    def guardar_personaje(self, estado):
        conexion = self._conexion_activa()
        with conexion:
            conexion.execute("INSERT OR REPLACE INTO character_state VALUES (1, ?)",
                             (json.dumps(estado, allow_nan=False),))

    def _migrar_claves_explicitas(self):
        """Conserva las filas antiguas y usa el dato más reciente de cada clave."""
        conexion = self._conexion_activa()
        if conexion.execute("PRAGMA user_version").fetchone()[0] != 0:
            return
        with conexion:
            conexion.execute("BEGIN IMMEDIATE")
            filas = conexion.execute(
                "SELECT id, key, value FROM memories WHERE active = 1 AND kind = 'explicit' "
                "AND source = 'user' AND category = 'explicit' AND length(key) = 64 "
                "ORDER BY updated_at DESC, id DESC"
            ).fetchall()
            vistas = set()
            for fila in filas:
                if hashlib.sha256(fila["value"].encode("utf-8")).hexdigest() != fila["key"]:
                    continue
                clave = clave_explicita(fila["value"])
                if clave in vistas:
                    conexion.execute("UPDATE memories SET active = 0 WHERE id = ?", (fila["id"],))
                else:
                    cursor = conexion.execute("UPDATE OR IGNORE memories SET key = ? WHERE id = ?",
                                              (clave, fila["id"]))
                    if cursor.rowcount:
                        vistas.add(clave)
            conexion.execute("PRAGMA user_version = 1")

    @staticmethod
    def _texto(nombre: str, valor: str, maximo: int) -> str:
        if not isinstance(valor, str) or not valor.strip():
            raise MemoriaDatoInvalidoError(f"{nombre} debe ser texto no vacío.")
        valor = valor.strip()
        if len(valor) > maximo:
            raise MemoriaDatoInvalidoError(
                f"{nombre} supera el máximo permitido de {maximo} caracteres."
            )
        return valor

    @classmethod
    def _validar_recuerdo(
        cls, clave: str, valor: str, categoria: str, origen: str,
        importancia: int, confianza: float,
    ) -> tuple:
        clave = cls._texto("La clave", clave, _MAX_CLAVE)
        valor = cls._texto("El valor", valor, _MAX_VALOR)
        categoria = cls._texto("La categoría", categoria, _MAX_CATEGORIA)
        origen = cls._texto("El origen", origen, _MAX_ORIGEN)
        if not isinstance(importancia, int) or isinstance(importancia, bool) or not 1 <= importancia <= 5:
            raise MemoriaDatoInvalidoError("La importancia debe ser un entero entre 1 y 5.")
        if not isinstance(confianza, (int, float)) or isinstance(confianza, bool) or not 0 <= confianza <= 1:
            raise MemoriaDatoInvalidoError("La confianza debe estar entre 0 y 1.")
        if parece_sensible(clave, valor) or parece_sensible(categoria, origen):
            raise MemoriaSensibleError(
                "El recuerdo parece contener información sensible; no se ha guardado."
            )
        return clave, valor, categoria, origen, importancia, float(confianza)

    @_serializar
    def guardar_recuerdo(
        self, clave: str, valor: str, *, tipo: str = "explicit",
        categoria: str = "general", origen: str = "user",
        importancia: int = 3, confianza: float = 1.0,
    ) -> int:
        if tipo not in ("explicit", "preference"):
            raise MemoriaDatoInvalidoError("El tipo debe ser 'explicit' o 'preference'.")
        datos = self._validar_recuerdo(
            clave, valor, categoria, origen, importancia, confianza
        )
        conexion = self._conexion_activa()
        ahora = _ahora()
        try:
            conexion.execute(
                """
                INSERT INTO memories
                    (kind, key, value, category, source, importance, confidence,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(kind, key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    source = excluded.source,
                    importance = excluded.importance,
                    confidence = excluded.confidence,
                    active = 1,
                    updated_at = excluded.updated_at
                """,
                (tipo, datos[0], datos[1], datos[2], datos[3], datos[4], datos[5], ahora, ahora),
            )
            identificador = int(conexion.execute(
                "SELECT id FROM memories WHERE kind = ? AND key = ?", (tipo, datos[0])
            ).fetchone()["id"])
            conexion.commit()
            self._pendientes.set()
            return identificador
        except sqlite3.Error as error:
            conexion.rollback()
            raise MemoriaBaseDatosError(f"No se pudo guardar el recuerdo: {error}") from error

    def recordar(self, clave: str, valor: str) -> None:
        self.guardar_recuerdo(clave, valor)

    @_serializar
    def recuperar(self, clave: str) -> Optional[str]:
        self._texto("La clave", clave, _MAX_CLAVE)
        conexion = self._conexion_activa()
        try:
            fila = conexion.execute(
                """
                SELECT value FROM memories
                WHERE key = ? AND active = 1
                ORDER BY CASE kind WHEN 'explicit' THEN 0 ELSE 1 END
                LIMIT 1
                """,
                (clave.strip(),),
            ).fetchone()
            return fila["value"] if fila else None
        except sqlite3.Error as error:
            raise MemoriaBaseDatosError(f"No se pudo recuperar el recuerdo: {error}") from error

    @_serializar
    def listar_recuerdos(
        self, *, tipo: Optional[str] = None, incluir_inactivos: bool = False,
        incluir_episodios: bool = True,
    ) -> List[Recuerdo]:
        if tipo is not None and tipo not in ("explicit", "preference"):
            raise MemoriaDatoInvalidoError("El tipo debe ser 'explicit' o 'preference'.")
        conexion = self._conexion_activa()
        condiciones = [] if incluir_inactivos else ["active = 1"]
        if not incluir_episodios:
            condiciones.append("source != 'episodio'")
        parametros = []
        if tipo is not None:
            condiciones.append("kind = ?")
            parametros.append(tipo)
        where = f" WHERE {' AND '.join(condiciones)}" if condiciones else ""
        try:
            filas = conexion.execute(
                f"SELECT * FROM memories{where} ORDER BY updated_at DESC, id DESC",
                parametros,
            ).fetchall()
            return [_fila_recuerdo(fila) for fila in filas]
        except sqlite3.Error as error:
            raise MemoriaBaseDatosError(f"No se pudieron listar los recuerdos: {error}") from error

    @_serializar
    def buscar_recuerdos(
        self, consulta: str, *, limite: int = 5,
        categorias: Optional[Sequence[str]] = None,
        incluir_episodios=True,
    ) -> List[Recuerdo]:
        consulta = self._texto("La consulta", consulta, _MAX_VALOR)
        if not isinstance(limite, int) or isinstance(limite, bool) or not 1 <= limite <= 100:
            raise MemoriaDatoInvalidoError("El límite debe ser un entero entre 1 y 100.")
        if categorias is not None and any(not isinstance(categoria, str) for categoria in categorias):
            raise MemoriaDatoInvalidoError("Las categorías deben ser texto.")
        conexion = self._conexion_activa()
        literal = consulta.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        termino = f"%{literal}%"
        condiciones = ["active = 1",
                       "(key LIKE ? ESCAPE '!' OR value LIKE ? ESCAPE '!' OR category LIKE ? ESCAPE '!')"]
        parametros = [termino, termino, termino]
        if not incluir_episodios:
            condiciones.append("source != 'episodio'")
        if categorias:
            marcadores = ", ".join("?" for _ in categorias)
            condiciones.append(f"category IN ({marcadores})")
            parametros.extend(categorias)
        parametros.append(limite)
        try:
            filas = conexion.execute(
                f"""
                SELECT * FROM memories
                WHERE {' AND '.join(condiciones)}
                ORDER BY importance DESC, COALESCE(last_used_at, updated_at) DESC, id DESC
                LIMIT ?
                """,
                parametros,
            ).fetchall()
            return [_fila_recuerdo(fila) for fila in filas]
        except sqlite3.Error as error:
            raise MemoriaBaseDatosError(f"No se pudieron buscar recuerdos: {error}") from error

    @_serializar
    def actualizar_recuerdo(
        self, identificador: int, *, valor: Optional[str] = None,
        categoria: Optional[str] = None, importancia: Optional[int] = None,
        confianza: Optional[float] = None,
    ) -> bool:
        if not isinstance(identificador, int) or isinstance(identificador, bool):
            raise MemoriaDatoInvalidoError("El identificador debe ser un entero.")
        cambios = {}
        if valor is not None:
            cambios["value"] = self._texto("El valor", valor, _MAX_VALOR)
        if categoria is not None:
            cambios["category"] = self._texto("La categoría", categoria, _MAX_CATEGORIA)
        if importancia is not None:
            if not isinstance(importancia, int) or isinstance(importancia, bool) or not 1 <= importancia <= 5:
                raise MemoriaDatoInvalidoError("La importancia debe ser un entero entre 1 y 5.")
            cambios["importance"] = importancia
        if confianza is not None:
            if isinstance(confianza, bool) or not isinstance(confianza, (int, float)) or not 0 <= confianza <= 1:
                raise MemoriaDatoInvalidoError("La confianza debe estar entre 0 y 1.")
            cambios["confidence"] = float(confianza)
        if not cambios:
            raise MemoriaDatoInvalidoError("Debe indicarse al menos un campo para actualizar.")
        if "category" in cambios and parece_sensible("", cambios["category"]):
            raise MemoriaSensibleError(
                "La nueva categoría parece contener información sensible."
            )
        cambios["updated_at"] = _ahora()
        conexion = self._conexion_activa()
        try:
            if "value" in cambios:
                fila = conexion.execute(
                    "SELECT key, category, source FROM memories WHERE id = ?", (identificador,)
                ).fetchone()
                if fila is not None and parece_sensible(fila["key"], cambios["value"]):
                    raise MemoriaSensibleError(
                        "El nuevo valor parece contener información sensible."
                    )
                if fila is not None and fila["category"] == "explicit" and fila["source"] == "user":
                    nueva = clave_explicita(cambios["value"])
                    if fila["key"].startswith("hecho:") or (fila["key"].startswith("dato:") and nueva.startswith("dato:")):
                        cambios["key"] = nueva
                if fila is not None and fila["source"] == "episodio":
                    cambios["key"] = clave_episodio(cambios.get("category", fila["category"]), cambios["value"])
            asignaciones = ", ".join(f"{campo} = ?" for campo in cambios)
            parametros = list(cambios.values()) + [identificador]
            cursor = conexion.execute(
                f"UPDATE memories SET {asignaciones}, active = 1 WHERE id = ?",
                parametros,
            )
            conexion.commit()
            self._pendientes.set()
            return cursor.rowcount == 1
        except sqlite3.Error as error:
            conexion.rollback()
            raise MemoriaBaseDatosError(f"No se pudo actualizar el recuerdo: {error}") from error

    def buscar_contexto(self, texto, *, limite=5, categorias=None, incluir_episodios=True):
        """Ordena por señales híbridas. Separa la inferencia de las lecturas SQLite."""
        consulta = terminos(texto)
        if not consulta:
            return []
        proveedor = self.embeddings
        vector = None
        try:
            with self._lock:
                hay_indice = proveedor is not None and self._conexion_activa().execute(
                    "SELECT 1 FROM memory_embeddings WHERE model = ? LIMIT 1", (proveedor.modelo,)
                ).fetchone()
            if hay_indice:
                try:
                    vector = normalizar_vector(proveedor.codificar([texto], consulta=True)[0], proveedor.dimension)
                except EmbeddingError:
                    self._pendientes.set()
            condiciones = ["m.active = 1"]
            parametros = [proveedor.modelo if vector else None]
            if not incluir_episodios:
                condiciones.append("m.source != 'episodio'")
            if categorias:
                condiciones.append("m.category IN (" + ", ".join("?" for _ in categorias) + ")")
                parametros.extend(categorias)
            with self._lock:
                filas = self._conexion_activa().execute(
                    """SELECT m.*, e.vector FROM memories m LEFT JOIN memory_embeddings e
                       ON e.memory_id = m.id AND e.model = ? WHERE """ + " AND ".join(condiciones),
                    parametros,
                ).fetchall()
        except sqlite3.Error as error:
            raise MemoriaBaseDatosError(f"No se pudieron recuperar recuerdos: {error}") from error
        resultados = []
        ahora = datetime.now(timezone.utc)
        for fila in filas:
            documento = array("f")
            if vector and fila["vector"] and len(fila["vector"]) == len(vector) * documento.itemsize:
                documento.frombytes(fila["vector"])
            peso = relevancia(fila, consulta, vector, documento, ahora)
            if peso:
                resultados.append((peso, fila["updated_at"], fila["id"], fila))
        resultados.sort(reverse=True)
        return [_fila_recuerdo(fila) for _, _, _, fila in resultados[:limite]]

    @_serializar
    def eliminar_recuerdo(self, identificador: int) -> bool:
        if not isinstance(identificador, int) or isinstance(identificador, bool):
            raise MemoriaDatoInvalidoError("El identificador debe ser un entero.")
        conexion = self._conexion_activa()
        try:
            cursor = conexion.execute("DELETE FROM memories WHERE id = ?", (identificador,))
            conexion.commit()
            return cursor.rowcount == 1
        except sqlite3.Error as error:
            conexion.rollback()
            raise MemoriaBaseDatosError(f"No se pudo eliminar el recuerdo: {error}") from error

    @_serializar
    def eliminar_todos_recuerdos(self) -> int:
        conexion = self._conexion_activa()
        try:
            conexion.execute("BEGIN")
            cursor = conexion.execute("DELETE FROM memories")
            conexion.commit()
            return cursor.rowcount
        except sqlite3.Error as error:
            conexion.rollback()
            raise MemoriaBaseDatosError(
                f"No se pudieron eliminar todos los recuerdos: {error}"
            ) from error

    @_serializar
    def olvidar(self, clave: str) -> bool:
        clave = self._texto("La clave", clave, _MAX_CLAVE)
        conexion = self._conexion_activa()
        try:
            cursor = conexion.execute("DELETE FROM memories WHERE key = ?", (clave,))
            conexion.commit()
            return cursor.rowcount > 0
        except sqlite3.Error as error:
            conexion.rollback()
            raise MemoriaBaseDatosError(f"No se pudo olvidar el recuerdo: {error}") from error

    @_serializar
    def guardar_resumen(
        self, sesion_id: str, resumen: str, *, inicio: str, fin: str,
        mensajes: int = 0, importancia: int = 2,
    ) -> int:
        sesion_id = self._texto("El identificador de sesión", sesion_id, _MAX_CLAVE)
        resumen = self._texto("El resumen", resumen, _MAX_RESUMEN)
        inicio = self._texto("El inicio", inicio, _MAX_CLAVE)
        fin = self._texto("El fin", fin, _MAX_CLAVE)
        if not isinstance(mensajes, int) or isinstance(mensajes, bool) or mensajes < 0:
            raise MemoriaDatoInvalidoError("El número de mensajes no puede ser negativo.")
        if not isinstance(importancia, int) or isinstance(importancia, bool) or not 1 <= importancia <= 5:
            raise MemoriaDatoInvalidoError("La importancia debe ser un entero entre 1 y 5.")
        if parece_sensible(sesion_id, resumen):
            raise MemoriaSensibleError(
                "El resumen parece contener información sensible; no se ha guardado."
            )
        conexion = self._conexion_activa()
        ahora = _ahora()
        try:
            cursor = conexion.execute(
                """
                INSERT INTO conversation_summaries
                    (session_id, summary, start_at, end_at, message_count,
                     importance, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sesion_id, resumen, inicio, fin, mensajes, importancia, ahora, ahora),
            )
            conexion.commit()
            return int(cursor.lastrowid)
        except sqlite3.Error as error:
            conexion.rollback()
            raise MemoriaBaseDatosError(f"No se pudo guardar el resumen: {error}") from error

    @_serializar
    def listar_resumenes(self, *, sesion_id: Optional[str] = None) -> List[Resumen]:
        conexion = self._conexion_activa()
        try:
            if sesion_id is None:
                filas = conexion.execute(
                    "SELECT * FROM conversation_summaries ORDER BY end_at DESC, id DESC"
                ).fetchall()
            else:
                filas = conexion.execute(
                    """
                    SELECT * FROM conversation_summaries
                    WHERE session_id = ? ORDER BY end_at DESC, id DESC
                    """,
                    (sesion_id,),
                ).fetchall()
            return [_fila_resumen(fila) for fila in filas]
        except sqlite3.Error as error:
            raise MemoriaBaseDatosError(f"No se pudieron listar los resúmenes: {error}") from error

    @_serializar
    def buscar_resumenes(self, consulta: str = "", *, limite: int = 3) -> List[Resumen]:
        if not isinstance(consulta, str) or len(consulta) > _MAX_RESUMEN:
            raise MemoriaDatoInvalidoError("La consulta de resumen no es válida.")
        if not isinstance(limite, int) or isinstance(limite, bool) or not 1 <= limite <= 100:
            raise MemoriaDatoInvalidoError("El límite debe ser un entero entre 1 y 100.")
        conexion = self._conexion_activa()
        try:
            if consulta.strip():
                termino = f"%{consulta.strip()}%"
                filas = conexion.execute(
                    """
                    SELECT * FROM conversation_summaries
                    WHERE summary LIKE ? OR session_id LIKE ?
                    ORDER BY end_at DESC, id DESC LIMIT ?
                    """,
                    (termino, termino, limite),
                ).fetchall()
            else:
                filas = conexion.execute(
                    "SELECT * FROM conversation_summaries ORDER BY end_at DESC, id DESC LIMIT ?",
                    (limite,),
                ).fetchall()
            return [_fila_resumen(fila) for fila in filas]
        except sqlite3.Error as error:
            raise MemoriaBaseDatosError(f"No se pudieron buscar resúmenes: {error}") from error

    @_serializar
    def eliminar_resumen(self, identificador: int) -> bool:
        if not isinstance(identificador, int) or isinstance(identificador, bool):
            raise MemoriaDatoInvalidoError("El identificador debe ser un entero.")
        conexion = self._conexion_activa()
        try:
            cursor = conexion.execute(
                "DELETE FROM conversation_summaries WHERE id = ?", (identificador,)
            )
            conexion.commit()
            return cursor.rowcount == 1
        except sqlite3.Error as error:
            conexion.rollback()
            raise MemoriaBaseDatosError(f"No se pudo eliminar el resumen: {error}") from error

    @_serializar
    def close(self) -> None:
        self._parar_indice.set()
        self._pendientes.set()
        if self.embeddings is not None:
            self.embeddings.close()
        if self._conexion is not None:
            try:
                self._conexion.close()
            except sqlite3.Error as error:
                raise MemoriaBaseDatosError(
                    f"No se pudo cerrar la base de memoria: {error}"
                ) from error
            finally:
                self._conexion = None

    def __enter__(self) -> "SQLiteMemoryService":
        self._conexion_activa()
        return self

    def __exit__(self, tipo, valor, traza) -> None:
        self.close()
