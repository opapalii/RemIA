import QtQuick
import QtQuick.Controls

Item {
    id: fila
    required property string autor
    required property string mensaje
    required property string formato
    required property bool conRecuerdos
    required property real ancho
    signal mostrarRecuerdos()
    readonly property bool propia: autor === "Tú"
    readonly property bool aviso: autor === "Aviso"
    readonly property int separacion: 10
    width: ancho
    height: burbuja.height + firma.implicitHeight + 7

    Rectangle {
        id: avatar
        x: fila.propia ? parent.width - width : 0
        y: 2
        width: 34
        height: width
        radius: 10
        color: fila.aviso ? Theme.rosa : fila.propia ? "#e7dcf8" : "transparent"

        Image {
            anchors.centerIn: parent
            width: fila.propia || fila.aviso ? 17 : parent.width
            height: width
            source: Theme.icono(fila.propia ? "usuario" : fila.aviso ? "aviso" : "remia")
            sourceSize.width: width * 2
            sourceSize.height: height * 2
            mipmap: true
        }
    }

    Label {
        id: firma
        anchors.left: fila.propia ? undefined : burbuja.left
        anchors.right: fila.propia ? burbuja.right : undefined
        text: fila.autor
        color: fila.propia || fila.aviso ? Theme.secundaria : Theme.violeta
        font.pixelSize: 12
        font.weight: Font.DemiBold
    }

    Rectangle {
        id: burbuja
        objectName: "burbuja"
        x: fila.propia ? avatar.x - width - fila.separacion : avatar.width + fila.separacion
        y: firma.implicitHeight + 7
        width: Math.max(55, Math.min(fila.width - 55, fila.width * .83, cuerpo.implicitWidth + 30))
        height: cuerpo.contentHeight + 22 + (fila.conRecuerdos ? usados.implicitHeight : 0)
        radius: 16
        color: fila.aviso ? "#fff2f8" : fila.propia ? "#eae2fa" : "#ffffff"
        border.width: 1
        border.color: fila.aviso ? "#f3d9e9" : fila.propia ? "#dfd3f4" : "#eae6f3"

        TextEdit {
            id: cuerpo
            objectName: "cuerpoMensaje"
            x: 15
            y: 11
            width: Math.max(1, parent.width - 30)
            clip: true
            text: fila.formato || fila.mensaje
            textFormat: fila.formato ? TextEdit.RichText : TextEdit.PlainText
            color: Theme.tinta
            selectedTextColor: Theme.tinta
            selectionColor: "#dfd2fc"
            font.family: Theme.familia
            font.pixelSize: 15
            readOnly: true
            selectByMouse: true
            persistentSelection: true
            wrapMode: TextEdit.Wrap
            Accessible.name: fila.autor
            onLinkActivated: function(link) {
                if (fila.formato.startsWith('<div id="fuentesConsulta">') && link.startsWith("https://"))
                    Qt.openUrlExternally(link)
            }
        }
        ToolButton {
            id: usados
            x: 7
            y: cuerpo.y + cuerpo.contentHeight
            visible: fila.conRecuerdos
            text: "Recuerdos usados"
            font.pixelSize: 12
            palette.buttonText: Theme.violeta
            background: Rectangle { radius: 6; color: usados.hovered ? Theme.lavanda : "transparent" }
            onClicked: fila.mostrarRecuerdos()
        }
    }
}
