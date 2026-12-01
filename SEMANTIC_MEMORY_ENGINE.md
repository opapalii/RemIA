# RemIA · Semantic Memory Engine

## Integración

`main` sigue en `7acc8ae`. Es ancestro de Asistente de escritorio (`c58c769`) y Voz natural (`916b3c1`). La simulación de avance en `main` rechaza la sobrescritura de `DESKTOP_ASSISTANT.md`, aunque su blob coincide con el de la rama. Se verificó una copia externa con SHA-256 `2cae6aaf3a074444ec5e4309f89ee9ee1a0042086839817b896b7f48a4b44bb5`. El worktree de memoria arranca en `916b3c1` e incorpora los cambios locales de naturalidad y su documentación mediante un parche validado. La configuración, los WAV, el bytecode local y las bases personales siguen en su ubicación.

## 1. Embeddings locales

| Modelo | Vector | CPU y elección |
| --- | ---: | --- |
| [multilingual MiniLM L12 v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/main/onnx) | 384 | Modelo multilingüe de similitud con ONNX UINT8 AVX2 de 118 MB. Seleccionado para el PC objetivo. |
| [multilingual E5 small](https://huggingface.co/intfloat/multilingual-e5-small) | 384 | Entrenado para recuperación con prefijos específicos. Su [exportación INT8 oficial](https://huggingface.co/intfloat/multilingual-e5-small/tree/main/onnx) usa AVX512 VNNI. |

El proveedor MiniLM recibe texto mediante JSON por stdin. ONNX usa únicamente CPU con un hilo de inferencia. Las dependencias se cargan en un intérprete separado porque ONNX Runtime 1.32 no ofrece rueda de Windows para Python 3.15. SQLite conserva un vector normalizado por recuerdo y modelo. El índice es derivado y se invalida al cambiar o borrar la fuente. La indexación reconstruye los vectores en lotes de fondo.

Para activar MiniLM, prepara un Python 3.11–3.14 con `onnxruntime`, `numpy` y `tokenizers`. Guarda `tokenizer.json` y `onnx/model_quint8_avx2.onnx` del repositorio oficial juntos en un directorio local. En el bloque `memoria` de la configuración, apunta `embeddings_python` al intérprete y `embeddings_modelo` al directorio. La aplicación no descarga archivos en ejecución. La recuperación léxica sigue disponible mientras falten pesos o se genere el índice.

## 2. Recuperación híbrida

Se combinan términos completos, coseno, fecha de modificación e importancia. Una referencia breve como «¿Y eso?» puede usar el último mensaje del usuario. Los saludos quedan fuera de la búsqueda. La búsqueda contextual usa el índice disponible y mantiene la búsqueda literal para identificar de forma inequívoca qué fila se modifica. El modelo conversacional conserva el sistema breve y ocho pares de historial por defecto. El presupuesto `memoria.max_tokens_prompt` cuenta conservadoramente los bytes UTF-8 de todo el bloque, incluidos delimitadores e instrucciones, para el tokenizador con respaldo por bytes del modelo local. El valor cero desactiva el bloque y el valor inicial es 768. Los identificadores y la cota efectiva viajan en las métricas del turno.

## 3. Entidades y consolidación

`Recuerda que…` guarda hechos y preferencias explícitos. `Guarda como categoría: …` admite además proyecto, acontecimiento, conversación, pendiente y alias. `Guarda como temporal hasta AAAA-MM-DD: …` fija el vencimiento al terminar ese día en la zona horaria del equipo. Las filas vencidas se conservan para el inspector. El estado narrativo mantiene su tabla de personaje y queda fuera de las búsquedas de hechos.

Los nombres escritos con mayúscula y los nombres citados tras un tipo de entidad aportan una coincidencia exacta. Cada nombre puede agrupar recuerdos que lo mencionan. `Guarda como alias: Milín = Milo` declara una equivalencia explícita. Los cambios de preferencias se consolidan cuando tienen un atributo inequívoco, como «mi color favorito». Las afirmaciones ambiguas se mantienen separadas. Cada edición o corrección archiva el valor anterior con su procedencia y sus fechas. Restaurar una revisión archiva a su vez la versión sustituida. El borrado explícito elimina la fila y sus revisiones y vectores asociados.

## 4. Inspector y conversación

En **Ajustes → Sistema → Inspeccionar memoria** se puede buscar por significado, filtrar categorías, decidir si una categoría aporta contexto al chat y consultar, editar o eliminar sus recuerdos. La ficha muestra procedencia, fechas, importancia, vencimiento, entidades y revisiones. El estado narrativo se consulta aparte. La exportación JSON local incluye recuerdos, revisiones, resúmenes, preferencias por categoría y el estado narrativo. La importación se valida en una transacción e incorpora claves ausentes sin sustituir el contenido existente. Los vectores se vuelven a generar en segundo plano.

Las respuestas que usaron memoria muestran **Recuerdos usados**. Cada referencia apunta al ID y la fecha de la versión consultada. El inspector puede resolver versiones anteriores mientras permanezcan archivadas y señala los recuerdos eliminados. Gaming conserva su base por perfil. La búsqueda, la lectura de revisiones y la importación/exportación se ejecutan fuera del hilo de QML.

## 5. Migración, rendimiento y validación

SQLite añade un índice vectorial derivado, caducidad, revisiones y categorías desactivadas a la base existente. La migración conserva ID, contenido, procedencia y fechas. Las preferencias explícitas anteriores con un atributo reconocible conservan la versión vigente y archivan las anteriores. Reiniciar reutiliza los vectores del mismo modelo. Se validó la migración desde un esquema anterior sin columnas semánticas y la conservación del índice después de cerrar y reabrir la base.

### MiniLM y SQLite en la GTX 1650

Se indexaron 5.000 notas sintéticas con MiniLM INT8 y ONNX Runtime. Se hicieron 36 consultas repetidas al índice completo y una consulta tras reabrir la base. Se recuperó la nota esperada por paráfrasis y una petición de chiste devolvió cero recuerdos.

| Medida | Resultado |
| --- | ---: |
| Indexación en segundo plano | 51,65 s |
| Búsqueda con 5.000 vectores, mediana / p95 | 99,0 / 138,5 ms |
| SQLite con notas y vectores | 11,24 MiB |
| RAM del trabajador, incluidos procesos auxiliares | 454,7 MiB |
| RAM del proceso de ensayo, antes / después de consultar | 29,2 / 43,1 MiB |
| CPU durante búsquedas consecutivas | 98,1 % de un núcleo |
| VRAM global, antes / justo después de indexar | 3.673 / 3.671 MiB |

El 4B estaba residente en Ollama. La VRAM mide todo el equipo y varió entre muestras. El codificador se ejecuta con el proveedor de CPU, un hilo de inferencia, prioridad reducida en Windows y una pausa de 12 ms entre lotes. La búsqueda consulta el índice disponible y usa la señal léxica si el codificador está arrancando, ocupado o inaccesible.

En Windows con Direct3D 11, se abrió el inspector y se consultó su ficha mientras se reconstruía el índice. La pasada de cinco segundos, con el inspector cerrado y un solo visor, registró **29,13 FPS de Live2D** y **29,21 FPS en Qt**. El árbol de RemIA usó 940,7 MiB de RAM y el 89,2 % de un núcleo. La VRAM global pasó de 3.767 a 3.743 MiB durante la muestra. El objetivo del visor sigue configurado en 30 FPS.

La repetición de control con el índice pausado quedó pendiente. El banco anterior de Live2D detuvo esa pasada al superar su umbral de 75 °C. Las comprobaciones de interfaz y trazas de esa ejecución pasaron.

### Comparación con Ollama

La comparación usó el 4B instalado, semilla 73, las mismas seis notas ficticias y una base temporal reabierta. La referencia fue `225d33c`, el punto de integración con el recuperador anterior. Cada turno hizo una llamada al modelo. El control de la versión nueva repitió los cinco turnos pertinentes con presupuesto cero.

| Turno | Anterior | Híbrido |
| --- | --- | --- |
| Transporte sobre raíles | Ninguna nota | Preferencia por el tren |
| Bebida vegetal del espresso | Una nota pertinente y cuatro ajenas | Leche de avena |
| Reacción de la felina a la pólvora | Ninguna nota | Lúa y los fuegos artificiales |
| Ordenar imágenes del cielo | Ninguna nota | Proyecto Boreal |
| Escondite de Mila | Una nota pertinente y una ajena | Mila debajo de la cama |
| Saludo, chiste y charla breve | Cero notas en los tres | Cero notas en los tres |

La nota pertinente llegó a **5/5** turnos frente a **2/5**. Ollama tomó el dato en los cinco turnos con memoria activa. El 4B aún puede añadir detalles sin respaldo o formular preguntas de relleno. Las cinco comparaciones con el bloque desactivado midieron **90–94 tokens de entrada adicionales** con memoria activa. La recuperación de las seis notas tardó **9,1–13,9 ms** en los cinco casos pertinentes. En la pasada final, la diferencia emparejada de mediana al primer token fue de **+0,84 s** y al texto completo de **−1,60 s**. Las pasadas tuvieron variaciones sustanciales incluso en turnos idénticos sin memoria. Estas muestras acotan el trabajo de recuperación y los tokens añadidos. La latencia final de generación depende también del prellenado de Ollama y del texto emitido.

Los nombres se reconocen mediante reglas. Un nombre en minúsculas o un alias no declarado puede requerir una coincidencia por texto. El índice hace una comparación lineal en SQLite y memoria, suficiente para las 5.000 notas de esta validación. Los perfiles Gaming conservan su recuperación léxica independiente. La base personal y su configuración quedaron fuera de los ensayos.

La regresión con Python 3.15.2 y WebEngine ejecutó **536 pruebas en 122,38 s**, con **525 aprobadas y 11 omitidas**. Se ejecutó desde una copia temporal hermana de `.venv` para que la prueba de búsqueda de archivos pudiera usar una ruta permitida. WebEngine emitió el aviso de contexto compartido en la ejecución sin pantalla. La prueba gráfica real usó Direct3D 11. El inspector, la traza por respuesta y la migración también se comprobaron en una ejecución focal.

Siguen pendientes las validaciones físicas de Natural Voice Engine con habla humana, escucha por altavoz, realimentación fuerte y medición del sonido residual. [Natural Voice Engine](NATURAL_VOICE_ENGINE.md)
