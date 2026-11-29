# Trabajar en RemIA

RemIA es un asistente local de terminal. El estado comprobado del equipo está en [STATUS.md](STATUS.md) y el orden propuesto para retomar el trabajo está en [ROADMAP.md](ROADMAP.md).

## Desarrollo y pruebas

- Trabaja desde la raíz. En este Windows, usa `py -3.15 -m rem` para abrir la consola y `py -3.15 -m unittest discover -s tests -t .` para ejecutar la suite. El lanzador `iniciar_rem.bat` invoca `python`, que en este equipo apunta al alias de WindowsApps.
- El núcleo usa la biblioteca estándar. `pyproject.toml` declara Python 3.9 o posterior y el extra opcional `microfono` para `sounddevice`. Mantén Chatterbox y PyTorch en su entorno Python 3.11 separado.
- Las pruebas usan directorios temporales, procesos auxiliares y servidores HTTP simulados en localhost. Para comprobar un arranque sin tocar la última sesión, usa una copia temporal de `rem/` y de la configuración. La consola escribe en `datos/sesion.log`.
- Conserva los cambios de trabajo, archivos de voz y datos personales existentes. Revisa `git status --short --untracked-files=all` antes de editar. La exclusión de `datos/config.json` en Git no cubre toda la carpeta `datos/`; selecciona explícitamente los archivos que vayas a versionar.

## Puntos de entrada

- `rem/cli.py` compone la aplicación. `rem/arquitectura.py` define `LLMProvider` y la fábrica `crear_proveedor`. `OllamaProvider` adapta el cliente de `rem/ollama.py`; `rem/cerebro.py` coordina la conversación.
- `rem/memoria.py` implementa `SQLiteMemoryService`. `Cerebro` acepta el servicio por inyección. Usa bases temporales en las pruebas de persistencia.
- `rem/habla.py` lanza `rem/trabajador_tts.py` con el intérprete de `salida.python`. El proceso intercambia JSON por líneas. El código externo de la demo, sus pesos y los WAV de referencia son recursos distintos. Comprueba las rutas y cachés antes de instalar o descargar.
