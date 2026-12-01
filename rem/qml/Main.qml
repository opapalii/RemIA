import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: ventana
    required property var rem
    required property var mensajes
    readonly property bool amplia: width >= 1040
    readonly property bool baja: height < 640
    readonly property bool vacia: historial.count === 0
    readonly property bool escena: rem.opcionesPersonaje.escena && (!!rem.avatarPlan.modelo || rem.opcionesPersonaje.escena_elegida)
    readonly property bool escenaVisible: escena && visible && visibility !== Window.Minimized
    readonly property bool admitePropuesta: visible && !preferencias.opened && !confirmar.opened
                                           && !vestuario.opened && !rendimiento.opened && !inspectorMemoria.opened
    onAdmitePropuestaChanged: if (!admitePropuesta && rem) rem.descartarPropuesta()
    onEscenaVisibleChanged: if (rem) rem.mostrarEscena(escenaVisible)
    readonly property int margen: amplia ? 24 : 16

    title: rem.estadoMicrofono.length ? "RemIA · " + rem.estadoMicrofono : "RemIA"
    width: 1280
    height: 800
    minimumWidth: 680
    minimumHeight: 490
    color: "#f5f2fb"
    font.family: Theme.familia
    palette.text: Theme.tinta
    palette.buttonText: Theme.tinta
    onClosing: function(evento) { evento.accepted = rem.cerrarCentro() }

    Window {
        id: indicadorCaptura
        objectName: "indicadorCaptura"
        transientParent: null
        flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
        title: "RemIA · Visión"
        visible: !!ventana.rem && ventana.rem.capturaEstado.length > 0
        color: "transparent"
        width: 440
        height: 76
        x: ventana.rem ? ventana.rem.capturaPosicion.x : 0
        y: ventana.rem ? ventana.rem.capturaPosicion.y : 0
        Rectangle {
            anchors.fill: parent
            radius: 14
            color: "#292146"
            border.color: "#ba9ee8"
            RowLayout {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 10
                Label {
                    Layout.fillWidth: true
                    text: ventana.rem ? ventana.rem.capturaEstado : ""
                    color: "white"
                    wrapMode: Text.WordWrap
                    font.bold: true
                }
                CommandButton {
                    text: "Detener"
                    onClicked: ventana.rem.detenerVision()
                }
            }
        }
    }

    Connections {
        target: ventana.rem
        function onVisionSolicitada() { panelVision.abrir([]) }
        function onCentroSolicitado(pagina) {
            if (pagina === 7) {
                preferencias.close()
                vestuario.close()
                rendimiento.open()
            } else if (pagina === 6) {
                rendimiento.close()
                preferencias.close()
                vestuario.open()
            } else if (pagina >= 0) {
                rendimiento.close()
                vestuario.close()
                preferencias.pagina = pagina
                preferencias.open()
            } else {
                rendimiento.close()
                vestuario.close()
                preferencias.close()
                borrador.forceActiveFocus()
            }
        }
    }

    VisionPanel { id: panelVision; rem: ventana.rem }

    DropArea {
        anchors.fill: parent
        enabled: ventana.rem.visionDisponible
        onDropped: function(event) {
            if (event.hasUrls && event.urls.length <= 2) {
                panelVision.abrir(event.urls)
                event.acceptProposedAction()
            }
        }
    }

    Shortcut {
        sequence: "Ctrl+,"
        onActivated: preferencias.open()
    }
    Shortcut {
        sequence: "Escape"
        enabled: !preferencias.opened && !confirmar.opened && !vestuario.opened && !rendimiento.opened &&
                 (rem.propuesta.length > 0 || rem.enTurno || rem.hablando || rem.manosLibres || rem.fase === "pensando")
        onActivated: rem.propuesta ? rem.descartarPropuesta() : rem.cancelar()
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.preferredWidth: ventana.amplia ? 80 : 64
            Layout.fillHeight: true
            color: "#eee9f8"
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: "#e3ddef" }

            Column {
                anchors.top: parent.top
                anchors.topMargin: 20
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 5
                Image {
                    anchors.horizontalCenter: parent.horizontalCenter
                    source: Theme.icono("remia")
                    width: ventana.amplia ? 48 : 44
                    height: width
                    sourceSize.width: 96
                    sourceSize.height: 96
                    mipmap: true
                }
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "RemIA"
                    font.family: Theme.titular
                    font.pixelSize: 15
                    font.weight: Font.Bold
                    color: Theme.tinta
                }
            }

            Column {
                anchors.top: parent.top
                anchors.topMargin: 111
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 10

                CommandButton {
                    objectName: "navChat"
                    text: "Chat"
                    glyph: "chat"
                    cuadrado: true
                    implicitWidth: ventana.amplia ? 62 : 54
                    implicitHeight: 53
                    display: AbstractButton.TextUnderIcon
                    font.pixelSize: 11
                    spacing: 3
                    discreto: true
                    marcado: !preferencias.opened && !vestuario.opened
                    onClicked: {
                        if (ventana.escena) rem.cambiarPersonaje("escena", false)
                        historial.irAlFinal()
                        borrador.forceActiveFocus()
                    }
                }

                CommandButton {
                    objectName: "navVestuario"
                    text: "Vestuario"
                    glyph: "vestuario"
                    cuadrado: true
                    implicitWidth: ventana.amplia ? 62 : 54
                    implicitHeight: 53
                    display: AbstractButton.TextUnderIcon
                    font.pixelSize: 11
                    spacing: 3
                    discreto: true
                    marcado: vestuario.opened
                    onClicked: vestuario.open()
                }

                CommandButton {
                    objectName: "navAjustes"
                    text: "Ajustes"
                    glyph: "ajustes"
                    cuadrado: true
                    implicitWidth: ventana.amplia ? 62 : 54
                    implicitHeight: 53
                    display: AbstractButton.TextUnderIcon
                    font.pixelSize: 11
                    spacing: 3
                    discreto: true
                    marcado: preferencias.opened
                    onClicked: preferencias.open()
                }

                CommandButton {
                    objectName: "navVision"
                    text: "Visión"
                    glyph: "ajustes"
                    cuadrado: true
                    implicitWidth: ventana.amplia ? 62 : 54
                    implicitHeight: 53
                    font.pixelSize: 11
                    visible: rem.visionDisponible
                    onClicked: rem.abrirVision()
                }
            }
        }

        Item { Layout.fillWidth: true; Layout.preferredWidth: 0 }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredWidth: ventana.width - (ventana.amplia ? 80 : 64) - 2 * ventana.margen
            Layout.maximumWidth: 1540
            Layout.leftMargin: ventana.margen
            Layout.rightMargin: ventana.margen
            Layout.bottomMargin: ventana.margen
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: ventana.baja ? 55 : 70
                spacing: 10

                Label {
                    text: "Conversación"
                    color: Theme.tinta
                    font.family: Theme.titular
                    font.pixelSize: ventana.baja ? 23 : 27
                    font.weight: Font.Bold
                    Layout.fillWidth: true
                }

                CommandButton {
                    text: ventana.escena ? "Historial" : "Escena"
                    glyph: "chat"
                    onClicked: {
                        const activar = !ventana.escena
                        rem.cambiarPersonaje("escena", activar)
                    }
                }

                Rectangle {
                    implicitWidth: conexionTexto.implicitWidth + 34
                    implicitHeight: 30
                    radius: 15
                    color: rem.conectada ? Theme.hielo : "#f8ecf4"
                    Accessible.name: rem.conexion

                    Row {
                        anchors.centerIn: parent
                        spacing: 7
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: 7
                            height: 7
                            radius: 4
                            color: rem.conectada ? "#33818d" : "#ad6490"
                        }
                        Label {
                            id: conexionTexto
                            text: rem.conexion
                            color: rem.conectada ? "#325269" : "#75465f"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }

            Rectangle {
                id: sala
                objectName: "sala"
                Layout.fillWidth: true
                Layout.fillHeight: true
                readonly property bool verRetrato: ventana.escena || ventana.amplia || ventana.vacia
                radius: 25
                border.color: "#e7e0f3"
                border.width: 1
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: ventana.vacia ? "#fdfcff" : "#fefeff" }
                    GradientStop { position: .30; color: ventana.vacia ? "#fbf0fa" : "#fcfaff" }
                    GradientStop { position: .58; color: ventana.vacia ? "#f1eaff" : "#f8f5fe" }
                    GradientStop { position: 1; color: ventana.vacia ? "#e6effc" : "#f1edfa" }
                }

                Image {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(parent.width * .76, 780)
                    height: Math.min(parent.height - 2, width * .72)
                    source: Theme.icono("orbitas")
                    fillMode: Image.PreserveAspectFit
                    visible: ventana.vacia
                    opacity: .66
                    sourceSize.width: 800
                }

                Presence {
                    id: presencia
                    objectName: "presencia"
                    rem: ventana.rem
                    portada: ventana.vacia
                    enEscena: ventana.escenaVisible
                    visible: sala.verRetrato
                    anchors.verticalCenter: ventana.escena ? undefined : parent.verticalCenter
                    anchors.top: ventana.escena ? parent.top : undefined
                    anchors.topMargin: 8
                    anchors.horizontalCenter: ventana.escena ? parent.horizontalCenter : undefined
                    anchors.right: ventana.escena ? undefined : parent.right
                    anchors.rightMargin: ventana.amplia ? 34 : 18
                    width: ventana.escena ? Math.max(100, Math.min(sala.width * .6, sala.height * .64))
                           : Math.min(308 + Math.max(0, sala.width - 1152) * .2, sala.height - 91,
                                      sala.width * (ventana.amplia ? .31 : .36))
                    height: ventana.escena && rem.avatarPlan.modelo ? Math.max(90, sala.height - dialogoEscena.height - 20) : implicitHeight
                }

                Item {
                    id: centro
                    visible: !ventana.escena
                    anchors.fill: parent
                    anchors.rightMargin: sala.verRetrato ? presencia.width + (ventana.amplia ? 59 : 32) : 0
                    anchors.margins: 1

                    Column {
                        id: bienvenida
                        objectName: "bienvenida"
                        visible: ventana.vacia
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.leftMargin: ventana.amplia ? Math.min(72, parent.width * .11) : 23
                        anchors.rightMargin: ventana.amplia ? 16 : 4
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: ventana.baja ? 12 : 18

                        Label {
                            text: "Hola, soy <font color='#5846ad'>Rem.</font>"
                            textFormat: Text.StyledText
                            width: parent.width
                            color: Theme.tinta
                            font.family: Theme.titular
                            font.pixelSize: ventana.amplia ? Math.min(72, parent.width * .15) : Math.min(54, parent.width * .15)
                            font.weight: Font.Bold
                            font.letterSpacing: -1.7
                            wrapMode: Text.WordWrap
                        }

                        Label {
                            text: "Escríbeme o usa el micrófono para empezar."
                            width: Math.min(parent.width, 345)
                            wrapMode: Text.WordWrap
                            color: Theme.secundaria
                            font.pixelSize: ventana.amplia ? 18 : 15
                            lineHeight: 1.18
                        }

                        CommandButton {
                            text: "Empezar a escribir"
                            glyph: "chat"
                            principal: true
                            onClicked: borrador.forceActiveFocus()
                        }
                    }

                    ListView {
                        id: historial
                        objectName: "historial"
                        anchors.fill: parent
                        anchors.margins: ventana.amplia ? 21 : 12
                        visible: !ventana.vacia
                        clip: true
                        spacing: 16
                        topMargin: 8
                        bottomMargin: 8
                        boundsBehavior: Flickable.StopAtBounds
                        model: ventana.mensajes
                        property bool seguir: true
                        property bool desplazando: moving || barra.pressed

                        function irAlFinal() {
                            seguir = true
                            mantenerFinal()
                        }
                        function mantenerFinal() {
                            if (seguir && !desplazando && count)
                                Qt.callLater(ajustarFinal)
                        }
                        function ajustarFinal() {
                            if (seguir && !desplazando) {
                                forceLayout()
                                positionViewAtEnd()
                                if (!atYEnd)
                                    contentY = Math.max(originY - topMargin, originY + contentHeight - height + bottomMargin)
                            }
                        }

                        onCountChanged: mantenerFinal()
                        onContentHeightChanged: mantenerFinal()
                        onHeightChanged: mantenerFinal()
                        onWidthChanged: mantenerFinal()
                        onAtYEndChanged: if (!atYEnd) mantenerFinal()
                        onMovementEnded: mantenerFinal()
                        onContentYChanged: {
                            if (desplazando)
                                seguir = atYEnd || contentHeight - (contentY - originY) - height < 40
                        }
                        ScrollBar.vertical: ScrollBar {
                            id: barra
                            policy: ScrollBar.AsNeeded
                            minimumSize: .08
                            contentItem: Rectangle {
                                implicitWidth: 5
                                radius: 3
                                color: "#a393c9"
                                opacity: barra.size < 1 ? (barra.active ? 1 : .48) : 0
                                Behavior on opacity { NumberAnimation { duration: 140 } }
                            }
                        }
                        add: Transition {
                            NumberAnimation { property: "opacity"; from: .4; to: 1; duration: 175 }
                        }
                        delegate: Message {
                            required property int index
                            ancho: historial.width - 12
                            onMostrarRecuerdos: inspectorMemoria.abrir(index)
                        }
                    }

                    CommandButton {
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 11
                        visible: historial.visible && !historial.seguir && !historial.atYEnd
                        text: "Ir al final"
                        glyph: "abajo"
                        onClicked: historial.irAlFinal()
                    }
                }
                Dialogo {
                    id: dialogoEscena
                    rem: ventana.rem
                    mensajes: ventana.mensajes
                    visible: ventana.escena
                    anchors.bottom: parent.bottom
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottomMargin: 8
                    width: Math.min(parent.width - 32, 760)
                    height: Math.min(parent.height * .42, 175)
                }
                Button {
                    anchors.bottom: parent.bottom
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottomMargin: 12
                    visible: rem.propuesta.length > 0
                    text: rem.propuesta + "  ×"
                    Accessible.description: "Descartar propuesta"
                    onClicked: rem.descartarPropuesta()
                }
            }

            Rectangle {
                id: compositor
                objectName: "compositor"
                Layout.fillWidth: true
                Layout.preferredHeight: controles.implicitHeight + 20
                color: "white"
                radius: 21
                border.color: Theme.borde
                border.width: 1

                ColumnLayout {
                    id: controles
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 7

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.max(50, Math.min(114, borrador.contentHeight + 24))
                        radius: 14
                        color: "#f9f7fe"
                        border.width: 1
                        border.color: borrador.activeFocus ? "#a895ed" : "#ebe5f7"
                        Behavior on border.color { ColorAnimation { duration: 150 } }

                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 4
                            spacing: 6
                            ScrollView {
                                Layout.fillHeight: true
                                Layout.fillWidth: true
                                clip: true
                                contentWidth: availableWidth
                                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                                TextArea {
                                    id: borrador
                                    onTextChanged: if (ventana.rem) ventana.rem.editarBorrador(text.length > 0)
                                    objectName: "borrador"
                                    placeholderText: "Escribe a RemIA…"
                                    color: Theme.tinta
                                    placeholderTextColor: Theme.secundaria
                                    font.pixelSize: 15
                                    verticalAlignment: Text.AlignVCenter
                                    leftPadding: 12
                                    topPadding: 8
                                    bottomPadding: 8
                                    wrapMode: TextEdit.Wrap
                                    background: null
                                    Accessible.name: "Mensaje"
                                    Keys.onReturnPressed: function(evento) {
                                        if (!(evento.modifiers & Qt.ShiftModifier) && !inputMethodComposing)
                                            ventana.enviar()
                                        else
                                            evento.accepted = false
                                    }
                                    Keys.onEnterPressed: function(evento) {
                                        if (!(evento.modifiers & Qt.ShiftModifier) && !inputMethodComposing)
                                            ventana.enviar()
                                        else
                                            evento.accepted = false
                                    }
                                }
                            }
                            CommandButton {
                                objectName: "enviar"
                                Layout.alignment: Qt.AlignBottom
                                text: "Enviar"
                                glyph: "enviar"
                                principal: true
                                cuadrado: true
                                enabled: borrador.text.trim().length > 0 && !rem.enTurno
                                onClicked: ventana.enviar()
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: ventana.amplia ? 7 : 4
                        CommandButton {
                            objectName: "hablar"
                            implicitHeight: 36
                            text: rem.microfonoActivo || rem.manosLibres ? "Silenciar micrófono" : "Hablar"
                            glyph: "microfono"
                            fondo: Theme.hielo
                            resaltado: "#f8d6ed"
                            tintaIcono: marcado ? "#893d70" : "#386782"
                            marcado: rem.microfonoActivo
                            enabled: marcado || rem.manosLibres || (!rem.confirmacion.length && rem.fase !== "cancelando")
                            onClicked: if (marcado || rem.manosLibres) rem.silenciarMicrofono(); else rem.escuchar()
                        }
                        CommandButton {
                            objectName: "manosLibres"
                            implicitHeight: 36
                            text: "Escucha continua"
                            glyph: "ondas"
                            marcado: rem.manosLibres
                            fondo: "#f6f1fe"

                            Accessible.checkable: true
                            Accessible.checked: rem.manosLibres
                            onClicked: rem.cambiar_manos(!rem.manosLibres)
                            Accessible.description: rem.manosLibres ? rem.estadoMicrofono : "Desactivada"
                        }
                        Item { Layout.fillWidth: true }
                        Wave {
                            visible: !sala.verRetrato && (rem.hablando || rem.fase === "escuchando")
                            nivel: rem.nivel
                            animada: visible && rem.fase === "escuchando"
                        }
                        Label {
                            Layout.maximumWidth: Math.max(115, compositor.width * .36)
                            text: (rem.fase === "lista" || rem.fase === "pensando")
                                  ? (rem.estadoConsulta || rem.estado) : rem.estado
                            color: rem.fase === "aviso" ? "#8a345f" : Theme.secundaria
                            font.pixelSize: 12
                            elide: Text.ElideRight
                            ToolTip.visible: estadoHover.hovered && truncated
                            ToolTip.text: text
                            HoverHandler { id: estadoHover }
                        }
                        CommandButton {
                            objectName: "detener"
                            implicitHeight: 36
                            text: "Detener"
                            glyph: "detener"
                            peligro: true
                            cuadrado: !ventana.amplia
                            enabled: rem.enTurno || rem.hablando || rem.manosLibres || rem.fase === "pensando"
                            onClicked: rem.cancelar()
                        }
                    }
                }
            }
        }

        Item { Layout.fillWidth: true; Layout.preferredWidth: 0 }
    }

    function enviar() {
        if (rem.enviar(borrador.text)) {
            borrador.clear()
            historial.irAlFinal()
        }
        borrador.forceActiveFocus()
    }

    Preferences {
        id: preferencias
        rem: ventana.rem
        onInspeccionarMemoria: inspectorMemoria.abrir(-1)
    }

    MemoriaSettings {
        id: inspectorMemoria
        rem: ventana.rem
        parent: Overlay.overlay
    }

    Vestuario {
        id: vestuario
        rem: ventana.rem
        parent: Overlay.overlay
    }

    Rendimiento {
        id: rendimiento
        motor: ventana.rem.rendimiento
        parent: Overlay.overlay
    }

    Dialog {
        id: confirmar
        objectName: "confirmacion"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(490, ventana.width - 38)
        modal: true
        title: "Confirmar acción"
        standardButtons: Dialog.Yes | Dialog.No
        onOpened: standardButton(Dialog.No).forceActiveFocus()
        onAccepted: rem.responderConfirmacion(true)
        onRejected: rem.responderConfirmacion(false)
        onClosed: if (rem.confirmacion.length) rem.responderConfirmacion(false)
        contentItem: Label {
            text: rem.confirmacion
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Theme.tinta
            padding: 10
        }
        Connections {
            target: rem
            function onConfirmacionCambiada() {
                if (rem.confirmacion.length)
                    confirmar.open()
                else
                    confirmar.close()
            }
        }
    }
}
