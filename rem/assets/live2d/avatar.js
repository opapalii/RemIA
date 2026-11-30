"use strict";

const estados = {
    lista: { nombres: ["lista", "idle", "neutral"], inclinacion: 0, sonrisa: 0 },
    escuchando: { nombres: ["escuchando", "listening", "listen"], inclinacion: 7, sonrisa: .12 },
    pensando: { nombres: ["pensando", "thinking", "think"], inclinacion: -6, sonrisa: -.18 },
    hablando: { nombres: ["hablando", "speaking", "talk"], inclinacion: 2, sonrisa: .32 },
    descanso: { nombres: ["descanso", "sleep", "rest"], inclinacion: 0, sonrisa: 0 },
    desplazamiento: { nombres: ["desplazamiento", "walk", "move"], inclinacion: 0, sonrisa: 0 },
};
// Increments on Cubism's standard face parameters, only when the rig exposes them.
const cara = {
    alegria: { ParamMouthForm: .72, ParamEyeLSmile: .58, ParamEyeRSmile: .58 },
    curiosidad: { ParamAngleZ: 5, ParamBrowLForm: .32, ParamBrowRForm: -.2, ParamMouthForm: .18 },
    sorpresa: { ParamBrowLForm: .62, ParamBrowRForm: .62, ParamMouthForm: -.34, ParamAngleZ: -2 },
    preocupacion: { ParamBrowLForm: -.56, ParamBrowRForm: -.56, ParamMouthForm: -.46, ParamAngleZ: -3 },
    concentracion: { ParamBrowLForm: -.27, ParamBrowRForm: -.27, ParamMouthForm: -.12, ParamAngleZ: -2 },
    diversion: { ParamEyeLSmile: .76, ParamEyeRSmile: .46, ParamMouthForm: .88, ParamAngleZ: 4 },
    neutral: {},
    confusion: { ParamBrowLForm: -.4, ParamBrowRForm: .3, ParamAngleZ: 4 },
    pensativa: { ParamAngleZ: -3, ParamMouthForm: -.12 },
    cansancio: { ParamBrowLForm: -.25, ParamBrowRForm: -.25, ParamAngleZ: -2 },
    entusiasmo: { ParamEyeLSmile: .6, ParamEyeRSmile: .6, ParamMouthForm: .85 },
};
let fase = "lista";
let nivel = 0;
let miradaX = 0;
let miradaY = 0;
let ahorro = false;
let reaccion = "";
let espontanea = true;
let pauta = {};
let topeRendimiento = 60;
let app;
let avatar;
let ajustar;
let observador;
let marco;
let solicitud;
let cargando = false;
let ticketActivo;
let cubismConfigurado = false;
const scriptsCargados = new Set();

function anunciar(ticket, estado, mensaje = "") {
    document.title = "remia:" + ticket + ":" + estado + ":" + mensaje;
}

function liberarModelo() {
    cancelAnimationFrame(marco);
    observador?.disconnect();
    observador = ajustar = undefined;
    if (app)
        app.view.style.visibility = "hidden";
    if (avatar?.internalModel)
        avatar.destroy({ texture: true, baseTexture: true });
    else if (avatar) {
        PIXI.live2d.XHRLoader.cancelXHRs.call(avatar);
        PIXI.Container.prototype.destroy.call(avatar);
    }
    avatar = undefined;
}

function liberarContexto() {
    liberarModelo();
    const aplicacion = app;
    app = undefined;
    if (aplicacion) {
        PIXI.live2d.CubismShader_WebGL.deleteInstance();
        aplicacion.destroy(true);
    }
}

window.addEventListener("pagehide", liberarContexto);

