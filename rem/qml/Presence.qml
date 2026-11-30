import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Rectangle {
    id: panel
    required property var rem
    property bool portada: false
    property bool enEscena: false
    readonly property string fase: rem ? rem.fase : "lista"
    readonly property color acento: fase === "hablando" ? "#a9e7fb"
        : fase === "escuchando" ? "#ffc8e6"
        : fase === "pensando" ? "#c9b7ff"
        : fase === "aviso" ? "#ffc1d8" : "#d7cef5"

    radius: width * .077
    color: enEscena && rem.avatarPlan.modelo ? "transparent" : "#191533"
    implicitHeight: escenario.y + escenario.height + ficha.height - 7

    Item {
        id: escenario
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 6
        height: panel.rem.avatarPlan.modelo && (panel.enEscena || !panel.rem.mascotaActiva)
                ? (panel.enEscena ? panel.height - 12 : width * (panel.portada ? 1 : .875)) : 0
        CommandButton {
            anchors.centerIn: parent
            text: "Reactivar avatar"
            visible: escenario.height > 0 && panel.rem.rendimiento.suspendido
            onClicked: panel.rem.rendimiento.despertar()
        }
    }

    Loader {
        id: live
        anchors.fill: escenario
        active: panel.visible && panel.rem && panel.rem.gamingRender !== "suspendido" &&
                !panel.rem.vestuario.abierto && !panel.rem.rendimiento.suspendido &&
                (panel.enEscena || !panel.rem.mascotaActiva) && !!panel.rem.avatarPlan.modelo &&
                panel.Window.window && panel.Window.window.visible && panel.Window.visibility !== Window.Minimized
        Component.onCompleted: setSource("LiveAvatar.qml", { rem: panel.rem })
        onStatusChanged: {
            if (status === Loader.Error && panel.rem)
                panel.rem.avisarAvatar("Live2D · No se pudo iniciar Qt WebEngine.")
        }
    }

    MouseArea {
        anchors.fill: escenario
        enabled: live.item && live.item.lista
        hoverEnabled: enabled && panel.rem.opcionesPersonaje.mirada
        Timer {
            id: enviarMirada
            interval: 34
            onTriggered: if (live.item) live.item.estado()
        }
        onPositionChanged: function(e) {
            if (hoverEnabled) {
                live.item.miradaLocal = Qt.point(2 * e.x / width - 1, 1 - 2 * e.y / height)
                if (!enviarMirada.running) enviarMirada.start()
            }
        }
        onExited: if (live.item) { live.item.miradaLocal = Qt.point(0, 0); live.item.estado() }
        onClicked: function(e) { if (live.item) live.item.tocar(e.x, e.y) }
    }

    Rectangle {
        anchors.fill: parent
        radius: panel.radius
        color: "transparent"
        border.color: "#64578e"
        border.width: 1
        visible: !panel.enEscena || !panel.rem.avatarPlan.modelo
    }

    RowLayout {
        id: ficha
        visible: !panel.enEscena || !panel.rem.avatarPlan.modelo
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: panel.width < 220 ? 12 : 18
        anchors.rightMargin: anchors.leftMargin
        height: panel.width < 220 ? 64 : 73
        spacing: 6

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 3
            Label {
                text: "RemIA"
                color: "#faf6ff"
                font.family: Theme.titular
                font.pixelSize: panel.width < 220 ? 18 : 22
                font.weight: Font.Bold
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Rectangle {
                    Layout.preferredWidth: 6
                    Layout.preferredHeight: 6
                    radius: 3
                    color: panel.acento
                }
                Label {
                    Layout.fillWidth: true
                    text: {
                        switch (panel.fase) {
                        case "hablando": return "Hablando"
                        case "escuchando": return "Escuchando"
                        case "pensando": return "Procesando"
                        case "cancelando": return "Cancelando"
                        case "aviso": return "Aviso de voz"
                        default: return panel.rem.actividadPersonaje
                        }
                    }
                    color: panel.acento
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
            }
        }

        Rectangle {
            Layout.preferredWidth: panel.width < 220 ? 58 : 72
            Layout.preferredHeight: 34
            radius: 11
            color: "#2b234b"
            border.color: "#4d406f"

            Wave {
                anchors.centerIn: parent
                nivel: panel.rem ? panel.rem.nivel : 0
                animada: panel.visible && panel.fase === "escuchando"
                tinta: panel.acento
            }
        }
    }
}
