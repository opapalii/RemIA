import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

Window {
    id: panel
    objectName: "panelVision"
    required property var rem
    transientParent: null
    title: "Visión · RemIA"
    flags: Qt.Window
    width: 580
    height: 630
    minimumWidth: 475
    minimumHeight: 450
    color: "#f5f2fb"
    property var fuentes: ({ ventanas: [], pantallas: [] })
    property var adjuntos: []
    readonly property string alcance: alcanceSelector.currentValue || "ventana"
    readonly property var elegida: fuenteSelector.currentIndex >= 0
                                   ? fuenteSelector.model[fuenteSelector.currentIndex] : null
    readonly property string consulta: pregunta.text
    property string estado: ""

    function abrir(urls) {
        adjuntos = urls || []
        estado = ""
        if (adjuntos.length)
            pestañas.currentIndex = 0
        show()
        raise()
        requestActivate()
    }

    function cargarAjustes() {
        const opciones = rem.opcionesVision()
        permisoVentana.checked = opciones.ventana
        permisoPantalla.checked = opciones.pantalla
        permisoImagen.checked = opciones.imagen
        perfil.currentIndex = perfil.indexOfValue(opciones.perfil)
        resolucion.value = opciones.resolucion
        intervalo.value = opciones.intervalo
        idioma.currentIndex = opciones.idioma === "en" ? 1 : 0
        excluidas.text = opciones.excluidas
        modelo.text = opciones.modelo
        juego.checked = opciones.juego
        periodico.checked = opciones.periodico
    }

    onVisibleChanged: {
        if (visible) {
            cargarAjustes()
            rem.listarFuentesVision()
        } else {
            adjuntos = []
            pregunta.clear()
        }
    }

    Connections {
        target: panel.rem
        function onVisionFuentes(resultado) {
            if (!panel.visible)
                return
            panel.fuentes = resultado
            if (resultado.error)
                panel.estado = resultado.error
        }
    }

    FileDialog {
        id: archivos
        title: "Selecciona una o dos imágenes"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Imágenes (*.png *.jpg *.jpeg *.bmp *.webp *.gif)"]
        onAccepted: {
            if (selectedFiles.length <= 2)
                panel.adjuntos = selectedFiles
            else
                panel.estado = "Selecciona hasta dos imágenes."
        }
    }

    DropArea {
        anchors.fill: parent
        onDropped: function(event) {
            if (event.hasUrls && event.urls.length <= 2) {
                panel.adjuntos = event.urls
                pestañas.currentIndex = 0
                event.acceptProposedAction()
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 8
        TabBar {
            id: pestañas
            Layout.fillWidth: true
            TabButton { text: "Analizar" }
            TabButton { text: "Privacidad y rendimiento" }
        }
        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: pestañas.currentIndex
            ScrollView {
                clip: true
                contentWidth: availableWidth
                ColumnLayout {
                    width: parent.width
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        ComboBox {
                            id: alcanceSelector
                            Accessible.name: "Tipo de fuente"
                            textRole: "nombre"
                            valueRole: "id"
                            model: [{ nombre: "Ventana", id: "ventana" },
                                    { nombre: "Pantalla", id: "pantalla" },
                                    { nombre: "Región", id: "region" }]
                        }
                        ComboBox {
                            id: fuenteSelector
                            objectName: "fuenteVision"
                            Accessible.name: "Fuente de captura"
                            Layout.fillWidth: true
                            textRole: "titulo"
                            model: (panel.alcance === "ventana" ? panel.fuentes.ventanas : panel.fuentes.pantallas) || []
                        }
                        Button { text: "Actualizar"; onClicked: rem.listarFuentesVision() }
                    }
                    GridLayout {
                        visible: panel.alcance === "region"
                        Layout.fillWidth: true
                        columns: 4
                        Label { text: "X" }
                        Label { text: "Y" }
                        Label { text: "Ancho" }
                        Label { text: "Alto" }
                        SpinBox { id: rx; editable: true; to: 20000; Accessible.name: "X de la región" }
                        SpinBox { id: ry; editable: true; to: 20000; Accessible.name: "Y de la región" }
                        SpinBox { id: rw; editable: true; from: 1; to: 20000; value: 640; Accessible.name: "Ancho de la región" }
                        SpinBox { id: rh; editable: true; from: 1; to: 20000; value: 480; Accessible.name: "Alto de la región" }
                        Label {
                            Layout.columnSpan: 4
                            Layout.fillWidth: true
                            text: "Píxeles desde la esquina superior izquierda de la pantalla"
                                  + (panel.elegida && panel.elegida.ancho ? " (" + panel.elegida.ancho
                                     + " × " + panel.elegida.alto + ")" : "")
                            wrapMode: Text.Wrap
                        }
                    }
                    TextField {
                        id: pregunta
                        objectName: "preguntaVision"
                        Layout.fillWidth: true
                        placeholderText: "¿Qué quieres saber de la imagen?"
                        Accessible.name: "Pregunta sobre la imagen"
                        maximumLength: 600
                    }
                    RowLayout {
                        Button {
                            text: "Capturar y analizar"
                            enabled: !!panel.elegida && !rem.enTurno
                            onClicked: panel.estado = rem.analizarFuenteVision(panel.alcance, fuenteSelector.currentIndex,
                                        panel.alcance === "region" ? [rx.value, ry.value, rw.value, rh.value] : [],
                                        panel.consulta) ? "" : "Comprueba los permisos y la fuente."
                        }
                        Button {
                            text: ({ ventana: "Compartir ventana", pantalla: "Compartir pantalla",
                                     region: "Compartir región" })[panel.alcance]
                            enabled: !!panel.elegida && !rem.enTurno
                            onClicked: panel.estado = rem.compartirFuenteVision(panel.alcance, fuenteSelector.currentIndex,
                                        panel.alcance === "region" ? [rx.value, ry.value, rw.value, rh.value] : [])
                                        ? "" : "Comprueba los permisos y la fuente."
                        }
                    }
                    Button {
                        text: "Consultar fuente compartida"
                        visible: rem.visionCompartida
                        enabled: !rem.enTurno
                        onClicked: rem.analizarCompartidaVision(panel.consulta)
                    }
                    Label {
                        Layout.fillWidth: true
                        text: rem.visionAviso
                        visible: text.length > 0
                        wrapMode: Text.Wrap
                    }
                    RowLayout {
                        Button { text: "Adjuntar imágenes"; onClicked: archivos.open() }
                        Button {
                            text: "Analizar portapapeles"
                            enabled: !rem.enTurno
                            onClicked: panel.estado = rem.analizarPortapapelesVision(panel.consulta)
                                                       ? "" : "El portapapeles no contiene una imagen."
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: panel.adjuntos.length ? panel.adjuntos.length + " imagen(es) seleccionada(s)"
                                                    : "También puedes arrastrar hasta dos imágenes aquí."
                        wrapMode: Text.Wrap
                    }
                    RowLayout {
                        Button {
                            text: "Analizar adjuntos"
                            enabled: panel.adjuntos.length > 0 && !rem.enTurno
                            onClicked: {
                                if (rem.analizarArchivosVision(panel.adjuntos, panel.consulta)) {
                                    panel.adjuntos = []
                                    panel.estado = ""
                                } else {
                                    panel.estado = "Selecciona imágenes guardadas en este equipo."
                                }
                            }
                        }
                        Button {
                            text: "Consultar última captura"
                            enabled: rem.ultimaCapturaDisponible && !rem.enTurno
                            onClicked: rem.analizarUltimaVision(panel.consulta)
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: "Cierra las ventanas sensibles y oculta los datos privados antes de capturar."
                        wrapMode: Text.Wrap
                    }
                    TextArea {
                        Layout.fillWidth: true
                        visible: text.length > 0
                        text: rem.visionRespuesta
                        textFormat: TextEdit.PlainText
                        wrapMode: TextEdit.Wrap
                        readOnly: true
                        selectByMouse: true
                        Accessible.name: "Respuesta de visión"
                    }
                }
            }
            ScrollView {
                clip: true
                contentWidth: availableWidth
                ColumnLayout {
                    width: parent.width
                    CheckBox { id: permisoVentana; text: "Permitir capturas de ventanas seleccionadas" }
                    CheckBox { id: permisoPantalla; text: "Permitir capturas de pantallas y regiones" }
                    CheckBox { id: permisoImagen; text: "Permitir enviar imágenes al modelo local" }
                    TextField {
                        id: excluidas
                        Layout.fillWidth: true
                        maximumLength: 1000
                        placeholderText: "Aplicaciones excluidas, separadas por comas"
                        Accessible.name: placeholderText
                    }
                    CheckBox { id: juego; text: "Game Awareness · interpretar el juego visible" }
                    GridLayout {
                        columns: 2
                        Layout.fillWidth: true
                        Label { text: "Perfil de visión" }
                        ComboBox {
                            id: perfil
                            textRole: "nombre"
                            valueRole: "id"
                            Accessible.name: "Perfil de visión"
                            model: [{ nombre: "Ligero", id: "ligero" }, { nombre: "Equilibrado", id: "equilibrado" },
                                    { nombre: "Avanzado", id: "avanzado" }]
                        }
                        Label { text: "Lado máximo (px)" }
                        SpinBox { id: resolucion; from: 480; to: 1920; stepSize: 160; editable: true; Accessible.name: "Resolución" }
                        Label { text: "Intervalo (s)" }
                        SpinBox { id: intervalo; from: 8; to: 120; stepSize: 1; editable: true; Accessible.name: "Intervalo" }
                        Label { text: "Idioma OCR" }
                        ComboBox { id: idioma; model: ["Español", "Inglés"]; Accessible.name: "Idioma OCR" }
                        Label { text: "Modelo en Ollama local" }
                        TextField {
                            id: modelo
                            Layout.fillWidth: true
                            maximumLength: 120
                            placeholderText: "Usar el conversacional"
                            Accessible.name: "Nombre del modelo visual"
                        }
                    }
                    CheckBox { id: periodico; text: "Detectar cambios y comentar ocasionalmente"; enabled: perfil.currentValue === "avanzado" }
                    Button {
                        text: "Guardar ajustes"
                        onClicked: {
                            panel.estado = rem.guardarAjustesVision({
                                ventana: permisoVentana.checked, pantalla: permisoPantalla.checked,
                                imagen: permisoImagen.checked, excluidas: excluidas.text, juego: juego.checked,
                                perfil: perfil.currentValue, resolucion: resolucion.value, intervalo: intervalo.value,
                                idioma: idioma.currentIndex === 1 ? "en" : "es", modelo: modelo.text,
                                periodico: periodico.checked
                            })
                            if (!panel.estado) {
                                panel.estado = "Ajustes guardados."
                                rem.listarFuentesVision()
                            }
                        }
                    }
                }
            }
        }
        Label {
            Layout.fillWidth: true
            visible: text.length > 0
            text: panel.estado
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
        }
        RowLayout {
            Button { text: "Detener visión"; onClicked: rem.detenerVision() }
            Button {
                text: "Ver consumo"
                onClicked: rem.abrirCentro(7)
            }
            Item { Layout.fillWidth: true }
            Button { text: "Cerrar"; onClicked: panel.close() }
        }
    }
}
