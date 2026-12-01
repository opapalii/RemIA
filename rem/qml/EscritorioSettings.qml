import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: escritorio
    required property var rem
    signal ordenEnviada
    property var rutinas: []
    property string error: ""
    property string editando: ""

    function cargar() {
        rutinas = rem.opcionesRutinas ? rem.opcionesRutinas() : []
        error = ""
        editando = ""
        nombre.text = ""
        frase.text = ""
        pasos.text = ""
    }

    function enviar(texto) {
        if (rem.enviar(texto))
            ordenEnviada()
        else
            error = "Espera a que termine el turno e indica una orden."
    }

    Flow {
        Layout.fillWidth: true
        spacing: 4
        Button { text: "Aplicaciones instaladas"; onClicked: escritorio.enviar("lista las aplicaciones instaladas") }
        Button { text: "Recordatorios"; onClicked: escritorio.enviar("lista recordatorios") }
        Button { text: "Temporizadores"; onClicked: escritorio.enviar("lista temporizadores") }
        Button { text: "Tareas"; onClicked: escritorio.enviar("lista tareas") }
    }
    TextField {
        id: orden
        Layout.fillWidth: true
        Accessible.name: "Orden de escritorio"
        placeholderText: "Pon un temporizador de 5 minutos"
        onAccepted: escritorio.enviar(text)
    }
    Button { text: "Enviar orden"; onClicked: escritorio.enviar(orden.text) }
    Label {
        text: "Rutinas"
        color: Theme.tinta
        font.bold: true
    }
    Repeater {
        model: escritorio.rutinas
        delegate: RowLayout {
            required property var modelData
            Layout.fillWidth: true
            Label {
                text: modelData.nombre
                textFormat: Text.PlainText
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Button { text: "Ejecutar"; onClicked: escritorio.enviar("ejecuta rutina " + modelData.nombre) }
            Button {
                text: "Editar"
                onClicked: {
                    nombre.text = modelData.nombre
                    frase.text = modelData.frase
                    pasos.text = modelData.ordenes
                    escritorio.editando = modelData.nombre
                }
            }
            Button {
                text: "Eliminar"
                onClicked: {
                    borrar.nombre = modelData.nombre
                    borrar.open()
                }
            }
        }
    }
    TextField { id: nombre; Layout.fillWidth: true; placeholderText: "Nombre de la rutina"; Accessible.name: placeholderText }
    TextField { id: frase; Layout.fillWidth: true; placeholderText: "Frase para ejecutarla"; Accessible.name: placeholderText }
    TextArea {
        id: pasos
        Layout.fillWidth: true
        Layout.minimumHeight: 65
        placeholderText: "Una acción por línea, por ejemplo «Abre Steam»"
        Accessible.name: "Acciones de la rutina"
        wrapMode: Text.Wrap
        selectByMouse: true
    }
    Button {
        text: "Guardar rutina"
        onClicked: {
            escritorio.error = rem.guardarRutina(nombre.text, frase.text, pasos.text, escritorio.editando)
            if (!escritorio.error)
                escritorio.cargar()
        }
    }
    Label {
        visible: text.length > 0
        text: escritorio.error
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        Layout.fillWidth: true
    }
    Dialog {
        id: borrar
        property string nombre: ""
        title: "Eliminar rutina"
        modal: true
        standardButtons: Dialog.Yes | Dialog.No
        onAccepted: {
            escritorio.error = rem.borrarRutina(nombre)
            if (!escritorio.error)
                escritorio.cargar()
        }
    }
}
