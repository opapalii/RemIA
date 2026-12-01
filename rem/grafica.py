"""Controlador de escritorio. Los servicios siguen trabajando en hilos Python."""
import copy
from contextlib import contextmanager
import hashlib
import os
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, QPoint, Property, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QCursor, QGuiApplication, QIcon, QImageReader
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from . import config
from .acciones import RegistroAcciones
from .arquitectura import EventBus, crear_proveedor
from .personaje import Personaje
from .ambiente import Ambiente, Iniciativa
from .cerebro import Cerebro
from .consultas import ConsultaError
from .consultas_web import endpoint_searxng
from .cli import AppRem, _abrir_memoria
from .comportamiento import FRECUENCIAS, MODOS, ajustes_validos
from .estilo import bloque_codigo
from .expresion import Expresion, PREDETERMINADA as AJUSTES_EXPRESION
from .galeria import Galeria
from .gaming import Gaming, atajo, perfiles_validos
from .habla import Hablante, MotorChatterbox, Reproductor
from .herramientas import Registro, consulta_local
from .inspector_memoria import operar as operar_memoria
from .live2d import preparar, web_disponible
from .memoria import SQLiteMemoryService
from .ollama import Cancelacion
from .perfil import Perfil
from .plataforma import Plataforma
from .rutinas import Almacen, PASOS, Rutina, describir_paso
from .texto import limpiar_consulta, normalizar, sin_acentos
from .rendimiento import Rendimiento
from .visual import Conversacion, Envolvente
from .vision import (ErrorVision, SesionVision, capturar, estrategia, excluir_ventana, fuentes, host_local,
                     opciones_validas, solicitud, validar_region)
from .voz.activacion import Activacion, nombre_valido
from .voz.servicio import Voz


class Senales(QObject):
    texto = Signal(object)
    estado = Signal(str, str)
    fin = Signal(str)
    micro = Signal(object, str, object)
    conexion = Signal(str, bool)
    confirmar = Signal(str, object)
    visual = Signal(object)
    fin_captura = Signal()
    vision_evidencia = Signal(object)
    vision_fuentes = Signal(object)
    vision_cambio = Signal(object)
    expresion = Signal(object)
    metricas = Signal(object)
    consulta = Signal(object)
    agenda = Signal(str, bool)
    inspector_memoria = Signal(object)


