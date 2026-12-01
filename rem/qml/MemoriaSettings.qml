import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs as Archivos
import QtQuick.Layouts

Dialog {
    id: inspector
    objectName: "inspectorMemoria"
    required property var rem
    property int filaTurno: -1
    property int pagina: 0
    property bool mas: false
    property var filas: []
    property var categorias: [""]
    property var desactivadas: []
    property var detalle: null
    property var revisiones: []
    property var entidades: []
    property var traza: []
    property var narrativa: null
    property string mensaje: ""
    anchors.centerIn: parent
    width: Math.min(640, parent.width - 30)
    height: Math.min(620, parent.height - 30)
    title: filaTurno >= 0 ? "Recuerdos usados en la respuesta" : "Memoria local"
    modal: true
    focus: true
    header: null
    padding: 18
    palette.window: "#faf8ff"
    palette.windowText: Theme.tinta
    palette.text: Theme.tinta
    palette.base: "white"
    palette.placeholderText: Theme.secundaria
    palette.button: Theme.lavanda
    palette.buttonText: Theme.tinta
    palette.highlight: Theme.lavanda
    palette.highlightedText: Theme.tinta
    palette.mid: Theme.borde
    background: Rectangle { radius: 21; color: "#faf8ff"; border.color: Theme.borde }
    Overlay.modal: Rectangle { color: "#79251b46" }

    function abrir(fila) {
        if (rem.memoriaOcupada)
            return
        filaTurno = fila
        detalle = null
        narrativa = null
        traza = []
        mensaje = ""
        open()
        if (fila >= 0)
            rem.operarMemoria("traza", {fila: fila})
        else
            buscar(0)
    }

    function buscar(destino, mantenerMensaje = false) {
        if (!mantenerMensaje)
            mensaje = ""
        detalle = null
        narrativa = null
        rem.operarMemoria("buscar", {
            consulta: consulta.text, categoria: filtro.currentIndex > 0 ? filtro.currentText : "",
            pagina: destino
        })
    }

    Connections {
        target: inspector.rem
        function onMemoriaResultado(r) {
            if (!inspector.visible)
                return
            if (r.error || r.mensaje)
                inspector.mensaje = r.error || r.mensaje
            if (r.error)
                return
            if (r.accion === "buscar") {
                const anterior = filtro.currentText
                inspector.categorias = ["Todas"].concat(r.categorias)
                filtro.currentIndex = Math.max(0, inspector.categorias.indexOf(anterior))
                inspector.desactivadas = r.desactivadas
                inspector.filas = r.filas
                inspector.pagina = r.pagina
                inspector.mas = r.mas
                if (r.aviso && !inspector.mensaje)
                    inspector.mensaje = "Índice semántico: " + r.aviso
            } else if (r.accion === "detalle") {
                inspector.detalle = r.detalle
                inspector.revisiones = r.revisiones
                inspector.entidades = r.entidades
                valor.text = r.detalle.valor
                categoria.text = r.detalle.categoria
                importancia.value = r.detalle.importancia
                caducidad.text = r.detalle.caduca_en || ""
                revision.currentIndex = 0
            } else if (r.accion === "traza") {
                inspector.traza = r.traza
            } else if (r.accion === "narrativa") {
                inspector.narrativa = r.narrativa
            } else if (["actualizar", "borrar", "restaurar", "categoria", "importar"].includes(r.accion)) {
                inspector.buscar(0, true)
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                text: inspector.title
                color: Theme.tinta
                font.family: Theme.titular
                font.bold: true
                font.pixelSize: 24
                wrapMode: Text.Wrap
            }
            CommandButton { text: "Cerrar"; glyph: "cerrar"; cuadrado: true; onClicked: inspector.close() }
        }

        Label {
            Layout.fillWidth: true
            visible: text.length > 0
            text: inspector.rem.memoriaOcupada ? "Procesando…" : inspector.mensaje
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Theme.secundaria
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: inspector.filaTurno < 0 && !inspector.detalle && inspector.narrativa === null
            enabled: inspector.rem.memoriaDisponible && !inspector.rem.memoriaOcupada

            RowLayout {
                Layout.fillWidth: true
                TextField {
                    id: consulta
                    objectName: "consultaMemoria"
                    Layout.fillWidth: true
                    placeholderText: "Buscar recuerdos por significado"
                    Accessible.name: placeholderText
                    maximumLength: 4000
                    onAccepted: inspector.buscar(0)
                }
                Button { text: "Buscar"; onClicked: inspector.buscar(0) }
            }
            RowLayout {
                Layout.fillWidth: true
                ComboBox {
                    id: filtro
                    Layout.fillWidth: true
                    model: inspector.categorias
                    Accessible.name: "Categoría de memoria"
                    onActivated: inspector.buscar(0)
                }
                CheckBox {
                    text: "Usar en el chat"
                    enabled: filtro.currentIndex > 0
                    checked: filtro.currentIndex > 0 && !inspector.desactivadas.includes(filtro.currentText)
                    onClicked: inspector.rem.operarMemoria("categoria", {categoria: filtro.currentText, activa: checked})
                }
            }

            ListView {
                id: lista
                objectName: "listaMemoria"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 4
                model: inspector.filas
                ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate {
                    id: resumen
                    required property var modelData
                    width: lista.width - 12
                    padding: 12
                    text: modelData.categoria + " · " + modelData.valor.slice(0, 140)
                    background: Rectangle {
                        radius: 9
                        color: resumen.hovered || resumen.visualFocus ? Theme.lavanda : "white"
                        border.color: Theme.borde
                    }
                    contentItem: Label {
                        text: resumen.text
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                    }
                    onClicked: inspector.rem.operarMemoria("detalle", {id: modelData.id})
                }
                Label {
                    anchors.centerIn: parent
                    visible: lista.count === 0 && !inspector.rem.memoriaOcupada
                    text: "Sin recuerdos"
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Button { text: "Anterior"; enabled: inspector.pagina > 0; onClicked: inspector.buscar(inspector.pagina - 1) }
                Label { text: "Página " + (inspector.pagina + 1) }
                Button { text: "Siguiente"; enabled: inspector.mas; onClicked: inspector.buscar(inspector.pagina + 1) }
                Item { Layout.fillWidth: true }
                Button { text: "Estado narrativo"; onClicked: inspector.rem.operarMemoria("narrativa", {}) }
            }
            RowLayout {
                Button { text: "Importar"; onClicked: importar.open() }
                Button { text: "Exportar"; onClicked: exportar.open() }
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: inspector.filaTurno < 0 && !!inspector.detalle
            enabled: !inspector.rem.memoriaOcupada
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                width: parent.width - 12
                Label {
                    Layout.fillWidth: true
                    text: inspector.detalle
                          ? "Origen: " + inspector.detalle.origen + "\nCreado: " + inspector.detalle.creado_en
                            + "\nModificado: " + inspector.detalle.actualizado_en
                          : ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                }
                Label { text: "Contenido" }
                TextArea {
                    id: valor
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(165, Math.max(75, contentHeight + 20))
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    Accessible.name: "Contenido del recuerdo"
                    background: Rectangle { radius: 8; color: "white"; border.color: Theme.borde }
                }
                RowLayout {
                    Label { text: "Categoría" }
                    TextField { id: categoria; Layout.fillWidth: true; Accessible.name: "Categoría"; maximumLength: 100 }
                    Label { text: "Importancia" }
                    SpinBox { id: importancia; from: 1; to: 5; Accessible.name: "Importancia" }
                }
                TextField {
                    id: caducidad
                    Layout.fillWidth: true
                    placeholderText: "Caducidad ISO 8601 (opcional)"
                    Accessible.name: placeholderText
                }
                RowLayout {
                    visible: inspector.entidades.length > 0
                    ComboBox { id: entidad; model: inspector.entidades; Accessible.name: "Entidad mencionada" }
                    Button {
                        text: "Ver recuerdos relacionados"
                        onClicked: {
                            consulta.text = entidad.currentText
                            filtro.currentIndex = 0
                            inspector.buscar(0)
                        }
                    }
                }
                RowLayout {
                    visible: inspector.revisiones.length > 0
                    ComboBox {
                        id: revision
                        Layout.fillWidth: true
                        model: inspector.revisiones
                        textRole: "updated_at"
                        Accessible.name: "Fecha de la revisión"
                    }
                    Button {
                        text: "Restaurar revisión"
                        enabled: revision.currentIndex >= 0
                        onClicked: inspector.rem.operarMemoria("restaurar", {
                            id: inspector.detalle.id, esperado: inspector.detalle.actualizado_en,
                            revision: inspector.revisiones[revision.currentIndex].id
                        })
                    }
                }
                Label {
                    Layout.fillWidth: true
                    visible: inspector.revisiones.length > 0
                    text: revision.currentIndex >= 0 && inspector.revisiones[revision.currentIndex]
                          ? inspector.revisiones[revision.currentIndex].value : ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                }
                RowLayout {
                    Button { text: "Volver"; onClicked: inspector.buscar(inspector.pagina) }
                    Button {
                        text: "Guardar cambios"
                        onClicked: inspector.rem.operarMemoria("actualizar", {
                            id: inspector.detalle.id, esperado: inspector.detalle.actualizado_en,
                            valor: valor.text, categoria: categoria.text,
                            importancia: importancia.value, caduca_en: caducidad.text
                        })
                    }
                    Button { text: "Eliminar…"; onClicked: borrar.open() }
                }
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: inspector.filaTurno >= 0 || inspector.narrativa !== null
            contentWidth: availableWidth
            clip: true
            ColumnLayout {
                width: parent.width - 12
                Repeater {
                    model: inspector.traza
                    delegate: Label {
                        required property var modelData
                        Layout.fillWidth: true
                        text: modelData ? modelData.category + " · " + modelData.source + " · " + modelData.updated_at
                                          + "\n" + modelData.value : "Recuerdo eliminado o no disponible"
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                    }
                }
                Label {
                    visible: inspector.narrativa !== null
                    Layout.fillWidth: true
                    text: "Estado ficticio del personaje\n" + (inspector.narrativa || "")
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                }
                Button {
                    visible: inspector.narrativa !== null
                    text: "Volver"
                    onClicked: inspector.buscar(inspector.pagina)
                }
            }
        }
    }

    Dialog {
        id: borrar
        anchors.centerIn: parent
        modal: true
        title: "¿Eliminar este recuerdo y sus revisiones?"
        background: Rectangle { radius: 12; color: "#faf8ff"; border.color: Theme.borde }
        standardButtons: Dialog.Yes | Dialog.No
        onOpened: standardButton(Dialog.No).forceActiveFocus()
        onAccepted: inspector.rem.operarMemoria("borrar", {
            id: inspector.detalle.id, esperado: inspector.detalle.actualizado_en
        })
    }
    Archivos.FileDialog {
        id: importar
        title: "Importar memoria"
        nameFilters: ["Memoria de RemIA (*.json)"]
        onAccepted: inspector.rem.operarMemoria("importar", {url: selectedFile.toString()})
    }
    Archivos.FileDialog {
        id: exportar
        title: "Exportar memoria"
        fileMode: Archivos.FileDialog.SaveFile
        defaultSuffix: "json"
        nameFilters: ["Memoria de RemIA (*.json)"]
        onAccepted: inspector.rem.operarMemoria("exportar", {url: selectedFile.toString()})
    }
}
