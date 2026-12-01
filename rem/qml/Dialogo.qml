import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: caja
    objectName: "dialogoPersonaje"
    required property var rem
    required property var mensajes
    property string frase: ""
    readonly property var turno: mensajes.ultima
    readonly property string contenido: frase || turno.texto || "¿De qué hablamos?"
    property int caracteres: 0
    property bool saltado: false
    property int fila: turno.fila
    onFilaChanged: { frase = ""; caracteres = 0; saltado = false }
    onFraseChanged: { caracteres = 0; saltado = !frase }
    radius: 17
    color: "#292146"
    Connections {
        target: caja.rem
        function onFraseReproducida(texto) { caja.frase = texto }
    }
    Timer {
        interval: 32
        repeat: true
        running: caja.visible && !caja.saltado && caja.caracteres < caja.contenido.length
        onTriggered: caja.caracteres = Math.min(caja.caracteres + 3, caja.contenido.length)
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        RowLayout {
            Label {
                text: caja.frase ? "RemIA" : caja.turno.autor
                Layout.fillWidth: true
                color: "#e0caff"
                font.bold: true
            }
            ToolButton {
                text: "Mostrar todo"
                visible: !caja.saltado && caja.caracteres < caja.contenido.length
                palette.buttonText: "white"
                onClicked: caja.saltado = true
            }
        }
        Label {
            Layout.fillWidth: true
            visible: text.length > 0
            text: caja.rem.estadoConsulta || ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: "#e0caff"
            font.pixelSize: 11
        }
        ScrollView {
            id: lectura
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            Label {
                width: lectura.availableWidth
                text: caja.saltado ? caja.contenido : caja.contenido.slice(0, caja.caracteres)
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.pixelSize: 17
                color: "white"
            }
        }
    }
}
