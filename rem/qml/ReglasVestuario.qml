import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: reglas
    required property var galeria
    required property var fichas
    property var opciones: []
    property var modos: [
        { id: "normal", nombre: "Normal" },
        { id: "concentracion", nombre: "Concentración" },
        { id: "gaming", nombre: "Gaming" }
    ]
    modal: true
    title: "Cambios automáticos"

    function abrir() {
        opciones = [{ id: "", nombre: "Sin asignar" }].concat(
            fichas.filter(f => !f.problema))
        const ajustes = galeria.reglas()
        activo.checked = ajustes.automatico
        error.text = ""
        turnos.clear()
        for (const h of ajustes.horarios)
            turnos.append(h)
        for (let i = 0; i < modos.length; ++i)
            porModo.itemAt(i).selector.currentIndex = indice(ajustes.por_modo[modos[i].id])
        open()
    }
    function indice(id) {
        return Math.max(0, opciones.findIndex(f => f.id === id))
    }

    ListModel { id: turnos }
    contentItem: ColumnLayout {
        CheckBox {
            id: activo
            text: "Activar cambios automáticos"
            palette.windowText: Theme.tinta
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ColumnLayout {
                width: parent.width
                Label { text: "Asignaciones por modo"; color: Theme.tinta; font.bold: true }
                Repeater {
                    id: porModo
                    model: reglas.modos
                    RowLayout {
                        required property var modelData
                        property alias selector: avatar
                        Layout.fillWidth: true
                        Label { text: modelData.nombre; color: Theme.tinta; Layout.preferredWidth: 110 }
                        ComboBox {
                            id: avatar
                            Layout.fillWidth: true
                            model: reglas.opciones
                            textRole: "nombre"
                            valueRole: "id"
                            Accessible.name: "Avatar para " + modelData.nombre
                        }
                    }
                }
                Label { text: "Horario diario"; color: Theme.tinta; font.bold: true }
                Label {
                    Layout.fillWidth: true
                    text: "Cada horario se aplica hasta el siguiente. La asignación por modo tiene prioridad."
                    color: Theme.secundaria
                    wrapMode: Text.Wrap
                }
                Repeater {
                    model: turnos
                    RowLayout {
                        id: fila
                        required property int index
                        required property var model
                        Layout.fillWidth: true
                        TextField {
                            Layout.preferredWidth: 68
                            text: fila.model.hora
                            maximumLength: 5
                            Accessible.name: "Hora local"
                            onTextEdited: turnos.setProperty(fila.index, "hora", text)
                        }
                        ComboBox {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            model: reglas.opciones
                            textRole: "nombre"
                            valueRole: "id"
                            currentIndex: reglas.indice(fila.model.id)
                            Accessible.name: "Avatar programado"
                            onActivated: turnos.setProperty(fila.index, "id", currentValue)
                        }
                        CommandButton { text: "Quitar"; onClicked: turnos.remove(fila.index) }
                    }
                }
                CommandButton {
                    text: "Añadir horario"
                    enabled: turnos.count < 12
                    onClicked: turnos.append({ hora: "08:00", id: "" })
                }
            }
        }
        Label {
            id: error
            Layout.fillWidth: true
            textFormat: Text.PlainText
            color: "#79406c"
            wrapMode: Text.Wrap
        }
        CommandButton {
            text: "Guardar reglas"
            Layout.fillWidth: true
            principal: true
            onClicked: {
                const modo = ({})
                for (let i = 0; i < reglas.modos.length; ++i)
                    modo[reglas.modos[i].id] = porModo.itemAt(i).selector.currentValue || ""
                const horarios = []
                for (let i = 0; i < turnos.count; ++i) {
                    const h = turnos.get(i)
                    horarios.push({ hora: h.hora, id: h.id })
                }
                error.text = reglas.galeria.guardarReglas(activo.checked, modo, horarios)
                if (!error.text)
                    reglas.close()
            }
        }
    }
}
