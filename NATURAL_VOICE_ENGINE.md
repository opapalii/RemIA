# RemIA · Natural Voice Engine

El PCM del micrófono pasa por `rem.voz.audio` y llega a faster-whisper a través de `Voz`. La transcripción entra por el mismo punto que las órdenes escritas. `Cerebro` resuelve la conversación y las herramientas. `Hablante` conserva la cola de síntesis y reproducción. QML recibe fases y eventos de voz por señales y Live2D usa la envolvente del audio reproducido.

| Fase | Entrega y comprobación |
| --- | --- |
| 1 · Captura y turnos | VAD local por energía, margen de audio en RAM, final adaptativo y atenuación opcional. Probar pausas, ruido, cancelación y ausencia de voz con PCM controlado. |
| 2 · Interrupciones | Invalidar el turno y las colas de texto y audio cuando empieza una intervención aceptada. Coordinar el arranque y la parada del reproductor. Verificar con auriculares y altavoz que la propia reproducción no abre otro turno. |
| 3 · Activación y escucha | Ofrecer escucha continua desactivada al arrancar, indicador visible en el centro y la mascota y parada inmediata. Reconocer la palabra configurable localmente y descartar el resto de conversaciones antes de llegar al LLM. Conservar el dictado manual. |
| 4 · Voz y personaje | Aplicar pausas y los controles disponibles en cada motor. Coordinar texto, boca, expresión y movimientos con eventos de reproducción. Enviar órdenes de voz a las mismas herramientas y pedir confirmación verbal explícita del paso sensible pendiente, respetando los permisos existentes. |
| 5 · Rendimiento | Comparar en la GTX 1650 las mismas frases y semillas con el 4B y Kokoro residentes. Medir final de turno, primer fragmento, primer audio, parada, FPS, CPU, RAM y VRAM. Ejecutar regresión completa y pruebas físicas. |

## Fase 1

La calibración existente estima el ruido de fondo y el VAD exige dos bloques consecutivos de 100 ms por encima del umbral. La captura conserva hasta 300 ms anteriores y posteriores a la voz. Mientras espera, solo retiene cinco bloques. Durante el dictado, el límite de duración existente acota la captura. Si se cancela, se descarta el PCM y la transcripción pendiente.

Con `voz.fin_adaptativo` activo, el dictado breve termina tras un 60 % de `voz.silencio_s`, redondeado al bloque superior. Una pausa interna ya observada añade margen y a partir de tres segundos de frase se utiliza el límite completo. Con el valor predeterminado de un segundo, los casos controlados cierran tras 600, 700 o 1000 ms, según la frase. Se puede recuperar el final fijo con `voz.fin_adaptativo: false`.

`voz.atenuar_ruido` empieza desactivado. Al habilitarlo en `datos/config.json`, reduce la amplitud de los bloques por debajo del umbral de continuación al 25 %. El VAD recibe la señal original. Esta compuerta reduce el ruido entre fragmentos de voz. El comportamiento con ruido superpuesto al habla y con realimentación del altavoz requiere validación física.

Faster-whisper recibe PCM por su canal en memoria. El proveedor opcional whisper.cpp conserva su archivo temporal eliminado al finalizar. La animación, los modelos y las dependencias se conservan.

## Fase 2

En el centro y la mascota, la escucha autorizada puede coexistir con la generación y la reproducción. El VAD exige dos bloques consecutivos por encima del ruido de fondo. Durante la reproducción, se compara el PCM entrante con una referencia temporal de la voz de RemIA. Las coincidencias se eliminan antes del VAD y de la transcripción. La comparación cubre un retardo de hasta 400 ms y es sensible a la acústica de la sala y del dispositivo.

Al detectar voz, QML cancela el turno de Ollama si sigue activo, invalida la cola del TTS y para el reproductor. El reproductor comprueba la cancelación en el mismo bloqueo que su arranque. La síntesis del fragmento en curso puede terminar en el trabajador residente. Si pertenece a una época anterior, el WAV se elimina. El siguiente turno espera el cierre del previo y un texto transcrito. Las confirmaciones de escritorio suspenden la captura y conservan la decisión explícita de la interfaz.

## Fase 3

Enciende **Escucha continua** desde el centro o **Manos libres** desde la mascota. El modo arranca apagado en cada sesión. Di «Rem, dime la hora» o «Rem» y luego la frase en los siguientes diez segundos. En **Ajustes → Memoria local**, junto al selector de micrófono, se puede cambiar la llamada o desactivar las conversaciones sin repetirla. Con esa opción activa, la conversación permanece abierta durante 45 segundos, que se renuevan al conversar. El dictado manual sigue disponible.

El VAD deja el dispositivo abierto mientras espera. Faster-whisper solo recibe fragmentos con actividad vocal. La palabra se comprueba como prefijo en la transcripción local y la conversación de fondo queda fuera del chat. Mientras se espera la palabra, la voz solo interrumpe al confirmar la activación en la transcripción. Durante una conversación abierta o el dictado manual, se interrumpe desde el VAD.

