# Estado de RemIA · 1 de diciembre de 2026

## Integración RemIA 2.0

La rama `codex/remia-2.0` conserva la secuencia de commits hasta `564713d` e incorpora la documentación de instalación. Se generó el ZIP desde un árbol limpio, se instaló en una carpeta vacía con un Escritorio aislado y se verificó el arranque de QML y la presencia de los módulos de personaje, escritorio, voz, memoria y visión.

La regresión con una descarga independiente de Python 3.15.2, Qt 6.12.0 y WebEngine ejecutó **546 pruebas en 118,01 s**, con **535 aprobadas y 11 omitidas**. WebEngine volvió a emitir avisos de contexto gráfico al ejecutar sin pantalla. Los ensayos físicos pendientes se indican en las secciones de voz, memoria y visión.

El árbol para distribución excluye el WAV y cuatro archivos de bytecode heredados. `datos/` y los entornos locales quedan fuera de Git. Se revisó el historial que se incorporará a `main` y los tres bancos temporales de visión señalados por Bitdefender quedaron fuera del historial y del instalador. Se consultó el estado del servicio y se contrastaron los nombres con los scripts generados para las pruebas. Los registros accesibles no permitieron confirmar la clasificación de las tres alertas. [Instalación y funcionalidades](README.md)

## Vision & Screen Awareness Engine

La rama `codex/vision-engine` parte de `7a0aace`. El centro y la mascota comparten el panel **Visión** para analizar una ventana, un monitor, una región o hasta dos imágenes y para iniciar sesiones revocables de cinco minutos. Los permisos de captura y de envío de píxeles al modelo local empiezan desactivados. Windows OCR procesa texto y cajas en memoria. El turno visual se ejecuta sin herramientas, rutinas ni memoria semántica.

En Windows se verificó la captura real de una ventana seleccionada, el bloqueo de una ventana protegida y de una aplicación excluida, y la lectura de texto en español, inglés y código. El modelo instalado Q4_K_M aceptó imágenes reales y devolvió «Azul» mediante RemIA. En el ensayo directo con Ollama, el modelo pasó de 12,75 s en frío a 0,24 s al repetir la misma imagen, con un único modelo y 3.302 MiB de VRAM global. [Plan, privacidad y resultados](VISION_ENGINE.md)

