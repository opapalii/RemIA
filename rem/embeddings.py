"""Contrato de embeddings y adaptador a un codificador local de CPU."""
from math import hypot, isfinite
from pathlib import Path
from queue import Empty, Queue
import json
import os
import subprocess
from threading import Lock, Thread
from typing import Protocol, Sequence


class EmbeddingError(Exception):
    pass


class EmbeddingProvider(Protocol):
    modelo: str
    dimension: int

    def codificar(self, textos: Sequence[str], *, consulta: bool = False) -> Sequence[Sequence[float]]:
        ...

    def close(self) -> None:
        ...


def normalizar_vector(vector, dimension):
    if len(vector) != dimension or not all(isfinite(x) for x in vector):
        raise EmbeddingError("El codificador devolvió un vector inválido.")
    norma = hypot(*vector)
    if not norma or not isfinite(norma):
        raise EmbeddingError("El codificador devolvió una norma inválida.")
    return [x / norma for x in vector]


class MiniLM:
    dimension = 384

    def __init__(self, python, ruta):
        ruta = Path(ruta).expanduser().resolve()
        self._comando = [
            str(Path(python).expanduser().resolve()), "-u", str(Path(__file__).with_name("trabajador_embeddings.py")),
            str(ruta),
        ]
        huella = [str(ruta)]
        for archivo in ("tokenizer.json", "model_quint8_avx2.onnx"):
            try:
                datos = (ruta / archivo).stat()
                huella.extend((datos.st_size, datos.st_mtime_ns))
            except OSError:
                huella.append(None)
        self.modelo = "multilingual-MiniLM-L12-v2/int8/mean/192:" + json.dumps(huella)
        self._lock = Lock()
        self._proceso = None
        self._activado = True

    @staticmethod
    def _leer(proceso, respuestas):
        try:
            for linea in proceso.stdout:
                respuestas.put(linea)
        finally:
            proceso.stdout.close()
            respuestas.put(None)

    def codificar(self, textos, *, consulta=False):
        if not self._lock.acquire(timeout=0.1 if consulta else 10):
            raise EmbeddingError("El codificador está indexando.")
        try:
            if not self._activado:
                raise EmbeddingError("El codificador está cerrado.")
            if self._proceso is None:
                if consulta:
                    raise EmbeddingError("El codificador se está preparando.")
                self._proceso = subprocess.Popen(
                    self._comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, encoding="utf-8",
                    creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
                                   if os.name == "nt" else 0),
                )
                self._respuestas = Queue()
                Thread(target=self._leer, args=(self._proceso, self._respuestas), daemon=True).start()
            self._proceso.stdin.write(json.dumps(list(textos)) + "\n")
            self._proceso.stdin.flush()
            linea = self._respuestas.get(timeout=0.4 if consulta else 30)
            if linea is None:
                raise EmbeddingError("El proceso de embeddings terminó.")
            resultado = json.loads(linea)
            if "error" in resultado:
                raise EmbeddingError(resultado["error"])
            return resultado["vectores"]
        except (OSError, ValueError, Empty, EmbeddingError) as error:
            self._detener()
            raise EmbeddingError(str(error) or "Tiempo de espera del codificador agotado.") from error
        finally:
            self._lock.release()

    def _detener(self):
        proceso, self._proceso = self._proceso, None
        if proceso is not None:
            proceso.kill()
            proceso.wait()
            proceso.stdin.close()

    def close(self):
        self._activado = False
        # Interrumpe una inferencia de fondo antes de esperar su bloqueo.
        proceso = self._proceso
        if proceso is not None:
            proceso.kill()
        with self._lock:
            self._detener()
