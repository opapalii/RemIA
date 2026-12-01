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
from .recuperacion import entidades, expandir_alias, relevancia, terminos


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
    caduca_en: Optional[str] = None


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
_VIGENTE = "(expires_at IS NULL OR expires_at > ?)"
_SIN_CAMBIO = object()
_CAMPOS_RECUERDO = ("key", "value", "category", "source", "importance", "confidence",
                   "active", "updated_at", "expires_at")


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


def clave_explicita(contenido: str) -> str:
    normalizado = " ".join(contenido.casefold().split()).rstrip(".!")
    atributo = re.fullmatch(r"mi ([\w -]{1,60}? favorit[oa]) (?:ahora )?es .+", normalizado)
    if atributo:
        return "dato:" + atributo.group(1)
    if re.fullmatch(r"(?:ahora )?vivo en [\w -]+", normalizado):
        return "dato:residencia"
    mascota = re.fullmatch(r"mi (mascota|gato|gata|perro|perra) se llama .+", normalizado)
    if mascota:
        return "dato:nombre de mi " + mascota.group(1)
    preferencia = re.fullmatch(r"para ([\w -]{1,60}) prefiero .+", normalizado)
    if preferencia:
        return "dato:preferencia para " + preferencia.group(1)
    return "hecho:" + hashlib.sha256(normalizado.encode("utf-8")).hexdigest()


CATEGORIAS_EPISODIO = (
    "hecho", "preferencia", "proyecto", "acontecimiento", "conversación", "pendiente", "temporal", "alias",
)
_ALIAS = re.compile(r"([^=\n]{2,100})\s*=\s*([^=\n]{2,100})")


