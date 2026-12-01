"""Controlador Qt del vestuario. Los renders se realizan en un único visor QML."""
import base64
from pathlib import Path

from PySide6.QtCore import QObject, Property, QRunnable, QSaveFile, QThreadPool, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QImage

from . import config, vestuario
from .live2d import preparar, web_disponible


class Galeria(QObject):
    cambiado = Signal()
    vistaCambiada = Signal()
    planCambiado = Signal()
    abiertoCambiado = Signal()
    importacionFinalizada = Signal(str)
    _importacionLeida = Signal(object, object, str, str, str)
    _vistaPreparada = Signal(int, object, str)

    def __init__(self, rem):
        super().__init__(rem)
        self.rem = rem
        self._activo = ''
        self._resuelto = ''
        self._abierto = False
        self._vista, self._plan = '', {}
        self._solicitud = 0
        self._cargando, self._fallo = False, ''
        self._hilos_vista = QThreadPool(self)
        self._hilos_vista.setMaxThreadCount(1)
        self._importacionLeida.connect(self._recibir_importacion)
        self._vistaPreparada.connect(self._recibir_vista)
        self._temporizador = QTimer(self, interval=20_000)
        self._temporizador.timeout.connect(self.revisar)
        if self.opciones['automatico']:
            self._temporizador.start()

    @property
    def opciones(self):
        return self.rem.cfg['vestuario']

    @property
    def modelos(self):
        return vestuario.leer_catalogo(self.opciones['modelos'])

    @Property(bool, notify=abiertoCambiado)
    def abierto(self):
        return self._abierto

    @Property(str, notify=cambiado)
    def activo(self):
        return self._activo

    @Property('QVariantMap', notify=planCambiado)
    def plan(self):
        return self._plan

    @Property(bool, notify=vistaCambiada)
    def cargando(self):
        return self._cargando

    @Property(str, notify=vistaCambiada)
    def fallo(self):
        return self._fallo

    @Slot(bool)
    def mostrar(self, abierto):
        if self._abierto != abierto:
            self._abierto = abierto
            if not abierto:
                self._solicitud += 1
                self._hilos_vista.clear()
                self._cargando, self._fallo = False, ''
                self._vista, self._plan = '', {}
                self.planCambiado.emit()
                self.vistaCambiada.emit()
            self.abiertoCambiado.emit()

    def _hiyori(self):
        base = config.RAIZ_RECURSOS / '.venv/live2d_local/hiyori_free/runtime/hiyori_free_t08.model3.json'
        manual = Path(self.rem.cfg['avatar']['modelo'])
        if manual.name == base.name and manual.is_file():
            return manual
        return base if base.is_file() else None

    def _entradas(self):
        entradas = {vestuario.RETRATO: dict(id=vestuario.RETRATO, nombre='Sin avatar',
                                          autorizada=True, fijo=True, ruta='')}
        hiyori = self._hiyori()
        if hiyori:
            entradas[vestuario.HIYORI] = dict(id=vestuario.HIYORI, nombre='Hiyori Momose', autorizada=True,
                                            fijo=True, ruta=str(hiyori), origen='Live2D Inc.',
                                            licencia='https://www.live2d.com/en/learn/sample/model-terms/')
        entradas.update((m['id'], m) for m in self.modelos)
        return entradas

    def _disponibles(self):
        return {k for k, m in self._entradas().items() if not m.get('problema')}

    def _runtime(self):
        ruta = self.rem.cfg['avatar']['runtime']
        alternativa = config.RAIZ_RECURSOS / '.venv/live2d_local/runtime'
        return ruta or (str(alternativa) if alternativa.is_dir() else '')

    def _cache(self, clave):
        return config.DIR_DATOS / 'vestuario_cache' / (clave + '.png')

    @Slot(result='QVariantList')
    def fichas(self):
        resultado = []
        for m in self._entradas().values():
            clave = m['id']
            if clave == vestuario.RETRATO:
                continue
            ficha = dict(m)
            if self._cache(clave).is_file():
                ficha['miniatura'] = QUrl.fromLocalFile(str(self._cache(clave))).toString()
            resultado.append(ficha)
        return resultado

    @Slot(result='QVariantMap')
    def reglas(self):
        return {k: self.opciones[k] for k in ('automatico', 'por_modo', 'horarios')}

    def _guardar(self, opciones, plan=None):
        config.guardar(dict(self.rem.cfg, vestuario=opciones))
        self.rem.cfg['vestuario'] = opciones
        self.revisar(plan)
        self.cambiado.emit()

    def restablecer(self, opciones):
        self.rem.cfg['vestuario'] = opciones
        self._temporizador.stop()
        self.cambiado.emit()

    @staticmethod
    def _leer_importacion(carpetas, runtime, actuales):
        rutas = vestuario.detectar([p.strip() for p in carpetas.splitlines() if p.strip()])
        if not rutas:
            raise ValueError('No se encontraron modelos .model3.json.')
        if len(rutas.keys() | actuales) > 96:
            raise ValueError('El catálogo admite hasta 96 modelos.')
        revisados = {}
        for clave, ruta in rutas.items():
            try:
                _, recursos = vestuario.auditar(ruta, runtime)
                revisados[clave] = dict(recursos=recursos)
            except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
                revisados[clave] = dict(problema=str(error))
        return rutas, revisados

    def _guardar_importacion(self, rutas, revisados, origen, licencia):
        opciones = vestuario.integrar(self.opciones, rutas, origen, licencia)
        for modelo in opciones['modelos']:
            if modelo['id'] in revisados:
                modelo.pop('problema', None)
                modelo.pop('recursos', None)
                modelo.update(revisados[modelo['id']])
        self._guardar(opciones)
        if not opciones['automatico']:
            self._temporizador.stop()

    @Slot(str, str, str, result=str)
    def importar(self, carpetas, origen, licencia):
        try:
            datos = self._leer_importacion(carpetas, self._runtime(), {m['id'] for m in self.modelos})
            self._guardar_importacion(*datos, origen, licencia)
        except (ValueError, OSError) as error:
            return str(error)
        return ''

    @Slot(str, str, str)
    def importarEnSegundoPlano(self, carpetas, origen, licencia):
        runtime = self._runtime()
        actuales = {m['id'] for m in self.modelos}

        def leer():
            try:
                rutas, revisados = self._leer_importacion(carpetas, runtime, actuales)
                self._importacionLeida.emit(rutas, revisados, origen, licencia, '')
            except (ValueError, OSError) as error:
                self._importacionLeida.emit({}, {}, origen, licencia, str(error))

        QThreadPool.globalInstance().start(QRunnable.create(leer))

    @Slot(object, object, str, str, str)
    def _recibir_importacion(self, rutas, revisados, origen, licencia, error):
        if not error:
            try:
                self._guardar_importacion(rutas, revisados, origen, licencia)
            except (ValueError, OSError) as fallo:
                error = str(fallo)
        self.importacionFinalizada.emit(error)

    @Slot(str, str, result=str)
    def renombrar(self, clave, nombre):
        nombre = nombre.strip()
        if not nombre or len(nombre) > 60 or not nombre.isprintable():
            return 'Escribe un nombre visible de hasta 60 caracteres.'
        modelos = self.modelos
        if not any(m['id'] == clave for m in modelos):
            return 'Ese modelo no se puede renombrar.'
        try:
            self._guardar(dict(self.opciones, modelos=[dict(m, nombre=nombre) if m['id'] == clave else m
                                                        for m in modelos]))
        except OSError as error:
            return str(error)
        return ''

    @Slot(str, result=str)
    def retirar(self, clave):
        if not any(m['id'] == clave for m in self.modelos):
            return 'Ese modelo no se puede retirar.'
        opciones = dict(self.opciones,
                        modelos=[m for m in self.modelos if m['id'] != clave],
                        por_modo={k: v for k, v in self.opciones['por_modo'].items() if v != clave},
                        horarios=[h for h in self.opciones['horarios'] if h['id'] != clave])
        if opciones['seleccionado'] == clave:
            opciones['seleccionado'] = vestuario.RETRATO
        try:
            self._guardar(opciones)
        except OSError as error:
            return str(error)
        try:
            self._cache(clave).unlink(missing_ok=True)
        except OSError:
            pass
        return ''

    @Slot(bool, 'QVariantMap', 'QVariantList', result=str)
    def guardarReglas(self, activadas, por_modo, horarios):
        try:
            modo, horas = vestuario.validar_reglas(por_modo, horarios, self._disponibles())
            self._guardar(dict(self.opciones, automatico=activadas, por_modo=modo, horarios=horas))
            if activadas:
                self._temporizador.start()
            else:
                self._temporizador.stop()
        except (OSError, ValueError) as error:
            return str(error)
        return ''

    def _elegir(self):
        modo = 'gaming' if self.rem.gamingRender else self.rem.cfg['mascota']['modo']
        disponibles = self._disponibles()
        elegido = vestuario.elegir(self.opciones, modo, disponibles)
        if elegido or self.opciones['seleccionado']:
            return elegido
        return next((m['id'] for m in self.modelos if m['id'] in disponibles
                     and Path(m['ruta']).name.casefold() == 'ac_base_rem01.model3.json'
                     and Path(m['ruta']).is_file()), '')

    def avatar(self, actualizar=False):
        clave = self._elegir()
        base = self.rem.cfg['avatar']
        if clave in self._entradas():
            base = dict(base, modelo=self._entradas()[clave]['ruta'], runtime=self._runtime())
        resuelto = clave
        if not clave and not base['modelo']:
            clave = vestuario.RETRATO
        elif not clave and str(self._hiyori()) == base['modelo']:
            clave = vestuario.HIYORI
        if actualizar:
            self._resuelto, self._activo = resuelto, clave
        return base

    def revisar(self, plan=None):
        clave = self._elegir()
        if clave != self._resuelto:
            self.rem.cargar_avatar(plan)
            self.cambiado.emit()

    @Slot(str, result=str)
    def activar(self, clave):
        if clave not in self._disponibles():
            return 'El modelo no está disponible. Revisa sus archivos.'
        try:
            ruta = self._entradas()[clave]['ruta']
            plan = preparar(ruta, self._runtime()) if ruta else None
            self._guardar(dict(self.opciones, seleccionado=clave, automatico=False), plan)
            self._temporizador.stop()
        except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
            return str(error)
        return ''

    @Slot(str, result=str)
    def previsualizar(self, clave):
        entrada = self._entradas().get(clave)
        self._solicitud += 1
        self._hilos_vista.clear()
        turno = self._solicitud
        self._vista, self._fallo = clave, ''
        ruta = entrada['ruta'] if entrada else ''
        if not ruta or not web_disponible():
            error = 'No se encontró el modelo.' if clave and not entrada else (
                'Qt WebEngine no está disponible.' if ruta else '')
            self._recibir_vista(turno, {}, error)
            return error
        runtime = self._runtime()
        self._cargando = True
        self.vistaCambiada.emit()

        def preparar_vista():
            try:
                plan = dict(preparar(ruta, runtime), fps=30, clave=clave, solicitud=turno)
                self._vistaPreparada.emit(turno, plan, '')
            except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
                self._vistaPreparada.emit(turno, {}, str(error))

        self._hilos_vista.start(QRunnable.create(preparar_vista))
        return ''

    @Slot(int, object, str)
    def _recibir_vista(self, turno, plan, error):
        if turno == self._solicitud:
            cambio_plan = plan != self._plan
            self._plan, self._fallo, self._cargando = plan, error, False
            if cambio_plan:
                self.planCambiado.emit()
            self.vistaCambiada.emit()

    @Slot(str, str)
    def miniatura(self, clave, datos):
        if (clave != self._vista or not self._abierto or clave not in self._entradas()
                or clave == vestuario.RETRATO or len(datos) > 500_000 or not datos.startswith('data:image/png;base64,')):
            return
        try:
            contenido = base64.b64decode(datos.partition(',')[2], validate=True)
            if not contenido.startswith(b'\x89PNG\r\n\x1a\n'):
                return
            ancho, alto = int.from_bytes(contenido[16:20], 'big'), int.from_bytes(contenido[20:24], 'big')
            if not (1 <= ancho <= 256 and 1 <= alto <= 320):
                return
            imagen = QImage.fromData(contenido, 'PNG')
            if imagen.isNull():
                return
            ruta = self._cache(clave)
            if ruta.is_file():
                return
            ruta.parent.mkdir(parents=True, exist_ok=True)
            archivo = QSaveFile(str(ruta))
            if not archivo.open(QSaveFile.OpenModeFlag.WriteOnly):
                return
            if archivo.write(contenido) != len(contenido) or not archivo.commit():
                return
            self.cambiado.emit()
        except (OSError, ValueError):
            pass
