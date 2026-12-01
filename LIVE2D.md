# Avatar Live2D en RemIA

La vista opcional carga un modelo Cubism en WebGL mediante QML. La CLI usa sus servicios habituales. El avatar visible usa un modelo Live2D. Si falta el modelo o el visor, el chat sigue disponible.

## Vestuario

Abre **Vestuario** en la barra lateral o en el menú de la mascota. **Importar** acepta una carpeta que contiene el manifiesto, una carpeta raíz con varias variantes en subcarpetas o varias rutas, una por línea. El importador revisa el manifiesto, los recursos locales y el formato de las texturas, físicas, expresiones y animaciones. Cada modelo conserva su estado y el nombre que le asignes.

Los modelos compatibles se pueden previsualizar y activar directamente. La procedencia y la licencia son campos informativos opcionales. La selección persiste entre reinicios y la variante clásica es la predeterminada cuando está disponible. El instalador excluye los modelos Live2D de terceros.

Abrir el vestuario suspende el lienzo del escritorio. La galería comprueba y carga los archivos en segundo plano e indica la fase de carga o el recurso que falló. Usa el mismo contexto WebGL para los cambios normales y mantiene un modelo activo. Si cambias varias veces mientras carga, se presenta la última selección. Las miniaturas se generan una vez por modelo y se guardan localmente. Kokoro sigue controlando la boca en el avatar activo. Los clips pueden aportar movimiento y sus referencias a sonido se omiten. RemIA usa el parpadeo, la respiración, el seguimiento y la expresividad que permiten los parámetros de cada rig. Las físicas se activan cuando el modelo incluye un archivo compatible.

**Cambios automáticos** está desactivado al inicio. Si lo activas, el modelo asignado al modo actual tiene prioridad. Los horarios diarios usan la hora local y mantienen el último modelo programado hasta el siguiente tramo. Elegir **Usar avatar** vuelve al modo manual y conserva las reglas para reactivarlas después.

## Mascota de escritorio en Windows

Abre `iniciar_rem_grafica.bat`. Con la mascota activa, RemIA aparece en el escritorio y en la bandeja. El doble clic abre el centro de chat. Arrastra con el botón izquierdo y usa la rueda para cambiar el tamaño. El clic derecho y el icono de bandeja abren el menú de voz, memoria y opciones de la mascota. Cerrar el centro de chat deja la mascota en ejecución. Para cerrar la aplicación, usa **Salir de RemIA** en la bandeja.

**Dejar pasar los clics** permite interactuar con la aplicación que queda debajo. Para recuperar los clics, usa el menú del icono de RemIA en la bandeja. Puedes llegar a la bandeja con **Win+B**. **Siempre encima**, **Pasear**, **Bocadillos**, **Bajo consumo** y **Pausar a pantalla completa** se guardan en la configuración.

**Posar sobre una ventana cercana** busca un borde superior debajo de la posición horizontal de la mascota. RemIA sigue ese borde si cambia y vuelve al área de trabajo si la ventana se minimiza o desaparece. **Volver al borde del escritorio** usa el límite del área de trabajo que Windows publica para el monitor, incluida la reserva de la barra de tareas. Cuando se oculta por pantalla completa, se descarga la vista Live2D y se recupera al salir del modo. Bajo consumo limita el render a 12 FPS y reduce las consultas de posición del cursor.

