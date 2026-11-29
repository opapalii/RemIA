import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: panel
    required property var rem
    spacing: 8

    component Campo: TextField {
        Layout.fillWidth: true
        font.family: Theme.familia
        color: Theme.tinta
        background: Rectangle {
            radius: 9
            color: "white"
            border.color: parent.activeFocus ? Theme.violeta : Theme.borde
        }
    }

    component Selector: ComboBox {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        font.family: Theme.familia
        palette.text: Theme.tinta
        indicator: Image {
            width: 16
            height: 16
            x: parent.width - width - 10
            y: (parent.height - height) / 2
            source: Theme.icono("chevron")
        }
        background: Rectangle {
            radius: 9
            color: "white"
            border.color: parent.activeFocus ? Theme.violeta : Theme.borde
        }
    }

    component Opcion: CheckBox {
        id: opcion
        Layout.fillWidth: true
        implicitHeight: Math.max(30, contentItem.implicitHeight + 8)
        font.family: Theme.familia
        indicator: Rectangle {
            x: 2
            y: (opcion.height - height) / 2
            width: 18
            height: 18
            radius: 5
            color: opcion.checked ? Theme.violeta : "white"
            border.color: opcion.visualFocus ? Theme.violeta : Theme.borde
            Text {
                anchors.centerIn: parent
                text: opcion.checked ? "✓" : ""
                color: "white"
            }
        }
        contentItem: Text {
            text: opcion.text
            font: opcion.font
            color: Theme.tinta
            leftPadding: 27
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.Wrap
        }
    }

    function cargar() {
        const valores = rem.opcionesGaming()
        activo.checked = valores.activado
        combinacion.text = valores.atajo
        perfiles.clear()
        for (const p of valores.perfiles)
            perfiles.append(p)
        juegos.currentIndex = perfiles.count ? 0 : -1
    }

    function guardar() {
        const datos = []
        for (let i = 0; i < perfiles.count; ++i) {
            const p = perfiles.get(i)
            datos.push({ exe: p.exe, nombre: p.nombre, render: p.render, memoria: p.memoria,
                         vision: p.vision, liberar: p.liberar })
        }
        return rem.guardarGaming(activo.checked, combinacion.text, datos)
    }

    ListModel { id: perfiles }

    Label {
        Layout.fillWidth: true
        text: rem.gamingEstado
        textFormat: Text.PlainText
        color: Theme.violeta
        font.bold: true
        wrapMode: Text.Wrap
    }
    Opcion { id: activo; text: "Detectar juegos configurados" }
    Label { text: "Atajo global para hablar"; color: Theme.tinta }
    Campo {
        id: combinacion
        objectName: "atajoGaming"
        Accessible.name: "Atajo global para hablar"
        maximumLength: 24
        placeholderText: "Ctrl+Alt+F9"
    }
    Label { text: "Perfiles de juego"; color: Theme.tinta; font.bold: true }

    RowLayout {
        Layout.fillWidth: true
        Selector {
            id: juegos
            model: perfiles
            textRole: "nombre"
            Accessible.name: "Perfil de juego"
        }
        CommandButton {
            text: "Añadir"
            enabled: perfiles.count < 30
            onClicked: {
                perfiles.append({ exe: "", nombre: "Nuevo perfil", render: "suspendido",
                                  memoria: false, vision: false, liberar: false })
                juegos.currentIndex = perfiles.count - 1
                const ficha = fichas.itemAt(juegos.currentIndex)
                if (ficha)
                    ficha.editarNombre()
            }
        }
        CommandButton {
            text: "Quitar"
            enabled: juegos.currentIndex >= 0
            onClicked: perfiles.remove(juegos.currentIndex)
        }
    }
    Repeater {
        id: fichas
        model: perfiles
        delegate: ColumnLayout {
            id: ficha
            required property int index
            required property var model
            Layout.fillWidth: true
            visible: index === juegos.currentIndex
            function editarNombre() {
                nombre.selectAll()
                nombre.forceActiveFocus()
            }
            Campo {
                id: nombre
                Accessible.name: "Nombre del videojuego"
                placeholderText: "Nombre del videojuego"
                maximumLength: 60
                text: ficha.model.nombre
                onTextEdited: perfiles.setProperty(ficha.index, "nombre", text)
            }
            Campo {
                Accessible.name: "Ejecutable del videojuego"
                placeholderText: "Ejecutable · juego.exe"
                maximumLength: 80
                text: ficha.model.exe
                onTextEdited: perfiles.setProperty(ficha.index, "exe", text)
            }
            Label { text: "Renderizado durante la sesión"; color: Theme.tinta }
            Selector {
                Accessible.name: "Renderizado durante la sesión"
                model: ["Reducido · máximo 12 FPS", "Suspendido"]
                currentIndex: ficha.model.render === "reducido" ? 0 : 1
                onActivated: perfiles.setProperty(ficha.index, "render", currentIndex ? "suspendido" : "reducido")
            }
            Opcion {
                text: "Memoria independiente para este juego"
                checked: ficha.model.memoria
                onClicked: perfiles.setProperty(ficha.index, "memoria", checked)
            }
            Opcion {
                text: "Permitir OCR puntual de la ventana del juego"
                checked: ficha.model.vision
                onClicked: perfiles.setProperty(ficha.index, "vision", checked)
            }
            Opcion {
                text: "Liberar el modelo local de Ollama en reposo"
                checked: ficha.model.liberar
                onClicked: perfiles.setProperty(ficha.index, "liberar", checked)
            }
        }
    }

    Label {
        Layout.fillWidth: true
        color: Theme.secundaria
        wrapMode: Text.Wrap
        text: "La sesión empieza al enfocar el juego. Usa el atajo para hablar sin cambiar de ventana."
    }
}
