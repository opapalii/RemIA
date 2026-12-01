import QtQuick

Row {
    id: onda
    property real nivel: 0
    property bool animada: false
    property color tinta: "#af9be8"
    readonly property var perfil: [4, 8, 13, 8, 18, 25, 13, 19, 11, 7, 4]
    spacing: 3
    height: 28
    Repeater {
        model: onda.perfil.length
        Rectangle {
            id: barraOnda
            required property int index
            anchors.verticalCenter: onda.verticalCenter
            width: 2
            height: 3 + onda.perfil[index] * Math.min(1, onda.nivel * 2.4 + .19)
            radius: 1
            color: onda.tinta
            opacity: .55 + index % 4 * .12
            Behavior on height { NumberAnimation { duration: 105; easing.type: Easing.OutQuad } }
            SequentialAnimation on scale {
                running: onda.animada
                loops: Animation.Infinite
                PauseAnimation { duration: index * 24 }
                NumberAnimation { to: 1.38; duration: 260; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 350; easing.type: Easing.InOutSine }
                onStopped: barraOnda.scale = 1
            }
        }
    }
}