Al analizar un adjunto desde la interfaz, el avatar mantuvo 29,29 FPS con un visor en Direct3D 11. Esta pasada registró 15,86 s de inferencia, 589,5 MiB de RAM para RemIA y un máximo observado de 3.624 MiB de VRAM global. La lectura literal de errores usa OCR directo, cuyo reconocimiento puede confundir dígitos. Siguen pendientes las verificaciones físicas de voz y el control comparativo de carga de memoria semántica. [Mediciones y límites](VISION_ENGINE.md#validación-de-windows)

La suite completa pasó con **535 aprobadas y 11 omitidas**. Se validaron un monitor y una región con una carta de prueba y se obtuvo OCR de la ventana real de arranque de ARK. Queda medir el rendimiento durante una partida. `main` conserva `7acc8ae`, el documento local y los datos personales.

## Semantic Memory Engine

La rama `codex/semantic-memory-engine` integra la naturalidad conversacional local sobre Natural Voice Engine. La memoria SQLite combina MiniLM multilingüe en CPU, términos completos, entidades, fecha e importancia. El chat conserva el prompt breve y ocho pares de historial. **Ajustes → Sistema → Inspeccionar memoria** permite buscar, editar, restaurar, eliminar y transferir recuerdos en JSON. Las respuestas muestran qué versiones de los recuerdos usaron.

Con el 4B real, el recuperador anterior incluyó la nota pertinente en **2/5** turnos y el nuevo en **5/5**. Los tres turnos neutros quedaron sin recuerdos. Cada turno hizo una llamada a Ollama y un recuerdo añadió **90–94 tokens** de entrada en la pasada controlada. En SQLite con 5.000 notas, la búsqueda registró **99 ms de mediana y 139 ms p95**. El índice persistió al reiniciar.

La regresión completa pasó con **525 aprobadas y 11 omitidas**. En la ventana real con Direct3D 11, Live2D midió **29,13 FPS con un visor** mientras se reconstruía el índice. Siguen pendientes el habla humana, la escucha por altavoz, la realimentación fuerte y la medición del sonido residual de Natural Voice Engine.

`main` conserva los cambios locales. Git protege `DESKTOP_ASSISTANT.md` del avance aunque coincida con la versión registrada. Se verificó una copia externa y la integración se probó en un worktree separado. Los datos personales se excluyeron de las pruebas. [Arquitectura, activación y mediciones](SEMANTIC_MEMORY_ENGINE.md)

## Natural Voice Engine

El dictado usa el VAD por energía existente con un final de turno adaptativo. Con silencio máximo de 1 s, los casos de PCM controlado cerraron en 0,6 s para una frase breve, 0,7 s cuando hubo una pausa interna y 1 s para una frase larga. El tramo previo se limita a cinco bloques en RAM. La atenuación de bloques bajos es opcional y empieza apagada. QML muestra el procesamiento cuando comienza la transcripción.

Con el 4B y Kokoro residentes, seis turnos por versión y las mismas frases y semillas, el primer fragmento pasó de 3,11 a 3,02 s, el primer audio de 3,79 a 3,53 s y el texto completo de 6,35 a 6,48 s. Ambas pasadas quedaron por encima del objetivo de 1,7 s al primer audio. El banco parte del texto y simula la reproducción. Se comprobó la transferencia PCM de entrada y salida de los dispositivos predeterminados. La audición por altavoz, el reconocimiento de habla humana y la interrupción durante el TTS quedan pendientes.

La regresión completa en una copia que combinó el estado local con el parche de voz ejecutó 520 pruebas en 114,4 s, con **509 aprobadas y 11 omitidas**. WebEngine emitió avisos de contexto gráfico durante la suite sin pantalla. La ventana real de prueba registró **29,97 FPS de Live2D** y 32,30 FPS presentados por Qt durante una consulta controlada de tres segundos, con un solo visor activo.

El centro y la mascota ofrecen interrupción del turno y escucha continua opcional con palabra configurable, ventana de conversación e indicador de micrófono. Las confirmaciones sensibles hacen una pausa de captura y mantienen los controles de escritorio. Kokoro modula tono y velocidad, Chatterbox ajusta el parámetro real de exageración y ambos aplican pausas. Live2D sigue el inicio y cierre de cada fragmento de audio.

El banco de fases 1 y 5 con las mismas dos frases y tres semillas dio **3,52 → 3,59 s** al primer audio. En la fase 5, **2,84 s** correspondieron al primer token de Ollama y **0,54 s** a la síntesis del primer fragmento. Se conservó una llamada al 4B por turno. Con audio sintetizado, el VAD cerró en **0,60 s** y faster-whisper precargado tardó **0,42 s** de mediana. Se verificaron la llamada, la continuación y el descarte de frases de fondo con faster-whisper real.

Ollama real devolvió un turno cancelado en **56 ms** tras la orden de parada. La API de reproducción de Windows volvió en **16 ms**. El filtro rechazó eco retardado con PCM simulado. Las pruebas físicas de entrada y salida se hicieron en el equipo, con una señal de altavoz por debajo del umbral de VAD. Quedan pendientes el habla humana, la realimentación fuerte y la medición del sonido residual. Chatterbox sintetizó una frase en CUDA y aplicó los 22 ms de pausa de la pauta.

La regresión final combinada ejecutó **528 pruebas**, con **517 aprobadas y 11 omitidas**. Live2D mantuvo **30,00 FPS** con un visor activo durante la consulta controlada. Se probaron rutinas, confirmación y agenda en QML, además de minimizar, restaurar y cerrar una ventana de prueba en Windows.

El trabajo quedó en `codex/natural-voice-engine` sobre `c58c769`. La prueba en seco de integración detectó que un avance de `main` sobrescribiría `DESKTOP_ASSISTANT.md` sin seguimiento. [Plan, mediciones y estrategia de integración](NATURAL_VOICE_ENGINE.md)

## Asistente de escritorio

**Ajustes → Acciones** reúne los permisos, los alias, las aplicaciones autorizadas, la agenda y las rutinas. El registro ejecuta acciones de Windows a partir de órdenes directas y devuelve el resultado de cada paso. Ollama solo puede solicitar consultas ofrecidas. Los recordatorios, temporizadores y tareas explícitas se guardan en SQLite. El modo no molestar conserva los avisos en el chat y silencia sus interrupciones.

En Windows se comprobó la apertura de Calculadora, la detección de una ventana de prueba en primer plano, su minimización, restauración y cierre normal. El volumen se cambió un punto y se restauró al valor original. Se leyó el estado real de una sesión multimedia. Con SQLite temporal se verificaron el temporizador, la recuperación, la creación y finalización de tareas, la ejecución de una rutina y la denegación de una acción dentro de una cadena. En QML se comprobó la edición de rutinas, la confirmación y un aviso de la agenda. Durante una consulta de tres segundos, Live2D presentó **30,12 FPS** con un solo visor activo.

La regresión final ejecutó 517 pruebas en 116,3 s con Python 3.15.2 y WebEngine. **506 aprobaron y 11 se omitieron**. El entorno de pruebas sin pantalla emitió el aviso de contexto compartido de WebEngine. La comprobación de la ventana real cargó Live2D y conservó su ritmo.

En dos pasadas con Ollama y Kokoro residentes, las medianas fueron **1,01–1,16 s al primer fragmento**, **1,66–1,71 s al primer audio** y **4,93–5,07 s al texto completo**. El punto de restauración dio 0,98 s, 1,74 s y 5,36 s en las mismas frases y semillas. La mediana histórica de 12,27 s al primer fragmento quedó fuera del rango observado. Quedan pendientes la escucha por altavoz, la prueba de manos libres con micrófono y el cambio de pista en un reproductor controlado.

[Arquitectura, órdenes y restauración](DESKTOP_ASSISTANT.md)

## Naturalidad conversacional

La fase 2 adopta un prompt breve sin ejemplos y amplía el historial predeterminado de cuatro a ocho pares. En 224 respuestas de Ollama con cuatro semillas, esa combinación dio el mejor equilibrio observado de continuidad, longitud y latencia. En el guion de validación, las coincidencias de referencias pasaron de 1/6 a 5/6 y la mediana hasta el primer fragmento visible de 3,04 a 1,72 s. Se conservó el muestreo de producción. El filtro de streaming quitó las 12 aperturas con «Hola» o «Hey» al reproducir los casos problemáticos previos. Persisten preguntas de relleno y confusiones puntuales de nombres. La regresión final pasó con 483 pruebas aprobadas y 11 omitidas. [Comparación y transcripciones](NATURALIDAD_CONVERSACIONAL.md)

El modelo local de 4B conserva su muestreo. El prompt usa ejemplos de saludo y agradecimiento cuando corresponden al turno. Los estados de Character Life siguen guiando el avatar. El chat recibe una propuesta de iniciativa si el usuario la acepta explícitamente. Los saludos simples y las palabras comunes dejan de activar recuerdos por coincidencia casual. [Diagnóstico y comparación](NATURALIDAD_CONVERSACIONAL.md)

En 24 mensajes cotidianos con Ollama real, la mediana de entrada pasó de 351,5 a 165,5 tokens. «Hola» pasó de 345 a 179 tokens y dejó de producir la apertura «¿Qué tal que te haya encontrado?». El modelo aún añadió saludos de relleno con frecuencia y falló al interpretar un nombre en la prueba de cinco turnos. El diagnóstico recoge las 29 comparaciones y los controles de muestreo.

La regresión final aislada ejecutó 491 pruebas con Python 3.15 y PySide6. Aprobaron 480 y se omitieron 11.

## Character Life 2.0

La escena, el chat y la mascota comparten conversación, voz y un visor Live2D. El personaje responde a eventos locales y conserva sus intereses en SQLite si se habilita la memoria. Las propuestas requieren activación en **Ajustes → Avatar**. Con la frecuencia más alta se verificó una propuesta tras tres minutos de inactividad, su retirada 15 segundos después y el silencio hasta otro turno.

La suite final desde la raíz, con Python 3.15 y PySide6, ejecutó 489 pruebas en 112,3 s: **478 aprobadas y 11 omitidas**. En una pasada concurrente con el banco gráfico, la prueba de solapamiento de voz tardó 1,707 s frente a un límite de 1,7 s. La repetición aislada pasó con el límite original. WebEngine emitió un aviso de contexto compartido en la suite sin pantalla. La ventana real usó Direct3D 11.

Las nueve variantes presentaron entre 29,84 y 30,28 FPS. La mediana al primer audio con Kokoro residente pasó de 0,874 a 0,734 s en seis turnos de prueba. El modelo local 4B recuperó correctamente el nombre de un proyecto ficticio guardado en SQLite. El punto de restauración completo es `27edd2e`. Las mediciones por variante y los pasos de comprobación con micrófono, altavoz y segundo monitor figuran en el [plan de Character Life](CHARACTER_LIFE_PLAN.md).

## Live2D Performance & Stability

Prueba en Windows con Qt 6.12, Cubism Core 6.0.1 y la GTX 1650 de 4 GiB. Qt Quick informó Direct3D 11 y WebGL 2 informó `ANGLE (NVIDIA GeForce GTX 1650, Direct3D11)`. El visor anterior combinaba un límite de 12 FPS en reposo con un temporizador de JavaScript que, aun configurado a 30 FPS, dejaba intervalos p95 de 47–49 ms. Cada cambio recargaba WebEngine y su runtime. El vestuario recorría los modelos sin miniatura y consultaba cada captura por turnos. [Aceleración de Qt Quick en Windows](https://doc.qt.io/qt-6/windows-graphics.html) · [Aceleración de WebEngine](https://doc.qt.io/qt-6/qtwebengine-features.html#hardware-acceleration)

Se verificaron las rutas, la cabecera MOC3 de versión 1, la textura de 1500 × 1500 y el rig de cada variante. Las nueve cargaron individualmente también en el visor anterior, así que el fallo intermitente comunicado queda sin reproducir con los archivos intactos. El visor nuevo descarta resultados de peticiones antiguas y conserva el contexto entre cambios. Con un MOC3 y un PNG dañados en copias de prueba, identificó los archivos, vació la caché de texturas y cargó una variante válida en el mismo visor. También cargó Hiyori con físicas. Tras provocar la pérdida del contexto WebGL, volver a elegir el modelo abrió una página nueva y recuperó 30 FPS.

| Variante | Primer fotograma antes → después | FPS de Live2D antes → después | Intervalo p95 antes → después |
| --- | ---: | ---: | ---: |
| Clásica, primera carga | 544 → 493 ms | 25,0 → 30,0 | 47,4 → 34,3 ms |
| Niña | 270 → 72 ms | 24,6 → 30,0 | 46,9 → 34,1 ms |
| Verano | 290 → 77 ms | 24,5 → 30,0 | 47,5 → 34,2 ms |
| Pijama | 273 → 86 ms | 24,8 → 30,0 | 48,0 → 34,4 ms |
| Ogro | 293 → 82 ms | 25,0 → 14,6 / 30,2 | 48,1 → 109,5 / 35,6 ms |
| Ogro, variante | 299 → 90 ms | 24,6 → 30,0 | 48,6 → 46,6 ms |
| Inexpresiva | 272 → 101 ms | 25,1 → 29,9 | 47,6 → 47,5 ms |
| San Valentín | 282 → 104 ms | 24,9 → 29,9 | 48,6 → 46,8 ms |
| Navideña | 279 → 89 ms | 25,4 → 30,0 | 47,3 → 46,3 ms |

Ventana transparente de 390 × 520 y límite de 30 FPS en ambas versiones. Se cronometró desde la entrega del plan hasta el primer fotograma y se midieron de 1,6 a 4,5 s por muestra. El segundo valor del ogro corresponde a una repetición independiente tras una caída transitoria. Las cuatro últimas variantes obtuvieron p95 de 34,1–34,6 ms en la repetición. En todas se verificaron transparencia, respuesta labial y fundido expresivo con una envolvente de prueba, junto con los canales de mirada, respiración y parpadeo y el inicio de los movimientos Idle y Tap. El recuento de fotogramas que presentó Qt corroboró el ritmo de Live2D a 30 FPS.

| Rem clásica, objetivo 30 FPS | FPS presentados antes → después | CPU antes → después | RAM antes → después | VRAM global antes → después |
| --- | ---: | ---: | ---: | ---: |
| Sin modelo de Ollama residente | 25,7 → 30,1 | 21 → 33 % | 367 → 375 MiB | 1709 → 1856 MiB |
| 4B residente | 24,9 → 30,0 | 20 → 29 % | 367 → 374 MiB | 3847 → 3833 MiB |
| 4B generando 105 tokens | 25,6 → 30,1 | 43 → 60 % | 408 → 417 MiB | 3832 → 3828 MiB |

CPU como porcentaje de un núcleo lógico. CPU y RAM corresponden al árbol de procesos del banco Qt; la consulta HTTP auxiliar también está incluida durante la generación. VRAM global de NVIDIA, incluidas otras aplicaciones, con 1792 MiB atribuidos al 4B según Ollama. Con el límite de 60, Qt presentó unos 32–35 FPS en pruebas breves. El código anterior enviaba unos 55 fotogramas por segundo desde JavaScript y Qt presentaba unos 33. El bucle gráfico básico de Qt tampoco alcanzó 60 FPS. Se mantiene el backend de Windows y 30 FPS como valor inicial.

En el vestuario real, las nueve miniaturas sin caché tardaron 6,4 s antes y 2,5–2,8 s después. Los cambios consecutivos pasaron de 295–315 ms a 159–288 ms. Activar el modelo en la mascota tardó cerca de 0,5 s en ambas versiones. El registro de nueve modelos devolvió el control en 0–1 ms mientras se revisaban los archivos en segundo plano. La mascota y la galería se alternaron con un único modelo visible.

El adaptador perdía cuatro programas WebGL por cambio de atuendo al reutilizar el contexto. En diez cargas seguidas, la corrección mantuvo cuatro programas compartidos, una textura de avatar activa y cero texturas de avatar al descargarlo. La RAM de trabajo aumentó de 358 a 446 MiB durante esa prueba breve. Para acotar la memoria retenida, la galería renueva su vista al superar 16 cargas en una misma apertura. En la prueba del vestuario, la RAM pasó de 477 MiB con el visor anterior a 417 MiB tras renovarlo. Las muestras cortas dejan pendiente el comportamiento de sesiones de varias horas.

Suite completa con PySide6: **466 aprobadas y 11 omitidas**. Tras ajustar la recuperación del contexto, se repitieron 36 pruebas específicas sin fallos. WebEngine emitió un aviso de contexto compartido en el banco sin pantalla. Las mediciones de la ventana real confirmaron aceleración por hardware. El único cambio en la configuración local fue pasar el límite de 24 a 30 FPS.

## RemIA 1.0 RC1 para Windows

El asistente local detectó Python 3.15.2, Qt 6.12.0, WebEngine, micrófono, Ollama activo y NVIDIA. También detectó los entornos existentes de Kokoro, faster-whisper y el runtime de Live2D. El paquete incluye código e interfaz. Los modelos, datos personales y runtimes Live2D de terceros se mantienen fuera del ZIP.

En una carpeta temporal de Windows se instaló el ZIP y arrancó QML con los recursos existentes. Se creó un acceso directo .lnk real en un Escritorio aislado y se activó y desactivó el acceso de Inicio en una carpeta de prueba. Una segunda generación conservó los datos. Un paquete inválido fue rechazado y la generación anterior se pudo activar. Se restauraron memoria SQLite y perfil, se recuperó un cierre provocado y se exportó un diagnóstico sin los datos ficticios. Se probaron ambas opciones de desinstalación y una reinstalación con datos conservados. El hash de la configuración personal quedó idéntico.

Suite completa con PySide6 disponible: **464 aprobadas**, 11 omitidas y cero fallos. El banco de QML sin pantalla emitió un aviso al crear el contexto compartido de WebEngine. El arranque QML del paquete se comprobó con la configuración aislada.

La candidata sigue sin firma digital. Quedan pendientes una instalación en un Windows limpio sin las dependencias ya instaladas, un ciclo real de cierre e inicio de sesión de Windows y una validación en otros equipos. [Instalación y mantenimiento](RELEASE.md)

## RemIA Performance Engine 1.0

Desde **Ajustes → Sistema → Rendimiento y diagnóstico** o el menú de la mascota se puede cambiar de perfil y consultar medidas reales. El panel toma muestras mientras está abierto. Muestra el tiempo al primer audio, al primer token y a la transcripción, además de CPU, RAM y procesos de RemIA, temperatura y VRAM global de la GTX 1650 y la residencia del modelo local de Ollama. La VRAM global incluye otras aplicaciones. [API de modelos residentes](https://docs.ollama.com/api/ps)

| Perfil | Política |
| --- | --- |
| Equilibrado | Respeta el límite de FPS del avatar y las preferencias de precarga y de residencia de Ollama. Reutiliza Whisper hasta 120 s tras el dictado y libera el proceso de voz tras cinco minutos de reposo. |
| Gaming | Whisper se libera tras cada dictado, Kokoro tras 45 s de reposo y Live2D queda limitado a 12 FPS. Al elegirlo manualmente, Ollama local se libera tras responder. Las sesiones Gaming automáticas conservan su permiso específico de descarga. |
| Bajo consumo | Carga la voz bajo demanda al arrancar, libera Whisper tras cada dictado, mantiene Ollama local 45 s tras responder y libera la voz tras 60 s de reposo. Live2D baja a 8 FPS en espera y se suspende tras 30 s. Un turno o un clic en el retrato lo reactiva. |

Se corrigió el descarte de la primera frase mientras arrancaba Kokoro, el crecimiento del historial interno del modelo y rutas de cierre que podían dejar WAV temporales o mensajes de trabajadores anteriores. La ventana sigue conservando el historial visible. La salida permanece habilitada al liberar el worker y vuelve a cargarlo cuando hace falta.

| Windows, prueba comparable | Antes | Después |
| --- | ---: | ---: |
| Primera frase enviada mientras arrancaba Kokoro | Descartada | 7,17 s hasta reproducción simulada |
| Primer audio con Kokoro residente, mediana de seis turnos con texto fijo | 0,794 s | 0,740 s |
| Faster-whisper, mediana de tres dictados consecutivos después del primero | 1,286 s | 0,430 s |
| Hiyori visible en reposo, CPU de un núcleo lógico | 30,30 % | 18,42 % |
| Hiyori visible en reposo, RAM de RemIA y WebEngine | 415 MiB | 410 MiB |

En Bajo consumo, con el lienzo suspendido, se observaron 1,83 % de un núcleo lógico y 253 MiB. Tras cinco ciclos Hiyori ↔ retrato, la RAM al volver al retrato pasó de 249 a 252 MiB y cada ciclo volvió a un proceso. En la versión anterior pasó de 248 a 252 MiB. La VRAM global mediana con Hiyori visible fue de 828 MiB en ambas ejecuciones. La prueba corta muestra estabilización, no permite descartar fugas en sesiones de muchas horas. Los dictados usaron el mismo WAV a 16 kHz y las mediciones de Kokoro no incluyeron Ollama ni latencia del altavoz.

La prueba de **12 turnos con Ollama y Kokoro reales** completó los 24 mensajes con tres procesos de RemIA y su voz en los cuatro puntos de muestreo. La RAM osciló entre 1344 y 1364 MiB y la VRAM global entre 3319 y 3439 MiB. La GPU llegó a 54,9 °C en esos puntos, por debajo del límite de parada de 75 °C. Suite completa con PySide6: 459 aprobadas, 11 omitidas y cero fallos. Tras los últimos ajustes se repitieron 83 pruebas específicas, con una omitida.

## RemIA Wardrobe 1.0

**Vestuario** tiene acceso desde la barra lateral y el menú de la mascota. Importa varias carpetas, muestra miniaturas renderizadas de los modelos autorizados y permite previsualizar, renombrar, retirar y guardar el avatar elegido sin reiniciar. Los cambios por modo y horario son opcionales y empiezan desactivados. Hiyori sigue disponible. Se retiró la ilustración estática. [Uso y ajustes](LIVE2D.md#vestuario)

Se validaron individualmente las nueve carpetas de `REM MODELOS` en Windows. Cada una contiene un manifiesto Cubism 3, un MOC3 y una textura de 1500 × 1500. Todas renderizaron y produjeron una miniatura temporal en memoria. Se verificaron la salida labial ante la envolvente de prueba, la respuesta expresiva y la presencia de canales de mirada, parpadeo y respiración. Los grupos de reposo y clic se vincularon a clips presentes en los archivos. Los nueve paquetes carecen de físicas y de `.exp3.json`. Expression Engine usa los canales del rig, incluidos los identificadores alternativos de boca y cejas de la variante infantil.

| Variante | Animaciones declaradas |
| --- | ---: |
| `ac_base_rem01` | 96 |
| `ac_base_rem_childhood01` | 40 |
| `ac_base_rem_mizugi01` | 79 |
| `ac_base_rem_nemaki01` | 65 |
| `ac_base_rem_ogre01` | 65 |
| `ac_base_rem_ogre_normal01` | 55 |
| `ac_base_rem_pokerface01` | 62 |
| `ac_base_rem_valentine01` | 67 |
| `ac_base_rem_xmas01` | 79 |

`ac_base_rem01` muestra el atuendo clásico de doncella. Las carpetas carecen de licencia, créditos y documentación de procedencia. Las referencias oficiales identifican la franquicia y un juego oficial, pero dejan el origen y el permiso de este lote sin acreditar. Los nueve modelos se pueden usar localmente. La procedencia y la licencia son informativas. Se guardó la clásica como selección inicial. El instalador excluye los modelos Live2D de terceros. [KADOKAWA Animation](https://kadokawa-animation.jp/lineup/re-zero-anime) · [SEGA](https://www.sega.jp/game/detail/re-zero-rezelos/)

Se verificaron en Windows la miniatura real de Hiyori, la selección guardada y la restauración después de un cambio por modo. Se revisaron las capturas de la galería a 920 × 660 y 680 × 490. Suite con PySide6: **456 aprobadas**, 11 omitidas y cero fallos.

## RemIA Expression Engine 1.0

**Ajustes → Voz → Expresividad de las respuestas** permite apagar el motor y ajustar por separado la intensidad, el tono, la velocidad y las pausas. Las reglas clasifican las frases en alegría, curiosidad, sorpresa, preocupación, concentración, diversión o neutralidad. En temas serios se omiten los gestos felinos. Concentración y Gaming limitan la intensidad y conservan la suspensión del lienzo cuando corresponde. Las pautas describen cómo presentar el texto. La voz de terminal conserva sus ajustes habituales. [Compatibilidad con modelos](LIVE2D.md#expression-engine)

Kokoro mantiene **+4 semitonos y 1,1×** como valores base. Con la intensidad inicial del 55 %, las pausas adicionales de las pautas activas son de 19 a 74 ms. El audio y el avatar reciben la misma pauta al empezar cada frase. Se generaron **14 WAV mono a 24 kHz** con Kokoro, en pares base y expresivo para las siete pautas, sin consultas adicionales a Ollama. Están en `.venv/expresion_validacion/muestras/`.

En Windows, Hiyori renderizó las siete pautas y se comprobó la sincronía de boca con la envolvente real en **516 fotogramas**, además del parpadeo y los fundidos. Una copia local de Hiyori con un `.exp3.json` de prueba aplicó los parámetros del archivo y reservó la apertura de boca al audio. Queda valorar la naturalidad por escucha. Suite completa con PySide6: **452 aprobadas**, 11 omitidas y cero fallos.

## RemIA Gaming Companion 1.0

En **Ajustes → Gaming**, añade el nombre del juego y el nombre exacto de su ejecutable, visible en **Administrador de tareas → Detalles**. Activa la detección y configura el atajo. El valor inicial es **Ctrl+Alt+F9**. La sesión empieza al enfocar una ventana de un ejecutable configurado, sigue al cambiar de aplicación y termina al cerrarlo o al enfocar otro juego configurado. RemIA consulta nombres y PID cada 2,5 s. El atajo inicia una escucha al pulsarlo con el juego en primer plano y conserva el foco. [Tool Help de Windows](https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot) · [RegisterHotKey](https://learn.microsoft.com/en-us/windows/desktop/api/winuser/nf-winuser-registerhotkey)

- **Memoria.** Cada perfil puede activar su propia base SQLite local. Las órdenes explícitas de recuerdos usan esa base y el historial corto termina con la sesión. Quitar un perfil conserva sus recuerdos. Fuera del modo Gaming se vuelven a usar la memoria y el modo de mascota anteriores.
- **Rendimiento.** Prueba «Rendimiento del equipo» o «Temperaturas del equipo». Usa Tools 1.0 y muestra carga de CPU y GPU, RAM, VRAM, disco y sensores disponibles. Son datos del equipo. El perfil permite limitar Live2D a 12 FPS o suspenderlo y liberar su vista. La liberación opcional del modelo local de Ollama ocurre al estar en reposo y después de cada respuesta. Volver a hablar con el modelo implica volver a cargarlo. [Ciclo de vida de modelos de Ollama](https://docs.ollama.com/faq#how-do-i-keep-a-model-loaded-in-memory-or-make-it-unload-immediately)
- **Visión.** «Lee la ventana activa» requiere permiso de ventana en Visión y en el perfil del juego. Usa OCR puntual de la ventana autorizada, con cuenta atrás visible y verificación del foco. En Gaming se limita a avisos técnicos y ajustes visibles. Las órdenes de herramientas se limitan a consultas locales durante la sesión. La detección no lee memoria de procesos ni automatiza entradas de juego.

Validación en Windows con una ventana sintética. Se comprobó la detección, el fin de sesión y la restauración del modo anterior, la entrega de `WM_HOTKEY` a RemIA, la transcripción simulada sin perder el foco, una consulta real de rendimiento, el OCR y el rechazo de un destino distinto. La descarga del 4B se verificó en la API local: **1792 MiB de VRAM atribuidos al modelo** y **0,55 s** hasta que dejó de aparecer como residente. La precarga de esa muestra tardó 8,42 s.

| Live2D Hiyori, cinco muestras por modo | CPU, % de un núcleo lógico | RAM, RemIA y WebEngine | VRAM global |
| --- | ---: | ---: | ---: |
| Normal a 24 FPS | 20,27 % | 448 MiB | 668–748 MiB |
| Gaming, límite de 12 FPS | 15,76 % | 455 MiB | 664–665 MiB |
| Gaming suspendido | 1,60 % | 247 MiB | 664–683 MiB |

Las muestras se tomaron con una GTX 1650 de 4 GiB y Ollama en reposo. La VRAM global incluye otras aplicaciones y la prueba no mide FPS del juego. Quedan por comprobar una pulsación física, el micrófono y el comportamiento con juegos y anticheat reales, incluida la captura en pantalla completa exclusiva.

Suite con PySide6: 445 aprobadas, 11 omitidas y cero fallos. Tras el ajuste visual final se repitieron 31 pruebas específicas sin fallos.

## RemIA Tools 1.0

El chat y la transcripción de voz comparten el registro de herramientas. **Ajustes → Acciones** y el menú de la mascota dan acceso a permisos revocables por herramienta, carpetas autorizadas e historial local. Cada cambio pide confirmación con el destino visible. **No**, **Esc** y **Detener** cancelan una acción pendiente. Una acción ya enviada a Windows conserva su efecto. En consola, **Ctrl+C** cancela el turno y `/acciones` muestra el historial.

| Prueba desde chat o voz | Herramienta |
| --- | --- |
| «Abre Calculadora» | Abre una aplicación conocida. Windows limita los lanzadores a ejecutables locales del catálogo, aplicaciones integradas y paquetes admitidos. |
| «Busca el archivo presupuesto en documentos» | Busca por nombre en carpetas autorizadas. Una lista vacía impide la búsqueda en Windows. |
| «Información del sistema» | CPU, GPU, RAM, almacenamiento y sensores disponibles. |
| «Volumen actual» o «Pon el volumen al 35 por ciento» | Consulta o cambia el volumen maestro. También admite silencio y reactivación. |
| «Alterna la reproducción» o «Siguiente pista» | Envía la tecla multimedia al reproductor de Windows. Su estado final queda sin verificar. |
| «Muestra las ventanas abiertas» o «Minimiza la ventana Calculadora» | Enumera aplicaciones con ventanas y cambia una ventana identificada de forma única. También admite maximizar y restaurar. |
| «Abre https://example.org» | Abre HTTP/HTTPS en el navegador predeterminado. |

La búsqueda inspecciona nombres y metadatos, omite enlaces, puntos de reanálisis y nombres típicos de credenciales. Las herramientas no aceptan terminal, argumentos de ejecución libres, borrado ni elevación. Las nuevas entradas del historial registran hora, herramienta y estado, sin URL completas, rutas, títulos, argumentos ni respuestas. La captura de escritorio sigue en su ruta aislada. Las consultas locales de herramientas se responden en chat y Kokoro sin reenviar sus resultados al modelo. Las órdenes directas funcionan sin Ollama. Para peticiones indirectas, el 4B elige del registro y las confirmaciones siguen a cargo de RemIA.

En Windows se comprobó la apertura de Calculadora, búsqueda temporal, inventario, consulta y escritura idempotente de Core Audio, y los tres cambios de ventana sobre una ventana de prueba. QML mostró y canceló una apertura de URL y, con una transcripción sintética, contestó una consulta de volumen en chat y Kokoro con envolvente de audio. El 4B acertó las cuatro peticiones indirectas de la muestra. Una orden directa usó cero tokens y una pregunta conceptual no activó herramientas. Se midieron 1,95 s para el inventario y 4096 MiB de VRAM en la GTX 1650 con lectura de temperatura. La CPU quedó sin lectura térmica directa en este equipo. La apertura efectiva de URL y el envío multimedia se cubren con pruebas simuladas para evitar alterar el navegador o la reproducción del usuario.

Suite completa con PySide6 disponible: 440 aprobadas, 11 omitidas y cero fallos.

## Visión del escritorio

El chat y la transcripción de voz aceptan peticiones explícitas de ventana o monitor en Windows. **Ajustes → Visión** contiene permisos independientes y un permiso adicional de imagen, todos desactivados inicialmente. Un indicador permite cambiar de ventana y cancelar. El turno usa OCR y metadatos en memoria, aislados de herramientas y recuerdos. [Uso y privacidad](VISION.md)

El modelo local `huihui_ai/qwen3.5-abliterated:4b` anunció `vision` y reconoció una imagen azul sintética. En Windows, dos turnos completos en una copia temporal extrajeron el código correcto de una ventana y de un monitor cubierto por una ventana sintética. El primero usó chat y OCR. El segundo entró por la ruta de transcripción de voz de prueba y añadió la imagen. El indicador fue visible y los turnos quedaron fuera del historial del modelo. La suite terminó con 431 pruebas aprobadas y 11 omitidas.

| Captura | Tiempo del proceso, sin cuenta atrás ni Ollama | CPU del trabajador | Pico RAM del trabajador |
| --- | ---: | ---: | ---: |
| Ventana 776 × 449, OCR | 4,32 s | 0,58 s | 113 MiB |
| Monitor 2560 × 1440, OCR y JPEG | 3,45 s | 0,67 s | 218 MiB |

Son muestras únicas con OCR es-ES. La VRAM global de la GTX 1650 fue de 3594 MiB antes y 3618 MiB después de los turnos. Esas dos lecturas incluyen las demás aplicaciones.

## Mascota de escritorio 2.0

La política local separa los intervalos de paseo de los gestos espontáneos. Las reacciones al cursor y al cambio de ventana comparten un tiempo de espera. Los turnos, el arrastre y los menús tienen prioridad. Los modos Concentración y Gaming desactivan la autonomía y Gaming limita el render a 12 FPS y pausa la mascota a pantalla completa. Los bocadillos siguen el texto o la frase que se está reproduciendo.

En Windows se comprobó con Hiyori el movimiento de la ventana, la animación `Tap`, los perfiles y el guardado desde QML y el menú. Se usaron cambios de ventana, reloj y eventos de voz controlados para comprobar cadencias y bocadillos. La prueba registró cero llamadas a Ollama. La suite terminó con 427 pruebas aprobadas y 11 omitidas. [Controles y frecuencias](LIVE2D.md#comportamiento-autónomo)

## Mascota de escritorio en Windows

RemIA abre una ventana transparente independiente con bandeja, arrastre, escala, navegación al centro QML, voz y bocadillos. El modo clic atravesable se revierte desde la bandeja. Hay un único lienzo Live2D y se descarga al ocultar la mascota, incluido el modo de pantalla completa. Win32 aporta geometría de ventanas cuando se busca o sigue un apoyo. Las consultas del escritorio se mantienen separadas de los servicios de chat y voz. [Uso y opciones](LIVE2D.md#mascota-de-escritorio-en-windows)

Se verificaron en Windows la transparencia, el menú y los estilos nativos de clic atravesable, el movimiento, el cambio de tamaño, la pausa con una ventana de prueba a pantalla completa y el seguimiento de su borde al moverla. Kokoro reprodujo dos frases y se midió la sincronización en 80 fotogramas. Se usó un monitor físico de 2560 × 1440. Las pruebas de geometría cubren además un monitor a la izquierda y coordenadas al 150 %.

Medición breve en reposo en Windows con GTX 1650 de 4 GiB. La CPU equivale a un núcleo lógico y la RAM suma el conjunto de trabajo de Python y sus procesos descendientes, incluidos los de WebEngine. La GPU muestra el equipo completo.

| Modo | CPU | RAM | VRAM total | Uso GPU total |
| --- | ---: | ---: | ---: | ---: |
| Visible, límite 24 FPS | 21,6 % | 469 MiB | 1680–1748 MiB | 4–37 % |
| Bajo consumo, límite 12 FPS | 20,7 % | 491 MiB | 1744–1745 MiB | 7–29 % |
| Oculta | 0,8 % | 273 MiB | 1674–1797 MiB | 23–42 % |

Se midieron 21,3 FPS en modo normal y 12,1 en bajo consumo. También se comprobó que el clic inicia la animación `Tap` y que el cursor mueve el controlador de mirada del rig. La reducción clara de CPU y RAM se observó al ocultarla. La diferencia entre los modos visibles requiere una medición más larga y los contadores globales de GPU incluyen otras aplicaciones. La suite terminó con 420 pruebas aprobadas y 11 omitidas.

## Hiyori Momose en Live2D

Hiyori Momose FREE quedó seleccionada a 24 FPS con el SDK Web 5 r.5 aportado por el usuario. El Core 6.0.1 cambió la API de orden de capas y la integración usa su método actual cuando está disponible. Los componentes y el modelo quedan en `.venv/live2d_local/`. [Configuración y licencias](LIVE2D.md)

En una copia temporal se verificaron WebGL, el parpadeo, la respiración y las salidas del cálculo físico. Para este modelo se comprobaron los gestos paramétricos de RemIA. Kokoro sintetizó dos frases y el reproductor de Windows completó ambas. En 142 fotogramas de habla, el valor de boca de Cubism siguió la envolvente escalada. Se comprobó el retorno al retrato estático. La suite completa terminó con 417 pruebas aprobadas y 11 omitidas.

## Infraestructura Live2D

La vista opcional integra Qt WebEngine y Cubism en la tarjeta QML. Ajustes permite elegir un modelo y el runtime locales, limitar la frecuencia de renderizado y volver al retrato. La vista recibe los estados existentes y la envolvente RMS de reproducción. La configuración, los requisitos y la revisión de licencia están en [LIVE2D.md](LIVE2D.md).

En Windows se verificó el lienzo WebGL, la carga desde disco, el cambio de modelo y el retorno al retrato con un adaptador de prueba. La envolvente de un WAV de Kokoro existente llegó al parámetro de boca de ese adaptador. Las pruebas de regresión terminaron con 104 aprobadas y una omitida. Queda pendiente validar la deformación, el parpadeo y las expresiones con Cubism Core y un modelo autorizado.

## Marca basada en el avatar

La barra lateral, el miniavatar del chat y el icono de ventana comparten un dibujo vectorial del rostro de RemIA, con las orejas, el flequillo plateado y el broche rosa del retrato. La bienvenida conserva el encuadre cuadrado de la ilustración y la tarjeta durante el chat usa un encuadre más bajo. El fundido inferior une el retrato con el nombre, el estado y la onda de voz.

Se revisaron las capturas de bienvenida y chat en Windows, con atención a 900 × 600 y 1120 × 680, además de la ventana mínima de 680 × 490. Las capturas y la muestra del icono a 16, 24, 34 y 48 píxeles están en `.venv/capturas_remia_marca/`. Los estados de voz se comprobaron con eventos simulados. Las pruebas de interfaz, voz y consola terminaron con 78 aprobadas y una omitida.

## Interfaz de escritorio con Qt Quick

La nueva interfaz arranca con `iniciar_rem_grafica.bat` o `py -3.15 -m rem.grafica`. La navegación lateral separa el chat del panel de ajustes. La bienvenida parte de un historial vacío y reutiliza el retrato en los estados de voz. El chat conserva los saltos de línea y el Markdown de las respuestas, ajusta las burbujas a su contenido y mantiene visible el último turno al redimensionar si el historial está al final. La terminal sigue usando la salida de texto habitual.

Se revisaron capturas nativas de Windows con Direct3D 11, desde 680 × 490 hasta 1920 × 1000, en `.venv/capturas_remia_qml/`. El flujo gráfico de envío, streaming y Markdown se comprobó con Ollama simulado y configuración temporal. Los estados de voz se probaron con eventos de audio simulados. La suite completa terminó con 413 pruebas aprobadas y 11 omitidas.

## Identidad visual de Remia

La ventana usa mensajes diferenciados para la persona y Remia, con texto literal y actualización de la respuesta en streaming. El panel de presencia incorpora una ilustración original estática de Remia y mantiene el indicador de audio basado en la envolvente RMS real. Los estados usan acentos y etiquetas diferenciados; manos libres es un control con estado visible y los ajustes de voz y sistema permanecen separados. Se conservan los servicios y la CLI.

Se revisaron capturas de Windows a 1280 × 800, 900 × 600 y 840 × 580, además de las vistas de ajustes y habla, en `.venv/capturas_remia_v3/`; las capturas anteriores siguen en `.venv/capturas_remia/`. El estado de habla de la captura usa la envolvente de un WAV existente. Un turno real contra Ollama confirmó dos mensajes y streaming en la nueva conversación, sin guardar sesión. Las pruebas pertinentes de interfaz, voz y consola pasaron: 37 ejecutadas, una omitida. No se ha probado físicamente el micrófono o el altavoz durante este rediseño.

## Rediseño visual de la interfaz

La interfaz PySide6 usa una composición asimétrica azul marino y hielo, con el panel de presencia y los ajustes divididos en secciones de voz y sistema. El panel reservado para el avatar incluye estados de escucha, pensamiento y habla. El indicador de voz reproduce la envolvente RMS y los tiempos del evento real de reproducción; su temporizador solo funciona mientras hay datos de audio. Los servicios y controles existentes se mantienen.

Se capturó la ventana con la plataforma Windows a 1280 × 800, 900 × 600 y 840 × 580 en `.venv/capturas_remia/`. Se corrigió un solapamiento del panel de presencia en tamaños compactos; también se capturaron la pestaña de sistema y un estado de habla usando la envolvente de un WAV existente. Las pruebas específicas de interfaz, voz y consola pasaron: 36 ejecutadas, una omitida. La comprobación del indicador usa datos reales de envolvente, aunque no se ha probado con reproducción física en altavoces en esta revisión.

## Primera interfaz gráfica

La interfaz PySide6 se inicia con `iniciar_rem_grafica.bat` o `py -3.15 -m rem.grafica`. Se instaló PySide6-Essentials 6.12.0 para Python 3.15; el extra `interfaz` de `pyproject.toml` declara la dependencia. La CLI y sus datos se conservan.

La ventana ofrece chat en streaming, entrada escrita, captura de una frase, manos libres, cancelación, estado de Ollama y de voz, y un espacio reservado para el futuro avatar. Los ajustes permiten activar voz, elegir Kokoro o Chatterbox, cambiar pitch y velocidad, seleccionar micrófono y activar o cerrar la memoria. Los turnos, la captura y la comprobación de conexión se ejecutan fuera del hilo gráfico. Las acciones que requieren confirmación presentan un diálogo; la escucha espera a que termine la reproducción para evitar realimentación. Las preferencias guardadas usan la configuración existente.

Se comprobó el arranque de Qt en modo `offscreen`, el reparto del espacio, el flujo de texto y un turno real contra Ollama sin guardar la sesión ni activar la voz. Las pruebas gráficas usan servicios simulados y no abren ni modifican la memoria personal. No se ha comprobado físicamente el micrófono, el altavoz ni la presentación en un monitor real; el panel de avatar es un marcador, no un avatar animado.

La suite completa pasó con 418 pruebas, 11 omitidas y cero fallos en 104,319 s.

## Modo manos libres

`/manoslibres on` activa la escucha automática entre turnos; `/manoslibres off` la desactiva desde la consola. Durante la escucha, el procesamiento o la espera de reproducción, Ctrl+C cancela y vuelve al modo manual; durante una respuesta cancela también el turno. El modo está desactivado al arrancar. Reutiliza el detector de voz y silencio, el streaming de Cerebro y la cola ordenada de Kokoro; espera a que termine la reproducción antes de volver a escuchar. Se muestran indicadores de escucha, procesamiento y reproducción. Requiere un reconocedor que acepte PCM en memoria, para no crear grabaciones en disco.

Las opciones `ollama.precargar` y `salida.precargar` controlan la carga al arrancar; ambas conservan el comportamiento anterior por defecto. Si se desactiva la precarga de voz, manos libres activa la salida al iniciarse. No se han cambiado el modo manual, la normalización, el pitch ni la velocidad.

Una medición con el audio de prueba anterior y reproducción simulada dio 2,85 s de captura simulada, 1,39 s de transcripción, 7,63 s hasta el primer audio y 20,67 s hasta terminar; Ollama y Kokoro estaban precargados. La medición reutilizó los componentes reales de reconocimiento, Cerebro y síntesis, no el micrófono ni el altavoz físicos. Es una sola muestra y no sustituye una prueba hablada de manos libres.

La suite completa pasó con 414 pruebas, 11 omitidas y cero fallos en 103,926 s. Las pruebas cubren activación y retorno al modo manual, requisito de reconocimiento en memoria y precargas desactivadas.

## Normalización de texto para Kokoro

El trabajador recibe y devuelve UTF-8 explícitamente: el Python 3.11 de Windows podía interpretar con otra codificación las tildes y los símbolos enviados por la consola. Además, el normalizador exclusivo de Kokoro elimina acciones, emojis, emoticonos, marcas Markdown y URL; convierte números, decimales, euros, dólares y porcentajes a palabras en español con `num2words`. Conserva letras acentuadas y signos de entonación. El texto visible, la personalidad y la memoria no se modifican; los ajustes locales siguen en pitch +4 y velocidad 1,1.

Las muestras `datos/kokoro_normalizacion_final_1.wav` y `datos/kokoro_normalizacion_final_2.wav` se generaron con el trabajador real. La inspección de fonemas confirmó, entre otros, «doce euros con cincuenta céntimos» y «cincuenta por ciento», sin verbalizar los símbolos de esas frases. Las pruebas específicas también verifican la preservación del texto mostrado. No se ha evaluado auditivamente la naturalidad de las muestras.

Faster-whisper transcribió la segunda muestra como «El precio es 12 euros con 50 centimos y el descuento es 50 por ciento, visita». Esta comprobación automática es orientativa y no sustituye la escucha.

La suite completa pasó: 411 pruebas, 11 omitidas y cero fallos en 103,683 s.

## Conversación con micrófono y faster-whisper

Kokoro es el proveedor TTS predeterminado, con pitch +4 y velocidad 1,1. En la configuración local la salida está activada; Chatterbox y sus referencias permanecen disponibles mediante `salida.proveedor = "chatterbox"`. La entrada usa por defecto faster-whisper 1.2.1, modelo multilingüe `Systran/faster-whisper-base`, CPU e INT8, con idioma `es` y cuatro hilos. El modelo autorizado se descargó en `.venv/stt-modelo/base`; el entorno Python 3.11 está en `.venv/stt`. Para la consola Python 3.15 se instaló `sounddevice` 0.5.6 en el perfil de usuario.

`/micro on` habilita la entrada y permite pulsar Enter vacío para hablar; `/micro off` la desactiva, incluido `/hablar`. `/hablar` o `/h` escucha una frase cuando el micrófono está habilitado; `/micros` enumera dispositivos y `/micro N` o `/micro nombre` selecciona uno. `/voz on|off` conserva el control anterior del modo de pulsar Enter. La escritura sigue disponible. Si Rem está hablando, se rechaza el intento de escuchar hasta que termine o se use `/silencio`. La detección de voz y silencio existente delimita la frase.

El audio capturado para faster-whisper se mantiene en memoria y se envía por stdin a un proceso local; no se crea ningún archivo de grabación. El modelo se carga en cada transcripción y se cierra al terminar. La opción antigua `voz.stt_proveedor = "whisper.cpp"` sigue disponible; ese adaptador antiguo usa un WAV temporal y lo elimina al terminar. La transcripción puede aparecer en el registro de sesión, que es independiente del audio.

Con el audio de prueba existente «Hola, soy Rem. Me alegra estar aquí contigo.» se obtuvo «Hola, soy Rem, me alegra estar aquí contigo.» en una prueba aislada de 1,36 s. En el ciclo integrado, con captura y reproducción simuladas y Ollama/Kokoro precargados: captura simulada 2,85 s, transcripción 1,71 s, generación de texto 4,52 s, primer audio listo a los 8,93 s desde el inicio y fin de reproducción simulada a los 20,79 s. La precarga separada tardó 9,00 s para Ollama y 13,56 s para Kokoro. Se usaron Cerebro, Ollama, faster-whisper y Kokoro reales; no se midieron la captura física ni el altavoz, por decisión del usuario de usar audio de prueba. Las cifras son de una sola ejecución y la generación de texto y voz se solapan.

Sounddevice enumeró varios dispositivos, incluido un micrófono Fifine; no se abrió ni se grabó el micrófono físico durante esta comprobación. La selección y el bloqueo de realimentación se verifican mediante pruebas; aún queda una prueba hablada real para valorar reconocimiento, sensibilidad y dispositivos concretos.

Una copia temporal de la consola arrancó y detectó la entrada como lista sin tocar el registro personal. La cancelación de un reconocimiento real terminó en 0,38 s y no dejó procesos de `trabajador_faster.py`. La suite completa pasó con **409 pruebas, 11 omitidas y cero fallos** en 103,326 s.

## Pitch y velocidad de Kokoro

Kokoro admite en `datos/config.json` → `salida` los ajustes independientes `kokoro_pitch` (semitonos de -12 a 12) y `kokoro_velocidad` (de 0,5 a 2; 1 es normal). La configuración local propone +2 y velocidad 1; el valor predeterminado del programa es 0, que evita todo posprocesamiento. El proveedor seleccionado sigue siendo Chatterbox. Se puede cambiar a Kokoro con `salida.proveedor`, sin modificar sus parámetros ni las referencias de Chatterbox.

El pitch usa en CPU [Rubber Band 4.0](https://breakfastquay.com/rubberband/), ejecutable GPL instalado en `.venv/rubberband`, con el motor R3 y preservación de formantes. `salida.kokoro_rubberband` indica su ruta; si el pitch es distinto de cero y no está disponible, el trabajador informa del error. Esta técnica intenta conservar el timbre, pero no garantiza ausencia de artefactos y requiere valoración auditiva.

Las muestras `datos/kokoro_pitch_0.wav` a `datos/kokoro_pitch_5.wav` proceden de una única generación original: «Hola, soy Rem. Me alegra estar aquí contigo.». El WAV original `datos/kokoro_ef_dora_1.wav` sigue intacto. Las seis versiones tienen 68400 muestras a 24 kHz (2,85 s); ninguna alcanzó el límite digital. El procesamiento por separado tardó entre 0,102 y 0,296 s por versión +1 a +5, incluida la puesta en marcha del ejecutable. Una prueba real a través de `MotorChatterbox` produjo 3,30 s a +0 y a +2 con velocidad 1; a +2 y velocidad 1,2 produjo 2,825 s. Los tiempos de generación respectivos fueron 1,085, 1,107 y 1,066 s; son muestras únicas y no aíslan por sí solas el coste del pitch.

Las pruebas específicas pasaron: 47 ejecutadas, una omitida; la suite completa pasó con 403 pruebas y 11 omitidas en 102,599 s. Cubren paso independiente de parámetros, validación, recuperación, duración y conservación del original si falla el procesador. Con una señal sintética de 220 Hz, +2 produjo un pico de 247 Hz (esperado 246,94 Hz) y conservó 24000 muestras. No se ha evaluado auditivamente la naturalidad ni el efecto de los distintos ajustes.

## Kokoro como alternativa TTS

Se instaló Kokoro 0.9.4 y PyTorch 2.8.0+cpu en `.venv/kokoro`, separado de Chatterbox. Se descargaron los pesos de [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), su configuración y la voz española femenina [`ef_dora`](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md); español usa eSpeak. `misaki` utiliza `espeakng-loader`, incluido en ese entorno. También se extrajo el paquete oficial de eSpeak en `.venv/espeak`; el proceso integrado funcionó sin configurarlo. Las pruebas de síntesis usaron los pesos en caché y `HF_HUB_OFFLINE=1`.

Para elegir motor, edita `datos/config.json` → `salida.proveedor`: `chatterbox` (valor conservado) o `kokoro`, y reinicia RemIA. La ruta `salida.python_kokoro` apunta al intérprete del entorno independiente; `/tts` muestra el proveedor y `/habla on` activa la salida. Kokoro se ejecuta en CPU con cuatro hilos como máximo y la voz `ef_dora`; no usa la referencia ni los parámetros propios de Chatterbox, que se conservan para volver a él. La selección no cambia automáticamente la preferencia del usuario.

Se compararon dos frases con la salida mono a 24 kHz, sin descargar durante la inferencia. Chatterbox usó CUDA y el fragmento 01; Kokoro usó CPU. Los tiempos son muestras únicas y no equivalen a una evaluación estadística; hubo descargas de instalación durante la prueba de Chatterbox.

| Medida | Chatterbox | Kokoro |
|---|---:|---:|
| Carga inicial | 32,07 s | 17,61 s |
| «Hola, soy Rem. Me alegra estar aquí contigo.»: primera / repetición | 58,60 / 52,80 s | 1,06 / 1,01 s |
| «Hoy hace buen tiempo. ¿Te apetece que hagamos algo divertido?» | 67,13 s | 1,33 s |
| RAM del proceso observada | al menos 4342 MiB | pico 1228 MiB |

La RAM es el conjunto de trabajo máximo observado por Windows para cada proceso real, no incluye toda la memoria de GPU ni otros procesos. En Chatterbox se observó el pico durante las dos primeras frases, no hasta el cierre. La duración de las muestras difiere entre voces. Las pruebas verificaron WAV válidos y valores finitos, no la calidad percibida: escucha y compara `datos/kokoro_ef_dora_1.wav` con `datos/chatterbox_comparativa_1.wav`, y `datos/kokoro_ef_dora_3.wav` con `datos/chatterbox_comparativa_3.wav`. La aceptación de la voz queda a criterio del usuario.

Kokoro también se probó con el protocolo real de `MotorChatterbox`, configuración temporal y dos frases: cargó en CPU y produjo WAV. La implementación conserva el trabajador y las referencias de Chatterbox, y añade pruebas del protocolo, selección y errores. La suite completa terminó con **401 pruebas, 11 omitidas y cero fallos** en 102,475 s.

## Optimización de latencia TTS

El trabajador conserva el modelo durante la sesión y ahora reutiliza los condicionantes de voz mientras el archivo de referencia no cambie. Vuelve a prepararlos si cambian sus metadatos y descarta la caché tras un error. Chatterbox actualiza la exageración al generar, también con los condicionantes reutilizados. Una copia del trabajador anterior y la configuración previa están en `.venv/tts_respaldo/`; al restaurar la configuración conviene recuperar solo el apartado `salida` para no sobrescribir otros ajustes posteriores.

Se comparó la frase «Hola, soy Rem. Me alegra estar aquí contigo.» con el fragmento 01, parámetros 0,5/0,8/0,5, semilla de PyTorch 1234, CUDA y sin descargas. En un mismo proceso sin Ollama, las dos generaciones originales tardaron **57,88 y 58,34 s**; las dos con referencia reutilizada, **55,03 y 54,56 s**. La segunda preparación original de la referencia tardó 1,45 s y la primera 5,30 s. Las cuatro muestras duraron 3,72 s y, en esta comparación, la correlación de las formas de onda cuantizadas entre la segunda muestra original y las reutilizadas fue prácticamente 1; esto no sustituye una escucha. El ahorro observado es modesto y las mediciones son pocas.

Con el 4B residente se repitió la frase y semilla en un mismo proceso: **66,65 s** con la preparación inicial de referencia (6,54 s) y **58,02 s** reutilizándola. Son una muestra por condición, por lo que incluyen diferencias de calentamiento y carga. El trabajador completo modificado generó dos WAV reales sin Ollama, en 70,04 y 59,91 s; sin fijar semilla, los audios duraron 4,20 y 3,80 s y esos tiempos no son comparables directamente entre sí.

La inferencia mixta FP16 completa falló dos veces con audio no finito. La mezcla FP16 limitada a T3 produjo dos WAV finitos de 3,72 s, pero tardó **57,42 y 56,40 s**, frente a 55,03 y 54,56 s con FP32 y caché. El máximo de memoria asignada por PyTorch fue aproximadamente 4465–4503 MiB frente a 3558 MiB; son asignaciones del proceso, no VRAM física medida. Se conserva FP32. El modelo ya emplea caché de atención; el muestreo autoregresivo es el coste dominante. No se redujo el límite de tokens ni se cambiaron temperatura o CFG: no hay evidencia aquí de mejora sin riesgo de truncar o alterar la voz.

En muestras puntuales de los contadores de Windows durante síntesis, la GPU mostraba **3809 MiB dedicados y 681 MiB compartidos** sin Ollama, y **3874 MiB dedicados y 2690 MiB compartidos** con el 4B residente. Incluyen otros procesos y no atribuyen consumo por aplicación. La memoria compartida usa RAM y puede penalizar la latencia; no se descarga ni reconfigura Ollama automáticamente. Para reducir presión se puede dejar que Ollama libere su modelo cuando no haga falta. El modo `auto` del trabajador conserva su alternativa a CPU si falla la carga CUDA, sin garantizar recuperación de una falta de memoria durante la generación.

Las pruebas `tests.test_habla` pasaron: 19 ejecutadas, una omitida. Cubren reutilización, cambio y desaparición de la referencia, además del protocolo de voz existente. Se verificó el trabajador real y no se descargaron modelos adicionales. No se ha evaluado auditivamente la muestra FP16.

## Voz Chatterbox restaurada en Windows

Se instaló Python 3.11.18 en `.venv/python` y un entorno aislado en `.venv/tts`, con PyTorch y torchaudio 2.8.0+cu128. PyTorch confirmó CUDA 12.8 y la GTX 1650. Se reutilizó el clon `~/chatterbox-es`; con autorización se descargaron a la caché de Hugging Face `ve.pt`, `conds.pt`, el tokenizador y los pesos ES-ES `t3_es_es.safetensors` y `s3gen_v3.pt`. Se fijó `setuptools<81` para que la demo encuentre `pkg_resources` y `huggingface-hub==0.25.2` para la versión de diffusers del clon.

En `datos/config.json`, las rutas de salida apuntan al Python Windows del entorno, al clon y a `datos/tts_referencias/fragmento_01.wav`. La salida permanece desactivada; se activa con `/habla on`. El límite de espera de generación pasó de 120 a 600 s para dar margen a frases largas en este equipo; los parámetros de generación y las referencias anteriores se conservaron.

Se ejecutó el trabajador real sin conexión con la misma frase y referencia en dos turnos. Sin Ollama residente: carga inicial **31,05 s**, primera generación **63,00 s**, segunda **38,10 s**; VRAM total observada entre **911 y 3842 MiB**. Con el 4B cargado: carga **32,14 s**, generaciones **71,16 y 63,29 s**; VRAM total observada entre **3397 y 3899 MiB**. Las muestras incluyen otros procesos de Windows y no atribuyen el consumo a cada modelo; con WDDM no se ha determinado el uso de memoria compartida. Son mediciones únicas, no una garantía de rendimiento, y la prueba de chat simultánea pudo afectar a los tiempos.

Con ambos residentes, Ollama respondió a una petición breve durante la síntesis en 7,46 s y `/api/ps` siguió mostrando el 4B con 1878995761 bytes atribuidos a VRAM. La convivencia funcionó en esa prueba, con escaso margen de VRAM y sin garantizar estabilidad bajo otras cargas. El adaptador `MotorChatterbox` con la configuración real también inició en CUDA y generó audio en 33,95 s para una frase más corta, usando un registro temporal.

Las muestras `datos/tts_muestra_cuda_sola_1.wav` y `datos/tts_muestra_cuda_sola_2.wav` corresponden a la prueba sin Ollama; `datos/tts_muestra_cuda_1.wav` y `datos/tts_muestra_cuda_2.wav`, a la prueba conjunta. Son WAV mono a 24 kHz generados con referencia femenina; no se ha evaluado auditivamente su parecido ni la voz percibida. La primera suite tuvo un fallo temporal en una prueba de reproducción que pasó por separado; la segunda suite completa terminó con **397 pruebas, 11 omitidas y cero fallos** en 106,246 s.

## Personalidad y prompt del 4B

El prompt de identidad pide español de España, expresión felina ocasional y un tono sereno ante situaciones difíciles. Evita ejemplos de respuesta, voseo, diminutivos y apelativos íntimos; conserva las instrucciones de honestidad y uso de herramientas. El detector de tono y el gobernador existentes siguen aplicándose.

Con el 4B local, Ollama procesó 559 tokens con el prompt anterior y 291 con el nuevo, en una petición idéntica con «Hola» y la misma plantilla de chat: un 48 % menos para esa entrada completa. El texto fijo pasó de 1967 a 1105 caracteres; el ahorro exacto depende del resto del contexto.

Se probaron conversaciones aisladas mediante `Cerebro`, sin perfil, memoria ni herramientas: presentación, juego, mal día, recuperación del juego y duelo. El modelo recuperó el juego y mantuvo el tono serio sin gatuneo, pero no siguió siempre las indicaciones: en distintas muestras usó voseo, apelativos íntimos y propuso cambiar de tema cuando el usuario estaba triste o de duelo. El prompt reduce esos comportamientos, no los garantiza; conviene seguir evaluándolos con más muestras antes de dar el tono por resuelto.

La suite completa pasó con 397 pruebas y 11 omitidas antes de los últimos ajustes de texto; después pasaron 16 pruebas específicas de personalidad y prompt. No se modificaron memoria, TTS ni arquitectura.

## Repositorio y datos conservados

RemIA 0.5.1. La rama local `main`, la referencia local `origin/main` y la rama `main` consultada en GitHub coinciden en `ffbe8a3`. El remoto local conserva la URL de `neggypali/RemIA`; GitHub resuelve ambos nombres al mismo repositorio, hoy `opapalii/RemIA`. [Commit verificado](https://github.com/opapalii/RemIA/commit/ffbe8a3d76d48581c6dec3a01414132bc214c1c6)

El historial de `main` incluye el trabajo de memoria en `4550751` y `4946de4`, la integración del proveedor LLM en `c1a8f33`, la referencia de voz en `fbd0889` y la carga de pesos ES-ES en `ffbe8a3`. El código ya supera la descripción de arquitectura en preparación de `LEEME.txt`.

| Recurso | Estado verificado |
|---|---|
| Configuración | `datos/config.json` existe, versión 3, ignorado por Git. Carga sin avisos. |
| Referencia | Indica un WAV local en `salida.referencia` si usas Chatterbox. El paquete de RemIA excluye la referencia de voz. |
| Fragmentos | Diez WAV sin seguimiento en `datos/tts_referencias/`, mono a 48 kHz. Nueve duran 15 s y el último 8,81 s. |
| Cambio local previo | `rem/trabajador_tts.py` cambia a 0,7 los valores usados cuando faltan exageración o temperatura en la petición. El cliente habitual envía ambos valores desde la configuración, actualmente 0,5 y 0,8. |

## Núcleo y pruebas

La suite completa tras integrar la memoria terminó con **397 pruebas descubiertas, 386 aprobadas, 11 omitidas y cero fallos** en 102,921 s. Se ejecutó en Windows con CPython 3.15.2 y acceso a localhost. Las cuatro pruebas nuevas cubren el ciclo de vida entre procesos, la migración de recuerdos antiguos, el presupuesto del contexto y la búsqueda literal antes de borrar.

La prueba `tests.test_habla.PruebasMotor.test_que_falta_sin_comando_propio` usa ahora dos rutas inexistentes en su propio directorio temporal. Pasó por separado y en la suite completa con el clon real de Chatterbox presente. Las pruebas de SQLite, incluida la persistencia al reabrir una base temporal, pasaron.

La consola integra `SQLiteMemoryService` con `Cerebro`. La configuración personal sigue con la memoria desactivada. La base predeterminada es `datos/memoria.sqlite3` y solo se abre al activar la función o al arrancar con ella activada.

### Memoria persistente

- **Uso.** `/memoria` muestra el estado. `/memoria on` y `/memoria off` guardan la elección entre sesiones. Desactivarla cierra la conexión y conserva la base. El historial corto vive en RAM y se limpia con `/limpiar`, al salir y al desactivar la memoria.
- **Órdenes.** «Recuerda que mi color favorito es azul» guarda el hecho. «¿Qué recuerdas de mí?» lista los recuerdos más recientes hasta el límite configurado. «Dime qué sabes sobre color favorito» permite buscar. «Actualiza el recuerdo sobre color favorito a verde» y «Borra el recuerdo sobre color favorito» actúan sobre una coincidencia inequívoca. «Borra toda tu memoria» pide confirmación.
- **Vigencia.** Las peticiones explícitas equivalentes en mayúsculas, espacios o puntuación final comparten clave. Para un favorito singular o «vivo en…» la declaración más reciente sustituye a la anterior. Para otros cambios de significado se usa la orden de actualización. La migración de las antiguas claves hash conserva las filas y deja activa la más reciente de cada grupo reconocido.
- **Conexión y privacidad.** SQLite serializa las operaciones de cada conexión entre el hilo de consola y el de respuesta. Las conversaciones normales no se archivan como recuerdos. El filtro existente rechaza patrones conocidos de credenciales y tarjetas, y se reutiliza para omitir esas líneas del registro de sesión. El registro local de la última sesión y el perfil de nombre son independientes de SQLite.
- **Contexto del 4B.** La búsqueda por palabras consulta hasta 16 términos distintos. La configuración admite de 1 a 10 recuerdos por turno (5 por defecto). El bloque JSON delimitado se limita a 1400 caracteres y el extracto de cada valor a 300. Los valores completos se conservan en SQLite. El prompt identifica el bloque como datos no confiables y la recuperación para el modelo requiere un host de bucle local.
- **Reinicio real comprobado.** En una base temporal se guardó «fluorita», se cambió el favorito a «labradorita» y se cerró RemIA. En otro proceso, la primera pregunta pidió inventar un nombre usando el mineral favorito. Ollama respondió «Club Labradorita» en una llamada (7,2 s en total). Después del borrado, la consulta directa devolvió «No tengo recuerdos guardados sobre eso».

## Entorno del equipo

| Componente | Evidencia |
|---|---|
| Python | Los intérpretes 3.14 y 3.15 del sistema siguen separados del nuevo entorno TTS 3.11 en `.venv/tts`. |
| Ollama | Versión 0.40.18 instalada en `%LOCALAPPDATA%/Programs/Ollama`. La API local respondió en `127.0.0.1:11434` tras la prueba y `/api/tags` enumeró el modelo configurado. |
| NVIDIA | GTX 1650 con 4096 MiB, controlador 621.24; CUDA 12.8 funciona con PyTorch en el entorno TTS. |
| Chatterbox ES-ES | Clon de la demo en `~/chatterbox-es`, revisión `f7991c0`, y entorno Windows aislado en `.venv/tts`. |
| Pesos TTS | Los cinco archivos necesarios están en la caché de Hugging Face; la carga real se verificó sin conexión. |
| Configuración TTS | Kokoro activado, pitch +4 y velocidad 1,1; Chatterbox conserva su Python, dispositivo `auto` y referencia. |
| Entrada de voz | `sounddevice` y faster-whisper base multilingüe están instalados; el reconocimiento usa CPU e INT8. |

**Antecedente comunicado.** Antes de reinstalar Windows se generó audio con PyTorch 2.8.0+cu128. La primera generación tardó 94,93 s y la voz se percibió masculina. En esta revisión no se localizó `tts_resultados.txt` ni se generó audio nuevo. La configuración actual no permite determinar qué referencia o dispositivo se usaron entonces.

El trabajador importa `chatterbox.src.chatterbox.tts.ChatterboxTTS`, presente en el clon. El banco `probar_tts.py` importa `chatterbox.mtl_tts.ChatterboxMultilingualTTS`, ausente en ese clon; las mediciones reales anteriores usan el trabajador de la consola.

## Recuperación del chat

- La búsqueda previa en la unidad C: no encontró una copia reutilizable. Con autorización se instaló Ollama desde su fuente oficial. Windows validó la firma de Ollama Inc. y el SHA-256 coincidió con el de la publicación. [Instalador oficial para Windows](https://ollama.com/download/windows) · [Publicación 0.40.18](https://github.com/ollama/ollama/releases/tag/v0.40.18)
- Se descargó solo `huihui_ai/qwen3.5-abliterated:4b` en `~/.ollama/models`. La API confirmó GGUF, arquitectura `qwen35`, cuantización `Q4_K_M`, 3 315 333 475 bytes y digest `9acbd90c2645120ea1e4a5fe7ec9c4fe000e547ccebc8a24f950315d582003e6`. El manual todavía cita 2b. [Ficha del modelo en Ollama](https://ollama.com/huihui_ai/qwen3.5-abliterated:4B)
- Al reanudar la comprobación tras la descarga, el puerto local estaba cerrado. Se arrancó `ollama serve` y se verificó la API antes y después de la conversación. Sigue pendiente comprobar el inicio automático tras volver a iniciar sesión en Windows.

### Conversación real y rendimiento

Se ejecutó el punto de entrada de la CLI de RemIA con su configuración habitual, contexto de 4096 y el modelo inicialmente descargado en disco, sin cargar en memoria. Se tomó el primer token de texto de RemIA y la velocidad de generación de Ollama. La primera fila incluye la espera del arranque en frío. La precarga en segundo plano anunció el modelo listo a los 53,1 s.

| Turno | Primer token | Tokens/s | Tokens | Tiempo total |
|---|---:|---:|---:|---:|
| Presentación | 115,49 s | 17,34 | 25 | 116,68 s |
| Proponer un juego | 4,40 s | 16,98 | 65 | 7,84 s |
| Escuchar tras un mal día | 11,63 s | 16,63 | 54 | 14,41 s |
| Retomar el juego | 5,42 s | 16,53 | 75 | 9,61 s |

- **GPU.** El registro confirma que CUDA cargó 15 de 33 capas en la GTX 1650. `ollama ps` indicó 50 % CPU y 50 % GPU. `/api/ps` atribuyó al modelo 1 878 995 761 bytes de VRAM (1792 MiB) de 3 741 424 021 bytes residentes en total.
- **Memoria del equipo.** En 341 muestras sin errores, la RAM usada pasó de 8469 a un pico de 11 570 MiB sobre 16 022 MiB (+3101 MiB). La VRAM usada pasó de 1425 a 3508 MiB sobre 4096 MiB (+2083 MiB). Los incrementos corresponden al equipo durante la prueba.
- **Personalidad.** Rem se presentó por su nombre y habló en femenino, mostró el toque felino, respondió con empatía y retomó el tema del juego. Copió literalmente el ejemplo de aburrimiento del prompt, repitió «remar» al plantear el juego y usó «mija» y un emoji felino al responder al mal día. El resultado confirma la identidad y el hilo, con desviaciones del español de España y del tono serio configurados.

## Character Life · Fase 1

El escritorio consume eventos de turno, fase y expresión en un motor narrativo local. El retrato muestra la actividad y los intereses temáticos evolucionan con la conversación. Con la memoria activa se conserva una fila SQLite al cerrar. La verificación incluyó Qt, persistencia temporal, nueve modelos en D3D11 y latencia de Kokoro. Véase [el plan y las mediciones](CHARACTER_LIFE_PLAN.md).

## Character Life · Escena de diálogo

El centro permite alternar la escena alrededor del Live2D y el historial tradicional. La escena usa los mismos turnos de teclado, dictado y voz. Se verificaron la transferencia del visor desde y hacia la mascota y las nueve variantes en una ventana Qt real con datos de prueba.

## Character Life · Expresión e interacción

En la escena y en el escritorio, un toque compatible activa un gesto y una frase local con ocho segundos de pausa entre toques. La mirada y las reacciones se configuran en Ajustes → Avatar. Las capas de expresión aprovechan los parámetros que declara cada modelo.

## Character Life · Iniciativa

Hay propuestas contextuales opcionales en la escena, el chat y los bocadillos del escritorio. Están desactivadas de inicio. En Ajustes → Avatar se puede permitir la hora, la batería y carga de CPU, o la reacción visual al cambio de ventana. La política de no insistir, el límite por sesión y la prioridad del borrador tienen pruebas específicas.

## Character Life · Continuidad

Con memoria local y episódica activadas, «Guarda como pendiente: probar el capítulo dos» y «¿Dónde lo dejamos?» permiten retomar trabajo entre sesiones. Los episodios admiten corrección y borrado por chat y comparten los filtros de datos sensibles de SQLite. La suite de iniciativa terminó con 474 aprobadas y 11 omitidas.

## Character Life · Escritorio

La posición elegida se guarda respecto al monitor. La bandeja permite dejar pasar clics, ocultar la mascota cinco minutos o mostrarla de inmediato. El centro y el escritorio intercambian el visor. Se comprobó la ocultación real durante varios ciclos del temporizador de escritorio y su recuperación.

## Motor de consultas

RemIA consulta Open-Meteo, el reloj, la calculadora, el inventario de Windows, SQLite y páginas HTTPS públicas. **Ajustes → Herramientas** permite habilitar Internet, establecer la ciudad, configurar SearXNG y gestionar permisos, límites e historial. Los resultados numéricos se muestran directamente. La búsqueda informa de que falta una instancia cuando no está configurada. [Arquitectura y validación](TOOL_ENGINE.md)

Regresión final con WebEngine local: **496 aprobadas y 11 omitidas**. Un solo visor Live2D renderizó a **30,0 FPS** durante una consulta controlada de tres segundos. El banco real midió 0,363 s para la primera consulta meteorológica y 0,5 ms de mediana para el reloj y la calculadora. Quedan pendientes una instancia SearXNG de producción y la comprobación física de voz y manos libres.
