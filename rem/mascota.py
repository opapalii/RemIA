"""Ventana de mascota y acciones de bandeja. Reutiliza una única Ventana."""
import random
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QObject, QPoint, QPointF, Property, QSize, Qt,
                           QTimer, QUrl, QVariantAnimation, Signal, Slot)
from PySide6.QtGui import QActionGroup, QCursor, QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import config
from .comportamiento import Comportamiento, FRECUENCIAS, MODOS, ajustes_validos, extracto
from .escritorio import EscritorioWindows, borde_superior, limitar, posicion_inicial


OPCIONES = {
    'activa': 'Mascota de escritorio',
    'siempre': 'Siempre encima',
    'paseo': 'Pasear por el escritorio',
    'bocadillos': 'Bocadillos de respuesta',
    'ahorro': 'Bajo consumo',
    'pantalla_completa': 'Pausar a pantalla completa',
}


class Mascota(QObject):
    cambiado = Signal()
    miradaCambiada = Signal()
    reaccion = Signal(str)

    def __init__(self, rem, escritorio=None, bandeja=True):
        super().__init__(rem)
        self.rem = rem
        self.escritorio = escritorio if escritorio is not None else EscritorioWindows()
        self.opciones = rem.cfg['mascota']
        self.opciones.update(ajustes_validos(self.opciones))
        self.comportamiento = Comportamiento(dict(self.opciones))
        self._atravesable = bool(bandeja and QSystemTrayIcon.isSystemTrayAvailable() and self.opciones['atravesable'])
        self._oculta = QTimer(self, interval=300000, singleShot=True)
        self._oculta.timeout.connect(self._aplicar)
        self._pausada = False
        self._mirada = QPointF()
        self._arrastre = None
        self._apoyo = None
        self._marco_apoyo = None
        self._caminando = False
        self._salida = False
        self._estado_escrito = ''
        self._bocadillo = ''
        self._frase = ''
        self._menu = QMenu()
        self._acciones = {}
        self._tray = None

        ruta = Path(__file__).with_name('qml') / 'Mascota.qml'
        componente = QQmlComponent(rem.motor, QUrl.fromLocalFile(str(ruta)))
        self.ventana = componente.createWithInitialProperties({'control': self, 'rem': rem})
        if self.ventana is None:
            raise RuntimeError(componente.errorString())
        QQmlEngine.setObjectOwnership(self.ventana, QQmlEngine.ObjectOwnership.CppOwnership)
        QObject.setParent(self.ventana, self)
        pantalla = next((p for p in QGuiApplication.screens() if p.name() == self.opciones['monitor']),
                        QGuiApplication.primaryScreen())
        ancho = max(140, min(400, int(self.opciones['ancho'])))
        self.ventana.resize(ancho, round(ancho * 1.48))
        area = pantalla.availableGeometry()
        self.ventana.setPosition(posicion_inicial(self.opciones['posicion'], self.ventana.size(), area))

        self._movimiento = QVariantAnimation(self)
        self._movimiento.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._movimiento.valueChanged.connect(self._mover_frame)
        self._movimiento.finished.connect(self._fin_movimiento)
        self._refrescar = QTimer(self, interval=850)
        self._refrescar.timeout.connect(self.actualizar_escritorio)
        self._cursor = QTimer(self, interval=80)
        self._cursor.timeout.connect(self.actualizar_mirada)
        self._caducidad = QTimer(self, interval=7500, singleShot=True)
        self._caducidad.timeout.connect(self._ocultar_texto)
        self.rem.estadoCambiado.connect(self._estado_cambiado)
        self.rem.rendimiento.cambiado.connect(self.actualizar_escritorio)
        self.rem.avatarCambiado.connect(self._aplicar)
        self.rem.fraseReproducida.connect(self._frase_reproducida)
        self.rem.chat.dataChanged.connect(self._respuesta)
        self.rem.chat.rowsInserted.connect(self._respuesta)
        app = QApplication.instance()
        app.screenRemoved.connect(self._pantalla_cambiada)
        app.screenAdded.connect(self._pantalla_cambiada)
        self.ventana.screenChanged.connect(self._pantalla_cambiada)
        self._construir_menu()
        if bandeja:
            self._tray = QSystemTrayIcon(app.windowIcon(), self)
            self._tray.setToolTip('RemIA · Mascota de escritorio')
            self._tray.setContextMenu(self._menu)
            self._tray.activated.connect(self._activacion_bandeja)
            self._tray.show()
        self._aplicar()

    @Property(bool, notify=cambiado)
    def activa(self):
        return self.opciones['activa']

    @Property(bool, notify=cambiado)
    def encima(self):
        return self.opciones['siempre'] and self.comportamiento.opciones['modo'] != 'gaming'

    @Property(bool, notify=cambiado)
    def atravesable(self):
        return self._atravesable

    @Property(bool, notify=cambiado)
    def ahorro(self):
        return self.opciones['ahorro'] or self.comportamiento.opciones['modo'] == 'gaming'

    @Property(bool, notify=cambiado)
    def espontanea(self):
        return self.comportamiento.reacciones and not self.rem.cfg['personaje']['silencio']

    @Property(str, notify=cambiado)
    def estado(self):
        fase = 'hablando' if self.rem.hablando else self.rem.fase
        return self.comportamiento.estado(fase, self._pausada, self._caminando)

    @Property(QPointF, notify=miradaCambiada)
    def mirada(self):
        return self._mirada

    @Property(str, notify=cambiado)
    def bocadillo(self):
        return (self._frase or self._bocadillo) if self.opciones['bocadillos'] else ''

    def _construir_menu(self):
        self._menu.addAction('Abrir chat', lambda: self.rem.abrirCentro(-1))
        self._menu.addAction('Ajustes del avatar', lambda: self.rem.abrirCentro(2))
        self._menu.addAction('Vestuario', lambda: self.rem.abrirCentro(6))
        self._menu.addAction('Rendimiento y diagnóstico', lambda: self.rem.abrirCentro(7))
        self._menu.addAction('Memoria local', lambda: self.rem.abrirCentro(1))
        self._menu.addAction('Visión', self.rem.abrirVision)
        self._menu.addAction('Detener visión', self.rem.detenerVision)
        self._menu.addAction('Herramientas e historial', lambda: self.rem.abrirCentro(4))
        self._menu.addAction('Gaming', lambda: self.rem.abrirCentro(5))
        self._menu.addSeparator()
        self._menu.addAction('Hablar', self.rem.escuchar)
        self._manos = self._menu.addAction('Manos libres', lambda: self.rem.cambiar_manos(not self.rem.manos))
        self._manos.setCheckable(True)
        self._silenciar_micro = self._menu.addAction('Silenciar micrófono', self.rem.silenciarMicrofono)
        self._menu.addAction('Detener', self.rem.cancelar)
        self._menu.addSeparator()
        for clave, etiqueta in OPCIONES.items():
            accion = self._menu.addAction(etiqueta)
            accion.setCheckable(True)
            accion.triggered.connect(lambda _=False, k=clave, a=accion: self.cambiar(k, a.isChecked()))
            self._acciones[clave] = accion
        self._selecciones = {}
        for clave, texto, valores in (
            ('modo', 'Modo de la mascota', MODOS),
            ('frecuencia_movimiento', 'Frecuencia de paseo', FRECUENCIAS),
            ('frecuencia_interacciones', 'Interacciones espontáneas', FRECUENCIAS),
        ):
            submenu = self._menu.addMenu(texto)
            grupo = QActionGroup(submenu)
            for valor, nombre in valores.items():
                accion = submenu.addAction(nombre)
                accion.setCheckable(True)
                grupo.addAction(accion)
                accion.triggered.connect(
                    lambda _=False, k=clave, v=valor: self.opciones[k] != v and self.cambiar(k, v))
                self._selecciones[clave, valor] = accion
        self._paso = self._menu.addAction('Dejar pasar los clics', self.alternarPaso)
        self._paso.setCheckable(True)
        self._ocultar = self._menu.addAction('Ocultar cinco minutos', self.alternarOculta)
        self._menu.addAction('Más grande', lambda: self.redimensionar(1))
        self._menu.addAction('Más pequeña', lambda: self.redimensionar(-1))
        self._menu.addAction('Posar sobre una ventana cercana', self.posar)
        self._menu.addAction('Volver al borde del escritorio', self.volver)
        self._menu.addSeparator()
        self._menu.addAction('Salir de RemIA', self.salir)
        self._menu.aboutToShow.connect(self._sincronizar_menu)

    def _sincronizar_menu(self):
        for clave, accion in self._acciones.items():
            accion.setChecked(self.opciones[clave])
        for (clave, valor), accion in self._selecciones.items():
            accion.setChecked(self.opciones[clave] == valor)
        self._manos.setChecked(self.rem.manos)
        self._silenciar_micro.setEnabled(bool(self.rem.estadoMicrofono))
        self._paso.setChecked(self._atravesable)
        self._paso.setEnabled(self._tray is not None)
        self._ocultar.setText('Mostrar ahora' if self._oculta.isActive() else 'Ocultar cinco minutos')

    def notificar(self, texto):
        if self._tray is not None and QSystemTrayIcon.supportsMessages():
            self._tray.showMessage('RemIA', texto)

    def _activacion_bandeja(self, motivo):
        if motivo == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.rem.abrirCentro(-1)

    @Slot()
    def menu(self):
        self._menu.popup(QCursor.pos())

    @Slot()
    def alternarPaso(self):
        if self._tray is not None:
            self._atravesable = not self._atravesable
            self.opciones['atravesable'] = self._atravesable
            self._guardar()
            self.cambiado.emit()

    @Slot()
    def alternarOculta(self):
        if self._oculta.isActive():
            self._oculta.stop()
        else:
            self._oculta.start()
            self.rem.descartarPropuesta()
        self._aplicar()

    def _guardar(self):
        try:
            config.guardar(self.rem.cfg)
        except OSError as error:
            self.rem.mostrar_estado(f'No se pudo guardar la mascota: {error}', 'aviso')
            self.rem.abrirCentro(2)

    def cambiar(self, clave, valor):
        self.opciones[clave] = valor
        if clave in ('modo', 'frecuencia_interacciones'):
            self.rem._configurar_iniciativa()
        if clave == 'activa' and valor:
            self.rem.mascotaCambiada.emit()
        self.actualizar_opciones()
        if clave == 'modo':
            self.rem.vestuario.revisar()
        if clave == 'activa' and not valor:
            self.rem.abrirCentro(-1)
        self._guardar()

    def actualizar_opciones(self):
        self.comportamiento.opciones.update(self.opciones)
        if self.rem.gamingRender:
            self.comportamiento.opciones['modo'] = 'gaming'
        self.comportamiento.reiniciar()
        if not self.comportamiento.normal or not self.opciones['paseo']:
            self._detener_paseo()
        self._aplicar()

    def _disponible(self):
        return (self.activa and self.ventana.isVisible() and not self._pausada
                and not self.rem.cfg['personaje']['silencio']
                and not self.rem.contextoSerio
                and not self.rem.rendimiento.suspendido
                and self._arrastre is None and not self._caminando and
                not self._menu.isVisible() and
                self.rem.fase not in ('escuchando', 'pensando', 'hablando', 'cancelando') and
                not (self.rem.enTurno or self.rem.hablando or self.rem.manos or self.rem.confirmacion))

    def _detener_paseo(self):
        self._movimiento.stop()
        self._caminando = False

    def _emitir_gesto(self, gesto):
        if gesto:
            self.reaccion.emit(gesto)

    def _aplicar(self):
        if self.activa and not self._salida and not self._oculta.isActive() and not self.rem._escena_visible:
            self._refrescar.start()
            self.actualizar_escritorio()
        else:
            self._cursor.stop()
            self._refrescar.stop()
            self._movimiento.stop()
            self._apoyo = None
            self._caminando = False
            self.ventana.hide()
        self.cambiado.emit()

    def _pantalla(self, punto=None):
        if punto is None:
            punto = self.ventana.geometry().center()
        return QGuiApplication.screenAt(punto) or self.ventana.screen() or QGuiApplication.primaryScreen()

    def _pantalla_cambiada(self, *_):
        if self.activa:
            self._apoyo = None
            self._acotar()

    def _acotar(self, punto=None, pantalla=None):
        pantalla = pantalla or self._pantalla()
        destino = punto if punto is not None else self.ventana.position()
        self.ventana.setPosition(limitar(destino, self.ventana.size(), pantalla.availableGeometry()))

    def _estado_cambiado(self):
        if self._tray is not None:
            self._tray.setToolTip('RemIA · ' + (self.rem.estadoMicrofono or 'Mascota de escritorio'))
        if self.rem.enTurno or self.rem.hablando:
            self.comportamiento.actividad()
            self._detener_paseo()
            self._caducidad.stop()
        elif self._bocadillo and not self._caducidad.isActive():
            self._caducidad.start()
        if self.rem.fase == 'aviso':
            self._bocadillo = self.rem.estado
            self._caducidad.start()
        self.cambiado.emit()

    def _respuesta(self, *_):
        if not self.rem.chat.filas:
            return
        autor, texto, _ = self.rem.chat.filas[-1]
        if autor == 'Tú':
            self._ocultar_texto()
        elif autor == 'RemIA':
            self._bocadillo = extracto(texto)
            if not (self.rem.enTurno or self.rem.hablando):
                self._caducidad.start()
            self.cambiado.emit()

    @Slot(str)
    def _frase_reproducida(self, texto):
        self._frase = extracto(texto, 98, inicio=True)
        if texto:
            self._caducidad.stop()
        elif not self.rem.enTurno:
            self._caducidad.start()
        self.cambiado.emit()

    def _ocultar_texto(self):
        self._bocadillo = ''
        self.cambiado.emit()

    @Slot()
    def iniciarArrastre(self):
        self._movimiento.stop()
        self._caminando = False
        self._apoyo = None
        cursor = QCursor.pos()
        self._arrastre = cursor - self.ventana.position()

    @Slot()
    def arrastrar(self):
        if self._arrastre is not None:
            cursor = QCursor.pos()
            self._acotar(cursor - self._arrastre, self._pantalla(cursor))

    @Slot()
    def finArrastre(self):
        if self._arrastre is not None:
            self._arrastre = None
            self._guardar_posicion()
            self.comportamiento.actividad()
            self.cambiado.emit()

    def _guardar_posicion(self):
        pantalla = self._pantalla()
        relativa = self.ventana.position() - pantalla.availableGeometry().topLeft()
        posicion = [relativa.x(), relativa.y()]
        if self.opciones['monitor'] != pantalla.name() or self.opciones['posicion'] != posicion:
            self.opciones.update(monitor=pantalla.name(), posicion=posicion)
            self._guardar()

    @Slot(int)
    def redimensionar(self, pasos):
        anterior = self.ventana.geometry()
        ancho = max(140, min(400, anterior.width() + pasos * 24))
        if ancho == anterior.width():
            return
        self.ventana.resize(QSize(ancho, round(ancho * 1.48)))
        self._acotar(QPoint(anterior.center().x() - ancho // 2, anterior.bottom() - self.ventana.height() + 1))
        self.opciones['ancho'] = ancho
        self._guardar()

    def actualizar_mirada(self):
        rect = self.ventana.geometry()
        punto = QCursor.pos()
        zona = 44 if self.comportamiento.cerca else 22
        cerca = rect.adjusted(-zona, -zona, zona, zona).contains(punto)
        self._emitir_gesto(self.comportamiento.cursor(cerca, self._disponible()))
        cursor = punto - rect.center()
        mirada = QPointF(max(-1., min(1., cursor.x() / max(120, rect.width() * 1.8))),
                         -max(-1., min(1., cursor.y() / max(160, rect.height() * 1.6))))
        if (mirada - self._mirada).manhattanLength() > .025:
            self._mirada = mirada
            self.miradaCambiada.emit()

    def _mover(self, destino):
        self._movimiento.stop()
        self._caminando = self.ventana.position() != destino
        if self._caminando:
            distancia = (self.ventana.position() - destino).manhattanLength()
            self._movimiento.setDuration(max(450, min(3200, distancia * 8)))
            self._movimiento.setStartValue(self.ventana.position())
            self._movimiento.setEndValue(destino)
            self._movimiento.start()
        self.cambiado.emit()

    @Slot('QVariant')
    def _mover_frame(self, posicion):
        self.ventana.setPosition(posicion)

    def _fin_movimiento(self):
        self._caminando = False
        self.cambiado.emit()

    def _sobre(self, area, y):
        x = self.ventana.x()
        return limitar(QPoint(x, y - self.ventana.height()), self.ventana.size(), area)

    @Slot()
    def volver(self):
        area = self._pantalla().availableGeometry()
        self._apoyo = None
        self.comportamiento.actividad()
        self._mover(self._sobre(area, area.bottom() + 1))

    @Slot()
    def posar(self):
        pantalla = self._pantalla()
        area = pantalla.availableGeometry()
        ventanas = self.escritorio.ventanas(pantalla)
        apoyo = borde_superior(ventanas, self.ventana.geometry().center().x(),
                              area.top() + self.ventana.height(), area.bottom())
        if apoyo is None:
            self.volver()
            return
        self._apoyo = apoyo
        self._marco_apoyo = ventanas[apoyo]
        self._mover(self._sobre(area, self._marco_apoyo.top()))

    def actualizar_escritorio(self):
        if not self.activa or self._oculta.isActive() or self._salida:
            return
        pantalla = self._pantalla()
        gaming = self.comportamiento.opciones['modo'] == 'gaming'
        pausa = (self.rem._escena_visible or not self.rem.avatarPlan.get('modelo') or self.rem.gamingRender == 'suspendido'
                 or ((gaming or self.opciones['pantalla_completa']) and self.escritorio.pantalla_completa(pantalla)))
        if pausa:
            self._pausada = True
            self._cursor.stop()
            self._movimiento.stop()
            self._caminando = False
            self.ventana.hide()
            return
        if self._pausada:
            self.comportamiento.reiniciar()
            self._pausada = False
        if not self.ventana.isVisible():
            self.ventana.show()
        intervalo = 180 if self.ahorro or self.rem.rendimiento.fpsActivo <= 12 else 120
        if self.comportamiento.normal and not self.rem.rendimiento.suspendido and self.rem.cfg['personaje']['mirada']:
            if not self._cursor.isActive() or self._cursor.interval() != intervalo:
                self._cursor.start(intervalo)
        elif self._cursor.isActive() or not self._mirada.isNull():
            self._cursor.stop()
            self._mirada = QPointF()
            self.miradaCambiada.emit()
        if self._arrastre is not None:
            return
        area = pantalla.availableGeometry()
        if self._apoyo is not None:
            rect = self.escritorio.posicion(self._apoyo, pantalla)
            if rect is None or rect.top() < area.top() + self.ventana.height() or rect.top() > area.bottom():
                self.volver()
            elif rect != self._marco_apoyo:
                centro = self.ventana.geometry().center().x() + rect.x() - self._marco_apoyo.x()
                self._marco_apoyo = rect
                centro = max(rect.left(), min(centro, rect.right()))
                destino = QPoint(centro - self.ventana.width() // 2, rect.top() - self.ventana.height())
                self._mover(limitar(destino, self.ventana.size(), area))
        elif not self._caminando:
            self._acotar()
        disponible = self._disponible()
        if self.comportamiento.reacciones and self.rem.cfg['personaje']['ventana_activa']:
            self._emitir_gesto(self.comportamiento.ventana(self.escritorio.primer_plano(), disponible))
        else:
            self.comportamiento.frente = None
        accion = self.comportamiento.siguiente(disponible, self._apoyo is None and self.opciones['paseo'])
        if accion == 'paseo':
            distancia = random.choice((80, 120, 160))
            direccion = random.choice((-1, 1))
            x = self.ventana.x()
            destino = limitar(QPoint(x + direccion * distancia, self.ventana.y()), self.ventana.size(), area)
            if abs(destino.x() - x) < 35:
                destino = limitar(QPoint(x - direccion * distancia, self.ventana.y()), self.ventana.size(), area)
            self._mover(destino)
        else:
            self._emitir_gesto(accion)
        estado = self.estado
        if estado != self._estado_escrito:
            self._estado_escrito = estado
            self.cambiado.emit()

    def salir(self):
        if not self.rem.cerrar():
            self.rem.abrirCentro(-1)
            return
        self._salida = True
        self._aplicar()
        if self._tray is not None:
            self._tray.hide()
        QApplication.quit()