window.estadoRemIA = (estado, rms, x = 0, y = 0, bajoConsumo = false, animacionEspontanea = true, expresion = {}, tope = 60) => {
    fase = Object.hasOwn(estados, estado) ? estado : "lista";
    nivel = fase === "hablando" ? Math.min(1, Math.max(0, Number(rms) || 0) * 2.4) : 0;
    miradaX = x;
    miradaY = y;
    ahorro = bajoConsumo;
    espontanea = animacionEspontanea;
    pauta = expresion;
    topeRendimiento = Math.max(1, Math.min(60, Number(tope) || 60));
};
window.reaccionRemIA = (tipo = "clic") => { reaccion = tipo; };
window.zonaRemIA = (x, y) => {
    if (!avatar?.internalModel || !app) return "";
    const px = x * app.screen.width, py = y * app.screen.height;
    if (!avatar.getBounds().contains(px, py)) return "";
    const zonas = avatar.hitTest(px, py);
    if (zonas.some(z => /head|face|cabeza/i.test(z))) return "cabeza";
    return zonas.length || !Object.keys(avatar.internalModel.hitAreas).length ? "cuerpo" : "";
};

function cargarScript(url) {
    return new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = url;
        script.onload = resolve;
        script.onerror = () => reject(new Error("No se pudo cargar " + new URL(url).pathname.split("/").pop()));
        document.head.appendChild(script);
    });
}

window.cargarRemIA = (plan, ticket) => {
    solicitud = { plan, ticket };
    if (!cargando)
        procesarModelo();
};

async function procesarModelo() {
    cargando = true;
    try {
        while (solicitud) {
            const { plan, ticket } = solicitud;
            solicitud = undefined;
            liberarModelo();
            ticketActivo = ticket;
            reaccion = "";
            if (plan)
                await cargarModelo(plan, ticket);
        }
    } finally {
        cargando = false;
    }
}

