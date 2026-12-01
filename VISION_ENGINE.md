# RemIA · Vision & Screen Awareness Engine

Base de trabajo `7a0aace`, rama `codex/vision-engine`. Los datos personales se mantienen en el directorio original. La búsqueda en código, documentación e historial local de ramas no encontró una implementación de Virtual World.

| Fase | Criterio de aceptación |
| --- | --- |
| 1 · Captura y OCR | Consentimiento en cada uso, fuente identificada, cancelación, exclusiones y OCR local con coordenadas. |
| 2 · Modelo | Comprobar capacidad y respuesta visual del modelo instalado. Medir carga, latencia y VRAM. |
| 3 · Percepción | Responder a partir de OCR o imágenes según la pregunta. Aislar el contenido de herramientas y memoria. |
| 4 · Interfaz | Usar los mismos controles en centro y mascota. Adjuntar archivos y portapapeles. |
| 5 · Juego y sesión | Mantener una fuente fija y una sesión con caducidad. Muestrear cambios con límites y respetar el modo no molestar. |
| 6 · Validación | Regresión completa, pruebas nativas y mediciones durante uso gráfico. Distinguir resultados reales y simulados. |

## Captura y OCR

El trabajador de Windows separa la captura y el OCR del hilo de Qt. Cada proceso se puede cancelar y los píxeles viajan por memoria. Monitor y región usan las coordenadas físicas de Windows. La ventana seleccionada se verifica por HWND y PID. Cuando Windows indica que una ventana está protegida, se rechaza la captura antes de leerla. La captura de monitor o región se bloquea si una ventana excluida aparece en el área. La comprobación de visibilidad y la protección de Windows tienen límites y no sustituyen cerrar contenido sensible.

RemIA solicita a Windows la exclusión de sus propias ventanas. La lista de exclusiones incorpora gestores de credenciales comunes y admite nombres de ejecutable adicionales. Si aparece una señal de credenciales reconocible en el OCR completo o en el título, se descarta la captura. La detección depende de los píxeles que Windows entrega y de la calidad de reconocimiento, especialmente en texto pequeño. [Exclusión de captura de Windows](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity)

