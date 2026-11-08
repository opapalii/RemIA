"""Contratos pequeños para desacoplar el núcleo de los proveedores.

Son interfaces opt-in: el flujo actual sigue usando directamente ``Cliente``,
``Voz`` y ``Hablante``. Las implementaciones futuras pueden adoptar estos
contratos de una en una sin romper las APIs existentes.
"""
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Optional, Protocol
from typing import Sequence
from typing import runtime_checkable


class LLMProvider(Protocol):
    def chat(self, modelo: str, mensajes: list, herramientas: Optional[list] = None,
             opciones: Optional[dict] = None, pensar: bool = False,
             keep_alive: str = "30m", cancelacion: Any = None) -> Iterable[tuple]:
        ...


class STTProvider(Protocol):
    def transcribir(self, ruta_audio: str, cancelacion: Any = None) -> str:
        ...


class TTSProvider(Protocol):
    def generar(self, texto: str) -> tuple:
        ...


class ConversationOrchestrator(Protocol):
    def responder(self, texto: str, **opciones: Any) -> Dict[str, Any]:
        ...


@runtime_checkable
class MemoryService(Protocol):
    """Contrato persistente para recuerdos y resúmenes de conversación."""

    def recordar(self, clave: str, valor: str) -> None:
        ...

    def olvidar(self, clave: str) -> bool:
        ...

    def recuperar(self, clave: str) -> Optional[str]:
        ...

    def guardar_recuerdo(
        self, clave: str, valor: str, *, tipo: str = "explicit",
        categoria: str = "general", origen: str = "user",
        importancia: int = 3, confianza: float = 1.0,
    ) -> int:
        ...

    def buscar_recuerdos(
        self, consulta: str, *, limite: int = 5,
        categorias: Optional[Sequence[str]] = None,
    ) -> Sequence[Any]:
        ...

    def listar_recuerdos(
        self, *, tipo: Optional[str] = None,
        incluir_inactivos: bool = False,
    ) -> Sequence[Any]:
        ...

    def actualizar_recuerdo(
        self, identificador: int, *, valor: Optional[str] = None,
        categoria: Optional[str] = None, importancia: Optional[int] = None,
        confianza: Optional[float] = None,
    ) -> bool:
        ...

    def eliminar_recuerdo(self, identificador: int) -> bool:
        ...

    def guardar_resumen(
        self, sesion_id: str, resumen: str, *, inicio: str, fin: str,
        mensajes: int = 0, importancia: int = 2,
    ) -> int:
        ...

    def listar_resumenes(self, *, sesion_id: Optional[str] = None) -> Sequence[Any]:
        ...

    def buscar_resumenes(self, consulta: str = "", *, limite: int = 3) -> Sequence[Any]:
        ...

    def eliminar_resumen(self, identificador: int) -> bool:
        ...

    def close(self) -> None:
        ...


@dataclass(frozen=True)
class Evento:
    tipo: str
    datos: dict


class EventBus:
    """Bus local síncrono y ligero para conectar UI, voz y núcleo más adelante."""

    def __init__(self):
        self._suscriptores = {}

    def suscribir(self, tipo: str, callback: Callable[[Evento], None]) -> None:
        self._suscriptores.setdefault(tipo, []).append(callback)

    def publicar(self, tipo: str, **datos: Any) -> None:
        evento = Evento(tipo, datos)
        for callback in tuple(self._suscriptores.get(tipo, ())):
            callback(evento)


class OllamaProvider:
    """Adaptador deliberadamente fino sobre el cliente Ollama actual."""

    def __init__(self, cliente):
        self.cliente = cliente

    def chat(self, *args, **kwargs):
        return self.cliente.chat(*args, **kwargs)
