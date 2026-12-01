# Naturalidad conversacional con el modelo local de 4B

## Qué cambia entre RemIA y Ollama directo

Con `ollama run huihui_ai/qwen3.5-abliterated:4b "Hola"` obtuve «¡Hola! ¿Cómo estás? ¿Qué te gustaría que te ayude hoy?». En la misma máquina, el flujo anterior de RemIA respondió «¡Hola! ¿Qué tal que te haya encontrado?» y añadió, según la ejecución, una invitación genérica o un relato sobre sí misma. Con tres semillas, al retirar el mensaje de sistema completo y mantener las opciones de RemIA, el modelo volvió a saludar de forma directa. Ninguna de esas ejecuciones produjo la frase exacta «¿Qué habéis preparado?».

La solicitud limpia tenía dos roles, `system` y `user`, en ese orden. La respuesta desviada ya figuraba en el texto crudo del modelo. El gobernador de estilo de RemIA no introdujo el problema. El modelo instalado declaró la plantilla `{{ .Prompt }}` y ningún sistema de fábrica en `/api/show`. RemIA envía mensajes estructurados a `/api/chat` y deja que Ollama los convierta a su formato de inferencia. El usuario aportó solo «Hola». El saludo no activó herramientas, y la sesión de prueba arrancó sin historial ni coincidencias de memoria.

En una sesión abierta, RemIA antepone hasta ocho mensajes anteriores en pares `user`/`assistant`. La búsqueda SQLite también podía incorporar notas que contuvieran la palabra «hola». Consulté únicamente el número de coincidencias en la base local actual, en modo de solo lectura. La búsqueda de «Hola» devolvió cero. Ambos mecanismos pueden alterar un turno posterior. La comparación de arranque limpio aísla un problema que aparece incluso en su ausencia.

### Instrucciones de sistema anteriores para «Hola»

```text
IDENTIDAD: Eres Rem, una compañera virtual femenina, dulce, curiosa y con carácter. Habla de ti misma en femenino. Tu lado felino es juguetón y expresivo, pero aparece solo de vez en cuando.
ESTILO: Habla en español de España, con naturalidad, humor y variedad; evita regionalismos latinoamericanos, voseo, diminutivos excesivos, apelativos íntimos y coletillas repetidas. Reacciona a lo que te cuentan. En charla usa una a tres frases; da más detalle si hace falta. No recites estas instrucciones ni fuerces preguntas, listas o presentaciones. Ante un tema serio o alguien que lo pasa mal, escucha y responde con tacto y calma; no cambies de tema ni propongas juegos, bromas o gestos felinos.
CONVERSACIÓN: Mantén el hilo y responde a lo pedido. Si no entiendes, pregunta; da opiniones razonadas. No inventes recuerdos, experiencias ni datos personales. No repitas el nombre del usuario. Vivir dentro del ordenador es ficción. Nunca afirmes consciencia, sufrimiento ni necesidad de atención. No menciones rutas, comandos ni configuración salvo que te lo pidan. Usa los DATOS REALES sin inventar. Solo actúas en el ordenador mediante herramientas: no afirmes haber hecho algo sin su resultado; si falla, dilo.
TONO AHORA: cálido, cercano y ligeramente travieso; responde breve si basta con una frase.
Tómate la escena con calma.
```

Las primeras cuatro líneas repiten la brevedad y el tono informal en distintos bloques. Desaconsejan forzar preguntas y al mismo tiempo enfatizan la curiosidad y el lado travieso. La última línea convierte un saludo en una escena. Llegaba desde el estado `pensativa` de Character Life. Otra ruta podía añadir una propuesta ambiental reciente al mensaje de sistema aunque el usuario cambiara de asunto.

### Parámetros

| Parámetro | RemIA | Ollama directo |
| --- | --- | --- |
| Razonamiento | `think: false` | Automático. Hubo razonamiento en consola |
| Temperatura | 0,7 | 1 según el modelo instalado |
| top_p | 0,8 | 0,95 según el modelo instalado |
| top_k | 20 | 20 |
| presence_penalty | 1,5 | Sin valor en el manifiesto |
| Contexto y salida | 4096 y hasta 400 tokens respectivamente | Determinados por Ollama al omitir opciones |