async function cargarModelo({ modelo, scripts, fps, expresiones: expresionesAutor = {} }, ticket) {
    const fallar = error => {
        liberarModelo();
        if (!solicitud)
            anunciar(ticket, "error", error?.message || String(error) || "Falló la carga.");
    };
    try {
        anunciar(ticket, "cargando", "Preparando WebGL…");
        for (const url of scripts) {
            if (!scriptsCargados.has(url)) {
                await cargarScript(url);
                scriptsCargados.add(url);
            }
            if (solicitud)
                return;
        }
        if (!cubismConfigurado) {
            if (!window.Live2DCubismCore?.Model || !window.PIXI?.live2d?.CubismShader_WebGL)
                throw new Error("Runtime incompatible. Revisa Cubism Core y el adaptador Pixi Live2D 0.4.0.");
            // Core 6 moved the render order from Drawables to Model.
            const Adaptador = PIXI.live2d.CubismModel;
            if (Adaptador && typeof Live2DCubismCore.Model.prototype.getRenderOrders === "function") {
                Adaptador.prototype.getDrawableRenderOrders = function () {
                    return this.getModel().getRenderOrders();
                };
            }
            // Adapter 0.4.0 drops the shader references even when the GL context is unchanged.
            const prototipo = PIXI.live2d.Cubism4InternalModel.prototype;
            const actualizar = prototipo.updateWebGLContext;
            prototipo.updateWebGLContext = function (gl, uid) {
                const shader = PIXI.live2d.CubismShader_WebGL.getInstance();
                const programas = shader.gl === gl && shader._shaderSets;
                actualizar.call(this, gl, uid);
                if (programas)
                    shader._shaderSets = programas;
            };
            cubismConfigurado = true;
        }
        if (!app) {
            app = new PIXI.Application({
                width: 1, height: 1, backgroundAlpha: 0, resolution: Math.min(devicePixelRatio, 1.5),
                autoDensity: true, autoStart: false, sharedTicker: false, antialias: false,
            });
            document.body.appendChild(app.view);
            const lienzo = app.view;
            lienzo.addEventListener("webglcontextlost", () => {
                if (app?.view !== lienzo)
                    return;
                liberarContexto();
                anunciar(ticketActivo, "contexto", "Se perdió el contexto WebGL. Vuelve a seleccionar el modelo.");
            }, { once: true });
        }

        const refs = modelo.FileReferences;
        const idle = Object.keys(refs.Motions).find(grupo => grupo.toLowerCase() === "idle");
        if (idle && idle !== "Idle")
            refs.Motions.Idle = refs.Motions[idle];
        const ojos = modelo.Groups?.find(grupo => grupo.Name === "EyeBlink")?.Ids;
        if (!ojos?.length)
            modelo.Groups = [...(modelo.Groups || []).filter(g => g.Name !== "EyeBlink"),
                { Target: "Parameter", Name: "EyeBlink", Ids: ["ParamEyeLOpen", "ParamEyeROpen"] }];

        anunciar(ticket, "cargando", "Cargando MOC3 y texturas…");
        const opciones = { autoUpdate: false, autoInteract: false };
        const candidato = avatar = new PIXI.live2d.Live2DModel(opciones);
        let urlsTexturas = [];
        candidato.once("settingsLoaded", ajustes => {
            urlsTexturas = ajustes.textures.map(url => ajustes.resolveURL(url));
        });
        try {
            await PIXI.live2d.Live2DFactory.setupLive2DModel(candidato, modelo, opciones);
        } catch (error) {
            // Pixi publishes textures in its cache before the adapter attaches them to the model.
            for (const url of urlsTexturas)
                PIXI.utils.TextureCache[url]?.destroy(true);
            const recurso = error?.url || error?.event?.target?.src;
            const nombre = recurso && decodeURIComponent(recurso.split("/").pop());
            const moc = decodeURIComponent(refs.Moc.split("/").pop());
            const texturas = refs.Textures.map(url => decodeURIComponent(url.split("/").pop()));
            const detalle = error?.message || "Comprueba que el archivo se puede leer.";
            throw new Error((nombre || [moc, ...texturas].join(", ")) + " · " + detalle);
        }
        if (solicitud || avatar !== candidato)
            return;
        anunciar(ticket, "cargando", "Preparando el primer fotograma…");
        const interno = avatar.internalModel;
        const core = interno.coreModel;
        const indices = new Map(Array.from(core.getModel().parameters.ids, (id, i) => [id, i]));
        const ids = new Set(indices.keys());
        const alternativos = { ParamMouthForm: "ParamMouthForm1",
            ParamBrowLForm: "ParamBrowLForm1", ParamBrowRForm: "ParamBrowRForm1" };
        const canal = id => ids.has(id) ? id : alternativos[id];
        const labios = (modelo.Groups?.find(g => g.Name === "LipSync")?.Ids || []).filter(id => ids.has(id));
        if (!labios.length && ids.has("ParamMouthOpenY"))
            labios.push("ParamMouthOpenY");
        const ojosRig = new Set([...(ojos || []), "ParamEyeLOpen", "ParamEyeROpen"]);
        const indiceLabios = labios.map(id => indices.get(id));
        const indicePostura = indices.get("ParamAngleZ");
        const indiceSonrisa = indices.get(canal("ParamMouthForm"));
        const capas = Object.entries(cara).map(([estado, valores]) => {
            const autor = expresionesAutor[estado];
            const validos = (autor?.parametros || []).filter(p => ids.has(p.id) && !labios.includes(p.id));
            const parametros = validos.length ? validos : Object.entries(valores)
                .map(([id, valor]) => [canal(id), valor])
                .filter(([id]) => ids.has(id) && !labios.includes(id))
                .map(([id, valor]) => ({ id, valor, mezcla: "Add" }));
            return { estado, parametros: parametros.map(p => ({
                ...p, indice: indices.get(p.id), ojo: ojosRig.has(p.id),
            })), entrada: autor?.entrada ?? .23, salida: autor?.salida ?? .32, peso: 0 };
        });
        const expresiones = interno.motionManager.expressionManager;
        const nombres = new Map(refs.Expressions.map(({ Name }) => [Name.toLowerCase(), Name]));
        const grupos = new Map(Object.entries(refs.Motions).filter(([, clips]) => clips.length)
            .map(([nombre]) => [nombre.toLowerCase(), nombre]));
        function animar(candidatos, variar = false) {
            const elegibles = candidatos.map(n => grupos.get(n)).filter(Boolean);
            const grupo = variar ? elegibles[Math.floor(Math.random() * elegibles.length)] : elegibles[0];
            if (!grupo || !avatar.motion)
                return false;
            candidato.motion(grupo).catch(() => {});
            return true;
        }
        let mirarHasta = 0;
        let vistazo = 0;
        let aplicada = "";
        let faseAnterior = "";
        let ultimaExpresion = "";
        let pendiente = false;
        let tieneExpresion = false;
        let postura = 0;
        let sonrisa = 0;
        let delta = 16;
        let boca = 0;
        const cambios = new Map();
        const expresivo = () => pauta.seria || Object.hasOwn(cara, pauta.estado);

        async function expresar() {
            const actual = expresivo() ? "expresion" : fase;
            if (pendiente || actual === aplicada)
                return;
            pendiente = true;
            aplicada = actual;
            tieneExpresion = false;
            try {
                const nombre = estados[actual]?.nombres.map(n => nombres.get(n)).find(Boolean);
                if (!nombre || !expresiones) {
                    expresiones?.resetExpression();
                } else if (nombre === ultimaExpresion) {
                    expresiones.restoreExpression();
                    tieneExpresion = true;
                } else if (await candidato.expression(nombre)) {
                    ultimaExpresion = nombre;
                    tieneExpresion = !expresivo();
                    if (!tieneExpresion && avatar === candidato)
                        expresiones.resetExpression();
                } else {
                    expresiones.resetExpression();
                }
            } catch {
                if (avatar === candidato)
                    expresiones?.resetExpression();
            } finally {
                pendiente = false;
            }
        }

        interno.on("beforeModelUpdate", () => {
            const estado = estados[fase];
            const estadoPropio = !tieneExpresion && !expresivo();
            const suavidad = 1 - Math.exp(-delta / 150);
            postura += ((estadoPropio ? estado.inclinacion : 0) - postura) * suavidad;
            sonrisa += ((estadoPropio ? estado.sonrisa : 0) - sonrisa) * suavidad;
            if (indicePostura !== undefined && Math.abs(postura) > .0001)
                core.addParameterValueByIndex(indicePostura, postura);
            if (indiceSonrisa !== undefined && Math.abs(sonrisa) > .0001)
                core.addParameterValueByIndex(indiceSonrisa, sonrisa);
            cambios.clear();
            for (const capa of capas) {
                if (!capa.parametros.length)
                    continue;
                const objetivo = pauta.estado === capa.estado ? Math.max(0, Math.min(1, pauta.intensidad)) : 0;
                const tiempo = objetivo > capa.peso ? capa.entrada : capa.salida;
                capa.peso += (objetivo - capa.peso) * (1 - Math.exp(-delta / (tiempo * 440)));
                if (capa.peso < .001) {
                    capa.peso = 0;
                    continue;
                }
                for (const { indice, ojo, valor, mezcla } of capa.parametros) {
                    const base = ojo || mezcla !== "Add" ? core.getParameterValueByIndex(indice) : 0;
                    if (ojo && mezcla !== "Multiply" && base < .25)
                        continue;
                    const cambio = mezcla === "Overwrite" ? valor - base
                        : mezcla === "Multiply" ? base * (valor - 1) : valor;
                    cambios.set(indice, (cambios.get(indice) || 0) + cambio * capa.peso);
                }
            }
            for (const [indice, valor] of cambios)
                core.addParameterValueByIndex(indice, valor);
            boca += (nivel - boca) * (1 - Math.exp(-delta / 24));
            if (boca < .001)
                boca = 0;
            for (const indice of indiceLabios) {
                if (core.getParameterValueByIndex(indice) !== boca)
                    core.setParameterValueByIndex(indice, boca);
            }
        });

        app.stage.addChild(avatar);
        app.view.style.visibility = "visible";
        ajustar = () => {
            const ancho = Math.max(1, innerWidth);
            const alto = Math.max(1, innerHeight);
            if (app.screen.width !== ancho || app.screen.height !== alto)
                app.renderer.resize(ancho, alto);
            const escala = Math.min(ancho / interno.width, alto / interno.height) * .96;
            avatar.scale.set(escala);
            avatar.position.set((ancho - interno.width * escala) / 2, alto - interno.height * escala);
        };
        observador = new ResizeObserver(ajustar);
        observador.observe(document.body);
        ajustar();
        let anterior;
        let siguiente;
        let intervaloAnterior;
        let focoX, focoY;
        const frame = ahora => {
            const intervalo = 1000 / Math.min(fps, topeRendimiento, ahorro ? 12 : 60);
            if (intervalo !== intervaloAnterior) {
                siguiente = anterior === undefined ? ahora : anterior + intervalo;
                intervaloAnterior = intervalo;
            }
            if (ahora + 1 < siguiente) {
                marco = requestAnimationFrame(frame);
                return;
            }
            siguiente = Math.max(siguiente + intervalo, ahora + intervalo / 2);
            try {
                if (fase !== faseAnterior) {
                    if (fase === "desplazamiento")
                        animar(["walk", "move"]);
                    if (fase === "descanso" && espontanea)
                        animar(["sleep", "rest"]);
                    faseAnterior = fase;
                }
                if (reaccion) {
                    if ((reaccion === "clic" || reaccion === "cabeza") && !pauta.seria)
                        animar(reaccion === "cabeza" ? ["taphead", "tap_head", "tap"] : ["tap", "tap@body", "tap_body"]);
                    else if (espontanea && (fase === "lista" || fase === "descanso")) {
                        if (reaccion === "idle") {
                            // The motion manager selects the next Idle clip when the current clip ends.
                            animar(["stretch", "lookaround", "yawn", "idle2", "idle3"], true);
                        } else {
                            animar(reaccion === "cursor" ? ["notice", "hover"] : ["focus", "notice", "lookaround"]);
                            mirarHasta = ahora + 1400;
                            vistazo = reaccion === "ventana" && Math.abs(miradaX) < .15 ? .26 : miradaX;
                        }
                    }
                    reaccion = "";
                }
                const impulso = espontanea ? Math.max(0, (mirarHasta - ahora) / 1400) : 0;
                const x = miradaX * .46 + vistazo * impulso * .3;
                const y = miradaY * .46;
                if (x !== focoX || y !== focoY) {
                    interno.focusController?.focus(x, y);
                    focoX = x;
                    focoY = y;
                }
                expresar();
                delta = anterior === undefined ? intervalo : Math.min(100, Math.max(1, ahora - anterior));
                avatar.update(delta);
                app.render();
            } catch (error) {
                fallar(error);
                return;
            }
            if (anterior === undefined)
                anunciar(ticket, "ready");
            anterior = ahora;
            marco = requestAnimationFrame(frame);
        };
        frame(performance.now());
    } catch (error) {
        fallar(error);
    }
}

