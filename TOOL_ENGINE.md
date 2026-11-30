# RemIA · Motor de consultas

Las preguntas sobre el tiempo, el reloj, cálculos, el equipo y los recuerdos tienen una respuesta verificable. En **Ajustes → Herramientas** se pueden activar las consultas a Internet, guardar una ciudad como «Barcelona, ES», indicar una instancia SearXNG y limitar las peticiones de red. Internet empieza desactivado. La ciudad se introduce manualmente.

| Fase | Implementación | Criterio de aceptación |
| --- | --- | --- |
| 1 · Registro y detección | `MotorConsultas` registra identificador, descripción, esquema estricto, permisos, fuente, ejecución y plazo. El detector resuelve frases claras. Para intenciones acotadas con ambigüedad, `Cerebro` pide una selección JSON al proveedor y verifica la herramienta y los argumentos. | Saludo y chiste solo pasan por la charla. Una selección no ofrecida o con datos inventados se rechaza. |
| 2 · Tiempo, reloj y cálculo | Open-Meteo geocodifica ciudades y entrega tiempo actual, previsión horaria y siete días en unidades métricas con la zona de la ciudad. El reloj usa la hora local, UTC y zonas IANA. La calculadora recorre un AST con operaciones, funciones y conversiones admitidas. | Comprobar Barcelona, lluvia mañana, hora local, diferencia UTC+05:30 y 17 % de 235. Detectar fechas, expresiones y temperaturas caducadas. |
| 3 · Equipo y memoria | Reutiliza el inventario Windows y `SQLiteMemoryService`. `psutil` es un complemento para métricas compatibles. Los recuerdos muestran cuándo se actualizaron y se marcan tras 30 días. Enumerar aplicaciones requiere autorización en cada consulta y muestra sus nombres. | Identificar la GTX 1650 y la RAM en uso. Recuperar un pendiente de SQLite y verificar que se omite un título privado. |
| 4 · Web | Un adaptador para SearXNG con JSON, filtro de fecha y búsqueda segura. La lectura HTTPS extrae párrafos de páginas compatibles. Se validan todas las IP resueltas y la conexión usa una de esas IP con el nombre TLS original. Se rechazan redirecciones, credenciales en URLs, destinos privados y respuestas de más de 512 KiB. La única excepción local es el endpoint SearXNG configurado explícitamente en loopback. | Una IP privada, una redirección o un resultado inservible no generan una afirmación de éxito. Un título o párrafo recuperado solo se muestra como texto. |
| 5 · QML, escena y voz | Las consultas pasan por el trabajador de turno. El chat y el diálogo muestran herramienta, fuente o error. La voz habla el resultado estructurado y usa una frase breve para las fuentes web. Los enlaces HTTPS de fuentes se abren al pulsarlos. | Guardar permisos y límites, cancelar una consulta y revisar y limpiar el historial de la sesión. Mantener el camino de voz y el visor único. |
| 6 · Fundamentación y regresión | Las cifras, fechas, URLs y mensajes de error salen del resultado estructurado. El LLM nunca recibe párrafos web ni reformula valores. El prompt conversacional mantiene el formato breve. | Medir el tiempo al primer fragmento por separado para charla y consultas. Ejecutar regresión y documentar las comprobaciones físicas pendientes. |

## Decisiones de ejecución

