import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

ColumnLayout {
    id: panel
    required property var rem
    property string error: ""
    property var conducta: ({})

    function cargar() {
        const valores = rem.opcionesAvatar()
        modelo.text = valores.modelo
        runtime.text = valores.runtime
        fps.value = valores.fps
        conducta = rem.opcionesMascota()
        modo.currentIndex = Math.max(0, modo.indexOfValue(conducta.modo))
        paseos.currentIndex = Math.max(0, paseos.indexOfValue(conducta.frecuencia_movimiento))
        interacciones.currentIndex = Math.max(0, interacciones.indexOfValue(conducta.frecuencia_interacciones))
        error = ""
    }
    function guardar() {
        const cambios = {
            modo: modo.currentValue,
            frecuencia_movimiento: paseos.currentValue,
            frecuencia_interacciones: interacciones.currentValue
        }
        error = rem.guardarAvatar(modelo.text, runtime.text, fps.value, cambios)
        return !error
    }
    spacing: 9
    Label { text: "Personaje"; font.bold: true; color: Theme.tinta }
    Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: panel.rem.actividadPersonaje + "\n" + panel.rem.resumenPersonaje
        color: Theme.secundaria
    }
    Repeater {
        model: [
            ["felino", "Estilo felino ocasional"],
            ["iniciativa", "Permitir propuestas ocasionales"],
            ["silencio", "No molestar"],
            ["reloj", "Usar hora y día en las propuestas"],
            ["equipo", "Consultar batería y carga general de CPU"],
            ["reposo_windows", "Proponer en el escritorio tras 90 s sin actividad en Windows"],
            ["ventana_activa", "Reaccionar a cambios de ventana activa"]
        ]
        delegate: Switch {
            required property var modelData
            text: modelData[1]
            checked: panel.rem.opcionesPersonaje[modelData[0]]
            onClicked: panel.rem.cambiarPersonaje(modelData[0], checked)
        }
    }
    Switch {
        text: "Seguir el cursor con la mirada"
        checked: panel.rem.opcionesPersonaje.mirada
        onClicked: panel.rem.cambiarPersonaje("mirada", checked)
    }
    CommandButton {
        text: "Restablecer intereses del personaje"
        enabled: !panel.rem.enTurno
        onClicked: panel.rem.reiniciarPersonaje()
    }
    Switch {
        text: "Reaccionar al tocar el avatar"
        checked: panel.rem.opcionesPersonaje.gestos
        onClicked: panel.rem.cambiarPersonaje("gestos", checked)
    }
    CommandButton {
        text: "Opciones de la mascota de escritorio"
        visible: panel.rem && panel.rem.mascotaDisponible
        onClicked: panel.rem.menuMascota()
    }
    component SelectorMascota: ComboBox {
        Layout.preferredWidth: 155
        textRole: "etiqueta"
        valueRole: "id"
    }
    GridLayout {
        Layout.fillWidth: true
        columns: 2
        rowSpacing: 6
        Label { text: "Modo"; Layout.fillWidth: true }
        SelectorMascota {
            id: modo
            objectName: "modoMascota"
            model: panel.conducta.modos || []
            Accessible.name: "Modo de la mascota"
        }
        Label { text: "Frecuencia de paseo"; Layout.fillWidth: true }
        SelectorMascota {
            id: paseos
            objectName: "frecuenciaPaseo"
            model: panel.conducta.frecuencias || []
            Accessible.name: "Frecuencia de paseo"
        }
        Label { text: "Interacciones espontáneas"; Layout.fillWidth: true }
        SelectorMascota {
            id: interacciones
            objectName: "frecuenciaInteracciones"
            model: panel.conducta.frecuencias || []
            Accessible.name: "Interacciones espontáneas"
        }
    }
    Label { text: "Modelo Live2D"; font.bold: true; color: Theme.tinta }
    RowLayout {
        Layout.fillWidth: true
        TextField {
            id: modelo
            Layout.fillWidth: true
            placeholderText: "Sin avatar"
            Accessible.name: "Ruta del modelo Cubism"
        }
        CommandButton {
            text: "Elegir…"
            onClicked: archivo.open()
        }
    }

    CommandButton {
        text: "Desactivar avatar"
        enabled: modelo.text.length > 0
        onClicked: modelo.clear()
    }

    Label { text: "Carpeta del runtime"; font.bold: true; color: Theme.tinta }
    RowLayout {
        Layout.fillWidth: true
        TextField {
            id: runtime
            Layout.fillWidth: true
            placeholderText: "Archivos locales de Cubism y PixiJS"
            Accessible.name: "Carpeta del runtime Live2D"
        }
        CommandButton {
            text: "Elegir…"
            onClicked: carpeta.open()
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Label { text: "Límite de FPS"; font.bold: true; color: Theme.tinta; Layout.fillWidth: true }
        SpinBox {
            id: fps
            from: 10; to: 60; value: 30
            editable: true
            Accessible.name: "Límite de FPS del avatar"
        }
    }

    Label {
        Layout.fillWidth: true
        text: panel.error || (panel.rem ? panel.rem.avatarProblema : "")
        color: "#87345d"
        wrapMode: Text.Wrap
        visible: text.length > 0
    }

    FileDialog {
        id: archivo
        title: "Seleccionar modelo Cubism"
        nameFilters: ["Modelo Cubism (*.model3.json)"]
        onAccepted: modelo.text = panel.rem.rutaLocalAvatar(selectedFile)
    }

    FolderDialog {
        id: carpeta
        title: "Seleccionar carpeta del runtime"
        onAccepted: runtime.text = panel.rem.rutaLocalAvatar(selectedFolder)
    }
}
