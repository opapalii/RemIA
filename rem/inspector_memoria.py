"""Operaciones locales del inspector. Se ejecutan fuera del hilo de Qt."""
from dataclasses import asdict
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .memoria import CATEGORIAS_EPISODIO, MemoriaDatoInvalidoError
from .recuperacion import entidades


_PAGINA = 40
_MAX_ARCHIVO = 64 * 1024 * 1024


def operar(memoria, accion, datos):
    if accion == "buscar":
        categoria = datos["categoria"]
        consulta = datos["consulta"].strip()[:4000]
        pagina = max(0, int(datos["pagina"]))
        desde, hasta = pagina * _PAGINA, (pagina + 1) * _PAGINA
        desactivadas = memoria.categorias_desactivadas()
        todos = memoria.listar_recuerdos(incluir_inactivos=True)
        categorias = sorted(set(CATEGORIAS_EPISODIO) | {r.categoria for r in todos} | set(desactivadas))
        if consulta:
            encontrados = memoria.buscar_contexto(consulta, limite=hasta + 1,
                                                  categorias=[categoria] if categoria else None,
                                                  excluir_desactivadas=False, incluir_inactivos=True)
        else:
            encontrados = [r for r in todos if not categoria or categoria == r.categoria]
        return {"filas": [asdict(r) for r in encontrados[desde:hasta]], "categorias": categorias,
                "desactivadas": desactivadas, "mas": len(encontrados) > hasta, "pagina": pagina,
                "aviso": (memoria.error_indice if memoria.embeddings is not None else
                          "MiniLM sin configurar. La búsqueda usa coincidencias de palabras.")}
    if accion == "detalle":
        identificador = datos["id"]
        fila = memoria.obtener_recuerdo(identificador)
        if fila is None:
            raise MemoriaDatoInvalidoError("El recuerdo ya no está disponible.")
        return {"detalle": asdict(fila), "revisiones": memoria.revisiones(identificador),
                "entidades": list(entidades(fila.valor))}
    if accion == "actualizar":
        realizado = memoria.actualizar_recuerdo(
            datos["id"], valor=datos["valor"], categoria=datos["categoria"],
            importancia=datos["importancia"], caduca_en=datos["caduca_en"] or None, esperado=datos["esperado"],
        )
        return {"mensaje": "Recuerdo actualizado." if realizado else "El recuerdo ya no está disponible."}
    if accion == "borrar":
        realizado = memoria.eliminar_recuerdo(datos["id"], esperado=datos["esperado"])
        return {"mensaje": "Recuerdo eliminado." if realizado else "El recuerdo cambió o ya no está disponible."}
    if accion == "restaurar":
        realizado = memoria.restaurar_revision(datos["id"], datos["revision"], esperado=datos["esperado"])
        return {"mensaje": "Revisión restaurada." if realizado else "La revisión ya no está disponible."}
    if accion == "categoria":
        memoria.activar_categoria(datos["categoria"], datos["activa"])
        return {"mensaje": "Categoría actualizada."}
    if accion == "narrativa":
        return {"narrativa": json.dumps(memoria.estado_personaje(), ensure_ascii=False, indent=2)}
    if accion in ("exportar", "importar"):
        ruta = Path(datos["ruta"])
        if ruta.suffix.casefold() != ".json" or ruta.resolve() == Path(memoria.ruta).resolve():
            raise MemoriaDatoInvalidoError("Selecciona un archivo JSON distinto de la base de memoria.")
        if accion == "exportar":
            archivo = memoria.exportar()
            temporal = None
            try:
                with NamedTemporaryFile(mode="w", encoding="utf-8", dir=ruta.parent, delete=False) as salida:
                    temporal = Path(salida.name)
                    json.dump(archivo, salida, ensure_ascii=False, indent=2, allow_nan=False)
                if temporal.stat().st_size > _MAX_ARCHIVO:
                    raise MemoriaDatoInvalidoError("La exportación supera el máximo de 64 MiB.")
                os.replace(temporal, ruta)
            finally:
                if temporal is not None:
                    temporal.unlink(missing_ok=True)
            return {"mensaje": "Memoria exportada."}
        with ruta.open("rb") as entrada:
            contenido = entrada.read(_MAX_ARCHIVO + 1)
        if len(contenido) > _MAX_ARCHIVO:
            raise MemoriaDatoInvalidoError("El archivo supera el máximo de 64 MiB.")
        nuevos, omitidos = memoria.importar(json.loads(contenido))
        return {"mensaje": f"Recuerdos importados: {nuevos}. Claves ya existentes: {omitidos}.",
                "estado_personaje": memoria.estado_personaje()}
    raise MemoriaDatoInvalidoError("Operación de memoria desconocida.")
