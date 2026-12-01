# RemIA 1.0 RC1 para Windows

Extrae el ZIP y abre **Instalar RemIA.cmd**. El asistente detecta Python, Qt Quick, WebEngine, la dependencia del micrófono, el servicio local de Ollama y un controlador NVIDIA operativo. Requiere Python 3.10 o posterior con Tkinter y una instalación compatible de PySide6. Cuando Qt está en un entorno separado, indica la carpeta que contiene el paquete `PySide6`. Si ya usas RemIA, selecciona la carpeta de esa instalación como origen de recursos. Puedes importar una copia de sus ajustes, memoria y perfiles.

El instalador trabaja por usuario en `%LOCALAPPDATA%\RemIA-1.0` y crea **RemIA 1.0** en el Escritorio. La opción de inicio automático crea otro acceso en la carpeta Inicio del usuario. Está apagada por defecto. El ZIP incluye código e interfaz y usa los motores y modelos ya instalados. Los modelos Live2D, sus runtimes de terceros y los datos personales quedan fuera del paquete. Ollama debe estar instalado y su servicio en ejecución para conversar. WebEngine es opcional. El chat funciona sin avatar.

## Mantenimiento

- Para actualizar, cierra RemIA y abre **Instalar RemIA.cmd** desde el nuevo ZIP. La actualización prepara y comprueba el programa antes de activarlo. Conserva la generación anterior y la carpeta de datos.
- Para crear o restaurar una copia, abre **Administrar RemIA.cmd** en la carpeta instalada. Las copias privadas incluyen SQLite, ajustes, perfiles, rutinas y favoritos. Si la memoria apuntaba a una base externa, se restaura una copia local y se conserva la base original. Conserva el ZIP en un lugar privado. Incluye el contenido personal de la memoria y la configuración.
- Tras un cierre anormal, el siguiente inicio prescinde del avatar y omite el arranque de la mascota, Gaming y la voz. El siguiente inicio limpio vuelve a los ajustes guardados. Los turnos que estaban únicamente en RAM se pierden. Los datos persistentes quedan disponibles.
- **Exportar diagnóstico** guarda versiones, disponibilidad de componentes y códigos de error. El JSON omite rutas, contenido del chat, claves, nombres de cuenta y trazas. La copia privada y el diagnóstico cumplen funciones distintas.
- **Desinstalar** retira el programa y los accesos. El asistente pregunta si se conservan los datos. Las dependencias, los modelos y los recursos de la instalación original siguen en sus ubicaciones.

La edición RC utiliza un ZIP local sin firma digital. Quedan por verificar la distribución firmada y la instalación en equipos sin las dependencias preexistentes. La detección NVIDIA comprueba el controlador y no ejecuta una inferencia CUDA.
