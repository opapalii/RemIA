# RemIA 2.0 · Character Life

El personaje interpreta un papel de ficción. Su energía describe el ritmo de la escena. Nunca necesita compañía, atención ni cuidados del usuario. El punto de restauración completo es `27edd2e`, en la rama local `codex/restauracion-character-life`. Para consultarlo por separado, usar `git worktree add --detach ../RemIA-base 27edd2e`. Los datos y modelos locales se conservan por separado.

| Fase | Integración y decisión | Criterio de aceptación |
| --- | --- | --- |
| 1 · Personaje | EventBus síncrono en el hilo de Qt recibe turnos, fases y pautas. Motor Python con reloj monotónico, contexto categórico acotado y una fila SQLite opcional. | Dos sesiones recuperan el estado. La espera relaja los valores. Una ráfaga de eventos nunca rebasa sus límites. Cero llamadas a Ollama para simular el personaje. |
| 2 · Diálogo | Una escena QML consume el mismo modelo de conversación y las frases de TTS. El compositor y el historial siguen disponibles. | Alternar modos durante una respuesta, avanzar el texto y dictar sin perder contenido ni duplicar audio. |
| 3 · Live2D | Resolver intención semántica contra parámetros, expresiones, zonas y movimientos del modelo cargado. La pauta de voz tiene prioridad. | Probar las nueve variantes con mirada, Tap, boca y clips ausentes. Ninguna recarga por cambio de emoción. |
| 4 · Iniciativa y entorno | Temporizador de baja frecuencia y reglas locales. Inactividad dentro de RemIA. Lecturas de entorno optativas. Bloquear propuestas durante voz, escritura, pantalla completa o concentración. | Una propuesta sin respuesta queda en silencio. Cancelación inmediata y cero generaciones de fondo. |
| 5 · Continuidad | Extender recuerdos y resúmenes de SQLite con tipos episódicos y recuperación selectiva. La memoria del usuario se administra aparte del estado ficticio. | Reabrir una base antigua, deduplicar proyectos y pendientes, consultar, corregir, borrar y apagar la recuperación. |
| 6 · Escritorio | Reutilizar Mascota y su bandeja, bocadillo y suspensión. Persistir geometría por monitor, recuperar el acceso tras activar click-through. | Alternar centro, vestuario y escritorio con un solo modelo activo. Recuperar una posición válida tras desconectar un monitor. |
| 7 · Estabilidad | Repetir la suite y el banco Qt existente en copias aisladas. Comparar CPU de procesos, RAM, VRAM global, FPS presentados y tiempo hasta primer audio. | Registrar condiciones, muestras y caídas individuales. Conservar D3D11 y verificar una sesión prolongada y cancelaciones consecutivas. |

Los trabajadores de voz y generación notifican al controlador por señales Qt. El motor recibe eventos ya entregados al hilo gráfico. Las decisiones del personaje solo afectan a su interpretación. Los permisos y las herramientas siguen bajo el control de sus servicios. Las dependencias externas de la escena siguen siendo PySide6 y los recursos Live2D locales. El motor y su persistencia usan la biblioteca estándar.

### Validación de la fase 1

Suite en la raíz con Python 3.15 y Qt: 469 aprobadas y 11 omitidas; se ejecutó además la nueva integración gráfica junto con las tres pruebas del motor. En la copia de referencia bajo una carpeta oculta, la búsqueda segura rechazó la raíz temporal de su propia prueba. La misma prueba pasó desde la raíz normal. WebEngine avisó de un contexto compartido en la suite sin pantalla.

En la GTX 1650, las nueve variantes cargaron con Direct3D 11. Qt presentó entre 29,82 y 30,30 FPS antes y entre 29,70 y 30,33 después (muestras breves). En la primera carga clásica, antes → después: 486 → 487 ms, CPU de un núcleo 40,6 → 30,4 %, RAM del árbol Qt 374,2 → 374,3 MiB y VRAM global 1172 → 1178 MiB. Se verificaron boca y expresión con envolvente sintética. En seis turnos de texto fijo con Kokoro residente y altavoz simulado, la mediana al primer audio fue 0,845 → 0,865 s. Estas diferencias pequeñas en muestras breves no establecen una tendencia.

