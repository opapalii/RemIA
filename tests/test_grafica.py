import copy
import importlib.util
import os
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class PruebasGrafica(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        from rem import config, grafica
        self.grafica = grafica
        self.cfg = copy.deepcopy(config.PREDETERMINADA)
        self.cfg['salida']['activada'] = False
        self.parches = [
            mock.patch.object(grafica.config, 'cargar', return_value=(self.cfg, [])),
            mock.patch.object(grafica, 'crear_proveedor', return_value=(mock.Mock(), mock.Mock())),
            mock.patch.object(grafica, 'Plataforma'), mock.patch.object(grafica, 'RegistroAcciones'),
            mock.patch.object(grafica, 'Registro'), mock.patch.object(grafica, 'Perfil'),
            mock.patch.object(grafica, 'Almacen'), mock.patch.object(grafica, 'Cerebro'),
            mock.patch.object(grafica, 'MotorChatterbox'), mock.patch.object(grafica, 'Reproductor'),
            mock.patch.object(grafica, 'Hablante'), mock.patch.object(grafica.Voz, 'crear'),
            mock.patch.object(grafica.threading.Thread, 'start'),
        ]
        for p in self.parches: p.start(); self.addCleanup(p.stop)
        self.grafica.Hablante.return_value.oyentes = []
        self.grafica.Voz.crear.return_value = SimpleNamespace(grabadora=None, lista=False, bloqueo_externo=None)
        self.grafica.Cerebro.return_value.memoria = None
        self.ventana = grafica.Ventana()
        self.addCleanup(self.ventana.close)

    def test_iniciativa_cede_al_borrador_y_respeta_silencio(self):
        v = self.ventana
        v.hablante.esperando.return_value = False
        v.cfg['personaje']['iniciativa'] = True
        v._configurar_iniciativa()
        v._ultima_interaccion -= 1000
        with mock.patch.object(v, 'raiz') as raiz:
            raiz.isActive.return_value = True
            raiz.property.return_value = True
            v._proponer()
            self.assertTrue(v.propuesta)
            v.editarBorrador(True)
            self.assertFalse(v.propuesta)
            v._ultima_interaccion -= 1000
            v._proponer()
            self.assertFalse(v.propuesta)
        v.cfg['personaje']['silencio'] = True
        v._configurar_iniciativa()
        self.assertFalse(v._iniciativa_timer.isActive())

    def test_toque_respeta_turno_y_pausa_sin_iniciar_voz(self):
        v = self.ventana
        v.hablante.esperando.return_value = False
        self.assertTrue(v.tocarPersonaje('cabeza'))
        self.assertFalse(v.tocarPersonaje('cuerpo'))
        self.assertEqual(v.chat.rowCount(), 1)
        v._ultimo_toque = float('-inf')
        v.ocupada = True
        self.assertFalse(v.tocarPersonaje('cuerpo'))
        self.assertIsNone(v.cancelacion)

    def test_escena_reutiliza_turno_y_frase_de_audio(self):
        from PySide6.QtQuick import QQuickItem
        v = self.ventana
        with mock.patch.object(self.grafica.config, 'guardar') as guardar:
            v.cambiarPersonaje('escena', True)
        self.assertTrue(guardar.call_args.args[0]['personaje']['escena'])
        v.show()
        caja = v.raiz.findChild(QQuickItem, 'dialogoPersonaje')
        self.assertTrue(caja.isVisible())
        v.chat.agregar('RemIA', 'Texto del historial')
        v.fraseReproducida.emit('Frase de voz')
        self.assertEqual(caja.property('contenido'), 'Frase de voz')
        v.fraseReproducida.emit('')
        self.assertEqual(caja.property('contenido'), 'Texto del historial')
        caja.setProperty('saltado', True)
        v.chat.iniciar_turno('Otro turno')
        self.assertFalse(caja.property('saltado'))

    def test_eventos_del_turno_llegan_al_personaje(self):
        v = self.ventana
        self.assertTrue(v.enviar('¿Qué música encaja aquí?'))
        self.assertEqual(v.personaje.contexto[-1], 'música')
        v.mostrar_estado('Escucha', 'escuchando')
        self.assertEqual(v.actividadPersonaje, 'Escuchando')
        v.mostrar_estado('Lista')
        self.assertEqual(v.actividadPersonaje, 'Explorando música')
        v.hablante.esperando.return_value = False
        v.terminar()

    def test_fuentes_visibles_y_texto_web_escapado(self):
        from rem.herramientas import Resultado
        v = self.ventana
        v.chat.iniciar_turno("Busca información")
        v._mostrar_consulta({"tipo": "consulta_inicio", "nombre": "buscar_web"})
        self.assertIn("Consultando", v.estadoConsulta)
        url = "https://example.org/fuente?x=1&y=2"
        r = Resultado(True, "", True, {"resultados": [{"url": url}]}, fuente="SearXNG")
        v._mostrar_consulta({"tipo": "consulta_fin", "nombre": "buscar_web", "resultado": r})
        v.chat.insertar("<script>No procesar</script>\n" + url)
        v.terminar()
        self.assertIn("SearXNG", v.estadoConsulta)
        html = v.chat.filas[-1][2]
        self.assertIn("&lt;script&gt;", html)
        self.assertIn('<a href="https://example.org/fuente?x=1&amp;y=2">', html)

    def test_streaming_y_markdown_solo_en_respuestas(self):
        chat = self.ventana.chat
        chat.iniciar_turno('Hola <Rem> **literal**')
        self.assertEqual(chat.filas, [('Tú', 'Hola <Rem> **literal**', '')])
        chat.insertar('¡Qué ')
        chat.insertar('**ilusión**! 🐾')
        self.assertEqual(chat.filas[1][1], '¡Qué ')
        self.assertTrue(chat.timer.isActive())
        chat.terminar()
        autor, texto, html = chat.filas[1]
        self.assertEqual((autor, texto), ('RemIA', '¡Qué **ilusión**! 🐾'))
        self.assertIn('font-weight:', html)
        self.assertIn('ilusión', html)

    def test_inspector_listado_y_traza_por_respuesta(self):
        from PySide6.QtCore import QObject
        from rem.memoria import SQLiteMemoryService

        v = self.ventana
        with SQLiteMemoryService(":memory:") as memoria:
            v._memoria_local = memoria
            identificador = memoria.guardar_recuerdo("bebida", "Café")
            nota = memoria.listar_recuerdos()[0]
            v.chat.iniciar_turno("¿Qué bebida prefiero?")
            v.chat.insertar("Café.")
            v._metricas_turno({"memoria_referencias": [(identificador, nota.actualizado_en)]})
            v.chat.terminar()
            v.chat.iniciar_turno("Hola")
            v.chat.insertar("¡Hola!")
            v.chat.terminar()
            self.assertTrue(v.chat.data(v.chat.index(1, 0), 260))
            self.assertFalse(v.chat.data(v.chat.index(3, 0), 260))
            v.show()
            inspector = v.raiz.findChild(QObject, "inspectorMemoria")
            with mock.patch.object(self.grafica.threading.Thread, 'start', lambda hilo: hilo.run()):
                inspector.abrir(-1)
                self.app.processEvents()
                self.assertEqual(inspector.property("filas")[0]["valor"], "Café")
                inspector.abrir(1)
                self.app.processEvents()
                self.assertEqual(inspector.property("traza")[0]["value"], "Café")

    def test_markdown_no_incrusta_imagenes_ni_html_crudo(self):
        from rem.visual import markdown
        html = markdown('![texto alternativo](file:///privado.png)\n\n<b>literal</b>')
        self.assertIn('texto alternativo', html)
        self.assertNotIn('<img', html)
        self.assertNotIn('file:///privado.png', html)
        self.assertNotIn('<b>literal</b>', html)

    def test_icono_de_marca(self):
        from pathlib import Path

        from PySide6.QtGui import QIcon

        marca = Path(self.grafica.__file__).with_name('assets') / 'iconos' / 'remia.svg'
        icono = QIcon(str(marca)).pixmap(16, 16).toImage()
        self.assertFalse(icono.isNull())
        self.assertEqual(icono.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(icono.pixelColor(8, 8).alpha(), 255)

    def test_cancelar_y_manos_libres_sin_microfono(self):
        self.ventana.cambiar_manos(True)
        self.assertFalse(self.ventana.manosLibres)
        self.assertIn('Micrófono', self.ventana.estado)
        cancelacion = mock.Mock()
        self.ventana.cancelacion = cancelacion
        self.ventana.cancelar()
        cancelacion.cancelar.assert_called_once()
        self.ventana.hablante.silenciar.assert_called_once()

    def test_guardar_ajustes_sin_escribir_en_configuracion_real(self):
        self.ventana.hablante.esperando.return_value = False
        ajustes = self.ventana.ajustes()
        self.assertEqual((ajustes['motor'], ajustes['tono'], ajustes['velocidad']), ('kokoro', 4., 1.1))
        with mock.patch.object(self.grafica.config, 'guardar') as guardar:
            self.assertEqual(self.ventana.guardar(True, 'chatterbox', 3., 1.2, '', False), '')
        guardada = guardar.call_args.args[0]
        self.assertEqual(guardada['salida']['proveedor'], 'chatterbox')
        self.assertEqual(guardada['salida']['kokoro_pitch'], 3.0)
        self.assertEqual(guardada['salida']['kokoro_velocidad'], 1.2)

    def test_panel_acciones_guarda_permiso_y_no_toca_vision(self):
        from PySide6.QtCore import QMetaObject, QObject
        from PySide6.QtTest import QTest
        v = self.ventana
        v.registro.nombres.return_value = ['volumen', 'abrir_url']
        v.registro.permitido.return_value = False
        v.registro.acciones.resumen.return_value = ['29/11 · volumen · cancelada']
        v.raiz.resize(840, 580)
        v.show()
        v.abrirCentro(4)
        QTest.qWait(200)
        boton = v.raiz.findChild(QObject, 'guardarAjustes')
        self.assertIsNotNone(boton)
        with mock.patch.object(self.grafica.config, 'guardar') as guardar:
            self.assertTrue(QMetaObject.invokeMethod(boton, 'clicked'))
        guardada = guardar.call_args.args[0]
        self.assertEqual(guardada['herramientas']['permisos'], {'volumen': False, 'abrir_url': False})
        self.assertEqual(guardada['vision'], self.cfg['vision'])

    def test_panel_gaming_y_memorias_independientes(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from PySide6.QtCore import QMetaObject, QObject
        from PySide6.QtTest import QTest
        v = self.ventana
        self.cfg['gaming']['perfiles'] = [
            dict(exe='juego.exe', nombre='Juego de prueba', memoria=True, render='reducido'),
        ]
        v.show()
        v.abrirCentro(5)
        QTest.qWait(200)
        self.assertEqual(v.raiz.findChild(QObject, 'atajoGaming').property('text'), 'Ctrl+Alt+F9')
        with mock.patch.object(self.grafica.config, 'guardar') as guardar:
            self.assertTrue(QMetaObject.invokeMethod(v.raiz.findChild(QObject, 'guardarAjustes'), 'clicked'))
        self.assertEqual(guardar.call_args.args[0]['gaming']['perfiles'][0]['render'], 'reducido')
        perfil, = v.opcionesGaming()['perfiles']
        anterior = v.cerebro.memoria
        with TemporaryDirectory() as tmp, mock.patch.object(self.grafica.config, 'DIR_DATOS', Path(tmp)):
            with v._contexto_gaming(perfil, {}):
                v.cerebro.memoria.recordar('idioma', 'español')
            with v._contexto_gaming(dict(perfil, exe='otro.exe'), {}):
                self.assertIsNone(v.cerebro.memoria.recuperar('idioma'))
            with v._contexto_gaming(perfil, {}):
                self.assertEqual(v.cerebro.memoria.recuperar('idioma'), 'español')
        self.assertIs(v.cerebro.memoria, anterior)

    def test_vestuario_activa_y_persiste_modelos_sin_licencia(self):
        from pathlib import Path
        from PySide6.QtCore import QObject
        from PySide6.QtTest import QTest

        v = self.ventana
        clave = 'a' * 24
        ruta = (Path.cwd() / 'ac_base_rem01.model3.json').resolve()
        rutas = {clave: ruta}
        with mock.patch('rem.vestuario.detectar', return_value=rutas), \
             mock.patch('rem.vestuario.evidencia', return_value=[]), \
             mock.patch('rem.vestuario.auditar', return_value=({}, {'movimientos': 1})), \
             mock.patch('rem.galeria.web_disponible', return_value=True), \
             mock.patch('rem.galeria.preparar', return_value={'modelo': {'url': 'file:///prueba'}}), \
             mock.patch.object(self.grafica.config, 'guardar') as guardar:
            self.assertEqual(v.vestuario.importar('modelo', '', ''), '')
            self.assertEqual(v.vestuario.previsualizar(clave), '')
            v.show()
            v.abrirCentro(6)
            QTest.qWait(100)
            self.assertTrue(v.vestuario.abierto)
            self.assertIsNotNone(v.raiz.findChild(QObject, 'vestuario'))
            v.chat.agregar('Tú', 'Conserva este mensaje')
            self.assertEqual(v.vestuario.activar(clave), '')
            persisted = guardar.call_args.args[0]['vestuario']
            self.assertEqual(persisted['seleccionado'], clave)
            self.assertFalse(persisted['modelos'][0].get('autorizada'))
            self.assertEqual(persisted['modelos'][0]['licencia'], '')
            self.assertEqual(v.vestuario.activo, clave)
            from rem.galeria import Galeria
            self.assertEqual(Galeria(v).avatar()['modelo'], str(ruta))
            self.assertNotIn('retrato', {m['id'] for m in v.vestuario.fichas()})
            self.assertEqual(v.vestuario.renombrar(clave, 'Prueba'), '')
            self.assertEqual(v.vestuario.retirar(clave), '')
            self.assertEqual(v.chat.filas[0][1], 'Conserva este mensaje')

    def test_vestuario_descarta_preparaciones_antiguas_y_al_cerrar(self):
        from pathlib import Path
        from rem import galeria

        v = self.ventana.vestuario
        rutas = {clave: {'ruta': str(Path.cwd() / clave)} for clave in ('primero', 'segundo')}
        tareas = []
        pool = mock.Mock()
        pool.start.side_effect = tareas.append
        with mock.patch.object(v, '_entradas', return_value=rutas), \
             mock.patch.object(v, '_hilos_vista', pool), \
             mock.patch.object(galeria, 'web_disponible', return_value=True), \
             mock.patch.object(galeria, 'preparar', return_value={'modelo': {'url': 'file:///modelo'}}):
            v.mostrar(True)
            v.previsualizar('primero')
            v.previsualizar('segundo')
            tareas[1].run()
            tareas[0].run()
            self.assertEqual(v.plan['clave'], 'segundo')
            v.previsualizar('primero')
            self.assertTrue(v.cargando)
            self.assertEqual(v.plan['clave'], 'segundo')
            v.mostrar(False)
            tareas[2].run()
            self.assertEqual(v.plan, {})
            self.assertFalse(v.cargando)

    def test_rendimiento_conserva_config_y_suspende_en_reposo(self):
        from PySide6.QtCore import QObject
        from PySide6.QtTest import QTest
        v = self.ventana
        v.hablante.esperando.return_value = False
        with mock.patch.object(self.grafica.config, 'guardar') as guardar:
            self.assertEqual(v.rendimiento.guardar('bajo'), '')
        guardada = guardar.call_args.args[0]
        self.assertEqual(guardada['vision'], self.cfg['vision'])
        self.assertEqual(guardada['rendimiento']['perfil'], 'bajo')
        v.rendimiento._ultima -= 70
        v.rendimiento.comprobar()
        self.assertTrue(v.rendimiento.suspendido)
        v.hablante.suspender.assert_called_once()
        v.rendimiento.despertar()
        self.assertFalse(v.rendimiento.suspendido)
        v.show()
        v.abrirCentro(7)
        QTest.qWait(160)
        panel = v.raiz.findChild(QObject, 'rendimiento')
        self.assertTrue(panel.property('visible'))

    def test_error_de_microfono_detiene_manos_libres(self):
        self.ventana.manos = True
        self.ventana.ocupada = True
        self.ventana.fallo_escucha('Micrófono desconectado')
        self.assertFalse(self.ventana.manosLibres)
        self.assertFalse(self.ventana.enTurno)
        self.assertIn('desconectado', self.ventana.estado)

    def test_una_intervencion_cancela_el_turno_y_espera_su_cierre(self):
        v = self.ventana
        v.ocupada = True
        turno = v.cancelacion = self.grafica.Cancelacion()
        captura = v._micro = self.grafica.Cancelacion()
        v._micro_manual = True
        v.hablante.esperando.return_value = True
        v._evento_micro(captura, 'hablando', None)
        self.assertTrue(turno.cancelada)
        v.hablante.silenciar.assert_called_once()
        v.agregar_texto((turno, 'fragmento obsoleto'))
        with mock.patch.object(v, 'iniciar_turno') as iniciar:
            v.recibir_voz('otra pregunta')
            iniciar.assert_not_called()
            v.terminar()
            iniciar.assert_called_once_with('otra pregunta')
        self.assertNotIn('fragmento obsoleto', str(v.chat.filas))

    def test_silenciar_microfono_y_confirmacion_impiden_enviar_pcm_transcrito(self):
        from rem.voz.servicio import Escucha

        v = self.ventana
        self.assertFalse(v.manosLibres)
        v.manos = True
        captura = v._micro = self.grafica.Cancelacion()
        with mock.patch.object(v, 'iniciar_turno') as iniciar:
            v._evento_micro(captura, 'fin', Escucha('conversación de fondo'))
            iniciar.assert_not_called()
            captura = v._micro = self.grafica.Cancelacion()
            v._evento_micro(captura, 'fin', Escucha('Rem, dime la hora'))
            iniciar.assert_called_once_with('dime la hora')
            captura = v._micro = self.grafica.Cancelacion()
            v._confirmacion = '¿Cerrar una ventana?'
            v._evento_micro(captura, 'fin', Escucha('Sí'))
            iniciar.assert_called_once()
            self.assertTrue(v.confirmacion)
            captura = v._micro = self.grafica.Cancelacion()
            v.silenciarMicrofono()
            self.assertTrue(captura.cancelada)
            self.assertFalse(v.microfonoActivo)
            self.assertFalse(v.manosLibres)

    def test_avatar_guarda_y_permite_desactivarlo(self):
        plan = {'modelo': {'url': 'file:///Rem.model3.json'}, 'scripts': []}
        with mock.patch.object(self.grafica, 'preparar', return_value=plan.copy()), \
             mock.patch.object(self.grafica, 'web_disponible', return_value=True), \
             mock.patch.object(self.grafica.config, 'guardar') as guardar:
            self.assertEqual(self.ventana.guardarAvatar('Rem.model3.json', 'runtime', 30), '')
            self.assertEqual(self.ventana.avatarPlan['fps'], 30)
            self.assertTrue(self.ventana.guardarAvatar('Rem.model3.json', 'runtime', 120))
            self.assertEqual(self.ventana.opcionesAvatar()['fps'], 30)
            self.assertEqual(self.ventana.guardarAvatar('', 'runtime', 24), '')
            self.assertFalse(self.ventana.avatarPlan)
            self.assertEqual(guardar.call_count, 2)

    def test_indicador_usa_envolvente_real_y_se_detiene(self):
        envolver = self.ventana.envolvente
        self.ventana.evento_voz({'tipo': 'inicio', 'envolvente': [.75, .2], 'paso_s': 1.0, 't0': time.monotonic()})
        envolver.actualizar_nivel()
        self.assertAlmostEqual(self.ventana.nivel, .75 * .65)
        self.assertEqual(self.ventana.fase, 'hablando')
        self.ventana.evento_voz({'tipo': 'fin'})
        self.assertEqual(self.ventana.nivel, 0)
        self.assertFalse(envolver.timer.isActive())
        self.assertFalse(self.ventana.hablando)

    def test_audio_del_turno_anterior_no_cambia_el_dialogo(self):
        v = self.ventana
        v._turno_audio = 2.
        v.actualizar_visual(dict(tipo='inicio', turno=1., texto='Frase anterior', t0=time.monotonic()))
        self.assertFalse(v.hablando)
        v.actualizar_visual(dict(tipo='inicio', turno=2., texto='Frase actual', t0=time.monotonic()))
        v.actualizar_visual(dict(tipo='fin', turno=1.))
        self.assertTrue(v.hablando)
        v.actualizar_visual(dict(tipo='fin', turno=2.))
        self.assertFalse(v.hablando)

    def test_expresion_visual_se_aplica_al_audio_y_se_limpia_al_cancelar(self):
        from rem.expresion import Expresion
        from rem.ollama import Cancelacion
        v = self.ventana
        pauta = Expresion({}, '').interpretar('¡Genial!')
        v.actualizar_visual({'tipo': 'inicio', 'pauta': pauta, 'envolvente': [.25],
                             'paso_s': 1., 't0': time.monotonic()})
        self.assertEqual(v.expresionVisual['estado'], 'alegria')
        v._expresion_texto((Cancelacion(), Expresion({}, '').interpretar('¿Cómo?')))
        self.assertEqual(v.expresionVisual['estado'], 'alegria')
        v.cancelar()
        self.assertEqual(v.expresionVisual['estado'], '')

    def test_ajustes_expresion_guardan_intensidad_sin_cambiar_base(self):
        from PySide6.QtCore import QMetaObject, QObject
        from PySide6.QtTest import QTest
        v = self.ventana
        v.hablante.esperando.return_value = False
        opciones = dict(v.opcionesExpresion(), activada=False, intensidad=20)
        with mock.patch.object(self.grafica.config, 'guardar') as guardar:
            self.assertEqual(v.guardar(True, 'kokoro', 4., 1.1, '', False, opciones), '')
        cfg = guardar.call_args.args[0]
        self.assertEqual(cfg['expresion'], opciones)
        self.assertEqual((cfg['salida']['kokoro_pitch'], cfg['salida']['kokoro_velocidad']), (4., 1.1))
        v.show()
        v.abrirCentro(0)
        QTest.qWait(150)
        v.raiz.findChild(QObject, 'intensidadExpresion').setProperty('value', 35)
        with mock.patch.object(self.grafica.config, 'guardar') as guardar:
            self.assertTrue(QMetaObject.invokeMethod(v.raiz.findChild(QObject, 'guardarAjustes'), 'clicked'))
        self.assertEqual(guardar.call_args.args[0]['expresion']['intensidad'], 35)

    def test_guardar_comportamiento_no_recarga_el_modelo(self):
        opciones = self.ventana.opcionesAvatar()
        with mock.patch.object(self.grafica.config, 'guardar') as guardar, \
             mock.patch.object(self.ventana, 'cargar_avatar') as recargar:
            self.assertEqual(self.ventana.guardarAvatar(
                opciones['modelo'], opciones['runtime'], opciones['fps'],
                {'modo': 'gaming', 'frecuencia_interacciones': 'nunca'}), '')
        recargar.assert_not_called()
        self.assertEqual(guardar.call_args.args[0]['mascota']['modo'], 'gaming')
        self.assertEqual(self.ventana.opcionesMascota()['frecuencia_interacciones'], 'nunca')

    def test_bocadillo_recibe_frases_en_orden_y_fin_de_reproduccion(self):
        frases = []
        self.ventana.fraseReproducida.connect(frases.append)
        self.ventana.evento_voz({'tipo': 'inicio', 'texto': 'Primera frase'})
        self.ventana.evento_voz({'tipo': 'inicio', 'texto': 'Segunda frase'})
        self.ventana.evento_voz({'tipo': 'silencio'})
        self.assertEqual(frases, ['Primera frase', 'Segunda frase', ''])

    @unittest.skipUnless(os.name == 'nt', 'Captura de escritorio de Windows')
    def test_panel_vision_puede_elegir_el_juego_mientras_tiene_el_foco(self):
        v = self.ventana
        v.hablante.esperando.return_value = False
        v.cfg['vision'].update(ventana=True, juego=True)
        v._fuentes_vision['ventanas'] = [dict(id=12, pid=42, titulo='Juego'),
                                         dict(id=14, pid=24, titulo='Otra ventana')]
        v.gaming = SimpleNamespace(perfil={'vision': True, 'render': 'reducido', 'nombre': 'Juego'},
                                   perfiles={}, sesiones=SimpleNamespace(pid=42), objetivo=lambda: None)
        try:
            self.assertFalse(v.compartirFuenteVision('ventana', 1, []))
            self.assertTrue(v.compartirFuenteVision('ventana', 0, []))
            self.assertTrue(v.analizarCompartidaVision('Describe el inventario'))
            self.assertIn('Mantén su ventana activa', v.capturaEstado)
            v.detenerVision()
        finally:
            v.gaming = None

    @unittest.skipUnless(os.name == 'nt', 'Captura de escritorio de Windows')
    def test_sesion_vision_fija_fuente_y_descarta_muestra_tras_detener(self):
        v = self.ventana
        v.hablante.esperando.return_value = False
        v.cfg['vision'].update(ventana=True, perfil='avanzado', periodico=True)
        elegida = dict(id=12, pid=42, titulo='Prueba')
        v._fuentes_vision['ventanas'] = [elegida]
        self.assertTrue(v.compartirFuenteVision('ventana', 0, []))
        sesion = v._sesion_vision
        self.assertIs(sesion.datos['fuente'], elegida)
        self.assertTrue(v.visionCompartida)
        self.assertIn('compartida', v.capturaEstado)
        v.cfg['personaje']['silencio'] = True
        v._muestrear_vision()
        self.assertIsNone(v._muestra_vision)
        v.cfg['personaje']['silencio'] = False
        v._muestrear_vision()
        token = v._muestra_vision
        self.assertIsNotNone(token)
        v.detenerVision()
        self.assertTrue(token.cancelada)
        v._recibir_cambio_vision((sesion, token, None))
        self.assertFalse(v.visionCompartida)
        self.assertEqual(v.capturaEstado, '')
        self.assertEqual(v.visionAviso, '')

    @unittest.skipUnless(os.name == 'nt', 'Captura de escritorio de Windows')
    def test_panel_vision_comparte_controles_y_detiene_una_captura_seleccionada(self):
        from PySide6.QtQuick import QQuickWindow
        v = self.ventana
        v.hablante.esperando.return_value = False
        v.cfg['vision']['ventana'] = True
        v.abrirVision()
        panel = v.raiz.findChild(QQuickWindow, 'panelVision')
        self.assertTrue(panel.isVisible())
        v._recibir_fuentes((v._carga_fuentes, {'ventanas': [dict(id=12, pid=42, titulo='Prueba')], 'pantallas': []}))
        with mock.patch.object(self.grafica, 'capturar') as capturar:
            self.assertTrue(v.analizarFuenteVision('ventana', 0, [], 'Extrae el texto'))
            self.assertTrue(v.capturaEstado)
            v.detenerVision()
            self.assertFalse(v.enTurno)
            self.assertFalse(v.capturaEstado)
            capturar.assert_not_called()
        panel.close()

    @unittest.skipUnless(os.name == 'nt', 'Captura de escritorio de Windows')
    def test_vision_respeta_alcance_y_permite_cancelar_antes_de_capturar(self):
        v = self.ventana
        v.hablante.esperando.return_value = False
        with mock.patch.object(self.grafica, 'capturar') as capturar, \
             mock.patch.object(self.grafica.config, 'guardar'):
            self.assertTrue(v.enviar('ver ventana: muestra el error'))
            self.assertFalse(v.enTurno)
            self.assertEqual(v.guardarVision(True, False, False), '')
            v.recibir_voz('Lee la pantalla y dime el título')
            self.assertFalse(v.enTurno)
            v.recibir_voz('Lee la ventana activa y dime el título')
            self.assertTrue(v.enTurno)
            self.assertIn('Captura', v.capturaEstado)
            v.cancelar()
            self.assertFalse(v.enTurno)
            self.assertEqual(v.capturaEstado, '')
            capturar.assert_not_called()

    def test_inicio_y_chat_en_ventana_compacta(self):
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        raiz = self.ventana.raiz
        raiz.resize(840, 580)
        self.ventana.show()
        self.app.processEvents()
        sala = raiz.findChild(QQuickItem, 'sala')
        presencia = raiz.findChild(QQuickItem, 'presencia')
        bienvenida = raiz.findChild(QQuickItem, 'bienvenida')
        historial = raiz.findChild(QQuickItem, 'historial')
        self.assertEqual(self.ventana.chat.rowCount(), 0)
        self.assertTrue(bienvenida.isVisible())
        self.assertTrue(presencia.isVisible())
        self.assertLess(presencia.y() + presencia.height(), sala.height())
        self.assertTrue(self.ventana.enviar('Hola'))
        QTest.qWait(70)
        self.assertTrue(historial.isVisible())
        self.assertFalse(presencia.isVisible())
        self.ventana.hablante.esperando.return_value = False
        self.ventana.terminar()

    def test_redimensionar_mantiene_visible_el_ultimo_mensaje(self):
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        raiz = self.ventana.raiz
        self.ventana.show()
        for i in range(8):
            self.ventana.chat.agregar('Tú', f'Mensaje {i}')
        QTest.qWait(100)
        historial = raiz.findChild(QQuickItem, 'historial')
        raiz.resize(840, 580)
        QTest.qWait(100)
        self.assertTrue(historial.property('atYEnd'))
        self.assertGreater(historial.property('contentY'), 0)

    def test_confirmar_accion_y_cancelar_dialogo(self):
        from PySide6.QtCore import QObject
        self.ventana.show()
        self.assertTrue(self.ventana.enviar('¿Puedes abrir un directorio?'))
        caja = {'evento': threading.Event(), 'respuesta': False, 'cancelacion': self.ventana.cancelacion}
        self.ventana.preguntar('¿Abro el directorio?', caja)
        dialogo = self.ventana.raiz.findChild(QObject, 'confirmacion')
        self.assertTrue(dialogo.property('visible'))
        self.ventana.cancelar()
        self.assertTrue(caja['evento'].is_set())
        self.assertFalse(caja['respuesta'])
        self.ventana.hablante.esperando.return_value = False
        self.ventana.terminar()


if __name__ == '__main__':
    unittest.main()
