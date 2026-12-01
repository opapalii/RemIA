import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: panel
    objectName: "rendimiento"
    required property var motor
    readonly property var datos: motor ? motor.datos : ({})
    anchors.centerIn: parent
    width: Math.min(parent.width - 28, 620)
    height: Math.min(parent.height - 28, 560)
    modal: true
    focus: true
    padding: 18
    onOpened: motor.mostrar(true)
    onClosed: motor.mostrar(false)
    background: Rectangle { radius: 21; color: "#faf8ff"; border.color: Theme.borde }
    Overlay.modal: Rectangle { color: "#79251b46" }

    function numero(valor, unidad) {
        return typeof valor === "number" ? valor.toLocaleString(Qt.locale(), "f", 2) + unidad : "—"
    }

    component Medida: Rectangle {
        property string etiqueta
        property string valor
        Layout.fillWidth: true
        implicitHeight: 65
        radius: 12
        color: "#eee9fa"
        Column {
            anchors.fill: parent
            anchors.margins: 10
            spacing: 2
            Label { text: parent.parent.etiqueta; color: Theme.secundaria; font.pixelSize: 12 }
            Label { text: parent.parent.valor; color: Theme.tinta; font.bold: true; font.pixelSize: 17 }
        }
    }

    contentItem: ColumnLayout {
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                text: "Rendimiento"
                color: Theme.tinta
                font.family: Theme.titular
                font.bold: true
                font.pixelSize: 27
            }
            CommandButton { text: "Cerrar"; glyph: "cerrar"; cuadrado: true; onClicked: panel.close() }
        }
        RowLayout {
            Layout.fillWidth: true
            ComboBox {
                id: selector
                objectName: "perfilRendimiento"
                Layout.fillWidth: true
                textRole: "nombre"
                valueRole: "id"
                model: [{ nombre: "Equilibrado", id: "equilibrado" }, { nombre: "Gaming", id: "gaming" },
                        { nombre: "Bajo consumo", id: "bajo" }]
                currentIndex: Math.max(0, indexOfValue(panel.motor.perfil))
                Accessible.name: "Perfil de rendimiento"
                palette.text: Theme.tinta
                palette.base: "white"
                background: Rectangle {
                    radius: 9
                    color: "white"
                    border.color: selector.visualFocus ? Theme.violeta : Theme.borde
                }
                indicator: Image {
                    width: 17
                    height: 17
                    x: selector.width - width - 12
                    y: (selector.height - height) / 2
                    source: Theme.icono("chevron")
                }
                onActivated: mensaje.text = panel.motor.guardar(currentValue)
            }
            Label { text: "Activo · " + panel.motor.efectivo; color: Theme.secundaria }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: selector.currentIndex === 0 ? "Respeta los FPS del avatar y reutiliza Whisper durante pausas breves."
                : selector.currentIndex === 1 ? "Limita el avatar a 12 FPS y libera Ollama local tras responder."
                : "Suspende Live2D en reposo y reduce el tiempo de residencia de los modelos."
            color: Theme.secundaria
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            GridLayout {
                width: parent.width
                columns: 2
                rowSpacing: 7
                columnSpacing: 7
                Medida { etiqueta: "Primer audio"; valor: panel.numero(panel.datos.audio, " s") }
                Medida { etiqueta: "Primer token"; valor: panel.numero(panel.datos.token, " s") }
                Medida { etiqueta: "Primer fragmento"; valor: panel.numero(panel.datos.fragmento, " s") }
                Medida { etiqueta: "Final de voz (VAD)"; valor: panel.numero(panel.datos.vad, " s") }
                Medida { etiqueta: "Transcripción"; valor: panel.numero(panel.datos.stt, " s") }
                Medida { etiqueta: "Síntesis del primer fragmento"; valor: panel.numero(panel.datos.tts, " s") }
                Medida { etiqueta: "Preparación del PCM"; valor: panel.numero(panel.datos.preparacion_audio, " s") }
                Medida { etiqueta: "Arranque del reproductor"; valor: panel.numero(panel.datos.reproduccion, " s") }
                Medida { etiqueta: "Tiempo de respuesta"; valor: panel.numero(panel.datos.respuesta, " s") }
                Medida { etiqueta: "Captura y arranque del trabajador"; valor: panel.numero(panel.datos.vision_captura_ms, " ms") }
                Medida { etiqueta: "OCR de imagen"; valor: panel.numero(panel.datos.vision_ocr_ms, " ms") }
                Medida { etiqueta: "Respuesta de visión"; valor: panel.numero(panel.datos.vision_inferencia, " s") }
                Medida { etiqueta: "CPU acumulada del OCR"; valor: panel.numero(panel.datos.vision_cpu_ms, " ms") }
                Medida { etiqueta: "Pico de RAM del trabajador"; valor: panel.numero(panel.datos.vision_pico_mib, " MiB") }
                Medida { etiqueta: "CPU de RemIA y sus procesos"; valor: panel.numero(panel.datos.cpu, " % de un núcleo") }
                Medida { etiqueta: "RAM de RemIA y sus procesos"; valor: panel.numero(panel.datos.ram, " MiB") }
                Medida { etiqueta: "GPU del equipo"; valor: panel.numero(panel.datos.carga, " %") + " · " + panel.numero(panel.datos.temperatura, " °C") }
                Medida { etiqueta: "VRAM global · Ollama local"; valor: panel.numero(panel.datos.vram, " MiB") + " · " + panel.numero(panel.datos.ollama, " MiB") }
            }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Theme.secundaria
            text: (panel.datos.procesos || "—") + " procesos · Voz " + (panel.datos.voz ? "residente" : "en reposo")
                  + " · Whisper " + (panel.datos.whisper ? "residente" : "en reposo")
                  + " · Ollama " + (typeof panel.datos.ollama_residente !== "boolean" ? "sin datos"
                                   : panel.datos.ollama_residente ? "residente" : "en reposo")
        }
        Label { id: mensaje; visible: text.length; Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText }
        CommandButton { text: "Actualizar métricas"; onClicked: panel.motor.actualizar() }
    }
}
