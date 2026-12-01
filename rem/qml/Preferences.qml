import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Drawer {
    id: ajustes
    objectName: "ajustes"
    required property var rem
    edge: Qt.RightEdge
    width: Math.min(440, parent.width - 42)
    height: parent.height
    modal: true
    interactive: false
    focus: true
    padding: 0
    dim: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    property int pagina: 0
    property string resultado: ""
    property var valores: ({})
    property var herramientas: ({})
    property var consultas: ({})
    signal inspeccionarMemoria()

    function cargar() {
        resultado = ""
        valores = rem.ajustes()
        salida.checked = valores.salida
        motor.currentIndex = Math.max(0, motor.indexOfValue(valores.motor))
        microfono.currentIndex = Math.max(0, microfono.indexOfValue(valores.microfono))
        palabraActivacion.text = valores.palabra_activacion
        conversacionManos.checked = valores.conversacion_manos_libres
        tono.value = Math.round(valores.tono * 100)
        velocidad.value = Math.round(valores.velocidad * 100)
        memoria.checked = valores.memoria
        const expresion = rem.opcionesExpresion()
        expresionActiva.checked = expresion.activada
        intensidadExpresion.value = expresion.intensidad
        pitchExpresion.value = expresion.pitch
        velocidadExpresion.value = expresion.velocidad
        pausasExpresion.value = expresion.pausas
        avatar.cargar()
        const permisos = rem.opcionesVision()
        visionVentana.checked = permisos.ventana
        visionPantalla.checked = permisos.pantalla
        visionImagen.checked = permisos.imagen
        herramientas = rem.opcionesHerramientas ? rem.opcionesHerramientas() : ({})
        carpetasTools.text = herramientas.carpetas || ""
        accionesActivas.checked = herramientas.acciones_activas !== false
        appsAutorizadas.text = herramientas.aplicaciones_autorizadas || ""
        aliasApps.text = herramientas.alias_aplicaciones || ""
        aliasCarpetas.text = herramientas.alias_carpetas || ""
        escritorio.cargar()
        consultas = rem.opcionesConsultas ? rem.opcionesConsultas() : ({})
        accesoInternet.checked = consultas.internet || false
        ciudadConsulta.text = consultas.ciudad || ""
        proveedorWeb.text = consultas.searxng || ""
        limiteConsulta.value = consultas.solicitudes_minuto || 12
        gaming.cargar()
    }

    onAboutToShow: cargar()
    onOpened: cerrar.forceActiveFocus()
    enter: Transition { SmoothedAnimation { velocity: 2300 } }
    exit: Transition { SmoothedAnimation { velocity: 2700 } }

    Overlay.modal: Rectangle { color: "#52251b46" }
    background: Rectangle { color: "#faf8ff" }

    component Encabezado: Label {
        color: Theme.tinta
        font.pixelSize: 14
        font.weight: Font.DemiBold
        Layout.fillWidth: true
    }

    component Ayuda: Label {
        color: Theme.secundaria
        font.pixelSize: 12
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }

    component Selector: ComboBox {
        implicitHeight: 40
        font.pixelSize: 14
        palette.text: Theme.tinta
        palette.highlight: Theme.lavanda
        palette.highlightedText: Theme.tinta
        focusPolicy: Qt.StrongFocus
        Layout.fillWidth: true

        indicator: Image {
            width: 18
            height: 18
            x: parent.width - width - 12
            y: (parent.height - height) / 2
            source: Theme.icono("chevron")
        }
        background: Rectangle {
            radius: 10
            color: "white"
            border.color: parent.visualFocus ? Theme.violeta : Theme.borde
        }
    }

    component Numero: SpinBox {
        id: numero
        implicitWidth: 136
        implicitHeight: 38
        editable: true
        font.pixelSize: 14
        palette.text: Theme.tinta
        palette.button: Theme.lavanda
        palette.base: "white"
        Accessible.name: ""
        validator: DoubleValidator {
            bottom: Math.min(numero.from, numero.to) / 100
            top: Math.max(numero.from, numero.to) / 100
            decimals: 2
            notation: DoubleValidator.StandardNotation
            locale: numero.locale.name
        }
        textFromValue: function(valor, localidad) {
            return Number(valor / 100).toLocaleString(localidad, "f", 2)
        }
        valueFromText: function(texto, localidad) {
            return Math.round(Number.fromLocaleString(localidad, texto) * 100)
        }
        background: Rectangle {
            radius: 10
            color: "white"
            border.color: parent.activeFocus ? Theme.violeta : Theme.borde
        }
        down.indicator: Paso {
            x: 4
            text: "−"
            presionado: numero.down.pressed
            opacity: numero.value === numero.from ? .42 : 1
        }
        up.indicator: Paso {
            x: numero.width - width - 4
            text: "+"
            presionado: numero.up.pressed
            opacity: numero.value === numero.to ? .42 : 1
        }
    }

    component RangoExpresion: SpinBox {
        from: 0
        to: 100
        stepSize: 5
        editable: true
        palette.text: Theme.tinta
        palette.base: "white"
        palette.button: Theme.lavanda
    }

    component Paso: Rectangle {
        property alias text: signo.text
        property bool presionado: false
        width: 29
        height: 29
        y: (parent.height - height) / 2
        radius: 8
        color: presionado ? "#e1d7fa" : "#f2edfc"
        Label {
            id: signo
            anchors.centerIn: parent
            color: Theme.violeta
            font.pixelSize: 16
        }
    }

    component Interruptor: Switch {
        id: control
        implicitWidth: 46
        implicitHeight: 36
        padding: 0
        indicator: Rectangle {
            width: 46
            height: 26
            radius: 13
            y: (control.height - height) / 2
            color: control.checked ? Theme.violeta : "#ddd6ee"
            border.width: control.visualFocus ? 2 : 0
            border.color: "#9b84e9"
            Behavior on color { ColorAnimation { duration: 150 } }
            Rectangle {
                x: control.checked ? 24 : 4
                y: 4
                width: 18
                height: 18
                radius: 9
                color: "white"
                Behavior on x { NumberAnimation { duration: 155; easing.type: Easing.OutCubic } }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 22
        spacing: 15

        RowLayout {
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                text: "Ajustes"
                color: Theme.tinta
                font.family: Theme.titular
                font.pixelSize: 29
                font.weight: Font.Bold
            }
            CommandButton {
                id: cerrar
                glyph: "cerrar"
                text: "Cerrar ajustes"
                cuadrado: true
                onClicked: ajustes.close()
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 48
            color: "#eee9f8"
            radius: 13

            RowLayout {
                anchors.fill: parent
                anchors.margins: 4
                spacing: 4

                CommandButton {
                    objectName: "tabVoz"
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    text: "Voz"
                    leftPadding: 6
                    marcado: ajustes.pagina === 0
                    discreto: !marcado
                    onClicked: ajustes.pagina = 0
                }
                CommandButton {
                    objectName: "tabSistema"
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    text: "Sistema"
                    leftPadding: 6
                    marcado: ajustes.pagina === 1
                    discreto: !marcado
                    onClicked: ajustes.pagina = 1
                }
                CommandButton {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    text: "Avatar"
                    leftPadding: 6
                    marcado: ajustes.pagina === 2
                    discreto: !marcado
                    onClicked: ajustes.pagina = 2
                }
                CommandButton {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    visible: !!ajustes.rem && ajustes.rem.visionDisponible
                    text: "Visión"
                    leftPadding: 6
                    marcado: ajustes.pagina === 3
                    discreto: !marcado
                    onClicked: ajustes.pagina = 3
                }
                CommandButton {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    text: "Acciones"
                    leftPadding: 2
                    marcado: ajustes.pagina === 4
                    discreto: !marcado
                    onClicked: ajustes.pagina = 4
                }
                CommandButton {
                    objectName: "tabGaming"
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    visible: !!ajustes.rem && ajustes.rem.visionDisponible
                    text: "Gaming"
                    leftPadding: 6
                    marcado: ajustes.pagina === 5
                    discreto: !marcado
                    onClicked: ajustes.pagina = 5
                }
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            ColumnLayout {
                width: parent.width
                spacing: 13

                Rectangle {
                    visible: ajustes.pagina < 2
                    Layout.fillWidth: true
                    implicitHeight: cabecera.implicitHeight + 26
                    radius: 14
                    color: ajustes.pagina === 0 ? Theme.hielo : Theme.lavanda

                    RowLayout {
                        id: cabecera
                        anchors.fill: parent
                        anchors.margins: 13
                        spacing: 11
                        Image {
                            source: Theme.icono(ajustes.pagina === 0 ? "altavoz" : "memoria")
                            Layout.preferredWidth: 23
                            Layout.preferredHeight: 23
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            Encabezado { text: ajustes.pagina === 0 ? "Respuestas habladas" : "Memoria local" }
                            Ayuda {
                                text: ajustes.pagina === 0 ? "Reproduce en voz alta las respuestas de RemIA."
                                                          : "Conserva entre sesiones lo que le pidas recordar."
                            }
                        }
                        Interruptor {
                            id: salida
                            objectName: "salida"
                            visible: ajustes.pagina === 0
                            Accessible.name: "Respuestas habladas"
                        }
                        Interruptor {
                            id: memoria
                            objectName: "memoria"
                            visible: ajustes.pagina === 1
                            Accessible.name: "Memoria local"
                        }
                    }
                }

                ColumnLayout {
                    visible: ajustes.pagina === 0
                    Layout.fillWidth: true
                    spacing: 8
                    Encabezado { text: "Motor de voz" }
                    Selector {
                        id: motor
                        objectName: "motorVoz"
                        model: [{ nombre: "Kokoro", id: "kokoro" }, { nombre: "Chatterbox", id: "chatterbox" }]
                        textRole: "nombre"
                        valueRole: "id"
                        Accessible.name: "Motor de voz"
                    }
                    Item { Layout.preferredHeight: 4 }
                    Encabezado { text: "Voz de Kokoro" }
                    RowLayout {
                        Encabezado { text: "Tono · semitonos" }
                        Numero {
                            id: tono
                            from: -1200; to: 1200; stepSize: 100
                            Accessible.name: "Tono en semitonos"
                        }
                    }
                    RowLayout {
                        Encabezado { text: "Velocidad · ×" }
                        Numero {
                            id: velocidad
                            from: 50; to: 200; stepSize: 10
                            Accessible.name: "Velocidad"
                        }
                    }
                    Item { Layout.preferredHeight: 4 }
                    RowLayout {
                        Encabezado { text: "Expresividad de las respuestas" }
                        Interruptor { id: expresionActiva; Accessible.name: "Expresividad de las respuestas" }
                    }
                    Ayuda { text: "Adapta el avatar al texto. Kokoro modula tono y velocidad, y Chatterbox ajusta la intensidad expresiva." }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        enabled: expresionActiva.checked
                        Encabezado { text: "Intensidad (%)" }
                        RangoExpresion { id: intensidadExpresion; Accessible.name: "Intensidad expresiva"; objectName: "intensidadExpresion" }
                        Encabezado { text: "Variación de tono (%)" }
                        RangoExpresion { id: pitchExpresion; Accessible.name: "Variación de tono" }
                        Encabezado { text: "Variación de velocidad (%)" }
                        RangoExpresion { id: velocidadExpresion; Accessible.name: "Variación de velocidad" }
                        Encabezado { text: "Variación de pausas (%)" }
                        RangoExpresion { id: pausasExpresion; Accessible.name: "Variación de pausas" }
                    }
                }

                ColumnLayout {
                    visible: ajustes.pagina === 1
                    Layout.fillWidth: true
                    spacing: 8
                    Switch {
                        text: "Memoria episódica"
                        checked: ajustes.rem.opcionesPersonaje.episodios
                        onClicked: ajustes.rem.cambiarPersonaje("episodios", checked)
                    }
                    CommandButton {
                        Layout.fillWidth: true
                        enabled: ajustes.rem.memoriaDisponible && !ajustes.rem.memoriaOcupada
                        text: "Inspeccionar memoria"
                        glyph: "memoria"
                        onClicked: ajustes.inspeccionarMemoria()
                    }
                    Ayuda {
                        text: "Con la memoria local activa, escribe «Guarda como pendiente: probar el capítulo dos». También admite proyecto, conversación, acontecimiento y preferencia. Usa «¿Dónde lo dejamos?», «Actualiza el recuerdo sobre capítulo a probar el final» o «Borra el recuerdo sobre capítulo»."
                    }
                    Encabezado { text: "Micrófono" }
                    Selector {
                        id: microfono
                        objectName: "microfono"
                        model: ajustes.valores.dispositivos || []
                        textRole: "nombre"
                        valueRole: "id"
                        Accessible.name: "Micrófono"
                    }
                    Encabezado { text: "Palabra de activación" }
                    TextField {
                        id: palabraActivacion
                        Layout.fillWidth: true
                        maximumLength: 40
                        Accessible.name: "Palabra de activación"
                    }
                    RowLayout {
                        Encabezado { text: "Continuar sin repetir la palabra" }
                        Interruptor { id: conversacionManos; Accessible.name: "Continuar sin repetir la palabra" }
                    }
                    Ayuda { text: "Se aplica al encender la escucha continua." }
                    CommandButton {
                        Layout.fillWidth: true
                        text: "Rendimiento y diagnóstico"
                        glyph: "ondas"
                        onClicked: ajustes.rem.abrirCentro(7)
                    }
                }
                AvatarSettings {
                    id: avatar
                    rem: ajustes.rem
                    visible: ajustes.pagina === 2
                    Layout.fillWidth: true
                }
                ColumnLayout {
                    visible: ajustes.pagina === 3
                    Layout.fillWidth: true
                    spacing: 6
                    Encabezado { text: "Permisos de captura puntual" }
                    CheckBox {
                        id: visionVentana
                        text: "Permitir leer la ventana activa"
                    }
                    CheckBox {
                        id: visionPantalla
                        text: "Permitir leer el monitor activo"
                    }
                    CheckBox {
                        id: visionImagen
                        enabled: visionVentana.checked || visionPantalla.checked
                        text: "Enviar también la imagen a Ollama local"
                    }
                    Ayuda { text: "Solo se captura bajo petición. La captura se procesa en memoria." }
                    Ayuda { text: "Chat o voz · «Lee la ventana activa y dime qué error aparece»." }
                }
                ColumnLayout {
                    visible: ajustes.pagina === 4
                    Layout.fillWidth: true
                    spacing: 6
                    Encabezado { text: "Consultas y fuentes" }
                    CheckBox { id: accesoInternet; text: "Permitir consultas a Internet" }
                    Label { text: "Ciudad meteorológica" }
                    TextField {
                        id: ciudadConsulta
                        Layout.fillWidth: true
                        placeholderText: "Barcelona, ES"
                        Accessible.name: "Ciudad meteorológica"
                        maximumLength: 90
                    }
                    Label { text: "Instancia SearXNG" }
                    TextField {
                        id: proveedorWeb
                        Layout.fillWidth: true
                        placeholderText: "https://buscador.example"
                        Accessible.name: "Instancia SearXNG"
                        maximumLength: 2000
                    }
                    RowLayout {
                        Label { text: "Solicitudes de red por minuto" }
                        SpinBox { id: limiteConsulta; from: 1; to: 120; editable: true }
                    }
                    Repeater {
                        id: permisosConsulta
                        model: ajustes.consultas.herramientas || []
                        delegate: CheckBox {
                            required property var modelData
                            text: modelData.id.replace(/_/g, " ")
                            checked: modelData.activo
                        }
                    }
                    Encabezado { text: "Historial de consultas" }
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        textFormat: Text.PlainText
                        text: ajustes.consultas.historial || "Todavía no hay consultas registradas."
                    }
                    Button {
                        text: "Limpiar historial de consultas"
                        enabled: !!ajustes.consultas.historial
                        onClicked: {
                            rem.limpiarConsultas()
                            const actuales = rem.opcionesConsultas()
                            ajustes.consultas = Object.assign({}, ajustes.consultas, {historial: actuales.historial})
                        }
                    }
                    Encabezado { text: "Asistente de escritorio" }
                    CheckBox { id: accionesActivas; text: "Activar acciones de escritorio" }
                    EscritorioSettings {
                        id: escritorio
                        Layout.fillWidth: true
                        rem: ajustes.rem
                        onOrdenEnviada: ajustes.close()
                    }
                    Encabezado { text: "Permisos por herramienta" }
                    Ayuda { text: "RemIA pide confirmación antes de cambiar algo en Windows." }
                    Repeater {
                        id: permisosTools
                        model: ajustes.herramientas.permisos || []
                        delegate: CheckBox {
                            required property var modelData
                            text: modelData.id.replace(/_/g, " ")
                            checked: modelData.activo
                        }
                    }
                    Encabezado { text: "Carpetas autorizadas" }
                    Ayuda { text: "Una ruta absoluta por línea. En Windows una lista vacía bloquea la búsqueda." }
                    TextArea {
                        id: carpetasTools
                        objectName: "carpetasTools"
                        Layout.fillWidth: true
                        Layout.minimumHeight: 64
                        Accessible.name: "Carpetas autorizadas"
                        placeholderText: "Escribe una ruta local"
                        wrapMode: Text.WrapAnywhere
                        selectByMouse: true
                    }
                    Encabezado { text: "Aplicaciones autorizadas" }
                    Ayuda { text: "Añade un nombre exacto por línea, tal como aparece en el catálogo." }
                    TextArea {
                        id: appsAutorizadas
                        Layout.fillWidth: true
                        Accessible.name: "Aplicaciones autorizadas"
                        wrapMode: Text.WrapAnywhere
                        selectByMouse: true
                    }
                    Encabezado { text: "Alias de aplicaciones y carpetas" }
                    Ayuda { text: "Escribe un alias = destino por línea. Para carpetas, usa una ruta autorizada." }
                    TextArea {
                        id: aliasApps
                        Layout.fillWidth: true
                        Accessible.name: "Alias de aplicaciones"
                        placeholderText: "Código = Visual Studio Code"
                        wrapMode: Text.WrapAnywhere
                        selectByMouse: true
                    }
                    TextArea {
                        id: aliasCarpetas
                        Layout.fillWidth: true
                        Accessible.name: "Alias de carpetas"
                        placeholderText: "Proyectos = C:/Proyectos"
                        wrapMode: Text.WrapAnywhere
                        selectByMouse: true
                    }
                    Encabezado { text: "Historial local reciente" }
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        textFormat: Text.PlainText
                        text: ajustes.herramientas.historial || "Todavía no hay acciones registradas."
                    }
                }
                GamingSettings {
                    id: gaming
                    rem: ajustes.rem
                    visible: ajustes.pagina === 5
                    Layout.fillWidth: true
                }
            }
        }

        Label {
            Layout.fillWidth: true
            text: ajustes.resultado
            visible: text.length > 0
            color: "#87345d"
            wrapMode: Text.Wrap
        }
        CommandButton {
            objectName: "guardarAjustes"
            Layout.fillWidth: true
            text: ajustes.pagina === 2 ? "Guardar avatar" : "Guardar ajustes"
            principal: true
            onClicked: {
                if (ajustes.pagina === 5) {
                    ajustes.resultado = gaming.guardar()
                    if (!ajustes.resultado.length)
                        ajustes.close()
                    return
                }
                if (ajustes.pagina === 4) {
                    const permisos = ({})
                    for (let i = 0; i < permisosTools.count; ++i) {
                        const control = permisosTools.itemAt(i)
                        permisos[control.modelData.id] = control.checked
                    }
                    const permisosLectura = ({})
                    for (let i = 0; i < permisosConsulta.count; ++i) {
                        const control = permisosConsulta.itemAt(i)
                        permisosLectura[control.modelData.id] = control.checked
                    }
                    ajustes.resultado = rem.guardarHerramientas(permisos, carpetasTools.text, {
                        permisos: permisosLectura, internet: accesoInternet.checked, ciudad: ciudadConsulta.text,
                        searxng: proveedorWeb.text, solicitudes_minuto: limiteConsulta.value,
                        acciones_activas: accionesActivas.checked, aplicaciones_autorizadas: appsAutorizadas.text,
                        alias_aplicaciones: aliasApps.text, alias_carpetas: aliasCarpetas.text
                    })
                    if (!ajustes.resultado.length)
                        ajustes.close()
                    return
                }
                if (ajustes.pagina === 3) {
                    ajustes.resultado = rem.guardarVision(visionVentana.checked, visionPantalla.checked,
                                                         visionImagen.enabled && visionImagen.checked)
                    if (!ajustes.resultado.length)
                        ajustes.close()
                    return
                }
                if (ajustes.pagina === 2) {
                    if (avatar.guardar())
                        ajustes.close()
                    return
                }
                ajustes.resultado = rem.guardar(salida.checked, motor.currentValue, tono.value / 100,
                                               velocidad.value / 100, microfono.currentValue, memoria.checked,
                                               { activada: expresionActiva.checked, intensidad: intensidadExpresion.value,
                                                 pitch: pitchExpresion.value, velocidad: velocidadExpresion.value,
                                                 pausas: pausasExpresion.value },
                                               palabraActivacion.text, conversacionManos.checked)
                if (!ajustes.resultado.length)
                    ajustes.close()
            }
        }
    }
}