def clave_episodio(categoria, texto):
    if categoria == "preferencia" and clave_explicita(texto).startswith("dato:"):
        return clave_explicita(texto)
    if categoria == "alias" and "=" in texto:
        return "alias:" + " ".join(texto.split("=", 1)[0].casefold().split())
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
        caduca_en=fila["expires_at"],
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
            self._migrar_semantica()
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
                               WHERE m.active = 1 AND e.memory_id IS NULL AND
                               """ + _VIGENTE + " ORDER BY m.id LIMIT 8",
                            (proveedor.modelo, _ahora()),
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
                    self._parar_indice.wait(0.012)
            except (EmbeddingError, MemoriaCerradaError, sqlite3.Error) as error:
                self.error_indice = str(error)

    def _migrar_semantica(self):
        conexion = self._conexion_activa()
        if conexion.execute("PRAGMA user_version").fetchone()[0] >= 3:
            return
        with conexion:
            conexion.execute("BEGIN IMMEDIATE")
            if conexion.execute("PRAGMA user_version").fetchone()[0] >= 3:
                return
            columnas = {fila["name"] for fila in conexion.execute("PRAGMA table_info(memories)")}
            if "expires_at" not in columnas:
                conexion.execute("ALTER TABLE memories ADD COLUMN expires_at TEXT")
            conexion.execute("""
                CREATE TABLE IF NOT EXISTS memory_revisions (
                    id INTEGER PRIMARY KEY,
                    memory_id INTEGER NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
                    key TEXT NOT NULL, value TEXT NOT NULL, category TEXT NOT NULL, source TEXT NOT NULL,
                    importance INTEGER NOT NULL, confidence REAL NOT NULL, active INTEGER NOT NULL,
                    updated_at TEXT NOT NULL, expires_at TEXT
                )
            """)
            conexion.execute("CREATE INDEX IF NOT EXISTS idx_memory_revisions ON memory_revisions(memory_id)")
            conexion.execute("CREATE TABLE IF NOT EXISTS memory_disabled_categories (category TEXT PRIMARY KEY)")
            conexion.execute("""
                UPDATE memories SET category = CASE
                    WHEN key LIKE 'dato:%favorit%' OR kind = 'preference' THEN 'preferencia' ELSE 'hecho' END
                WHERE category = 'explicit' AND source = 'user' AND (key LIKE 'dato:%' OR key LIKE 'hecho:%')
            """)
            conexion.execute("""
                CREATE TRIGGER IF NOT EXISTS archive_memory_revision
                AFTER UPDATE ON memories
                WHEN OLD.key IS NOT NEW.key OR OLD.value IS NOT NEW.value OR
                     OLD.category IS NOT NEW.category OR OLD.source IS NOT NEW.source OR
                     OLD.importance IS NOT NEW.importance OR OLD.confidence IS NOT NEW.confidence OR
                     OLD.expires_at IS NOT NEW.expires_at OR OLD.active IS NOT NEW.active
                BEGIN
                    INSERT INTO memory_revisions
                        (memory_id, key, value, category, source, importance, confidence, active, updated_at, expires_at)
                    VALUES (OLD.id, OLD.key, OLD.value, OLD.category, OLD.source, OLD.importance,
                            OLD.confidence, OLD.active, OLD.updated_at, OLD.expires_at);
                END
            """)
            self._consolidar_preferencias_anteriores(conexion)
            conexion.execute("PRAGMA user_version = 3")

    @staticmethod
    def _consolidar_preferencias_anteriores(conexion):
        anteriores = conexion.execute("""
            SELECT * FROM memories WHERE active = 1 AND source = 'episodio' AND category = 'preferencia'
            AND key LIKE 'preferencia:%' ORDER BY updated_at DESC, id DESC
        """).fetchall()
        for fila in anteriores:
            clave = clave_explicita(fila["value"])
            if not clave.startswith("dato:"):
                continue
            actual = conexion.execute("SELECT * FROM memories WHERE kind=? AND key=?",
                                      (fila["kind"], clave)).fetchone()
            if actual is None:
                conexion.execute("UPDATE memories SET key=? WHERE id=?", (clave, fila["id"]))
                continue
            if not actual["active"] or (fila["updated_at"], fila["id"]) > (actual["updated_at"], actual["id"]):
                conexion.execute("""
                    UPDATE memories SET value=?, category=?, source=?, importance=?, confidence=?, active=1,
                    updated_at=?, expires_at=? WHERE id=?
                """, (*[fila[k] for k in ("value", "category", "source", "importance", "confidence",
                                         "updated_at", "expires_at")], actual["id"]))
            conexion.execute("UPDATE memories SET active=0 WHERE id=?", (fila["id"],))

    @staticmethod
    def _caducidad(valor):
        if valor is None:
            return None
        try:
            fecha = datetime.fromisoformat(valor)
            if fecha.tzinfo is not None:
                return fecha.astimezone(timezone.utc).isoformat()
        except (ValueError, TypeError, OverflowError):
            pass
        raise MemoriaDatoInvalidoError("La caducidad requiere fecha, hora y zona ISO 8601.")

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
        if categoria == "alias":
            alias = _ALIAS.fullmatch(valor)
            if not alias or not all(campo.strip() for campo in alias.groups()):
                raise MemoriaDatoInvalidoError("Escribe el alias como «alias = nombre».")
        return clave, valor, categoria, origen, importancia, float(confianza)

    @_serializar
    def guardar_recuerdo(
        self, clave: str, valor: str, *, tipo: str = "explicit",
        categoria: str = "general", origen: str = "user",
        importancia: int = 3, confianza: float = 1.0, caduca_en=None,
    ) -> int:
        if tipo not in ("explicit", "preference"):
            raise MemoriaDatoInvalidoError("El tipo debe ser 'explicit' o 'preference'.")
        datos = self._validar_recuerdo(
            clave, valor, categoria, origen, importancia, confianza
        )
        caduca_en = self._caducidad(caduca_en)
        if datos[2] == "temporal" and caduca_en is None:
            raise MemoriaDatoInvalidoError("Un recuerdo temporal necesita fecha de caducidad.")
        conexion = self._conexion_activa()
        ahora = _ahora()
        try:
            conexion.execute(
                """
                INSERT INTO memories
                    (kind, key, value, category, source, importance, confidence,
                     created_at, updated_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(kind, key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    source = excluded.source,
                    importance = excluded.importance,
                    confidence = excluded.confidence,
                    active = 1,
                    updated_at = excluded.updated_at,
                    expires_at = excluded.expires_at
                WHERE memories.value IS NOT excluded.value OR memories.category IS NOT excluded.category
                    OR memories.source IS NOT excluded.source OR memories.importance IS NOT excluded.importance
                    OR memories.confidence IS NOT excluded.confidence OR memories.expires_at IS NOT excluded.expires_at
                    OR memories.active = 0
                """,
                (tipo, *datos, ahora, ahora, caduca_en),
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
                WHERE key = ? AND active = 1 AND """ + _VIGENTE + """
                ORDER BY CASE kind WHEN 'explicit' THEN 0 ELSE 1 END
                LIMIT 1
                """,
                (clave.strip(), _ahora()),
            ).fetchone()
            return fila["value"] if fila else None
        except sqlite3.Error as error:
            raise MemoriaBaseDatosError(f"No se pudo recuperar el recuerdo: {error}") from error

    @_serializar
    def listar_recuerdos(
        self, *, tipo: Optional[str] = None, incluir_inactivos: bool = False,
        incluir_episodios: bool = True, excluir_desactivadas=False,
    ) -> List[Recuerdo]:
        if tipo is not None and tipo not in ("explicit", "preference"):
            raise MemoriaDatoInvalidoError("El tipo debe ser 'explicit' o 'preference'.")
        conexion = self._conexion_activa()
        condiciones = [] if incluir_inactivos else ["active = 1", _VIGENTE]
        parametros = [] if incluir_inactivos else [_ahora()]
        if excluir_desactivadas:
            condiciones.append("category NOT IN (SELECT category FROM memory_disabled_categories)")
        if not incluir_episodios:
            condiciones.append("source != 'episodio'")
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
        incluir_episodios=True, excluir_desactivadas=False, palabras_completas=False,
    ) -> List[Recuerdo]:
        consulta = self._texto("La consulta", consulta, _MAX_VALOR)
        if not isinstance(limite, int) or isinstance(limite, bool) or not 1 <= limite <= 100:
            raise MemoriaDatoInvalidoError("El límite debe ser un entero entre 1 y 100.")
        if categorias is not None and any(not isinstance(categoria, str) for categoria in categorias):
            raise MemoriaDatoInvalidoError("Las categorías deben ser texto.")
        conexion = self._conexion_activa()
        literal = consulta.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        termino = f"%{literal}%"
        condiciones = ["active = 1", _VIGENTE,
                       "(key LIKE ? ESCAPE '!' OR value LIKE ? ESCAPE '!' OR category LIKE ? ESCAPE '!')"]
        parametros = [_ahora(), termino, termino, termino]
        if excluir_desactivadas:
            condiciones.append("category NOT IN (SELECT category FROM memory_disabled_categories)")
        if not incluir_episodios:
            condiciones.append("source != 'episodio'")
        if categorias:
            marcadores = ", ".join("?" for _ in categorias)
            condiciones.append(f"category IN ({marcadores})")
            parametros.extend(categorias)
        tope_sql = "" if palabras_completas else "LIMIT ?"
        if not palabras_completas:
            parametros.append(limite)
        try:
            filas = conexion.execute(
                f"""
                SELECT * FROM memories
                WHERE {' AND '.join(condiciones)}
                ORDER BY importance DESC, COALESCE(last_used_at, updated_at) DESC, id DESC
                {tope_sql}
                """,
                parametros,
            ).fetchall()
            if palabras_completas:
                patron = re.compile(r"(?<!\w)" + re.escape(consulta) + r"(?!\w)", re.I)
                filas = [f for f in filas if any(patron.search(f[c]) for c in ("key", "value", "category"))]
            return [_fila_recuerdo(fila) for fila in filas[:limite]]
        except sqlite3.Error as error:
            raise MemoriaBaseDatosError(f"No se pudieron buscar recuerdos: {error}") from error

    @_serializar
    def actualizar_recuerdo(
        self, identificador: int, *, valor: Optional[str] = None,
        categoria: Optional[str] = None, importancia: Optional[int] = None,
        confianza: Optional[float] = None, caduca_en=_SIN_CAMBIO, esperado=None,
    ) -> bool:
        if not isinstance(identificador, int) or isinstance(identificador, bool):
            raise MemoriaDatoInvalidoError("El identificador debe ser un entero.")
        cambios = {}
        if caduca_en is not _SIN_CAMBIO:
            cambios["expires_at"] = self._caducidad(caduca_en)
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
        conexion = self._conexion_activa()
        try:
            fila = conexion.execute("SELECT * FROM memories WHERE id = ?", (identificador,)).fetchone()
            if fila is None:
                return False
            if esperado is not None and fila["updated_at"] != esperado:
                raise MemoriaDatoInvalidoError("El recuerdo cambió. Vuelve a abrir la ficha.")
            if {"value", "category", "expires_at"} & cambios.keys():
                valor_final = cambios.get("value", fila["value"])
                categoria_final = cambios.get("category", fila["category"])
                if "value" in cambios and fila["category"] in ("explicit", "hecho", "preferencia") and fila["source"] == "user":
                    nueva = clave_explicita(valor_final)
                    if fila["key"].startswith("hecho:") or (fila["key"].startswith("dato:") and nueva.startswith("dato:")):
                        cambios["key"] = nueva
                if fila["source"] == "episodio" and {"value", "category"} & cambios.keys():
                    cambios["key"] = clave_episodio(categoria_final, valor_final)
                self._validar_recuerdo(cambios.get("key", fila["key"]), valor_final, categoria_final,
                                       fila["source"], fila["importance"], fila["confidence"])
                if categoria_final == "temporal" and not cambios.get("expires_at", fila["expires_at"]):
                    raise MemoriaDatoInvalidoError("Un recuerdo temporal necesita fecha de caducidad.")
            if fila["active"] and all(fila[campo] == valor for campo, valor in cambios.items()):
                return True
            cambios["updated_at"] = _ahora()
            asignaciones = ", ".join(f"{campo} = ?" for campo in cambios)
            parametros = [*cambios.values(), identificador, fila["updated_at"]]
            cursor = conexion.execute(
                f"UPDATE memories SET {asignaciones}, active = 1 WHERE id = ? AND updated_at = ?",
                parametros,
            )
            conexion.commit()
            self._pendientes.set()
            return cursor.rowcount == 1
        except sqlite3.Error as error:
            conexion.rollback()
            raise MemoriaBaseDatosError(f"No se pudo actualizar el recuerdo: {error}") from error

    def buscar_contexto(self, texto, *, limite=5, categorias=None, incluir_episodios=True,
                        excluir_desactivadas=True, incluir_inactivos=False):
        """Ordena por señales híbridas. Separa la inferencia de las lecturas SQLite."""
        consulta = terminos(texto)
        if not consulta:
            return []
        proveedor = self.embeddings
        vector = None
        try:
            with self._lock:
                conexion = self._conexion_activa()
                hay_indice = proveedor is not None and conexion.execute(
                    "SELECT 1 FROM memory_embeddings WHERE model = ? LIMIT 1", (proveedor.modelo,)
                ).fetchone()
                filas_alias = conexion.execute(
                    "SELECT value FROM memories WHERE active = 1 AND category = 'alias' AND " + _VIGENTE +
                    " AND category NOT IN (SELECT category FROM memory_disabled_categories)", (_ahora(),),
                ).fetchall() if incluir_episodios else ()
            alias = [tuple(campo.strip() for campo in m.groups()) for fila in filas_alias
                     if (m := _ALIAS.fullmatch(fila["value"]))]
            expansion = expandir_alias(texto, alias)
            consulta |= terminos(expansion)
            nombres = {n.casefold() for n in entidades(texto + " " + expansion)}
            if hay_indice:
                try:
                    vectores = proveedor.codificar([texto + " " + expansion], consulta=True)
                    if len(vectores) != 1:
                        raise EmbeddingError("Falta el embedding de la consulta.")
                    vector = normalizar_vector(vectores[0], proveedor.dimension)
                except EmbeddingError:
                    self._pendientes.set()
            condiciones = ["1 = 1"]
            parametros = [proveedor.modelo if vector else None]
            if not incluir_inactivos:
                condiciones.extend(["m.active = 1", _VIGENTE])
                parametros.append(_ahora())
            if excluir_desactivadas:
                condiciones.append("m.category NOT IN (SELECT category FROM memory_disabled_categories)")
                condiciones.append("m.category != 'alias'")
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
            peso = relevancia(fila, consulta, nombres, vector, documento, ahora)
            if peso:
                resultados.append((peso, fila["updated_at"], fila["id"], fila))
        resultados.sort(reverse=True)
        return [_fila_recuerdo(fila) for _, _, _, fila in resultados[:limite]]

    @_serializar
    def categorias_desactivadas(self):
        return [fila[0] for fila in self._conexion_activa().execute(
            "SELECT category FROM memory_disabled_categories ORDER BY category"
        )]

    @_serializar
    def obtener_recuerdo(self, identificador):
        fila = self._conexion_activa().execute("SELECT * FROM memories WHERE id = ?", (identificador,)).fetchone()
        return _fila_recuerdo(fila) if fila else None

    @_serializar
    def consultar_usados(self, referencias):
        conexion = self._conexion_activa()
        usados = []
        for identificador, fecha in referencias:
            fila = conexion.execute(
                """SELECT value, category, source, updated_at FROM memories WHERE id = ? AND updated_at = ?
                   UNION ALL
                   SELECT value, category, source, updated_at FROM memory_revisions
                   WHERE memory_id = ? AND updated_at = ? LIMIT 1""",
                (identificador, fecha, identificador, fecha),
            ).fetchone()
            usados.append(dict(fila) if fila else None)
        return usados

    @_serializar
    def activar_categoria(self, categoria, activa):
        categoria = self._texto("La categoría", categoria, _MAX_CATEGORIA)
        conexion = self._conexion_activa()
        with conexion:
            sql = ("DELETE FROM memory_disabled_categories WHERE category = ?" if activa else
                   "INSERT OR IGNORE INTO memory_disabled_categories VALUES (?)")
            conexion.execute(sql, (categoria,))

    @_serializar
    def revisiones(self, identificador):
        return [dict(fila) for fila in self._conexion_activa().execute(
            "SELECT * FROM memory_revisions WHERE memory_id = ? ORDER BY id DESC", (identificador,)
        )]

    @_serializar
    def restaurar_revision(self, identificador, revision, *, esperado=None):
        conexion = self._conexion_activa()
        with conexion:
            fila = conexion.execute(
                "SELECT * FROM memory_revisions WHERE memory_id = ? AND id = ?", (identificador, revision)
            ).fetchone()
            if fila is None:
                return False
            actual = conexion.execute("SELECT * FROM memories WHERE id = ?", (identificador,)).fetchone()
            campos = tuple(k for k in _CAMPOS_RECUERDO if k != "updated_at")
            if actual is None or esperado is not None and actual["updated_at"] != esperado:
                return False
            if all(actual[k] == fila[k] for k in campos):
                return True
            try:
                cursor = conexion.execute(
                    """UPDATE memories SET key=?, value=?, category=?, source=?, importance=?, confidence=?,
                       active=?, expires_at=?, updated_at=? WHERE id=? AND updated_at=?""",
                    (*[fila[k] for k in campos], _ahora(), identificador, actual["updated_at"]),
                )
            except sqlite3.IntegrityError as error:
                raise MemoriaDatoInvalidoError("La revisión entra en conflicto con otro recuerdo.") from error
        self._pendientes.set()
        return cursor.rowcount == 1

    @_serializar
    def exportar(self):
        conexion = self._conexion_activa()
        with conexion:
            conexion.execute("BEGIN")
            return {
                "formato": "RemIA/memoria/1",
                "recuerdos": [dict(f) for f in conexion.execute("SELECT * FROM memories ORDER BY id")],
                "revisiones": [dict(f) for f in conexion.execute("SELECT * FROM memory_revisions ORDER BY id")],
                "resumenes": [dict(f) for f in conexion.execute("SELECT * FROM conversation_summaries ORDER BY id")],
                "categorias_desactivadas": self.categorias_desactivadas(),
                "narrativa": self.estado_personaje(),
            }

    def _campos_importados(self, fila):
        datos = self._validar_recuerdo(*[fila[campo] for campo in _CAMPOS_RECUERDO[:6]])
        if type(fila["active"]) is not int or fila["active"] not in (0, 1):
            raise MemoriaDatoInvalidoError("El estado del recuerdo no es válido.")
        modificacion = self._caducidad(fila["updated_at"])
        caducidad = self._caducidad(fila["expires_at"])
        if not modificacion or (datos[2] == "temporal" and not caducidad):
            raise MemoriaDatoInvalidoError("Las fechas del recuerdo no son válidas.")
        return (*datos, fila["active"], modificacion, caducidad)

    @_serializar
    def importar(self, archivo):
        """Fusiona una exportación sin reemplazar ninguna fila existente."""
        if not isinstance(archivo, dict) or archivo.get("formato") != "RemIA/memoria/1":
            raise MemoriaDatoInvalidoError("El archivo no es una exportación de memoria de RemIA.")
        conexion = self._conexion_activa()
        ids = {}
        omitidos = 0
        try:
            with conexion:
                conexion.execute("BEGIN IMMEDIATE")
                for nombre in ("recuerdos", "revisiones", "resumenes", "categorias_desactivadas"):
                    if not isinstance(archivo[nombre], list):
                        raise ValueError(nombre)
                vistos = set()
                for fila in archivo["recuerdos"]:
                    anterior = fila["id"]
                    if type(anterior) is not int or anterior < 1 or anterior in vistos:
                        raise ValueError("Identificador de exportación inválido")
                    vistos.add(anterior)
                    if fila["kind"] not in ("explicit", "preference"):
                        raise ValueError("Tipo de recuerdo inválido")
                    datos = self._campos_importados(fila)
                    creado = self._caducidad(fila["created_at"])
                    if creado is None:
                        raise ValueError("Falta la fecha de creación")
                    if conexion.execute("SELECT id FROM memories WHERE kind = ? AND key = ?",
                                        (fila["kind"], datos[0])).fetchone():
                        omitidos += 1
                        continue
                    cursor = conexion.execute(
                        """INSERT INTO memories (kind, key, value, category, source, importance, confidence,
                           active, updated_at, expires_at, created_at, last_used_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (fila["kind"], *datos, creado, self._caducidad(fila["last_used_at"])),
                    )
                    ids[anterior] = cursor.lastrowid
                for fila in archivo["revisiones"]:
                    anterior = fila["memory_id"]
                    if type(anterior) is not int or anterior not in vistos:
                        raise ValueError("Revisión sin recuerdo")
                    datos = self._campos_importados(fila)
                    if anterior in ids:
                        conexion.execute(
                            """INSERT INTO memory_revisions (memory_id, key, value, category, source,
                               importance, confidence, active, updated_at, expires_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                            (ids[anterior], *datos),
                        )
                for fila in archivo["resumenes"]:
                    resumen = self._texto("El resumen", fila["summary"], _MAX_RESUMEN)
                    sesion = self._texto("La sesión", fila["session_id"], _MAX_CLAVE)
                    inicio = self._texto("El inicio", fila["start_at"], _MAX_CLAVE)
                    fin = self._texto("El fin", fila["end_at"], _MAX_CLAVE)
                    cantidad, importancia = fila["message_count"], fila["importance"]
                    if (parece_sensible(sesion, resumen) or type(cantidad) is not int or cantidad < 0
                            or type(importancia) is not int or not 1 <= importancia <= 5):
                        raise ValueError("Resumen inválido")
                    if not conexion.execute(
                        """SELECT 1 FROM conversation_summaries
                           WHERE session_id=? AND summary=? AND start_at=? AND end_at=?""",
                        (sesion, resumen, inicio, fin),
                    ).fetchone():
                        conexion.execute(
                            """INSERT INTO conversation_summaries
                               (session_id, summary, start_at, end_at, message_count, importance, created_at, updated_at)
                               VALUES (?,?,?,?,?,?,?,?)""",
                            (sesion, resumen, inicio, fin, cantidad, importancia,
                             self._caducidad(fila["created_at"]), self._caducidad(fila["updated_at"])),
                        )
                for categoria in archivo["categorias_desactivadas"]:
                    categoria = self._texto("La categoría", categoria, _MAX_CATEGORIA)
                    conexion.execute("INSERT OR IGNORE INTO memory_disabled_categories VALUES (?)", (categoria,))
                narrativa = archivo["narrativa"]
                if not isinstance(narrativa, dict):
                    raise ValueError("Estado narrativo inválido")
                if narrativa:
                    conexion.execute("INSERT OR IGNORE INTO character_state VALUES (1, ?)",
                                     (json.dumps(narrativa, allow_nan=False),))
        except (KeyError, ValueError, TypeError, sqlite3.Error) as error:
            raise MemoriaDatoInvalidoError(f"El archivo de memoria contiene datos inválidos: {error}") from error
        self._pendientes.set()
        return len(ids), omitidos

    @_serializar
    def eliminar_recuerdo(self, identificador: int, *, esperado=None) -> bool:
        if not isinstance(identificador, int) or isinstance(identificador, bool):
            raise MemoriaDatoInvalidoError("El identificador debe ser un entero.")
        conexion = self._conexion_activa()
        try:
            cursor = conexion.execute("DELETE FROM memories WHERE id = ? AND (? IS NULL OR updated_at = ?)",
                                      (identificador, esperado, esperado))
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