### Validación de la fase 2

Con el modelo configurado, el centro abre la escena. **Historial** muestra el chat y **Escena** vuelve al diálogo. La elección se guarda en la configuración local. La mascota cede el visor mientras se muestra la escena y lo recupera al cerrar el centro. En una ventana Qt real se alternaron escritorio y escena, se cargaron nueve variantes y se comprobó el texto de una frase de voz simulada. Los ocho cambios posteriores a la primera carga tardaron entre 95 y 121 ms. La prueba comprobó un visor listo en el centro y ninguno en la mascota, y la situación inversa al cerrar. Se repitieron 26 pruebas gráficas y del personaje después de corregir el diálogo inicial vacío.

### Validación de la fase 3

Se ejecutó un toque central desde QML en cada una de las nueve variantes y se comprobó la llegada de la respuesta al diálogo. Con áreas declaradas se consulta el hit-test del modelo; sin ellas se usa su rectángulo y el gesto corporal disponible. No se asignan regiones de cabeza ficticias. El banco WebGL presentó entre 29,68 y 30,38 FPS en las nueve primeras cargas a 30 FPS. La prueba gráfica cubre el bloqueo de clics repetidos y de clics durante un turno.

### Validación de la fase 4

Las propuestas se habilitan en Ajustes → Avatar. Las frecuencias frecuente, normal y espaciada requieren 3, 10 y 25 minutos de inactividad en RemIA. Hay un máximo de tres por sesión. Tras una propuesta se espera un turno del usuario y se descarta visualmente al escribir, al iniciar una acción o pasados 15 segundos. El personaje usa reglas locales y lee hora, día, batería y carga solo con sus respectivas opciones. La reacción al cambio de ventana usa únicamente su identificador efímero y requiere permiso. El modo Gaming conserva su permiso independiente.

### Validación de la fase 5

La prueba de continuidad guardó un pendiente dos veces, reabrió SQLite, retomó el tema sin inferencia, lo corrigió y lo eliminó. Al apagar los episodios se comprobó su exclusión de la recuperación contextual. Los episodios solo se guardan por petición explícita y se recuperan dentro del presupuesto del prompt existente. El estilo felino se puede desactivar y los intereses narrativos se pueden restablecer desde Ajustes → Avatar.

### Validación de la fase 6

La prueba de Windows desplazó la mascota a (80, 65), leyó esas coordenadas de una configuración temporal, ocultó y reactivó la ventana y recorrió nueve modelos con un solo visor listo. Una prueba de geometría cubre el monitor izquierdo, las coordenadas inválidas y el recorte cuando se reduce el área disponible. La suite de memoria detectó una regresión en las preguntas «qué recuerdas sobre». Se recuperó su ruta conversacional anterior manteniendo «¿Dónde lo dejamos?» como consulta local de pendientes.

### Validación de la fase 7 · GTX 1650

La suite final ejecutó 489 pruebas con Python 3.15 y PySide6 en 112,3 s. Aprobaron 478 y se omitieron 11. Una pasada con los bancos de GPU en paralelo excedió por 7 ms el límite de 1,7 s del solapamiento de voz. La ejecución aislada pasó sin modificar ese límite. Se comprobó además que un evento de audio de un turno antiguo no abre ni cierra la boca del turno actual.

El banco Qt cargó los mismos nueve modelos desde disco, primero con el código de restauración y después con el nuevo. Las dos pasadas usaron aceleración Direct3D 11, el mismo tamaño de ventana, un objetivo de 30 FPS y muestras breves. Los FPS corresponden a fotogramas presentados por Qt. El tiempo de carga termina al aparecer el primer fotograma de cada variante.

| Variante | FPS anteriores | FPS finales | Carga final |
| --- | ---: | ---: | ---: |
| Clásica | 30,24 | 30,03 | 545 ms |
| Niña | 30,16 | 29,84 | 103 ms |
| Verano | 29,95 | 30,28 | 121 ms |
| Pijama | 29,91 | 30,20 | 106 ms |
| Ogro | 29,79 | 29,89 | 103 ms |
| Ogro, variante | 29,97 | 30,20 | 104 ms |
| Inexpresiva | 30,22 | 30,14 | 103 ms |
| San Valentín | 29,94 | 29,88 | 104 ms |
| Navideña | 30,40 | 29,90 | 91 ms |