class Ventana(QObject):
    estadoCambiado = Signal()
    conexionCambiada = Signal()
    vozCambiada = Signal()
    confirmacionCambiada = Signal()
    avatarCambiado = Signal()
    avatarProblemaCambiado = Signal()
    mascotaCambiada = Signal()
    fraseReproducida = Signal(str)
    capturaCambiada = Signal()
    visionSolicitada = Signal()
    visionFuentes = Signal('QVariantMap')
    visionRespuestaCambiada = Signal()
    centroSolicitado = Signal(int)
    gamingCambiado = Signal()
    expresionCambiada = Signal()
    personajeCambiado = Signal()
    propuestaCambiada = Signal()
    consultaCambiada = Signal()
    memoriaCambiada = Signal()
    memoriaResultado = Signal('QVariantMap')

    def __init__(self):
        super().__init__()
        self.mascota = None
        self._escena_visible = False
        self._ultimo_toque = float('-inf')
        self.eventos = EventBus()
        self.personaje = Personaje(self.eventos)
        self.ambiente = Ambiente()
        self.iniciativa = Iniciativa()
        self._propuesta = ''
        self._borrador = False
        self._ultima_interaccion = self._inicio_sesion = time.monotonic()
        self._iniciativa_timer = QTimer(self)
        self._iniciativa_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._iniciativa_timer.timeout.connect(self._proponer)
        self._ocultar_propuesta = QTimer(self, interval=15000, singleShot=True)
        self._ocultar_propuesta.timeout.connect(self._retirar_propuesta)
        self._propuesta_hasta = 0
        self._pauta = None
        self._expresion_seria = False
        self._pausa_expresion = QTimer(self, interval=1800, singleShot=True)
        self._pausa_expresion.timeout.connect(lambda: self._mostrar_pauta(None))
        self.gaming = None
        self._sesion_gaming = None
        self._contexto_sesion = {}
        self._descarga_gaming = None
        self._reposo_gaming = QTimer(self, interval=1000)
        self._reposo_gaming.timeout.connect(self._liberar_en_reposo)
        self._llm_gaming = threading.Lock()
        self._captura = ''
        self._posicion_captura = QPoint()
        self._trabajo_captura = None
        self._en_vision = False
        self._fila_vision = None
        self._ultima_captura = None
        self._fuentes_vision = {'ventanas': [], 'pantallas': []}
        self._carga_fuentes = None
        self._ventanas_excluidas = set()
        self._sesion_vision = None
        self._muestra_vision = None
        self._vision_aviso = ''
        self._vence_vision = QTimer(self, interval=300000, singleShot=True)
        self._vence_vision.timeout.connect(self.detenerVision)
        self._intervalo_vision = QTimer(self)
        self._intervalo_vision.timeout.connect(self._muestrear_vision)
        self._vence_captura = QTimer(self, interval=300000, singleShot=True)
        self._vence_captura.timeout.connect(self._borrar_ultima_captura)
        self._cuenta_captura = QTimer(self, interval=3500, singleShot=True)
        self._cuenta_captura.timeout.connect(self._ejecutar_captura)
        self.cfg, avisos = config.cargar()
        self.cliente, proveedor = crear_proveedor(self.cfg)
        plataforma = Plataforma()
        acciones = RegistroAcciones(config.DIR_DATOS / 'acciones.log',
                                    activo=self.cfg['registro'].get('acciones', True), privado=True)
        self.registro = Registro(self.cfg, plataforma, acciones, datos_dir=config.DIR_DATOS, seguro=True,
                                 guardar_config=lambda nueva: config.guardar(nueva, config.RUTA_CONFIG))
        self.hablante = Hablante(self.cfg['salida'], MotorChatterbox(self.cfg['salida'], config.RAIZ), Reproductor())
        self.hablante.escucha = True
        try:
            self.voz = Voz.crear(self.cfg, config.RAIZ)
        except Exception as e:
            self.voz = Voz(self.cfg, None, None, [str(e)], config.RAIZ)
        self.voz.bloqueo_externo = self.hablante.esperando
        self.cerebro = Cerebro(self.cfg, self.cliente, self.registro, Perfil(config.DIR_DATOS / 'perfil.json'),
                               app=AppRem(self.hablante), rutinas=Almacen(config.DIR_DATOS / 'rutinas.json'), proveedor=proveedor)
        if self.cfg['memoria']['activada']:
            try:
                self.cerebro.memoria = _abrir_memoria(self.cfg)
                self.personaje.restaurar(self.cerebro.memoria.estado_personaje())
            except Exception as e:
                avisos.append('No he podido abrir la memoria: ' + str(e))
        self._memoria_local = self.cerebro.memoria
        self._memoria_ocupada = False

        self.cancelacion = None
        self.ocupada = self.manos = self.cerrando = False
        self._micro = None
        self._micro_manual = self._micro_procesando = False
        self._voz_pendiente = ''
        self._activacion = Activacion(self.cfg['voz'])
        self._turno_audio = None
        self._primer_audio = False
        self._estado, self._fase = 'Lista para conversar', 'lista'
        self._conexion, self._conectada = 'Comprobando Ollama…', False
        self._confirmacion, self._caja = '', None
        self._avatar = {}
        self._avatar_problema = ''
        self._vestuario = Galeria(self)
        self.cargar_avatar()
        self.chat = Conversacion(self)
        self.chat.ultimaCambiada.connect(self.visionRespuestaCambiada)
        self._consulta_estado = ''
        self.envolvente = Envolvente(time.monotonic, self.vozCambiada.emit, self)
        self.espera_voz = QTimer(self, interval=160)
        self.espera_voz.timeout.connect(self.comprobar_voz_pendiente)
        self.s = Senales(self)
        self.s.fin_captura.connect(self._fin_captura)
        self.s.vision_evidencia.connect(self._guardar_ultima_captura)
        self.s.vision_fuentes.connect(self._recibir_fuentes)
        self.s.vision_cambio.connect(self._recibir_cambio_vision)
        self.s.texto.connect(self.agregar_texto)
        self.s.estado.connect(self.mostrar_estado)
        self.s.consulta.connect(self._mostrar_consulta)
        self.s.agenda.connect(self._aviso_agenda)
        self._parar_agenda = threading.Event()
        self._voz_agenda = []
        self.s.fin.connect(self.terminar)
        self.s.micro.connect(self._evento_micro)
        self.s.conexion.connect(self.mostrar_conexion)
        self.s.confirmar.connect(self.preguntar)
        self.s.visual.connect(self.actualizar_visual)
        self.s.expresion.connect(self._expresion_texto)
        self._rendimiento = Rendimiento(self)
        self.s.metricas.connect(self._metricas_turno)
        self.s.inspector_memoria.connect(self._resultado_inspector_memoria)
        self.hablante.oyentes.append(self.evento_voz)
        for aviso in avisos:
            self.chat.agregar('Aviso', aviso)

        if QQuickStyle.name() != 'Basic':
            QQuickStyle.setStyle('Basic')
        self.motor = QQmlApplicationEngine(self)
        self.motor.setInitialProperties({'rem': self, 'mensajes': self.chat})
        self.motor.load(QUrl.fromLocalFile(str(Path(__file__).with_name('qml') / 'Main.qml')))
        if not self.motor.rootObjects():
            raise RuntimeError('No se pudo cargar la interfaz de RemIA')
        self.raiz = self.motor.rootObjects()[0]
        self.eventos.publicar('sesion', abierta=True)
        self._configurar_iniciativa()
        if sys.platform == 'win32' and self.cfg['gaming']['activado']:
            self._iniciar_gaming_si_disponible()
        threading.Thread(target=self.comprobar_conexion, daemon=True).start()
        if self.cfg['salida'].get('activada') and not os.environ.get('REMIA_MODO_SEGURO'):
            self.hablante.activar(precargar=self.cfg['salida']['precargar']
                                  and self._rendimiento.politica.nombre == 'Equilibrado')
        threading.Thread(target=self.registro.agenda.vigilar, daemon=True, args=(
            self._parar_agenda, lambda t: self.s.agenda.emit(t, True),
            lambda t: self.s.agenda.emit(t, False))).start()

    def _iniciar_gaming_si_disponible(self):
        if not os.environ.get('REMIA_MODO_SEGURO'):
            try:
                self._activar_gaming(self.cfg['gaming'])
            except (OSError, ValueError) as error:
                self.chat.agregar('Aviso', str(error))

    @Property(str, notify=estadoCambiado)
    def estado(self):
        return self._estado

    @Property(str, notify=estadoCambiado)
    def fase(self):
        return self._fase

    @Property(bool, notify=estadoCambiado)
    def enTurno(self):
        return self.ocupada or self._micro_manual

    @Property(bool, notify=estadoCambiado)
    def manosLibres(self):
        return self.manos

    @Property(bool, notify=estadoCambiado)
    def microfonoActivo(self):
        return bool(self._micro and not self._micro.cancelada)

    @Property(str, notify=estadoCambiado)
    def estadoMicrofono(self):
        if self.microfonoActivo:
            return 'Procesando voz' if self._micro_procesando else 'Micrófono activo'
        return 'Micrófono en pausa' if self.manos else ''

    @Property(str, notify=conexionCambiada)
    def conexion(self):
        return self._conexion

    @Property(bool, notify=conexionCambiada)
    def conectada(self):
        return self._conectada

    @Property(float, notify=vozCambiada)
    def nivel(self):
        return self.envolvente.nivel

    @Property(bool, notify=vozCambiada)
    def hablando(self):
        return self.envolvente.activa

    @Property(str, notify=confirmacionCambiada)
    def confirmacion(self):
        return self._confirmacion

    @Property('QVariantMap', notify=avatarCambiado)
    def avatarPlan(self):
        return self._avatar

    @Property(str, notify=avatarProblemaCambiado)
    def avatarProblema(self):
        return self._avatar_problema

    @Property(str, notify=capturaCambiada)
    def capturaEstado(self):
        if self._captura:
            return self._captura
        if self._sesion_vision:
            nombre = {'ventana': 'Ventana', 'pantalla': 'Pantalla', 'region': 'Región'}
            return nombre[self._sesion_vision.alcance] + ' compartida · 5 min máx.'
        return ''

    @Property(bool, notify=capturaCambiada)
    def visionCompartida(self):
        return self._sesion_vision is not None

    @Property(str, notify=capturaCambiada)
    def visionAviso(self):
        return self._vision_aviso

    @Property(bool, notify=capturaCambiada)
    def ultimaCapturaDisponible(self):
        return self._ultima_captura is not None

    @Property(str, notify=visionRespuestaCambiada)
    def visionRespuesta(self):
        ultima = self.chat.ultima
        return (ultima['texto'] if self._fila_vision is not None and ultima['fila'] > self._fila_vision
                and ultima['autor'] in ('RemIA', 'Aviso') else '')

    @Property(QPoint, notify=capturaCambiada)
    def capturaPosicion(self):
        return self._posicion_captura

    @Property(bool, constant=True)
    def visionDisponible(self):
        return sys.platform == 'win32'

    @Property('QVariantMap', notify=expresionCambiada)
    def expresionVisual(self):
        if (not self._pauta and self._fase == 'pensando' and self.personaje.contexto
                and not self.contextoSerio and self.cfg['expresion']['activada']):
            return dict(estado=self.personaje.emocion, intensidad=self.cfg['expresion']['intensidad'] / 200,
                        seria=False)
        return dict(estado=self._pauta.estado if self._pauta else '',
                    intensidad=self._pauta.intensidad if self._pauta else 0,
                    seria=self._expresion_seria)

    @Property(bool, notify=expresionCambiada)
    def contextoSerio(self):
        return self._expresion_seria

    @Slot(result='QVariantMap')
    def opcionesExpresion(self):
        return dict(self.cfg['expresion'])

    def _mostrar_pauta(self, pauta):
        if self._pauta != pauta:
            self._pauta = pauta
            if pauta:
                self.eventos.publicar('pauta', estado=pauta.estado)
            self.expresionCambiada.emit()

    @Slot(object)
    def _expresion_texto(self, datos):
        cancelacion, pauta = datos
        if not cancelacion.cancelada and not self.envolvente.activa:
            self._mostrar_pauta(pauta)
            self._pausa_expresion.start()

    @Property(str, notify=gamingCambiado)
    def gamingRender(self):
        perfil = self.gaming.perfil if self.gaming else None
        return perfil['render'] if perfil else ''

    @Property(str, notify=gamingCambiado)
    def gamingEstado(self):
        if self.gaming:
            if self.gaming.error:
                return self.gaming.error
            if self.gaming.perfil:
                return 'Sesión activa · ' + self.gaming.perfil['nombre']
            if self.gaming.sesiones.ultima:
                exe, segundos = self.gaming.sesiones.ultima
                perfil = self.gaming.perfiles.get(exe)
                return f"Última sesión · {perfil['nombre'] if perfil else exe} · {segundos // 60} min {segundos % 60} s"
        return 'Sin sesión de juego'

    @Slot(result='QVariantMap')
    def opcionesGaming(self):
        opciones = dict(self.cfg['gaming'])
        try:
            opciones['perfiles'] = list(perfiles_validos(opciones['perfiles']).values())
        except ValueError:
            opciones['perfiles'] = []
        return opciones

    def _activar_gaming(self, opciones):
        if self.gaming is None and opciones['activado']:
            self.gaming = Gaming(self)
            self.gaming.hablar.connect(self._escuchar_gaming)
            self.gaming.cambiado.connect(self._cambio_gaming)
        if self.gaming:
            self.gaming.configurar(opciones)

    @Slot(bool, str, 'QVariantList', result=str)
    def guardarGaming(self, activado, combinacion, perfiles):
        if self.ocupada:
            return 'Espera a que termine el turno.'
        anterior = self.cfg['gaming']
        try:
            opciones = dict(activado=activado, atajo=atajo(combinacion)[0],
                            perfiles=list(perfiles_validos(perfiles).values()))
            self._activar_gaming(opciones)
            try:
                config.guardar(dict(self.cfg, gaming=opciones))
            except OSError:
                self._activar_gaming(anterior)
                raise
        except (OSError, ValueError) as error:
            return str(error)
        self.cfg['gaming'] = opciones
        return ''

    def _cambio_gaming(self):
        self.descartarPropuesta()
        perfil = self.gaming.perfil
        sesion = (perfil['exe'], self.gaming.sesiones.inicio) if perfil else None
        if sesion != self._sesion_gaming:
            self._sesion_gaming = sesion
            self._contexto_sesion = {}
        if perfil and perfil['liberar'] and host_local(self.cfg['ollama']['host']):
            if self._descarga_gaming != sesion:
                self._reposo_gaming.start()
        else:
            self._reposo_gaming.stop()
            self._descarga_gaming = None
        self.gamingCambiado.emit()
        self._vestuario.revisar()
        if self.mascota:
            self.mascota.actualizar_opciones()

    def _liberar_en_reposo(self):
        if self.ocupada or self.hablante.esperando():
            return
        self._reposo_gaming.stop()
        self._descarga_gaming = self._sesion_gaming
        if not host_local(self.cfg['ollama']['host']):
            return
        modelo = self.cerebro.modelo

        def descargar():
            with self._llm_gaming:
                if self.cerebro.keep_alive == 0 or (self.gaming and self.gaming.perfil and self.gaming.perfil['liberar']):
                    self.cliente.descargar(modelo)

        threading.Thread(target=descargar, daemon=True).start()

    @Slot()
    def _escuchar_gaming(self):
        if self.voz.lista:
            self.escuchar()

    @contextmanager
    def _contexto_gaming(self, perfil, sesion, vision=False):
        if not perfil:
            yield
            return
        cerebro = self.cerebro
        campos = ('memoria', 'perfil', 'historial', '_confirmacion_memoria', 'tono', '_tono_restantes',
                  'en_juego', 'liberar_modelo')
        anterior = {k: getattr(cerebro, k) for k in campos}
        memoria = None
        try:
            if perfil['memoria'] and not vision:
                clave = hashlib.sha256(perfil['exe'].encode('utf-8')).hexdigest()
                memoria = SQLiteMemoryService(config.DIR_DATOS / 'gaming' / (clave + '.sqlite3'))
            cerebro.memoria, cerebro.perfil = memoria, None
            cerebro.historial = sesion.get('historial', [])
            cerebro._confirmacion_memoria = sesion.get('_confirmacion_memoria', False) if memoria else False
            cerebro.tono, cerebro._tono_restantes = sesion.get('tono', 'normal'), sesion.get('_tono_restantes', 0)
            cerebro.en_juego = True
            cerebro.liberar_modelo = perfil['liberar'] and host_local(self.cfg['ollama']['host'])
            yield
        finally:
            if not vision:
                sesion.update({k: getattr(cerebro, k) for k in campos[2:6]})
            for k, v in anterior.items():
                setattr(cerebro, k, v)
            if memoria:
                memoria.close()

    @Slot(result='QVariantMap')
    def opcionesVision(self):
        return dict(self.cfg['vision'])

    @Slot(bool, bool, bool, result=str)
    def guardarVision(self, ventana, pantalla, imagen):
        return self.guardarAjustesVision(dict(ventana=ventana, pantalla=pantalla, imagen=imagen))

    @Slot('QVariantMap', result=str)
    def guardarAjustesVision(self, cambios):
        if self.ocupada:
            return 'Espera a que termine el turno.'
        datos = dict(self.cfg['vision'], **cambios)
        opciones = dict(opciones_validas(datos), **{k: datos.get(k) is True for k in ('ventana', 'pantalla', 'imagen')})
        try:
            config.guardar(dict(self.cfg, vision=opciones))
        except OSError as error:
            return f'No se guardaron los permisos: {error}'
        self.cfg['vision'] = opciones
        self.detenerVision()
        if self._carga_fuentes:
            self._carga_fuentes.cancelar()
        self._fuentes_vision = {'ventanas': [], 'pantallas': []}
        return ''

    @Slot()
    def abrirVision(self):
        self.visionSolicitada.emit()

    @Slot()
    def listarFuentesVision(self):
        if self._carga_fuentes:
            self._carga_fuentes.cancelar()
        token = self._carga_fuentes = Cancelacion()
        opciones = dict(self.cfg['vision'])

        def trabajo():
            try:
                resultado = fuentes(token, opciones)
            except (ErrorVision, OSError) as error:
                resultado = {'error': str(error), 'ventanas': [], 'pantallas': []}
            if not token.cancelada:
                self.s.vision_fuentes.emit((token, resultado))

        threading.Thread(target=trabajo, daemon=True).start()

    @Slot(object)
    def _recibir_fuentes(self, datos):
        token, resultado = datos
        if token is self._carga_fuentes and not token.cancelada and resultado:
            self._fuentes_vision = resultado
            self.visionFuentes.emit(resultado)

    def _fuente_vision(self, alcance, indice):
        clave = 'ventanas' if alcance == 'ventana' else 'pantallas'
        disponibles = self._fuentes_vision.get(clave, [])
        return disponibles[indice] if 0 <= indice < len(disponibles) else None

    @Slot(str, int, 'QVariantList', str, result=bool)
    def analizarFuenteVision(self, alcance, indice, region, pregunta):
        if self.enTurno or alcance not in ('ventana', 'pantalla', 'region'):
            return False
        fuente = self._fuente_vision(alcance, indice)
        if not fuente:
            return False
        return self._pedir_vision(alcance, pregunta, {'fuente': fuente, 'region': region or None})

    @Slot(str, int, 'QVariantList', result=bool)
    def compartirFuenteVision(self, alcance, indice, region):
        if self.enTurno or not self.visionDisponible or alcance not in ('ventana', 'pantalla', 'region'):
            return False
        permiso = 'ventana' if alcance == 'ventana' else 'pantalla'
        fuente = self._fuente_vision(alcance, indice)
        opciones = self.cfg['vision']
        if not fuente or not opciones[permiso]:
            return False
        perfil = self.gaming.perfil if self.gaming else None
        if perfil and (alcance != 'ventana' or not perfil['vision']
                       or fuente['pid'] != self.gaming.sesiones.pid):
            return False
        datos = {'fuente': fuente, 'region': region or None}
        try:
            if alcance == 'region':
                validar_region(region, fuente)
        except ErrorVision:
            return False
        self.detenerVision()
        self._preparar_indicador()
        self._sesion_vision = SesionVision(alcance, datos, time.monotonic() + 300)
        self._vence_vision.start()
        if opciones['perfil'] == 'avanzado' and opciones['periodico']:
            self._intervalo_vision.start(opciones_validas(opciones)['intervalo'] * 1000)
        self.capturaCambiada.emit()
        return True

    @Slot(str, result=bool)
    def analizarCompartidaVision(self, pregunta):
        if self.enTurno or not self._sesion_vision:
            return False
        return self._pedir_vision('compartida', pregunta, {})

    def _parar_muestra_vision(self):
        if self._muestra_vision:
            self._muestra_vision.cancelar()
            self._muestra_vision = None
            self._restaurar_ventanas_vision()

    def _vision_en_silencio(self):
        return (self.cerrando or self.enTurno or self._micro is not None or self.confirmacion or self._borrador
                or self.cfg['personaje']['silencio'] or self.cfg['mascota']['modo'] == 'concentracion'
                or self.hablante.esperando())

    def _muestrear_vision(self):
        sesion = self._sesion_vision
        if (not sesion or self._muestra_vision or self._vision_en_silencio()
                or not sesion.puede_muestrear(time.monotonic())):
            return
        opciones = dict(self.cfg['vision'])
        perfil = self.gaming.perfil if self.gaming else None
        objetivo = None
        if perfil:
            fuente = sesion.datos['fuente']
            if (not opciones['juego'] or sesion.alcance != 'ventana' or not perfil['vision']
                    or (fuente['id'], fuente['pid']) != self.gaming.objetivo()):
                return
            objetivo = (fuente['id'], fuente['pid'])
        token = self._muestra_vision = Cancelacion()
        sesion.muestras += 1
        self._excluir_ventanas_vision()

        def trabajo():
            try:
                resultado = capturar(sesion.alcance, False, token, objetivo=objetivo,
                                     ajustes=opciones, cambio=True, **sesion.datos)
                firma = resultado.get('firma', []) if resultado else []
            except (ErrorVision, OSError):
                firma = None
            if not token.cancelada:
                self.s.vision_cambio.emit((sesion, token, firma))

        threading.Thread(target=trabajo, daemon=True).start()

    @Slot(object)
    def _recibir_cambio_vision(self, datos):
        sesion, token, firma = datos
        if token is not self._muestra_vision or sesion is not self._sesion_vision:
            return
        self._muestra_vision = None
        self._restaurar_ventanas_vision()
        if firma is None:
            self.detenerVision()
            self._vision_aviso = 'Fuente compartida no disponible o bloqueada. Selecciónala de nuevo.'
            self.capturaCambiada.emit()
            return
        if self._vision_en_silencio() or not sesion.observar(firma, time.monotonic()):
            return
        self._vision_aviso = 'Detecté un cambio en la fuente compartida.'
        self.capturaCambiada.emit()
        self.iniciar_turno('Cambio en la fuente compartida',
                           ('compartida', 'Describe brevemente lo visible. Si no puedes identificarlo, indícalo.', {}),
                           automatico=True)

    @Slot('QVariantList', str, result=bool)
    def analizarArchivosVision(self, urls, pregunta):
        if self.enTurno or not 1 <= len(urls) <= 2:
            return False
        entradas = []
        for seleccion in urls:
            url = QUrl(seleccion)
            path = Path(url.toLocalFile())
            if not url.isLocalFile() or not path.is_absolute() or path.drive.startswith('\\\\'):
                return False
            entradas.append(path)
        return self._pedir_vision('archivo', pregunta, {'entradas': entradas})

    @Slot(str, result=bool)
    def analizarPortapapelesVision(self, pregunta):
        if self.enTurno:
            return False
        imagen = QGuiApplication.clipboard().image()
        return not imagen.isNull() and self._pedir_vision('archivo', pregunta, {'entradas': [imagen]})

    @Slot(str, result=bool)
    def analizarUltimaVision(self, pregunta):
        if self.enTurno or not self.ultimaCapturaDisponible:
            return False
        return self._pedir_vision('ultima', pregunta, {})

    def _pedir_vision(self, alcance, pregunta, datos):
        pregunta = pregunta.strip()[:600] or ('Describe y compara las dos imágenes.'
                                             if len(datos.get('entradas', ())) == 2
                                             else 'Resume brevemente lo que se ve.')
        self.iniciar_turno(pregunta, (alcance, pregunta, datos))
        return self._en_vision

    @staticmethod
    def _codificar_imagen(origen, resolucion):
        if isinstance(origen, Path):
            if origen.stat().st_size > 16 * 1024**2:
                raise ErrorVision('Adjunta una imagen de hasta 16 MiB.')
            lector = QImageReader(str(origen))
            lector.setAutoTransform(True)
            tam = lector.size()
            if not tam.isValid() or tam.width() * tam.height() > 20000000:
                raise ErrorVision('La imagen debe ser legible y tener hasta 20 megapíxeles.')
            imagen = lector.read()
        else:
            imagen = origen
        if imagen.isNull():
            raise ErrorVision('No se pudo abrir la imagen.')
        if max(imagen.width(), imagen.height()) > resolucion:
            imagen = imagen.scaled(resolucion, resolucion, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not imagen.save(buffer, 'PNG'):
            raise ErrorVision('No se pudo preparar la imagen en memoria.')
        return bytes(buffer.data())

    def _borrar_ultima_captura(self):
        self._vence_captura.stop()
        self._ultima_captura = None
        self.capturaCambiada.emit()

    @Slot(object)
    def _guardar_ultima_captura(self, datos):
        token, evidencia, pregunta = datos
        if token is self.cancelacion and not token.cancelada:
            self._ultima_captura = evidencia, pregunta
            self._vence_captura.start()
            self.capturaCambiada.emit()

    @Slot()
    def detenerVision(self):
        self._parar_muestra_vision()
        self._intervalo_vision.stop()
        self._vence_vision.stop()
        self._sesion_vision = None
        self._vision_aviso = ''
        self._borrar_ultima_captura()
        if not self._en_vision or not self.cancelacion:
            return
        self.cancelacion.cancelar()
        self._turno_audio = None
        self.hablante.silenciar()
        self._fin_captura()
        if self._cuenta_captura.isActive():
            self._cuenta_captura.stop()
            self._trabajo_captura = None
            self.terminar()

    @Slot(result='QVariantMap')
    def opcionesHerramientas(self):
        return {
            'permisos': [{'id': nombre, 'activo': self.registro.permitido(nombre)}
                         for nombre in self.registro.nombres()],
            'carpetas': '\n'.join(p for p in self.cfg['herramientas']['carpetas_permitidas'] if isinstance(p, str)),
            'historial': '\n'.join(self.registro.acciones.resumen()),
            'acciones_activas': self.cfg['herramientas'].get('acciones_activas', True),
            'alias_aplicaciones': '\n'.join(f'{a} = {v}' for a, v in self.cfg['herramientas']['alias_aplicaciones'].items()),
            'alias_carpetas': '\n'.join(f'{a} = {v}' for a, v in self.cfg['herramientas']['alias_carpetas'].items()),
            'aplicaciones_autorizadas': '\n'.join(v for v in self.cfg['herramientas']['aplicaciones_autorizadas']
                                                   if isinstance(v, str)),
        }

    @Slot(result='QVariantList')
    def opcionesRutinas(self):
        return [dict(nombre=r.nombre, frase=r.frases[0], ordenes=r.descripcion,
                     resumen=' · '.join(map(describir_paso, r.pasos)))
                for r in self.cerebro.rutinas.rutinas.values()]

    @Slot(str, str, str, str, result=str)
    def guardarRutina(self, nombre, frase, ordenes, anterior):
        if self.ocupada or not self.cfg['herramientas'].get('acciones_activas', True):
            return 'Las acciones están desactivadas o hay un turno abierto.'
        nombre, frase = nombre.strip(), frase.strip()
        if not nombre or not frase or not all(len(t) <= 80 and t.isprintable() for t in (nombre, frase)):
            return 'Indica un nombre y una frase de hasta 80 caracteres.'
        guardadas = self.cerebro.rutinas.rutinas
        anterior = anterior or nombre
        if any(normalizar(nombre) == normalizar(r.nombre) or any(normalizar(frase) == normalizar(f) for f in r.frases)
               for r in guardadas.values() if r.nombre != anterior):
            return 'Ya existe una rutina con ese nombre o esa frase.'
        lineas = [linea.strip() for linea in ordenes.splitlines() if linea.strip()]
        pasos = []
        for linea in lineas:
            pasos.extend(self.registro.ordenes_directas(linea) or [(None, {})])
        if not pasos and anterior in guardadas:
            definidos = guardadas[anterior].pasos
        elif not 1 <= len(pasos) <= 8 or any(h not in PASOS or consulta_local(h, a)
                                             or not self.registro.validar_paso(h, a) for h, a in pasos):
            return 'Indica entre una y ocho acciones compatibles.'
        else:
            definidos = [dict(herramienta=h, argumentos=a) for h, a in pasos]
        try:
            self.cerebro.rutinas.guardar(Rutina(nombre, [frase], definidos,
                                               descripcion='\n'.join(lineas)), anterior)
        except OSError:
            return 'No se pudo guardar la rutina.'
        return ''

    @Slot(str, result=str)
    def borrarRutina(self, nombre):
        if self.ocupada or not self.cfg['herramientas'].get('acciones_activas', True):
            return 'Las acciones están desactivadas o hay un turno abierto.'
        try:
            if self.cerebro.rutinas.borrar(nombre):
                return ''
        except OSError:
            return 'No se pudo borrar la rutina.'
        return 'No encuentro esa rutina.'

    @Slot(str, bool)
    def _aviso_agenda(self, texto, hablar):
        if self.cerrando:
            return
        self.chat.agregar('Aviso', texto)
        if self.cfg['personaje'].get('silencio', False):
            return
        if not self.ocupada:
            self.mostrar_estado(texto, 'aviso')
        if self.mascota:
            self.mascota.notificar(texto)
        if hablar and self.hablante.estado in ('lista', 'cargando'):
            self._voz_agenda.append(texto)
            self._leer_agenda()

    def _leer_agenda(self):
        if self.ocupada or self.hablante.esperando():
            return
        avisos, self._voz_agenda = self._voz_agenda, []
        if not self.cfg['personaje'].get('silencio', False):
            for aviso in avisos:
                expresion = Expresion(self.cfg['expresion'], aviso, self.cfg['mascota']['modo'])
                self.hablante.decir(aviso, expresion.interpretar(aviso))

    @Slot(result='QVariantMap')
    def opcionesConsultas(self):
        motor = self.cerebro.consultas
        historial = ['{} · {} · {}'.format(h['fecha'][:16].replace('T', ' ') + ' UTC',
                    h['herramienta'].replace('_', ' '), h['fuente'] or 'sin resultado')
                    for h in motor.historial()]
        return dict(motor.opciones, historial='\n'.join(historial),
                    herramientas=[dict(id=n, activo=motor.permitido(n)) for n in motor.herramientas])

    @Slot()
    def limpiarConsultas(self):
        self.cerebro.consultas.limpiar()

    @Property(str, notify=consultaCambiada)
    def estadoConsulta(self):
        return self._consulta_estado

    @Slot(object)
    def _mostrar_consulta(self, evento):
        if evento is None:
            self._consulta_estado = ''
        elif evento['tipo'] == 'consulta_inicio':
            nombre = evento['nombre'].replace('_', ' ')
            self._consulta_estado = f'Consultando · {nombre}'
        else:
            res = evento['resultado']
            nombre = (evento['nombre'] or 'consulta').replace('_', ' ')
            self._consulta_estado = f'{nombre} · {res.fuente}' if res.ok else f'{nombre} · sin resultado'
            datos = res.datos or {}
            if datos.get('cache'):
                self._consulta_estado += ' · caché'
            enlaces = [r['url'] for r in datos.get('resultados', [])]
            if datos.get('url'):
                enlaces.append(datos['url'])
            self.chat.enlaces_consulta = enlaces
        self.consultaCambiada.emit()

    @Slot('QVariantMap', str, result=str)
    @Slot('QVariantMap', str, 'QVariantMap', result=str)
    def guardarHerramientas(self, permisos, carpetas, consultas=None):
        if self.ocupada:
            return 'Espera a que termine el turno.'
        rutas = list(dict.fromkeys(p.strip() for p in carpetas.splitlines() if p.strip()))
        for ruta in rutas:
            if not self.registro.raiz_valida(Path(ruta)):
                return f'Carpeta no válida: {ruta}. Elige una ruta local absoluta y existente.'
        opciones = dict(self.cfg['herramientas'], carpetas_permitidas=rutas,
                        permisos={n: permisos[n] for n in self.registro.nombres() if type(permisos.get(n)) is bool})
        cambios = dict(herramientas=opciones)
        if consultas is not None:
            if type(consultas.get('acciones_activas')) is bool:
                opciones['acciones_activas'] = consultas['acciones_activas']
            if 'aplicaciones_autorizadas' in consultas:
                nombres = list(dict.fromkeys(l.strip() for l in str(consultas['aplicaciones_autorizadas']).splitlines()
                                             if l.strip()))
                if len(nombres) > 100 or any(len(n) > 80 or not n.isprintable() for n in nombres):
                    return 'Puedes autorizar hasta 100 nombres de aplicaciones, uno por línea.'
                opciones['aplicaciones_autorizadas'] = nombres
            for campo, normalizar_alias in (('alias_aplicaciones', limpiar_consulta), ('alias_carpetas', sin_acentos)):
                if campo not in consultas:
                    continue
                alias = {}
                for linea in str(consultas[campo]).splitlines():
                    if not linea.strip():
                        continue
                    clave, _, valor = linea.partition('=')
                    clave, valor = normalizar_alias(clave.strip()), valor.strip()
                    if not clave or clave in alias or not valor or len(clave) > 80 or len(valor) > 260 or not valor.isprintable():
                        return 'Escribe cada alias una sola vez, en una línea con formato alias = destino.'
                    alias[clave] = valor
                opciones[campo] = alias
            ciudad = str(consultas.get('ciudad', '')).strip()
            searxng = str(consultas.get('searxng', '')).strip()
            limite = consultas.get('solicitudes_minuto')
            if len(ciudad) > 90 or (ciudad and not ciudad.isprintable()) or type(limite) is not int or not 1 <= limite <= 120:
                return 'Revisa la ciudad y el límite de solicitudes (1–120).'
            if searxng:
                try:
                    endpoint_searxng(searxng)
                except ConsultaError as e:
                    return str(e)
            controles = consultas.get('permisos', {})
            cambios['consultas'] = dict(internet=consultas.get('internet') is True, ciudad=ciudad, searxng=searxng,
                                        solicitudes_minuto=limite,
                                        permisos={n: controles[n] for n in self.cerebro.consultas.herramientas
                                                  if type(controles.get(n)) is bool})
        try:
            config.guardar(dict(self.cfg, **cambios))
        except OSError:
            return 'No se pudieron guardar los permisos de las herramientas.'
        self.cfg.update(cambios)
        return ''

    def _mostrar_captura(self, mensaje):
        self._captura = mensaje
        self.capturaCambiada.emit()

    def _preparar_indicador(self):
        pantalla = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = pantalla.availableGeometry()
        self._posicion_captura = QPoint(area.x() + max(0, (area.width() - 440) // 2), area.y() + 18)

    def _excluir_ventanas_vision(self):
        if QGuiApplication.platformName() == 'windows':
            for ventana in QGuiApplication.topLevelWindows():
                if ventana.isVisible():
                    hwnd = int(ventana.winId())
                    if excluir_ventana(hwnd):
                        self._ventanas_excluidas.add(hwnd)

    def _restaurar_ventanas_vision(self):
        for hwnd in self._ventanas_excluidas:
            excluir_ventana(hwnd, excluir=False)
        self._ventanas_excluidas.clear()

    def _ejecutar_captura(self):
        trabajo, self._trabajo_captura = self._trabajo_captura, None
        if trabajo is not None:
            if self.cancelacion.cancelada:
                self._fin_captura()
                self.terminar()
                return
            self._mostrar_captura('Capturando y leyendo en este equipo…')
            self._excluir_ventanas_vision()
            threading.Thread(target=trabajo, daemon=True).start()

    @Slot()
    def _fin_captura(self):
        self._restaurar_ventanas_vision()
        self._mostrar_captura('')

    @Property(bool, notify=mascotaCambiada)
    def mascotaActiva(self):
        return self.mascota is not None and self.mascota.activa

    @Property(bool, notify=mascotaCambiada)
    def mascotaDisponible(self):
        return self.mascota is not None

    @Slot(bool)
    def mostrarEscena(self, visible):
        self._escena_visible = visible
        if self.mascota and self.mascota.activa:
            self.mascota._aplicar()

    @Slot()
    def menuMascota(self):
        if self.mascota is not None:
            self.mascota.menu()

    @Slot(int)
    def abrirCentro(self, pagina):
        self.raiz.showNormal()
        self.raiz.raise_()
        self.raiz.requestActivate()
        self.centroSolicitado.emit(pagina)

    @Slot(result=bool)
    def cerrarCentro(self):
        if self.mascotaActiva and self._avatar.get('modelo') and not self.cerrando and not self.confirmacion:
            self.raiz.hide()
            return False
        if self.mascota is not None and not self.mascotaActiva and not self.cerrando:
            self.mascota.salir()
            return self.cerrando
        return self.cerrar()

    @Slot(str)
    def avisarAvatar(self, mensaje):
        self._avatar_problema = mensaje
        self.avatarProblemaCambiado.emit()

    @Property(QObject, constant=True)
    def vestuario(self):
        return self._vestuario

    @Property(QObject, constant=True)
    def rendimiento(self):
        return self._rendimiento

    def cargar_avatar(self, plan=None):
        opciones = self._vestuario.avatar(actualizar=True)
        self._avatar = {}
        problema = ''
        if opciones['modelo'] and not os.environ.get('REMIA_MODO_SEGURO'):
            try:
                if not web_disponible():
                    raise ValueError('Qt WebEngine no está disponible. Instala el extra live2d y reinicia RemIA.')
                plan = plan or preparar(opciones['modelo'], opciones['runtime'])
                self._avatar = dict(plan, fps=max(10, min(60, int(opciones['fps']))))
            except (ValueError, OSError, KeyError, TypeError, AttributeError, OverflowError) as error:
                problema = f'Live2D · {error}'
        self.avisarAvatar(problema)
        self.avatarCambiado.emit()

    @Slot(result='QVariantMap')
    def opcionesAvatar(self):
        return dict(self._vestuario.avatar())

    @Slot(result='QVariantMap')
    def opcionesMascota(self):
        return dict(ajustes_validos(self.cfg['mascota']),
                    modos=[dict(id=clave, etiqueta=nombre) for clave, nombre in MODOS.items()],
                    frecuencias=[dict(id=clave, etiqueta=nombre) for clave, nombre in FRECUENCIAS.items()])

    @Slot(QUrl, result=str)
    def rutaLocalAvatar(self, url):
        return url.toLocalFile()

    @Slot(str, str, int, result=str)
    @Slot(str, str, int, 'QVariantMap', result=str)
    def guardarAvatar(self, modelo, runtime, fps, comportamiento=None):
        modelo = modelo.strip()
        runtime = runtime.strip()
        if not 10 <= fps <= 60:
            return 'El límite debe estar entre 10 y 60 FPS.'
        origen_distinto = modelo != self._vestuario.avatar()['modelo']
        opciones = dict(modelo=modelo if origen_distinto else self.cfg['avatar']['modelo'], runtime=runtime, fps=fps)
        cambia_avatar = opciones != self.cfg['avatar']
        mascota = self.cfg['mascota']
        ajustes = ajustes_validos(dict(mascota, **comportamiento)) if comportamiento else {}
        cambia_mascota = any(mascota.get(k) != v for k, v in ajustes.items())
        try:
            if modelo and (cambia_avatar or origen_distinto):
                preparar(modelo, runtime)
            nueva_cfg = dict(self.cfg, avatar=opciones, mascota=dict(mascota, **ajustes))
            if origen_distinto:
                nueva_cfg['vestuario'] = dict(self.cfg['vestuario'], seleccionado='', automatico=False)
            config.guardar(nueva_cfg)
        except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
            return f'No se pudo guardar el avatar: {error}'
        if cambia_avatar or origen_distinto:
            self.cfg['avatar'] = opciones
            if origen_distinto:
                self._vestuario.restablecer(nueva_cfg['vestuario'])
            self.cargar_avatar()
        if cambia_mascota:
            mascota.update(ajustes)
            self._configurar_iniciativa()
            if self.mascota is not None:
                self.mascota.actualizar_opciones()
            self._vestuario.revisar()
        return ''

    def show(self):
        self.raiz.show()

    def close(self):
        self.raiz.close()

    def comprobar_conexion(self):
        try:
            self.s.conexion.emit('Ollama ' + str(self.cliente.version()), True)
        except Exception:
            self.s.conexion.emit('Ollama sin conexión', False)
            return
        o = self.cfg['ollama']
        if (os.environ.get('REMIA_MODO_SEGURO') or not o['precargar'] or not host_local(o['host'])
                or self._rendimiento.politica.nombre != 'Equilibrado'
                or o['keep_alive'] in (0, '0', '0s')):
            return
        try:
            if self.cliente.residentes():
                return
            info = self.cliente.informacion(self.cerebro.modelo)
            if info.get('remote_host') or info.get('remote_model') or self.cerebro.modelo.endswith(('-cloud', ':cloud')):
                return
            if self._llm_gaming.acquire(blocking=False):
                try:
                    if not self.ocupada and not self.cerrando and self._rendimiento.politica.nombre == 'Equilibrado':
                        self.cliente.precargar(self.cerebro.modelo, o['keep_alive'])
                finally:
                    self._llm_gaming.release()
        except Exception:
            pass

    @Slot(object)
    def _metricas_turno(self, metricas):
        if 'vision_metodo' in metricas:
            for clave in ('captura_ms', 'ocr_ms', 'cpu_ms', 'pico_mib'):
                self._rendimiento.latencia('vision_' + clave, metricas.get('vision_' + clave))
            self._rendimiento.latencia('vision_inferencia', metricas.get('total_s'))
            return
        self._rendimiento.latencia('token', metricas.get('primer_token_s'))
        self._rendimiento.latencia('fragmento', metricas.get('primer_fragmento_s'))
        self._rendimiento.latencia('respuesta', metricas.get('total_s'))
        self.chat.registrar_memoria(metricas.get('memoria_referencias'), metricas.get('memoria_gaming'))

    @Property(bool, notify=memoriaCambiada)
    def memoriaDisponible(self):
        return self._memoria_local is not None

    @Property(bool, notify=memoriaCambiada)
    def memoriaOcupada(self):
        return self._memoria_ocupada

    @Slot(str, 'QVariantMap', result=bool)
    def operarMemoria(self, accion, datos):
        if self._memoria_ocupada or self.cerrando:
            return False
        memoria = self._memoria_local
        traza = self.chat.trazas_memoria.get(datos.get('fila')) if accion == 'traza' else None
        if accion in ('exportar', 'importar'):
            datos['ruta'] = QUrl(datos['url']).toLocalFile()
        self._memoria_ocupada = True
        self.memoriaCambiada.emit()

        def trabajo():
            try:
                if traza and traza[1] and Path(traza[1]).is_file():
                    with SQLiteMemoryService(traza[1]) as juego:
                        resultado = {'traza': juego.consultar_usados(traza[0])}
                elif traza and not traza[1] and memoria is not None:
                    resultado = {'traza': memoria.consultar_usados(traza[0])}
                elif accion == 'traza':
                    resultado = {'traza': [], 'mensaje': 'Los recuerdos de esta respuesta no están disponibles.'}
                elif memoria is None:
                    resultado = {'error': 'Activa la memoria local y guarda los ajustes.'}
                elif accion in ('actualizar', 'borrar', 'restaurar', 'categoria', 'importar'):
                    with self._llm_gaming:
                        resultado = operar_memoria(memoria, accion, datos)
                        self.cerebro.reiniciar()
                else:
                    resultado = operar_memoria(memoria, accion, datos)
            except Exception as error:
                resultado = {'error': str(error)}
            self.s.inspector_memoria.emit(dict(resultado, accion=accion))

        threading.Thread(target=trabajo, name='RemIA inspector de memoria', daemon=True).start()
        return True

    @Slot(object)
    def _resultado_inspector_memoria(self, resultado):
        self._memoria_ocupada = False
        if 'estado_personaje' in resultado:
            self.personaje.restaurar(resultado.pop('estado_personaje'))
            self.personajeCambiada.emit()
        self.memoriaCambiada.emit()
        self.memoriaResultado.emit(resultado)

    @Slot(str, bool)
    def mostrar_conexion(self, estado, conectada):
        self._conexion, self._conectada = estado, conectada
        self.conexionCambiada.emit()

    def evento_voz(self, evento):
        self.s.visual.emit(evento)

    @Slot(object)
    def actualizar_visual(self, evento):
        if 'epoca' in evento and evento['epoca'] != self.hablante.epoca:
            return
        if evento.get('turno') is not None and evento['turno'] != self._turno_audio:
            return
        self.envolvente.evento(evento)
        tipo = evento.get('tipo')
        if tipo in ('fin', 'fin_fragmento', 'silencio'):
            self.fraseReproducida.emit('')
            self._pausa_expresion.stop()
            self._mostrar_pauta(None)
        elif tipo == 'inicio' and self._fase != 'cancelando':
            if self._turno_audio is not None and evento.get('turno') == self._turno_audio and not self._primer_audio:
                self._primer_audio = True
                self._rendimiento.latencia('audio', evento['t0'] - self._turno_audio)
                self._rendimiento.latencia('tts', evento.get('generar_s'))
                self._rendimiento.latencia('preparacion_audio', evento.get('preparacion_s'))
                self._rendimiento.latencia('reproduccion', evento.get('arranque_s'))
            self.fraseReproducida.emit(evento.get('texto', ''))
            self._pausa_expresion.stop()
            self._mostrar_pauta(evento.get('pauta'))
        if tipo == 'inicio' and self._fase != 'cancelando':
            self.mostrar_estado('Reproduciendo…', 'hablando')
        elif tipo in ('fin', 'fin_fragmento') and self._fase == 'hablando':
            if tipo == 'fin' and self.manos and self._activacion.abierta:
                self._activacion.renovar()
            if self.ocupada or tipo == 'fin_fragmento':
                self.mostrar_estado('Preparando respuesta…', 'pensando')
            elif self.manos and self._micro is not None:
                self.mostrar_estado('Escuchando…', 'escuchando')
            else:
                self.mostrar_estado('Lista para conversar')

    @Slot(str, str)
    def mostrar_estado(self, texto, fase='lista'):
        if fase != self._fase:
            self._ultima_interaccion = time.monotonic()
            self._retirar_propuesta()
        self._estado, self._fase = texto, fase
        self.eventos.publicar('fase', fase=fase)
        self.estadoCambiado.emit()

    @Property(str, notify=estadoCambiado)
    def actividadPersonaje(self):
        return self.personaje.objetivo if self._fase == 'lista' else self.personaje.actividad

    @Property(str, notify=estadoCambiado)
    def resumenPersonaje(self):
        return ' · '.join(f'{k.capitalize()} {v:.0f}/100' for k, v in self.personaje.niveles.items())

    @Property('QVariantMap', notify=personajeCambiado)
    def opcionesPersonaje(self):
        return dict(self.cfg['personaje'])

    @Slot()
    def reiniciarPersonaje(self):
        if self.ocupada:
            return
        self.personaje.reiniciar()
        if self.cerebro.memoria:
            try:
                self.cerebro.memoria.guardar_personaje(self.personaje.guardar())
            except Exception as error:
                self.mostrar_estado(str(error), 'aviso')
                return
        self.mostrar_estado('Intereses y estado narrativo restablecidos')

    @Property(str, notify=propuestaCambiada)
    def propuesta(self):
        return self._propuesta

    @Slot()
    def descartarPropuesta(self):
        self._propuesta_hasta = 0
        self._retirar_propuesta()

    def _retirar_propuesta(self):
        if self._propuesta:
            self._propuesta = ''
            self._ocultar_propuesta.stop()
            self.propuestaCambiada.emit()

    @Slot(bool)
    def editarBorrador(self, presente):
        self._borrador = presente
        self._ultima_interaccion = time.monotonic()
        self._retirar_propuesta()

    def _configurar_iniciativa(self):
        self.descartarPropuesta()
        self._iniciativa_timer.stop()
        opciones = self.cfg['personaje']
        mascota = self.cfg['mascota']
        minutos = {'frecuente': 3, 'normal': 10, 'espaciada': 25}.get(mascota['frecuencia_interacciones'])
        if (opciones['iniciativa'] and not opciones['silencio'] and minutos and mascota['modo'] == 'normal'
                and not self.iniciativa.sin_respuesta and len(self.iniciativa.ofrecidas) < 3):
            self._ultima_interaccion = time.monotonic()
            self._iniciativa_timer.start(minutos * 60000)

    def _proponer(self):
        if (not self._iniciativa_timer.isActive() or self.cerrando or self._borrador or self.ocupada
                or self.manos or self.hablando or self._fase != 'lista' or self.contextoSerio
                or self.gamingRender or self.confirmacion or self._captura or self.hablante.esperando()
                or self.iniciativa.sin_respuesta or self._rendimiento.suspendido
                or time.monotonic() - self._ultima_interaccion < self._iniciativa_timer.interval() / 1000 - 1):
            return
        centro = self.raiz.isActive() and self.raiz.property('admitePropuesta')
        escritorio = self.mascota and self.mascota._disponible() and self.cfg['mascota']['bocadillos']
        if not centro and not (escritorio and self.cfg['personaje']['reposo_windows']
                               and self.ambiente.escritorio_en_reposo()):
            return
        datos = self.ambiente.leer(self.cfg['personaje'])
        datos['episodios'] = self.cfg['personaje']['episodios'] and self.cerebro.memoria is not None
        datos['sesion_s'] = int(time.monotonic() - self._inicio_sesion)
        texto = self.iniciativa.elegir(self.personaje, datos)
        if texto:
            self._propuesta = texto
            self._propuesta_hasta = time.monotonic() + 180
            self._iniciativa_timer.stop()
            self.propuestaCambiada.emit()
            self._ocultar_propuesta.start()

    @Slot(str, result=bool)
    def tocarPersonaje(self, zona):
        ahora = time.monotonic()
        if (zona not in ('cabeza', 'cuerpo') or self.ocupada or self.manos or self.hablando
                or self._fase != 'lista' or self.hablante.esperando() or self.contextoSerio or self.gamingRender
                or not self.cfg['personaje']['gestos'] or ahora - self._ultimo_toque < 8):
            return False
        self._ultimo_toque = ahora
        frase = '¡Orejas atentas!' if zona == 'cabeza' else '¡Aquí estoy!'
        self.chat.agregar('RemIA', frase)
        return True

    @Slot(str, bool)
    def cambiarPersonaje(self, clave, valor):
        if clave not in self.cfg['personaje'] or type(self.cfg['personaje'][clave]) is not bool:
            return
        nueva = dict(self.cfg['personaje'], **{clave: valor})
        if clave == 'escena':
            nueva['escena_elegida'] = True
        try:
            config.guardar(dict(self.cfg, personaje=nueva))
        except OSError as error:
            self.mostrar_estado(str(error), 'aviso')
            return
        self.cfg['personaje'] = nueva
        self._configurar_iniciativa()
        self.personajeCambiado.emit()

    @Slot(object)
    def agregar_texto(self, datos):
        cancelacion, texto = datos
        if cancelacion is self.cancelacion and not cancelacion.cancelada:
            self.chat.insertar(texto)

    @Slot(str, result=bool)
    def enviar(self, texto):
        texto = texto.strip()
        if not texto or self.enTurno:
            return False
        self.iniciar_turno(texto)
        return True

    def iniciar_turno(self, texto, peticion_vision=None, *, automatico=False):
        self._parar_muestra_vision()
        rendimiento_anterior = self.cfg['rendimiento']['perfil']
        self._mostrar_consulta(None)
        propuesta = self.iniciativa.ultima if time.monotonic() <= self._propuesta_hasta else ''
        self.descartarPropuesta()
        self.iniciativa.sin_respuesta = False
        self._configurar_iniciativa()
        self._ultima_interaccion = time.monotonic()
        if self.gaming and self.gaming.perfiles:
            self.gaming.comprobar()
        perfil = self.gaming.perfil if self.gaming else None
        sesion = self._contexto_sesion
        objetivo = None
        vision = peticion_vision or solicitud(texto)
        datos_vision = peticion_vision[2] if peticion_vision else {}
        ajustes_vision = dict(self.cfg['vision'], **opciones_validas(self.cfg['vision']))
        if vision:
            alcance, pregunta = vision[:2]
            if alcance == 'compartida':
                if not self._sesion_vision or time.monotonic() >= self._sesion_vision.vence:
                    self.chat.agregar('Aviso', 'Comparte una fuente desde el panel Visión antes de consultarla.')
                    if self.manos:
                        self.espera_voz.start()
                    return
                alcance, datos_vision = self._sesion_vision.alcance, self._sesion_vision.datos
                if not automatico:
                    self._sesion_vision.espera_respuesta = False
                    self._vision_aviso = ''
                    self.capturaCambiada.emit()
            permiso = 'pantalla' if alcance == 'region' else alcance
            metodo_vision = estrategia(pregunta)
            if perfil and alcance not in ('archivo', 'ultima'):
                fuente = datos_vision.get('fuente')
                if alcance == 'ventana' and perfil['vision']:
                    if fuente:
                        if fuente['pid'] == self.gaming.sesiones.pid:
                            objetivo = fuente['id'], fuente['pid']
                    else:
                        objetivo = self.gaming.objetivo()
                if not objetivo:
                    motivo = 'Gaming solo permite leer la ventana activa del juego con permiso en su perfil y en Visión.'
                    self.chat.agregar('Aviso', motivo)
                    self.mostrar_estado(motivo, 'aviso')
                    if self.manos:
                        self.espera_voz.start()
                    return
            if (not self.visionDisponible or not ajustes_vision.get(permiso, alcance in ('archivo', 'ultima'))
                    or (metodo_vision not in ('transcribir', 'error') and ajustes_vision['perfil'] != 'ligero'
                        and not host_local(self.cfg['ollama']['host']))):
                motivo = ('Activa el permiso correspondiente en Ajustes → Visión y usa Ollama local.'
                          if self.visionDisponible else 'La visión de escritorio está disponible en Windows.')
                self.chat.agregar('Aviso', motivo)
                self.mostrar_estado(motivo, 'aviso')
                if self.manos:
                    self.espera_voz.start()
                return
            ultima_captura = self._ultima_captura
            if alcance == 'ultima' and ultima_captura is None:
                self.chat.agregar('Aviso', 'Todavía no hay una captura disponible en esta sesión.')
                if self.manos:
                    self.espera_voz.start()
                return
        self.espera_voz.stop()
        self.ocupada = True
        self._en_vision = bool(vision)
        if not vision:
            self.eventos.publicar('turno', texto=texto)
        cancelacion = self.cancelacion = Cancelacion()
        turno = self._turno_audio = time.monotonic()
        self._primer_audio = False
        for dato in ('audio', 'tts', 'preparacion_audio', 'reproduccion'):
            self._rendimiento.latencia(dato, None)
        self.chat.iniciar_turno(texto)
        self._fila_vision = self.chat.rowCount() if vision else None
        self.visionRespuestaCambiada.emit()
        modo = 'gaming' if perfil else self.cfg['mascota']['modo']
        tono = self.cerebro.tono if isinstance(self.cerebro.tono, str) and not perfil else 'normal'
        restantes = self.cerebro._tono_restantes
        expresion = Expresion(self.cfg['expresion'], texto, modo, tono,
                              restantes if type(restantes) is int and not perfil else 0)
        if self.hablante.esperando():
            self.hablante.silenciar()
        self._pausa_expresion.stop()
        if not self.envolvente.activa or expresion.seria:
            self._pauta = None
        self._expresion_seria = expresion.tono in ('serio', 'carinoso')
        self.expresionCambiada.emit()
        self.mostrar_estado('Preparando respuesta…', 'pensando')
        if self.manos and not vision:
            self._abrir_micro()
        if self._rendimiento.politica.nombre == 'Equilibrado' and self.cfg['salida']['precargar']:
            self.hablante.preparar()

        def trabajo():
            error = ''
            voz_consulta = None

            def eventos_consulta(evento):
                nonlocal voz_consulta
                if evento['tipo'] in ('consulta_inicio', 'consulta_fin'):
                    if evento['tipo'] == 'consulta_fin':
                        voz_consulta = evento['resultado'].voz
                    if not cancelacion.cancelada:
                        self.s.consulta.emit(evento)

            def texto_recibido(fragmento):
                if cancelacion.cancelada:
                    return
                self.s.texto.emit((cancelacion, fragmento))
                if automatico and self.cfg['personaje']['silencio']:
                    return
                if voz_consulta:
                    fragmento = voz_consulta
                if not cancelacion.cancelada and fragmento.strip() and not bloque_codigo(fragmento):
                    if not self.hablante.decir(fragmento, expresion.interpretar, turno, cancelacion=cancelacion):
                        pauta = expresion.interpretar(fragmento)
                        if pauta:
                            self.s.expresion.emit((cancelacion, pauta))

            def confirmar(pregunta):
                evento = threading.Event()
                caja = {'evento': evento, 'respuesta': False, 'cancelacion': cancelacion}
                self.s.confirmar.emit(pregunta, caja)
                while not evento.wait(.1):
                    if cancelacion.cancelada:
                        return False
                return caja['respuesta'] and not cancelacion.cancelada

            try:
                if vision:
                    anterior = ''
                    try:
                        incluir = (ajustes_vision['imagen'] and ajustes_vision['perfil'] != 'ligero'
                                   and metodo_vision in ('ocr', 'visual') and (not perfil or ajustes_vision['juego']))
                        solo_fallback = metodo_vision == 'ocr'
                        if alcance == 'ultima':
                            evidencia, anterior = ultima_captura
                        elif alcance == 'archivo':
                            evidencia = []
                            for origen in datos_vision['entradas']:
                                if cancelacion.cancelada:
                                    return
                                imagen = self._codificar_imagen(origen, ajustes_vision['resolucion'])
                                lectura = capturar('archivo', incluir, cancelacion, entrada=imagen,
                                                   ajustes=ajustes_vision, imagen_si_sin_texto=solo_fallback)
                                if lectura is None:
                                    return
                                evidencia.append(lectura)
                        else:
                            evidencia = capturar(alcance, incluir, cancelacion, objetivo=objetivo,
                                                 ajustes=ajustes_vision, imagen_si_sin_texto=solo_fallback,
                                                 **datos_vision)
                    finally:
                        self.s.fin_captura.emit()
                    if evidencia is None or cancelacion.cancelada:
                        return
                    with self._llm_gaming, self._contexto_gaming(perfil, sesion, vision=True):
                        resultado = self.cerebro.responder_pantalla(pregunta, evidencia, al_texto=texto_recibido,
                                                                   cancelacion=cancelacion, ajustes=ajustes_vision,
                                                                   anterior=anterior)
                    if alcance != 'ultima' and not resultado.get('error'):
                        self.s.vision_evidencia.emit((cancelacion, evidencia, pregunta))
                    muestras = evidencia if isinstance(evidencia, list) else [evidencia]
                    metricas = resultado.setdefault('metricas', {})
                    for clave in ('captura_ms', 'ocr_ms', 'cpu_ms', 'pico_mib'):
                        mediciones = [m[clave] for m in muestras if clave in m]
                        if mediciones and alcance != 'ultima':
                            metricas['vision_' + clave] = (max if clave == 'pico_mib' else sum)(mediciones)
                else:
                    with self._llm_gaming, self._contexto_gaming(perfil, sesion):
                        resultado = self.cerebro.responder(texto, al_texto=texto_recibido, confirmar=confirmar,
                                                           al_evento=eventos_consulta,
                                                           cancelacion=cancelacion, markdown=True,
                                                           propuesta=propuesta if not perfil and host_local(self.cfg['ollama']['host']) else '')
                        if perfil and self.cerebro.memoria and resultado.get('metricas', {}).get('memoria_referencias'):
                            resultado['metricas']['memoria_gaming'] = self.cerebro.memoria.ruta
                if resultado.get('error') and not cancelacion.cancelada:
                    error = str(resultado['error'])
                if not cancelacion.cancelada and 'metricas' in resultado:
                    self.s.metricas.emit(resultado['metricas'])
            except Exception as e:
                if not cancelacion.cancelada:
                    error = 'Error: ' + str(e)
            finally:
                self.s.fin.emit(error)

        self._perfil_antes_del_turno = rendimiento_anterior

        if vision:
            self._preparar_indicador()
            self._trabajo_captura = trabajo
            if objetivo:
                self._mostrar_captura('Captura del juego en 3,5 s. Mantén su ventana activa.')
            elif datos_vision or peticion_vision or alcance == 'ultima':
                self._mostrar_captura('Preparando análisis local…')
                self._cuenta_captura.start(150)
                return
            else:
                destino = 'una ventana' if alcance == 'ventana' else 'el monitor de la ventana activa'
                self._mostrar_captura(f'Captura de {destino} en 3,5 s. Cambia a la ventana que quieres consultar.')
            self._cuenta_captura.start(3500)
        else:
            threading.Thread(target=trabajo, daemon=True).start()

    @Slot(str, object)
    def preguntar(self, texto, caja):
        if caja['cancelacion'].cancelada:
            caja['evento'].set()
            return
        self._caja, self._confirmacion = caja, texto
        self._silenciar_micro()
        if not self.raiz.isVisible() or self.raiz.visibility() == self.raiz.Visibility.Minimized:
            self.abrirCentro(-1)
        else:
            self.raiz.raise_()
            self.raiz.requestActivate()
        self.confirmacionCambiada.emit()

    @Slot(bool)
    def responderConfirmacion(self, aceptada):
        if self._caja is not None:
            self._caja['respuesta'] = aceptada
            self._caja['evento'].set()
            self._caja, self._confirmacion = None, ''
            self.confirmacionCambiada.emit()
            if self.manos:
                self._abrir_micro()

    @Slot(str)
    def terminar(self, error=''):
        self._en_vision = False
        self.chat.terminar()
        if self._consulta_estado.startswith('Consultando'):
            self._consulta_estado = 'Consulta cancelada' if self.cancelacion and self.cancelacion.cancelada else ''
            self.consultaCambiada.emit()
        self.ocupada = False
        self.cancelacion = None
        if getattr(self, '_perfil_antes_del_turno', self.cfg['rendimiento']['perfil']) != self.cfg['rendimiento']['perfil']:
            self._rendimiento.aplicar()
            if self.cfg['rendimiento']['perfil'] == 'gaming':
                self._reposo_gaming.start()
        self._configurar_iniciativa()
        self._leer_agenda()
        if error:
            self.chat.agregar('Aviso', error)
        if self._voz_pendiente:
            texto, self._voz_pendiente = self._voz_pendiente, ''
            self.iniciar_turno(texto)
            return
        if self.hablante.esperando():
            if self.envolvente.activa:
                self.mostrar_estado('Reproduciendo…', 'hablando')
            else:
                self.mostrar_estado('Preparando voz…', 'pensando')
        else:
            self.mostrar_estado('Lista para conversar')
        if self.manos and self._micro is not None and not self.hablante.esperando():
            self.mostrar_estado('Escuchando…', 'escuchando')
        if self.manos or self.hablante.esperando():
            self.espera_voz.start()

    @Slot()
    def comprobar_voz_pendiente(self):
        if self.manos:
            self._abrir_micro()
        if self.hablante.esperando() or (self.manos and self.hablante.estado == 'cargando'):
            return
        self._leer_agenda()
        if self.hablante.esperando():
            return
        self.espera_voz.stop()
        if self.manos:
            self._abrir_micro()
        elif self.hablante.estado == 'error':
            self.mostrar_estado('No se pudo reproducir la respuesta', 'aviso')
        elif self.fase in ('pensando', 'hablando'):
            self.mostrar_estado('Lista para conversar')

    @Slot()
    def escuchar(self):
        if self.confirmacion or self._captura:
            return
        self._abrir_micro(manual=True)

    def _abrir_micro(self, manual=False):
        if self.cerrando or self.confirmacion or self._captura or self._voz_pendiente:
            return
        if self._micro is not None:
            if not self._micro.cancelada and manual:
                self._micro_manual = True
                self.estadoCambiado.emit()
            return
        cancelacion = self._micro = Cancelacion()
        self._micro_procesando = False
        self._micro_manual = manual
        if not self.ocupada and not self.hablante.esperando():
            self.mostrar_estado('Escuchando…', 'escuchando')
        else:
            self.estadoCambiado.emit()
        sostenida = self.manos and not manual

        def progreso(estado):
            if estado in ('hablando', 'procesando') and not cancelacion.cancelada:
                self.s.micro.emit(cancelacion, estado, None)

        def trabajo():
            try:
                resultado = self.voz.escuchar(cancelacion, progreso, filtro=self.hablante.eco.coincide,
                                              sostenida=sostenida)
                self.s.micro.emit(cancelacion, 'fin', resultado)
            except Exception as e:
                self.s.micro.emit(cancelacion, 'error', 'Error de micrófono: ' + str(e))

        threading.Thread(target=trabajo, daemon=True).start()

    def _silenciar_micro(self):
        self._micro_manual = False
        self._voz_pendiente = ''
        if self._micro:
            self._micro.cancelar()
        self.estadoCambiado.emit()

    @Slot()
    def silenciarMicrofono(self):
        self.cambiar_manos(False)

    def _interrumpir(self):
        if self.cancelacion and not self.cancelacion.cancelada:
            self.cancelacion.cancelar()
        if self.hablante.esperando():
            self._turno_audio = None
            self.hablante.silenciar()

    @Slot(object, str, object)
    def _evento_micro(self, token, estado, datos):
        if token is not self._micro:
            return
        manual = self._micro_manual
        if estado in ('fin', 'error'):
            self._micro = None
            self._micro_manual = False
            self.estadoCambiado.emit()
        if token.cancelada or self.confirmacion or self._captura:
            if estado in ('fin', 'error') and self.manos:
                self.espera_voz.start()
            return
        if estado == 'hablando':
            if manual or self._activacion.abierta:
                self._interrumpir()
                self.mostrar_estado('Escuchando…', 'escuchando')
        elif estado == 'procesando':
            self._micro_procesando = True
            if not self.ocupada and not self.hablante.esperando():
                self.mostrar_estado('Procesando audio…', 'pensando')
            else:
                self.estadoCambiado.emit()
        elif estado == 'error':
            self.fallo_escucha(datos)
        else:
            if datos and datos.reconocimiento_s > 0:
                self._rendimiento.latencia('stt', datos.reconocimiento_s)
                self._rendimiento.latencia('vad', datos.fin_voz_s)
            texto = datos.texto if datos else None
            if texto and self.manos:
                texto = self._activacion.filtrar(texto, manual=manual)
            if texto:
                self._interrumpir()
            self.recibir_voz(texto)

    def fallo_escucha(self, error):
        self.manos = False
        if self.cancelacion is None:
            self.ocupada = False
        self.mostrar_estado(error, 'aviso')

    def recibir_voz(self, texto):
        if texto:
            if self.ocupada:
                self._voz_pendiente = texto
                if self.cancelacion:
                    self.cancelacion.cancelar()
            else:
                self.iniciar_turno(texto)
        else:
            if not self.ocupada and not self.hablante.esperando():
                if self.manos:
                    self.mostrar_estado('Escuchando…', 'escuchando')
                else:
                    self.mostrar_estado('Lista para conversar')
            if self.manos:
                self._abrir_micro()
            if self.hablante.esperando():
                self.espera_voz.start()

    @Slot(bool)
    def cambiar_manos(self, activo):
        if activo and (not self.voz.lista or not hasattr(self.voz.reconocedor, 'transcribir_pcm')):
            self.mostrar_estado('Micrófono o reconocimiento no disponible', 'aviso')
            return
        if activo != self.manos:
            self._activacion.cerrar()
        self.manos = activo
        self.estadoCambiado.emit()
        if activo and self.hablante.estado == 'apagada':
            self.hablante.activar()
        if activo:
            self._abrir_micro()
        else:
            self._activacion.cerrar()
            self._silenciar_micro()
            if not self.ocupada and not self.hablante.esperando():
                self.mostrar_estado('Micrófono silenciado')

    @Slot()
    def cancelar(self):
        self.descartarPropuesta()
        self._turno_audio = None
        self.manos = False
        self._activacion.cerrar()
        self._silenciar_micro()
        self.espera_voz.stop()
        if self.cancelacion:
            self.cancelacion.cancelar()
        if self._en_vision or self._sesion_vision:
            self.detenerVision()
        self._pausa_expresion.stop()
        self._mostrar_pauta(None)
        self.responderConfirmacion(False)
        self.hablante.silenciar()
        if self._cuenta_captura.isActive():
            self._cuenta_captura.stop()
            self._trabajo_captura = None
            self._fin_captura()
            self.terminar()
            return
        if self.ocupada:
            self.mostrar_estado('Cancelando…', 'cancelando')
        else:
            self.mostrar_estado('Lista para conversar')

    @Slot(result='QVariantMap')
    def ajustes(self):
        salida = self.cfg['salida']
        dispositivos = [{'nombre': 'Predeterminado', 'id': ''}]
        if self.voz.grabadora:
            try:
                dispositivos.extend({'nombre': nombre, 'id': str(indice)}
                                    for indice, nombre in self.voz.grabadora.listar())
            except Exception:
                pass
        microfono = str(self.cfg['voz'].get('microfono', ''))
        if microfono and not any(d['id'] == microfono for d in dispositivos):
            dispositivos.append({'nombre': f'Dispositivo {microfono} (no disponible)', 'id': microfono})
        return dict(salida=salida.get('activada', False), motor=salida.get('proveedor', 'kokoro'),
                    tono=salida['kokoro_pitch'], velocidad=salida['kokoro_velocidad'],
                    palabra_activacion=self.cfg['voz']['palabra_activacion'],
                    conversacion_manos_libres=self.cfg['voz']['conversacion_manos_libres'],
                    microfono=microfono, dispositivos=dispositivos, memoria=self.cerebro.memoria is not None)

    @Slot(bool, str, float, float, str, bool, result=str)
    @Slot(bool, str, float, float, str, bool, 'QVariantMap', result=str)
    @Slot(bool, str, float, float, str, bool, 'QVariantMap', str, bool, result=str)
    def guardar(self, salida, motor, tono, velocidad, microfono, memoria, expresion=None,
                palabra_activacion=None, conversacion_manos_libres=True):
        if self.enTurno or self.hablante.esperando() or self.manos:
            return 'Detén la voz o espera a que termine el turno.'
        if self._memoria_ocupada:
            return 'Espera a que termine la operación de memoria.'
        anterior = self.cerebro.memoria
        nueva = anterior
        nueva_cfg = copy.deepcopy(self.cfg)
        if palabra_activacion is not None:
            palabra_activacion = ' '.join(palabra_activacion.split())
            if not nombre_valido(palabra_activacion):
                return 'Elige una palabra o frase de activación de hasta tres palabras.'
            nueva_cfg['voz'].update(palabra_activacion=palabra_activacion,
                                    conversacion_manos_libres=conversacion_manos_libres)
        if expresion is not None:
            if (type(expresion.get('activada')) is not bool
                    or any(type(expresion.get(k)) is not int or not 0 <= expresion[k] <= 100
                           for k in AJUSTES_EXPRESION if k != 'activada')):
                return 'La intensidad y las variaciones deben estar entre 0 y 100.'
            nueva_cfg['expresion'] = {k: expresion[k] for k in AJUSTES_EXPRESION}
        try:
            if memoria and anterior is None:
                nueva = _abrir_memoria(self.cfg)
                estado_guardado = nueva.estado_personaje()
            nueva_cfg['memoria']['activada'] = memoria
            nueva_cfg['salida'].update(activada=salida, proveedor=motor, kokoro_pitch=tono,
                                      kokoro_velocidad=velocidad)
            nueva_cfg['voz']['microfono'] = microfono
            config.guardar(nueva_cfg)
        except Exception as e:
            if nueva is not anterior and nueva:
                nueva.close()
            return 'Error al guardar: ' + str(e)

        if self.cfg['salida'].get('proveedor') != motor:
            self.hablante.desactivar()
        for clave in ('salida', 'voz', 'memoria', 'expresion'):
            self.cfg[clave].update(nueva_cfg[clave])
        if not self.cfg['expresion']['activada']:
            self._pausa_expresion.stop()
            self._pauta = None
            self.expresionCambiada.emit()
        self.cerebro.memoria = nueva if memoria else None
        self._memoria_local = self.cerebro.memoria
        self.memoriaCambiada.emit()
        if memoria and anterior is None:
            self.personaje.reiniciar()
            self.personaje.restaurar(estado_guardado)
        if anterior and not memoria:
            self.personaje.reiniciar()
            self.cerebro.reiniciar()
            anterior.close()
        if salida:
            self.hablante.activar(precargar=self.cfg['salida']['precargar']
                                  and self._rendimiento.politica.nombre == 'Equilibrado')
        else:
            self.hablante.desactivar()
        self.mostrar_estado('Ajustes guardados')
        return ''

    @Slot(result=bool)
    def cerrar(self):
        if self._memoria_ocupada:
            self.mostrar_estado('Espera a que termine la operación de memoria', 'aviso')
            return False
        if self.ocupada:
            self.cancelar()
            self.mostrar_estado('Espera a que termine la cancelación', 'cancelando')
            return False
        if not self.cerrando:
            self.cerrando = True
            self.detenerVision()
            if self._carga_fuentes:
                self._carga_fuentes.cancelar()
            self._parar_agenda.set()
            self.registro.agenda.cambio.set()
            self.eventos.publicar('sesion', abierta=False)
            self._iniciativa_timer.stop()
            self.descartarPropuesta()
            self.manos = False
            self._silenciar_micro()
            self.espera_voz.stop()
            self._reposo_gaming.stop()
            if self.gaming:
                self.gaming.cerrar()
            self._rendimiento.cerrar()
            self.hablante.cerrar()
            if self.cerebro.memoria:
                try:
                    self.cerebro.memoria.guardar_personaje(self.personaje.guardar())
                except Exception as error:
                    self.chat.agregar('Aviso', f'No se pudo guardar el personaje: {error}')
                finally:
                    self.cerebro.memoria.close()
        return True


def main():
    if QGuiApplication.instance() is None and web_disponible():
        try:
            from PySide6.QtWebEngineQuick import QtWebEngineQuick

            QtWebEngineQuick.initialize()
        except ImportError:
            pass
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    app = QGuiApplication.instance() or QApplication([])
    app.setApplicationName('RemIA')
    app.setWindowIcon(QIcon(str(Path(__file__).with_name('assets') / 'iconos' / 'remia.svg')))
    ventana = Ventana()
    if (not os.environ.get('REMIA_MODO_SEGURO') and sys.platform == 'win32'
            and isinstance(app, QApplication) and QSystemTrayIcon.isSystemTrayAvailable()):
        from .mascota import Mascota

        try:
            ventana.mascota = Mascota(ventana)
        except (RuntimeError, OSError) as error:
            ventana.avisarAvatar(f'Mascota de escritorio · {error}')
        else:
            app.setQuitOnLastWindowClosed(False)
            ventana.mascota.cambiado.connect(ventana.mascotaCambiada)
            ventana.mascotaCambiada.emit()
    if not ventana.mascotaActiva or not ventana.avatarPlan.get('modelo'):
        ventana.show()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
