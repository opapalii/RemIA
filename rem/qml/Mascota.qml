import QtQuick
import QtQuick.Window

Window {
    id: mascota
    required property var control
    required property var rem
    objectName: "mascotaRemIA"
    title: "RemIA · Mascota"
    color: "transparent"
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
           | (control.encima ? Qt.WindowStaysOnTopHint : 0)
           | (control.atravesable ? Qt.WindowTransparentForInput : 0)

    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 14
        width: 116
        height: 34
        radius: 11
        color: "#292146"
        visible: mascota.rem.rendimiento.suspendido
        Text { anchors.centerIn: parent; text: "Reactivar avatar"; color: "white" }
    }

    Loader {
        id: live
        anchors.fill: parent
        active: mascota.visible && mascota.rem.gamingRender !== "suspendido" && !mascota.rem.vestuario.abierto &&
                !mascota.rem.rendimiento.suspendido && !!mascota.rem.avatarPlan.modelo
        Component.onCompleted: setSource("LiveAvatar.qml", { rem: mascota.rem, control: mascota.control })
        onStatusChanged: {
            if (status === Loader.Error)
                mascota.rem.avisarAvatar("Live2D · No se pudo iniciar Qt WebEngine.")
        }
    }

    Rectangle {
        anchors.top: parent.top
        anchors.topMargin: 4
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(mascota.width - 12, 260)
        height: respuesta.implicitHeight + 14
        radius: 12
        color: "#fffafe"
        border.color: Theme.borde
        visible: respuesta.text.length > 0

        Text {
            id: respuesta
            width: parent.width - 18
            anchors.centerIn: parent
            text: mascota.rem.propuesta || mascota.control.bocadillo
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
            color: Theme.tinta
            font.family: Theme.familia
            font.pixelSize: 13
        }
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: pressed && arrastrando ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        property point inicio
        property bool arrastrando: false

        onPressed: function(evento) {
            if (evento.button === Qt.LeftButton) {
                inicio = Qt.point(evento.x, evento.y)
                arrastrando = false
                mascota.control.iniciarArrastre()
            }
        }
        onPositionChanged: function(evento) {
            if (pressedButtons & Qt.LeftButton) {
                if (arrastrando || Math.hypot(evento.x - inicio.x, evento.y - inicio.y) > 6) {
                    arrastrando = true
                    mascota.control.arrastrar()
                }
            }
        }
        onReleased: function(evento) {
            if (evento.button === Qt.LeftButton)
                mascota.control.finArrastre()
        }
        onCanceled: mascota.control.finArrastre()
        onClicked: function(evento) {
            if (evento.button === Qt.RightButton)
                mascota.control.menu()
            else if (!arrastrando) {
                if (mascota.rem.propuesta) { mascota.rem.descartarPropuesta(); return }
                mascota.rem.rendimiento.despertar()
                if (live.item) live.item.tocar(evento.x, evento.y)
            }
        }
        onDoubleClicked: function(evento) {
            if (evento.button === Qt.LeftButton)
                mascota.rem.abrirCentro(-1)
        }
        onWheel: function(evento) {
            if (evento.angleDelta.y !== 0)
                mascota.control.redimensionar(evento.angleDelta.y > 0 ? 1 : -1)
        }
    }

    Rectangle {
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 6
        anchors.horizontalCenter: parent.horizontalCenter
        width: indicador.implicitWidth + 18
        height: 28
        radius: 9
        color: "#292146"
        visible: indicador.text.length > 0
        Text {
            id: indicador
            anchors.centerIn: parent
            text: mascota.rem.estadoMicrofono
            color: "white"
            font.pixelSize: 12
        }
        TapHandler { onTapped: mascota.rem.silenciarMicrofono() }
    }
}