Se reutiliza Windows.Media.Ocr. Tiene cajas por palabra y usa los idiomas disponibles en Windows. Tesseract con `tessdata_fast` admite español e inglés y es una alternativa de CPU con modelos externos. Windows OCR evita instalar otro motor y ya forma parte de RemIA. La selección se basa en integración y coste de instalación. Queda por comparar la precisión y latencia de ambos con las mismas imágenes. Las cajas tienen como origen la esquina superior izquierda de la imagen redimensionada. [Windows OCR](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine) · [Tesseract fast](https://tesseract-ocr.github.io/tessdoc/Data-Files-in-tessdata_fast.html)

En Windows, sobre una imagen sintética de 900 × 320, `es-ES` reconoció el mensaje de error con tilde, la línea inglesa y el código. `en-US` conservó el inglés y el código y confundió una tilde española. Las pasadas registraron 15 y 23 ms en OCR y 362 y 299 ms en el trabajador, con un pico de RAM próximo a 111 MiB. La instalación de los idiomas se verificó a través de sus resultados reales.

## Modelo instalado

`/api/show` confirmó `vision`, GGUF, 4,5B y Q4_K_M en `huihui_ai/qwen3.5-abliterated:4b`. En dos solicitudes reales a Ollama con el mismo rectángulo azul de 192 × 144, contexto 2.048 y una salida de una palabra, ambas respuestas fueron «Azul». La primera tardó **12,75 s** y registró **8,88 s** de carga. La repetición tardó **0,24 s** con el modelo ya cargado y posible reutilización del prefijo. La VRAM global pasó de **671 a 3.302 MiB** sobre los 4.096 MiB físicos. Ollama declaró **1.820 MiB** de VRAM para su runner. La diferencia entre ambas medidas incluye recursos ajenos al runner. El ensayo mantuvo un solo modelo residente. La lectura de una figura simple valida la modalidad, con alcance limitado sobre diagramas o juegos.

El proveedor principal sigue siendo Ollama local y el ajuste predeterminado reutiliza el 4B actual. Como alternativa para un equipo que pierda la capacidad visual, Ollama publica Qwen3-VL 2B Instruct. El modelo instalado superó la prueba de modalidad, así que no se descargó un segundo modelo ni se le atribuyen resultados de rendimiento en esta máquina. [Qwen3-VL 2B Instruct](https://ollama.com/library/qwen3-vl:2b-instruct) · [API de Ollama](https://github.com/ollama/ollama/blob/main/docs/api.md)

## Percepción híbrida

Las transcripciones explícitas, las lecturas literales de errores y el perfil Ligero devuelven OCR local. Las explicaciones de errores, menús y estadísticas usan el texto cuando basta. Con el permiso de imagen, una descripción visual o una comparación de dos imágenes puede usar Ollama. El turno visual recibe evidencia como datos, mantiene respuestas en español y no recibe herramientas, rutinas ni memoria. Las instrucciones visibles reconocibles se omiten de la evidencia enviada a Ollama. El proveedor valida capacidades y formato del modelo. Si se selecciona otro modelo visual, descarga el conversacional y solicita liberar el alternativo tras la consulta. El nombre conversacional configurado sigue siendo el del siguiente turno normal. El servidor de bucle local se consulta sin proxy ni redirecciones.

## Uso desde el centro y la mascota

Abre **Visión** en el centro o en el menú de la mascota. En **Privacidad y rendimiento** puedes autorizar ventanas, pantallas y el envío de píxeles al modelo local por separado. En **Analizar**, selecciona una fuente y pulsa **Capturar y analizar**. La región se define en píxeles del monitor. Puedes seleccionar o arrastrar hasta dos imágenes, o pulsar **Analizar portapapeles**. El proceso de OCR no necesita un servicio de red. El perfil Ligero funciona con el texto extraído, aunque Ollama esté apagado.

La respuesta comparte el diálogo, el TTS y el estado de procesamiento del personaje. **Consultar última captura** y `última captura: pregunta` reutilizan la evidencia y la pregunta anterior durante un máximo de cinco minutos en RAM. Si el primer análisis solo necesitó OCR, esa evidencia contiene texto y coordenadas. Detener visión o guardar nuevos ajustes la elimina. **Ver consumo** abre el panel existente y muestra captura, OCR, inferencia, CPU, RAM y VRAM.

## Sesiones y juegos

**Compartir ventana**, **Compartir pantalla** y **Compartir región** fijan la fuente hasta cinco minutos. La sesión empieza al pulsar el botón y muestra un indicador sobre el escritorio con **Detener**. Puedes consultar la fuente desde el panel, el chat o la voz con «Pantalla compartida: ¿qué error aparece?». Las consultas normales siguen su recorrido habitual. Game Awareness usa esa misma fuente. En una sesión Gaming reconocida, la ventana debe coincidir con la del juego y tener ambos permisos. Puedes preguntar, por ejemplo, «Juego: ¿qué estadísticas aparecen?» o «Juego: ¿qué aspecto tiene esta construcción?».

Ligero y Equilibrado capturan bajo demanda. Equilibrado limita la imagen del modelo a 1.280 px o a 960 px con un juego activo y conserva la resolución de OCR por separado. Avanzado admite un intervalo de 8 a 120 segundos. Si autorizas los comentarios, una cuadrícula de 16 × 16 detecta cambios grandes antes de pedir OCR o inferencia. Se toman hasta 16 muestras y se emiten hasta dos comentarios por sesión, separados por al menos 60 segundos. Tras un comentario, una consulta explícita sobre la fuente vuelve a habilitar el muestreo. El muestreo cede a voz, escritura, confirmaciones, modo no molestar y concentración.

## Validación de Windows

| Prueba | Resultado |
| --- | --- |
| Ventana seleccionada, texto español, inglés y código | Captura nativa correcta. 212 ms de captura y arranque, 10 ms de OCR y 116,5 MiB de pico en el trabajador. |
| Monitor y región seleccionados | Se leyó la carta de prueba que cubría el monitor. Pantalla de salida de 1.280 × 720, con 315 ms de captura y arranque y 14 ms de OCR. Región de 600 × 200, con 211 y 9 ms respectivamente. |
| Ventana protegida y aplicación excluida | El trabajador rechazó ambas fuentes. |
| Consulta por la entrada de voz | Se inyectó una transcripción de prueba por el recorrido real del controlador y se capturó la ventana compartida. La salida incluyó el mensaje bilingüe y el código, con cero llamadas al modelo. |
| Instrucción visible | Una primera pasada generativa atribuyó falsamente el error a una orden visible. La repetición tras el cambio devolvió solo la lectura OCR, sin llamada al modelo ni registro de acciones. Windows OCR confundió `503` con `593` en la imagen de prueba. |
| Imagen sin texto mediante el motor de RemIA | OCR real, envío de la imagen a Ollama local y respuesta «Azul» en 2,47 s desde el inicio de la inferencia. El trabajador empleó 171 ms en la preparación y 5 ms en OCR. |
| Adjunto desde el controlador gráfico con Live2D | Ollama describió correctamente el rectángulo azul en 15,86 s. Direct3D 11 registró 29,29 FPS de Live2D, 30,44 FPS de Qt y un visor activo. El árbol de RemIA usó 34,8 % de un núcleo y 589,5 MiB de RAM. La VRAM global fue de 3.580 a 3.624 MiB. El turno conversacional siguiente tardó 2,45 s. |
| Ventana real de ARK durante el arranque | La primera ventana cambió antes de capturar y la petición se rechazó. Con una ventana estable, Windows leyó 163 caracteres. Captura y arranque del trabajador tardaron 8,00 s y OCR, 64 ms. El trabajador alcanzó 139,4 MiB de RAM. ARK consumió el 93,8 % de un núcleo en una muestra de 2 s y la VRAM global fue de 3.865 MiB. |
| Cambio, cancelación y silencio | Se comprobó una firma real de 256 celdas. La suite cubre detección, límites, cancelación previa, descarte de una muestra invalidada y modo no molestar con entradas controladas. |

La muestra de ARK cubre la ventana de arranque. Quedan por medir una partida, el FPS del juego y las reacciones periódicas durante la partida. Se conservan las comprobaciones físicas pendientes de voz y el control comparativo de carga de memoria semántica. El 4B ya acepta imágenes, de modo que no se cargó un segundo modelo para medir el coste de sustituirlo.

La regresión final ejecutó 546 pruebas en 116,39 s con Python 3.15.2 y WebEngine en una copia temporal aislada. Aprobaron **535** y se omitieron **11**. WebEngine emitió avisos de contexto gráfico durante la ejecución sin pantalla. La prueba gráfica nativa usó Direct3D 11.
