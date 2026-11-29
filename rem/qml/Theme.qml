pragma Singleton
import QtQuick

QtObject {
    readonly property color tinta: "#211b3d"
    readonly property color secundaria: "#635c7a"
    readonly property color violeta: "#5846ad"
    readonly property color lavanda: "#ede8fc"
    readonly property color hielo: "#e5f4fc"
    readonly property color rosa: "#fce5f2"
    readonly property color borde: "#e6e1f3"
    readonly property string familia: "Segoe UI"
    readonly property string titular: Qt.platform.os === "windows" ? "Segoe UI Variable Display" : "Sans Serif"
    function icono(nombre) { return Qt.resolvedUrl("../assets/iconos/" + nombre + ".svg") }
}
