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

El título del centro, la mascota y su bandeja muestran el estado del micrófono. **Silenciar micrófono** invalida el turno de captura y cualquier transcripción pendiente. Una confirmación sensible pone en pausa la escucha, que se reanuda si el modo sigue activo. El diálogo o botón explícito sigue autorizando la acción. El modo usa únicamente PCM en RAM.

## Fase 4

La pauta local se calcula sobre el fragmento que se pronuncia. La puntuación y el contexto fijan una pausa corta. Kokoro conserva el control de velocidad del modelo y el ajuste de tono con Rubber Band. Chatterbox recibe una variación moderada de su parámetro real de exageración. Los dos trabajadores añaden la pausa al PCM del fragmento. Los controles de tono y velocidad solo modifican Kokoro.

Las etiquetas emocionales conocidas, los adornos y los destinos de enlaces se eliminan del texto hablado. Los ajustes del personaje y el estilo felino siguen en sus rutas existentes. La pauta y el movimiento de boca entran cuando arranca la reproducción y se limpian al terminar cada fragmento, también entre fragmentos si la síntesis aún está trabajando. La fase de escucha o procesamiento vuelve a la escena por el mismo bus. El prompt conversacional se conserva.

## Mediciones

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