Durante la escucha continua, faster-whisper recibe la palabra configurada como pista de vocabulario local. Para «Rem» también se acepta el prefijo «Prem» observado con faster-whisper base en la prueba de audio sintetizado. Se exige la palabra completa. «Premio» y las menciones de la llamada dentro de una frase quedaron fuera.

El título del centro, la mascota y su bandeja muestran el estado del micrófono. **Silenciar micrófono** invalida el turno de captura y cualquier transcripción pendiente. Una confirmación sensible pone en pausa la escucha, que se reanuda si el modo sigue activo. El diálogo o botón explícito sigue autorizando la acción. El modo usa únicamente PCM en RAM.

## Fase 4

La pauta local se calcula sobre el fragmento que se pronuncia. La puntuación y el contexto fijan una pausa corta. Kokoro conserva el control de velocidad del modelo y el ajuste de tono con Rubber Band. Chatterbox recibe una variación moderada de su parámetro real de exageración. Los dos trabajadores añaden la pausa al PCM del fragmento. Los controles de tono y velocidad solo modifican Kokoro.

Las etiquetas emocionales conocidas, los adornos y los destinos de enlaces se eliminan del texto hablado. Los ajustes del personaje y el estilo felino siguen en sus rutas existentes. La pauta y el movimiento de boca entran cuando arranca la reproducción y se limpian al terminar cada fragmento, también entre fragmentos si la síntesis aún está trabajando. La fase de escucha o procesamiento vuelve a la escena por el mismo bus. El prompt conversacional se conserva.

## Fase 5

En Equilibrado, activar **Escucha continua** inicia el proceso persistente de faster-whisper en segundo plano desde el hilo de captura. El modelo INT8 de CPU puede cargarse mientras el micrófono espera. Los perfiles con retención cero conservan el arranque bajo demanda. La preparación del PCM para Live2D y el filtro de eco comparte una lectura del WAV en el trabajador de síntesis y se solapa con el audio anterior. La cola de audio preparado conserva su límite de dos fragmentos.

El VAD continuo adapta lentamente el fondo cuando hay señal por debajo del umbral. La detección de inicio descarta también zumbidos graves y ruido abruptamente variable sin la banda esperada de la voz. La prueba controlada con un zumbido fuerte de 50 Hz no abrió el turno. Una voz o señal parecida a voz en la sala sí puede activar el detector. Una interrupción acústica falsa que supere los filtros puede cortar una respuesta sin iniciar otra.

**Rendimiento y diagnóstico** muestra el cierre del VAD, STT, primer token, primer fragmento, síntesis, preparación del PCM y arranque del reproductor por separado. El arranque del reproductor mide la entrega al backend, con la latencia del dispositivo fuera de esa cifra.

### Comparación de fases 1 y 5

Se repitieron «Hola» y «Cuéntame un chiste» con semillas 41, 73 y 123 y contexto nuevo en cada turno. Ambas pasadas usaron la misma copia de configuración, el 4B y Kokoro residentes y reproducción simulada. El banco recibe texto y encola los fragmentos con la prosodia predeterminada del motor. El equipo usó la GTX 1650 y Kokoro en CPU.

| Mediana | Fase 1 (`958924d`) | Fase 5 |
| --- | ---: | ---: |
| Primer token de Ollama | 2,78 s | 2,84 s |
| Primer fragmento de texto | 2,98 s | 3,05 s |
| Síntesis Kokoro del primer fragmento | 0,534 s | 0,538 s |
| Del WAV disponible al inicio del audio | 1,57 ms | 2,61 ms |
| Primer audio | 3,52 s | 3,59 s |
| Texto completo | 6,29 s | 6,42 s |

Las dos pasadas hicieron una llamada por turno y tuvieron una mediana de 55 tokens. El primer token representa cerca del 79 % de la latencia al primer audio en ambas versiones. El peso de la síntesis fue de aproximadamente medio segundo. La preparación del PCM, incluida la referencia para el eco, tardó 1,98 ms en la fase 5. La entrega a la reproducción simulada quedó por debajo de un milisegundo. El objetivo de 1,7 s quedó fuera del rango observado.

### Voz, interrupciones y hardware

