import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

Popup {
    id: panel
    objectName: "vestuario"
    required property var rem
    readonly property var galeria: rem.vestuario
    property var fichas: []
    property var seleccion: ({})
    property string mensaje: ""
    property var cola: []
    property bool preparando: false
    property bool visorIniciado: false
    property int modelosDelVisor: 0
    property string seleccionInicial: ""
    anchors.centerIn: parent
    width: Math.min(parent.width - 24, 1060)
    height: Math.min(parent.height - 24, 730)
    modal: true
    focus: true
    padding: 17
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: Rectangle { radius: 22; color: "#f8f5ff"; border.color: Theme.borde }
    Overlay.modal: Rectangle { color: "#78251b46" }

    function actualizar() {
        const anterior = seleccion.id
        fichas = galeria.fichas()
        seleccion = fichas.find(f => f.id === anterior) || fichas[0] || ({})
    }
    function escoger(ficha, automatico) {
        if (!automatico) {
            panel.cola = []
            panel.preparando = false
        }
        seleccion = ficha
        if (!galeria.cargando && live.item && live.item.lista && galeria.plan.clave === ficha.id) {
            mensaje = ""
            if (!ficha.miniatura)
                capturar()
            else
                siguiente()
            return
        }
        // WebEngine retains native allocations across uploads until its view closes.
        if (modelosDelVisor >= 16) {
            visorIniciado = false
            modelosDelVisor = 0
        }
        mensaje = galeria.previsualizar(ficha.id)
        if (mensaje && automatico)
            siguiente()
    }
    function preparar() {
        seleccionInicial = seleccion.id || ""
        cola = fichas.filter(f => !f.problema && !f.miniatura && f.id !== seleccionInicial).map(f => f.id)
        if (seleccion.id && !seleccion.problema && !seleccion.miniatura)
            cola = [seleccion.id].concat(cola)
        preparando = cola.length > 0
        if (preparando)
            siguiente()
        else if (seleccion.id)
            escoger(seleccion, false)
    }
    function siguiente() {
        if (!preparando)
            return
        if (cola.length) {
            const pendiente = cola[0]
            cola = cola.slice(1)
            const ficha = fichas.find(f => f.id === pendiente)
            if (ficha)
                Qt.callLater(() => { if (preparando) escoger(ficha, true) })
        } else {
            preparando = false
            const ficha = fichas.find(f => f.id === seleccionInicial)
            if (ficha && ficha.id !== seleccion.id)
                escoger(ficha, false)
        }
    }
    function capturar() {
        const visor = live.item
        const clave = seleccion.id
        const turno = visor.ticket
        visor.runJavaScript("capturarMiniaturaRemIA()", resultado => {
            if (!panel.visible || visor !== live.item || turno !== visor.ticket || clave !== panel.seleccion.id)
                return
            if (resultado)
                panel.galeria.miniatura(clave, resultado)
            panel.siguiente()
        })
    }
    onAboutToShow: {
        galeria.mostrar(true)
        mensaje = ""
        actualizar()
        seleccion = fichas.find(f => f.id === galeria.activo) || fichas[0] || ({})
    }
    onOpened: preparar()
    onClosed: {
        preparando = false
        visorIniciado = false
        modelosDelVisor = 0
        galeria.mostrar(false)
    }
    Connections {
        target: panel.galeria
        function onCambiado() { panel.actualizar() }
        function onVistaCambiada() {
            if (panel.visible && !panel.galeria.cargando && panel.galeria.plan.modelo)
                panel.visorIniciado = true
            if (panel.galeria.fallo) {
                panel.mensaje = panel.galeria.fallo
                panel.siguiente()
            }
        }
        function onImportacionFinalizada(fallo) {
            entrada.importando = false
            if (!entrada.visible)
                return
            error.text = fallo
            if (!fallo) {
                entrada.close()
                panel.preparar()
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: 11
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 0
                Label {
                    text: "Vestuario"
                    color: Theme.tinta
                    font.family: Theme.titular
                    font.pixelSize: 29
                    font.bold: true
                }
                Label {
                    text: panel.preparando ? "Preparando miniaturas…" : panel.fichas.length + " en el catálogo"
                    color: Theme.secundaria
                    font.pixelSize: 12
                }
            }
            Item { Layout.fillWidth: true }
            CommandButton { text: "Importar"; onClicked: entrada.abrir("") }
            CommandButton { text: "Cambios automáticos"; onClicked: reglas.abrir() }
            CommandButton { text: "Cerrar"; glyph: "cerrar"; cuadrado: true; onClicked: panel.close() }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 14
            Rectangle {
                id: escenario
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: 400
                radius: 18
                gradient: Gradient {
                    GradientStop { position: 0; color: "#302651" }
                    GradientStop { position: 1; color: "#17132d" }
                }
                clip: true
                Rectangle {
                    width: Math.min(parent.width, parent.height) * .82
                    height: width
                    radius: width / 2
                    anchors.centerIn: parent
                    color: "#443667"
                    border.color: "#65538d"
                }
                Image {
                    anchors.fill: parent
                    anchors.margins: 18
                    source: panel.seleccion.miniatura || ""
                    fillMode: Image.PreserveAspectFit
                    visible: !live.mostrarAvatar
                    asynchronous: true
                    sourceSize.width: 256
                }
                Loader {
                    id: live
                    anchors.fill: parent
                    anchors.margins: 16
                    readonly property bool mostrarAvatar: !!item && item.lista && !panel.galeria.cargando
                                                          && panel.galeria.plan.clave === panel.seleccion.id
                    active: panel.visible && panel.galeria.abierto && panel.visorIniciado
                    opacity: mostrarAvatar ? 1 : 0
                    onStatusChanged: {
                        if (status === Loader.Error) {
                            panel.mensaje = "No se pudo iniciar el visor Qt WebEngine."
                            panel.siguiente()
                        }
                    }
                    Component.onCompleted: setSource("LiveAvatar.qml", {
                        rem: panel.rem, vistaVestuario: true, plan: Qt.binding(() => panel.galeria.plan)
                    })
                }
                Connections {
                    target: live.item
                    ignoreUnknownSignals: true
                    function onListaChanged() {
                        if (!live.mostrarAvatar)
                            return
                        panel.modelosDelVisor++
                        if (!panel.seleccion.miniatura)
                            panel.capturar()
                        else
                            panel.siguiente()
                    }
                    function onFalloChanged() {
                        if (live.item.fallo && !panel.galeria.cargando
                                && panel.galeria.plan.clave === panel.seleccion.id) {
                            panel.mensaje = live.item.fallo
                            panel.siguiente()
                        }
                    }
                }
                HoverHandler {
                    enabled: live.mostrarAvatar && !panel.preparando
                    onPointChanged: {
                        live.item.enviarEstado(["lista", 0, point.position.x / escenario.width * 2 - 1,
                                                 1 - point.position.y / escenario.height * 2])
                    }
                }
                TapHandler {
                    enabled: live.mostrarAvatar && !panel.preparando
                    onTapped: live.item.runJavaScript("reaccionRemIA('clic')")
                }
                CommandButton {
                    anchors.bottom: parent.bottom
                    anchors.right: parent.right
                    anchors.margins: 12
                    text: "Probar gesto"
                    visible: live.mostrarAvatar && !panel.preparando
                    onClicked: live.item.runJavaScript("reaccionRemIA('clic')")
                }
                Label {
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.margins: 13
                    textFormat: Text.PlainText
                    text: panel.galeria.cargando ? "Comprobando archivos…"
                          : live.item && live.item.progreso ? live.item.progreso
                          : !panel.seleccion.id ? "Importa un modelo Live2D"
                          : panel.seleccion.id === panel.galeria.activo ? "Avatar activo"
                          : panel.seleccion.problema ? "Revisar archivos"
                          : "Previsualización"
                    color: "#ede3ff"
                    font.bold: true
                    elide: Text.ElideRight
                }

            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: 460
                spacing: 6
                GridView {
                    id: tarjetas
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    cellWidth: width / Math.max(2, Math.floor(width / 136))
                    cellHeight: Math.max(100, cellWidth * 1.08)
                    clip: true
                    model: panel.fichas
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Button {
                        id: tarjeta
                        required property var modelData
                        width: tarjetas.cellWidth - 6
                        height: tarjetas.cellHeight - 6
                        Accessible.name: modelData.nombre
                        onClicked: panel.escoger(modelData, false)
                        background: Rectangle {
                            radius: 13
                            color: tarjeta.modelData.id === panel.seleccion.id ? "#e5d9ff" : "#eee9fa"
                            border.width: tarjeta.visualFocus || tarjeta.modelData.id === panel.seleccion.id ? 2 : 1
                            border.color: border.width === 2 ? "#9d82e3" : Theme.borde
                        }
                        contentItem: ColumnLayout {
                            spacing: 1
                            Item {
                                Layout.fillHeight: true
                                Layout.fillWidth: true
                                Image {
                                    anchors.centerIn: parent
                                    width: tarjeta.modelData.miniatura ? parent.width : Math.min(36, parent.width)
                                    height: tarjeta.modelData.miniatura ? parent.height : width
                                    source: tarjeta.modelData.miniatura || Theme.icono("vestuario")
                                    fillMode: Image.PreserveAspectFit
                                    sourceSize.width: tarjeta.modelData.miniatura ? 256 : 72
                                    asynchronous: true
                                    opacity: tarjeta.modelData.miniatura ? 1 : .8
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                text: tarjeta.modelData.nombre
                                textFormat: Text.PlainText
                                color: Theme.tinta
                                font.bold: true
                                font.pixelSize: 12
                                elide: Text.ElideRight
                            }
                            Label {
                                Layout.fillWidth: true
                                text: tarjeta.modelData.id === panel.galeria.activo ? "En uso"
                                      : tarjeta.modelData.problema ? "Revisar archivos"
                                      : "Disponible"
                                color: Theme.secundaria
                                font.pixelSize: 10
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
                Label {
                    Layout.fillWidth: true
                    text: panel.seleccion.nombre || ""
                    textFormat: Text.PlainText
                    font.family: Theme.titular
                    font.pixelSize: 20
                    font.bold: true
                    color: Theme.tinta
                    elide: Text.ElideRight
                }
                Label {
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: panel.seleccion.problema || (panel.seleccion.recursos
                        ? panel.seleccion.recursos.movimientos + " animaciones"
                          + (panel.seleccion.recursos.fisicas ? " · físicas" : "")
                          + (panel.seleccion.recursos.expresiones ? " · " + panel.seleccion.recursos.expresiones + " expresiones" : "")
                        : "")
                    visible: text.length > 0
                    maximumLineCount: 2
                    wrapMode: Text.Wrap
                    elide: Text.ElideRight
                    color: Theme.secundaria
                }
                Label {
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: panel.seleccion.origen || panel.seleccion.licencia ?
                            [panel.seleccion.origen, panel.seleccion.licencia].filter(Boolean).join(" · ")
                          : panel.seleccion.documentos && panel.seleccion.documentos.length
                            ? "Documentación local para revisar" : panel.seleccion.fijo ? "" : "Procedencia sin acreditar"
                    visible: text.length > 0
                    elide: Text.ElideRight
                    font.pixelSize: 11
                    color: Theme.secundaria
                }
                RowLayout {
                    Layout.fillWidth: true
                    CommandButton {
                        text: "Renombrar"
                        visible: !!panel.seleccion.id && !panel.seleccion.fijo
                        leftPadding: 6
                        onClicked: { nombre.text = panel.seleccion.nombre; renombrar.open() }
                    }
                    CommandButton {
                        text: "Retirar"
                        visible: !!panel.seleccion.id && !panel.seleccion.fijo
                        leftPadding: 6
                        onClicked: retirar.open()
                    }
                    Item { Layout.fillWidth: true }
                    CommandButton {
                        objectName: "accionAvatarVestuario"
                        text: "Usar avatar"
                        leftPadding: 7
                        principal: true
                        enabled: live.mostrarAvatar && !panel.seleccion.problema
                        onClicked: {
                            panel.mensaje = panel.galeria.activar(panel.seleccion.id)
                            if (!panel.mensaje)
                                panel.close()
                        }
                    }
                }
            }
        }
        Label {
            Layout.fillWidth: true
            visible: text.length > 0
            textFormat: Text.PlainText
            text: panel.mensaje
            color: "#79406c"
            wrapMode: Text.Wrap
        }
    }

    Dialog {
        id: entrada
        property bool importando: false
        anchors.centerIn: parent
        width: Math.min(520, panel.width - 20)
        title: "Importar carpetas Live2D"
        modal: true
        function abrir(ruta) {
            rutas.text = ruta
            fuente.text = licencia.text = error.text = ""
            open()
        }
        contentItem: ColumnLayout {
            Label {
                Layout.fillWidth: true
                text: "Añade una carpeta raíz o varios modelos, una ruta por línea."
                wrapMode: Text.Wrap
                color: Theme.tinta
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 96
                TextArea { id: rutas; selectByMouse: true; wrapMode: Text.WrapAnywhere; Accessible.name: "Carpetas Live2D" }
            }
            CommandButton { text: "Añadir carpeta…"; onClicked: elegir.open() }
            TextField { id: fuente; Layout.fillWidth: true; placeholderText: "Procedencia (opcional)"; maximumLength: 500 }
            TextField { id: licencia; Layout.fillWidth: true; placeholderText: "Licencia (opcional)"; maximumLength: 600 }
            Label { id: error; Layout.fillWidth: true; color: "#79406c"; wrapMode: Text.Wrap; textFormat: Text.PlainText }
            CommandButton {
                text: entrada.importando ? "Comprobando modelos…" : "Registrar modelos"
                principal: true
                Layout.fillWidth: true
                enabled: !entrada.importando
                onClicked: {
                    entrada.importando = true
                    error.text = ""
                    panel.galeria.importarEnSegundoPlano(rutas.text, fuente.text, licencia.text)
                }
            }
        }
    }
    FolderDialog {
        id: elegir
        title: "Elige una carpeta de modelos"
        onAccepted: rutas.text += (rutas.text.length ? "\n" : "") + panel.rem.rutaLocalAvatar(selectedFolder)
    }
    Dialog {
        id: renombrar
        anchors.centerIn: parent
        modal: true
        title: "Renombrar modelo"
        standardButtons: Dialog.Save | Dialog.Cancel
        TextField { id: nombre; width: 270; maximumLength: 60; Accessible.name: "Nombre del modelo" }
        onAccepted: panel.mensaje = panel.galeria.renombrar(panel.seleccion.id, nombre.text)
    }
    Dialog {
        id: retirar
        anchors.centerIn: parent
        modal: true
        title: "Retirar del catálogo"
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label { text: "Los archivos originales seguirán en su carpeta."; color: Theme.tinta }
        onAccepted: {
            panel.mensaje = panel.galeria.retirar(panel.seleccion.id)
            if (!panel.mensaje && panel.seleccion.id)
                panel.escoger(panel.seleccion, false)
            else if (!panel.mensaje)
                panel.galeria.previsualizar("")
        }
    }
    ReglasVestuario {
        id: reglas
        anchors.centerIn: parent
        galeria: panel.galeria
        fichas: panel.fichas
        width: Math.min(470, panel.width - 22)
        height: Math.min(570, panel.height - 22)
    }
}
