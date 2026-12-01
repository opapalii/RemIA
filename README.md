# RemIA 2.0

RemIA es un asistente en español para Windows que combina conversación local con Ollama, voz, memoria SQLite y un centro de escritorio Qt Quick. El avatar y la mascota comparten un visor Live2D.

## Instalación

1. Instala Python 3.10 o posterior con Tkinter, PySide6 con Qt Quick y Ollama. Inicia Ollama y configura un modelo local. El núcleo de terminal admite Python 3.9 o posterior.
2. Desde una copia limpia del repositorio o del ZIP, abre **Instalar RemIA.cmd**. El asistente comprueba dependencias y ofrece importar datos de otra instalación. Los ajustes y la memoria se guardan en la instalación del usuario. [Instalador y mantenimiento](RELEASE.md)
3. Abre RemIA desde el acceso directo. En **Ajustes → Avatar**, selecciona tu modelo Live2D y su runtime si tienes Qt WebEngine. La voz y los embeddings se configuran con sus intérpretes y recursos locales. [Live2D](LIVE2D.md) · [Voz](NATURAL_VOICE_ENGINE.md) · [Embeddings](SEMANTIC_MEMORY_ENGINE.md)

Para desarrollar desde la raíz, ejecuta `py -3.15 -m rem` para la terminal o `py -3.15 -m rem.grafica` con Qt disponible. La regresión usa `py -3.15 -m unittest discover -s tests -t .`. [Entorno de desarrollo](AGENTS.md)

## Funcionalidades

| Área | Funciones |
| --- | --- |
| Live2D y Character Life | Visor compartido, vestuario, expresiones, labios sincronizados, mascota de escritorio y propuestas locales opcionales. [Diseño](CHARACTER_LIFE_PLAN.md) |
| Conversación | Prompt más breve y contexto recuperado según el turno. [Comparación](NATURALIDAD_CONVERSACIONAL.md) |
| Herramientas y escritorio | Consultas verificables, controles de aplicaciones y multimedia, tareas, agenda y rutinas locales. Las acciones sensibles piden confirmación. [Consultas](TOOL_ENGINE.md) · [Escritorio](DESKTOP_ASSISTANT.md) |
| Voz natural | Dictado, detección local de actividad de voz, activación opcional, interrupción y síntesis con Kokoro o Chatterbox. [Diseño y mediciones](NATURAL_VOICE_ENGINE.md) |
| Memoria semántica | SQLite, recuperación léxica y embeddings opcionales en CPU, revisiones y procedencia por respuesta. [Memoria](SEMANTIC_MEMORY_ENGINE.md) |
| Visión | OCR local, adjuntos, captura consentida y sesiones revocables. Los turnos visuales se aíslan de las herramientas y la memoria. [Uso y privacidad](VISION_ENGINE.md) |

Qt Quick comparte el controlador entre el centro y la mascota. El proveedor de Ollama recibe los turnos del motor conversacional. Los trabajadores de voz, OCR y embeddings mantienen las tareas costosas fuera del hilo gráfico. Los datos personales se mantienen bajo `datos/` o en las rutas locales configuradas.

## Rendimiento y límites

La referencia de hardware es una GTX 1650 de 4 GiB con un modelo de 4B cuantizado. En una pasada de visión, Direct3D 11 registró 29,29 FPS con un visor Live2D. La inferencia del adjunto tardó 15,86 s. El perfil Ligero permite usar OCR sin inferencia multimodal. [Resultados y configuración](VISION_ENGINE.md)

Quedan pendientes las pruebas de voz física con habla humana y altavoz, la realimentación fuerte, el sonido residual tras una interrupción, la comparación de carga de memoria semántica y las mediciones de visión durante una partida. La distribución y el instalador conservan el estado RC sin firma digital. [Estado y límites](STATUS.md)
