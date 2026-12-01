# RemIA · Asistente de escritorio

Las órdenes de texto y voz pasan por `Cerebro`. El registro existente comprueba los argumentos, los permisos, la confirmación y la cancelación, y entrega un resultado para el chat, la voz y el historial. Las escrituras parten de órdenes locales o pasos definidos por el usuario. Las consultas y la conversación conservan sus rutas.

| Fase | Criterio de aceptación |
| --- | --- |
| 1 · Acciones y permisos | Un interruptor bloquea las escrituras. El modelo no puede autorizarlas. El historial distingue fallos, resultados verificados y resultados sin confirmar. |
| 2 · Windows | Abrir una aplicación autorizada, identificar la ventana activa, cerrar sin forzar y comprobar volumen y reproducción mediante una lectura posterior. |
| 3 · Agenda y tareas | Recuperar recordatorios, temporizadores y tareas desde SQLite, con recurrencias, zonas horarias y avisos. |
| 4 · Rutinas y cadenas | Editar pasos estructurados, comprobar cada permiso y devolver el resultado de cada paso incluso si otro falla. |
| 5 · Escena y ajustes | Gestionar permisos, rutinas y agenda desde QML. Presentar avisos en el avatar y respetar el modo no molestar. |
| 6 · Validación | Ejecutar la suite y comparar, con las mismas condiciones, primer fragmento, primer audio y respuesta completa. Verificar el límite de 30 FPS y el visor único. |

Un cambio que Windows ya recibió puede completarse durante una cancelación. El registro conserva el resultado observado y los pasos siguientes no se inician. Los avisos requieren que RemIA esté en ejecución. Un aviso pendiente puede recuperarse al volver a abrirlo.

## Uso

En **Ajustes → Acciones → Asistente de escritorio** se gestionan permisos, aplicaciones, alias y rutinas. El historial reciente se guarda sin destinos ni argumentos. Las confirmaciones aparecen en el centro, también al dar una orden desde la mascota. El interruptor general bloquea las escrituras. Las consultas y los avisos ya programados siguen disponibles.

- «Abre Spotify y baja el volumen al 40 %» pide confirmación para cada paso y muestra cada resultado.
- «Lista las aplicaciones instaladas» muestra el catálogo. Para abrir una aplicación del menú Inicio que aún no está autorizada, guarda su nombre exacto en Ajustes. Se conservan las aplicaciones integradas y las rutas de ejecutables configuradas. Cerrar una ventana solicita confirmación y usa el cierre normal de Windows. [Cierre de ventanas en Windows](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-close)
- «¿Qué está sonando?», «Pausa la reproducción» y «Siguiente canción» usan la sesión multimedia actual de Windows. El estado se lee tras la solicitud. Para avanzar o retroceder se exige un cambio observable en el título, artista o álbum. Las sesiones que ocultan esos datos, o pistas consecutivas con metadatos idénticos, pueden quedar sin verificar. [Sesiones multimedia de Windows](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssession)
- «Recuérdame revisar el correo mañana a las 9 cada semana», «Recuérdame apagar el horno en 5 minutos» o «Pon un temporizador de 3 minutos para el té». «Edita el recordatorio 1: cuando=mañana a las 10» y «Cancela el recordatorio 1» usan el número de la lista.
- «Crea una tarea: Revisar el informe», «Edita la tarea 2: prioridad=alta; proyecto=Web; cuando=mañana a las 17», «Completa la tarea 2» y «Elimina la tarea 2». Las tareas tienen su propia tabla en el archivo SQLite de la memoria.
- En una rutina de Gaming puedes añadir «Abre Steam», «Pon el volumen al 40 %», «Activa el modo no molestar» y «Activa el perfil Gaming». Para volver, crea otra con «Activa el perfil Equilibrado» y «Desactiva el modo no molestar». El silencio se aplica a RemIA. Las confirmaciones sensibles siguen disponibles.

La agenda usa el reloj del sistema. Puedes indicar un desfase ISO o una zona IANA con el extra existente `remia[consultas]` en Windows. Las fechas relativas se interpretan en la zona elegida o en la del equipo. Las recurrencias conservan la hora local y saltan la hora inexistente de un cambio de horario. Si vence más de una ocurrencia mientras RemIA está cerrada, se entrega un aviso y se programa la siguiente. La ventana y el diálogo muestran avisos. La bandeja depende de la disponibilidad de notificaciones del sistema. Con el modo no molestar activo, los avisos quedan en el chat y se silencia la voz. Puedes dictar las órdenes en manos libres. Las confirmaciones se aceptan desde la interfaz.

## Validación de rendimiento

Se alternaron «Hola» y «Cuéntame un chiste» con tres semillas, usando el 4B y Kokoro configurados y residentes, y una conversación nueva por turno. Se midieron seis turnos en el punto de restauración y dos pasadas de seis con el asistente. Kokoro sintetizó audio real y el banco simuló la duración de la reproducción. Se usaron copias de la configuración y servicios locales, sin concurrencia con la suite.

| Mediana | Punto de restauración | Asistente, dos pasadas |
| --- | ---: | ---: |
| Primer fragmento visible | 0,98 s | 1,01–1,16 s |
| Primer audio | 1,74 s | 1,66–1,71 s |
| Texto completo | 5,36 s | 4,93–5,07 s |
| Final de la reproducción simulada | 12,42 s | 11,73–11,88 s |

Cada turno hizo una llamada al modelo y la mediana de salida fue de 47,5 tokens en las tres pasadas. La mediana histórica de 12,27 s al primer fragmento quedó fuera del rango observado. Las muestras breves no indican una regresión clara y no identifican la causa de aquella variación. En la ventana real, con la GTX 1650, Live2D registró 30,12 FPS y mantuvo un visor activo mientras se ejecutaba una consulta controlada de tres segundos.

En Windows se verificaron con adaptadores reales la apertura y el cierre de ventanas, el volumen y la lectura de la sesión multimedia. Quedan pendientes el cambio de pista y la pausa con un reproductor físico controlado, la escucha por altavoz y el micrófono en manos libres. Los cambios de estado multimedia y los casos sin verificación tienen cobertura con respuestas controladas.

## Restauración

El punto de restauración usa el commit `7acc8ae` y el parche binario de los cambios previos en `.venv/restauracion-desktop-assistant/worktree.patch`. Para reproducirlo, extrae el commit base fuera del repositorio y ejecuta `git apply --check --unidiff-zero --recount worktree.patch` antes de aplicar el parche. El archivo de naturalidad sin seguimiento también se copió al punto de restauración. Se conservaron en su sitio la configuración, los WAV y los datos personales.