- Los resultados incluyen estado, fuente, datos y timestamp de consulta. La caché meteorológica guarda la fecha original y caduca a los cinco minutos para pronósticos y a las 24 horas para geocodificación. Las condiciones con más de dos horas de antigüedad fallan de forma explícita. El seguimiento «¿Va a llover mañana?» reutiliza la ciudad del turno meteorológico.
- El límite de red cuenta peticiones HTTP, incluidas las dos de una primera consulta meteorológica. Cada consulta tiene un plazo y el motor admite hasta dos trabajadores. Cancelar descarta la respuesta inmediatamente en el turno. Una operación bloqueada en el sistema puede ocupar el trabajador hasta que venza su timeout.
- La iniciativa espontánea sigue su flujo local. Gaming permite las consultas locales. El historial de consultas guarda en RAM hasta 30 entradas con hora, herramienta y fuente. Las respuestas y argumentos no se escriben como recuerdos. Las acciones preexistentes conservan su propio historial.
- Una instalación Windows sin el extra `remia[consultas]` conserva el inventario de Windows, la hora local y los desfases UTC. Para zonas IANA en Windows instala el extra, que añade `tzdata` y `psutil`. La VRAM y los sensores aparecen cuando el equipo proporciona medidas. La lectura web admite HTML público estático. Para buscar se requiere un endpoint SearXNG con formato JSON habilitado. [Open-Meteo](https://open-meteo.com/en/docs) · [Geocodificación](https://open-meteo.com/en/docs/geocoding-api) · [API de SearXNG](https://docs.searxng.org/dev/search_api.html)

## Validación

El 30 de noviembre de 2026 se ejecutaron los turnos desde `Cerebro.responder` con configuración y SQLite temporales. Open-Meteo devolvió **11,5 °C** para Barcelona a las **22:00** locales. La petición en frío tardó 0,397 s y la previsión de lluvia del turno siguiente salió de caché en 0,001 s. El reloj local y la calculadora tardaron aproximadamente 0,001 s por consulta, y el 17 % de 235 dio **39,95**. El inventario de Windows identificó la GTX 1650 y leyó RAM y VRAM en uso. La lectura pública de Python.org funcionó. La búsqueda de un videojuego informó de que faltaba el proveedor. SQLite recuperó un proyecto de prueba con su fecha.

Las pruebas con respuestas controladas cubren errores de API, datos caducados, internet desactivado, límite de peticiones, cancelación, timeout, denegación de permisos, parámetros inválidos, redirecciones, direcciones internas y texto web con instrucciones incrustadas. También comprueban que valores como 12,7 °C y el 74 % de probabilidad llegan intactos al usuario y que el seguimiento reutiliza la ciudad.

| Primer fragmento entregado al chat | Turnos | Mediana | Llamadas a Ollama por turno |
| --- | ---: | ---: | ---: |
| Saludo y chiste, alternados con el 4B local | 6 | 12,27 s | 1 |
| Reloj y calculadora | 6 | 0,5 ms | 0 |
| Meteorología, una petición en frío y cinco aciertos de caché | 6 | 0,5 ms | 0 |

El primer turno meteorológico de ese banco tardó 0,363 s. La charla varió entre 5,52 y 54,99 s con el modelo residente. El banco anterior de naturalidad usó otras frases y condiciones. Esta muestra mide el rendimiento observado y no permite atribuir una diferencia al motor de consultas.

En una copia instrumentada de RemIA con Qt WebEngine y el avatar clásico, Live2D renderizó a **30,0 FPS** durante una consulta controlada de tres segundos. Qt presentó 31,42 FPS y mantuvo un solo visor activo. Se verificaron el indicador de fuente, la cancelación, el guardado de ajustes y la limpieza del historial.

La suite completa en Python 3.15.2 con PySide6 y WebEngine locales ejecutó 507 pruebas en 115,1 s. Aprobaron **496** y se omitieron **11**. WebEngine volvió a emitir el aviso de contexto compartido en la ejecución sin pantalla.

Quedan pendientes la búsqueda contra una instancia SearXNG de producción y probar con micrófono, altavoces y el modo manos libres físicos durante una consulta. La respuesta del servidor SearXNG y su conexión por loopback tienen cobertura de pruebas.

El punto de restauración usa el commit base `0aa3741` y el parche binario de los cambios previos guardado en `.venv/restauracion-tool-engine/worktree.patch`. El parche se puede comprobar en una copia del commit base con `git apply --check --unidiff-zero --recount worktree.patch`. Los datos personales permanecen en su sitio.
