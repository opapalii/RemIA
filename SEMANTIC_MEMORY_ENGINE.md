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

`Recuerda que…` guarda hechos y preferencias explícitos. `Guarda como categoría: …` admite además proyecto, acontecimiento, conversación, pendiente y alias. `Guarda como temporal hasta AAAA-MM-DD: …` fija el vencimiento al terminar ese día UTC. Las filas vencidas se conservan para el inspector. El estado narrativo mantiene su tabla de personaje y queda fuera de las búsquedas de hechos.

Los nombres escritos con mayúscula y los nombres citados tras un tipo de entidad aportan una coincidencia exacta. Cada nombre puede agrupar recuerdos que lo mencionan. `Guarda como alias: Milín = Milo` declara una equivalencia explícita. Los cambios de preferencias se consolidan cuando tienen un atributo inequívoco, como «mi color favorito». Las afirmaciones ambiguas se mantienen separadas. Cada edición o corrección archiva el valor anterior con su procedencia y sus fechas. Restaurar una revisión archiva a su vez la versión sustituida. El borrado explícito elimina la fila y sus revisiones y vectores asociados.

## 4. Inspector y conversación

En **Ajustes → Sistema → Inspeccionar memoria** se puede buscar por significado, filtrar categorías, decidir si una categoría aporta contexto al chat y consultar, editar o eliminar sus recuerdos. La ficha muestra procedencia, fechas, importancia, vencimiento, entidades y revisiones. El estado narrativo se consulta aparte. La exportación JSON local incluye recuerdos, revisiones, resúmenes, preferencias por categoría y el estado narrativo. La importación se valida en una transacción e incorpora claves ausentes sin sustituir el contenido existente. Los vectores se vuelven a generar en segundo plano.

Las respuestas que usaron memoria muestran **Recuerdos usados**. Cada referencia apunta al ID y la fecha de la versión consultada. El inspector puede resolver versiones anteriores mientras permanezcan archivadas y señala los recuerdos eliminados. Gaming conserva su base por perfil. La búsqueda, la lectura de revisiones y la importación/exportación se ejecutan fuera del hilo de QML.