window.capturarMiniaturaRemIA = () => {
    if (!avatar?.parent || cargando)
        return "";
    app.render();
    const dibujo = document.createElement("canvas");
    const escala = Math.min(1, 192 / app.view.width, 256 / app.view.height);
    dibujo.width = Math.max(1, Math.floor(app.view.width * escala));
    dibujo.height = Math.max(1, Math.floor(app.view.height * escala));
    const contexto = dibujo.getContext("2d", { willReadFrequently: true });
    contexto.drawImage(app.view, 0, 0, dibujo.width, dibujo.height);
    const pixeles = contexto.getImageData(0, 0, dibujo.width, dibujo.height).data;
    let izquierda = dibujo.width, derecha = 0, arriba = dibujo.height, abajo = 0;
    for (let y = 0; y < dibujo.height; y += 2) {
        for (let x = 0; x < dibujo.width; x += 2) {
            if (pixeles[(y * dibujo.width + x) * 4 + 3] <= 24)
                continue;
            izquierda = Math.min(izquierda, x);
            derecha = Math.max(derecha, x);
            arriba = Math.min(arriba, y);
            abajo = Math.max(abajo, y);
        }
    }
    if (derecha > izquierda && abajo > arriba) {
        const lado = Math.min(dibujo.width, dibujo.height,
            Math.max((derecha - izquierda) * 1.12, (abajo - arriba) * .6));
        const x = Math.max(0, Math.min(dibujo.width - lado, (izquierda + derecha - lado) / 2));
        const y = Math.max(0, Math.min(dibujo.height - lado, arriba - lado * .05));
        const recorte = document.createElement("canvas");
        recorte.width = recorte.height = 192;
        recorte.getContext("2d").drawImage(dibujo, x, y, lado, lado, 0, 0, 192, 192);
        return recorte.toDataURL("image/png");
    }
    return "";
};