Hiyori reacciona con movimientos `Tap`. Si un modelo aporta `Walk` o `Move`, RemIA intenta reproducir ese grupo al desplazarse. Con Hiyori el desplazamiento es un traslado de la ventana porque su rig no trae una marcha de escritorio. Pausar o desactivar la mascota conserva el chat y los servicios de voz. [Licencia del personaje de muestra](https://www.live2d.com/en/learn/sample/model-terms/)

### Comportamiento autónomo

El menú contextual y **Ajustes → Avatar** permiten elegir el modo y ajustar por separado los paseos y las interacciones espontáneas.

| Modo | Comportamiento |
| --- | --- |
| Normal | Paseos cortos, reacciones al acercar el cursor o cambiar de ventana y gestos idle del modelo. |
| Concentración | Desactiva los paseos automáticos, el seguimiento del cursor y las reacciones espontáneas. Mantiene los clics y las respuestas. |
| Gaming | Aplica las opciones de Concentración, limita el lienzo a 12 FPS como máximo, desactiva «Siempre encima» y oculta la mascota durante la pantalla completa. |

Cada frecuencia admite **Nunca**, **Espaciada** (85–135 s), **Normal** (35–60 s) o **Frecuente** (16–28 s). Son intervalos de espera aleatorios en modo Normal. Los turnos de voz y el arrastre tienen prioridad. Las reacciones de cursor y ventana incluyen una pausa entre gestos. Los grupos disponibles en el modelo determinan qué se anima, por ejemplo `Stretch`, `LookAround`, `Idle` o `Rest`. La mascota usa solamente el identificador de la ventana en primer plano para detectar un cambio. Los comportamientos autónomos se deciden localmente, sin peticiones a Ollama.

Los bocadillos avanzan con el texto del chat cuando la respuesta es escrita. Durante la reproducción de voz, muestran un extracto del comienzo de la frase en curso. Al terminar vuelven al texto escrito durante unos segundos.

## Preparación local

1. Instala el extra `.[live2d]` en el intérprete de la interfaz. Para PySide 6.12, Qt WebEngine se distribuye en una rueda separada. [Notas de Qt for Python 6.12](https://www.qt.io/blog/qt-for-python-release-6.12-is-here)
2. Reúne en una carpeta local de confianza `pixi.min.js` de PixiJS 6.5.10, `cubism4.min.js` de pixi-live2d-display 0.4.0 y `live2dcubismcore.min.js` del SDK oficial de Cubism para Web. Sus versiones y nombres importan. [PixiJS 6.5.10](https://github.com/pixijs/pixijs/releases/tag/v6.5.10) · [Adaptador 0.4.0](https://github.com/guansss/pixi-live2d-display/tree/v0.4.0) · [SDK oficial](https://www.live2d.com/en/sdk/download/web/)
3. Abre **Ajustes → Avatar**. Selecciona el `.model3.json` y la carpeta del runtime, ajusta el límite de 10 a 60 FPS y pulsa **Guardar avatar**. El valor inicial es 30. Equilibrado respeta este límite también en reposo. Gaming y Bajo consumo siguen aplicando sus propios límites. Para ocultar el modelo, pulsa **Desactivar avatar** y guarda. Los recursos del modelo deben permanecer junto al manifiesto o en sus subcarpetas.

En la GTX 1650, WebGL 2 usó Direct3D 11 con aceleración de hardware. Se midieron 30 FPS con las nueve variantes y durante una generación de Ollama. El ajuste de 60 FPS depende de la frecuencia de presentación del equipo. En esta instalación Qt presentó aproximadamente 32–35 FPS con ese límite. [Mediciones de carga y fluidez](STATUS.md#live2d-performance--stability)

La combinación documentada cubre exportaciones Cubism 3/4 con `.moc3`. Cubism 2 y las prestaciones específicas de Cubism 5 quedan fuera de la compatibilidad comprobada. Los parámetros disponibles dependen del rig. El adaptador usa el grupo `Idle` y la respiración de Cubism. El parpadeo usa el grupo `EyeBlink` o los parámetros de ojos estándar. La boca usa `LipSync` o `ParamMouthOpenY` y se abre en función de la envolvente RMS del audio reproducido, incluida la salida de Kokoro.

En este equipo se verificó Hiyori Momose FREE con PixiJS 6.5.10, pixi-live2d-display 0.4.0 y Core 6.0.1 del SDK Web 5 r.5. RemIA usa `Model.getRenderOrders()` cuando el Core lo ofrece para que el adaptador pueda ordenar las capas del modelo. Los recursos del modelo y el runtime están en `.venv/live2d_local/`. El lanzador gráfico usa Qt WebEngine desde `.venv/live2d_web/` si está instalado allí.

| Estado | Nombres de expresión reconocidos |
| --- | --- |
| Lista | `lista`, `idle`, `neutral` |
| Escuchando | `escuchando`, `listening`, `listen` |
| Pensando | `pensando`, `thinking`, `think` |
| Hablando | `hablando`, `speaking`, `talk` |

El nombre se toma de `FileReferences.Expressions[].Name`. Si falta una expresión, RemIA aplica una inclinación y una forma de boca suaves mediante los parámetros estándar disponibles. El fondo del lienzo es transparente. La vista se descarga cuando se minimiza la ventana o cuando el diseño compacto oculta la tarjeta.

### Expression Engine

En **Ajustes → Voz → Expresividad de las respuestas** puedes desactivar el motor o ajustar la intensidad y el peso de cada variación de Kokoro. El cambio es relativo a los valores base de tono y velocidad. Con los valores iniciales, Kokoro usa +4 semitonos y 1,1× como referencia. La boca sigue la envolvente del WAV que se reproduce. Cuando la salida de voz está apagada, el avatar toma la pauta del texto visible.

El motor busca archivos `.exp3.json` declarados en el manifiesto con nombres como `happy`, `surprise`, `focused` o `neutral`. Para nombres propios del modelo, puedes añadir `remia.expresiones.json` junto a su manifiesto. Cada valor debe coincidir con un nombre de `FileReferences.Expressions[].Name`:

```json
{"alegria":"exp_01","preocupacion":"exp_02"}
```

Las claves disponibles son `alegria`, `curiosidad`, `sorpresa`, `preocupacion`, `concentracion`, `diversion` y `neutral`. Las expresiones aplican `Add`, `Multiply` y `Overwrite` con fundidos y respetan los parámetros de labios y el cierre de los ojos. Cuando falta un archivo compatible, el motor usa los parámetros faciales estándar presentes en el rig. Hiyori Momose FREE usa esta alternativa porque su manifiesto original no declara expresiones. [Operaciones de expresión en Cubism](https://docs.live2d.com/en/cubism-sdk-manual/expression/) · [Parámetros estándar](https://docs.live2d.com/en/cubism-editor-manual/standard-parameter-list/)

## Licencias

Cubism Core está sujeto a la licencia propietaria de Live2D y el SDK a los términos aplicables de Live2D. PixiJS y el código propio del adaptador se publican bajo MIT, con términos separados para los componentes Cubism que incorpora el adaptador. RemIA guarda las rutas del runtime y del modelo y el repositorio contiene únicamente su integración. Prepara cada archivo con los permisos de su titular. [Términos del SDK Web](https://www.live2d.com/en/sdk/download/web/) · [Licencia del adaptador](https://github.com/guansss/pixi-live2d-display/blob/v0.4.0/LICENSE)

Live2D publica reglas específicas para interfaces de IA y chatbots. La selección de modelos por el usuario es un factor que conviene consultar con Live2D al determinar si la distribución entra en «Expandable Applications» y qué licencia de publicación corresponde. Los derechos sobre cada personaje se revisan por separado. [Licencia de publicación de Live2D](https://www.live2d.com/en/sdk/license/)

Hiyori Momose se usa como muestra local con su diseño original. Ilustración de Kani Biimu y modelado de Live2D. This content uses sample data owned and copyrighted by Live2D Inc. [Ficha de Hiyori](https://www.live2d.com/en/learn/sample/momose-hiyori/) · [Términos de los modelos de muestra](https://www.live2d.com/en/learn/sample/model-terms/)
