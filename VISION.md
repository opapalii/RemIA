# Visión del escritorio en RemIA

## Uso en Windows

Abre **Ajustes → Visión** y guarda el permiso de **ventana activa**, **monitor activo** o ambos. Todos los permisos vienen desactivados. El envío de la imagen a Ollama es un permiso separado. El reconocimiento de texto se hace en tu equipo.

- Chat con ventana activa · `ver ventana: ¿qué error aparece?`
- Chat con monitor activo · `ver pantalla: resume el texto visible`
- Voz · «Lee la ventana activa y dime qué error aparece». Puedes usar el micrófono del chat o **Hablar** en el menú de la mascota.

El indicador muestra una cuenta inicial de 3,5 segundos para activar la ventana que quieres consultar. El botón **Cancelar** del indicador detiene la petición. **Ventana** intenta leer únicamente la ventana en primer plano. **Pantalla** usa el monitor de esa ventana, incluida cualquier región que resulte visible allí. Las ventanas protegidas o que no permiten su propia captura pueden devolver una imagen vacía. [API de captura de ventana](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-printwindow)

## Datos y modelo

RemIA procesa la captura en memoria y entrega al modelo local hasta 2400 caracteres de OCR, el nombre del proceso y el título de la ventana. Con el permiso de imagen, añade un JPEG de hasta 1280 píxeles en el lado mayor si Ollama anuncia capacidad `vision`. Si el modelo carece de esa capacidad, el turno usa solo OCR. Windows usa el OCR español cuando está disponible y, en otro caso, un idioma del perfil ya instalado. [OCR de Windows](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine)

El turno requiere un endpoint de bucle local numérico y un modelo GGUF local. El OCR, la imagen y los metadatos son evidencia no confiable. Cerebro los recibe en un turno aislado sin herramientas, historial del modelo, rutinas, perfil ni recuerdos. La respuesta se muestra en el chat gráfico de esta sesión. RemIA no escribe las imágenes ni el OCR en archivos y solo toma una captura por petición.

El modelo instalado `huihui_ai/qwen3.5-abliterated:4b` anuncia `vision` y respondió «Blue» ante un cuadrado azul generado en memoria. En este equipo el OCR sigue siendo la opción predeterminada una vez habilitada la captura, con permiso visual opcional. La fase no requirió descargar modelos.
