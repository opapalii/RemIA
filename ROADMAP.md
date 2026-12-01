# Retomar el desarrollo

RemIA 1.0 RC1 tiene un paquete local para Windows y un asistente de instalación y mantenimiento. Instalación, actualización, recuperación y desinstalación se verificaron de forma aislada. Antes de publicar una versión estable, quedan la firma, la validación en un Windows limpio y el inicio automático tras un ciclo real de sesión. [Guía del RC](RELEASE.md)

Live2D Performance & Stability lleva Equilibrado a un objetivo inicial de 30 FPS y reutiliza el visor al cambiar de atuendo. Se midieron las nueve variantes, los cambios consecutivos y la convivencia con Ollama en la GTX 1650. Queda investigar el límite de presentación de Qt al pedir 60 FPS y el consumo durante sesiones largas. [Mediciones](STATUS.md#live2d-performance--stability)

Performance Engine 1.0 evita perder la primera frase de Kokoro y reutiliza Whisper. El panel permite comprobar latencias y residencia de modelos. Queda medir sesiones de varias horas y la latencia perceptible con micrófono y salida físicos. [Mediciones comparables](STATUS.md#remia-performance-engine-10)

Wardrobe 1.0 incorpora galería, previsualización, selección persistente y reglas opcionales. Las nueve variantes de Rem pasaron la prueba técnica local. Las variantes compatibles se pueden usar localmente con los datos de licencia como referencia opcional. [Estado y compatibilidad](STATUS.md#remia-wardrobe-10)

Expression Engine 1.0 añade pautas locales por frase, fundidos Live2D y prosodia configurable de Kokoro. Las muestras permiten comparar con la voz base y valorar la naturalidad a oído. [Uso y validación](STATUS.md#remia-expression-engine-10)

Gaming Companion 1.0 está disponible en Windows con perfiles por ejecutable, memoria separada, voz por atajo y ahorro de recursos. Se verificó con una ventana sintética y el 4B local. Queda medir una partida real, el atajo físico y la compatibilidad con pantalla completa exclusiva y anticheat. [Uso y mediciones](STATUS.md#remia-gaming-companion-10)

RemIA Tools 1.0 incorpora herramientas locales de Windows para chat y voz, confirmaciones de cambios, permisos revocables e historial local. La selección directa y el 4B se comprobaron en Windows. Queda validar el uso cotidiano con micrófono físico y distintos reproductores multimedia. [Uso y pruebas](STATUS.md#remia-tools-10)

Visión de escritorio permite leer una ventana o un monitor bajo petición explícita. Empieza con los permisos desactivados y mantiene la lectura aislada de herramientas, rutinas y memoria. [Uso y privacidad](VISION.md)

Mascota 2.0 añade autonomía local, frecuencias independientes y los modos Concentración y Gaming. Las opciones se comparten entre el menú contextual y Ajustes. [Comportamiento autónomo](LIVE2D.md#comportamiento-autónomo)

La mascota independiente está integrada con Live2D y los servicios existentes. Se comprobó en Windows el flujo de bandeja, posicionamiento, pantalla completa y audio. Queda validar el arrastre entre monitores físicos con distintas escalas y medir el impacto de WebEngine durante una sesión de juego. [Estado](STATUS.md#mascota-de-escritorio-en-windows)

La interfaz QML se comprobó con Hiyori Momose en Cubism Core y síntesis real de Kokoro. Queda validar el uso cotidiano con micrófono y altavoz físicos. [Configuración y licencias](LIVE2D.md)

La primera interfaz PySide6 reutiliza chat, voz y memoria; queda comprobar en pantalla y con micrófono y altavoz reales su uso completo. [Estado](STATUS.md#primera-interfaz-gráfica)

Manos libres está integrado sobre el detector y las colas existentes. Queda validar el uso con micrófono y altavoz reales y ajustar el umbral al entorno. [Estado](STATUS.md#modo-manos-libres)

La conversación por micrófono usa faster-whisper base multilingüe en CPU INT8 y Kokoro +4/1,1. Se midió el ciclo con audio de prueba; queda comprobar con una voz humana real el dispositivo elegido y el umbral de captura. [Estado y mediciones](STATUS.md#conversación-con-micrófono-y-faster-whisper)

La normalización de texto de Kokoro y su entrada UTF-8 están comprobadas con muestras; queda escuchar las muestras para valorar la pronunciación natural. [Detalles](STATUS.md#normalización-de-texto-para-kokoro)

Punto de partida verificado el 26 de noviembre de 2026. [Estado del equipo](STATUS.md)

1. **Recuperar una suite reproducible (hecho).** La prueba de diagnóstico TTS usa rutas temporales aisladas. La suite completa pasó con el clon de Chatterbox presente: 382 aprobadas, 11 omitidas y cero fallos.
2. **Recuperar el chat local (hecho).** Ollama 0.40.18 y el 4B configurado completaron cuatro turnos reales. CUDA aceleró parte del modelo. Queda por comprobar el inicio automático de Ollama tras volver a iniciar sesión y, antes de ajustar el chat, repetir la medición de arranque en frío y las pruebas de tono serio y de juego. [Medición y observaciones](STATUS.md#conversación-real-y-rendimiento)
3. **Recuperar la voz que usa la consola (hecho).** Entorno Windows Python 3.11 con CUDA, clon reutilizado, pesos recuperados con autorización y configuración local corregida. [Prueba real](STATUS.md#voz-chatterbox-restaurada-en-windows)
4. **Evaluar la voz.** Ya se midieron la carga y dos generaciones con referencia, tanto sin Ollama como con el 4B residente. Queda escuchar las muestras y, si interesa comparar su efecto, repetir la misma frase sin referencia y contrastar con los 94,93 s históricos indicando las condiciones diferentes.
   La referencia se reutiliza entre frases; se midieron FP32, FP16 y la memoria compartida con Ollama. FP32 se conserva por estabilidad y rendimiento. [Mediciones](STATUS.md#optimización-de-latencia-tts)
   Kokoro CPU está disponible como alternativa seleccionable; queda escuchar sus muestras frente a Chatterbox para decidir qué voz se prefiere. [Comparación](STATUS.md#kokoro-como-alternativa-tts)
   Hay seis muestras de pitch de Kokoro y ajustes separados de tono y velocidad; queda escucharlas y elegir el tono preferido. [Detalles](STATUS.md#pitch-y-velocidad-de-kokoro)
5. **Integrar SQLite (hecho).** La consola activa y cierra el servicio local, persiste la elección y reutiliza las operaciones de memoria de Cerebro. Se verificaron la recuperación contextual tras reiniciar con Ollama, los cambios y borrados explícitos y el arranque desactivado sin crear una base. [Decisiones y prueba real](STATUS.md#memoria-persistente)
6. **Mejorar el estilo del chat (en curso).** Se redujo el prompt y se probó con el 4B. Quedan muestras adicionales para evaluar el español de España y la atención a situaciones difíciles: el modelo todavía incumple algunas instrucciones. [Resultados](STATUS.md#personalidad-y-prompt-del-4b)