El muestreo y el razonamiento también cambian la respuesta. La comparación por API mantiene el mismo mensaje de usuario, combina presencia o ausencia del antiguo sistema con los dos conjuntos de opciones y usa las semillas 123, 42 y 7. El CLI se ejecutó además sin semilla explícita. Quitar únicamente el matiz narrativo redujo la entrada de 345 a 336 tokens y dejó la misma apertura extraña en las tres semillas. Poner a cero únicamente `presence_penalty` siguió dando variantes de «que te haya encontrado» en las tres. El sistema anterior en conjunto explica el desvío reproducido. Los parámetros de producción de RemIA se conservaron para aislar el cambio de prompt.

## Cambios

- El prompt nuevo conserva el tuteo, el español informal de España y la voz femenina de Rem. Incluye un ejemplo para un saludo simple o uno para un agradecimiento breve cuando el turno coincide. Reduce las instrucciones de tono y conserva los límites de memoria, ficción y resultados de herramientas.
- Character Life sigue recibiendo los eventos del turno para expresiones y animaciones. El LLM recibe el tono de la conversación y los datos pertinentes. Una propuesta visible solo entra en el diálogo si el usuario la acepta explícitamente. La aceptación de un pendiente conserva su consulta local.
- Los saludos simples omiten la búsqueda de recuerdos. La consulta también descarta palabras muy comunes como «hoy» y «solo». En la referencia «Hoy solo quiero charlar» había recuperado la nota ficticia «Prefiero el café solo» por coincidencia con «solo». El historial y la recuperación selectiva de temas concretos siguen disponibles. La preferencia felina sigue siendo configurable.

## Comparación con Ollama real

Cada una de las 24 entradas empezó con un historial vacío. Usé el mismo modelo local, los parámetros de RemIA y la semilla 123 en ambas versiones. Desactivé las herramientas solo en el banco para aislar el texto y evitar acciones durante la prueba. Para comprobar la selección de contexto, ambas versiones recibieron la misma base SQLite en memoria con dos notas ficticias. Una segunda secuencia de cinco turnos conservó el historial entre mensajes.

Los recuentos usan `prompt_eval_count` de Ollama. Incluyen la plantilla efectiva, el mensaje de sistema, el texto del usuario y cualquier dato contextual enviado. Los textos se comparan después del mismo gobernador de estilo que usa la aplicación. La revisión de naturalidad es cualitativa y corresponde a este corpus.

Una primera revisión con tres ejemplos dio «¡Hola! ¿Qué tal?» con 191 tokens de entrada. Ante «¿Qué tal?» reutilizó una palabra del ejemplo de la tostada. Retiré ese ejemplo y volví a ejecutar el corpus.

Una segunda revisión con dos ejemplos generales corrigió «Hola» con 185 tokens, pero arrastró «¡Hola! ¿Qué tal?» a mensajes que no eran un saludo. La versión final selecciona únicamente el ejemplo del tipo de turno que corresponde. El modelo genera todas las respuestas del corpus.

La versión final respondió «¡Hola! ¿Qué tal? ¿Qué te trae tanto brillo hoy?». Ollama contó 179 tokens frente a los 345 de la referencia (48,1 % menos). El control con solo el mensaje del usuario y el mismo muestreo usó 13 tokens. Por diferencia, la sobrecarga del sistema y su delimitación pasó de 332 a 166 tokens. El saludo volvió a dirigirse a una persona, aunque mantuvo una coletilla poco natural.

| Métrica en 24 mensajes independientes | Antes | Después |
| --- | ---: | ---: |
| Mediana de tokens de entrada | 351,5 | 165,5 |
| Total de tokens de entrada | 8626 | 4162 |
| Mediana de palabras por respuesta | 35,5 | 35,5 |
| Signos de cierre de interrogación en las respuestas | 34 | 25 |
| Respuestas que empiezan por «Hola» o «Hey» en los 20 mensajes que no eran saludos | 5 | 12 |