| Comprobación | Resultado |
| --- | --- |
| VAD con seis frases sintetizadas | Cierre a los 600 ms en las seis. El eco retardado, el ruido y el zumbido se probaron además con PCM controlado. |
| Faster-whisper base INT8 real, audio sintetizado inyectado en RAM | 1,323 s sin precarga para la primera llamada del banco final. Tras precargar con cuatro segundos de margen, 0,439 s en la misma frase y 0,421 s de mediana en seis frases. |
| Llamada y sesión con faster-whisper real | «Rem, dime la hora» abrió el turno, «Y mañana» continuó la conversación y «Rem» sola abrió la espera. Tres frases ajenas a la llamada se descartaron. |
| Ollama real, después del primer fragmento | 56 ms desde la orden de cancelación hasta el retorno del turno cancelado. La prueba controlada de QML cubre la conexión entre el evento de VAD, la cancelación, la cola de voz y el cierre del turno previo. |
| Reproductor Windows con salida real | 16 ms de la orden de parada al retorno del reproductor. La medición termina en la API de salida y no cuantifica sonido residual. |
| Micrófono y altavoz físicos | Con los dispositivos predeterminados se recibieron 20 bloques PCM. Con los integrados, el tono elevó el RMS a 135,1 en MME y a 104,3 en WASAPI. Ambas señales quedaron por debajo del umbral mínimo de VAD de 250. El filtro cubrió eco retardado con PCM simulado. Falta validarlo con habla humana y realimentación más fuerte. |
| Chatterbox real y prosodia | Se sintetizó «¡Qué bien!» en CUDA en 36,23 s. El WAV incluyó los 22 ms de silencio indicados por la pauta. |

La regresión final combinó el código local con las cinco fases en una copia temporal. Ejecutó 528 pruebas con Python 3.15.2 y WebEngine en 113,8 s. Aprobaron 517 y se omitieron 11. WebEngine emitió avisos de contexto gráfico durante la suite sin pantalla. En la ventana real se midieron 30,00 FPS de Live2D y 35,88 FPS presentados por Qt durante una consulta controlada de tres segundos con un solo visor activo. QML completó las comprobaciones de rutinas, confirmación y agenda. La sonda de escritorio identificó, minimizó, restauró y cerró una ventana creada para la prueba.

### Mediciones de la fase 1

Se reutilizó el banco de latencia de escritorio con «Hola» y «Cuéntame un chiste», semillas 41, 73 y 123, conversación nueva por turno y la misma copia de configuración. Ollama sirvió el 4B en localhost y Kokoro sintetizó en CPU. Ambos estaban residentes y cada versión ejecutó seis turnos. El banco simuló la duración de la reproducción. El reloj comienza al enviar el texto a `Cerebro`, después de la captura y la transcripción.

| Mediana | `c58c769` | Fase 1 |
| --- | ---: | ---: |
| Primer fragmento visible | 3,11 s | 3,02 s |
| Primer audio | 3,79 s | 3,53 s |
| Texto completo | 6,35 s | 6,48 s |
| Final de la reproducción simulada | 13,99 s | 14,07 s |

Cada turno hizo una llamada a Ollama. Ambas pasadas generaron una mediana de 55 tokens frente a los 47,5 de las pasadas históricas. En las dos versiones, el primer audio superó el objetivo de 1,7 s. La muestra es de una pasada por versión, en ese orden. La diferencia observada no se puede atribuir al VAD, que queda fuera de este banco.

El dispositivo de entrada predeterminado entregó cinco bloques PCM durante 0,5 s sin desbordamientos. La salida predeterminada aceptó un tono PCM de 125 ms sin quedarse sin datos. Las sondas no escribieron grabaciones. Quedan pendientes el reconocimiento de una voz humana, la escucha por altavoz y la prueba de interrupción con realimentación.

La regresión combinó en una copia temporal los cambios locales de escritorio y naturalidad con el parche de voz. Pasaron 509 pruebas y se omitieron 11 de 520 en Python 3.15.2 con WebEngine local. En una consulta controlada de tres segundos, la ventana real presentó 29,97 FPS de Live2D, 32,30 FPS de Qt y un único visor activo. El banco también comprobó rutinas, confirmación y notificación de agenda. La estabilidad durante sesiones largas y el consumo durante escucha continua corresponden a la fase 5.

## Integración Git

`main` en `7acc8ae` es ancestro de `codex/asistente-escritorio` en `c58c769`. La comprobación en seco del avance rápido identificó `DESKTOP_ASSISTANT.md` como archivo local sin seguimiento que Git protege de la sobrescritura. También hay archivos locales coincidentes con la rama y cambios locales adicionales, incluidos los de naturalidad conversacional. El entorno exige autorización para escribir los metadatos de Git.

El desarrollo empieza en el worktree `.venv/natural-voice-engine`, rama `codex/natural-voice-engine`, desde `c58c769`. Antes de integrar en `main`, habrá que reconciliar sus cambios locales con el historial. No hace falta mover ni dejar en Git las muestras de voz ni la configuración personal.

La integración se prepara en otra copia limpia desde `c58c769`. Se comparan con ese commit los archivos locales de código, pruebas y documentación, incluidos los que todavía carecen de seguimiento. Los que coincidan byte a byte ya están representados en el historial. Para el resto se usa una fusión de tres vías con `c58c769` como base y se revisan juntos los conflictos. Se conserva localmente una copia de los archivos personales y se excluyen del índice la configuración, las grabaciones, la memoria y los registros. La suite final usa este código combinado en una copia temporal. `main` conserva su estado actual mientras su documento local bloquee el avance.
