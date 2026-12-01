import QtQuick
import QtWebEngine

WebEngineView {
    id: lienzo
    objectName: "lienzoLive2D"
    required property var rem
    property var control: null
    property var plan: rem ? rem.avatarPlan : ({})
    property bool lista: false
    property bool vistaVestuario: false
    property string fallo: ""
    property string progreso: ""
    property bool paginaLista: false
    property bool recargarPagina: false
    property int ticket: 0
    property string runtimeActual: ""
    property string estadoPendiente: ""
    property string ultimoEstado: ""
    property point miradaLocal: Qt.point(0, 0)
    function tocar(x, y) {
        if (!lista || vistaVestuario || !rem.opcionesPersonaje.gestos) return
        const previo = ticket
        runJavaScript("zonaRemIA(" + x / width + "," + y / height + ")", function(zona) {
            if (lista && previo === ticket && zona && rem.tocarPersonaje(zona))
                runJavaScript(zona === "cabeza" ? "reaccionRemIA('cabeza')" : "reaccionRemIA('clic')")
        })
    }
    readonly property url pagina: Qt.resolvedUrl("../assets/live2d/avatar.html")

    url: pagina
    backgroundColor: "transparent"
    focus: false
    profile: WebEngineProfile { offTheRecord: true }
    settings.localContentCanAccessFileUrls: true
    settings.localContentCanAccessRemoteUrls: false
    settings.javascriptCanOpenWindows: false
    settings.localStorageEnabled: false
    settings.webGLEnabled: true
    settings.navigateOnDropEnabled: false

    function error(mensaje) {
        espera.stop()
        lista = false
        progreso = ""
        fallo = mensaje
        if (rem && !vistaVestuario)
            rem.avisarAvatar("Live2D · " + mensaje)
    }
    function estado() {
        if (lista && rem && !vistaVestuario) {
            const fase = rem.hablando ? "hablando" : control ? control.estado : rem.fase
            const mirada = rem.opcionesPersonaje?.mirada === false ? Qt.point(0, 0) : control ? control.mirada : miradaLocal
            const datos = [fase, rem.nivel, mirada.x, mirada.y,
                           rem.gamingRender === "reducido" || (!!control && control.ahorro),
                           !rem.gamingRender && !rem.contextoSerio && !rem.opcionesPersonaje?.silencio &&
                           (!control || control.espontanea),
                           rem.expresionVisual,
                           fase === "lista" || fase === "descanso"
                               ? rem.rendimiento.fpsReposo : rem.rendimiento.fpsActivo]
            enviarEstado(datos)
        }
    }

    function enviarEstado(datos) {
        estadoPendiente = JSON.stringify(datos)
        if (!envio.running && estadoPendiente !== ultimoEstado)
            envio.start()
    }

    function cargar() {
        if (!paginaLista)
            return
        const runtime = plan.modelo ? JSON.stringify(plan.scripts) : runtimeActual
        if (runtimeActual && runtime !== runtimeActual) {
            paginaLista = false
            runtimeActual = ""
            reload()
            return
        }
        runtimeActual = runtime
        runJavaScript("cargarRemIA(" + (plan.modelo ? JSON.stringify(plan) : "null") + "," + ticket + ")")
    }

    onPlanChanged: {
        ticket++
        lista = false
        fallo = ""
        estadoPendiente = ultimoEstado = ""
        envio.stop()
        progreso = plan.modelo ? "Preparando el visor…" : ""
        if (plan.modelo)
            espera.restart()
        else
            espera.stop()
        if (plan.modelo && recargarPagina) {
            recargarPagina = false
            reload()
        } else {
            cargar()
        }
    }
    onNavigationRequested: function(peticion) {
        if (peticion.url.toString() !== pagina.toString())
            peticion.action = WebEngineNavigationRequest.IgnoreRequest
    }
    onLoadingChanged: function(carga) {
        if (carga.status === WebEngineView.LoadSucceededStatus) {
            paginaLista = true
            recargarPagina = false
            if (plan.modelo && !fallo)
                cargar()
        } else if (carga.status === WebEngineView.LoadFailedStatus) {
            paginaLista = false
            recargarPagina = true
            runtimeActual = ""
            error(carga.errorString)
        }
    }
    onTitleChanged: {
        const prefijo = "remia:" + ticket + ":"
        if (!title.startsWith(prefijo) || fallo)
            return
        const noticia = title.slice(prefijo.length)
        if (noticia === "ready:") {
            espera.stop()
            progreso = ""
            lista = true
            if (rem && !vistaVestuario)
                rem.avisarAvatar("")
            estado()
        } else if (noticia.startsWith("cargando:")) {
            progreso = noticia.slice(9)
        } else if (noticia.startsWith("error:")) {
            error(noticia.slice(6))
        } else if (noticia.startsWith("contexto:")) {
            paginaLista = false
            recargarPagina = true
            runtimeActual = ""
            error(noticia.slice(9))
        }
    }
    onRenderProcessTerminated: {
        paginaLista = false
        recargarPagina = true
        runtimeActual = ""
        error("El proceso gráfico se cerró. Vuelve a seleccionar el modelo.")
    }

    Text {
        anchors.centerIn: parent
        width: Math.min(parent.width - 16, 280)
        visible: !lienzo.vistaVestuario && text.length > 0
        z: 1
        text: lienzo.fallo || lienzo.progreso
        textFormat: Text.PlainText
        color: "#f8efff"
        style: Text.Outline
        styleColor: "#292146"
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
    }

    Timer {
        id: envio
        interval: 16
        onTriggered: {
            if (lienzo.lista && lienzo.estadoPendiente !== lienzo.ultimoEstado) {
                lienzo.ultimoEstado = lienzo.estadoPendiente
                lienzo.runJavaScript("estadoRemIA(..." + lienzo.ultimoEstado + ")")
            }
        }
    }

    Timer {
        id: espera
        interval: 20000
        onTriggered: {
            lienzo.error("El modelo tardó más de 20 s. Revisa el MOC3 y las texturas.")
            lienzo.paginaLista = false
            lienzo.runtimeActual = ""
            lienzo.reload()
        }
    }

    Connections {
        target: lienzo.rem
        function onEstadoCambiado() { lienzo.estado() }
        function onVozCambiada() { lienzo.estado() }
        function onGamingCambiado() { lienzo.estado() }
        function onExpresionCambiada() { lienzo.estado() }
        function onPersonajeCambiado() { lienzo.estado() }
    }
    Connections {
        target: lienzo.rem ? lienzo.rem.rendimiento : null
        function onCambiado() { lienzo.estado() }
    }
    Connections {
        target: lienzo.control
        function onCambiado() { lienzo.estado() }
        function onMiradaCambiada() { lienzo.estado() }
        function onReaccion(tipo) {
            if (lienzo.lista)
                lienzo.runJavaScript("reaccionRemIA(" + JSON.stringify(tipo) + ")")
        }
    }
}