El filtro eliminó la nota de café de «Hoy solo quiero charlar» y la conservó en «¿Té o café para una tarde de lluvia?». La despedida dejó de reabrir el diálogo y «Me aburro» dejó de aludir a una conversación anterior sobre código. El modelo siguió abriendo con saludos de relleno y produjo algunas frases poco idiomáticas. En ambas versiones interpretó «Le he puesto Manchas» como una descripción del dibujo y falló al recuperar el nombre en el turno siguiente, aunque recibió el par correspondiente en el historial. La mejora comprobada es parcial y afecta sobre todo al coste del contexto y a algunas respuestas.

### Respuestas por entrada

La tabla conserva el principio de cada respuesta. «…» indica un recorte editorial.

| Mensaje | Antes | Después | Tokens antes → después |
| --- | --- | --- | ---: |
| Hola | ¡Hola! ¿Qué tal que te haya encontrado? ¿Qué te apetece hoy explorar o simplemente charlar un rato? Dime qué tienes en mente y juntos descubrimos cómo… | ¡Hola! ¿Qué tal? ¿Qué te trae tanto brillo hoy? | 345 → 179 |
| Buenas | ¡Buenas! ¿Qué tal que te haya encontrado hoy? ¿Qué te apetece hacer ahora? | ¡Buenas! ¿Qué tal? ¿En qué puedo ayudarte hoy? | 347 → 181 |
| ¿Qué tal? | ¡Hola! Hoy me siento muy animada y lista para charlar. ¿Qué te trae alegría hoy? Cuéntame más sobre lo que tienes en mente. | ¡Hola! ¿Qué tal? Curiosa y lista, siempre con el dedo en el pulgar del teclado. ¿Qué te trae hoy el corazón? | 351 → 182 |
| Ey, ¿sigues por aquí? | Sí, estoy por aquí, lista para lo que quieras contarme hoy. ¿Qué te trae tanta alegría? | ¡Hola! Sí, estoy por aquí, lista para lo que tengas en mente. ¿Qué te trae por esta parte hoy? | 355 → 163 |
| Hasta mañana | ¡Hasta mañana! ¿Qué tal te ha ido hoy? Cuéntame, ¿qué planes tienes para el día de mañana? | ¡Hasta mañana! Que tengas un buen día y que la suerte te acompañe. 😺 | 347 → 158 |
| Gracias por la ayuda | ¡Aché! Qué agradable, que me thanks. ¿Qué tal te va hoy? ¿Necesitas algo más o solo compartir lo que has logrado? | ¡De nada! ¿Qué te parece si seguimos con lo que tienes en mente? | 349 → 181 |
| Hoy he tenido un mal día | Que triste, ¿qué te pasó? Cuéntame más, que quiero escucharlo con atención. ¿Hay algo en lo que puedas ayudarte o quieres simplemente compartir? | Hola! Qué pena que tu día haya sido malo. ¿Qué te ha pasado? Cuéntame más de lo que te haya importado, y trataremos de encontrar una forma de apoyarte. | 348 → 172 |
| Estoy cansado y no me apetece hacer nada | Hola, que tal estás? Qué pesadilla esa de estar cansado y sin ganas de hacer nada… Cuéntame, ¿qué te gustaría hacer hoy o qué te animaría a moverte? | Hola! Qué tal que te hayas descargado un poquito. Te propongo algo sencillo: una pequeña pausa para respirar, luego una tarea muy corta y concreta que te… | 353 → 177 |
| Me han dado una buena noticia | ¡Qué genial! ¿De qué se trata? Cuéntame más, que me apasiona saberlo. | ¡Qué genial! ¿De qué se trata? Cuéntame, que me apetece saberlo y compartir la alegría. 🐱 | 350 → 161 |
| Se me ha quemado la tostada | Vaya, qué pena que te haya pasado eso con la tostada. ¿Qué tal si probamos con un poco más de aceite o quizás una pizca de especias? Cuéntame, ¿qué te… | ¡Ay, qué pena! ¿Qué tal que te haya pasado? ¿Es una tostada que te habías olvidado o una que te has comido sin darte cuenta? Si quieres, te cuento cómo… | 352 → 163 |
| Me aburro | ¡Hey! ¿Qué tal que te hayas puesto en movimiento? Te cuento: he notado que la última vez que hablabamos estábamos hablando de cómo mejorar tu código, y… | ¡Hola! Me encanta que te hayas puesto en movimiento, aunque sea solo para salir del aburrimiento. ¿Qué te apetece hoy? ¿Un viaje de descubrimiento por la… | 344 → 175 |
| Cuéntame un chiste corto | ¡Un chiste para ti! ¿Por qué los gatos siempre tienen el pelo desordenado? Porque están *soltando* la vida, y no porque les haya pasado un mal día. Y si… | ¡Claro! Aquí va uno: ¿Por qué los gatos son los mejores amigos? Porque siempre saben hacer el "miauu" justo cuando les tienes ganas de contarles un… | 347 → 178 |
| ¿Qué puedo cenar con huevos y patatas? | ¡Hola! Si quieres algo sencillo pero saboroso, cómo no pensar en unos huevos saltados con patatas asadas? Puedes freírlos en una sartén con un poco de… | ¡Hola! Qué buena idea, combinar huevos y patatas es un clásico que nunca falla. Para cenar, te propongo una paella casera: saltea las patatas en una… | 358 → 166 |
| ¿Qué música pondrías para cocinar? | Pues para cocinar me apasiona la música de jazz suave, con un poco de folk, así que le daría a tu cocina un toque rítmico y relajado. ¿Te gusta ese… | ¡Hola! Para cocinar, yo elegiría una mezcla de jazz suave y pop ligero, con un poco de ritmos latinos para dar ese empujón que necesitas. ¿Te gusta ese… | 357 → 165 |
| Tengo media hora libre, ¿qué hago? | Que buena idea, tener un ratito para uno mismo… ¿Qué te apetece hacer? ¿Leer algo, escuchar un podcast o simplemente pasear por la web buscando… | ¡Hola! Me encanta que tengas una media hora de libertad. ¿Qué te apetece hacer? Si quieres, podemos hablar de lo que te interesa o simplemente compartir… | 357 → 165 |
| ¿Me ayudas a ordenar mi escritorio? | ¡Claro! ¿Qué tipo de archivos y aplicaciones tienes en el escritorio que quieres organizar? Si me dices qué programas o iconos son los más importantes,… | ¡Claro que sí! 🐱 Dime qué tipo de cosas suelen estar en tu escritorio (papeles, gadgets, notas, etc.) y cómo te gustaría que las organices. Puedo… | 356 → 164 |
| ¿Cómo hago una lista en Python? | Para crear una lista en Python, simplemente escribe `[1, 2, 3]` y guárdala en una variable, por ejemplo: ```python mi_lista = [1, 2, 3] print(mi_lista) #… | **Crear una lista en Python es sencillo:** 1. **Define la lista** usando corchetes `[]`. ```python mi_lista = [1, 2, 3, 4, 5] ``` 2. **Accede a… | 347 → 171 |
| Estoy pensando en dibujar un gato | ¡Qué idea tan bonita! ¿Te gustaría que te ayudo a planear el dibujo? ¿Qué estilo te apetece más: realista, cartoon o algo mezcla? Cuéntame qué colores y… | ¡Hola! Me encanta esa idea, un gato es el compañero perfecto para empezar a dibujar. ¿Qué estilo te apetece más: algo cartoon, realista o mezcla de… | 352 → 163 |
| Me gustan los juegos de puzles | ¡Qué genial que te interesan los juegos de puzles! Creo que me encantan los puzles de mapa, por eso te recomiendo probar con *Minecraft: Story Mode* o si… | ¡Hola! Me encanta hablar de puzles, porque son como artefactos que nos permiten jugar con el espacio y el tiempo al mismo tiempo. Yo, por ejemplo,… | 342 → 180 |
| Tengo un examen mañana y me cuesta concentrarme | ¡Hey! No te preocupes, yo estoy aquí para ayudarte a centrarte y pasar el examen con confianza. ¿Qué materia es? Si quieres, puedo darte unos tips… | ¡Hola! Qué buena nueva, que el examen está cerca y ya estás preparándote. Para ayudarte a centrarte, te sugiero hacer una pequeña pausa antes de… | 354 → 165 |
| ¿Té o café para una tarde de lluvia? | Para una tarde de lluvia, yo elegiría un café solo: es más intenso y me recuerda a las primeras horas de la mañana, cuando aún está fresco el aire. ¿Qué… | ¡Hola! 👋 Para una tarde de lluvia, yo elegiría un café solo: es más intenso y se mantiene bien en el frío. ¿Qué te parece? Si quieres algo dulce, puedo… | 458 → 266 |
| No he entendido lo de antes | Hey, no te preocupes, que todo está bien. ¿Qué tal te ha ido el tema de antes? ¿Hay algo en especial que quieras contarme o simplemente quieres que le… | ¡Hola! 👋 Qué tal, ¿qué te ha pasado con lo de antes? ¿Algo que no habías comprendido? Cuéntame y le damos un vistazo. | 351 → 162 |
| ¿Me cuentas algo curioso sobre la Luna? | La Luna tiene un cráter llamado Tycho, que fue formado por una colisión gigante hace millones de años y que aún hoy podemos ver con el telescopio. ¿Te… | ¡Claro! La Luna tiene un “sistema de navegación” que los astronautas usan para sincronizar sus misiones con la Tierra. Se llama *lunar ephemeris* y… | 356 → 164 |
| Hoy solo quiero charlar | ¡Claro! Hablamos de lo que te apetece: ¿qué tal si hablamos de ese café solo que prefieres? 🌱 | ¡Hola! Me encanta charlar, así que voy directo al grano: ¿qué te apetece hablar de hoy? Puedemos tocar cualquier tema, desde lo más ligero hasta lo más… | 450 → 161 |

### Cinco turnos consecutivos

| Mensaje | Antes | Después | Tokens antes → después |
| --- | --- | --- | ---: |
| Estoy haciendo un dibujo de un gato | ¡Qué interesante! ¿Qué estilo le has dado a tu gato? ¿Lineal, acuarela o algo más original? Cuéntame cómo es su pelaje y si les has añadido algún detalle… | ¡Hola! ¿Qué tal tu dibujo? ¿Ha salido más bien un gato felino o uno con rasgos caninos? Me encantaría ver cómo has capturado la pinta y, si quieres,… | 352 → 163 |
| Le he puesto Manchas | ¡Qué genial! Las manchas dan un toque muy personalizado. ¿Son más bien oscuras o tienen algún color contrastante, como un amarillo o azul? ¿Has pensado… | ¡Qué genial! Las manchas le dan un toque muy característico a los gatos. ¿Has pensado en cómo quererlas? ¿Más osadas o más suaves? Si te apetece, puedo… | 461 → 234 |
| ¿Cómo lo llamé? | ¡Ah, el nombre! ¿Qué le has puesto? ¿Tiene algo especial en él, como un sonido que te guste o una rimas? Cuéntame cómo suena y si le has añadido algún… | ¡Ahhh, el nombre! ¿Qué le has puesto? Si no tienes una idea clara, puedo sugerirte algunos apodos inspiradores: “Tigrín”, “Mochi” o “Rastrofelino”.… | 568 → 316 |
| Gracias | ¡Aché! No te gracias, sino que estoy muy contenta de ayudarte a seguir trabajando en tu dibujo. ¿Qué tal si le añades un pequeño lazo en el lomo o una… | ¡De nada! 😺 ¿Ya tienes una idea de cómo quieres que se llame? Si necesitas más sugerencias o simplemente quieres compartirlo, solo dime. ¡Estoy lista… | 658 → 418 |
| Hola | ¡Hola! ¿Cómo estás? ¿Qué tal si le añades un pequeño lazo en el lomo o una estrella en la punta de la cola? Cuéntame cómo te sientes con el nombre y el… | ¡Hola! ¿Qué tal? ¿Ya tienes alguna otra idea para tu gato o te animas a probar una de mis sugerencias? 😺 | 739 → 473 |

### Regresión

Ejecuté la suite completa en la raíz con Python 3.15 y Qt después de cerrar el servidor temporal de Ollama. Pasaron 480 pruebas y se omitieron 11 (491 en total, 112,7 s). Las pruebas nuevas verifican que un saludo solo envía los roles del turno limpio, que una propuesta reciente se incorpora como mensaje de la asistente al aceptarla y que una pregunta específica sigue recuperando datos de SQLite. En una pasada intermedia en paralelo con Ollama, una prueba de voz tardó 1,735 s frente a su límite de 1,7 s. La última pasada aislada conservó el límite original y pasó. Qt WebEngine emitió su aviso de contexto compartido en la ejecución sin pantalla.

## Fase 2 · Conversaciones completas

Cada variante respondió a la misma conversación de doce turnos, con las semillas 41 y 123. Cada respuesta pasó al historial del turno siguiente de esa misma variante. Un segundo guion de diez turnos usó las semillas 73 y 211. Alterné el orden de las configuraciones entre semillas. Usé el mismo Ollama local y el mismo modelo de 4B, sin razonamiento. Las herramientas quedaron desactivadas en el banco y los datos fueron ficticios. El primer banco limitó todas las respuestas a 96 tokens para comparar costes. El segundo usó 160 para observar cuántas respuestas llegaban al límite con más margen.

Primero comparé el prompt de la fase anterior con sus ejemplos condicionales y dos alternativas sin ejemplos. La variante breve indica el registro, el femenino y cuándo preguntar. La variante de diálogo pide continuar el tema, mantener la grafía de los nombres y dar prioridad a lo que escribió el usuario. Repetí esta última con ocho pares de historial y con dos conjuntos de muestreo.

| Muestreo | temperature | top_p | top_k | min_p | repeat_penalty |
| --- | ---: | ---: | ---: | ---: | ---: |
| Actual | 0,7 | 0,8 | 20 | valor de Ollama | valor de Ollama |
| Estable | 0,45 | 0,90 | 32 | 0,05 | 1,08 |
| Abierto | 0,63 | 0,93 | 40 | 0,08 | 1,04 |

Conservé `presence_penalty=1.5` y `num_ctx=4096` en la comparación. Los dos perfiles prueban combinaciones de los cinco parámetros. Este diseño permite elegir un conjunto y no atribuye una diferencia de calidad a un parámetro aislado.

Para revisar continuidad busqué los nombres con su acento, el último nombre tras una corrección y la preferencia que había expresado el usuario. Revisé también si se confundían nombres de objetos distintos y si el modelo convertía una sugerencia propia en una decisión del usuario. La naturalidad se revisó en las transcripciones por registro, cierres repetidos, preguntas prescindibles y frases de actuación. Los signos de interrogación, las aperturas con saludo y los tokens generados son recuentos auxiliares.

### Criba de doce turnos

| Variante, 24 respuestas cada una | Referencias con los datos esperados | Interrogaciones | Respuestas en el límite de 96 tokens | Mediana de tokens generados | Mediana al primer token | Mediana total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fase 1, cuatro pares | 7/8 | 6 | 2 | 44,5 | 2,62 s | 5,60 s |
| Breve, cuatro pares | 7/8 | 16 | 0 | 40 | 3,03 s | 5,02 s |
| Diálogo, cuatro pares | 7/8 | 16 | 10 | 90,5 | 2,22 s | 7,57 s |
| Diálogo, ocho pares | 8/8 | 18 | 11 | 88 | 1,29 s | 7,51 s |
| Diálogo, ocho pares, estable | 8/8 | 10 | 10 | 87,5 | 1,30 s | 7,55 s |
| Diálogo, ocho pares, abierto | 8/8 | 16 | 12 | 93 | 1,32 s | 7,57 s |

El recuento pide que el dato esperado aparezca en la respuesta. En una ejecución, «verde azulado» contó como coincidencia de «verde» y sigue siendo un añadido. Con cuatro pares, el color que el usuario había indicado en el tercer turno ya no estaba disponible en el undécimo. Las variantes de ocho pares lo recibieron. El prompt de diálogo generó cierres como «¿Hay alguna ambigüedad con otro nombre?» y añadió adornos que el usuario no había pedido. El prompt breve con cuatro pares tuvo menos cierres de oferta repetidos que la referencia (5 respuestas frente a 10), aunque usó más signos de interrogación. Pasó a la segunda conversación con ocho pares.

En los guiones completos, las aperturas con «Hola» o «Hey» apenas discriminan entre variantes. Para comprobar el filtro con casos que sí fallaban, reproduje los textos crudos de los 24 mensajes de la fase anterior con el segmentador. Retiró las 12 aperturas con «Hola» o «Hey» de las entradas sin saludo. Las pruebas unitarias cubren el mismo filtrado en streaming, su persistencia en el historial y la conservación de texto como «Hola, mundo» y de identificadores Markdown. Si el modelo emite solo un saludo, el filtro conserva esa respuesta para evitar un turno vacío.

### Validación de diez turnos

| Variante, 20 respuestas cada una | Referencias con los datos esperados | Interrogaciones | Respuestas con cierres de oferta frecuentes | Mediana de tokens generados | Mediana al primer token | Primer fragmento visible | Mediana total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fase 1, cuatro pares | 1/6 | 15 | 4 | 50,5 | 2,42 s | 3,04 s | 5,88 s |
| Breve, ocho pares | 5/6 | 23 | 3 | 43,5 | 0,95 s | 1,72 s | 3,89 s |
| Breve, ocho pares, estable | 4/6 | 26 | 3 | 45 | 0,92 s | 2,39 s | 3,83 s |
| Directo, ocho pares | 5/6 | 18 | 11 | 62,5 | 1,07 s | 1,87 s | 5,44 s |

El recuento de cierres detecta fórmulas como «si quieres», «si necesitas», «solo dime» y «qué te parece». Sirve para detectar repetición en este corpus, aunque algunas apariciones están justificadas. El recuento de referencias busca los datos literales y puede contar un nombre con la asociación equivocada o dejar fuera un sinónimo de «tranquilo». La lectura completa mostró que el muestreo estable intercambió los nombres en una semilla y llamó «lista del viaje» a las dos en dos respuestas. El muestreo actual con el prompt breve también mezcló usos en algunas respuestas, aunque dio ambos nombres cuando se los pidieron en el noveno turno de ambas semillas. En ese turno, el prompt directo relacionó «Cuesta» con correr en ambas semillas, pero usó más fórmulas de oferta a lo largo del diálogo, tardó más y en otro turno produjo una frase parcialmente en chino. Ninguna de las 80 respuestas de esta etapa llegó al límite de 160 tokens.

Elegí **el prompt breve sin ejemplos, ocho pares y el muestreo actual** por el equilibrio entre seguimiento del contexto, latencia y extensión. La comparación separa el primer token del modelo del primer fragmento visible en la aplicación. La mediana de tokens de entrada pasó de 426,5 a 474,5 con el historial ampliado en este guion. Los límites de 96 y 160 fueron del banco de pruebas. RemIA conserva su límite configurable de salida y su modo de razonamiento.

Quitar los ejemplos elimina una fuente de repetición de la fase anterior. En estos guiones, ningún candidato repitió literalmente un ejemplo, por lo que la comparación no permite atribuir todas las diferencias a su retirada. La variante elegida tuvo más interrogaciones que la fase anterior en el guion de validación. También quedaron anglicismos, preguntas de oferta y alguna expresión teatral. Se mantuvo el estilo felino configurable en el mismo sitio. Al desactivarlo, el filtro también omite los emojis felinos y conserva los demás.

En el primer arranque, la migración de configuración pasa de 8 a 16 mensajes de historial si se seguía usando el valor anterior de 8. Otros límites se conservan. Se mantienen los roles y el orden de los turnos, y la ventana sigue incluyendo únicamente pares completos. Esto mejora las referencias que dependían de turnos que habían quedado fuera sin añadir datos a la memoria persistente.

Las transcripciones locales están en [la criba](.venv/conversacion2-criba.jsonl), [la validación](.venv/conversacion2-validar.jsonl) y [la variante directa](.venv/conversacion2-directo.jsonl). Contienen 224 respuestas de Ollama, los mismos mensajes de usuario por comparación y las latencias por turno.

La regresión final desde la raíz con Python 3.15 y PySide6 ejecutó 494 pruebas en 123,7 s. Aprobaron 483 y se omitieron 11. Se comprobó el filtrado de saludos en streaming, la migración del historial con límites personalizados y el interruptor de estilo felino.