En la primera carga clásica, el tiempo pasó de 873 a 545 ms. La muestra breve registró 41,4 → 93,1 % de un núcleo lógico, 369,3 → 374,3 MiB en el árbol Qt y 1006 → 933 MiB de VRAM global. El coste de CPU varió entre ejecuciones. El intervalo p95 de presentación final osciló entre 46,7 y 47,2 ms. La media próxima a 30 FPS admite fotogramas individuales más lentos.

Tras diez recargas se observaron cuatro programas WebGL compartidos y una textura del avatar activo. Al descargar el último modelo se liberaron sus búferes y su textura. En otra ejecución de 38 muestras de seis segundos, la RAM del árbol Qt subió de 453 a 868 MiB, con niveles cercanos a 862–868 MiB en el tramo final. La ventana quedó en segundo plano y suprimió todas las propuestas. El banco que exigía ver una propuesta falló en esa condición. Una repetición con el foco controlado comprobó una aparición y una retirada con los temporizadores acortados.

Con foco efectivo en la plataforma Qt sin pantalla y temporizadores de producción, una propuesta apareció a los 179,9 s de observación, desapareció a los 194,9 s y dejó detenido el temporizador de iniciativa hasta recibir otro turno.

Con texto fijo y Kokoro residente, la mediana al primer audio de seis turnos fue de 0,874 s en la referencia y 0,734 s con Character Life. La primera frase en frío tardó 8,637 y 6,993 s respectivamente. La mediana de tres transcripciones con Whisper residente fue de 0,506 y 0,511 s. La reproducción se simuló, la síntesis y la transcripción se ejecutaron en los motores locales. En SQLite temporal se guardó un proyecto ficticio llamado Farol. Una instancia temporal del modelo 4B de Ollama recuperó ese nombre en una respuesta real en 15,45 s.

### Coste de la ventana completa

Como contraste con las muestras de carga del visor, se midió también la **ventana completa** con la variante clásica y una respuesta fija. Se tomaron cinco intervalos consecutivos de cuatro segundos con cada versión, sin voz ni generación en curso.

| Mediana en ventana | Versión de restauración | Character Life |
| --- | ---: | ---: |
| FPS presentados | 30,30 | 30,14 |
| CPU del árbol Qt, porcentaje de un núcleo | 37,1 % | 35,8 % |
| RAM del árbol Qt | 497,7 MiB | 496,0 MiB |
| VRAM global | 669 MiB | 675 MiB |

### Comprobaciones con los dispositivos del usuario

1. Abre `iniciar_rem_grafica.bat`. Si aparece la mascota, abre su menú y elige **Abrir chat**. Pulsa **Escena**, envía una pregunta y pulsa **Mostrar todo** mientras aparece el texto. **Historial** debe mostrar el turno completo.
2. En **Ajustes → Sistema** selecciona el micrófono físico. En **Voz** activa la salida y selecciona el motor que quieras escuchar. Pulsa **Hablar**, dicta una frase y comprueba que el texto de la escena y la boca acompañan a la frase reproducida. Repite con **Manos libres** y cancela con Escape. La prueba automática de latencia usa audio de muestra y un reproductor simulado.
3. Para probar con un juego real, activa **Pausar a pantalla completa** desde el menú de la mascota y entra en pantalla completa. Comprueba que se oculta y que regresa al salir. Para verificar un cambio físico de monitor, arrastra la mascota al segundo monitor, cierra RemIA desde la bandeja, desconecta ese monitor y vuelve a abrirla.
4. Para una prueba de uso prolongado, abre **Rendimiento y diagnóstico**, anota RAM y VRAM tras el calentamiento y vuelve a medir al cabo de una hora con el mismo modelo. El banco automatizado cubre minutos y ciclos de recarga. La VRAM del panel incluye otros procesos.
