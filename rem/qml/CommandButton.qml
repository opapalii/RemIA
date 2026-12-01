import QtQuick
import QtQuick.Controls

Button {
    id: control
    property string glyph: ""
    property bool principal: false
    property bool marcado: false
    property bool cuadrado: false
    property bool peligro: false
    property bool discreto: false
    property color fondo: "white"
    property color resaltado: "#e7defa"
    property color tintaIcono: Theme.violeta

    implicitWidth: cuadrado ? 44 : implicitContentWidth + leftPadding + rightPadding
    implicitHeight: 42
    leftPadding: cuadrado ? 0 : 13
    rightPadding: leftPadding
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    font.family: Theme.familia
    font.pixelSize: 13
    font.weight: Font.DemiBold
    Accessible.name: text
    ToolTip.visible: cuadrado && (hovered || visualFocus)
    ToolTip.text: text
    ToolTip.delay: 430

    icon.source: glyph ? Theme.icono(glyph) : ""
    icon.width: 18
    icon.height: 18
    icon.color: principal ? "white" : peligro ? "#913766" : tintaIcono
    display: cuadrado ? AbstractButton.IconOnly : AbstractButton.TextBesideIcon
    palette.buttonText: principal ? "white" : peligro ? "#87345d" : Theme.tinta

    background: Rectangle {
        radius: 12
        color: control.principal ? (control.down ? "#463492" : control.hovered ? "#6855bf" : Theme.violeta)
             : control.peligro ? (control.hovered ? "#f9d1e7" : Theme.rosa)
             : control.marcado || control.down ? control.resaltado
             : control.hovered ? "#f0eafa" : control.discreto ? "transparent" : control.fondo
        border.width: control.visualFocus ? 2 : control.principal || control.discreto || control.marcado ? 0 : 1
        border.color: control.visualFocus ? "#9380e6" : Theme.borde
        Behavior on color { ColorAnimation { duration: 140 } }
    }
    opacity: enabled ? 1 : .40
}
