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
