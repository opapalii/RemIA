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

Se reutiliza Windows.Media.Ocr. Tiene cajas por palabra y usa los idiomas disponibles en Windows. Tesseract con `tessdata_fast` admite español e inglés y es una alternativa de CPU con modelos externos. Windows OCR evita instalar otro motor y ya forma parte de RemIA. La selección se basa en integración y coste de instalación. Queda por comparar la precisión y latencia de ambos con las mismas imágenes. Las cajas tienen como origen la esquina superior izquierda de la imagen redimensionada. [Windows OCR](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine) · [Tesseract fast](https://tesseract-ocr.github.io/tessdoc/Data-Files-in-tessdata_fast.html)

En Windows, sobre una imagen sintética de 900 × 320, `es-ES` reconoció el mensaje de error con tilde, la línea inglesa y el código. `en-US` conservó el inglés y el código y confundió una tilde española. Las pasadas registraron 15 y 23 ms en OCR y 362 y 299 ms en el trabajador, con un pico de RAM próximo a 111 MiB. La instalación de los idiomas se verificó a través de sus resultados reales.
